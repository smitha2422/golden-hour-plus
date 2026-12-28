import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient
from main import app
from database import SessionLocal, run_sqlite_migrations
from models import EmergencyContact, UserProfile
from notify import send_telegram_alert, get_telegram_bot_updates, notify_single_contact


class TestTelegramIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run_sqlite_migrations()
        cls.client = TestClient(app)
        cls.db = SessionLocal()

        # Create a test profile
        profile = cls.db.query(UserProfile).filter_by(name="Telegram Test User").first()
        if not profile:
            profile = UserProfile(
                name="Telegram Test User",
                age=35,
                phone_number="+919876543210",
                known_conditions="None",
                allergies="None"
            )
            cls.db.add(profile)
            cls.db.commit()
            cls.db.refresh(profile)
        cls.user_id = profile.id

    @classmethod
    def tearDownClass(cls):
        cls.db.close()

    def test_emergency_contact_crud_with_telegram(self):
        # 1. Create contact with telegram_chat_id
        payload = {
            "user_id": self.user_id,
            "name": "Srinivas (Brother)",
            "phone_number": "+917019844239",
            "relationship": "Brother",
            "telegram_chat_id": "123456789",
        }
        res = self.client.post("/emergency-contact", json=payload)
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertEqual(data["telegram_chat_id"], "123456789")
        contact_id = data["id"]

        # 2. Get contacts list
        list_res = self.client.get(f"/emergency-contacts/{self.user_id}")
        self.assertEqual(list_res.status_code, 200)
        contacts = list_res.json()
        matching = [c for c in contacts if c["id"] == contact_id]
        self.assertTrue(len(matching) > 0)
        self.assertEqual(matching[0]["telegram_chat_id"], "123456789")

        # 3. Update contact telegram_chat_id
        update_res = self.client.put(f"/emergency-contact/{contact_id}", json={"telegram_chat_id": "987654321"})
        self.assertEqual(update_res.status_code, 200)
        self.assertEqual(update_res.json()["telegram_chat_id"], "987654321")

        # 4. Clean up
        del_res = self.client.delete(f"/emergency-contact/{contact_id}")
        self.assertEqual(del_res.status_code, 200)

    def test_test_telegram_endpoint(self):
        res = self.client.get("/test-telegram?chat_id=123456789&message=TestSOS")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("delivered", data)
        self.assertIn("result", data)

    def test_telegram_updates_endpoint(self):
        res = self.client.get("/telegram/updates")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        # Should return JSON with success or error if token not set
        self.assertIn("success", data)

    def test_notify_single_contact_includes_telegram(self):
        contact_info = {
            "name": "Test Contact",
            "phone_number": "+917019844239",
            "telegram_chat_id": "123456789"
        }
        res = notify_single_contact(
            contact_info,
            message="🚨 Test Emergency Message",
            patient_name="Test Patient",
            location_text="MG Road, Bengaluru",
            eta_minutes=6.5,
            hospital_name="Manipal Hospital"
        )
        self.assertIn("telegram", res)
        self.assertIn("telegram_chat_id", res)
        self.assertEqual(res["telegram_chat_id"], "123456789")


if __name__ == "__main__":
    unittest.main()
