"""
test_continuous_care.py
Comprehensive automated test suite for Golden Hour+ Continuous Care & Health Management:
- Database models (MedicalRecord, Medication, MedicationLog, Appointment, CareInstruction)
- OCR extraction & regex medication parsing (clean_med_name, suggest_medications, default_times_for)
- Continuous care REST API endpoints
- Educational guidance separation (Doctor instructions vs. WHO/ICMR Public Health Guidance)
"""
import io
import os
import sys
import unittest
import datetime
from PIL import Image, ImageDraw

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from fastapi.testclient import TestClient
from main import app, get_db
from database import Base, engine, SessionLocal
from models import (
    UserProfile,
    MedicalRecord,
    Medication,
    MedicationLog,
    Appointment,
    CareInstruction,
)
from ocr import (
    suggest_medications,
    default_times_for,
    clean_med_name,
    extract_text,
)
from general_guidance import get_guidance_for_conditions, GUIDANCE_DATABASE


class TestContinuousCareSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(bind=engine)
        cls.client = TestClient(app)
        cls.db = SessionLocal()

        # Seed test user
        cls.test_user = cls.db.query(UserProfile).filter_by(name="Dr. Ramesh Rao (Test)").first()
        if not cls.test_user:
            cls.test_user = UserProfile(
                name="Dr. Ramesh Rao (Test)",
                age=58,
                known_conditions="Post-MI, Hypertension, Type 2 Diabetes",
                allergies="Penicillin",
            )
            cls.db.add(cls.test_user)
            cls.db.commit()
            cls.db.refresh(cls.test_user)
        cls.user_id = cls.test_user.id

    @classmethod
    def tearDownClass(cls):
        cls.db.close()

    def test_01_ocr_cleaning_and_parsing(self):
        """Test intelligent regex parsing for prescription lines."""
        raw_text = """
        Sri Jayadeva Institute of Cardiovascular Sciences
        Patient: Ramesh Rao, 58M
        Rx:
        1. Tab. Atorvastatin 20mg 0-0-1 after dinner
        2. Tab. Telmisartan 40mg OD morning before food
        3. Cap. Amoxicillin 500mg TDS x 5 days
        4. Metformin 500mg 1-0-1 BD
        5. Syr. Grilinctus 10ml thrice daily
        6. Tab. Paracetamol 650mg SOS for fever
        7. Pantoprazole 40mg 1-0-0 before breakfast
        8. Clopidogrel 75mg once daily
        Review in 2 weeks for cardiac follow-up.
        """
        suggestions = suggest_medications(raw_text)
        self.assertGreaterEqual(len(suggestions), 7)

        names = [s["name"] for s in suggestions]
        self.assertIn("Atorvastatin", names)
        self.assertIn("Telmisartan", names)
        self.assertIn("Amoxicillin", names)
        self.assertIn("Metformin", names)
        self.assertIn("Grilinctus", names)
        self.assertIn("Paracetamol", names)
        self.assertIn("Pantoprazole", names)
        self.assertIn("Clopidogrel", names)

        # Check default reminder times
        atorva = next(s for s in suggestions if s["name"] == "Atorvastatin")
        self.assertEqual(atorva["dosage"], "20mg")
        self.assertEqual(atorva["frequency"], "0-0-1")
        self.assertEqual(atorva["times"], "21:00")

        metformin = next(s for s in suggestions if s["name"] == "Metformin")
        self.assertEqual(metformin["dosage"], "500mg")
        self.assertEqual(metformin["times"], "09:00,21:00")

    def test_02_medical_record_upload_and_ocr_endpoint(self):
        """Test uploading prescription photo, OCR trigger, and database persistence."""
        # Create a test synthetic prescription image
        img = Image.new("RGB", (400, 200), color=(255, 255, 255))
        d = ImageDraw.Draw(img)
        d.text((10, 10), "Rx: Tab Atorvastatin 20mg 0-0-1", fill=(0, 0, 0))
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        buf.seek(0)

        response = self.client.post(
            f"/medical-record?user_id={self.user_id}&title=Cardiology%20Discharge%20Rx&doctor_name=Dr.%20C.%20N.%20Manjunath&hospital_name=Jayadeva%20Hospital",
            files={"file": ("test_prescription.jpg", buf, "image/jpeg")},
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("record", data)
        self.assertEqual(data["record"]["user_id"], self.user_id)
        self.assertEqual(data["record"]["doctor_name"], "Dr. C. N. Manjunath")
        self.assertIn("suggested_medications", data)

        # Test GET /medical-records/{user_id}
        get_res = self.client.get(f"/medical-records/{self.user_id}")
        self.assertEqual(get_res.status_code, 200)
        records = get_res.json()
        self.assertGreaterEqual(len(records), 1)

    def test_03_medication_crud_and_adherence(self):
        """Test adding medications, scheduling times, logging doses, and adherence metric."""
        # Add medication
        med_payload = {
            "user_id": self.user_id,
            "name": "Atorvastatin",
            "dosage": "20mg",
            "frequency": "0-0-1",
            "times": "21:00",
            "notes": "Take with water after dinner",
        }
        res = self.client.post("/medication", json=med_payload)
        self.assertEqual(res.status_code, 200)
        med = res.json()
        med_id = med["id"]
        self.assertEqual(med["name"], "Atorvastatin")
        self.assertEqual(med["times"], "21:00")

        # List active medications
        list_res = self.client.get(f"/medications/{self.user_id}")
        self.assertEqual(list_res.status_code, 200)
        meds = list_res.json()
        self.assertTrue(any(m["id"] == med_id for m in meds))

        # Log doses: 3 taken, 1 skipped
        for _ in range(3):
            log_res = self.client.post(f"/medication-log?user_id={self.user_id}&medication_id={med_id}&status=taken")
            self.assertEqual(log_res.status_code, 200)
        log_res = self.client.post(f"/medication-log?user_id={self.user_id}&medication_id={med_id}&status=skipped")
        self.assertEqual(log_res.status_code, 200)

        # Check adherence endpoint
        adh_res = self.client.get(f"/medication-adherence/{self.user_id}?days=7")
        self.assertEqual(adh_res.status_code, 200)
        adh = adh_res.json()
        self.assertGreaterEqual(adh["taken"], 3)
        self.assertGreaterEqual(adh["skipped"], 1)
        self.assertIsNotNone(adh["adherence_percent"])
        print(f"Verified Adherence: {adh['adherence_percent']}% ({adh['taken']} taken / {adh['total']} logged)")

        # Deactivate / delete medication
        del_res = self.client.delete(f"/medication/{med_id}")
        self.assertEqual(del_res.status_code, 200)

    def test_04_appointments_workflow(self):
        """Test scheduling checkup appointments, listing upcoming, and marking complete."""
        future_date = (datetime.datetime.utcnow() + datetime.timedelta(days=14)).isoformat()
        appt_payload = {
            "user_id": self.user_id,
            "doctor_name": "Dr. Devi Prasad Shetty",
            "hospital": "Narayana Health City",
            "purpose": "2-Week Cardiac Review & ECG",
            "scheduled_for": future_date,
            "notes": "Bring previous echo report",
        }
        res = self.client.post("/appointment", json=appt_payload)
        self.assertEqual(res.status_code, 200)
        appt = res.json()
        appt_id = appt["id"]
        self.assertEqual(appt["doctor_name"], "Dr. Devi Prasad Shetty")

        # List upcoming appointments
        list_res = self.client.get(f"/appointments/{self.user_id}")
        self.assertEqual(list_res.status_code, 200)
        appts = list_res.json()
        self.assertTrue(any(a["id"] == appt_id for a in appts))

        # Mark complete
        comp_res = self.client.put(f"/appointment/{appt_id}/complete")
        self.assertEqual(comp_res.status_code, 200)

    def test_05_care_instructions_and_general_guidance(self):
        """
        Verify the critical design boundary:
        1. User/Doctor instructions stored verbatim (no AI hallucinations).
        2. Certified public health guidelines (WHO/ICMR/AHA) served statically with clear disclaimers.
        """
        # 1. Add doctor instruction
        care_payload = {
            "user_id": self.user_id,
            "category": "diet",
            "instruction": "Limit daily sodium to < 1.5g and restrict fluid intake to 1.5L/day.",
            "source": "Dr. C. N. Manjunath (Cardiology)",
        }
        res = self.client.post("/care-instruction", json=care_payload)
        self.assertEqual(res.status_code, 200)
        ci = res.json()
        self.assertEqual(ci["category"], "diet")

        # List care instructions
        ci_list_res = self.client.get(f"/care-instructions/{self.user_id}")
        self.assertEqual(ci_list_res.status_code, 200)
        cis = ci_list_res.json()
        self.assertGreaterEqual(len(cis), 1)

        # 2. General guidance endpoint
        guide_res = self.client.get(f"/general-guidance/{self.user_id}")
        self.assertEqual(guide_res.status_code, 200)
        guidance_data = guide_res.json()
        self.assertIn("disclaimer", guidance_data)
        self.assertIn("WHO / ICMR", guidance_data["disclaimer"])
        guidelines = guidance_data["guidelines"]
        self.assertGreaterEqual(len(guidelines), 2)  # Should match hypertension and diabetes


if __name__ == "__main__":
    unittest.main()
