import unittest
import notify
from notify import send_sms_alert, format_phone_number, notify_all_contacts


class FakeClient:
    def __init__(self):
        self.calls = []

    class Messages:
        def __init__(self, parent):
            self.parent = parent

        def create(self, **kwargs):
            self.parent.calls.append(kwargs)
            class Result:
                sid = "SMfake123"
            return Result()

    @property
    def messages(self):
        return FakeClient.Messages(self)


class TestNotify(unittest.TestCase):
    def test_format_phone_number(self):
        self.assertEqual(format_phone_number("9876543210"), "+919876543210")
        self.assertEqual(format_phone_number("+919876543210"), "+919876543210")
        self.assertEqual(format_phone_number("91-9876543210"), "+919876543210")

    def test_send_sms_alert_normalizes_phone_number(self):
        fake_client = FakeClient()
        orig_client = notify._client
        orig_number = notify.TWILIO_NUMBER
        try:
            notify._client = fake_client
            notify.TWILIO_NUMBER = "+17372508034"

            res = send_sms_alert("9876543210", "Test message")
            self.assertTrue(res["success"])
            self.assertEqual(fake_client.calls[0]["to"], "+919876543210")
        finally:
            notify._client = orig_client
            notify.TWILIO_NUMBER = orig_number

    def test_notify_all_contacts_processes_all_entries(self):
        contacts = [
            {"name": "Mom", "phone_number": "+919876543210"},
            {"name": "Dad", "phone_number": "+919876543211"},
            {"name": "Sibling", "phone_number": "+919876543212"},
        ]
        results = notify.notify_all_contacts(contacts, "Emergency test", repeat_calls=1)
        self.assertEqual(len(results), 3)
        self.assertEqual(results[0]["name"], "Mom")
        self.assertEqual(results[1]["name"], "Dad")
        self.assertEqual(results[2]["name"], "Sibling")


if __name__ == "__main__":
    unittest.main()

