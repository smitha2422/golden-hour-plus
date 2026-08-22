import os
from dotenv import load_dotenv
import re

def _normalize_number(number: str) -> str:
    """Strips spaces/dashes and ensures a + prefix, so stored numbers always match Twilio's verified format."""
    number = number.strip().replace(" ", "").replace("-", "")
    if not number.startswith("+"):
        number = "+" + number
    return number


load_dotenv()

TWILIO_SID = os.getenv("TWILIO_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_NUMBER = os.getenv("TWILIO_NUMBER")

_client = None
if TWILIO_SID and TWILIO_AUTH_TOKEN:
    from twilio.rest import Client
    _client = Client(TWILIO_SID, TWILIO_AUTH_TOKEN)


def send_sms_alert(to_number: str, message: str) -> bool:
    if not _client:
        print(f"[MOCK SMS -> {to_number}]: {message}")
        return True
    try:
        _client.messages.create(body=message, from_=TWILIO_NUMBER, to=to_number)
        return True
    except Exception as e:
        print(f"[SMS FAILED -> {to_number}]: {e}")
        return False


def trigger_call_alert(to_number: str) -> bool:
    if not _client:
        print(f"[MOCK CALL -> {to_number}]: Emergency alert.")
        return True
    try:
        _client.calls.create(
            twiml='<Response><Say>Emergency alert. Please check the app immediately.</Say></Response>',
            from_=TWILIO_NUMBER,
            to=to_number,
        )
        return True
    except Exception as e:
        print(f"[CALL FAILED -> {to_number}]: {e}")
        return False


def notify_all_contacts(contacts: list, message: str):
    succeeded = []
    failed = []
    for contact in contacts:
        contact = _normalize_number(contact)
        if not contact or contact == "+":
            continue
        sms_ok = send_sms_alert(contact, message)
        call_ok = trigger_call_alert(contact)
        if sms_ok or call_ok:
            succeeded.append(contact)
        else:
            failed.append(contact)
    return succeeded, failed