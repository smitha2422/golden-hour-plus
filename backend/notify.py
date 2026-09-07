import os
import re
import time
import threading
import requests
from dotenv import load_dotenv

load_dotenv()

TWILIO_SID = os.getenv("TWILIO_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_NUMBER = os.getenv("TWILIO_NUMBER")
TWILIO_VOICE_URL = os.getenv("TWILIO_VOICE_URL", "http://demo.twilio.com/docs/voice.xml")

_client = None
if TWILIO_SID and TWILIO_AUTH_TOKEN:
    from twilio.rest import Client
    _client = Client(TWILIO_SID, TWILIO_AUTH_TOKEN)


def get_candidate_twilio_numbers() -> list:
    """Returns all available Twilio numbers to ensure maximum deliverability."""
    candidates = []
    if _client:
        try:
            numbers = _client.incoming_phone_numbers.list()
            for n in numbers:
                if n.phone_number and n.phone_number not in candidates:
                    candidates.append(n.phone_number)
        except Exception:
            pass
    env_num = os.getenv("TWILIO_NUMBER", "+17372508034")
    if env_num and env_num not in candidates:
        candidates.append(env_num)
    if "+17372508034" not in candidates:
        candidates.append("+17372508034")
    return candidates


def get_active_twilio_number() -> str:
    """Returns the primary active incoming number from Twilio or env."""
    nums = get_candidate_twilio_numbers()
    return nums[0] if nums else (TWILIO_NUMBER or "+17372508034")


def format_phone_number(number: str) -> str:
    """Strips spaces/dashes, prepends +91 for bare 10-digit numbers, or + if missing."""
    if not number:
        return ""
    cleaned = "".join(c for c in str(number) if c.isdigit() or c == "+")
    if not cleaned.startswith("+"):
        if len(cleaned) == 10:
            return f"+91{cleaned}"
        return f"+{cleaned}"
    return cleaned


def _clean_error_message(err_obj) -> str:
    """Strips ANSI terminal escape codes and formats clean user-friendly error messages."""
    s = str(err_obj)
    ansi_escape = re.compile(r'\x1b\[[0-9;]*[mGKF]')
    clean_s = ansi_escape.sub('', s).strip()
    if "This feature is not available on a Trial account" in clean_s:
        return "Twilio Trial limitation: Direct programmatic verification is restricted on trial accounts. Use Direct Call or verify on Twilio Console."
    if "No Twilio trial phone number is assigned" in clean_s or "verified recipient" in clean_s:
        return "Number not verified on Twilio Trial account. Use Direct Call or SMS to contact immediately."
    return clean_s


def _is_unverified_trial_error(err_str: str) -> bool:
    if not err_str:
        return False
    s = str(err_str).lower()
    return (
        "unverified" in s
        or "trial" in s
        or "verified recipient" in s
        or "21608" in s
        or "422" in s
        or "no twilio trial phone number" in s
    )


def send_sms_alert(to_number: str, message: str) -> dict:
    """Sends SMS via Twilio. Tries active numbers. Returns dict with success status."""
    formatted_to = format_phone_number(to_number)
    if not formatted_to or formatted_to == "+":
        return {"success": False, "error": "Invalid phone number", "to": to_number}

    if not _client:
        print(f"[MOCK SMS -> {formatted_to}]: {message}")
        return {"success": True, "mock": True, "to": formatted_to}

    candidates = get_candidate_twilio_numbers()
    if not candidates:
        err = "No active Twilio phone number found on this Twilio account."
        return {"success": False, "error": err, "to": formatted_to, "needs_twilio_number": True}

    last_err = None
    for from_num in candidates:
        try:
            msg = _client.messages.create(body=message, from_=from_num, to=formatted_to)
            print(f"[SMS SENT -> {formatted_to} via {from_num}]: SID={msg.sid}")
            return {"success": True, "sid": msg.sid, "to": formatted_to, "from": from_num}
        except Exception as e:
            last_err = e

    err_msg = _clean_error_message(last_err)
    is_unverified = _is_unverified_trial_error(str(last_err))
    print(f"[SMS FAILED -> {formatted_to}]: {err_msg}")
    return {
        "success": False,
        "error": err_msg,
        "to": formatted_to,
        "unverified_trial": is_unverified,
        "needs_twilio_verification": is_unverified,
    }


def generate_emergency_voice_url(patient_name: str = "User", symptom_text: str = "") -> str:
    """Generates a dynamic Twimlets Echo URL with the patient's name and urgent emergency message."""
    safe_name = (patient_name or "User").strip()
    symptom_detail = f" Reported symptom: {symptom_text}." if symptom_text else ""
    
    twiml_text = (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<Response>'
        f'<Say voice="alice" language="en-US">'
        f'Emergency alert for {safe_name}! '
        f'{safe_name} is having a critical medical emergency.{symptom_detail} '
        f'Please check the Golden Hour app and your phone messages immediately.'
        f'</Say>'
        f'<Pause length="2"/>'
        f'<Say voice="alice" language="en-US">'
        f'Repeating: Emergency alert for {safe_name}. Immediate medical attention is required.'
        f'</Say>'
        f'</Response>'
    )
    encoded_twiml = requests.utils.quote(twiml_text)
    return f"https://twimlets.com/echo?Twiml={encoded_twiml}"


def _repeat_call_worker(formatted_to: str, voice_url: str, initial_call_sid: str = None, repeat_count: int = 2, interval_sec: int = 35):
    """
    Background worker that only repeats emergency calls IF previous calls were NOT answered.
    """
    last_sid = initial_call_sid
    for i in range(1, repeat_count):
        time.sleep(interval_sec)
        if not _client:
            print(f"[MOCK REPEAT CALL #{i+1} -> {formatted_to}]")
            continue

        if last_sid:
            try:
                prev_call = _client.calls(last_sid).fetch()
                status = (prev_call.status or "").lower()
                duration = int(prev_call.duration or 0)
                if status == "in-progress" or (status == "completed" and duration > 0):
                    print(f"[REPEAT CALL CANCELLED -> {formatted_to}]: Recipient answered (status: {status}, duration: {duration}s).")
                    return
            except Exception as e:
                print(f"[REPEAT STATUS CHECK WARNING -> {formatted_to}]: {e}")

        candidates = get_candidate_twilio_numbers()
        for from_num in candidates:
            try:
                call = _client.calls.create(
                    url=voice_url,
                    from_=from_num,
                    to=formatted_to,
                )
                last_sid = call.sid
                print(f"[REPEAT CALL #{i+1} PLACED -> {formatted_to} via {from_num}]: SID={call.sid}")
                break
            except Exception:
                continue


def trigger_call_alert(to_number: str, patient_name: str = "User", symptom_text: str = "", repeat_count: int = 2) -> dict:
    """
    Places automated voice call alert via Twilio using dynamic TwiML URL containing patient's name.
    Tries all candidate from_ numbers to maximize delivery.
    """
    formatted_to = format_phone_number(to_number)
    if not formatted_to or formatted_to == "+":
        return {"success": False, "error": "Invalid phone number", "to": to_number}

    if not _client:
        print(f"[MOCK CALL -> {formatted_to}]: Emergency alert for {patient_name}.")
        return {"success": True, "mock": True, "to": formatted_to}

    candidates = get_candidate_twilio_numbers()
    if not candidates:
        err = "No active Twilio phone number found on this Twilio account."
        return {"success": False, "error": err, "to": formatted_to, "needs_twilio_number": True}

    voice_url = generate_emergency_voice_url(patient_name, symptom_text)

    last_err = None
    for from_num in candidates:
        try:
            call = _client.calls.create(
                url=voice_url,
                from_=from_num,
                to=formatted_to,
            )
            print(f"[CALL INITIATED -> {formatted_to} for {patient_name} via {from_num}]: SID={call.sid}")

            if repeat_count > 1:
                t = threading.Thread(
                    target=_repeat_call_worker,
                    args=(formatted_to, voice_url, call.sid, repeat_count, 35),
                    daemon=True,
                )
                t.start()

            return {"success": True, "sid": call.sid, "to": formatted_to, "from": from_num, "patient_name": patient_name, "repeat_scheduled": repeat_count > 1}
        except Exception as e:
            last_err = e

    err_msg = _clean_error_message(last_err)
    is_unverified = _is_unverified_trial_error(str(last_err))
    print(f"[CALL FAILED -> {formatted_to}]: {err_msg}")
    return {
        "success": False,
        "error": err_msg,
        "to": formatted_to,
        "unverified_trial": is_unverified,
        "needs_twilio_verification": is_unverified,
        "help": (
            "Twilio Free Trial restriction: This phone number must be added to your Twilio Verified Caller IDs."
            if is_unverified else ""
        ),
    }


def request_twilio_caller_id_verification(phone_number: str, friendly_name: str = "") -> dict:
    """
    Triggers an automated Twilio verification call to register a new phone number as a Verified Caller ID.
    Twilio calls the destination phone number and provides/requests a 6-digit validation code.
    """
    formatted_to = format_phone_number(phone_number)
    if not formatted_to or formatted_to == "+":
        return {"success": False, "error": "Invalid phone number format", "phone_number": phone_number}

    if not _client:
        return {"success": False, "error": "Twilio client is not initialized. Please verify TWILIO_SID and TWILIO_AUTH_TOKEN in backend/.env"}

    try:
        req = _client.validation_requests.create(
            phone_number=formatted_to,
            friendly_name=friendly_name or f"Emergency Contact {formatted_to}",
        )
        print(f"[TWILIO VERIFICATION REQUEST SENT -> {formatted_to}]: Code={req.validation_code}")
        return {
            "success": True,
            "validation_code": req.validation_code,
            "phone_number": req.phone_number,
            "call_sid": getattr(req, "call_sid", ""),
            "message": f"Twilio is calling {formatted_to}. When you answer the call, enter or confirm the 6-digit code: {req.validation_code}",
            "console_url": "https://console.twilio.com/us1/develop/phone-numbers/manage/verified-caller-ids",
        }
    except Exception as e:
        err_msg = _clean_error_message(e)
        print(f"[TWILIO VERIFICATION REQUEST FAILED -> {formatted_to}]: {err_msg}")
        return {
            "success": False,
            "error": err_msg,
            "phone_number": formatted_to,
            "console_url": "https://console.twilio.com/us1/develop/phone-numbers/manage/verified-caller-ids",
            "help": "You can easily verify this number directly on Twilio Console via SMS OTP."
        }


def test_twilio_call(to_number: str, patient_name: str = "Demo User") -> dict:
    """
    Places an immediate test voice call to verify if Twilio can reach this number.
    """
    return trigger_call_alert(to_number, patient_name=patient_name, symptom_text="Golden Hour Live Test Alert", repeat_count=1)


def get_twilio_account_status() -> dict:
    """
    Returns account information, active phone number status, and direct verification links.
    """
    if not _client or not TWILIO_SID:
        return {"configured": False, "account_type": "Not configured", "twilio_number": ""}
    try:
        acc = _client.api.v2010.accounts(TWILIO_SID).fetch()
        active_num = get_active_twilio_number()
        has_twilio_number = bool(active_num)

        return {
            "configured": True,
            "account_type": acc.type,
            "is_trial": (acc.type or "").lower() == "trial",
            "twilio_number": active_num,
            "has_active_number": has_twilio_number,
            "needs_provisioning": not has_twilio_number,
            "console_dashboard_url": "https://console.twilio.com",
            "console_verification_url": "https://console.twilio.com/us1/develop/phone-numbers/manage/verified-caller-ids",
            "geo_permissions_url": "https://console.twilio.com/us1/develop/voice/settings/geo-permissions",
            "issue_diagnostics": [
                "1. Missing Twilio Number: If numbers were deleted, click 'Get a trial phone number' on https://console.twilio.com",
                "2. International Voice Permissions: Check India (+91) at https://console.twilio.com/us1/develop/voice/settings/geo-permissions",
                "3. Verified Caller IDs: Add destination number at https://console.twilio.com/us1/develop/phone-numbers/manage/verified-caller-ids"
            ]
        }
    except Exception as e:
        return {"configured": True, "account_type": "Unknown", "error": str(e), "twilio_number": TWILIO_NUMBER}


def send_callmebot_whatsapp(phone_number: str, api_key: str, message: str) -> dict:
    """
    Sends WhatsApp message via CallMeBot API.
    Recipient must have activated CallMeBot once by texting 'I allow callmebot to send me messages'
    to get their unique API key.
    """
    if not api_key:
        print(f"[CALLMEBOT SKIPPED -> {phone_number}]: no API key provided")
        return {"success": False, "error": "No CallMeBot API key saved for this contact"}

    clean_number = format_phone_number(phone_number).replace("+", "")
    try:
        resp = requests.get(
            "https://api.callmebot.com/whatsapp.php",
            params={"phone": clean_number, "text": message, "apikey": api_key.strip()},
            timeout=12,
        )
        if resp.status_code == 200 and "APIKey is invalid" not in resp.text:
            print(f"[CALLMEBOT SENT -> {clean_number}]")
            return {"success": True, "phone": clean_number}
        
        error_text = resp.text
        print(f"[CALLMEBOT FAILED -> {clean_number}]: HTTP {resp.status_code}: {error_text}")
        return {"success": False, "error": f"HTTP {resp.status_code}: {error_text}", "phone": clean_number}
    except Exception as e:
        print(f"[CALLMEBOT ERROR -> {clean_number}]: {e}")
        return {"success": False, "error": str(e), "phone": clean_number}


def notify_single_contact(contact_info: dict, message: str, patient_name: str = "User", symptom_text: str = "", repeat_calls: int = 2) -> dict:
    """Dispatches Call, SMS, and WhatsApp alerts to a single contact and returns detailed status."""
    name = contact_info.get("name", "Emergency Contact")
    phone = contact_info.get("phone_number", "")
    api_key = contact_info.get("callmebot_api_key", "")

    whatsapp_res = send_callmebot_whatsapp(phone, api_key, message) if api_key else {"success": False, "error": "No CallMeBot API Key configured"}
    sms_res = send_sms_alert(phone, message)
    call_res = trigger_call_alert(phone, patient_name=patient_name, symptom_text=symptom_text, repeat_count=repeat_calls)

    is_success = whatsapp_res.get("success") or sms_res.get("success") or call_res.get("success")

    return {
        "name": name,
        "phone": phone,
        "formatted_phone": format_phone_number(phone),
        "success": is_success,
        "call": call_res,
        "sms": sms_res,
        "whatsapp": whatsapp_res,
    }


def notify_all_contacts(contacts: list, message: str, patient_name: str = "User", symptom_text: str = "", repeat_calls: int = 2) -> list[dict]:
    """
    Iterates through EVERY contact in the list and triggers alerts for ALL numbers.
    Guarantees every contact in the list is processed with the patient's name announced.
    """
    results = []
    for contact in contacts:
        if isinstance(contact, dict):
            c_dict = contact
        else:
            c_dict = {
                "name": getattr(contact, "name", "Contact"),
                "phone_number": getattr(contact, "phone_number", str(contact)),
                "callmebot_api_key": getattr(contact, "callmebot_api_key", ""),
            }
        
        if not c_dict["phone_number"]:
            continue
            
        res = notify_single_contact(c_dict, message, patient_name=patient_name, symptom_text=symptom_text, repeat_calls=repeat_calls)
        results.append(res)
        
    return results