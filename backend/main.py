from collections import defaultdict
from typing import Optional, List
import datetime
import math
from fastapi import FastAPI, Depends, UploadFile, File, Response, Query
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import Base, engine, get_db, run_sqlite_migrations
from models import UserProfile, SymptomLog, EmergencyContact, Doctor, AmbulanceDriver, EmergencyDispatch
from risk_engine import classify_risk
from validation import validate_before_escalation
from notify import (
    notify_all_contacts,
    trigger_call_alert,
    send_callmebot_whatsapp,
    send_sms_alert,
    format_phone_number,
    request_twilio_caller_id_verification,
    test_twilio_call,
    get_twilio_account_status,
)
from location import reverse_geocode, maps_link
from ambulance import select_best_ambulance, compute_optimized_route, DEFAULT_DRIVERS
from hospital_match import match_hospital
from voice import transcribe_audio
from sumo_sim import run_sumo_simulation, generate_sumo_xml_files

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


# ---------------------------------------------------------------------------
# Startup Seeding Helper
# ---------------------------------------------------------------------------
def auto_seed_data(db: Session):
    """Ensures rich demo doctors and ambulance drivers exist on initial launch."""
    try:
        existing_docs = db.query(Doctor).all()
        # Seed if empty or missing new specialties like Dentist or ENT
        has_dentist = any(d.specialty == "Dentist" for d in existing_docs)
        if len(existing_docs) < 8 or not has_dentist:
            db.query(Doctor).delete()
            initial_doctors = [
                Doctor(
                    name="Dr. Sandeep Hegde",
                    specialty="Dentist",
                    status="available",
                    video_room_url="https://meet.jit.si/GoldenHourPlus_Dentist_DrSandeep#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
                    city="Bengaluru",
                    experience_years=13,
                    rating=4.92,
                    hospital_affiliation="Apex Dental & Maxillofacial Care, Bengaluru",
                    phone_number="+919886111006",
                ),
                Doctor(
                    name="Dr. Meera Nambiar",
                    specialty="ENT Specialist",
                    status="available",
                    video_room_url="https://meet.jit.si/GoldenHourPlus_ENT_DrMeera#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
                    city="Bengaluru",
                    experience_years=11,
                    rating=4.88,
                    hospital_affiliation="Apollo ENT & Sinus Institute, Bengaluru",
                    phone_number="+919886111007",
                ),
                Doctor(
                    name="Dr. Arvind Swaminathan",
                    specialty="Cardiologist",
                    status="available",
                    video_room_url="https://meet.jit.si/GoldenHourPlus_Cardio_DrArvind#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
                    city="Bengaluru",
                    experience_years=15,
                    rating=4.95,
                    hospital_affiliation="Apollo Cardiology Institute, Bengaluru",
                    phone_number="+919886111001",
                ),
                Doctor(
                    name="Dr. Radhika Sen",
                    specialty="Neurologist",
                    status="available",
                    video_room_url="https://meet.jit.si/GoldenHourPlus_Neuro_DrRadhika#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
                    city="Bengaluru",
                    experience_years=12,
                    rating=4.88,
                    hospital_affiliation="NIMHANS Neuro Care, Bengaluru",
                    phone_number="+919886111002",
                ),
                Doctor(
                    name="Dr. Priya Kulkarni",
                    specialty="Pulmonologist",
                    status="available",
                    video_room_url="https://meet.jit.si/GoldenHourPlus_Pulmo_DrPriya#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
                    city="Bengaluru",
                    experience_years=10,
                    rating=4.92,
                    hospital_affiliation="City Chest & Allergy Clinic, Bengaluru",
                    phone_number="+919886111003",
                ),
                Doctor(
                    name="Dr. Vikram Deshmukh",
                    specialty="Orthopedic Specialist",
                    status="available",
                    video_room_url="https://meet.jit.si/GoldenHourPlus_Ortho_DrVikram#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
                    city="Bengaluru",
                    experience_years=14,
                    rating=4.75,
                    hospital_affiliation="Fortis Bone & Joint Hospital, Bengaluru",
                    phone_number="+919886111004",
                ),
                Doctor(
                    name="Dr. Shalini Verghese",
                    specialty="Gastroenterologist",
                    status="available",
                    video_room_url="https://meet.jit.si/GoldenHourPlus_Gastro_DrShalini#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
                    city="Bengaluru",
                    experience_years=12,
                    rating=4.85,
                    hospital_affiliation="Columbia Asia Gastro Care, Bengaluru",
                    phone_number="+919886111008",
                ),
                Doctor(
                    name="Dr. Rohan Mehra",
                    specialty="Dermatologist",
                    status="available",
                    video_room_url="https://meet.jit.si/GoldenHourPlus_Derma_DrRohan#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
                    city="Bengaluru",
                    experience_years=9,
                    rating=4.86,
                    hospital_affiliation="Skin & Allergy Specialty Center, Bengaluru",
                    phone_number="+919886111009",
                ),
                Doctor(
                    name="Dr. Anitha Rao",
                    specialty="General Physician",
                    status="available",
                    video_room_url="https://meet.jit.si/GoldenHourPlus_General_DrAnitha#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
                    city="Bengaluru",
                    experience_years=8,
                    rating=4.90,
                    hospital_affiliation="Manipal Multispecialty Hospital, Bengaluru",
                    phone_number="+919886111005",
                ),
            ]
            db.add_all(initial_doctors)
            db.commit()


        if db.query(AmbulanceDriver).count() == 0:
            initial_drivers = [
                AmbulanceDriver(
                    name=d["name"],
                    phone_number=d["phone_number"],
                    vehicle_number=d["vehicle_number"],
                    city=d["city"],
                    lat=d["lat"],
                    lon=d["lon"],
                    status=d["status"],
                    base_station=d["base_station"],
                )
                for d in DEFAULT_DRIVERS
            ]
            db.add_all(initial_drivers)
            db.commit()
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
            "Ambulance Dispatch & Route Optimization (SUMO + Road Graph)",
            "Anti-Prank Verification Protocol Gateway",
            "Symptom-Matched Telehealth & Video Consultation",
        ],
    }


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------
class ProfileIn(BaseModel):
    name: str
    age: int
    known_conditions: str = ""
    allergies: str = ""
    emergency_contacts: str = ""


class ProfileUpdateIn(BaseModel):
    name: str | None = None
    age: int | None = None
    known_conditions: str | None = None
    allergies: str | None = None
    emergency_contacts: str | None = None


class ContactIn(BaseModel):
    user_id: int
    name: str
    phone_number: str
    relationship: Optional[str] = ""
    callmebot_api_key: Optional[str] = ""


class ContactUpdateIn(BaseModel):
    name: str | None = None
    phone_number: str | None = None
    relationship: str | None = None
    callmebot_api_key: str | None = None


class SymptomIn(BaseModel):
    user_id: int
    symptom_text: str
    heart_rate: float | None = None
    recent_activity: bool = False


class TriggerEmergencyIn(BaseModel):
    user_id: int
    lat: float = 12.9716
    lon: float = 77.5946
    symptom_text: str = ""
    repeat_calls: int = 2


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


# ---------------------------------------------------------------------------
# Clinical Specialty Matching Helper
# ---------------------------------------------------------------------------
def map_symptom_to_specialty(symptom_text: str) -> dict:
    text = (symptom_text or "").lower().strip()

    # 1. Cardiac
    if any(k in text for k in ["chest pain", "heart", "angina", "cardiac", "palpitations", "pressure in chest", "left arm pain"]):
        return {"specialty": "Cardiologist", "category": "Cardiac Care", "urgency": "High"}

    # 2. Neurology & Stroke
    if any(k in text for k in ["migraine", "stroke", "numbness", "slurred", "vision blur", "blur", "headache", "dizziness", "seizure", "paralysis", "fainting"]):
        return {"specialty": "Neurologist", "category": "Neurology & Stroke", "urgency": "High" if "stroke" in text or "numbness" in text else "Moderate"}

    # 3. Dental & Oral (Tooth pain, cavities, gum swelling)
    if any(k in text for k in ["tooth", "toothache", "teeth", "dental", "gum", "jaw pain", "cavity", "bleeding gum", "molar", "dentist", "mouth pain"]):
        return {"specialty": "Dentist", "category": "Dental & Oral Care", "urgency": "Moderate"}

    # 4. Ear, Nose & Throat (ENT)
    if any(k in text for k in ["ear pain", "earache", "ear", "sore throat", "throat pain", "throat", "tonsils", "sinus", "nasal", "nose"]):
        return {"specialty": "ENT Specialist", "category": "Ear, Nose & Throat", "urgency": "Moderate"}

    # 5. Pulmonology & Respiratory
    if any(k in text for k in ["breathless", "asthma", "wheezing", "cough", "lung", "respiratory", "cant breathe", "can't breathe", "shortness of breath"]):
        return {"specialty": "Pulmonologist", "category": "Pulmonology & Respiratory", "urgency": "High" if "breathe" in text else "Moderate"}

    # 6. Orthopedics & Joint/Bone/Back Pains
    if any(k in text for k in ["fracture", "bone", "joint pain", "sprain", "knee", "spine", "back pain", "swelling", "dislocation", "muscle pain", "body pain"]):
        return {"specialty": "Orthopedic Specialist", "category": "Orthopedics & Trauma", "urgency": "Moderate"}

    # 7. Gastroenterology & Stomach Pains
    if any(k in text for k in ["stomach", "vomiting", "abdomen", "gastric", "diarrhea", "nausea", "food poisoning", "acid reflux", "abdominal"]):
        return {"specialty": "Gastroenterologist", "category": "Gastroenterology", "urgency": "Moderate"}

    # 8. Dermatology & Skin Allergies
    if any(k in text for k in ["rash", "skin", "allergy", "burn", "itching", "hives"]):
        return {"specialty": "Dermatologist", "category": "Dermatology", "urgency": "Low"}

    # 9. General Medicine Fallback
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


@app.get("/profile/{user_id}")
def get_profile(user_id: int, db: Session = Depends(get_db)):
    return db.query(UserProfile).filter_by(id=user_id).first()


@app.put("/profile/{user_id}")
def update_profile(user_id: int, payload: ProfileUpdateIn, db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter_by(id=user_id).first()
    if not profile:
        return {"error": "profile not found"}
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)
    db.commit()
    db.refresh(profile)
    return profile


# ---------------------------------------------------------------------------
# Emergency Contacts Endpoints
# ---------------------------------------------------------------------------
@app.post("/emergency-contact")
def add_contact(payload: ContactIn, db: Session = Depends(get_db)):
    contact = EmergencyContact(**payload.model_dump())
    db.add(contact)
    db.commit()
    db.refresh(contact)
    return contact


@app.get("/emergency-contacts/{user_id}")
def list_contacts(user_id: int, db: Session = Depends(get_db)):
    return db.query(EmergencyContact).filter_by(user_id=user_id).all()


@app.put("/emergency-contact/{contact_id}")
def update_contact(contact_id: int, payload: ContactUpdateIn, db: Session = Depends(get_db)):
    contact = db.query(EmergencyContact).filter_by(id=contact_id).first()
    if not contact:
        return {"error": "contact not found"}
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
# Twilio Account & Caller ID Verification Endpoints
# ---------------------------------------------------------------------------
@app.get("/twilio/status")
def twilio_status():
    """Returns Twilio account configuration, trial status, and verified caller ID instructions."""
    return get_twilio_account_status()


@app.post("/twilio/verify-caller-id")
def twilio_verify_caller_id(payload: TwilioVerifyIn):
    """
    Triggers an automated Twilio verification call to register a new phone number as a Verified Caller ID.
    Twilio will call this phone number and provide/ask for a 6-digit validation code.
    """
    return request_twilio_caller_id_verification(payload.phone_number, payload.friendly_name)


@app.post("/twilio/test-call")
def twilio_test_call(payload: TwilioTestCallIn):
    """
    Places an immediate test voice call to verify if Twilio can reach this number.
    Returns whether the call was successfully dispatched or if it requires Twilio verification.
    """
    return test_twilio_call(payload.phone_number, payload.patient_name)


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
async def transcribe_voice(
    audio: UploadFile = File(...),
):
    contents = await audio.read()
    ext = audio.filename.split(".")[-1] if audio.filename else "wav"
    temp_path = f"temp_voice_{datetime.datetime.utcnow().timestamp()}.{ext}"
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

    return {
        "transcribed_text": transcribed["text"],
        "detected_language": transcribed["language"],
        "word_count": len(transcribed["text"].split()) if transcribed["text"] else 0,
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
def match_doctors(symptom: str = "", city: str = "Bengaluru", db: Session = Depends(get_db)):
    specialty_info = map_symptom_to_specialty(symptom)
    target_specialty = specialty_info["specialty"]

    # 1. Matched specialty doctors in user's city
    matched_city = (
        db.query(Doctor)
        .filter(Doctor.specialty == target_specialty, Doctor.city == city)
        .all()
    )

    # 2. Matched specialty doctors in other regions
    matched_all = (
        db.query(Doctor)
        .filter(Doctor.specialty == target_specialty)
        .all()
    )

    # 3. All other specialists for the directory
    other_docs = (
        db.query(Doctor)
        .filter(Doctor.specialty != target_specialty)
        .all()
    )

    # Order: City match -> Other match -> All other doctors
    seen_ids = set()
    combined_list = []
    for d in (matched_city + matched_all + other_docs):
        if d.id not in seen_ids:
            seen_ids.add(d.id)
            combined_list.append(d)

    if not combined_list:
        combined_list = db.query(Doctor).all()


    doctor_results = []
    for doc in combined_list:
        room_url = doc.video_room_url or f"https://meet.jit.si/GoldenHourPlus_Consult_{doc.id}"
        doctor_results.append({
            "id": doc.id,
            "name": doc.name,
            "specialty": doc.specialty,
            "status": doc.status,
            "city": doc.city or "Bengaluru",
            "experience_years": doc.experience_years or 10,
            "rating": doc.rating or 4.9,
            "hospital_affiliation": doc.hospital_affiliation or "City Medical Center",
            "video_room_url": room_url,
            "phone_number": doc.phone_number or "+919886000000",
            "is_matched_specialty": doc.specialty.lower() == target_specialty.lower(),
        })

    return {
        "symptom": symptom,
        "specialty_category": specialty_info["category"],
        "matched_specialty": target_specialty,
        "urgency": specialty_info["urgency"],
        "count": len(doctor_results),
        "doctors": doctor_results,
    }


@app.get("/doctors")
def list_doctors(db: Session = Depends(get_db)):
    return db.query(Doctor).all()


@app.post("/seed-demo-doctors")
def seed_demo_doctors(db: Session = Depends(get_db)):
    db.query(Doctor).delete()
    specialists = [
        Doctor(
            name="Dr. Arvind Swaminathan",
            specialty="Cardiologist",
            status="available",
            video_room_url="https://meet.jit.si/GoldenHourPlus_Cardio_DrArvind",
            city="Bengaluru",
            experience_years=15,
            rating=4.95,
            hospital_affiliation="Apollo Cardiology Institute, Bengaluru",
            phone_number="+919886111001",
        ),
        Doctor(
            name="Dr. Radhika Sen",
            specialty="Neurologist",
            status="available",
            video_room_url="https://meet.jit.si/GoldenHourPlus_Neuro_DrRadhika",
            city="Bengaluru",
            experience_years=12,
            rating=4.88,
            hospital_affiliation="NIMHANS Special Care, Bengaluru",
            phone_number="+919886111002",
        ),
        Doctor(
            name="Dr. Priya Kulkarni",
            specialty="Pulmonologist",
            status="available",
            video_room_url="https://meet.jit.si/GoldenHourPlus_Pulmo_DrPriya",
            city="Bengaluru",
            experience_years=10,
            rating=4.92,
            hospital_affiliation="Chest & Respiratory Super Speciality",
            phone_number="+919886111003",
        ),
        Doctor(
            name="Dr. Vikram Deshmukh",
            specialty="Orthopedic Specialist",
            status="available",
            video_room_url="https://meet.jit.si/GoldenHourPlus_Ortho_DrVikram",
            city="Bengaluru",
            experience_years=14,
            rating=4.75,
            hospital_affiliation="Fortis Bone & Joint Hospital",
            phone_number="+919886111004",
        ),
        Doctor(
            name="Dr. Anitha Rao",
            specialty="General Physician",
            status="available",
            video_room_url="https://meet.jit.si/GoldenHourPlus_General_DrAnitha",
            city="Bengaluru",
            experience_years=9,
            rating=4.90,
            hospital_affiliation="Manipal Multispecialty Hospital",
            phone_number="+919886111005",
        ),
    ]
    db.add_all(specialists)
    db.commit()
    return {"status": "seeded", "count": len(specialists), "doctors": [d.name for d in specialists]}


@app.post("/seed-demo-drivers")
def seed_demo_drivers(db: Session = Depends(get_db)):
    db.query(AmbulanceDriver).delete()
    drivers = [
        AmbulanceDriver(
            name=d["name"],
            phone_number=d["phone_number"],
            vehicle_number=d["vehicle_number"],
            city=d["city"],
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
def book_teleconsult(user_id: int, doctor_id: Optional[int] = None, specialty: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(Doctor).filter_by(status="available")
    if doctor_id:
        doctor = query.filter_by(id=doctor_id).first()
    elif specialty:
        doctor = query.filter_by(specialty=specialty).first()
    else:
        doctor = query.first()

    if not doctor:
        return {"available": False, "message": "No doctors available right now, please try again shortly."}

    room_url = doctor.video_room_url or f"https://meet.jit.si/GoldenHourPlus_Consult_{doctor.id}"
    return {
        "available": True,
        "doctor_id": doctor.id,
        "doctor": doctor.name,
        "specialty": doctor.specialty,
        "hospital": doctor.hospital_affiliation,
        "rating": doctor.rating,
        "video_room_url": room_url,
        "message": f"Connecting you with {doctor.name} ({doctor.specialty}). Tap Join Video to enter the room.",
    }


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

    family_message = (
        f"🚨 EMERGENCY ALERT for {profile.name}!\n"
        f"Symptom: {payload.symptom_text or 'Immediate Assistance Needed'}\n"
        f"Location: {location_text}\n"
        f"Live Map: {location_url}\n"
        f"Ambulance ETA: {ambulance['eta_minutes'] if ambulance else 'N/A'} min ({ambulance.get('driver_name', 'EMS Unit')})\n"
        f"Hospital: {hospital['hospital'] if hospital else 'N/A'}"
    )

    dispatch_results = notify_all_contacts(
        contacts,
        family_message,
        patient_name=profile.name,
        symptom_text=payload.symptom_text,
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
            "callmebot_api_key": getattr(c, "callmebot_api_key", ""),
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
        "emergency_message": family_message,
    }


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


# ---------------------------------------------------------------------------
# Emergency Voice TwiML Endpoint
# ---------------------------------------------------------------------------
@app.api_route("/twiml/emergency-voice", methods=["GET", "POST"])
def twiml_emergency_voice():
    xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="alice" language="en-US">Emergency alert from Golden Hour Plus! Medical emergency detected for your contact. Immediate medical attention is required. Please check your phone messages and app immediately.</Say>
    <Pause length="1"/>
    <Say voice="alice" language="en-US">Repeat: Emergency alert from Golden Hour Plus. Immediate assistance needed.</Say>
</Response>"""
    return Response(content=xml_content, media_type="application/xml")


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


# ---------------------------------------------------------------------------
# Diagnostic Test Endpoints
# ---------------------------------------------------------------------------
@app.get("/test-twilio-call")
def test_twilio_call(phone: str, repeat_count: int = 1):
    result = trigger_call_alert(phone, repeat_count=repeat_count)
    return result


@app.get("/test-callmebot")
def test_callmebot(phone: str, api_key: str, message: str = "Test message from Golden Hour+"):
    result = send_callmebot_whatsapp(phone, api_key, message)
    return result