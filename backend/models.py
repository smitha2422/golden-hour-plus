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
    phone_number = Column(String, default="")
    known_conditions = Column(String, default="")
    allergies = Column(String, default="")
    emergency_contacts = Column(String, default="")  # legacy fallback field


class PulseReading(Base):
    __tablename__ = "pulse_readings"
    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, default=1, index=True)
    bpm = Column(Integer, default=0)
    heartbeat_value = Column(Integer, default=512)
    status = Column(String, default="NORMAL")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


class EmergencyContact(Base):
    __tablename__ = "emergency_contacts"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer)
    name = Column(String)
    phone_number = Column(String)
    relationship = Column(String, default="")
    telegram_chat_id = Column(String, default="")
    app_user_id = Column(Integer, nullable=True)
    push_token = Column(String, default="")
    priority_order = Column(Integer, default=1)
    is_app_registered = Column(Integer, default=0)


class DevicePushToken(Base):
    __tablename__ = "device_push_tokens"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, index=True)
    push_token = Column(String, default="")
    platform = Column(String, default="android")
    updated_at = Column(DateTime, default=datetime.datetime.utcnow)


class EmergencyCallSession(Base):
    __tablename__ = "emergency_call_sessions"
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, unique=True, index=True)
    patient_id = Column(Integer, index=True)
    patient_name = Column(String, default="Patient")
    symptom_text = Column(String, default="Critical Medical Emergency")
    dispatch_id = Column(Integer, nullable=True)
    channel_name = Column(String, default="")
    call_mode = Column(String, default="audio")  # audio | video
    status = Column(String, default="ringing")  # ringing | answered | ended | cancelled | unreachable
    ring_timeout_sec = Column(Integer, default=25)
    contact_order_json = Column(String, default="[]")
    current_contact_index = Column(Integer, default=0)
    current_contact_id = Column(Integer, nullable=True)
    current_contact_name = Column(String, default="")
    current_contact_phone = Column(String, default="")
    current_contact_app_user_id = Column(Integer, nullable=True)
    answered_contact_id = Column(Integer, nullable=True)
    answered_contact_name = Column(String, default="")
    attempts_log_json = Column(String, default="[]")
    attempt_started_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    answered_at = Column(DateTime, nullable=True)
    ended_at = Column(DateTime, nullable=True)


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
    taluk_district = Column(String, default="Bengaluru Urban")
    experience_years = Column(Integer, default=10)
    rating = Column(Float, default=4.9)
    hospital_affiliation = Column(String, default="City Multispecialty Hospital")
    address = Column(String, default="")
    phone_number = Column(String, default="")
    availability_timings = Column(String, default="Mon-Sat: 09:00 AM - 01:00 PM, 04:00 PM - 08:00 PM | 24/7 Emergency")
    opd_fee = Column(String, default="₹300 - ₹500")
    languages_spoken = Column(String, default="Kannada, English, Hindi")
    is_emergency_on_call = Column(Integer, default=1)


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


class MedicalRecord(Base):
    __tablename__ = "medical_records"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer)
    title = Column(String)  # e.g., "Prescription - Dr. Rao - Jan 2026"
    record_type = Column(String, default="prescription")  # prescription / lab_report / discharge_summary
    file_path = Column(String)
    extracted_text = Column(String, default="")
    doctor_name = Column(String, default="")
    hospital_name = Column(String, default="")
    uploaded_at = Column(DateTime, default=datetime.datetime.utcnow)


class Medication(Base):
    __tablename__ = "medications"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer)
    record_id = Column(Integer, nullable=True)  # links back to prescription
    name = Column(String)
    dosage = Column(String, default="")  # "500mg"
    frequency = Column(String, default="")  # "twice daily", "1-0-1"
    times = Column(String, default="")  # "09:00,21:00"
    start_date = Column(DateTime, default=datetime.datetime.utcnow)
    end_date = Column(DateTime, nullable=True)
    notes = Column(String, default="")
    active = Column(Integer, default=1)


class MedicationLog(Base):
    __tablename__ = "medication_logs"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer)
    medication_id = Column(Integer)
    taken_at = Column(DateTime, default=datetime.datetime.utcnow)
    status = Column(String, default="taken")  # taken / skipped


class Appointment(Base):
    __tablename__ = "appointments"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer)
    doctor_name = Column(String)
    doctor_id = Column(Integer, nullable=True)
    hospital = Column(String, default="")
    purpose = Column(String, default="")  # e.g., "3-month Cardiology Follow-up"
    booking_reference_id = Column(String, default="")
    contact_phone = Column(String, default="")
    time_slot = Column(String, default="")
    consult_mode = Column(String, default="In-Person OPD")  # In-Person OPD / Instant Video / WhatsApp
    scheduled_for = Column(DateTime)
    notes = Column(String, default="")
    status = Column(String, default="confirmed")
    completed = Column(Integer, default=0)


class CareInstruction(Base):
    __tablename__ = "care_instructions"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer)
    category = Column(String)  # diet / exercise / lifestyle
    instruction = Column(String)  # exactly what doctor said
    source = Column(String, default="doctor")  # doctor / general_guidance
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


class HeartRateSession(Base):
    __tablename__ = "heart_rate_sessions"
    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, default=1, index=True)
    target_duration_sec = Column(Integer, default=60)
    actual_duration_sec = Column(Float, default=60.0)
    total_valid_beats = Column(Integer, default=0)
    avg_bpm = Column(Integer, default=0)
    min_bpm = Column(Integer, default=0)
    max_bpm = Column(Integer, default=0)
    signal_quality = Column(String, default="Good")  # "Strong", "Good", "Fair", "Poor"
    validity_ratio = Column(Float, default=1.0)
    is_valid = Column(Integer, default=1)  # 1 = valid, 0 = invalid/incomplete
    interpretation = Column(String, default="Typical resting range")
    clinical_note = Column(String, default="")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
