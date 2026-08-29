import os
import re
import requests
from dotenv import load_dotenv

load_dotenv()

TWILIO_SID = os.getenv("TWILIO_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_NUMBER = os.getenv("TWILIO_NUMBER")

_client = None
if TWILIO_SID and TWILIO_AUTH_TOKEN:
    from twilio.rest import Client
    _client = Client(TWILIO_SID, TWILIO_AUTH_TOKEN)


def format_phone_number(number: str) -> str:
    """Strips spaces/dashes, prepends +91 for bare 10-digit numbers, or + if missing."""
    if not number:
        return number
    cleaned = "".join(c for c in str(number) if c.isdigit() or c == "+")
    if not cleaned.startswith("+"):
        if len(cleaned) == 10:
            return f"+91{cleaned}"
        return f"+{cleaned}"
    return cleaned


def send_sms_alert(to_number: str, message: str) -> bool:
    formatted_to = format_phone_number(to_number)
    if not _client:
        print(f"[MOCK SMS -> {formatted_to}]: {message}")
        return True
    try:
        _client.messages.create(body=message, from_=TWILIO_NUMBER, to=formatted_to)
        return True
    except Exception as e:
        print(f"[SMS FAILED -> {formatted_to}]: {e}")
        return False


def trigger_call_alert(to_number: str) -> bool:
    formatted_to = format_phone_number(to_number)
    if not _client:
        print(f"[MOCK CALL -> {formatted_to}]: Emergency alert.")
        return True
    try:
        _client.calls.create(
            twiml='<Response><Say>Emergency alert. Please check the app immediately.</Say></Response>',
            from_=TWILIO_NUMBER,
            to=formatted_to,
        )
        return True
    except Exception as e:
        print(f"[CALL FAILED -> {formatted_to}]: {e}")
        return False


def notify_all_contacts(contacts: list, message: str):
    succeeded, failed = [], []
    for contact in contacts:
        contact = format_phone_number(str(contact))
        if not contact or contact == "+":
            continue
        sms_ok = send_sms_alert(contact, message)
        call_ok = trigger_call_alert(contact)
        (succeeded if (sms_ok or call_ok) else failed).append(contact)
    return succeeded, failed


def send_whatsapp_alert(to_number: str, message: str) -> bool:
    from_whatsapp = "whatsapp:+14155238886"
    formatted_number = format_phone_number(to_number)
    if not _client:
        print(f"[MOCK WHATSAPP -> {formatted_number}]: {message}")
        return True
    try:
        _client.messages.create(body=message, from_=from_whatsapp, to=f"whatsapp:{formatted_number}")
        return True
    except Exception as e:
        print(f"[WHATSAPP FAILED -> {formatted_number}]: {e}")
        return False


def send_callmebot_whatsapp(phone_number: str, api_key: str, message: str) -> bool:
    if not api_key:
        print(f"[CALLMEBOT SKIPPED -> {phone_number}]: no API key stored for this contact")
        return False
    clean_number = format_phone_number(phone_number).replace("+", "")
    try:
        resp = requests.get(
            "https://api.callmebot.com/whatsapp.php",
            params={"phone": clean_number, "text": message, "apikey": api_key},
            timeout=10,
        )
        if resp.status_code == 200:
            return True
        print(f"[CALLMEBOT FAILED -> {phone_number}]: HTTP {resp.status_code}: {resp.text}")
        return False
    except Exception as e:
        print(f"[CALLMEBOT FAILED -> {phone_number}]: {e}")
        return False