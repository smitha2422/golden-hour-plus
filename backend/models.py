"""
models.py
SQLAlchemy database table definitions ONLY.
Request/response schemas (Pydantic BaseModel classes like TriggerEmergencyIn,
SymptomIn, ContactIn, etc.) live in main.py, not here -- keeping them
separate avoids duplicate/conflicting class definitions.
"""
import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime
from database import Base


class UserProfile(Base):
    __tablename__ = "user_profiles"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    age = Column(Integer)
    known_conditions = Column(String, default="")
    allergies = Column(String, default="")
    emergency_contacts = Column(String, default="")  # legacy fallback field


class EmergencyContact(Base):
    __tablename__ = "emergency_contacts"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer)
    name = Column(String)
    phone_number = Column(String)
    relationship = Column(String, default="")
    callmebot_api_key = Column(String, default="")


class SymptomLog(Base):
    __tablename__ = "symptom_logs"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer)
    symptom_text = Column(String)
    heart_rate = Column(Float, nullable=True)
    recent_activity = Column(Integer, default=0)
    risk_tier = Column(String, default="")
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)


class Doctor(Base):
    __tablename__ = "doctors"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    specialty = Column(String, default="General Physician")
    status = Column(String, default="available")  # available, busy, offline
    video_room_url = Column(String, default="")
    city = Column(String, default="Bengaluru")
    experience_years = Column(Integer, default=10)
    rating = Column(Float, default=4.9)
    hospital_affiliation = Column(String, default="City Multispecialty Hospital")
    phone_number = Column(String, default="")


class AmbulanceDriver(Base):
    __tablename__ = "ambulance_drivers"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    phone_number = Column(String)
    vehicle_number = Column(String)
    city = Column(String, default="Bengaluru")
    lat = Column(Float, default=12.9716)
    lon = Column(Float, default=77.5946)
    status = Column(String, default="available")  # available, en_route, busy, offline
    base_station = Column(String, default="Central EMS Depot")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


class EmergencyDispatch(Base):
    __tablename__ = "emergency_dispatches"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=True)
    patient_name = Column(String)
    patient_phone = Column(String, default="")
    backup_phone_1 = Column(String, default="")
    backup_phone_2 = Column(String, default="")
    symptom_text = Column(String, default="")
    lat = Column(Float)
    lon = Column(Float)
    address = Column(String, default="")
    target_hospital = Column(String, default="")
    assigned_driver_id = Column(Integer, nullable=True)
    status = Column(String, default="broadcasted")  # broadcasted, verified, cancelled_unverified, completed
    verification_status = Column(String, default="pending")  # pending, verified, false_alarm, unreachable
    verification_notes = Column(String, default="")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    verified_at = Column(DateTime, nullable=True)