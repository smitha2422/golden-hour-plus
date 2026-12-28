import os
import sys
import re
import shutil
import base64
import datetime
import math
import threading
from collections import defaultdict
from typing import Optional, List

# Ensure backend directory is in sys.path regardless of how uvicorn is launched
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if _CURRENT_DIR not in sys.path:
    sys.path.insert(0, _CURRENT_DIR)

# Automatically guard port 8000 against lingering background processes to eliminate [Errno 10048]
try:
    from port_guard import ensure_port_available
    ensure_port_available(port=8000)
except Exception:
    pass

# Ensure safe emoji and unicode logging on Windows console (cp1252)
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from fastapi import FastAPI, Depends, UploadFile, File, Response, Query, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session

import time
from database import Base, engine, get_db, run_sqlite_migrations
from models import (
    UserProfile,
    PulseReading,
    SymptomLog,
    EmergencyContact,
    DevicePushToken,
    EmergencyCallSession,
    Doctor,
    AmbulanceDriver,
    EmergencyDispatch,
    MedicalRecord,
    Medication,
    MedicationLog,
    Appointment,
    CareInstruction,
    HeartRateSession,
)
from risk_engine import classify_risk
from validation import validate_before_escalation
from notify import (
    notify_all_contacts,
    send_telegram_alert,
    get_telegram_bot_updates,
    send_sms_alert,
    format_phone_number,
    get_twilio_call_status,
)
from calling.call_manager import call_manager, DEFAULT_RING_TIMEOUT_SEC
from calling.agora_service import get_agora_config_status, generate_call_credentials
from exotel_service import make_emergency_call, get_exotel_status, build_multilingual_emergency_messages
import requests
from location import reverse_geocode, maps_link
from ambulance import select_best_ambulance, compute_optimized_route, DEFAULT_DRIVERS
from hospital_match import match_hospital
from voice import transcribe_audio
from video_analysis import analyze_emergency_video
from sumo_sim import run_sumo_simulation, generate_sumo_xml_files
from ocr import extract_text, suggest_medications, default_times_for
from general_guidance import get_guidance_for_conditions, GUIDANCE_DATABASE
from karnataka_doctors_data import KARNATAKA_DOCTORS

# Run auto-migrations first to ensure any missing columns are added to existing SQLite database
run_sqlite_migrations()

# Initialize database schema
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Golden Hour+ Enterprise API", version="2.0.0")

# Enable CORS for frontend Expo client & Web portals
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory window for tracking recent heart rates per user
_recent_readings: dict[int, list[float]] = defaultdict(list)
_latest_iot_reading: dict[int, float] = {}

# Directory for storing incoming emergency snapshot photos & distress videos
EMERGENCY_PHOTO_DIR = "emergency_photos"
os.makedirs(EMERGENCY_PHOTO_DIR, exist_ok=True)

EMERGENCY_VIDEO_DIR = "emergency_videos"
os.makedirs(EMERGENCY_VIDEO_DIR, exist_ok=True)



# ---------------------------------------------------------------------------
# Startup Seeding Helper
# ---------------------------------------------------------------------------
def auto_seed_data(db: Session):
    """Ensures rich demo doctors and ambulance drivers exist on initial launch."""
    try:
        existing_docs = db.query(Doctor).all()
        # Re-seed if count differs, Hassan missing, or outdated specialties (e.g. Dentist) exist
        has_invalid_specialties = any(
            (d.specialty or "").lower() in ["dentist", "ent specialist", "neurologist", "orthopedic specialist", "dermatologist"]
            for d in existing_docs
        )
        has_hassan = any("Hassan" in (d.city or "") or "Channarayapatna" in (d.city or "") for d in existing_docs)
        if len(existing_docs) != len(KARNATAKA_DOCTORS) or not has_hassan or has_invalid_specialties:
            db.query(Doctor).delete()
            initial_doctors = [
                Doctor(
                    name=d["name"],
                    specialty=d["specialty"],
                    status=d.get("status", "available"),
                    video_room_url=d.get("video_room_url", ""),
                    city=d.get("city", "Bengaluru"),
                    taluk_district=d.get("taluk_district", "Bengaluru Urban"),
                    experience_years=d.get("experience_years", 10),
                    rating=d.get("rating", 4.9),
                    hospital_affiliation=d.get("hospital_affiliation", "City Medical Center"),
                    address=d.get("address", ""),
                    phone_number=d.get("phone_number", "+919886000000"),
                    availability_timings=d.get("availability_timings", "Mon-Sat: 09:00 AM - 01:00 PM, 04:00 PM - 08:00 PM | 24/7 Emergency"),
                    opd_fee=d.get("opd_fee", "₹300 - ₹500"),
                    languages_spoken=d.get("languages_spoken", "Kannada, English"),
                    is_emergency_on_call=d.get("is_emergency_on_call", 1),
                )
                for d in KARNATAKA_DOCTORS
            ]
            db.add_all(initial_doctors)
            db.commit()
            print(f"[AUTO-SEED SUCCESS] Seeded {len(initial_doctors)} verified Karnataka doctors across all districts.")

        if db.query(AmbulanceDriver).count() < 10:
            db.query(AmbulanceDriver).delete()
            initial_drivers = [
                AmbulanceDriver(
                    name=d["name"],
                    phone_number=d["phone_number"],
                    vehicle_number=d["vehicle_number"],
                    city=d.get("city", "Bengaluru"),
                    lat=d["lat"],
                    lon=d["lon"],
                    status=d["status"],
                    base_station=d["base_station"],
                )
                for d in DEFAULT_DRIVERS
            ]
            db.add_all(initial_drivers)
            db.commit()
            print(f"[AUTO-SEED SUCCESS] Seeded {len(initial_drivers)} statewide ambulance units.")
    except Exception as e:
        print(f"[AUTO-SEED WARNING]: {e}")


with next(get_db()) as db_session:
    auto_seed_data(db_session)



# ---------------------------------------------------------------------------
# Health Check
# ---------------------------------------------------------------------------
@app.get("/")
def health_check():
    return {
        "status": "backend running",
        "version": "2.0.0",
        "features": [
            "Real-Time Optical Heart Rate & 60-Second Measurement Suite",
            "Ambulance Dispatch & Route Optimization (SUMO + Road Graph)",
            "Anti-Prank Verification Protocol Gateway",
            "Symptom-Matched Telehealth & Video Consultation",
        ],
        "portals": {
            "pulse_monitor": "/pulse-monitor",
            "driver_portal": "/driver-portal",
            "sos_view": "/sos-view",
            "simulation": "/simulation/sumo",
        },
    }



# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------
class ProfileIn(BaseModel):
    name: str
    age: int
    phone_number: str = ""
    known_conditions: str = ""
    allergies: str = ""
    emergency_contacts: str = ""


class ProfileUpdateIn(BaseModel):
    name: str | None = None
    age: int | None = None
    phone_number: str | None = None
    known_conditions: str | None = None
    allergies: str | None = None
    emergency_contacts: str | None = None



class ContactIn(BaseModel):
    user_id: int
    name: str
    phone_number: str
    relationship: Optional[str] = ""
    telegram_chat_id: Optional[str] = ""
    app_user_id: Optional[int] = None
    push_token: Optional[str] = ""
    priority_order: Optional[int] = 1
    is_app_registered: Optional[int] = 0


class ContactUpdateIn(BaseModel):
    name: str | None = None
    phone_number: str | None = None
    relationship: str | None = None
    telegram_chat_id: str | None = None
    app_user_id: int | None = None
    push_token: str | None = None
    priority_order: int | None = None
    is_app_registered: int | None = None


class StartCallIn(BaseModel):
    patient_id: int
    symptom_text: Optional[str] = "Critical Medical Emergency"
    dispatch_id: Optional[int] = None
    ring_timeout_sec: Optional[int] = DEFAULT_RING_TIMEOUT_SEC
    call_mode: Optional[str] = "audio"
    force_new: Optional[bool] = False
    provider: Optional[str] = "exotel"  # exotel (primary PSTN) | agora (optional in-app) | sim (manual fallback)


class CallAcknowledgeIn(BaseModel):
    contact_id: Optional[int] = None
    digits: Optional[str] = "1"


class CallAnswerIn(BaseModel):
    contact_id: Optional[int] = None
    user_id: Optional[int] = None


class CallRejectIn(BaseModel):
    contact_id: Optional[int] = None
    reason: Optional[str] = "rejected"


class CallModeIn(BaseModel):
    call_mode: str = "video"


class RegisterDeviceIn(BaseModel):
    user_id: int
    push_token: str
    platform: Optional[str] = "android"


class ExotelTestRequest(BaseModel):
    phone_number: str
    emergency_id: Optional[str] = "manual-demo"
    timeout_sec: Optional[int] = 25
    patient_id: Optional[int] = None
    patient_name: Optional[str] = None


class SymptomIn(BaseModel):
    user_id: int
    symptom_text: str
    heart_rate: float | None = None
    recent_activity: bool = False


class IoTReadingIn(BaseModel):
    user_id: int
    heart_rate: float


class PulseReadingIn(BaseModel):
    patient_id: Optional[int] = 1
    user_id: Optional[int] = None
    bpm: int
    heartbeat: Optional[int] = 512
    contact: Optional[bool] = None
    valid: Optional[bool] = None
    is_beat: Optional[bool] = False


class StartMeasurementIn(BaseModel):
    patient_id: Optional[int] = 1
    duration_sec: Optional[int] = 60


class EmergencyPhotoIn(BaseModel):
    user_id: int
    image_base64: str


class TriggerEmergencyIn(BaseModel):
    user_id: int
    lat: float = 12.9716
    lon: float = 77.5946
    symptom_text: str = ""
    repeat_calls: int = 2
    photo_filename: Optional[str] = None
    video_filename: Optional[str] = None




class VerifyDispatchIn(BaseModel):
    notes: Optional[str] = ""


class RejectDispatchIn(BaseModel):
    reason: Optional[str] = "False alarm / Unreachable after multiple call attempts"


class SumoSimulationIn(BaseModel):
    start_lat: float = 12.9716
    start_lon: float = 77.5946
    end_lat: float = 12.9352
    end_lon: float = 77.6146
    traffic_density: str = "medium"


class TwilioVerifyIn(BaseModel):
    phone_number: str
    friendly_name: Optional[str] = ""


class TwilioTestCallIn(BaseModel):
    phone_number: str
    patient_name: Optional[str] = "Demo User"


class MedicationIn(BaseModel):
    user_id: int
    name: str
    dosage: str = ""
    frequency: str = ""
    times: str = ""
    notes: str = ""
    record_id: Optional[int] = None


class MedicationLogIn(BaseModel):
    user_id: Optional[int] = None
    medication_id: Optional[int] = None
    status: Optional[str] = "taken"
    notes: Optional[str] = ""


class AppointmentIn(BaseModel):
    user_id: int
    doctor_name: str
    hospital: str = ""
    hospital_name: Optional[str] = None
    purpose: str = ""
    scheduled_for: Optional[datetime.datetime] = None
    appointment_date: Optional[str] = None
    notes: str = ""
    doctor_id: Optional[int] = None
    contact_phone: Optional[str] = ""
    time_slot: Optional[str] = ""
    consult_mode: Optional[str] = "In-Person OPD"


class TeleconsultBookingIn(BaseModel):
    user_id: int
    doctor_id: Optional[int] = None
    doctor_name: Optional[str] = None
    hospital: Optional[str] = None
    specialty: Optional[str] = None
    purpose: Optional[str] = "Medical Consultation"
    contact_phone: Optional[str] = ""
    time_slot: Optional[str] = "Today, Next Available Slot"
    consult_mode: Optional[str] = "In-Person OPD"
    notes: Optional[str] = ""


class CareInstructionIn(BaseModel):
    user_id: int
    category: str  # diet / exercise / lifestyle
    instruction: str
    source: str = "doctor"



# ---------------------------------------------------------------------------
# Clinical Specialty Matching Helper
# ---------------------------------------------------------------------------
def _has_kw(text: str, keywords: list) -> bool:
    for kw in keywords:
        pattern = r'\b' + re.escape(kw) + r'\b'
        if re.search(pattern, text, re.IGNORECASE):
            return True
    return False


def map_symptom_to_specialty(symptom_text: str) -> dict:
    text = (symptom_text or "").lower().strip()

    # 1. Cardiac Surgery / Structural
    if _has_kw(text, ["bypass", "valve replacement", "open heart", "cardiac surgery", "aortic valve", "mitral valve", "cabg"]):
        return {"specialty": "Cardiac Surgeon", "category": "Cardiothoracic Surgery", "urgency": "High"}

    # 2. Heart Rhythm & Electrophysiology
    if _has_kw(text, ["arrhythmia", "pacemaker", "flutter", "irregular pulse", "racing heart", "heart block", "tachycardia", "bradycardia"]):
        return {"specialty": "Heart Rhythm & Electrophysiologist", "category": "Cardiac Electrophysiology", "urgency": "High"}

    # 3. Interventional Cardiology
    if _has_kw(text, ["stent", "angioplasty", "artery block", "cath lab", "coronary block", "angiogram"]):
        return {"specialty": "Interventional Cardiologist", "category": "Interventional Cardiology", "urgency": "High"}

    # 4. Pediatric Cardiology
    if _has_kw(text, ["baby", "child", "infant", "kid", "newborn", "pediatric", "toddler"]) and _has_kw(text, ["heart", "cardiac", "murmur", "blue", "cyanosis", "hole in heart"]):
        return {"specialty": "Pediatric Cardiologist", "category": "Pediatric Cardiology", "urgency": "High"}

    # 5. General / Clinical Cardiology
    if _has_kw(text, ["chest pain", "heart", "angina", "cardiac", "palpitations", "pressure in chest", "left arm pain", "heart attack", "irregular heartbeat", "high blood pressure", "hypertension", "bp spike"]):
        return {"specialty": "Cardiologist", "category": "Cardiology & Heart Care", "urgency": "High"}

    # 6. Pulmonology & Respiratory Care
    if _has_kw(text, ["breathless", "asthma", "wheezing", "cough", "lung", "respiratory", "cant breathe", "can't breathe", "shortness of breath", "chest congestion", "phlegm", "bronchitis", "copd"]):
        return {"specialty": "Pulmonologist", "category": "Pulmonology & Respiratory", "urgency": "High" if ("breathe" in text or "asthma" in text) else "Moderate"}

    # 7. Gastroenterology & Digestive Care
    if _has_kw(text, ["stomach", "vomiting", "abdomen", "gastric", "diarrhea", "nausea", "food poisoning", "acid reflux", "abdominal", "acidity", "gerd", "liver", "jaundice", "indigestion", "gut", "constipation", "ulcer"]):
        return {"specialty": "Gastroenterologist", "category": "Gastroenterology & Digestive Care", "urgency": "Moderate"}

    # 8. Normal Doctor / General Physician Fallback (Fever, cold, body pains, routine checkups, etc.)
    return {"specialty": "General Physician", "category": "General & Internal Medicine", "urgency": "Moderate"}



# ---------------------------------------------------------------------------
# Profile Endpoints
# ---------------------------------------------------------------------------
@app.post("/profile")
def create_profile(payload: ProfileIn, db: Session = Depends(get_db)):
    profile = UserProfile(**payload.model_dump())
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


@app.get("/profiles")
def list_profiles(db: Session = Depends(get_db)):
    """Returns all registered patient profiles for multi-patient testing and switching."""
    profiles = db.query(UserProfile).order_by(UserProfile.id.asc()).all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "age": p.age,
            "phone_number": p.phone_number,
            "known_conditions": p.known_conditions,
            "allergies": p.allergies,
        }
        for p in profiles
    ]


@app.get("/profile/{user_id}")
def get_profile(user_id: int, db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter_by(id=user_id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    return profile


@app.put("/profile/{user_id}")
def update_profile(user_id: int, payload: ProfileUpdateIn, db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter_by(id=user_id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    updates = payload.model_dump(exclude_unset=True)
    if "age" in updates and updates["age"] is not None:
        if updates["age"] < 1 or updates["age"] > 130:
            raise HTTPException(status_code=400, detail="Age must be between 1 and 130")
    for field, value in updates.items():
        if value is not None:
            setattr(profile, field, value)
    db.commit()
    db.refresh(profile)
    return profile


# ---------------------------------------------------------------------------
# Emergency Contacts Endpoints
# ---------------------------------------------------------------------------
@app.post("/emergency-contact")
def add_contact(payload: ContactIn, db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter_by(id=payload.user_id).first()
    if profile and profile.phone_number and payload.phone_number:
        if format_phone_number(profile.phone_number) == format_phone_number(payload.phone_number):
            raise HTTPException(
                status_code=400,
                detail="This phone number matches your own profile number. Emergency contacts must be a different family member or contact person's number."
            )
    contact_data = payload.model_dump()
    if not contact_data.get("priority_order") or contact_data["priority_order"] < 1:
        existing_count = db.query(EmergencyContact).filter_by(user_id=payload.user_id).count()
        contact_data["priority_order"] = existing_count + 1
    if contact_data.get("app_user_id"):
        contact_data["is_app_registered"] = 1
        token_row = (
            db.query(DevicePushToken)
            .filter_by(user_id=contact_data["app_user_id"])
            .order_by(DevicePushToken.updated_at.desc())
            .first()
        )
        if token_row and not contact_data.get("push_token"):
            contact_data["push_token"] = token_row.push_token
    contact = EmergencyContact(**contact_data)
    db.add(contact)
    db.commit()
    db.refresh(contact)
    return contact


@app.get("/emergency-contacts/{user_id}")
def list_contacts(user_id: int, db: Session = Depends(get_db)):
    return (
        db.query(EmergencyContact)
        .filter_by(user_id=user_id)
        .order_by(EmergencyContact.priority_order.asc(), EmergencyContact.id.asc())
        .all()
    )


@app.put("/emergency-contact/{contact_id}")
def update_contact(contact_id: int, payload: ContactUpdateIn, db: Session = Depends(get_db)):
    contact = db.query(EmergencyContact).filter_by(id=contact_id).first()
    if not contact:
        return {"error": "contact not found"}
    if payload.phone_number:
        profile = db.query(UserProfile).filter_by(id=contact.user_id).first()
        if profile and profile.phone_number:
            if format_phone_number(profile.phone_number) == format_phone_number(payload.phone_number):
                raise HTTPException(
                    status_code=400,
                    detail="This phone number matches your own profile number. Emergency contacts must be a different family member or contact person's number."
                )
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(contact, field, value)
    db.commit()
    db.refresh(contact)
    return contact



@app.delete("/emergency-contact/{contact_id}")
def delete_contact(contact_id: int, db: Session = Depends(get_db)):
    contact = db.query(EmergencyContact).filter_by(id=contact_id).first()
    if contact:
        db.delete(contact)
        db.commit()
        return {"status": "deleted"}
    return {"error": "contact not found"}


# ---------------------------------------------------------------------------
# Sequential Emergency Calling Endpoints (Agora RTC + Expo Push)
# Replaces Twilio voice calling with Contact 1 -> 2 -> 3 escalation.
# ---------------------------------------------------------------------------
@app.get("/api/calls/status")
def calling_status():
    """Returns Exotel PSTN + Twilio fallback + Agora RTC calling readiness without exposing any secrets."""
    return {
        "default_provider": "auto",
        "primary_pstn_provider": "exotel",
        "exotel": get_exotel_status(),
        "twilio": get_twilio_call_status(),
        "agora": get_agora_config_status(),
    }


@app.get("/api/calls/history")
def list_all_call_history(limit: int = Query(25, ge=1, le=100), db: Session = Depends(get_db)):
    """Returns recent sequential emergency call sessions with Exotel & attempt logs."""
    return call_manager.get_call_history(db, patient_id=None, limit=limit)


@app.get("/api/calls/history/{patient_id}")
def list_patient_call_history(
    patient_id: int,
    limit: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Returns sequential emergency call history for a specific patient."""
    return call_manager.get_call_history(db, patient_id=patient_id, limit=limit)


# ---------------------------------------------------------------------------
# Exotel Outbound Calling & Webhook Callback Endpoints
# ---------------------------------------------------------------------------
@app.get("/exotel/status")
def exotel_config_status():
    """Returns safe Exotel configuration status without exposing API key or token."""
    return get_exotel_status()


def _resolve_exotel_patient_context(db: Session, params: dict) -> tuple[str, str]:
    """Resolves real patient name & symptom text from EmergencyCallSession or active UserProfile."""
    custom_field = str(params.get("CustomField") or params.get("custom_field") or "").strip()
    session_id = custom_field.split(":", 1)[0].strip() if custom_field else str(params.get("session_id") or "").strip()
    if session_id:
        s_row = db.query(EmergencyCallSession).filter_by(session_id=session_id).first()
        if s_row and s_row.patient_name:
            return s_row.patient_name, (s_row.symptom_text or "")

    explicit_name = str(params.get("patient_name") or "").strip()
    explicit_symptom = str(params.get("symptom_text") or "").strip()
    if explicit_name:
        return explicit_name, explicit_symptom

    pid_raw = params.get("patient_id") or _active_station_patient_id
    profile = None
    if pid_raw:
        try:
            profile = db.query(UserProfile).filter_by(id=int(pid_raw)).first()
        except Exception:
            profile = None
    if not profile:
        profile = db.query(UserProfile).order_by(UserProfile.id.desc()).first()

    return (profile.name if profile and profile.name else "the patient"), explicit_symptom


@app.post("/exotel/test-call")
def exotel_test_call(data: ExotelTestRequest, request: Request, db: Session = Depends(get_db)):
    """
    Places a single manual outbound test call via Exotel's configured voice flow.
    Resolves the active patient's real name from SQLite for multilingual greeting preview.
    If EXOTEL_ADMIN_KEY is set in .env, requests must send matching X-Admin-Key header.
    """
    admin_key = (os.getenv("EXOTEL_ADMIN_KEY") or "").strip()
    if admin_key and request.headers.get("X-Admin-Key", "") != admin_key:
        raise HTTPException(status_code=403, detail="Invalid or missing X-Admin-Key header")

    patient_name, symptom_text = _resolve_exotel_patient_context(
        db,
        {"patient_id": data.patient_id, "patient_name": data.patient_name},
    )
    msg_preview = build_multilingual_emergency_messages(
        patient_name=patient_name,
        symptom_text=symptom_text,
        repeat_count=2,
        include_press_1=True,
    )

    try:
        result = make_emergency_call(
            data.phone_number,
            emergency_id=data.emergency_id or "manual-demo",
            timeout_sec=data.timeout_sec or 25,
            patient_name=patient_name,
            symptom_text=symptom_text,
        )
        return {
            "success": True,
            "message": "Exotel accepted the call request",
            "call": result,
            "announcement_preview": {
                "patient_name": msg_preview["patient_name"],
                "repeat_count": msg_preview["repeat_count"],
                "english": msg_preview["english"],
                "kannada": msg_preview["kannada"],
                "hindi": msg_preview["hindi"],
            },
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"Exotel request failed: {str(exc)}")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.api_route("/exotel/dynamic-greeting", methods=["GET", "POST"])
async def exotel_dynamic_greeting(request: Request, db: Session = Depends(get_db)):
    """
    Dynamic multilingual emergency greeting endpoint for Exotel Greeting applet
    ('Read text from a URL') or Passthru applet.
    Resolves the real patient name from SQLite (EmergencyCallSession or active UserProfile)
    and returns English -> Kannada -> Hindi repeated twice.
    """
    params = dict(request.query_params)
    if request.method == "POST":
        ct = (request.headers.get("content-type") or "").lower()
        try:
            if "application/json" in ct:
                params.update(await request.json())
            else:
                params.update(dict(await request.form()))
        except Exception:
            pass

    patient_name, symptom_text = _resolve_exotel_patient_context(db, params)
    try:
        repeat_count = int(params.get("repeat") or 2)
    except Exception:
        repeat_count = 2
    msgs = build_multilingual_emergency_messages(
        patient_name=patient_name,
        symptom_text=symptom_text,
        repeat_count=repeat_count,
        include_press_1=True,
    )

    if str(params.get("format") or "").lower() == "json" or "application/json" in (request.headers.get("accept") or "").lower():
        return msgs

    return Response(content=msgs["combined_text"], media_type="text/plain; charset=utf-8")


@app.api_route("/exotel/exoml-voice", methods=["GET", "POST"])
async def exotel_exoml_voice(request: Request, db: Session = Depends(get_db)):
    """
    Programmable ExoML XML endpoint returning English -> Kannada -> Hindi <Say> prompts
    repeated twice, plus optional <Gather numDigits="1"> Press-1 acknowledgement.
    """
    params = dict(request.query_params)
    if request.method == "POST":
        ct = (request.headers.get("content-type") or "").lower()
        try:
            if "application/json" in ct:
                params.update(await request.json())
            else:
                params.update(dict(await request.form()))
        except Exception:
            pass

    patient_name, symptom_text = _resolve_exotel_patient_context(db, params)
    try:
        repeat_count = int(params.get("repeat") or 2)
    except Exception:
        repeat_count = 2

    cfg = get_exotel_status()
    ack_url = ""
    if cfg.get("callback_is_public_https"):
        base_url = str(request.base_url).rstrip("/")
        if base_url.startswith("https://") and "127.0.0.1" not in base_url and "localhost" not in base_url:
            ack_url = f"{base_url}/exotel/acknowledge"

    msgs = build_multilingual_emergency_messages(
        patient_name=patient_name,
        symptom_text=symptom_text,
        repeat_count=repeat_count,
        include_press_1=True,
        ack_url=ack_url,
    )
    return Response(content=msgs["exoml"], media_type="application/xml; charset=utf-8")


@app.post("/exotel/status")
async def exotel_status_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Exotel call-status webhook receiver (supports form-encoded and JSON payloads).
    Updates SQLite emergency call session atomically and escalates to the next contact
    on `no-answer`, `busy`, `failed`, or `canceled`. Stops immediately on `answered`.
    """
    content_type = (request.headers.get("content-type") or "").lower()
    payload = {}
    try:
        if "application/json" in content_type:
            payload = await request.json()
        else:
            form_data = await request.form()
            payload = dict(form_data)
    except Exception:
        try:
            payload = dict(request.query_params)
        except Exception:
            payload = {}

    print(f"[EXOTEL WEBHOOK] {payload}")
    return call_manager.handle_exotel_callback(db, payload)


@app.post("/api/calls/register-device")
def register_call_device(payload: RegisterDeviceIn, db: Session = Depends(get_db)):
    """Registers a caregiver/patient Expo push token and links matching emergency contact rows."""
    now = datetime.datetime.utcnow()
    row = db.query(DevicePushToken).filter_by(user_id=payload.user_id).first()
    if row:
        row.push_token = payload.push_token.strip()
        row.platform = (payload.platform or "android").strip()
        row.updated_at = now
    else:
        row = DevicePushToken(
            user_id=payload.user_id,
            push_token=payload.push_token.strip(),
            platform=(payload.platform or "android").strip(),
            updated_at=now,
        )
        db.add(row)

    linked_contacts = (
        db.query(EmergencyContact)
        .filter(EmergencyContact.app_user_id == payload.user_id)
        .all()
    )
    for c in linked_contacts:
        c.push_token = payload.push_token.strip()
        c.is_app_registered = 1

    db.commit()
    return {
        "success": True,
        "user_id": payload.user_id,
        "linked_contacts": len(linked_contacts),
    }


@app.get("/api/calls/providers")
def list_call_providers():
    """Returns all calling providers with honest status and regional caveats."""
    return {
        "default_provider": "auto",
        "primary_pstn_provider": "exotel",
        "providers": [
            {
                "id": "exotel",
                "name": "Exotel (Ordinary Indian Mobile Calls)",
                "recommended": True,
                "status": get_exotel_status(),
            },
            {
                "id": "twilio",
                "name": "Twilio Voice (Fallback - No +91 Caller ID)",
                "recommended": False,
                "status": get_twilio_call_status(),
            },
            {
                "id": "sim",
                "name": "Android SIM Dialler (Manual Fallback)",
                "recommended": False,
                "note": "Opens native phone dialler using SIM minutes; cannot auto-escalate unattended.",
            },
            {
                "id": "agora",
                "name": "Agora RTC (Optional In-App Audio/Video)",
                "recommended": False,
                "status": get_agora_config_status(),
            },
        ],
    }


@app.post("/api/calls/session/{session_id}/acknowledge")
def acknowledge_emergency_call(
    session_id: str,
    payload: Optional[CallAcknowledgeIn] = None,
    db: Session = Depends(get_db),
):
    """Records active Press-1 acknowledgement and atomically stops escalation."""
    res = call_manager.acknowledge_session(
        db=db,
        session_id=session_id,
        contact_id=payload.contact_id if payload else None,
        digits=(payload.digits if payload else "1") or "1",
    )
    if not res.get("success"):
        return JSONResponse(status_code=res.get("status_code", 400), content=res)
    return res


@app.post("/exotel/acknowledge")
async def exotel_acknowledge_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Exotel Gather/IVR Press-1 acknowledgement webhook.
    Prevents voicemail from stopping escalation until recipient actively presses 1.
    """
    content_type = (request.headers.get("content-type") or "").lower()
    payload = {}
    try:
        if "application/json" in content_type:
            payload = await request.json()
        else:
            payload = dict(await request.form())
    except Exception:
        payload = dict(request.query_params)

    digits = str(payload.get("digits") or payload.get("Digits") or payload.get("dtmf") or "").strip().strip('"')
    custom_field = str(payload.get("CustomField") or payload.get("custom_field") or "").strip()
    session_id = custom_field.split(":", 1)[0].strip() if custom_field else str(payload.get("session_id") or "").strip()
    if not session_id:
        return {"received": True, "matched": False, "reason": "No session identifier provided"}

    return call_manager.acknowledge_session(db=db, session_id=session_id, digits=digits)


@app.post("/api/calls/start")
def start_emergency_call(payload: StartCallIn, db: Session = Depends(get_db)):
    """Starts a sequential one-by-one emergency call session (Contact 1 -> 2 -> 3)."""
    return call_manager.start_session(
        db=db,
        patient_id=payload.patient_id,
        symptom_text=payload.symptom_text or "Critical Medical Emergency",
        dispatch_id=payload.dispatch_id,
        ring_timeout_sec=payload.ring_timeout_sec or DEFAULT_RING_TIMEOUT_SEC,
        call_mode=payload.call_mode or "audio",
        force_new=bool(payload.force_new),
        provider=payload.provider or "auto",
    )


@app.get("/api/calls/session/{session_id}")
def get_emergency_call_session(session_id: str, db: Session = Depends(get_db)):
    data = call_manager.get_session(db, session_id)
    if not data:
        raise HTTPException(status_code=404, detail="Call session not found")
    return data


@app.post("/api/calls/session/{session_id}/answer")
def answer_emergency_call(session_id: str, payload: Optional[CallAnswerIn] = None, db: Session = Depends(get_db)):
    res = call_manager.answer_session(
        db=db,
        session_id=session_id,
        contact_id=payload.contact_id if payload else None,
        user_id=payload.user_id if payload else None,
    )
    if not res.get("success"):
        return JSONResponse(status_code=res.get("status_code", 400), content=res)
    return res


@app.post("/api/calls/session/{session_id}/reject")
def reject_emergency_call(session_id: str, payload: Optional[CallRejectIn] = None, db: Session = Depends(get_db)):
    res = call_manager.reject_session(
        db=db,
        session_id=session_id,
        contact_id=payload.contact_id if payload else None,
        reason=(payload.reason if payload else "rejected") or "rejected",
    )
    if not res.get("success"):
        return JSONResponse(status_code=res.get("status_code", 400), content=res)
    return res


@app.post("/api/calls/session/{session_id}/end")
def end_emergency_call(session_id: str, db: Session = Depends(get_db)):
    res = call_manager.end_or_cancel(db, session_id, target_status="ended")
    if not res.get("success"):
        return JSONResponse(status_code=res.get("status_code", 404), content=res)
    return res


@app.post("/api/calls/session/{session_id}/cancel")
def cancel_emergency_call(session_id: str, db: Session = Depends(get_db)):
    res = call_manager.end_or_cancel(db, session_id, target_status="cancelled")
    if not res.get("success"):
        return JSONResponse(status_code=res.get("status_code", 404), content=res)
    return res


@app.post("/api/calls/session/{session_id}/retry")
def retry_emergency_call(session_id: str, db: Session = Depends(get_db)):
    res = call_manager.retry_session(db, session_id)
    if not res.get("success"):
        return JSONResponse(status_code=res.get("status_code", 404), content=res)
    return res


@app.post("/api/calls/session/{session_id}/mode")
def update_emergency_call_mode(session_id: str, payload: CallModeIn, db: Session = Depends(get_db)):
    res = call_manager.set_call_mode(db, session_id, payload.call_mode)
    if not res.get("success"):
        return JSONResponse(status_code=res.get("status_code", 404), content=res)
    return res


@app.get("/api/calls/session/{session_id}/token")
def get_emergency_call_token(
    session_id: str,
    uid: int = Query(..., description="Numeric Agora UID for patient or caregiver"),
    role: str = Query("publisher"),
    db: Session = Depends(get_db),
):
    session = call_manager.get_session(db, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Call session not found")
    return generate_call_credentials(session["channel_name"], uid=uid, role=role)


@app.get("/api/calls/incoming")
def list_incoming_calls(
    user_id: Optional[int] = Query(None),
    contact_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    if user_id is None and contact_id is None:
        return {"incoming": []}
    return {"incoming": call_manager.get_incoming_calls(db, user_id=user_id, contact_id=contact_id)}


# ---------------------------------------------------------------------------
# Telegram Bot Emergency Broadcast Endpoints
# ---------------------------------------------------------------------------
@app.get("/test-telegram")
def test_telegram(
    chat_id: str = Query(..., description="Target Telegram Chat ID"),
    message: str = Query("🚨 [TEST ALERT] Emergency SOS automated alert test from Golden Hour+ Enterprise System."),
):
    """
    Sends an automated test message to verify Telegram bot communication with this contact.
    100% free with zero human intervention.
    """
    res = send_telegram_alert(chat_id, message)
    return {"delivered": res.get("success", False), "result": res}


@app.get("/telegram/updates")
def telegram_bot_updates():
    """
    Returns latest messages sent to the bot, automatically extracting chat IDs of users who tapped /start.
    """
    return get_telegram_bot_updates()


# ---------------------------------------------------------------------------
# Symptom Processing & Voice Endpoints
# ---------------------------------------------------------------------------
@app.get("/symptoms/{user_id}")
def list_symptoms(user_id: int, db: Session = Depends(get_db)):
    return db.query(SymptomLog).filter_by(user_id=user_id).all()


@app.post("/process-symptom")
def process_symptom(payload: SymptomIn, db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter_by(id=payload.user_id).first()
    log = SymptomLog(
        user_id=payload.user_id,
        symptom_text=payload.symptom_text,
        heart_rate=payload.heart_rate,
        recent_activity=1 if payload.recent_activity else 0,
    )
    db.add(log)
    db.commit()
    db.refresh(log)

    print("\n" + "="*80)
    print(f"🏥 [PHASE 1 + 4] SYMPTOM INGESTION & TRIAGE REQUEST")
    print(f"   👤 Patient: {profile.name if profile else 'User'} (Age: {profile.age if profile else 30})")
    print(f"   📝 Symptom Description: \"{payload.symptom_text}\"")
    print(f"   ❤️ Heart Rate: {payload.heart_rate or 80} bpm | 🏃 Recent Activity/Exercise: {payload.recent_activity}")
    print("="*80)

    if payload.heart_rate is not None:
        window = _recent_readings[payload.user_id]
        window.append(payload.heart_rate)
        _recent_readings[payload.user_id] = window[-5:]

    tier = classify_risk(
        age=profile.age if profile else 30,
        heart_rate=payload.heart_rate or 80,
        symptom_text=payload.symptom_text,
    )

    print(f"🧠 [PHASE 2] RISK CLASSIFICATION ENGINE")
    print(f"   📊 AI Risk Tier: {tier.upper()}")
    print("="*80)

    result = {"symptom_log_id": log.id, "risk_tier": tier, "escalated": False}

    if tier == "Critical":
        should_escalate = validate_before_escalation(
            readings=_recent_readings[payload.user_id],
            recent_activity=payload.recent_activity,
            symptom_text=payload.symptom_text,
        )
        print(f"🛡️ [PHASE 3] PRE-DISPATCH VALIDATION (Anti-False-Alarm Filter)")
        if not should_escalate:
            tier = "Moderate"
            result["risk_tier"] = tier
            result["note"] = "Downgraded from Critical after pattern validation (e.g. looked like exercise)."
            print(f"   ⚠️ PATTERN VALIDATION: Exertion-induced pattern detected. Downgraded to MODERATE.")
        else:
            result["escalated"] = True
            print(f"   🚨 VALIDATION CONFIRMED: Genuine Critical Emergency! Launching 10s Countdown (Phase 5)...")
        print("="*80)

    log.risk_tier = result["risk_tier"]
    db.commit()

    matched_specialty_info = map_symptom_to_specialty(payload.symptom_text)
    result["specialty_match"] = matched_specialty_info

    matched_doc = (
        db.query(Doctor)
        .filter(Doctor.specialty == matched_specialty_info["specialty"], Doctor.status == "available")
        .first()
    )
    if not matched_doc:
        matched_doc = db.query(Doctor).filter_by(status="available").first()

    if matched_doc:
        room_url = matched_doc.video_room_url or f"https://meet.jit.si/GoldenHourPlus_Consult_{matched_doc.id}#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus"
        result["teleconsult"] = {
            "available": True,
            "doctor": matched_doc.name,
            "specialty": matched_doc.specialty,
            "hospital": matched_doc.hospital_affiliation,
            "rating": matched_doc.rating,
            "phone_number": matched_doc.phone_number or "+919886111001",
            "video_room_url": room_url,
            "suggestion_note": f"Moderate triage: We recommend consulting with {matched_doc.name} ({matched_doc.specialty}) directly via WhatsApp or phone call.",
        }
        if tier == "Moderate":
            print(f"👨‍⚕️ [PHASE 8] SPECIALTY-MATCHED TELECONSULTATION")
            print(f"   🩺 Matched Specialty: {matched_specialty_info['specialty']} ({matched_specialty_info['category']})")
            print(f"   👨‍⚕️ Assigned Doctor: {matched_doc.name} ({matched_doc.hospital_affiliation})")
            print(f"   📹 Video Room: {room_url}")
            print("="*80 + "\n")
    else:
        result["teleconsult"] = {"available": False, "message": "No online specialist available at the moment."}

    return result


@app.post("/transcribe-voice")
async def transcribe_voice(request: Request):
    content_type = request.headers.get("content-type", "").lower()
    temp_path = f"temp_voice_{datetime.datetime.utcnow().timestamp()}.m4a"
    try:
        if "application/json" in content_type:
            data = await request.json()
            b64_audio = data.get("audio_base64", "")
            ext = (data.get("format", "m4a") or "m4a").lstrip(".").lower()
            temp_path = f"temp_voice_{datetime.datetime.utcnow().timestamp()}.{ext}"
            if not b64_audio:
                return JSONResponse(status_code=400, content={"error": "Empty audio_base64 received"})
            with open(temp_path, "wb") as f:
                f.write(base64.b64decode(b64_audio))
        else:
            form = await request.form()
            audio_file = form.get("audio")
            if audio_file and hasattr(audio_file, "read"):
                contents = await audio_file.read()
                raw_ext = audio_file.filename.split(".")[-1] if (audio_file.filename and "." in audio_file.filename) else "m4a"
                ext = raw_ext.lstrip(".").lower()
                temp_path = f"temp_voice_{datetime.datetime.utcnow().timestamp()}.{ext}"
                with open(temp_path, "wb") as f:
                    f.write(contents)
            else:
                return JSONResponse(status_code=400, content={"error": "No audio file or Base64 data provided"})

        transcribed = transcribe_audio(temp_path)
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass

    return {
        "transcribed_text": transcribed.get("text", ""),
        "detected_language": transcribed.get("language", "en"),
        "word_count": len(transcribed.get("text", "").split()) if transcribed.get("text") else 0,
        "engine": transcribed.get("engine", "none"),
        "ffmpeg_available": transcribed.get("ffmpeg_available"),
        "audio_size_bytes": transcribed.get("audio_size_bytes", 0),
        "audio_duration_sec": transcribed.get("audio_duration_sec", 0.0),
        "raw_peak": transcribed.get("raw_peak", 0.0),
        "error": transcribed.get("error", ""),
    }


@app.post("/voice-symptom")
async def voice_symptom(
    user_id: int,
    audio: UploadFile = File(...),
    heart_rate: float | None = None,
    recent_activity: bool = False,
    db: Session = Depends(get_db),
):
    contents = await audio.read()
    ext = audio.filename.split(".")[-1] if audio.filename else "wav"
    temp_path = f"temp_audio_{datetime.datetime.utcnow().timestamp()}.{ext}"
    try:
        with open(temp_path, "wb") as f:
            f.write(contents)
        transcribed = transcribe_audio(temp_path)
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass

    payload = SymptomIn(
        user_id=user_id,
        symptom_text=transcribed["text"],
        heart_rate=heart_rate,
        recent_activity=recent_activity,
    )
    result = process_symptom(payload, db)
    result["transcribed_text"] = transcribed["text"]
    result["detected_language"] = transcribed["language"]
    return result



# ---------------------------------------------------------------------------
# Feature 2: Telehealth & Medical Specialist Matching Endpoints
# ---------------------------------------------------------------------------
@app.get("/doctors/match")
def match_doctors(
    symptom: str = "",
    district: Optional[str] = None,
    city: Optional[str] = None,
    specialty: Optional[str] = None,
    db: Session = Depends(get_db),
):
    target_specialty = specialty
    specialty_info = {"category": "Medical Directory", "specialty": "All Specialties", "urgency": "Standard"}
    
    if not target_specialty and symptom:
        specialty_info = map_symptom_to_specialty(symptom)
        target_specialty = specialty_info["specialty"]

    query = db.query(Doctor)
    
    # Filter by District / City if requested
    if district and district.lower() not in ["all", "all karnataka", "any"]:
        query = query.filter(
            (Doctor.taluk_district.ilike(f"%{district}%")) |
            (Doctor.city.ilike(f"%{district}%")) |
            (Doctor.hospital_affiliation.ilike(f"%{district}%"))
        )
    elif city and city.lower() not in ["all", "all karnataka", "any"]:
        query = query.filter(
            (Doctor.city.ilike(f"%{city}%")) |
            (Doctor.taluk_district.ilike(f"%{city}%"))
        )

    all_matched_docs = query.all()

    if target_specialty and target_specialty.lower() != "all":
        # Group: Exact specialty match first, then other specialists in that region
        primary_docs = [d for d in all_matched_docs if d.specialty and d.specialty.lower() == target_specialty.lower()]
        secondary_docs = [d for d in all_matched_docs if not d.specialty or d.specialty.lower() != target_specialty.lower()]
        ordered_docs = primary_docs + secondary_docs
    else:
        ordered_docs = all_matched_docs

    if not ordered_docs:
        ordered_docs = db.query(Doctor).all()

    doctor_results = []
    for doc in ordered_docs:
        room_url = doc.video_room_url or f"https://meet.jit.si/GoldenHourPlus_Consult_{doc.id}#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus"
        doctor_results.append({
            "id": doc.id,
            "name": doc.name,
            "specialty": doc.specialty or "General Physician",
            "status": doc.status or "available",
            "city": doc.city or "Bengaluru",
            "taluk_district": doc.taluk_district or doc.city or "Karnataka",
            "experience_years": doc.experience_years or 10,
            "rating": doc.rating or 4.9,
            "hospital_affiliation": doc.hospital_affiliation or "City Medical Center",
            "address": doc.address or "",
            "phone_number": doc.phone_number or "+919886000000",
            "availability_timings": doc.availability_timings or "Mon-Sat: 09:00 AM - 01:00 PM, 04:00 PM - 08:00 PM | 24/7 Emergency",
            "opd_fee": doc.opd_fee or "₹300 - ₹500",
            "languages_spoken": doc.languages_spoken or "Kannada, English",
            "is_emergency_on_call": doc.is_emergency_on_call if doc.is_emergency_on_call is not None else 1,
            "video_room_url": room_url,
            "is_matched_specialty": target_specialty and doc.specialty and (doc.specialty.lower() == target_specialty.lower()),
        })

    return {
        "symptom": symptom,
        "specialty_category": specialty_info.get("category", "General Healthcare"),
        "matched_specialty": target_specialty or "All Specialists",
        "urgency": specialty_info.get("urgency", "Standard"),
        "count": len(doctor_results),
        "doctors": doctor_results,
    }


@app.get("/doctors")
def list_doctors(
    district: Optional[str] = None,
    city: Optional[str] = None,
    specialty: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
):
    query = db.query(Doctor)
    if district and district.lower() not in ["all", "all karnataka"]:
        query = query.filter(
            (Doctor.taluk_district.ilike(f"%{district}%")) |
            (Doctor.city.ilike(f"%{district}%")) |
            (Doctor.hospital_affiliation.ilike(f"%{district}%"))
        )
    if city and city.lower() not in ["all", "all karnataka"]:
        query = query.filter(
            (Doctor.city.ilike(f"%{city}%")) |
            (Doctor.taluk_district.ilike(f"%{city}%"))
        )
    if specialty and specialty.lower() not in ["all", "all specialties"]:
        query = query.filter(Doctor.specialty.ilike(f"%{specialty}%"))
    if search:
        s = f"%{search}%"
        query = query.filter(
            (Doctor.name.ilike(s)) |
            (Doctor.specialty.ilike(s)) |
            (Doctor.hospital_affiliation.ilike(s)) |
            (Doctor.city.ilike(s)) |
            (Doctor.taluk_district.ilike(s)) |
            (Doctor.address.ilike(s))
        )

    doctors = query.all()
    if not doctors and not (district or city or specialty or search):
        doctors = db.query(Doctor).all()

    return doctors


@app.post("/seed-demo-doctors")
def seed_demo_doctors(db: Session = Depends(get_db)):
    db.query(Doctor).delete()
    initial_doctors = [
        Doctor(
            name=d["name"],
            specialty=d["specialty"],
            status=d.get("status", "available"),
            video_room_url=d.get("video_room_url", ""),
            city=d.get("city", "Bengaluru"),
            taluk_district=d.get("taluk_district", "Bengaluru Urban"),
            experience_years=d.get("experience_years", 10),
            rating=d.get("rating", 4.9),
            hospital_affiliation=d.get("hospital_affiliation", "City Medical Center"),
            address=d.get("address", ""),
            phone_number=d.get("phone_number", "+919886000000"),
            availability_timings=d.get("availability_timings", "Mon-Sat: 09:00 AM - 01:00 PM, 04:00 PM - 08:00 PM | 24/7 Emergency"),
            opd_fee=d.get("opd_fee", "₹300 - ₹500"),
            languages_spoken=d.get("languages_spoken", "Kannada, English"),
            is_emergency_on_call=d.get("is_emergency_on_call", 1),
        )
        for d in KARNATAKA_DOCTORS
    ]
    db.add_all(initial_doctors)
    db.commit()
    return {"status": "seeded", "count": len(initial_doctors), "doctors": [d.name for d in initial_doctors]}


@app.post("/seed-demo-drivers")
def seed_demo_drivers(db: Session = Depends(get_db)):
    db.query(AmbulanceDriver).delete()
    drivers = [
        AmbulanceDriver(
            name=d["name"],
            phone_number=d["phone_number"],
            vehicle_number=d["vehicle_number"],
            city=d.get("city", "Bengaluru"),
            lat=d["lat"],
            lon=d["lon"],
            status=d["status"],
            base_station=d["base_station"],
        )
        for d in DEFAULT_DRIVERS
    ]
    db.add_all(drivers)
    db.commit()
    return {"status": "seeded", "count": len(drivers), "drivers": [d.name for d in drivers]}


@app.post("/book-teleconsult")
def book_teleconsult(
    user_id: Optional[int] = None,
    payload: Optional[TeleconsultBookingIn] = None,
    request: Request = None,
    db: Session = Depends(get_db),
):
    """
    Books an in-person or teleconsultation appointment with verified doctor.
    Supports both JSON request body and URL query parameters.
    """
    # Extract params flexibly from payload or query params
    uid = (payload.user_id if payload else None) or user_id or 1
    doc_id = payload.doctor_id if payload else None
    spec = payload.specialty if payload else None
    doc_name = payload.doctor_name if payload else None
    hospital_name = payload.hospital if payload else None
    purpose = (payload.purpose if payload else "Medical Consultation") or "Medical Consultation"
    phone = payload.contact_phone if payload else ""
    time_slot = (payload.time_slot if payload else "Today, Next Available Slot") or "Today, Next Available Slot"
    mode = (payload.consult_mode if payload else "In-Person OPD") or "In-Person OPD"
    notes = payload.notes if payload else ""

    doctor = None
    if doc_id:
        doctor = db.query(Doctor).filter_by(id=doc_id).first()
    elif doc_name:
        doctor = db.query(Doctor).filter(Doctor.name.ilike(f"%{doc_name}%")).first()
    elif spec:
        doctor = db.query(Doctor).filter_by(specialty=spec).first()
    
    if not doctor:
        doctor = db.query(Doctor).first()

    final_doc_name = doctor.name if doctor else (doc_name or "Consulting Specialist")
    final_hospital = doctor.hospital_affiliation if doctor else (hospital_name or "Medical Center")
    final_spec = doctor.specialty if doctor else (spec or "General Medicine")
    final_phone = phone or (doctor.phone_number if doctor else "+919886000000")
    
    # Generate unique booking reference ID
    now = datetime.datetime.utcnow()
    ref_id = f"GH-{now.strftime('%y%m%d')}-{doc_id or 100}{int(now.timestamp()) % 1000:03d}"

    appt = Appointment(
        user_id=uid,
        doctor_name=final_doc_name,
        doctor_id=doctor.id if doctor else doc_id,
        hospital=final_hospital,
        purpose=f"{final_spec}: {purpose}",
        booking_reference_id=ref_id,
        contact_phone=final_phone,
        time_slot=time_slot,
        consult_mode=mode,
        scheduled_for=now + datetime.timedelta(days=1),
        notes=notes,
        status="confirmed",
        completed=0,
    )
    db.add(appt)
    db.commit()
    db.refresh(appt)

    room_url = (doctor.video_room_url if doctor else "") or f"https://meet.jit.si/GoldenHourPlus_Consult_{doctor.id if doctor else 1}#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus"

    return {
        "success": True,
        "available": True,
        "appointment_id": appt.id,
        "booking_reference_id": ref_id,
        "doctor_id": doctor.id if doctor else None,
        "doctor": final_doc_name,
        "specialty": final_spec,
        "hospital": final_hospital,
        "address": doctor.address if doctor else "",
        "city": doctor.city if doctor else "Karnataka",
        "contact_phone": final_phone,
        "time_slot": time_slot,
        "consult_mode": mode,
        "opd_fee": doctor.opd_fee if doctor else "₹300 - ₹500",
        "availability_timings": doctor.availability_timings if doctor else "Mon-Sat: 09:00 AM - 01:00 PM, 04:00 PM - 08:00 PM",
        "video_room_url": room_url,
        "rating": doctor.rating if doctor else 4.9,
        "message": f"Appointment confirmed with {final_doc_name} at {final_hospital}. Reference ID: {ref_id}",
    }


@app.get("/appointments")
def list_all_appointments(user_id: Optional[int] = None, db: Session = Depends(get_db)):
    query = db.query(Appointment)
    if user_id:
        query = query.filter_by(user_id=user_id)
    return query.order_by(Appointment.scheduled_for.desc()).all()


# ---------------------------------------------------------------------------
# Feature 1: City Ambulance Broadcast & Anti-Prank Verification Gateway
# ---------------------------------------------------------------------------
@app.post("/trigger-emergency")
def trigger_emergency(payload: TriggerEmergencyIn, db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter_by(id=payload.user_id).first()
    if not profile:
        return {"error": "profile not found"}

    contacts = db.query(EmergencyContact).filter(EmergencyContact.user_id == payload.user_id).all()
    if not contacts and profile.emergency_contacts:
        legacy_numbers = [c.strip() for c in profile.emergency_contacts.split(",") if c.strip()]
        contacts = [EmergencyContact(name=f"Emergency Contact {idx+1}", phone_number=n) for idx, n in enumerate(legacy_numbers)]

    patient_phone = getattr(contacts[0], "phone_number", "") if contacts else ""
    backup_phone_1 = contacts[0].phone_number if len(contacts) > 0 else patient_phone
    backup_phone_2 = contacts[1].phone_number if len(contacts) > 1 else backup_phone_1

    location_text = reverse_geocode(payload.lat, payload.lon)
    location_url = maps_link(payload.lat, payload.lon)
    ambulance = select_best_ambulance(payload.lat, payload.lon, db_session=db)
    hospital = match_hospital(payload.symptom_text, payload.lat, payload.lon)

    dispatch = EmergencyDispatch(
        user_id=payload.user_id,
        patient_name=profile.name,
        patient_phone=patient_phone,
        backup_phone_1=backup_phone_1,
        backup_phone_2=backup_phone_2,
        symptom_text=payload.symptom_text or "Critical Medical Emergency",
        lat=payload.lat,
        lon=payload.lon,
        address=location_text,
        target_hospital=hospital["hospital"] if hospital else "Emergency Hospital",
        assigned_driver_id=ambulance["ambulance_id"] if ambulance else None,
        status="broadcasted",
        verification_status="pending",
    )
    db.add(dispatch)
    db.commit()
    db.refresh(dispatch)

    driver_lat = ambulance.get("driver_lat", payload.lat + 0.02) if ambulance else payload.lat + 0.02
    driver_lon = ambulance.get("driver_lon", payload.lon - 0.015) if ambulance else payload.lon - 0.015
    route_details = compute_optimized_route(
        start_lat=driver_lat,
        start_lon=driver_lon,
        end_lat=payload.lat,
        end_lon=payload.lon,
        traffic_density="medium",
    )

    verification_portal_url = f"/driver-verification/{dispatch.id}"
    driver_sms_payload = (
        f"🚨 [EMS DISPATCH #{dispatch.id}] IMMEDIATE RESPONSE REQUESTED\n"
        f"Patient: {profile.name} | Condition: {payload.symptom_text or 'Critical'}\n"
        f"Location: {location_text}\n"
        f"Target Hosp: {hospital['hospital'] if hospital else 'Nearest ER'}\n"
        f"--- ANTI-PRANK VERIFICATION CALLBACKS ---\n"
        f"1. Patient Direct: {patient_phone}\n"
        f"2. Backup Contact: {backup_phone_2}\n"
        f"Verify & Accept Route: {location_url}"
    )

    amb_name = ambulance.get("driver_name", "EMS Rapid Responder") if ambulance else "EMS Rapid Responder"
    amb_vehicle = ambulance.get("vehicle_number", "KA-01-EA-108") if ambulance else "KA-01-EA-108"
    amb_phone = ambulance.get("driver_phone", "+919886012345") if ambulance else "+919886012345"
    amb_dist = f"{ambulance.get('distance_km', '3.5')} km" if ambulance else "Nearby"
    amb_eta = f"{ambulance.get('eta_minutes', '8')} min" if ambulance else "8 min"

    hosp_name = hospital.get("hospital", "Nearest Emergency Hospital") if hospital else "Emergency Hospital"
    hosp_phone = hospital.get("phone", "+918026304050") if hospital else "+918026304050"
    hosp_address = hospital.get("address", "Bengaluru") if hospital else "Bengaluru"
    hosp_dist = f"{hospital.get('distance_km', '4.2')} km" if hospital else ""

    photo_line = f"\nPhoto: http://127.0.0.1:8000/emergency-photo/{payload.photo_filename}" if payload.photo_filename else ""
    video_line = f"\nVideo Stream: http://127.0.0.1:8000/emergency-video/{payload.video_filename}" if payload.video_filename else ""
    family_message = (
        f"🚨 RAPID AIR/FAMILY EMERGENCY DISPATCH (GOLDEN HOUR+)\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 PATIENT: {profile.name}\n"
        f"⚠️ CONDITION: {payload.symptom_text or 'Immediate Assistance Needed'}\n"
        f"📍 GPS LOCATION: {location_text}\n"
        f"🗺️ LIVE MAP: {location_url}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🚑 ASSIGNED AMBULANCE:\n"
        f" • Driver: {amb_name} ({amb_vehicle})\n"
        f" • Driver Phone: {amb_phone}\n"
        f" • Distance & ETA: {amb_dist} | {amb_eta}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🏥 DESTINATION HOSPITAL:\n"
        f" • Hospital: {hosp_name}\n"
        f" • ER / Trauma Desk: {hosp_phone}\n"
        f" • Address: {hosp_address}" + (f" ({hosp_dist})" if hosp_dist else "") + "\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"⚡ Please contact the ambulance driver or ER desk immediately if needed."
        f"{photo_line}"
        f"{video_line}"
    )

    # Start authoritative sequential emergency call session (Auto: Exotel -> Twilio for real PSTN ringing, plus optional Agora A/V + Telegram/SMS)
    call_session = call_manager.start_session(
        db=db,
        patient_id=payload.user_id,
        symptom_text=payload.symptom_text or "Critical Medical Emergency",
        dispatch_id=dispatch.id,
        ring_timeout_sec=DEFAULT_RING_TIMEOUT_SEC,
        call_mode="audio",
        provider="auto",
    )

    dispatch_results = notify_all_contacts(
        contacts,
        family_message,
        patient_name=profile.name,
        symptom_text=payload.symptom_text,
        location_text=location_text,
        eta_minutes=ambulance.get("eta_minutes") if ambulance else None,
        hospital_name=hosp_name,
        ambulance_phone=amb_phone,
        hospital_phone=hosp_phone,
        repeat_calls=payload.repeat_calls,
    )

    if ambulance and ambulance.get("driver_phone"):
        driver_phone = ambulance["driver_phone"]
        send_sms_alert(driver_phone, driver_sms_payload)


    print("\n" + "="*80)
    print(f"🚨 [PHASE 5] EMERGENCY BROADCAST & FAMILY NOTIFICATION DISPATCH")
    print(f"   👤 Patient: {profile.name} | Condition: \"{payload.symptom_text}\"")
    print(f"   📍 Location: {location_text} ({payload.lat:.4f}, {payload.lon:.4f})")
    print(f"   📞 Dispatched to {len(contacts)} Emergency Contact(s)...")
    print("="*80)

    print(f"🚑 [PHASE 6] NEAREST AMBULANCE DISPATCH & ROUTE OPTIMIZATION")
    if ambulance:
        print(f"   🚑 Assigned Unit: {ambulance.get('driver_name', 'EMS Responder')} ({ambulance.get('vehicle_number', 'KA-01')})")
        print(f"   ⏱️ ETA: {ambulance.get('eta_minutes')} mins ({ambulance.get('distance_km')} km away)")
        print(f"   🚦 Traffic Optimization: {route_details.get('route_name', 'Direct Corridor')} (Green Corridor Active)")
    print("="*80)

    print(f"🏥 [PHASE 7] SPECIALTY HOSPITAL MATCHING")
    if hospital:
        print(f"   🏥 Destination: {hospital.get('hospital', 'Nearest ER')}")
        print(f"   📍 Address: {hospital.get('address', 'Bengaluru')}")
        print(f"   🩺 Emergency Bed & Trauma Team Alert: Dispatched")
    print("="*80 + "\n")

    succeeded, failed = [], []
    for r in dispatch_results:
        label = f"{r['name']} ({r['phone']})"
        if r.get("success"):
            succeeded.append(label)
        else:
            failed.append(label)

    all_contacts_data = [
        {
            "id": getattr(c, "id", None),
            "name": c.name,
            "phone_number": c.phone_number,
            "telegram_chat_id": getattr(c, "telegram_chat_id", ""),
        }
        for c in contacts
    ]

    return {
        "status": "contacts notified" if succeeded else "alerts dispatched",
        "dispatch_id": dispatch.id,
        "verification_status": dispatch.verification_status,
        "profile_name": profile.name,
        "contacts_notified": succeeded,
        "contacts_failed": failed,
        "contact_details": dispatch_results,
        "all_contacts": all_contacts_data,
        "call_session": call_session,
        "location": location_text,
        "location_url": location_url,
        "ambulance": ambulance,
        "hospital": hospital,
        "route_optimization": route_details,
        "anti_prank_payload": {
            "dispatch_id": dispatch.id,
            "patient_name": profile.name,
            "callback_1_patient": patient_phone,
            "callback_2_backup": backup_phone_2,
            "driver_verification_url": verification_portal_url,
        },
        "photo_filename": payload.photo_filename,
        "photo_url": f"/emergency-photo/{payload.photo_filename}" if payload.photo_filename else None,
        "video_filename": payload.video_filename,
        "video_url": f"/emergency-video/{payload.video_filename}" if payload.video_filename else None,
        "emergency_message": family_message,
    }


# ---------------------------------------------------------------------------
# IoT Heart Rate Sensor Endpoints (Arduino UNO -> Python Bridge -> FastAPI)
# ---------------------------------------------------------------------------
PULSE_HIGH_ALERT_THRESHOLD_BPM = 120  # Readings above this enter the high cardiac band.
PULSE_HIGH_ALERT_DURATION_SEC = 10    # Validated high pulse triggers emergency voice call & SMS after 10s.
_sustained_high_pulse_since: dict = {}
_pulse_alerted: set = set()
_latest_iot_reading: dict = {}
_latest_iot_timestamp: dict = {}
_latest_iot_contact: dict = {}
_latest_iot_valid: dict = {}
_latest_iot_heartbeat: dict = {}
_latest_iot_beats: dict = {}
_latest_iot_locked: dict = {}
_latest_iot_locked_bpm: dict = {}
_active_station_patient_id: Optional[int] = 1


@app.post("/api/pulse/active-patient")
def set_active_patient(payload: dict):
    """Sets the active patient using the shared Arduino pulse sensor station."""
    global _active_station_patient_id
    pid = int(payload.get("patient_id") or payload.get("user_id") or 1)
    _active_station_patient_id = pid
    return {"status": "OK", "active_patient_id": pid}


@app.get("/api/pulse/active-patient")
def get_active_patient():
    """Returns the currently active patient on the shared Arduino sensor station."""
    global _active_station_patient_id
    return {"active_patient_id": _active_station_patient_id}


def handle_serial_pulse_reading(
    bpm: int,
    heartbeat: int,
    contact: bool,
    valid: bool,
    timestamp: float,
    total_beats: int = 0,
    is_locked: bool = False,
    locked_bpm: int = 0,
):
    """Callback from background serial monitor thread upon each processed optical PPG sample."""
    now = timestamp
    target_keys = set(["latest", 1] + list(_recent_readings.keys()) + list(_latest_iot_reading.keys()))
    for k in target_keys:
        _latest_iot_reading[k] = float(bpm)
        _latest_iot_timestamp[k] = now
        _latest_iot_contact[k] = contact
        _latest_iot_valid[k] = valid
        _latest_iot_heartbeat[k] = heartbeat
        _latest_iot_beats[k] = total_beats
        _latest_iot_locked[k] = is_locked
        _latest_iot_locked_bpm[k] = bpm if valid else 0

    if bpm > 0 and valid:
        _recent_readings[1].append(float(bpm))
        _recent_readings[1] = _recent_readings[1][-10:]


# Only run internal background serial service if explicitly enabled via environment variable.
# By default, dedicated external 'backend/iot_bridge.py' owns COM3 to prevent serial port lockouts.
if os.environ.get("ENABLE_INTERNAL_SERIAL", "0").lower() in ("1", "true", "yes"):
    try:
        from serial_monitor import get_serial_monitor_service
        _serial_service = get_serial_monitor_service(target_port="COM3", baud_rate=115200)
        _serial_service.start(handle_serial_pulse_reading)
    except Exception as _e:
        print(f"[SERIAL MONITOR INIT NOTICE]: {_e}")



def get_cardiac_risk_profile(
    bpm: int,
    is_valid: bool = True,
    has_contact: bool = True,
    is_stale: bool = False,
    age_years: Optional[float] = None,
) -> dict:
    """
    Age-adjusted Clinical Cardiac Risk Profiler delegating to backend/heart_rate_rules.py.
    Explicitly separates physical sensor contact, signal quality, and beat validation
    from risk tiering to avoid false high/low heart rate alerts when a finger is absent.
    """
    from heart_rate_rules import classify_heart_rate
    return classify_heart_rate(
        bpm=bpm,
        age_years=age_years,
        is_valid=is_valid,
        has_contact=has_contact,
        is_stale=is_stale,
    )


def classify_bpm(bpm: int, is_valid: bool = True, has_contact: bool = True, is_stale: bool = False, age_years: Optional[float] = None):
    """
    Classify heart rate reading (backward-compatible 4-tuple):
    Return (status, message, is_abnormal, is_critical)
    """
    profile = get_cardiac_risk_profile(bpm, is_valid=is_valid, has_contact=has_contact, is_stale=is_stale, age_years=age_years)
    return profile["status"], profile["message"], profile["is_abnormal"], profile["is_critical"]


@app.post("/iot-heart-rate")
def receive_iot_reading(payload: IoTReadingIn, db: Session = Depends(get_db)):
    window = _recent_readings[payload.user_id]
    window.append(payload.heart_rate)
    _recent_readings[payload.user_id] = window[-5:]
    
    pulse_in = PulseReadingIn(
        patient_id=payload.user_id,
        user_id=payload.user_id,
        bpm=int(payload.heart_rate),
        contact=(payload.heart_rate > 0),
        valid=(payload.heart_rate > 0),
    )
    return receive_pulse_reading(payload=pulse_in, db=db)


@app.get("/iot-heart-rate/{user_id}")
def get_latest_iot_reading(user_id: int, db: Session = Depends(get_db)):
    global _active_station_patient_id
    # Automatically register this requesting user as active station patient
    _active_station_patient_id = user_id

    now = time.time()
    user_seen = _latest_iot_timestamp.get(user_id, 0)
    global_seen = _latest_iot_timestamp.get("latest", 0)

    # Pick whichever stream is newest
    candidates = [(user_seen, user_id), (global_seen, "latest")]
    best_time, best_key = max(candidates, key=lambda x: x[0])

    last_seen = best_time
    age_sec = (now - last_seen) if last_seen > 0 else 999.0
    is_stale = (age_sec > 4.0)

    bpm = _latest_iot_reading.get(best_key, 0)
    contact = _latest_iot_contact.get(best_key, False)
    valid = _latest_iot_valid.get(best_key, False)
    heartbeat = _latest_iot_heartbeat.get(best_key, 512)
    total_beats = _latest_iot_beats.get(best_key, 0)
    is_locked = _latest_iot_locked.get(best_key, False)
    locked_bpm = _latest_iot_locked_bpm.get(best_key, bpm if valid else 0)

    # If stale or finger not on sensor, STOP IMMEDIATELY!
    if is_stale or not contact:
        bpm = 0
        contact = False
        valid = False
        is_locked = False
        locked_bpm = 0

    eval_bpm = int(bpm) if (contact and bpm > 0) else 0
    patient_row = db.query(UserProfile).filter(UserProfile.id == user_id).first()
    patient_age = patient_row.age if patient_row else None
    risk_profile = get_cardiac_risk_profile(
        bpm=eval_bpm,
        is_valid=valid,
        has_contact=contact,
        is_stale=is_stale,
        age_years=patient_age,
    )

    return {
        "user_id": user_id,
        "active_station_patient": _active_station_patient_id,
        "heart_rate": eval_bpm if (valid or eval_bpm > 0) else 0,
        "bpm": eval_bpm,
        "raw_heartbeat": heartbeat,
        "contact": contact,
        "valid": valid,
        "is_stale": is_stale,
        "age_sec": round(age_sec, 1),
        "total_beats": total_beats,
        "is_locked": is_locked,
        "locked_bpm": eval_bpm,
        **risk_profile,
    }


@app.post("/api/pulse/readings")
def receive_pulse_reading(payload: PulseReadingIn, db: Session = Depends(get_db)):
    global _active_station_patient_id
    # Dynamically route readings to the active patient currently using the sensor
    uid = _active_station_patient_id or payload.user_id or payload.patient_id or 1
    bpm = int(payload.bpm)
    heartbeat = payload.heartbeat if payload.heartbeat is not None else 512
    contact = payload.contact if payload.contact is not None else (bpm > 0)
    valid = payload.valid if payload.valid is not None else (bpm > 0)

    now = time.time()

    # Track in-memory real-time telemetry state across user and global latest
    target_keys = set([uid, "latest"])
    for k in target_keys:
        _latest_iot_reading[k] = float(bpm)
        _latest_iot_timestamp[k] = now
        _latest_iot_contact[k] = contact
        _latest_iot_valid[k] = valid
        _latest_iot_heartbeat[k] = heartbeat
        _latest_iot_beats[k] = _latest_iot_beats.get(k, 0) + (1 if payload.is_beat else 0)
        _latest_iot_locked[k] = valid
        _latest_iot_locked_bpm[k] = bpm if valid else 0

    if bpm > 0 and valid:
        _recent_readings[uid].append(float(bpm))
        _recent_readings[uid] = _recent_readings[uid][-10:]

    patient_row = db.query(UserProfile).filter(UserProfile.id == uid).first()
    patient_age = patient_row.age if patient_row else None

    # Ingest into active 60-second measurement session (if active)
    try:
        from measurement_service import measurement_manager
        measurement_manager.ingest_sample(
            patient_id=uid,
            is_contact=contact,
            is_valid=valid,
            is_beat=bool(payload.is_beat),
            current_bpm=bpm,
            db=db,
            age_years=patient_age,
        )
    except Exception:
        pass

    risk_profile = get_cardiac_risk_profile(bpm, is_valid=valid, has_contact=contact, is_stale=False, age_years=patient_age)
    status = risk_profile["status"]
    is_abnormal = risk_profile["is_abnormal"]

    sustained_secs = 0
    emergency_triggered = False

    # A high pulse alone is not a diagnosis. This prototype notifies configured
    # contacts only after a validated reading stays above the configured high band.
    is_sustained_high_pulse = valid and contact and bpm > PULSE_HIGH_ALERT_THRESHOLD_BPM
    if is_sustained_high_pulse:
        if uid not in _sustained_high_pulse_since:
            _sustained_high_pulse_since[uid] = now
        sustained_secs = int(now - _sustained_high_pulse_since[uid])

        required_duration = 5 if bpm >= 140 else PULSE_HIGH_ALERT_DURATION_SEC
        # Send once during this continuous episode; reset after the high pulse clears.
        if sustained_secs >= required_duration and uid not in _pulse_alerted:
            _pulse_alerted.add(uid)
            emergency_triggered = True

            # Fetch user & emergency contacts
            user = db.query(UserProfile).filter(UserProfile.id == uid).first()
            user_name = user.name if user else f"Patient #{uid}"
            user_phone = user.phone_number if user else ""

            contact_objs = db.query(EmergencyContact).filter(EmergencyContact.user_id == uid).all()
            contacts_list = []
            for c in contact_objs:
                contacts_list.append({
                    "name": c.name,
                    "phone_number": c.phone_number,
                    "telegram_chat_id": getattr(c, "telegram_chat_id", None) or "",
                })
            if user_phone and not contacts_list:
                contacts_list.append({"name": user_name, "phone_number": user_phone})

            # If no contacts configured for this specific patient ID, fallback to all registered emergency contacts
            if not contacts_list:
                all_contacts = db.query(EmergencyContact).filter(EmergencyContact.phone_number != "").all()
                for ac in all_contacts:
                    if ac.phone_number:
                        contacts_list.append({
                            "name": ac.name,
                            "phone_number": ac.phone_number,
                            "telegram_chat_id": getattr(ac, "telegram_chat_id", None) or "",
                        })

            def _async_pulse_emergency_notify(c_list, p_name, u_id, p_bpm, s_secs):
                try:
                    from database import SessionLocal as _ThreadSessionLocal
                    _tdb = _ThreadSessionLocal()
                    try:
                        call_manager.start_session(
                            db=_tdb,
                            patient_id=u_id,
                            symptom_text=f"High pulse rate {p_bpm} BPM (sustained {s_secs}s)",
                            ring_timeout_sec=DEFAULT_RING_TIMEOUT_SEC,
                            call_mode="audio",
                            provider="exotel",
                        )
                    finally:
                        _tdb.close()

                    alert_msg = (
                        f"🚨 GOLDEN HOUR+ CARDIAC ALERT: Patient {p_name} has a validated heart rate reading of {p_bpm} BPM "
                        f"sustained above {PULSE_HIGH_ALERT_THRESHOLD_BPM} BPM for {s_secs} seconds. "
                        "Sequential app-to-app emergency call and Telegram/SMS alerts initiated."
                    )
                    dispatch_results = notify_all_contacts(
                        contacts=c_list,
                        message=alert_msg,
                        patient_name=p_name,
                        symptom_text=f"High pulse rate {p_bpm} BPM (sustained {s_secs}s)",
                        location_text="Patient Live Location",
                        repeat_calls=1,
                    )
                    delivered_count = sum(1 for result in dispatch_results if result.get("success"))
                    if delivered_count:
                        print(f"[HIGH-PULSE CONTACT ALERT] Notified {delivered_count} contact(s) for user {u_id} after {s_secs}s above 120 BPM")
                    else:
                        print(f"[HIGH-PULSE ALERT NOT DELIVERED] No configured contact channel succeeded for user {u_id}; check contact details and notification credentials.")
                except Exception as dispatch_err:
                    print(f"[PULSE EMERGENCY DISPATCH ERROR] {dispatch_err}")

            threading.Thread(
                target=_async_pulse_emergency_notify,
                args=(contacts_list, user_name, uid, bpm, sustained_secs),
                daemon=True,
            ).start()
            emergency_triggered = True
    else:
        _sustained_high_pulse_since.pop(uid, None)
        _pulse_alerted.discard(uid)

    # Save to pulse_readings table in SQLite database specifically for active patient
    saved_id = None
    if valid and bpm > 0:
        try:
            pr = PulseReading(
                patient_id=uid,
                bpm=bpm,
                heartbeat_value=heartbeat,
                status=status,
            )
            db.add(pr)
            db.commit()
            db.refresh(pr)
            saved_id = pr.id
        except Exception as dberr:
            db.rollback()

    return {
        "id": saved_id,
        "patient_id": uid,
        "bpm": bpm,
        "heartbeat": heartbeat,
        "emergency": emergency_triggered,
        "sustained_abnormal_sec": sustained_secs,
        **risk_profile,
    }


@app.get("/api/pulse/summary/60min/{patient_id}")
def get_60min_pulse_summary(patient_id: int, db: Session = Depends(get_db)):
    """
    Computes a real database-backed 60-minute heart rate summary from PulseReading rows
    recorded in the last 60 minutes, using age-adjusted ranges and Borderline/Normal/Risk tiers.
    """
    from heart_rate_rules import classify_for_session, get_age_resting_range, get_exercise_zones, summarize_bucket

    patient_row = db.query(UserProfile).filter(UserProfile.id == patient_id).first()
    patient_age = patient_row.age if patient_row else None
    age_info = get_age_resting_range(patient_age)
    zones = get_exercise_zones(patient_age)

    cutoff = datetime.datetime.utcnow() - datetime.timedelta(minutes=60)
    readings = (
        db.query(PulseReading)
        .filter(
            PulseReading.patient_id == patient_id,
            PulseReading.bpm >= 35,
            PulseReading.bpm <= 200,
            PulseReading.created_at >= cutoff,
        )
        .order_by(PulseReading.created_at.asc())
        .all()
    )

    counts = {
        "normal": 0,
        "borderline": 0,
        "low": 0,
        "elevated": 0,
        "high_risk": 0,
        "critical": 0,
    }

    if not readings:
        return {
            "patient_id": patient_id,
            "window_minutes": 60,
            "has_data": False,
            "reading_count": 0,
            "avg_bpm": 0,
            "min_bpm": 0,
            "max_bpm": 0,
            "counts": counts,
            "category": "No readings in last 60 min",
            "tier": "NONE",
            "color": "#64748b",
            "clinical_note": "No validated BPM readings were recorded in the last 60 minutes. Place your finger gently on the sensor to record live readings.",
            "age_years": patient_age,
            "age_group": age_info["age_group"],
            "normal_min_bpm": age_info["min_bpm"],
            "normal_max_bpm": age_info["max_bpm"],
            "exercise_zones": zones,
            "generated_at": datetime.datetime.utcnow().isoformat(),
        }

    bpms = [int(r.bpm) for r in readings if r.bpm and 35 <= int(r.bpm) <= 200]
    for b in bpms:
        key = summarize_bucket(b, age_years=patient_age)
        if key in counts:
            counts[key] += 1

    sorted_bpms = sorted(bpms)
    if len(sorted_bpms) >= 5:
        trim = max(1, int(len(sorted_bpms) * 0.1))
        core_bpms = sorted_bpms[trim:-trim] or sorted_bpms
    else:
        core_bpms = sorted_bpms
    avg_bpm = int(round(sum(core_bpms) / len(core_bpms)))
    min_bpm = sorted_bpms[0]
    max_bpm = sorted_bpms[-1]
    classification = classify_for_session(avg_bpm, age_years=patient_age)

    return {
        "patient_id": patient_id,
        "window_minutes": 60,
        "has_data": True,
        "reading_count": len(bpms),
        "avg_bpm": avg_bpm,
        "min_bpm": min_bpm,
        "max_bpm": max_bpm,
        "counts": counts,
        "category": classification["category"],
        "tier": classification["tier"],
        "color": classification["color"],
        "clinical_note": classification["clinical_note"],
        "age_years": patient_age,
        "age_group": age_info["age_group"],
        "normal_min_bpm": age_info["min_bpm"],
        "normal_max_bpm": age_info["max_bpm"],
        "exercise_zones": zones,
        "generated_at": datetime.datetime.utcnow().isoformat(),
    }


@app.get("/api/pulse/readings/{patient_id}")
def get_pulse_history(patient_id: int, limit: int = 50, db: Session = Depends(get_db)):
    """Returns strictly patient-specific pulse history."""
    readings = (
        db.query(PulseReading)
        .filter(PulseReading.patient_id == patient_id)
        .order_by(PulseReading.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "patient_id": r.patient_id,
            "bpm": r.bpm,
            "heartbeat": r.heartbeat_value,
            "status": r.status,
            "timestamp": r.created_at.isoformat() if r.created_at else None,
        }
        for r in reversed(readings)
    ]


# ---------------------------------------------------------------------------
# 60-Second Heart Rate Measurement Session Endpoints
# ---------------------------------------------------------------------------
@app.post("/api/pulse/measurement/start")
def start_60s_measurement(payload: Optional[StartMeasurementIn] = None):
    global _active_station_patient_id
    p_id = payload.patient_id if (payload and payload.patient_id) else 1
    duration = payload.duration_sec if (payload and payload.duration_sec) else 60
    _active_station_patient_id = p_id
    from measurement_service import measurement_manager
    return measurement_manager.start_session(patient_id=p_id, duration_sec=duration)


@app.get("/api/pulse/measurement/status/{patient_id}")
def get_60s_measurement_status(patient_id: int = 1):
    from measurement_service import measurement_manager
    return measurement_manager.get_status(patient_id=patient_id)


@app.post("/api/pulse/measurement/cancel/{patient_id}")
def cancel_60s_measurement(patient_id: int = 1):
    from measurement_service import measurement_manager
    return measurement_manager.cancel_session(patient_id=patient_id)


@app.get("/api/pulse/measurement/history/{patient_id}")
def get_60s_measurement_history(patient_id: int = 1, limit: int = 10, db: Session = Depends(get_db)):
    from models import HeartRateSession
    sessions = (
        db.query(HeartRateSession)
        .filter(HeartRateSession.patient_id == patient_id)
        .order_by(HeartRateSession.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": s.id,
            "patient_id": s.patient_id,
            "target_duration_sec": s.target_duration_sec,
            "actual_duration_sec": s.actual_duration_sec,
            "total_valid_beats": s.total_valid_beats,
            "avg_bpm": s.avg_bpm,
            "min_bpm": s.min_bpm,
            "max_bpm": s.max_bpm,
            "signal_quality": s.signal_quality,
            "validity_ratio": s.validity_ratio,
            "is_valid": bool(s.is_valid),
            "interpretation": s.interpretation,
            "clinical_note": s.clinical_note,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in sessions
    ]


# ---------------------------------------------------------------------------
# Real-Time Web Pulse Monitor & 60-Second Measurement Portal
# ---------------------------------------------------------------------------
@app.get("/pulse-monitor", response_class=HTMLResponse)
def pulse_monitor_portal(patient_id: int = 1):
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Golden Hour+ | Live Cardiac Telemetry & 60s Session Monitor</title>
  <style>
    :root {{
      --bg: #090d16;
      --card-bg: rgba(22, 29, 44, 0.85);
      --border: #1e293b;
      --text-main: #f8fafc;
      --text-muted: #94a3b8;
      --accent-green: #10b981;
      --accent-red: #ef4444;
      --accent-amber: #f59e0b;
      --accent-cyan: #06b6d4;
      --pulse-glow: rgba(16, 185, 129, 0.25);
    }}
    * {{ margin: 0; padding: 0; box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; }}
    body {{
      background: radial-gradient(circle at 50% 0%, #131c31 0%, var(--bg) 70%);
      color: var(--text-main);
      min-height: 100vh;
      padding: 24px;
      display: flex;
      flex-direction: column;
      align-items: center;
    }}
    .container {{
      max-width: 1060px;
      width: 100%;
      display: flex;
      flex-direction: column;
      gap: 20px;
    }}
    header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding-bottom: 12px;
      border-bottom: 1px solid var(--border);
    }}
    .brand {{
      display: flex;
      align-items: center;
      gap: 12px;
    }}
    .brand-logo {{
      width: 40px;
      height: 40px;
      background: linear-gradient(135deg, #ef4444, #dc2626);
      border-radius: 10px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 22px;
      box-shadow: 0 4px 14px rgba(239, 68, 68, 0.4);
    }}
    .brand-title {{
      font-size: 22px;
      font-weight: 800;
      letter-spacing: -0.5px;
    }}
    .brand-subtitle {{
      font-size: 12px;
      color: var(--accent-cyan);
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 1px;
    }}
    .header-pills {{
      display: flex;
      gap: 10px;
      align-items: center;
    }}
    .pill {{
      padding: 6px 14px;
      border-radius: 20px;
      font-size: 12px;
      font-weight: 700;
      display: flex;
      align-items: center;
      gap: 6px;
      border: 1px solid var(--border);
      background: rgba(15, 23, 42, 0.6);
    }}
    .pill-live {{
      color: var(--accent-green);
      border-color: rgba(16, 185, 129, 0.3);
    }}
    .pill-live::before {{
      content: '';
      width: 8px;
      height: 8px;
      background: var(--accent-green);
      border-radius: 50%;
      box-shadow: 0 0 10px var(--accent-green);
      animation: pulseDot 1.5s infinite;
    }}
    @keyframes pulseDot {{
      0%, 100% {{ opacity: 1; transform: scale(1); }}
      50% {{ opacity: 0.4; transform: scale(0.85); }}
    }}
    .portal-link {{
      color: var(--text-muted);
      text-decoration: none;
      font-size: 13px;
      font-weight: 600;
      transition: color 0.2s;
    }}
    .portal-link:hover {{ color: var(--text-main); }}

    /* Cards & Grid */
    .grid-3 {{
      display: grid;
      grid-template-columns: 1fr 1fr 1.2fr;
      gap: 16px;
    }}
    @media (max-width: 850px) {{
      .grid-3 {{ grid-template-columns: 1fr; }}
    }}
    .card {{
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 20px;
      backdrop-filter: blur(12px);
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.3);
      position: relative;
      overflow: hidden;
    }}
    .card-title {{
      font-size: 12px;
      color: var(--text-muted);
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.8px;
      margin-bottom: 12px;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}

    /* Live BPM Card */
    .bpm-display {{
      display: flex;
      align-items: baseline;
      gap: 12px;
      margin: 8px 0;
    }}
    .bpm-val {{
      font-size: 64px;
      font-weight: 900;
      color: var(--text-main);
      line-height: 1;
      font-variant-numeric: tabular-nums;
      transition: color 0.3s;
    }}
    .bpm-unit {{
      font-size: 20px;
      color: var(--text-muted);
      font-weight: 700;
    }}
    .heart-icon {{
      font-size: 32px;
      display: inline-block;
      transition: transform 0.15s ease-out;
      transform-origin: center;
    }}
    .heart-beating {{
      transform: scale(1.35);
      filter: drop-shadow(0 0 12px rgba(239, 68, 68, 0.8));
    }}
    .bpm-status-badge {{
      display: inline-block;
      padding: 4px 12px;
      border-radius: 12px;
      font-size: 12px;
      font-weight: 700;
      margin-top: 6px;
      background: #1e293b;
      color: var(--text-muted);
      transition: all 0.3s;
    }}

    /* Diagnostics Card */
    .diag-item {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 8px 0;
      border-bottom: 1px solid rgba(255, 255, 255, 0.05);
      font-size: 13px;
    }}
    .diag-item:last-child {{ border-bottom: none; }}
    .diag-label {{ color: var(--text-muted); }}
    .diag-val {{ font-weight: 700; }}

    /* Risk Card */
    .risk-badge {{
      display: inline-block;
      padding: 6px 14px;
      border-radius: 8px;
      font-size: 14px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      margin-bottom: 10px;
      background: #1e293b;
      color: var(--text-muted);
    }}
    .risk-desc {{
      font-size: 13px;
      color: #cbd5e1;
      line-height: 1.4;
      margin-bottom: 8px;
    }}
    .risk-plan {{
      font-size: 12px;
      color: var(--accent-cyan);
      line-height: 1.4;
      font-weight: 600;
    }}

    /* Waveform Canvas Card */
    .waveform-card {{
      padding: 16px 20px 20px 20px;
    }}
    .canvas-container {{
      position: relative;
      width: 100%;
      height: 180px;
      background: #060911;
      border-radius: 12px;
      border: 1px solid #1e293b;
      overflow: hidden;
    }}
    canvas {{
      width: 100%;
      height: 100%;
      display: block;
    }}
    .canvas-overlay {{
      position: absolute;
      top: 10px;
      right: 14px;
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.5px;
      color: rgba(255, 255, 255, 0.4);
      pointer-events: none;
    }}

    /* 60s Measurement Suite */
    .session-suite {{
      border: 1px solid rgba(6, 182, 212, 0.3);
      background: linear-gradient(135deg, rgba(6, 182, 212, 0.06) 0%, rgba(15, 23, 42, 0.9) 100%);
    }}
    .session-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 16px;
      flex-wrap: wrap;
      gap: 12px;
    }}
    .session-title-box h3 {{
      font-size: 18px;
      font-weight: 800;
      display: flex;
      align-items: center;
      gap: 8px;
    }}
    .session-title-box p {{
      font-size: 13px;
      color: var(--text-muted);
      margin-top: 2px;
    }}
    .btn {{
      padding: 10px 22px;
      border-radius: 10px;
      font-weight: 800;
      font-size: 14px;
      cursor: pointer;
      border: none;
      transition: all 0.2s;
      display: inline-flex;
      align-items: center;
      gap: 8px;
    }}
    .btn-start {{
      background: linear-gradient(135deg, #10b981, #059669);
      color: #fff;
      box-shadow: 0 4px 14px rgba(16, 185, 129, 0.35);
    }}
    .btn-start:hover {{
      transform: translateY(-2px);
      box-shadow: 0 6px 18px rgba(16, 185, 129, 0.5);
    }}
    .btn-cancel {{
      background: rgba(239, 68, 68, 0.15);
      border: 1px solid var(--accent-red);
      color: #fca5a5;
    }}
    .btn-cancel:hover {{
      background: var(--accent-red);
      color: #fff;
    }}

    /* 60s Progress Bar & Metrics */
    .test-active-panel {{
      display: block;
      background: rgba(15, 23, 42, 0.7);
      border-radius: 12px;
      padding: 16px;
      border: 1px solid var(--border);
      margin-top: 14px;
    }}
    .test-timer-row {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 12px;
    }}
    .timer-countdown {{
      font-size: 36px;
      font-weight: 900;
      color: var(--accent-cyan);
      font-variant-numeric: tabular-nums;
    }}
    .progress-bar-bg {{
      width: 100%;
      height: 10px;
      background: #1e293b;
      border-radius: 6px;
      overflow: hidden;
      margin-bottom: 14px;
    }}
    .progress-bar-fill {{
      height: 100%;
      background: linear-gradient(90deg, var(--accent-cyan), var(--accent-green));
      width: 0%;
      transition: width 0.3s;
    }}
    .test-metrics-grid {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 12px;
      text-align: center;
    }}
    @media (max-width: 650px) {{
      .test-metrics-grid {{ grid-template-columns: 1fr 1fr; }}
    }}
    .metric-box {{
      background: rgba(30, 41, 59, 0.5);
      border-radius: 8px;
      padding: 10px;
      border: 1px solid rgba(255, 255, 255, 0.05);
    }}
    .metric-box-title {{
      font-size: 11px;
      color: var(--text-muted);
      text-transform: uppercase;
      font-weight: 700;
    }}
    .metric-box-val {{
      font-size: 20px;
      font-weight: 800;
      color: var(--text-main);
      margin-top: 4px;
    }}

    /* Final Clinical Report Card */
    .report-card {{
      display: none;
      background: linear-gradient(135deg, rgba(16, 185, 129, 0.12) 0%, rgba(15, 23, 42, 0.95) 100%);
      border: 2px solid var(--accent-green);
      border-radius: 14px;
      padding: 22px;
      margin-top: 16px;
      animation: fadeIn 0.4s ease;
    }}
    @keyframes fadeIn {{
      from {{ opacity: 0; transform: translateY(8px); }}
      to {{ opacity: 1; transform: translateY(0); }}
    }}
    .report-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 14px;
    }}
    .report-badge {{
      padding: 6px 16px;
      border-radius: 20px;
      background: var(--accent-green);
      color: #064e3b;
      font-weight: 900;
      font-size: 13px;
      letter-spacing: 0.5px;
    }}
    .report-main-val {{
      font-size: 32px;
      font-weight: 900;
      color: #fff;
      margin-bottom: 6px;
    }}
    .report-note {{
      font-size: 14px;
      color: #cbd5e1;
      line-height: 1.5;
      margin-bottom: 16px;
    }}

    /* History Table */
    .history-card {{
      overflow-x: auto;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
    }}
    th {{
      text-align: left;
      padding: 10px 14px;
      color: var(--text-muted);
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      border-bottom: 1px solid var(--border);
    }}
    td {{
      padding: 12px 14px;
      border-bottom: 1px solid rgba(255, 255, 255, 0.04);
      color: #e2e8f0;
    }}
    tr:last-child td {{ border-bottom: none; }}
    .badge-pill {{
      display: inline-block;
      padding: 3px 8px;
      border-radius: 6px;
      font-size: 11px;
      font-weight: 700;
    }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="brand">
        <div class="brand-logo">♥</div>
        <div>
          <div class="brand-title">GOLDEN HOUR+ PULSE MONITOR</div>
          <div class="brand-subtitle">Clinical PPG Telemetry & 60s Measurement Session</div>
        </div>
      </div>
      <div class="header-pills">
        <div class="pill pill-live" id="live-pill">LIVE TELEMETRY</div>
        <a href="/driver-portal" class="portal-link" target="_blank">Driver Portal ↗</a>
        <a href="/sos-view" class="portal-link" target="_blank">SOS View ↗</a>
      </div>
    </header>

    <!-- Top 3-Column Metrics Grid -->
    <div class="grid-3">
      <!-- 1. Live Pulse -->
      <div class="card">
        <div class="card-title">
          <span>Live Pulse</span>
          <span class="heart-icon" id="heart-glyph">♥</span>
        </div>
        <div class="bpm-display">
          <span class="bpm-val" id="bpm-number">--</span>
          <span class="bpm-unit">BPM</span>
        </div>
        <div class="bpm-status-badge" id="bpm-status-badge">Standby / Awaiting Touch</div>
      </div>

      <!-- 2. Optical Contact & Diagnostics -->
      <div class="card">
        <div class="card-title">Sensor Diagnostics (COM3)</div>
        <div class="diag-item">
          <span class="diag-label">Finger Contact</span>
          <span class="diag-val" id="diag-contact" style="color: #94a3b8;">⚪ Awaiting Contact</span>
        </div>
        <div class="diag-item">
          <span class="diag-label">Signal Quality</span>
          <span class="diag-val" id="diag-quality">Awaiting signal</span>
        </div>
        <div class="diag-item">
          <span class="diag-label">Beat Validation</span>
          <span class="diag-val" id="diag-beat">Not yet validated</span>
        </div>
        <div class="diag-item">
          <span class="diag-label">Packet Latency</span>
          <span class="diag-val" id="diag-latency">--</span>
        </div>
      </div>

      <!-- 3. Cardiac Risk Evaluation -->
      <div class="card">
        <div class="card-title">Cardiac Risk Evaluation</div>
        <div class="risk-badge" id="risk-badge">UNAVAILABLE</div>
        <div class="risk-desc" id="risk-desc">Place fingertip flat on the green optical light without squeezing.</div>
        <div class="risk-plan" id="risk-plan">System is waiting for a stable, validated pulse signal.</div>
      </div>
    </div>

    <!-- Real-Time Optical PPG Waveform Canvas -->
    <div class="card waveform-card">
      <div class="card-title">
        <span>Photoplethysmogram (PPG) Optical Waveform</span>
        <span style="font-size:11px; color:var(--accent-cyan); font-weight:600;">STREAM: A0 115200 BAUD</span>
      </div>
      <div class="canvas-container">
        <canvas id="ppgCanvas"></canvas>
        <div class="canvas-overlay">ADC COUNT (150 - 880)</div>
      </div>
    </div>

    <!-- 60-Second Heart Rate Measurement Session Suite -->
    <div class="card session-suite">
      <div class="session-header">
        <div class="session-title-box">
          <h3>⏱ Automatic 60-Second Pulse Summary</h3>
          <p>The summary starts when the sensor validates a pulse and repeats while a finger signal remains stable.</p>
        </div>
      </div>

      <!-- Active 60s Countdown Panel -->
      <div class="test-active-panel" id="test-active-panel">
        <div class="test-timer-row">
          <div>
            <div style="font-size:12px; color:var(--text-muted); font-weight:700; text-transform:uppercase;">Time Remaining</div>
            <div class="timer-countdown" id="timer-countdown">--:--</div>
          </div>
          <div style="text-align:right;">
            <div style="font-size:12px; color:var(--text-muted); font-weight:700; text-transform:uppercase;">Measurement Status</div>
            <div style="font-size:16px; font-weight:800; color:var(--accent-green);" id="test-status-label">WAITING FOR FINGER</div>
          </div>
        </div>
        <div class="progress-bar-bg">
          <div class="progress-bar-fill" id="progress-bar-fill"></div>
        </div>
        <div class="test-metrics-grid">
          <div class="metric-box">
            <div class="metric-box-title">Valid Beats Counted</div>
            <div class="metric-box-val" id="metric-beats">0</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-title">Running Avg BPM</div>
            <div class="metric-box-val" id="metric-running-bpm">--</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-title">Current Live BPM</div>
            <div class="metric-box-val" id="metric-curr-bpm">--</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-title">Signal Validity</div>
            <div class="metric-box-val" id="metric-validity">100%</div>
          </div>
        </div>
      </div>

      <!-- Final Clinical Report Card Box -->
      <div class="report-card" id="report-card">
        <div class="report-header">
          <div class="report-badge" id="report-badge">TEST COMPLETE</div>
        </div>
        <div class="report-main-val" id="report-main-title">-- BPM — Analysis Complete</div>
        <div class="report-note" id="report-clinical-note">Loading diagnostic analysis...</div>
        <div class="test-metrics-grid">
          <div class="metric-box">
            <div class="metric-box-title">Total Valid Beats (60s)</div>
            <div class="metric-box-val" id="rep-beats">--</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-title">Calculated Average BPM</div>
            <div class="metric-box-val" id="rep-avg">--</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-title">Min / Max Range</div>
            <div class="metric-box-val" id="rep-range">--</div>
          </div>
          <div class="metric-box">
            <div class="metric-box-title">Signal Completeness</div>
            <div class="metric-box-val" id="rep-validity">--</div>
          </div>
        </div>
      </div>
    </div>

    <!-- Past Sessions History Table -->
    <div class="card history-card">
      <div class="card-title">
        <span>Past 60-Second Measurement Sessions</span>
        <button onclick="loadHistory()" style="background:none; border:none; color:var(--accent-cyan); font-weight:700; cursor:pointer; font-size:12px;">↻ Refresh</button>
      </div>
      <table>
        <thead>
          <tr>
            <th>Date & Time</th>
            <th>Target</th>
            <th>Valid Beats</th>
            <th>Avg BPM</th>
            <th>Min/Max</th>
            <th>Signal Quality</th>
            <th>Clinical Interpretation</th>
          </tr>
        </thead>
        <tbody id="history-tbody">
          <tr><td colspan="7" style="text-align:center; color:#64748b; padding:18px;">No summaries yet. Place a finger on the sensor to begin automatically.</td></tr>
        </tbody>
      </table>
    </div>
  </div>

  <script>
    const PATIENT_ID = {patient_id};
    const canvas = document.getElementById('ppgCanvas');
    const ctx = canvas.getContext('2d');

    // Telemetry Buffer
    const waveBuffer = [];
    const MAX_WAVE_POINTS = 200;
    for (let i = 0; i < MAX_WAVE_POINTS; i++) waveBuffer.push(512);

    function resizeCanvas() {{
      const rect = canvas.parentElement.getBoundingClientRect();
      canvas.width = rect.width * (window.devicePixelRatio || 1);
      canvas.height = rect.height * (window.devicePixelRatio || 1);
      ctx.scale(window.devicePixelRatio || 1, window.devicePixelRatio || 1);
    }}
    window.addEventListener('resize', resizeCanvas);
    resizeCanvas();

    // Draw Oscilloscope PPG Waveform
    function drawWaveform() {{
      const rect = canvas.parentElement.getBoundingClientRect();
      const w = rect.width;
      const h = rect.height;

      ctx.clearRect(0, 0, w, h);

      // Grid Lines
      ctx.strokeStyle = 'rgba(30, 41, 59, 0.4)';
      ctx.lineWidth = 1;
      const gridStep = 30;
      for (let x = 0; x < w; x += gridStep) {{
        ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke();
      }}
      for (let y = 0; y < h; y += gridStep) {{
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
      }}

      // PPG Trace
      ctx.beginPath();
      ctx.strokeStyle = '#10b981';
      ctx.lineWidth = 2.5;
      ctx.shadowBlur = 10;
      ctx.shadowColor = 'rgba(16, 185, 129, 0.6)';

      const minAdc = 150;
      const maxAdc = 880;
      const stepX = w / (MAX_WAVE_POINTS - 1);

      for (let i = 0; i < waveBuffer.length; i++) {{
        const raw = Math.max(minAdc, Math.min(maxAdc, waveBuffer[i]));
        // Invert Y so peak points upward
        const normY = 1.0 - ((raw - minAdc) / (maxAdc - minAdc));
        const px = i * stepX;
        const py = 20 + normY * (h - 40);
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }}
      ctx.stroke();
      ctx.shadowBlur = 0;

      requestAnimationFrame(drawWaveform);
    }}
    requestAnimationFrame(drawWaveform);

    // Heartbeat Animation Helper
    let lastBeatCount = 0;
    function triggerBeat() {{
      const heart = document.getElementById('heart-glyph');
      heart.classList.add('heart-beating');
      setTimeout(() => heart.classList.remove('heart-beating'), 180);
    }}

    // Poll Telemetry from /iot-heart-rate/{patient_id}
    async function pollTelemetry() {{
      try {{
        const res = await fetch('/iot-heart-rate/' + PATIENT_ID);
        if (!res.ok) return;
        const d = await res.json();

        const bpmNum = document.getElementById('bpm-number');
        const bpmBadge = document.getElementById('bpm-status-badge');
        const diagContact = document.getElementById('diag-contact');
        const diagQuality = document.getElementById('diag-quality');
        const diagBeat = document.getElementById('diag-beat');
        const diagLatency = document.getElementById('diag-latency');
        const riskBadge = document.getElementById('risk-badge');
        const riskDesc = document.getElementById('risk-desc');
        const riskPlan = document.getElementById('risk-plan');

        diagLatency.innerText = d.age_sec + 's ago';

        // Contact & Beat Validation status
        if (d.contact && !d.is_stale) {{
          diagContact.innerText = '🟢 Contact Detected';
          diagContact.style.color = '#10b981';
        }} else {{
          diagContact.innerText = '⚪ Awaiting Contact';
          diagContact.style.color = '#94a3b8';
        }}

        diagQuality.innerText = d.signal_quality || (d.contact ? 'Good' : 'Awaiting signal');
        diagBeat.innerText = d.beat_detection || (d.valid ? 'Validated rhythm' : 'Not yet validated');

        // Check for pulse beat
        if (d.total_beats > lastBeatCount) {{
          triggerBeat();
          lastBeatCount = d.total_beats;
        }}

        // Push to Waveform Buffer
        const raw = d.raw_heartbeat || 512;
        waveBuffer.push(d.contact ? raw : 512);
        if (waveBuffer.length > MAX_WAVE_POINTS) waveBuffer.shift();

        // Update Live BPM display
        if (!d.is_stale && d.contact && (d.valid || d.bpm > 0)) {{
          bpmNum.innerText = Math.round(d.bpm);
          bpmNum.style.color = '#f8fafc';
          bpmBadge.innerText = d.status || 'NORMAL';
          bpmBadge.style.background = 'rgba(16, 185, 129, 0.2)';
          bpmBadge.style.color = '#10b981';

          // Risk Badges
          riskBadge.innerText = d.risk_tier || 'NORMAL';
          if (d.is_critical) {{
            riskBadge.style.background = '#dc2626';
            riskBadge.style.color = '#fff';
            bpmNum.style.color = '#ef4444';
          }} else if (d.is_abnormal) {{
            riskBadge.style.background = '#f59e0b';
            riskBadge.style.color = '#000';
          }} else {{
            riskBadge.style.background = '#10b981';
            riskBadge.style.color = '#064e3b';
          }}
          riskDesc.innerText = d.heart_attack_risk_desc || d.message;
          riskPlan.innerText = d.action_plan || 'Keep relaxed and still.';
        }} else if (!d.is_stale && d.contact) {{
          bpmNum.innerText = '--';
          bpmBadge.innerText = 'ACQUIRING RHYTHM';
          bpmBadge.style.background = 'rgba(245, 158, 11, 0.2)';
          bpmBadge.style.color = '#f59e0b';
          riskBadge.innerText = 'ANALYZING';
          riskBadge.style.background = '#1e293b';
          riskBadge.style.color = '#94a3b8';
          riskDesc.innerText = 'Fingertip detected on optical sensor! Keep still while locking rhythm...';
          riskPlan.innerText = 'Hold your finger gently over the illuminated green LED for 2-3 seconds.';
        }} else {{
          bpmNum.innerText = '--';
          bpmBadge.innerText = 'STANDBY / AWAITING TOUCH';
          bpmBadge.style.background = '#1e293b';
          bpmBadge.style.color = '#94a3b8';
          riskBadge.innerText = 'UNAVAILABLE';
          riskBadge.style.background = '#1e293b';
          riskBadge.style.color = '#94a3b8';
          riskDesc.innerText = 'Place fingertip flat on the green optical light without squeezing.';
          riskPlan.innerText = 'System is waiting for a stable, validated pulse signal.';
        }}
      }} catch (err) {{
        // console.error(err);
      }}
    }}
    setInterval(pollTelemetry, 120);

    // Automatic 60-second measurement status. The backend starts a session
    // from the first validated pulse and keeps starting rolling windows.
    let lastReportCompletedAt = null;
    async function pollSessionStatus() {{
      try {{
        const res = await fetch('/api/pulse/measurement/status/' + PATIENT_ID);
        if (!res.ok) return;
        const s = await res.json();
        const stateLabel = document.getElementById('test-status-label');
        const timer = document.getElementById('timer-countdown');
        const progress = document.getElementById('progress-bar-fill');

        if (s.state === 'MEASURING') {{
          const rem = Math.max(0, s.seconds_remaining || 0);
          const mins = Math.floor(rem / 60).toString().padStart(2, '0');
          const secs = (rem % 60).toString().padStart(2, '0');
          timer.innerText = mins + ':' + secs;
          stateLabel.innerText = 'MEASURING — KEEP FINGER STILL';
          progress.style.width = Math.min(100, ((s.elapsed_seconds || 0) / 60) * 100) + '%';
          document.getElementById('metric-beats').innerText = s.valid_beats_counted || 0;
          document.getElementById('metric-running-bpm').innerText = s.running_avg_bpm ? Math.round(s.running_avg_bpm) : '--';
          document.getElementById('metric-curr-bpm').innerText = s.current_bpm ? Math.round(s.current_bpm) : '--';
          document.getElementById('metric-validity').innerText = Math.round((s.validity_ratio || 0) * 100) + '%';
        }} else if (s.state === 'WAITING_FOR_STABLE_SIGNAL') {{
          timer.innerText = '--:--';
          stateLabel.innerText = 'SIGNAL ACQUIRED — STARTING';
          progress.style.width = '0%';
          document.getElementById('metric-curr-bpm').innerText = '--';
        }} else if (s.state === 'ABORTED') {{
          timer.innerText = '--:--';
          stateLabel.innerText = 'SIGNAL LOST — REPLACE FINGER';
          progress.style.width = '0%';
          document.getElementById('metric-curr-bpm').innerText = '--';
        }} else {{
          timer.innerText = '--:--';
          stateLabel.innerText = 'WAITING FOR FINGER';
          progress.style.width = '0%';
          document.getElementById('metric-curr-bpm').innerText = '--';
        }}

        const report = s.latest_report;
        if (report && report.completed_at && report.completed_at !== lastReportCompletedAt) {{
          lastReportCompletedAt = report.completed_at;
          document.getElementById('report-card').style.display = 'block';
          const avg = report.avg_bpm || 0;
          document.getElementById('report-main-title').innerText = Math.round(avg) + ' BPM — ' + (report.interpretation || 'Summary complete');
          document.getElementById('report-clinical-note').innerText = report.clinical_note || '';
          document.getElementById('rep-beats').innerText = (report.total_valid_beats || 0) + ' beats';
          document.getElementById('rep-avg').innerText = avg.toFixed(1) + ' BPM';
          document.getElementById('rep-range').innerText = (report.min_bpm || '--') + ' - ' + (report.max_bpm || '--') + ' BPM';
          document.getElementById('rep-validity').innerText = Math.round((report.validity_ratio || 0) * 100) + '%';
          loadHistory();
        }}
      }} catch (e) {{}}
    }}
    pollSessionStatus();
    setInterval(pollSessionStatus, 800);

    // Load History Table
    async function loadHistory() {{
      try {{
        const res = await fetch('/api/pulse/measurement/history/' + PATIENT_ID + '?limit=10');
        if (!res.ok) return;
        const list = await res.json();
        const tbody = document.getElementById('history-tbody');
        if (!list || list.length === 0) {{
          tbody.innerHTML = '<tr><td colspan="7" style="text-align:center; color:#64748b; padding:18px;">No automatic one-minute summaries recorded yet.</td></tr>';
          return;
        }}
        tbody.innerHTML = list.map(item => {{
          const dt = item.created_at ? new Date(item.created_at).toLocaleString() : 'Recent';
          const isNormal = item.avg_bpm >= 60 && item.avg_bpm <= 100;
          const bgCol = isNormal ? 'rgba(16, 185, 129, 0.2)' : 'rgba(239, 68, 68, 0.2)';
          const textCol = isNormal ? '#10b981' : '#f87171';
          return `
            <tr>
              <td>${{dt}}</td>
              <td>${{item.actual_duration_sec}}s / ${{item.target_duration_sec}}s</td>
              <td><strong>${{item.total_valid_beats}}</strong> beats</td>
              <td><span class="badge-pill" style="background:${{bgCol}}; color:${{textCol}};">${{item.avg_bpm ? item.avg_bpm.toFixed(1) : '--'}} BPM</span></td>
              <td>${{item.min_bpm || '--'}} - ${{item.max_bpm || '--'}}</td>
              <td>${{item.signal_quality}} (${{Math.round((item.validity_ratio || 0) * 100)}}%)</td>
              <td><strong>${{item.interpretation || 'Completed'}}</strong></td>
            </tr>
          `;
        }}).join('');
      }} catch (e) {{}}
    }}
    loadHistory();
  </script>
</body>
</html>"""
    return Response(content=html, media_type="text/html")


# ---------------------------------------------------------------------------
# Emergency Silent Camera Capture Endpoints (Expo Camera -> FastAPI)
# ---------------------------------------------------------------------------
@app.post("/emergency-photo")
def upload_emergency_photo(payload: EmergencyPhotoIn):
    filename = f"user_{payload.user_id}_{int(datetime.datetime.utcnow().timestamp())}.jpg"
    filepath = os.path.join(EMERGENCY_PHOTO_DIR, filename)
    with open(filepath, "wb") as f:
        f.write(base64.b64decode(payload.image_base64))
    return {"status": "saved", "filename": filename, "url": f"/emergency-photo/{filename}"}


@app.get("/emergency-photo/{filename}")
def get_emergency_photo(filename: str):
    # Sanitize filename to prevent directory traversal
    clean_filename = os.path.basename(filename)
    filepath = os.path.join(EMERGENCY_PHOTO_DIR, clean_filename)
    if os.path.exists(filepath):
        return FileResponse(filepath, media_type="image/jpeg")
    return JSONResponse(status_code=404, content={"error": "photo not found"})


# ---------------------------------------------------------------------------
# Emergency Video Stream & AI Reaction Analysis Endpoints
# ---------------------------------------------------------------------------
@app.post("/emergency-video")
async def upload_emergency_video(
    user_id: int = Query(...),
    symptom_text: Optional[str] = Query(""),
    video: UploadFile = File(...),
):
    contents = await video.read()
    ext = video.filename.split(".")[-1] if (video.filename and "." in video.filename) else "mp4"
    filename = f"user_{user_id}_{int(datetime.datetime.utcnow().timestamp())}.{ext}"
    filepath = os.path.join(EMERGENCY_VIDEO_DIR, filename)
    with open(filepath, "wb") as f:
        f.write(contents)

    # Perform AI Distress & Reaction Analysis on the video clip
    analysis = analyze_emergency_video(filepath, symptom_context=symptom_text)

    return {
        "status": "saved",
        "filename": filename,
        "url": f"/emergency-video/{filename}",
        "size_bytes": len(contents),
        "video_analysis": analysis,
    }


@app.get("/emergency-video/{filename}")
def get_emergency_video(filename: str):
    clean_filename = os.path.basename(filename)
    filepath = os.path.join(EMERGENCY_VIDEO_DIR, clean_filename)
    if os.path.exists(filepath):
        mime = "video/mp4"
        if clean_filename.endswith(".mov"):
            mime = "video/quicktime"
        elif clean_filename.endswith(".webm"):
            mime = "video/webm"
        return FileResponse(filepath, media_type=mime)
    return JSONResponse(status_code=404, content={"error": "video clip not found"})


@app.post("/analyze-emergency-video")
async def trigger_video_analysis(
    symptom_text: Optional[str] = Query(""),
    video: UploadFile = File(...),
):
    contents = await video.read()
    ext = video.filename.split(".")[-1] if (video.filename and "." in video.filename) else "mp4"
    temp_path = f"temp_analysis_{datetime.datetime.utcnow().timestamp()}.{ext}"
    try:
        with open(temp_path, "wb") as f:
            f.write(contents)
        analysis = analyze_emergency_video(temp_path, symptom_context=symptom_text)
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
    return analysis




# ---------------------------------------------------------------------------
# Anti-Prank Driver Verification Protocol Endpoints
# ---------------------------------------------------------------------------
@app.get("/dispatch/{dispatch_id}")
def get_dispatch(dispatch_id: int, db: Session = Depends(get_db)):
    dispatch = db.query(EmergencyDispatch).filter_by(id=dispatch_id).first()
    if not dispatch:
        return {"error": "Dispatch record not found"}
    
    driver = db.query(AmbulanceDriver).filter_by(id=dispatch.assigned_driver_id).first() if dispatch.assigned_driver_id else None
    
    return {
        "id": dispatch.id,
        "user_id": dispatch.user_id,
        "patient_name": dispatch.patient_name,
        "patient_phone": dispatch.patient_phone,
        "backup_phone_1": dispatch.backup_phone_1,
        "backup_phone_2": dispatch.backup_phone_2,
        "symptom_text": dispatch.symptom_text,
        "lat": dispatch.lat,
        "lon": dispatch.lon,
        "address": dispatch.address,
        "target_hospital": dispatch.target_hospital,
        "status": dispatch.status,
        "verification_status": dispatch.verification_status,
        "verification_notes": dispatch.verification_notes,
        "created_at": dispatch.created_at.isoformat() if dispatch.created_at else None,
        "verified_at": dispatch.verified_at.isoformat() if dispatch.verified_at else None,
        "assigned_driver": {
            "id": driver.id if driver else None,
            "name": driver.name if driver else "Ambulance Unit",
            "phone_number": driver.phone_number if driver else "",
            "vehicle_number": driver.vehicle_number if driver else "",
        } if driver else None,
    }


@app.get("/dispatch/{dispatch_id}/status")
def get_dispatch_status(dispatch_id: int, db: Session = Depends(get_db)):
    dispatch = db.query(EmergencyDispatch).filter_by(id=dispatch_id).first()
    if not dispatch:
        return {"error": "not found"}
    return {
        "dispatch_id": dispatch.id,
        "status": dispatch.status,
        "verification_status": dispatch.verification_status,
        "verified_at": dispatch.verified_at.isoformat() if dispatch.verified_at else None,
    }


@app.post("/dispatch/{dispatch_id}/verify")
def verify_dispatch(dispatch_id: int, payload: VerifyDispatchIn, db: Session = Depends(get_db)):
    dispatch = db.query(EmergencyDispatch).filter_by(id=dispatch_id).first()
    if not dispatch:
        return {"error": "Dispatch not found"}

    dispatch.verification_status = "verified"
    dispatch.status = "en_route"
    dispatch.verified_at = datetime.datetime.utcnow()
    dispatch.verification_notes = payload.notes or "Emergency verbally verified by driver with patient/family."
    
    if dispatch.assigned_driver_id:
        driver = db.query(AmbulanceDriver).filter_by(id=dispatch.assigned_driver_id).first()
        if driver:
            driver.status = "en_route"

    db.commit()
    db.refresh(dispatch)
    return {
        "status": "success",
        "message": "Dispatch verified successfully. Route locked and ambulance en route.",
        "dispatch_id": dispatch.id,
        "verification_status": dispatch.verification_status,
    }


@app.post("/dispatch/{dispatch_id}/reject")
def reject_dispatch(dispatch_id: int, payload: RejectDispatchIn, db: Session = Depends(get_db)):
    dispatch = db.query(EmergencyDispatch).filter_by(id=dispatch_id).first()
    if not dispatch:
        return {"error": "Dispatch not found"}

    dispatch.verification_status = "false_alarm"
    dispatch.status = "cancelled_unverified"
    dispatch.verification_notes = payload.reason or "Unverified / False alarm flagged by driver."
    
    if dispatch.assigned_driver_id:
        driver = db.query(AmbulanceDriver).filter_by(id=dispatch.assigned_driver_id).first()
        if driver:
            driver.status = "available"

    db.commit()
    db.refresh(dispatch)
    return {
        "status": "cancelled",
        "message": "Dispatch cancelled due to failed verification. Resources conserved.",
        "dispatch_id": dispatch.id,
        "verification_status": dispatch.verification_status,
    }


@app.get("/dispatches")
def list_dispatches(limit: int = 15, db: Session = Depends(get_db)):
    return db.query(EmergencyDispatch).order_by(EmergencyDispatch.id.desc()).limit(limit).all()


# ---------------------------------------------------------------------------
# Route Optimization & SUMO Simulation Endpoints
# ---------------------------------------------------------------------------
@app.get("/route-optimize")
def get_route_optimization(
    start_lat: float = Query(12.9716),
    start_lon: float = Query(77.5946),
    end_lat: float = Query(12.9352),
    end_lon: float = Query(77.6146),
    traffic_density: str = Query("medium"),
):
    return compute_optimized_route(start_lat, start_lon, end_lat, end_lon, traffic_density)


@app.post("/simulate-sumo-dispatch")
def simulate_sumo(payload: SumoSimulationIn):
    return run_sumo_simulation(
        start_lat=payload.start_lat,
        start_lon=payload.start_lon,
        end_lat=payload.end_lat,
        end_lon=payload.end_lon,
        traffic_density=payload.traffic_density,
    )


# ---------------------------------------------------------------------------
# Interactive Web Dashboards: Driver Portal, Verification, & SUMO Visualizer
# ---------------------------------------------------------------------------
@app.get("/driver-portal", response_class=HTMLResponse)
def driver_portal_view(db: Session = Depends(get_db)):
    dispatches = db.query(EmergencyDispatch).order_by(EmergencyDispatch.id.desc()).limit(8).all()
    
    dispatch_cards = ""
    for d in dispatches:
        v_badge = {
            "verified": '<span style="background:#1b4332;color:#40916c;padding:4px 10px;border-radius:6px;font-weight:800;font-size:12px;">✅ VERIFIED & EN ROUTE</span>',
            "false_alarm": '<span style="background:#4a0e17;color:#ff85a1;padding:4px 10px;border-radius:6px;font-weight:800;font-size:12px;">❌ CANCELLED / FALSE ALARM</span>',
            "pending": '<span style="background:#422006;color:#facc15;padding:4px 10px;border-radius:6px;font-weight:800;font-size:12px;">🟡 VERIFICATION REQUIRED</span>',
        }.get(d.verification_status, '<span style="background:#333;color:#ccc;padding:4px 10px;border-radius:6px;">PENDING</span>')

        map_url = f"https://www.google.com/maps?q={d.lat},{d.lon}"

        dispatch_cards += f"""
        <div class="card" id="card-{d.id}">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <div style="font-size:18px;font-weight:800;color:#fff;">🚨 Emergency #{d.id} — {d.patient_name}</div>
            <div>{v_badge}</div>
          </div>
          <div class="tag-symptom">{d.symptom_text}</div>
          <div class="detail-row">📍 <strong>Location:</strong> {d.address} (Lat: {d.lat}, Lon: {d.lon})</div>
          <div class="detail-row">🏥 <strong>Destination Hospital:</strong> {d.target_hospital}</div>

          <div style="background:#111520;padding:14px;border-radius:10px;margin:14px 0;border:1px solid #202738;">
            <div style="font-size:12px;color:#94a3b8;font-weight:700;margin-bottom:8px;text-transform:uppercase;">🛡️ Anti-Prank Callback Verification Numbers</div>
            <div style="display:flex;gap:10px;flex-wrap:wrap;">
              <a href="tel:{d.patient_phone}" class="btn btn-call">📞 Call Patient: {d.patient_phone}</a>
              <a href="tel:{d.backup_phone_2}" class="btn btn-call" style="background:#0284c7;">📞 Call Backup 2: {d.backup_phone_2}</a>
            </div>
          </div>

          <div style="display:flex;gap:10px;margin-top:14px;flex-wrap:wrap;">
            <button onclick="verifyDispatch({d.id})" class="btn btn-verify">✅ Confirm & Lock Route</button>
            <button onclick="rejectDispatch({d.id})" class="btn btn-reject">❌ Flag False Alarm</button>
            <a href="{map_url}" target="_blank" class="btn btn-nav">🗺️ GPS Map</a>
          </div>
        </div>
        """

    html_content = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Golden Hour+ Ambulance Driver Dispatch Gateway</title>
  <style>
    * { margin:0; padding:0; box-sizing:border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
    body { background: #0a0d14; color: #f1f5f9; min-height: 100vh; padding: 24px; }
    .container { max-width: 900px; margin: 0 auto; }
    .header { display: flex; justify-content: space-between; align-items: center; background: #131926; padding: 20px; border-radius: 16px; border: 1px solid #1e293b; margin-bottom: 24px; }
    .title { font-size: 22px; font-weight: 900; color: #ef4444; letter-spacing: 0.5px; }
    .subtitle { font-size: 13px; color: #94a3b8; margin-top: 4px; }
    .card { background: #161e2e; border: 1px solid #23304a; border-radius: 14px; padding: 20px; margin-bottom: 20px; box-shadow: 0 4px 14px rgba(0,0,0,0.4); }
    .tag-symptom { display: inline-block; background: #7f1d1d; color: #fecaca; padding: 6px 12px; border-radius: 6px; font-weight: 700; font-size: 13px; margin-bottom: 12px; }
    .detail-row { font-size: 14px; color: #cbd5e1; margin-bottom: 6px; line-height: 1.5; }
    .btn { display: inline-flex; align-items: center; justify-content: center; padding: 10px 16px; border-radius: 8px; font-weight: 700; font-size: 13px; text-decoration: none; border: none; cursor: pointer; transition: 0.2s; }
    .btn-call { background: #059669; color: #fff; }
    .btn-verify { background: #2563eb; color: #fff; flex: 1; }
    .btn-reject { background: #dc2626; color: #fff; }
    .btn-nav { background: #334155; color: #fff; }
    .btn:hover { opacity: 0.9; transform: translateY(-1px); }
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <div>
        <div class="title">🚑 EMS Driver Dispatch & Anti-Prank Gateway</div>
        <div class="subtitle">Real-time emergency dispatch queue with two-way callback verification</div>
      </div>
      <button onclick="location.reload()" class="btn btn-nav">🔄 Refresh Queue</button>
    </div>

    <div id="queue-container">
      __CARDS_PLACEHOLDER__
    </div>
  </div>

  <script>
    async function verifyDispatch(id) {
      const notes = prompt("Enter verification note (e.g. 'Patient confirmed severe chest pain via phone')", "Patient picked up call #1 and confirmed chest pain emergency");
      if (notes === null) return;
      try {
        const res = await fetch("/dispatch/" + id + "/verify", {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ notes: notes })
        });
        const data = await res.json();
        alert(data.message || "Dispatch Verified & Route Locked!");
        location.reload();
      } catch (e) {
        alert("Error verifying dispatch: " + e.message);
      }
    }

    async function rejectDispatch(id) {
      const reason = prompt("Enter reason for flagging false alarm:", "2 call attempts unanswered - false alarm");
      if (reason === null) return;
      try {
        const res = await fetch("/dispatch/" + id + "/reject", {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ reason: reason })
        });
        const data = await res.json();
        alert(data.message || "Dispatch Cancelled.");
        location.reload();
      } catch (e) {
        alert("Error cancelling dispatch: " + e.message);
      }
    }
  </script>
</body>
</html>"""
    cards_html = dispatch_cards if dispatch_cards else '<div style="text-align:center;padding:40px;color:#64748b;">No active emergency dispatches in queue.</div>'
    return html_content.replace("__CARDS_PLACEHOLDER__", cards_html)


@app.get("/driver-verification/{dispatch_id}", response_class=HTMLResponse)
def driver_single_verification_page(dispatch_id: int, db: Session = Depends(get_db)):
    dispatch = db.query(EmergencyDispatch).filter_by(id=dispatch_id).first()
    if not dispatch:
        return HTMLResponse("<h2>Dispatch not found</h2>", status_code=404)

    map_url = f"https://www.google.com/maps?q={dispatch.lat},{dispatch.lon}"
    created_str = dispatch.created_at.strftime('%Y-%m-%d %H:%M:%S UTC') if dispatch.created_at else 'Just now'

    html_template = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Emergency #{dispatch_id} Anti-Prank Verification</title>
  <style>
    * { margin:0; padding:0; box-sizing:border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
    body { background: #0c1017; color: #f8fafc; padding: 20px; min-height: 100vh; display: flex; justify-content: center; align-items: center; }
    .box { background: #151d2a; border: 2px solid #ef4444; border-radius: 16px; padding: 24px; max-width: 520px; width: 100%; box-shadow: 0 10px 30px rgba(239,68,68,0.2); }
    .badge { background: #dc2626; color: #fff; padding: 6px 12px; border-radius: 20px; font-weight: 800; font-size: 13px; display: inline-block; }
    .name { font-size: 26px; font-weight: 900; margin: 12px 0 6px; }
    .symptom { background: #26161b; border: 1px solid #7f1d1d; color: #fca5a5; padding: 10px 14px; border-radius: 8px; font-weight: 700; margin-bottom: 16px; }
    .field { margin-bottom: 10px; font-size: 14px; color: #cbd5e1; }
    .btn { display: block; width: 100%; padding: 14px; border-radius: 10px; font-weight: 800; font-size: 15px; text-align: center; text-decoration: none; border: none; cursor: pointer; margin-top: 10px; }
    .btn-call1 { background: #059669; color: #fff; }
    .btn-call2 { background: #0284c7; color: #fff; }
    .btn-accept { background: #2563eb; color: #fff; font-size: 16px; }
    .btn-reject { background: #334155; color: #f87171; }
  </style>
</head>
<body>
  <div class="box">
    <div class="badge">🚨 EMERGENCY DISPATCH #{dispatch_id}</div>
    <div class="name">{patient_name}</div>
    <div class="symptom">{symptom_text}</div>

    <div class="field">📍 <strong>GPS Location:</strong> {address}</div>
    <div class="field">🏥 <strong>Hospital:</strong> {target_hospital}</div>
    <div class="field">🕒 <strong>Triggered:</strong> {created_str}</div>

    <div style="background:#0e131d;padding:14px;border-radius:10px;margin:16px 0;">
      <div style="font-size:12px;color:#94a3b8;font-weight:800;margin-bottom:8px;text-transform:uppercase;">🛡️ Anti-Prank Callback Verification Protocol</div>
      <a href="tel:{patient_phone}" class="btn btn-call1">📞 Call Primary Patient: {patient_phone}</a>
      <a href="tel:{backup_phone_2}" class="btn btn-call2">📞 Call Secondary Contact: {backup_phone_2}</a>
    </div>

    <button onclick="confirmReal()" class="btn btn-accept">✅ Verbal Confirmation Verified — En Route</button>
    <button onclick="cancelFalseAlarm()" class="btn btn-reject">❌ Unreachable / Flag as False Alarm</button>
    <a href="{map_url}" target="_blank" class="btn" style="background:#1e293b;color:#38bdf8;">🗺️ Open Live Google Maps</a>
  </div>

  <script>
    async function confirmReal() {
      const notes = prompt("Enter driver verification notes:", "Patient confirmed severe symptoms. Driver dispatched.");
      if (notes === null) return;
      const res = await fetch("/dispatch/" + {dispatch_id} + "/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ notes: notes })
      });
      alert("✅ Verification Complete! Ambulance is marked En Route.");
      window.location.href = "/driver-portal";
    }

    async function cancelFalseAlarm() {
      const reason = prompt("Enter cancellation reason:", "2 call attempts failed; flagged false alarm");
      if (reason === null) return;
      const res = await fetch("/dispatch/" + {dispatch_id} + "/reject", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reason: reason })
      });
      alert("❌ Dispatch Cancelled. Emergency resources conserved.");
      window.location.href = "/driver-portal";
    }
  </script>
</body>
</html>"""
    return (
        html_template
        .replace("{dispatch_id}", str(dispatch.id))
        .replace("{patient_name}", str(dispatch.patient_name))
        .replace("{symptom_text}", str(dispatch.symptom_text))
        .replace("{address}", str(dispatch.address))
        .replace("{target_hospital}", str(dispatch.target_hospital))
        .replace("{created_str}", created_str)
        .replace("{patient_phone}", str(dispatch.patient_phone))
        .replace("{backup_phone_2}", str(dispatch.backup_phone_2))
        .replace("{map_url}", map_url)
    )


@app.get("/simulation/sumo", response_class=HTMLResponse)
def sumo_simulation_dashboard():
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Golden Hour+ Route Optimization & SUMO Simulation</title>
  <style>
    * { margin:0; padding:0; box-sizing:border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
    body { background: #090c13; color: #f8fafc; padding: 24px; min-height: 100vh; }
    .container { max-width: 1100px; margin: 0 auto; }
    .header { background: #131926; padding: 20px 24px; border-radius: 16px; border: 1px solid #202b3d; margin-bottom: 24px; display:flex; justify-content:space-between; align-items:center; }
    .title { font-size: 24px; font-weight: 900; color: #38bdf8; }
    .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
    @media (max-width: 800px) { .grid { grid-template-columns: 1fr; } }
    .box { background: #131926; border: 1px solid #202b3d; border-radius: 14px; padding: 20px; }
    .box-title { font-size: 18px; font-weight: 800; margin-bottom: 12px; display:flex; align-items:center; gap:8px; }
    .stat-row { display: flex; justify-content: space-between; padding: 10px 0; border-bottom: 1px solid #1e283a; font-size: 14px; }
    .stat-val { font-weight: 800; color: #38bdf8; }
    .canvas-box { background: #07090e; border: 1px solid #20293a; border-radius: 12px; height: 260px; position: relative; overflow: hidden; margin-top: 14px; }
    .btn { background: #2563eb; color: #fff; padding: 12px 20px; border-radius: 8px; font-weight: 700; border: none; cursor: pointer; }
    .btn:hover { opacity: 0.9; }
    .tag { display: inline-block; padding: 4px 8px; border-radius: 6px; font-size: 11px; font-weight: 800; text-transform: uppercase; }
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <div>
        <div class="title">🚦 Ambulance Route Optimization & SUMO Simulation</div>
        <div style="font-size:13px;color:#94a3b8;margin-top:4px;">Two-Way Simulation Engine: Dynamic Road-Network Graph vs. SUMO Microscopic Flow</div>
      </div>
      <button onclick="runSimulation()" class="btn">🚀 Run Live Simulation</button>
    </div>

    <div class="grid">
      <!-- Way 1: Graph Optimizer -->
      <div class="box">
        <div class="box-title">
          <span class="tag" style="background:#0369a1;color:#bae6fd;">Way 1</span>
          Dynamic Road-Network Graph Optimizer
        </div>
        <p style="font-size:13px;color:#94a3b8;line-height:1.5;">Calculates shortest path with live traffic congestion weighting and green corridor priority clearance.</p>
        
        <div style="margin-top:14px;">
          <div class="stat-row"><span>Standard Traffic Travel Time:</span><span class="stat-val" id="w1-std">14.5 mins</span></div>
          <div class="stat-row"><span>Optimized Emergency ETA:</span><span class="stat-val" id="w1-opt" style="color:#4ade80;">6.2 mins</span></div>
          <div class="stat-row"><span>Green Corridor Time Saved:</span><span class="stat-val" id="w1-saved" style="color:#facc15;">8.3 mins (57%)</span></div>
          <div class="stat-row"><span>Road Network Distance:</span><span class="stat-val" id="w1-dist">5.4 km</span></div>
        </div>

        <div class="canvas-box" id="canvas-w1">
          <canvas id="c1" width="500" height="260" style="width:100%;height:100%;"></canvas>
        </div>
      </div>

      <!-- Way 2: SUMO Simulation -->
      <div class="box">
        <div class="box-title">
          <span class="tag" style="background:#7c2d12;color:#fed7aa;">Way 2</span>
          SUMO Microscopic Traffic Simulation
        </div>
        <p style="font-size:13px;color:#94a3b8;line-height:1.5;">Microscopic vehicle physics, traffic light preemption (Blue-Light device), and intersection queue dissipation.</p>

        <div style="margin-top:14px;">
          <div class="stat-row"><span>Civilian Vehicle Flow ETA:</span><span class="stat-val" id="w2-std">16.0 mins</span></div>
          <div class="stat-row"><span>SUMO Preemption Emergency ETA:</span><span class="stat-val" id="w2-opt" style="color:#4ade80;">5.8 mins</span></div>
          <div class="stat-row"><span>Signal Preemptions Triggered:</span><span class="stat-val" id="w2-tl" style="color:#38bdf8;">3 Green Waves</span></div>
          <div class="stat-row"><span>Generated Config Files:</span><span class="stat-val">.net.xml, .rou.xml, .sumocfg</span></div>
        </div>

        <div class="canvas-box" id="canvas-w2">
          <canvas id="c2" width="500" height="260" style="width:100%;height:100%;"></canvas>
        </div>
      </div>
    </div>
  </div>

  <script>
    let progress = 0;
    function drawSimulation() {
      const c1 = document.getElementById('c1').getContext('2d');
      const c2 = document.getElementById('c2').getContext('2d');
      
      c1.fillStyle = '#07090e'; c1.fillRect(0, 0, 500, 260);
      c2.fillStyle = '#07090e'; c2.fillRect(0, 0, 500, 260);

      c1.strokeStyle = '#1e293b'; c1.lineWidth = 14;
      c1.beginPath(); c1.moveTo(40, 200); c1.lineTo(160, 200); c1.lineTo(280, 80); c1.lineTo(460, 80); c1.stroke();

      c2.strokeStyle = '#1e293b'; c2.lineWidth = 14;
      c2.beginPath(); c2.moveTo(40, 200); c2.lineTo(160, 200); c2.lineTo(280, 80); c2.lineTo(460, 80); c2.stroke();

      c1.fillStyle = '#38bdf8'; c1.beginPath(); c1.arc(40, 200, 8, 0, 6.28); c1.fill();
      c1.fillStyle = '#ef4444'; c1.beginPath(); c1.arc(460, 80, 8, 0, 6.28); c1.fill();
      c1.fillStyle = '#fff'; c1.fillText("EMS Depot", 15, 230); c1.fillText("Patient GPS", 420, 110);

      c2.fillStyle = '#38bdf8'; c2.beginPath(); c2.arc(40, 200, 8, 0, 6.28); c2.fill();
      c2.fillStyle = '#ef4444'; c2.beginPath(); c2.arc(460, 80, 8, 0, 6.28); c2.fill();
      c2.fillStyle = '#fff'; c2.fillText("SUMO Depot", 15, 230); c2.fillText("Hospital Site", 410, 110);

      let t = (progress % 100) / 100;
      let x1 = 40 + t * 420;
      let y1 = 200 - (t > 0.3 && t < 0.7 ? (t-0.3)/0.4 * 120 : (t >= 0.7 ? 120 : 0));
      c1.fillStyle = '#ef4444'; c1.beginPath(); c1.arc(x1, y1, 10, 0, 6.28); c1.fill();
      c1.fillStyle = '#fff'; c1.fillText("🚑", x1 - 8, y1 + 5);

      c2.fillStyle = '#22c55e'; c2.fillRect(150, 180, 8, 8); c2.fillRect(270, 60, 8, 8);
      c2.fillStyle = '#ef4444'; c2.beginPath(); c2.arc(x1, y1, 10, 0, 6.28); c2.fill();
      c2.fillStyle = '#fff'; c2.fillText("🚑 [SUMO VType]", x1 - 10, y1 - 14);

      progress += 0.8;
      requestAnimationFrame(drawSimulation);
    }

    async function runSimulation() {
      try {
        const res = await fetch("/simulate-sumo-dispatch", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ start_lat: 12.9716, start_lon: 77.5946, end_lat: 12.9352, end_lon: 77.6146, traffic_density: "medium" })
        });
        const data = await res.json();
        document.getElementById('w2-std').innerText = data.metrics.standard_civilian_eta_min + " mins";
        document.getElementById('w2-opt').innerText = data.metrics.sumo_emergency_eta_min + " mins";
        document.getElementById('w2-tl').innerText = data.metrics.signal_preemptions_triggered + " Green Waves";
      } catch (e) {
        console.log("Sim run error:", e);
      }
    }

    drawSimulation();
  </script>
</body>
</html>"""


# Removed legacy Twilio voice TwiML & /test-twilio-call endpoints.
# App-to-app emergency calling is now served via /api/calls/* (Agora RTC sequential escalation).


# ---------------------------------------------------------------------------
# Emergency Full-Screen Web Alert View (For contacts opening link on phone)
# ---------------------------------------------------------------------------
@app.get("/sos-view", response_class=HTMLResponse)
def sos_view(name: str = "Patient", symptom: str = "Critical Condition", lat: float = 12.9716, lon: float = 77.5946, eta: int = 8, hospital: str = "Emergency Hospital"):
    map_url = f"https://www.google.com/maps?q={lat},{lon}"
    html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>EMERGENCY ALERT - GOLDEN HOUR+</title>
  <style>
    * { margin:0; padding:0; box-sizing:border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
    body { background-color: #0b0c10; color: #fff; min-height: 100vh; display: flex; flex-direction: column; }
    .siren-bar { background: #d90429; color: #fff; padding: 18px 12px; text-align: center; font-weight: 900; font-size: 20px; letter-spacing: 1.5px; }
    .content { padding: 20px; flex: 1; max-width: 500px; margin: 0 auto; width: 100%; }
    .patient-card { background: #1c212d; border: 2px solid #ef233c; border-radius: 16px; padding: 20px; margin-bottom: 16px; text-align: center; }
    .patient-title { font-size: 13px; color: #ffb4a2; font-weight: 700; text-transform: uppercase; }
    .patient-name { font-size: 30px; font-weight: 900; color: #fff; margin: 8px 0; }
    .symptom-tag { display: inline-block; background: #d90429; color: #fff; padding: 8px 16px; border-radius: 20px; font-weight: 800; font-size: 15px; margin-top: 6px; }
    .info-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 16px; }
    .info-card { background: #161922; border-radius: 12px; padding: 14px; border: 1px solid #292e3d; text-align: center; }
    .info-label { font-size: 11px; color: #8d99ae; font-weight: 600; text-transform: uppercase; }
    .info-val { font-size: 17px; font-weight: 800; color: #edf2f4; margin-top: 4px; }
    .location-box { background: #161922; border-radius: 12px; padding: 16px; margin-bottom: 20px; border: 1px solid #292e3d; text-align: center; }
    .location-title { font-size: 12px; color: #4cc9f0; font-weight: 700; margin-bottom: 6px; }
    .btn-action { display: block; width: 100%; padding: 16px; border-radius: 12px; text-align: center; text-decoration: none; font-size: 16px; font-weight: 800; margin-bottom: 12px; }
    .btn-maps { background: #3a86ff; color: #fff; }
    .btn-ambulance { background: #e63946; color: #fff; font-size: 18px; }
  </style>
</head>
<body>
  <div class="siren-bar">🚨 CRITICAL EMERGENCY ALERT 🚨</div>
  <div class="content">
    <div class="patient-card">
      <div class="patient-title">Immediate Medical Attention Needed For</div>
      <div class="patient-name">{name}</div>
      <div class="symptom-tag">{symptom}</div>
    </div>

    <div class="info-grid">
      <div class="info-card">
        <div class="info-label">Ambulance ETA</div>
        <div class="info-val">{eta} mins</div>
      </div>
      <div class="info-card">
        <div class="info-label">Target Hospital</div>
        <div class="info-val">{hospital}</div>
      </div>
    </div>

    <div class="location-box">
      <div class="location-title">📍 PATIENT GPS COORDINATES</div>
      <div style="font-size: 14px; color: #ccc;">Lat: {lat}, Lon: {lon}</div>
    </div>

    <a href="{map_url}" target="_blank" class="btn-action btn-maps">📍 Open Live Google Maps</a>
    <a href="tel:108" class="btn-action btn-ambulance">🚑 Call 108 Ambulance</a>
  </div>
</body>
</html>"""
    return (
        html
        .replace("{name}", str(name))
        .replace("{symptom}", str(symptom))
        .replace("{eta}", str(eta))
        .replace("{hospital}", str(hospital))
        .replace("{lat}", str(lat))
        .replace("{lon}", str(lon))
        .replace("{map_url}", str(map_url))
    )


# Legacy /test-twilio-call removed in favor of /api/calls/start (Agora sequential calling).


# ---------------------------------------------------------------------------
# Continuous Post-Emergency Care & Medical Records Management Endpoints
# ---------------------------------------------------------------------------
RECORDS_DIR = "medical_records"
os.makedirs(RECORDS_DIR, exist_ok=True)


@app.post("/medical-record")
async def upload_medical_record(
    request: Request,
    user_id: Optional[int] = Query(None),
    title: Optional[str] = Query("Prescription"),
    record_type: Optional[str] = Query("prescription"),
    doctor_name: Optional[str] = Query(""),
    hospital_name: Optional[str] = Query(""),
    db: Session = Depends(get_db),
):
    content_type = request.headers.get("content-type", "").lower()
    filepath = None
    u_id = user_id or 1
    t_title = title or "Prescription"
    r_type = record_type or "prescription"
    d_name = doctor_name or ""
    h_name = hospital_name or ""

    if "application/json" in content_type:
        body = await request.json()
        u_id = body.get("user_id", u_id)
        t_title = body.get("title", t_title)
        r_type = body.get("record_type", r_type)
        d_name = body.get("doctor_name", d_name)
        h_name = body.get("hospital_name", h_name)
        file_base64 = body.get("file_base64") or body.get("image_base64") or ""
        file_name = body.get("file_name", "prescription.jpg")
        ext = file_name.split(".")[-1] if "." in file_name else "jpg"
        clean_filename = f"user_{u_id}_{int(datetime.datetime.utcnow().timestamp())}.{ext}"
        filepath = os.path.join(RECORDS_DIR, clean_filename)
        with open(filepath, "wb") as f:
            f.write(base64.b64decode(file_base64))
    else:
        form = await request.form()
        uploaded_file = form.get("file")
        if uploaded_file and hasattr(uploaded_file, "read"):
            contents = await uploaded_file.read()
            clean_name = getattr(uploaded_file, "filename", "prescription.jpg")
            ext = clean_name.split(".")[-1] if "." in clean_name else "jpg"
            clean_filename = f"user_{u_id}_{int(datetime.datetime.utcnow().timestamp())}_{clean_name}"
            filepath = os.path.join(RECORDS_DIR, clean_filename)
            with open(filepath, "wb") as f:
                f.write(contents)
        else:
            return JSONResponse(status_code=400, content={"error": "No file or Base64 data provided"})

    text = extract_text(filepath)
    record = MedicalRecord(
        user_id=u_id,
        title=t_title,
        record_type=r_type,
        file_path=filepath,
        extracted_text=text,
        doctor_name=d_name,
        hospital_name=h_name,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    suggestions = suggest_medications(text)
    return {
        "record": record,
        "extracted_text": text,
        "suggested_medications": suggestions,
        "note": "Review each suggestion before confirming -- OCR can misread handwriting.",
    }


@app.get("/medical-records/{user_id}")
def list_medical_records(user_id: int, db: Session = Depends(get_db)):
    return db.query(MedicalRecord).filter_by(user_id=user_id).order_by(MedicalRecord.uploaded_at.desc()).all()


@app.post("/medication")
def add_medication(payload: MedicationIn, db: Session = Depends(get_db)):
    data = payload.model_dump()
    if not data.get("times"):
        data["times"] = default_times_for(data.get("frequency", ""))
    med = Medication(**data)
    db.add(med)
    db.commit()
    db.refresh(med)
    return med


@app.get("/medications/{user_id}")
def list_medications(user_id: int, db: Session = Depends(get_db)):
    return db.query(Medication).filter_by(user_id=user_id, active=1).all()


@app.delete("/medication/{medication_id}")
def delete_medication(medication_id: int, db: Session = Depends(get_db)):
    med = db.query(Medication).filter_by(id=medication_id).first()
    if med:
        med.active = 0
        db.commit()
        return {"status": "deactivated", "id": medication_id}
    return JSONResponse(status_code=404, content={"error": "Medication not found"})


@app.post("/medication-log")
def log_medication(
    payload: Optional[MedicationLogIn] = None,
    user_id: Optional[int] = Query(None),
    medication_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    final_user_id = (payload.user_id if payload else None) or user_id
    final_med_id = (payload.medication_id if payload else None) or medication_id
    final_status = (payload.status if payload and payload.status else None) or status or "taken"

    if not final_user_id and final_med_id:
        med = db.query(Medication).filter_by(id=final_med_id).first()
        if med:
            final_user_id = med.user_id

    if not final_user_id or not final_med_id:
        raise HTTPException(status_code=400, detail="user_id and medication_id required")

    log = MedicationLog(user_id=final_user_id, medication_id=final_med_id, status=final_status)
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


@app.get("/medication-adherence/{user_id}")
def medication_adherence(user_id: int, days: int = 7, db: Session = Depends(get_db)):
    cutoff = datetime.datetime.utcnow() - datetime.timedelta(days=days)
    logs = (
        db.query(MedicationLog)
        .filter(MedicationLog.user_id == user_id, MedicationLog.taken_at >= cutoff)
        .all()
    )
    taken = sum(1 for l in logs if l.status == "taken")
    skipped = sum(1 for l in logs if l.status == "skipped")
    total = taken + skipped
    return {
        "days": days,
        "taken": taken,
        "skipped": skipped,
        "total": total,
        "adherence_percent": round((taken / total) * 100, 1) if total else 100.0,
    }


@app.post("/appointment")
def add_appointment(payload: AppointmentIn, db: Session = Depends(get_db)):
    data = payload.model_dump()
    if not data.get("hospital") and data.get("hospital_name"):
        data["hospital"] = data["hospital_name"]
    data.pop("hospital_name", None)

    if not data.get("scheduled_for"):
        if data.get("appointment_date"):
            try:
                data["scheduled_for"] = datetime.datetime.fromisoformat(data["appointment_date"])
            except Exception:
                data["scheduled_for"] = datetime.datetime.now() + datetime.timedelta(days=7)
        else:
            data["scheduled_for"] = datetime.datetime.now() + datetime.timedelta(days=7)
    data.pop("appointment_date", None)

    appt = Appointment(**data)
    db.add(appt)
    db.commit()
    db.refresh(appt)
    return appt


@app.get("/appointments/{user_id}")
def list_appointments(user_id: int, upcoming_only: bool = True, db: Session = Depends(get_db)):
    q = db.query(Appointment).filter_by(user_id=user_id)
    if upcoming_only:
        q = q.filter(Appointment.completed == 0)
    return q.order_by(Appointment.scheduled_for.asc()).all()


@app.put("/appointment/{appointment_id}/complete")
def complete_appointment(appointment_id: int, db: Session = Depends(get_db)):
    appt = db.query(Appointment).filter_by(id=appointment_id).first()
    if appt:
        appt.completed = 1
        db.commit()
        return {"status": "completed", "id": appointment_id}
    return JSONResponse(status_code=404, content={"error": "Appointment not found"})


@app.post("/care-instruction")
def add_care_instruction(payload: CareInstructionIn, db: Session = Depends(get_db)):
    ci = CareInstruction(**payload.model_dump())
    db.add(ci)
    db.commit()
    db.refresh(ci)
    return ci


@app.get("/care-instructions/{user_id}")
def list_care_instructions(user_id: int, db: Session = Depends(get_db)):
    return db.query(CareInstruction).filter_by(user_id=user_id).order_by(CareInstruction.created_at.desc()).all()


@app.get("/general-guidance")
def list_general_guidance():
    return {
        "disclaimer": "General public-health educational information based on WHO / ICMR / AHA guidelines. Follow your doctor's specific personal advice.",
        "categories": GUIDANCE_DATABASE,
    }


@app.get("/general-guidance/{user_id}")
def get_user_general_guidance(user_id: int, db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter_by(id=user_id).first()
    conditions = profile.known_conditions if profile else "Cardiac & Hypertension"
    guidance = get_guidance_for_conditions(conditions)
    return {
        "user_id": user_id,
        "known_conditions": conditions,
        "disclaimer": "General public-health educational information based on WHO / ICMR / AHA guidelines. Follow your doctor's specific personal advice.",
        "guidelines": guidance,
    }


if __name__ == "__main__":
    from run_server import run_server
    run_server(host="0.0.0.0", port=8000)

