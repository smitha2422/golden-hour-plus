import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime
from database import Base


class UserProfile(Base):
    __tablename__ = "user_profiles"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    age = Column(Integer)
    known_conditions = Column(String, default="")      # "diabetes,hypertension"
    allergies = Column(String, default="")
    emergency_contacts = Column(String, default="")     # "+919999999999,+918888888888"


class SymptomLog(Base):
    __tablename__ = "symptom_logs"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer)
    symptom_text = Column(String)
    heart_rate = Column(Float, nullable=True)
    recent_activity = Column(Integer, default=0)   # 1 = user marked "exercising"
    risk_tier = Column(String, default="")
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)