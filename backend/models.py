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
    specialty = Column(String, default="general")
    status = Column(String, default="available")