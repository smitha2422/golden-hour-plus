from risk_engine import classify_risk
from fastapi import FastAPI, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from collections import defaultdict
from validation import validate_before_escalation
from notify import notify_all_contacts
from fastapi import UploadFile, File
from voice import transcribe_audio

from database import Base, engine, get_db
from models import UserProfile, SymptomLog

Base.metadata.create_all(bind=engine)   # creates the tables on first run

app = FastAPI()
# In-memory rolling window of the last 5 heart-rate readings per user.
_recent_readings: dict[int, list[float]] = defaultdict(list)

@app.get("/")
def health_check():
    return {"status": "backend running"}


class ProfileIn(BaseModel):
    name: str
    age: int
    known_conditions: str = ""
    allergies: str = ""
    emergency_contacts: str = ""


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


class SymptomIn(BaseModel):
    user_id: int
    symptom_text: str
    heart_rate: float | None = None
    recent_activity: bool = False


@app.post("/symptom")
def log_symptom(payload: SymptomIn, db: Session = Depends(get_db)):
    # Update the rolling window of heart-rate readings
    if payload.heart_rate is not None:
        _recent_readings[payload.user_id].append(payload.heart_rate)
        _recent_readings[payload.user_id] = _recent_readings[payload.user_id][-5:]  # Keep only the last 5 readings

    log = SymptomLog(
        user_id=payload.user_id,
        symptom_text=payload.symptom_text,
        heart_rate=payload.heart_rate,
        recent_activity=1 if payload.recent_activity else 0,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


@app.get("/symptoms/{user_id}")
def list_symptoms(user_id: int, db: Session = Depends(get_db)):
    return db.query(SymptomLog).filter_by(user_id=user_id).all()

@app.post("/assess-risk")
def assess_risk(payload: SymptomIn, db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter_by(id=payload.user_id).first()

    # Update rolling heart-rate window for this user.
    if payload.heart_rate is not None:
        window = _recent_readings[payload.user_id]
        window.append(payload.heart_rate)
        _recent_readings[payload.user_id] = window[-5:]

    tier = classify_risk(
        age=profile.age if profile else 30,
        heart_rate=payload.heart_rate or 80,
        symptom_text=payload.symptom_text,
    )

    result = {"risk_tier": tier, "escalated": False}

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

    return result

class TriggerEmergencyIn(BaseModel):
    user_id: int
    lat: float = 12.9716
    lon: float = 77.5946
    symptom_text: str = ""


@app.post("/trigger-emergency")
def trigger_emergency(payload: TriggerEmergencyIn, db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter_by(id=payload.user_id).first()
    if not profile:
        return {"error": "profile not found"}

    contacts = [c for c in profile.emergency_contacts.split(",") if c.strip()]

    message = (
        f"EMERGENCY: {profile.name} needs help. "
        f"Location: {payload.lat},{payload.lon}. "
        f"Symptom: {payload.symptom_text}."
    )
    succeeded, failed = notify_all_contacts(contacts, message)

    return {
        "status": "family notified" if succeeded else "no contacts could be reached",
        "contacts_notified": succeeded,
        "contacts_failed": failed,
    }

from twilio.rest import Client
import os

@app.post("/verify-contact")
def verify_contact(phone_number: str):
    """Triggers Twilio to call/text this number with a verification code.
    The person receiving it enters the code back in the Twilio console
    (or you build a /confirm-code endpoint using Twilio's Verify API)."""
    client = Client(os.getenv("TWILIO_SID"), os.getenv("TWILIO_AUTH_TOKEN"))
    validation_request = client.validation_requests.create(
        friendly_name=phone_number,
        phone_number=phone_number,
    )
    return {
        "status": "verification call sent",
        "validation_code": validation_request.validation_code,  # only shown here for demo purposes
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
    temp_path = "temp_audio.wav"
    with open(temp_path, "wb") as f:
        f.write(contents)

    transcribed = transcribe_audio(temp_path)

    # Reuse the exact same pipeline as /assess-risk (Phase 2 + 3)
    payload = SymptomIn(
        user_id=user_id,
        symptom_text=transcribed["text"],
        heart_rate=heart_rate,
        recent_activity=recent_activity,
    )
    risk_result = assess_risk(payload, db)

    return {
        "transcribed_text": transcribed["text"],
        "detected_language": transcribed["language"],
        **risk_result,
    }