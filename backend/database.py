import os
import sqlite3
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, declarative_base

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "golden_hour.db")
DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def run_sqlite_migrations():
    """
    Checks all SQLite tables and automatically adds any missing columns.
    This guarantees zero OperationalErrors even when running on existing databases.
    """
    column_definitions = {
        "doctors": [
            ("specialty", "TEXT DEFAULT 'General Physician'"),
            ("video_room_url", "TEXT DEFAULT ''"),
            ("city", "TEXT DEFAULT 'Bengaluru'"),
            ("experience_years", "INTEGER DEFAULT 10"),
            ("rating", "REAL DEFAULT 4.9"),
            ("hospital_affiliation", "TEXT DEFAULT 'City Hospital'"),
            ("phone_number", "TEXT DEFAULT '+919886000000'"),
        ],
        "emergency_contacts": [
            ("callmebot_api_key", "TEXT DEFAULT ''"),
        ],
        "emergency_dispatches": [
            ("patient_name", "TEXT DEFAULT 'Patient'"),
            ("patient_phone", "TEXT DEFAULT ''"),
            ("backup_phone_1", "TEXT DEFAULT ''"),
            ("backup_phone_2", "TEXT DEFAULT ''"),
            ("symptom_text", "TEXT DEFAULT ''"),
            ("lat", "REAL DEFAULT 12.9716"),
            ("lon", "REAL DEFAULT 77.5946"),
            ("address", "TEXT DEFAULT ''"),
            ("target_hospital", "TEXT DEFAULT ''"),
            ("assigned_driver_id", "INTEGER"),
            ("status", "TEXT DEFAULT 'broadcasted'"),
            ("verification_status", "TEXT DEFAULT 'pending'"),
            ("verification_notes", "TEXT DEFAULT ''"),
            ("created_at", "DATETIME"),
            ("verified_at", "DATETIME"),
        ],
        "ambulance_drivers": [
            ("phone_number", "TEXT DEFAULT ''"),
            ("vehicle_number", "TEXT DEFAULT ''"),
            ("city", "TEXT DEFAULT 'Bengaluru'"),
            ("lat", "REAL DEFAULT 12.9716"),
            ("lon", "REAL DEFAULT 77.5946"),
            ("status", "TEXT DEFAULT 'available'"),
            ("base_station", "TEXT DEFAULT 'Central Base'"),
            ("created_at", "DATETIME"),
        ],
    }

    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()

        # Check existing tables
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        existing_tables = {row[0] for row in cursor.fetchall()}

        for table_name, cols in column_definitions.items():
            if table_name in existing_tables:
                cursor.execute(f"PRAGMA table_info({table_name})")
                existing_cols = {row[1] for row in cursor.fetchall()}

                for col_name, col_type in cols:
                    if col_name not in existing_cols:
                        print(f"[MIGRATION] Adding missing column '{col_name}' to table '{table_name}'...")
                        cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}")

        conn.commit()
        conn.close()
    except Exception as e:
        print(f"[MIGRATION WARNING] Auto-migration check: {e}")