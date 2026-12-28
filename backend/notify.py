import os
import re
import time
import threading
import requests
from dotenv import load_dotenv

load_dotenv()

TWILIO_SID = (os.getenv("TWILIO_SID") or os.getenv("TWILIO_ACCOUNT_SID") or "").strip()
TWILIO_AUTH_TOKEN = (os.getenv("TWILIO_AUTH_TOKEN") or "").strip()
TWILIO_NUMBER = (os.getenv("TWILIO_NUMBER") or "").strip()
FAST2SMS_API_KEY = os.getenv("FAST2SMS_API_KEY", "")

_client = None
if TWILIO_SID and TWILIO_AUTH_TOKEN:
    try:
        from twilio.rest import Client
        _client = Client(TWILIO_SID, TWILIO_AUTH_TOKEN)
    except Exception:
        _client = None


def get_candidate_twilio_numbers() -> list:
    """Returns available Twilio numbers for SMS backup if configured."""
    candidates = []
    if _client:
        try:
            numbers = _client.incoming_phone_numbers.list()
            for n in numbers:
                if n.phone_number and n.phone_number not in candidates:
                    candidates.append(n.phone_number)
        except Exception:
            pass
    env_num = os.getenv("TWILIO_NUMBER", "")
    if env_num and env_num not in candidates:
        candidates.append(env_num)
    return candidates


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
        return "Twilio Trial limitation: Direct programmatic verification is restricted on trial accounts."
    if "No Twilio trial phone number is assigned" in clean_s or "verified recipient" in clean_s:
        return "Number not verified on Twilio Trial account. Use Agora in-app calling, Telegram, or Direct SIM."
    if "Trial accounts can only use predefined SMS templates" in clean_s or "Invalid template name" in clean_s:
        return "Twilio Trial limitation: Custom SMS bodies are restricted on free trial accounts."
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


def _get_fast2sms_api_key() -> str:
    """Dynamically loads FAST2SMS_API_KEY from root .env or backend/.env (handles BOM & quotes)."""
    from dotenv import dotenv_values
    env_val = (os.getenv("FAST2SMS_API_KEY") or "").strip().strip('"').strip("'")
    if env_val:
        return env_val

    backend_dir = os.path.dirname(os.path.abspath(__file__))
    root_dir = os.path.dirname(backend_dir)
    for env_path in (
        os.path.join(root_dir, ".env"),
        os.path.join(backend_dir, ".env"),
    ):
        if not os.path.exists(env_path):
            continue
        for enc in ("utf-8-sig", "utf-8", "utf-16", "latin-1"):
            try:
                vals = dotenv_values(env_path, encoding=enc)
                for k, v in vals.items():
                    if k and k.strip().lstrip("\ufeff") == "FAST2SMS_API_KEY":
                        cleaned = str(v or "").strip().strip('"').strip("'")
                        if cleaned:
                            return cleaned
            except Exception:
                continue
    return ""


def send_fast2sms_alert(phone_number: str, message: str) -> dict:
    """Sends automated SMS to Indian (+91) numbers via Fast2SMS Quick Gateway."""
    api_key = _get_fast2sms_api_key()
    if not api_key:
        return {"success": False, "error": "FAST2SMS_API_KEY not configured"}

    clean_number = "".join(c for c in str(phone_number) if c.isdigit())
    if len(clean_number) > 10 and clean_number.startswith("91"):
        clean_number = clean_number[2:]

    url = "https://www.fast2sms.com/dev/bulkV2"
    headers = {
        "authorization": api_key.strip(),
        "Content-Type": "application/json",
    }
    payload = {
        "route": "q",
        "message": message,
        "language": "english",
        "flash": 0,
        "numbers": clean_number,
    }
    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=12)
        data = resp.json()
        if data.get("return") is True:
            print(f"[FAST2SMS SENT -> {clean_number}]: {data.get('message')}")
            return {"success": True, "provider": "Fast2SMS", "to": clean_number, "details": data}
        print(f"[FAST2SMS FAILED -> {clean_number}]: {data.get('message')}")
        return {"success": False, "provider": "Fast2SMS", "error": data.get("message", "Fast2SMS error"), "to": clean_number}
    except Exception as e:
        print(f"[FAST2SMS ERROR -> {clean_number}]: {e}")
        return {"success": False, "provider": "Fast2SMS", "error": str(e), "to": clean_number}


def send_sms_alert(to_number: str, message: str) -> dict:
    """Sends SMS backup via Fast2SMS (if configured) or Twilio SMS (if configured)."""
    formatted_to = format_phone_number(to_number)
    if not formatted_to or formatted_to == "+":
        return {"success": False, "error": "Invalid phone number", "to": to_number}

    if _get_fast2sms_api_key():
        f_res = send_fast2sms_alert(to_number, message)
        if f_res.get("success"):
            return f_res

    if not _client:
        print(f"[MOCK SMS -> {formatted_to}]: {message[:120]}")
        return {"success": True, "mock": True, "to": formatted_to}

    candidates = get_candidate_twilio_numbers()
    if not candidates:
        return {"success": False, "error": "No SMS sender number configured.", "to": formatted_to}

    last_err = None
    for from_num in candidates:
        try:
            msg = _client.messages.create(body=message, from_=from_num, to=formatted_to)
            print(f"[SMS SENT -> {formatted_to} via {from_num}]: SID={msg.sid}")
            return {"success": True, "sid": msg.sid, "to": formatted_to, "from": from_num}
        except Exception as e:
            last_err = e

    err_msg = _clean_error_message(last_err)
    print(f"[SMS FAILED -> {formatted_to}]: {err_msg}")
    return {
        "success": False,
        "error": err_msg,
        "to": formatted_to,
        "unverified_trial": _is_unverified_trial_error(str(last_err)),
    }


def get_telegram_token() -> str:
    """Dynamically reads TELEGRAM_BOT_TOKEN from backend/.env so edits take effect immediately."""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(env_path):
        load_dotenv(env_path, override=True)
    else:
        load_dotenv(override=True)
    return (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()


def send_telegram_alert(chat_id: str, message: str, bot_token: str = None) -> dict:
    """
    Sends automated emergency alert via official Telegram Bot API.
    Kept as a free, reliable backup notification channel alongside sequential Agora calling.
    """
    token = (bot_token or get_telegram_token()).strip()
    if not token:
        print(f"[TELEGRAM SKIPPED -> {chat_id}]: TELEGRAM_BOT_TOKEN not configured in backend/.env")
        return {"success": False, "error": "TELEGRAM_BOT_TOKEN not configured in backend/.env"}

    if not chat_id or not str(chat_id).strip():
        return {"success": False, "error": "No Telegram Chat ID stored for this contact"}

    clean_chat_id = str(chat_id).strip()
    try:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        resp = requests.post(
            url,
            json={
                "chat_id": clean_chat_id,
                "text": message,
                "disable_web_page_preview": False,
            },
            timeout=10,
        )
        if resp.status_code == 200:
            print(f"[TELEGRAM SENT -> {clean_chat_id}] Automated Telegram SOS delivered!")
            return {"success": True, "chat_id": clean_chat_id}

        err_msg = resp.text
        print(f"[TELEGRAM FAILED -> {clean_chat_id}]: HTTP {resp.status_code}: {err_msg}")
        return {"success": False, "error": f"HTTP {resp.status_code}: {err_msg}", "chat_id": clean_chat_id}
    except Exception as e:
        print(f"[TELEGRAM ERROR -> {clean_chat_id}]: {e}")
        return {"success": False, "error": str(e), "chat_id": clean_chat_id}


def get_telegram_bot_updates(bot_token: str = None) -> dict:
    """Fetches recent updates from the Telegram Bot to auto-detect contact chat IDs who tapped /start."""
    token = (bot_token or get_telegram_token()).strip()
    if not token:
        return {"success": False, "error": "TELEGRAM_BOT_TOKEN not configured in backend/.env"}
    try:
        me_res = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=8)
        bot_info = me_res.json().get("result", {}) if me_res.status_code == 200 else {}

        upd_res = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=8)
        updates = upd_res.json().get("result", []) if upd_res.status_code == 200 else []

        recent_users = []
        seen_ids = set()
        for u in reversed(updates):
            msg = u.get("message") or u.get("edited_message") or {}
            chat = msg.get("chat") or {}
            c_id = chat.get("id")
            if c_id and c_id not in seen_ids:
                seen_ids.add(c_id)
                recent_users.append({
                    "chat_id": str(c_id),
                    "first_name": chat.get("first_name", "") or chat.get("title", ""),
                    "last_name": chat.get("last_name", ""),
                    "username": chat.get("username", ""),
                    "latest_message": msg.get("text", ""),
                })
        return {
            "success": True,
            "bot_username": bot_info.get("username", "goldenhourplus_alert_bot"),
            "bot_name": bot_info.get("first_name", "Golden Hour+ Alert Bot"),
            "bot_link": f"https://t.me/{bot_info.get('username', 'goldenhourplus_alert_bot')}",
            "recent_users": recent_users,
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def get_twilio_call_status() -> dict:
    """Returns whether Twilio credentials are present for fallback outbound voice calling (no secrets)."""
    sid = (os.getenv("TWILIO_SID") or os.getenv("TWILIO_ACCOUNT_SID") or "").strip()
    tok = (os.getenv("TWILIO_AUTH_TOKEN") or "").strip()
    num = (os.getenv("TWILIO_NUMBER") or "").strip()
    cb = (os.getenv("TWILIO_STATUS_CALLBACK") or "").strip()
    india_caller_id = num.startswith("+91") or (num.startswith("91") and len(num) == 12)
    return {
        "configured": bool(sid and tok and _client is not None),
        "has_number": bool(num),
        "india_caller_id_blocked": india_caller_id,
        "callback_configured": bool(cb),
        "callback_is_public_https": (
            cb.startswith("https://") and "127.0.0.1" not in cb and "localhost" not in cb
        ),
        "warning": (
            "TWILIO_NUMBER uses +91; Twilio blocks outbound calls originating from Indian (+91) caller IDs."
            if india_caller_id
            else ""
        ),
    }


def place_twilio_voice_call(
    to_number: str,
    patient_name: str = "Patient",
    symptom_text: str = "Critical Medical Emergency",
    location_text: str = "",
) -> dict:
    """
    Fallback PSTN outbound voice call via Twilio when Exotel is not configured.
    Note: Twilio trial accounts can only call Verified Caller IDs and may restrict +91 caller IDs.
    """
    formatted_to = format_phone_number(to_number)
    if not formatted_to or formatted_to == "+":
        return {"success": False, "provider": "twilio", "status": "failed", "error": "Invalid phone number"}

    if not _client:
        return {
            "success": False,
            "provider": "twilio",
            "status": "not_configured",
            "error": "Twilio credentials missing in .env",
        }

    candidates = get_candidate_twilio_numbers()
    if not candidates:
        return {
            "success": False,
            "provider": "twilio",
            "status": "not_configured",
            "error": "No TWILIO_NUMBER configured in .env",
        }

    safe_name = (patient_name or "Patient").strip()
    loc_part = f" Location: {location_text}." if location_text else ""
    twiml = (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<Response><Say voice="alice" language="en-US">'
        f'Emergency alert from Golden Hour Plus! {safe_name} needs urgent help. '
        f'Reported condition: {symptom_text}.{loc_part} '
        f'Please check your SMS or Telegram message and call {safe_name} immediately.'
        f'</Say></Response>'
    )
    voice_url = f"https://twimlets.com/echo?Twiml={requests.utils.quote(twiml)}"

    status_cb = (os.getenv("TWILIO_STATUS_CALLBACK") or "").strip()
    cb_is_public_https = (
        status_cb.startswith("https://") and "127.0.0.1" not in status_cb and "localhost" not in status_cb
    )

    last_err = ""
    for from_num in candidates:
        if from_num.startswith("+91"):
            last_err = "Twilio blocks outbound calls from Indian (+91) caller IDs. Use Exotel, an international Twilio caller ID, or SIM Call."
            continue
        try:
            create_kwargs = {"url": voice_url, "from_": from_num, "to": formatted_to}
            if cb_is_public_https:
                create_kwargs["status_callback"] = status_cb
                create_kwargs["status_callback_event"] = ["initiated", "ringing", "answered", "completed"]
            call = _client.calls.create(**create_kwargs)
            print(f"[TWILIO CALL SENT -> {formatted_to} via {from_num}]: SID={call.sid}")
            return {
                "success": True,
                "provider": "twilio",
                "call_sid": call.sid,
                "status": (call.status or "provider_accepted").lower(),
                "to": formatted_to,
                "from": from_num,
                "callback_enabled": cb_is_public_https,
            }
        except Exception as e:
            last_err = _clean_error_message(e)

    print(f"[TWILIO CALL FAILED -> {formatted_to}]: {last_err}")
    return {
        "success": False,
        "provider": "twilio",
        "call_sid": None,
        "status": "failed",
        "to": formatted_to,
        "error": last_err or "Twilio call request failed.",
    }


def notify_single_contact(
    contact_info: dict,
    message: str,
    patient_name: str = "User",
    symptom_text: str = "",
    location_text: str = "",
    eta_minutes: float = None,
    hospital_name: str = "",
    ambulance_phone: str = "",
    hospital_phone: str = "",
    repeat_calls: int = 2,
) -> dict:
    """
    Dispatches backup notification channels (Telegram Bot SOS + SMS).
    Voice/video calling has been replaced by sequential one-by-one Agora calling
    in backend/calling/call_manager.py.
    """
    name = contact_info.get("name", "Emergency Contact")
    phone = contact_info.get("phone_number", "")
    telegram_chat_id = contact_info.get("telegram_chat_id", "")

    telegram_res = send_telegram_alert(telegram_chat_id, message) if telegram_chat_id else {"success": False, "error": "No Telegram Chat ID configured"}
    sms_res = send_sms_alert(phone, message) if phone else {"success": False, "error": "No phone number configured"}
    call_res = {
        "success": False,
        "skipped": True,
        "provider": "agora_sequential",
        "note": "Managed sequentially (Contact 1 -> 2 -> 3) by backend/calling/call_manager.py",
    }

    is_success = bool(telegram_res.get("success") or sms_res.get("success"))

    return {
        "name": name,
        "phone": phone,
        "formatted_phone": format_phone_number(phone),
        "telegram_chat_id": telegram_chat_id,
        "success": is_success,
        "telegram": telegram_res,
        "call": call_res,
        "sms": sms_res,
    }


def notify_all_contacts(
    contacts: list,
    message: str,
    patient_name: str = "User",
    symptom_text: str = "",
    location_text: str = "",
    eta_minutes: float = None,
    hospital_name: str = "",
    ambulance_phone: str = "",
    hospital_phone: str = "",
    repeat_calls: int = 2,
) -> list[dict]:
    """
    Sends Telegram + SMS backup alerts to configured contacts.
    App-to-app emergency calling is handled one-by-one via Agora RTC.
    """
    results = []
    for contact in contacts:
        if isinstance(contact, dict):
            c_dict = contact
        else:
            c_dict = {
                "name": getattr(contact, "name", "Contact"),
                "phone_number": getattr(contact, "phone_number", str(contact)),
                "telegram_chat_id": getattr(contact, "telegram_chat_id", ""),
            }

        if not c_dict["phone_number"] and not c_dict.get("telegram_chat_id"):
            continue

        res = notify_single_contact(
            c_dict,
            message,
            patient_name=patient_name,
            symptom_text=symptom_text,
            location_text=location_text,
            eta_minutes=eta_minutes,
            hospital_name=hospital_name,
            ambulance_phone=ambulance_phone,
            hospital_phone=hospital_phone,
            repeat_calls=repeat_calls,
        )
        results.append(res)

    return results
