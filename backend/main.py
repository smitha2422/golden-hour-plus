from collections import defaultdict
from typing import Optional
from fastapi import FastAPI, Depends, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import Base, engine, get_db
from models import UserProfile, SymptomLog, EmergencyContact, Doctor
from risk_engine import classify_risk
from validation import validate_before_escalation
from notify import send_sms_alert, trigger_call_alert, send_callmebot_whatsapp
from location import reverse_geocode, maps_link
from ambulance import select_best_ambulance
from hospital_match import match_hospital
from voice import transcribe_audio

# Initialize database schema
Base.metadata.create_all(bind=engine)

app = FastAPI()

# Enable CORS for frontend Expo client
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
# Health Check
# ---------------------------------------------------------------------------
@app.get("/")
def health_check():
    return {"status": "backend running"}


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

    if payload.heart_rate is not None:
        window = _recent_readings[payload.user_id]
        window.append(payload.heart_rate)
        _recent_readings[payload.user_id] = window[-5:]

    tier = classify_risk(
        age=profile.age if profile else 30,
        heart_rate=payload.heart_rate or 80,
        symptom_text=payload.symptom_text,
    )

    result = {"symptom_log_id": log.id, "risk_tier": tier, "escalated": False}

    if tier == "Critical":
        should_escalate = validate_before_escalation(
            readings=_recent_readings[payload.user_id],
            recent_activity=payload.recent_activity,
            symptom_text=payload.symptom_text,
        )
        if not should_escalate:
            tier = "Moderate"
            result["risk_tier"] = tier
            result["note"] = "Downgraded from Critical after pattern validation (e.g. looked like exercise)."
        else:
            result["escalated"] = True

    log.risk_tier = result["risk_tier"]
    db.commit()

    if result["risk_tier"] == "Moderate":
        available_doctor = db.query(Doctor).filter_by(status="available").first()
        result["teleconsult"] = {
            "available": available_doctor is not None,
            "doctor": available_doctor.name if available_doctor else None,
        }

    return result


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
    temp_path = f"temp_audio.{ext}"
    with open(temp_path, "wb") as f:
        f.write(contents)

    transcribed = transcribe_audio(temp_path)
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
# Emergency Dispatch Endpoint (CallMeBot WhatsApp + Fallbacks)
# ---------------------------------------------------------------------------
@app.post("/trigger-emergency")
def trigger_emergency(payload: TriggerEmergencyIn, db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter_by(id=payload.user_id).first()
    if not profile:
        return {"error": "profile not found"}

    contacts = db.query(EmergencyContact).filter(EmergencyContact.user_id == payload.user_id).all()
    if not contacts and profile.emergency_contacts:
        legacy_numbers = [c.strip() for c in profile.emergency_contacts.split(",") if c.strip()]
        contacts = [EmergencyContact(name="Emergency Contact", phone_number=n) for n in legacy_numbers]

    location_text = reverse_geocode(payload.lat, payload.lon)
    location_url = maps_link(payload.lat, payload.lon)
    ambulance = select_best_ambulance(payload.lat, payload.lon)
    hospital = match_hospital(payload.symptom_text, payload.lat, payload.lon)

    succeeded, failed = [], []

    for contact in contacts:
        api_key = getattr(contact, "callmebot_api_key", None)

        message = (
            f"Hi {contact.name}, this is an emergency alert for {profile.name}. "
            f"Location: {location_text}. Live map: {location_url} "
            f"Symptom: {payload.symptom_text or 'Immediate Assistance Needed'}. "
            f"Ambulance ETA: {ambulance['eta_minutes'] if ambulance else 'N/A'} min. "
            f"Hospital: {hospital['hospital'] if hospital else 'N/A'}."
        )

        whatsapp_ok = send_callmebot_whatsapp(contact.phone_number, api_key, message) if api_key else False
        sms_ok = send_sms_alert(contact.phone_number, message)
        call_ok = trigger_call_alert(contact.phone_number)

        label = f"{contact.name} ({contact.phone_number})"
        if whatsapp_ok or sms_ok or call_ok:
            succeeded.append(label)
        else:
            failed.append(label)

    return {
        "status": "family notified" if succeeded else "no contacts could be reached",
        "contacts_notified": succeeded,
        "contacts_failed": failed,
        "location": location_text,
        "location_url": location_url,
        "ambulance": ambulance,
        "hospital": hospital,
    }


# ---------------------------------------------------------------------------
# Teleconsult & Demo Endpoints
# ---------------------------------------------------------------------------
@app.post("/seed-demo-doctors")
def seed_demo_doctors(db: Session = Depends(get_db)):
    existing = db.query(Doctor).count()
    if existing > 0:
        return {"status": "already seeded", "count": existing}
    demo_doctors = [
        Doctor(name="Dr. Anitha Rao", specialty="general", status="available"),
        Doctor(name="Dr. Kiran Mehta", specialty="general", status="available"),
        Doctor(name="Dr. Sana Fernandes", specialty="general", status="busy"),
    ]
    db.add_all(demo_doctors)
    db.commit()
    return {"status": "seeded", "count": len(demo_doctors)}


@app.post("/book-teleconsult")
def book_teleconsult(user_id: int, db: Session = Depends(get_db)):
    doctor = db.query(Doctor).filter_by(status="available").first()
    if not doctor:
        return {"available": False, "message": "No doctors available right now, please try again shortly."}
    doctor.status = "busy"
    db.commit()
    return {
        "available": True,
        "doctor": doctor.name,
        "specialty": doctor.specialty,
        "message": f"Connecting you to {doctor.name}...",
    }

from notify import send_callmebot_whatsapp

@app.get("/test-callmebot")
def test_callmebot(phone: str, api_key: str, message: str = "Test message from Golden Hour+"):
    """Quick isolated test -- hit this directly from /docs to confirm
    CallMeBot delivery works before relying on the full emergency flow."""
    result = send_callmebot_whatsapp(phone, api_key, message)
    return {"delivered": result, "phone": phone}