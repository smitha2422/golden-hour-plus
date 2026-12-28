import unittest
from database import get_db, run_sqlite_migrations, Base, engine
from models import UserProfile, EmergencyContact, Doctor, AmbulanceDriver, EmergencyDispatch, SymptomLog
from risk_engine import classify_risk
from validation import validate_before_escalation
from ambulance import select_best_ambulance, compute_optimized_route
from hospital_match import match_hospital
from notify import notify_all_contacts
from location import reverse_geocode, maps_link


class TestEndToEndIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run_sqlite_migrations()
        Base.metadata.create_all(bind=engine)
        cls.db = next(get_db())

        # Seed or fetch test user
        cls.user = cls.db.query(UserProfile).filter_by(name="Integration Demo Patient").first()
        if not cls.user:
            cls.user = UserProfile(
                name="Integration Demo Patient",
                age=45,
                known_conditions="Mild Hypertension",
                allergies="Penicillin",
                emergency_contacts="+919353905332",
            )
            cls.db.add(cls.user)
            cls.db.commit()
            cls.db.refresh(cls.user)

        # Seed test contact
        cls.contact = cls.db.query(EmergencyContact).filter_by(user_id=cls.user.id).first()
        if not cls.contact:
            cls.contact = EmergencyContact(
                user_id=cls.user.id,
                name="Primary Caregiver",
                phone_number="+919353905332",
                relationship="Spouse",
            )
            cls.db.add(cls.contact)
            cls.db.commit()

    @classmethod
    def tearDownClass(cls):
        cls.db.close()

    def test_01_low_risk_flow(self):
        """Phase 1 + 2: Low Risk Symptom -> Safe home care, no emergency dispatch."""
        symptom = "Feeling slight tiredness after a long day of desk work"
        heart_rate = 72.0
        
        # Phase 2: AI Risk Classification
        risk_tier = classify_risk(age=self.user.age, heart_rate=heart_rate, symptom_text=symptom)
        self.assertEqual(risk_tier, "Low")

    def test_02_moderate_risk_flow(self):
        """Phase 1 + 2 + 8: Moderate Risk Symptom -> Specialty Teleconsultation Matched."""
        symptom = "Persistent dry cough, mild wheezing and chest congestion"
        heart_rate = 82.0
        
        # Phase 2: AI Risk Classification
        risk_tier = classify_risk(age=self.user.age, heart_rate=heart_rate, symptom_text=symptom)
        self.assertEqual(risk_tier, "Moderate")

        # Phase 8: Specialty Doctor Matching
        from main import map_symptom_to_specialty
        specialty_info = map_symptom_to_specialty(symptom)
        self.assertEqual(specialty_info["specialty"], "Pulmonologist")

        doctor = self.db.query(Doctor).filter_by(specialty=specialty_info["specialty"]).first()
        self.assertIsNotNone(doctor)
        self.assertIn("meet.jit.si", doctor.video_room_url or "")

    def test_03_critical_emergency_end_to_end_flow(self):
        """
        Full End-to-End Critical Flow:
        Phase 1: Profile & Voice/Text Symptom
        Phase 2: Risk Engine -> Critical
        Phase 3: Pre-Dispatch Validation -> Validated
        Phase 5: Emergency Broadcast & Family Alerts Dispatched
        Phase 6: Nearest Ambulance Selected & Green Corridor Route Computed
        Phase 7: Specialty Cardiac Hospital Matched
        """
        symptom = "Severe crushing chest pain radiating to left arm with difficulty breathing"
        heart_rate = 135.0
        lat, lon = 12.9716, 77.5946

        # Phase 2: Risk Engine
        risk_tier = classify_risk(age=self.user.age, heart_rate=heart_rate, symptom_text=symptom)
        self.assertEqual(risk_tier, "Critical")

        # Phase 3: Pre-Dispatch Validation
        should_escalate = validate_before_escalation(
            readings=[110.0, 120.0, 135.0],
            recent_activity=False,
            symptom_text=symptom,
        )
        self.assertTrue(should_escalate, "Genuine high-risk emergency must be validated for escalation")

        # Phase 6: Ambulance Selection & Route Optimization
        ambulance = select_best_ambulance(lat, lon, db_session=self.db)
        self.assertIsNotNone(ambulance)
        self.assertIn("eta_minutes", ambulance)
        self.assertIn("driver_name", ambulance)

        route = compute_optimized_route(
            start_lat=ambulance["driver_lat"],
            start_lon=ambulance["driver_lon"],
            end_lat=lat,
            end_lon=lon,
            traffic_density="medium",
        )
        self.assertIsNotNone(route)
        self.assertIn("optimized_emergency_eta_minutes", route)

        # Phase 7: Specialty Hospital Matching
        hospital = match_hospital(symptom, lat, lon)
        self.assertIsNotNone(hospital)
        self.assertIn("hospital", hospital)

        # Phase 5: Family Alert Dispatch
        location_text = reverse_geocode(lat, lon)
        location_url = maps_link(lat, lon)
        family_message = (
            f"🚨 EMERGENCY ALERT for {self.user.name}!\n"
            f"Symptom: {symptom}\n"
            f"Location: {location_text}\n"
            f"Live Map: {location_url}\n"
            f"Ambulance ETA: {ambulance['eta_minutes']} min\n"
            f"Hospital: {hospital['hospital']}"
        )
        contacts = self.db.query(EmergencyContact).filter_by(user_id=self.user.id).all()
        dispatch_results = notify_all_contacts(
            contacts,
            family_message,
            patient_name=self.user.name,
            symptom_text=symptom,
            repeat_calls=1,
        )
        self.assertIsInstance(dispatch_results, list)
        self.assertGreaterEqual(len(dispatch_results), 1)

        print("\n" + "="*80)
        print("[INTEGRATION TEST PASSED]: Phase 1 -> Phase 8 Full Integration Verified Successfully!")
        print("="*80)


if __name__ == "__main__":
    unittest.main()
