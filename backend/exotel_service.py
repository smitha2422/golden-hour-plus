"""
backend/exotel_service.py
Exotel Flow-Based Outbound Emergency Calling Service.

Places ordinary Indian mobile (PSTN) calls via Exotel's documented Connect API:
  POST https://{EXOTEL_HOST}/v1/Accounts/{EXOTEL_ACCOUNT_SID}/Calls/connect.json
using HTTP Basic Auth (EXOTEL_API_KEY, EXOTEL_API_TOKEN).

IMPORTANT:
  - Per Exotel's Calls/connect documentation, `From` (destination mobile number) uses
    a leading zero for Indian 10-digit mobile numbers: `0XXXXXXXXXX` (e.g. `09876543210`).
  - `CallerId` is your ExoPhone virtual number.
  - `Url` is your Exotel App Bazaar voice flow URL.
  - Never expose EXOTEL_API_KEY or EXOTEL_API_TOKEN in the React Native app.
  - On Exotel Trial accounts (before KYC approval), outbound calls only succeed to
    verified users on your Exotel account.
"""

import os
import html
import requests
from dotenv import load_dotenv, dotenv_values

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BACKEND_DIR)


def _read_env_merged() -> dict:
    """Safely merges root .env and backend/.env values (stripping quotes/BOM) without logging secrets."""
    merged = {}
    for env_path in (
        os.path.join(ROOT_DIR, ".env"),
        os.path.join(BACKEND_DIR, ".env"),
    ):
        if not os.path.exists(env_path):
            continue
        for enc in ("utf-8-sig", "utf-8", "utf-16", "latin-1"):
            try:
                vals = dotenv_values(env_path, encoding=enc)
                for k, v in vals.items():
                    if k:
                        clean_k = k.strip().lstrip("\ufeff")
                        clean_v = str(v if v is not None else "").strip().strip('"').strip("'")
                        if clean_v:
                            merged[clean_k] = clean_v
                break
            except Exception:
                continue
    return merged


def _load_exotel_env() -> dict:
    """Dynamically loads EXOTEL_* settings from root .env and backend/.env without exposing secrets."""
    file_vals = _read_env_merged()

    def _get(name: str, default: str = "") -> str:
        val = (file_vals.get(name) or os.getenv(name) or default).strip().strip('"').strip("'")
        return val

    sid = _get("EXOTEL_ACCOUNT_SID")
    app_id = _get("EXOTEL_APP_ID")
    flow_url = _get("EXOTEL_FLOW_URL")
    # Support constructing the documented flow URL automatically if EXOTEL_APP_ID is provided.
    if not flow_url and sid and app_id:
        flow_url = f"http://my.exotel.com/{sid}/exoml/start_voice/{app_id}"

    return {
        "sid": sid,
        "api_key": _get("EXOTEL_API_KEY"),
        "api_token": _get("EXOTEL_API_TOKEN"),
        "host": _get("EXOTEL_HOST", "api.in.exotel.com"),
        "caller_id": _get("EXOTEL_CALLER_ID"),
        "flow_url": flow_url,
        "callback_url": _get("EXOTEL_STATUS_CALLBACK"),
    }


def format_exotel_india_phone(phone_number: str) -> str:
    """
    Formats Indian mobile numbers with a leading zero (`0XXXXXXXXXX`) as documented
    for Exotel's Calls/connect API. Preserves non-Indian international numbers (`+...`).
    """
    raw = str(phone_number or "").strip()
    cleaned = "".join(c for c in raw if c.isdigit() or c == "+")
    if not cleaned:
        raise ValueError("Phone number is required.")

    digits_only = "".join(c for c in cleaned if c.isdigit())

    # +91XXXXXXXXXX or 91XXXXXXXXXX -> 0XXXXXXXXXX
    if (cleaned.startswith("+91") or cleaned.startswith("91")) and len(digits_only) == 12:
        return "0" + digits_only[2:]
    # 0XXXXXXXXXX -> keep leading zero
    if cleaned.startswith("0") and len(digits_only) == 11:
        return digits_only
    # XXXXXXXXXX (10-digit Indian mobile) -> 0XXXXXXXXXX
    if not cleaned.startswith("+") and len(digits_only) == 10:
        return "0" + digits_only
    # Other international E.164 numbers
    if cleaned.startswith("+") and len(digits_only) >= 8:
        return cleaned

    raise ValueError(f"Invalid phone number format for Exotel: {phone_number}")


def _is_real_public_callback_url(url: str) -> bool:
    """Returns True only for real public HTTPS callback URLs (rejects localhost & placeholders)."""
    u = str(url or "").strip().lower()
    if not u.startswith("https://"):
        return False
    blocked_markers = (
        "127.0.0.1",
        "localhost",
        "your_public_domain",
        "your-public-domain",
        "example.com",
        "placeholder",
    )
    return not any(m in u for m in blocked_markers)


def _redact_phone(phone_number: str) -> str:
    digits = "".join(c for c in str(phone_number or "") if c.isdigit())
    if len(digits) <= 4:
        return "****"
    return f"******{digits[-4:]}"


def get_exotel_status() -> dict:
    """Returns safe Exotel configuration status without revealing API keys or tokens."""
    cfg = _load_exotel_env()
    missing = [
        name
        for name, val in [
            ("EXOTEL_ACCOUNT_SID", cfg["sid"]),
            ("EXOTEL_API_KEY", cfg["api_key"]),
            ("EXOTEL_API_TOKEN", cfg["api_token"]),
            ("EXOTEL_CALLER_ID", cfg["caller_id"]),
            ("EXOTEL_FLOW_URL", cfg["flow_url"]),
        ]
        if not val
    ]
    callback_configured = bool(cfg["callback_url"])
    callback_is_public_https = _is_real_public_callback_url(cfg["callback_url"])
    flow_has_placeholder = any(
        m in (cfg["flow_url"] or "").upper()
        for m in ("YOUR_ACCOUNT_SID", "YOUR_APP_ID", "/ACCOUNT_SID/", "/APP_ID")
    )

    return {
        "provider": "exotel",
        "configured": len(missing) == 0 and not flow_has_placeholder,
        "missing_keys": missing,
        "host": cfg["host"],
        "caller_id_configured": bool(cfg["caller_id"]),
        "flow_url_configured": bool(cfg["flow_url"]) and not flow_has_placeholder,
        "flow_url_has_placeholder": flow_has_placeholder,
        "callback_configured": callback_configured,
        "callback_is_public_https": callback_is_public_https,
        "status_callback_events_enabled": False,
        "phone_format": "0XXXXXXXXXX (Indian leading-zero format per Exotel Calls/connect docs)",
        "note": (
            "Exotel trial accounts can only call verified users until KYC is approved. "
            "Use a real public HTTPS URL (deployed server or tunnel) for EXOTEL_STATUS_CALLBACK. "
            "StatusCallbackEvents is omitted for ExoML flow URL calls to avoid HTTP 400."
        ),
    }


def _extract_exotel_error(response) -> str:
    try:
        data = response.json()
        err = data.get("RestException") or data
        msg = err.get("Message") or err.get("message") or response.text
        code = err.get("Code") or err.get("code")
        return f"Exotel HTTP {response.status_code} (code={code}): {msg}" if code else f"Exotel HTTP {response.status_code}: {msg}"
    except Exception:
        return f"Exotel HTTP {response.status_code}: {str(getattr(response, 'text', ''))[:240]}"


def build_multilingual_emergency_messages(
    patient_name: str,
    symptom_text: str = "",
    repeat_count: int = 2,
    include_press_1: bool = True,
    ack_url: str = "",
) -> dict:
    """
    Builds dynamic English, Kannada, and Hindi emergency announcements using the active
    patient's real name from SQLite (never hardcoded), repeated `repeat_count` times (max 10).
    Returns both plain text (for Exotel Greeting dynamic URL) and escaped ExoML XML.
    """
    clean_name = " ".join(str(patient_name or "").split()).strip() or "the patient"
    clean_symptom = " ".join(str(symptom_text or "").split()).strip()
    loops = max(1, min(10, int(repeat_count or 2)))

    english = (
        f"Emergency alert! This is an emergency notification for {clean_name}. "
        f"{clean_name} may need immediate assistance. Please contact them immediately."
    )
    kannada = (
        f"ತುರ್ತು ಎಚ್ಚರಿಕೆ! ಇದು {clean_name} ಅವರ ತುರ್ತು ಪರಿಸ್ಥಿತಿಯ ಕುರಿತು ಸಂದೇಶವಾಗಿದೆ. "
        f"ದಯವಿಟ್ಟು ತಕ್ಷಣ ಅವರನ್ನು ಸಂಪರ್ಕಿಸಿ."
    )
    hindi = (
        f"आपातकालीन सूचना! यह {clean_name} की आपातकालीन स्थिति के बारे में संदेश है। "
        f"कृपया उनसे तुरंत संपर्क करें।"
    )

    if clean_symptom:
        english_full = f"{english} Reported alert: {clean_symptom}."
    else:
        english_full = english

    press1_en = " Press 1 to acknowledge this emergency." if include_press_1 else ""
    single_sequence = f"{english_full} {kannada} {hindi}{press1_en}".strip()
    combined_text = " ".join([single_sequence] * loops)

    esc_en = html.escape(english_full)
    esc_kn = html.escape(kannada)
    esc_hi = html.escape(hindi)
    esc_p1 = html.escape("Press 1 to acknowledge this emergency and stop escalation.")

    say_blocks = []
    for _ in range(loops):
        say_blocks.append(f'  <Say language="en-IN">{esc_en}</Say>')
        say_blocks.append(f'  <Say language="kn-IN">{esc_kn}</Say>')
        say_blocks.append(f'  <Say language="hi-IN">{esc_hi}</Say>')

    if include_press_1 and ack_url and _is_real_public_callback_url(ack_url):
        esc_ack = html.escape(ack_url, quote=True)
        gather_block = (
            f'  <Gather numDigits="1" timeout="10" action="{esc_ack}">\n'
            f'    <Say language="en-IN">{esc_p1}</Say>\n'
            f'  </Gather>'
        )
    elif include_press_1:
        gather_block = f'  <Say language="en-IN">{esc_p1}</Say>'
    else:
        gather_block = ""

    exoml_parts = ['<?xml version="1.0" encoding="UTF-8"?>', "<Response>", *say_blocks]
    if gather_block:
        exoml_parts.append(gather_block)
    exoml_parts.append("  <Hangup/>")
    exoml_parts.append("</Response>")
    exoml = "\n".join(exoml_parts)

    return {
        "patient_name": clean_name,
        "symptom_text": clean_symptom,
        "repeat_count": loops,
        "english": english_full,
        "kannada": kannada,
        "hindi": hindi,
        "combined_text": combined_text,
        "exoml": exoml,
    }


def make_emergency_call(
    phone_number: str,
    emergency_id: str = "demo",
    timeout_sec: int = 25,
    time_limit_sec: int = 60,
    custom_field: str = None,
    patient_name: str = "",
    symptom_text: str = "",
) -> dict:
    """
    Initiates an outbound Exotel voice call to an ordinary phone number using the configured
    Exotel App Bazaar voice flow (automated recorded emergency message + press-1 gather + hangup).
    """
    cfg = _load_exotel_env()
    required = [
        ("EXOTEL_ACCOUNT_SID", cfg["sid"]),
        ("EXOTEL_API_KEY", cfg["api_key"]),
        ("EXOTEL_API_TOKEN", cfg["api_token"]),
        ("EXOTEL_CALLER_ID", cfg["caller_id"]),
        ("EXOTEL_FLOW_URL", cfg["flow_url"]),
    ]
    missing = [name for name, val in required if not val]
    if missing:
        raise RuntimeError(f"Missing Exotel configuration in .env: {', '.join(missing)}")

    if any(m in cfg["flow_url"].upper() for m in ("YOUR_ACCOUNT_SID", "YOUR_APP_ID", "/ACCOUNT_SID/", "/APP_ID")):
        raise RuntimeError(
            "EXOTEL_FLOW_URL still contains placeholder text (YOUR_ACCOUNT_SID / YOUR_APP_ID). "
            "Replace it with your real Exotel App Bazaar flow URL."
        )

    formatted_to = format_exotel_india_phone(phone_number)
    caller_id_clean = cfg["caller_id"].replace(" ", "").replace("-", "")
    url = f"https://{cfg['host']}/v1/Accounts/{cfg['sid']}/Calls/connect.json"

    payload = {
        "From": formatted_to,
        "CallerId": caller_id_clean,
        "Url": cfg["flow_url"],
        "CallType": "trans",
        "TimeOut": str(max(10, min(60, int(timeout_sec or 25)))),
        "TimeLimit": str(max(15, min(300, int(time_limit_sec or 60)))),
        "CustomField": str(custom_field if custom_field is not None else emergency_id),
    }

    # IMPORTANT: Do NOT send `StatusCallbackEvents` with an ExoML flow URL.
    # Exotel rejects `"answered terminal"` with HTTP 400 Invalid 'StatusCallbackEvents' specified.
    use_callback = _is_real_public_callback_url(cfg["callback_url"])
    if use_callback:
        payload["StatusCallback"] = cfg["callback_url"]

    response = requests.post(
        url,
        auth=(cfg["api_key"], cfg["api_token"]),
        data=payload,
        timeout=30,
    )
    if not response.ok:
        raise RuntimeError(_extract_exotel_error(response))

    result = response.json()
    call = result.get("Call", {}) or {}

    return {
        "success": True,
        "provider": "exotel",
        "call_sid": call.get("Sid"),
        "status": (call.get("Status") or "provider_accepted").lower(),
        "to": formatted_to,
        "from": caller_id_clean,
        "custom_field": payload["CustomField"],
        "callback_enabled": use_callback,
        "status_callback_events_sent": False,
    }


def make_emergency_call_safe(
    phone_number: str,
    emergency_id: str = "demo",
    timeout_sec: int = 25,
    custom_field: str = None,
    patient_name: str = "",
    symptom_text: str = "",
) -> dict:
    """Non-raising wrapper used by background escalation workers."""
    try:
        return make_emergency_call(
            phone_number=phone_number,
            emergency_id=emergency_id,
            timeout_sec=timeout_sec,
            custom_field=custom_field,
            patient_name=patient_name,
            symptom_text=symptom_text,
        )
    except Exception as exc:
        print(f"[EXOTEL CALL FAILED -> {_redact_phone(phone_number)}]: {exc}")
        return {
            "success": False,
            "provider": "exotel",
            "call_sid": None,
            "status": "failed",
            "to": _redact_phone(phone_number),
            "error": str(exc),
        }


def fetch_exotel_call_status(call_sid: str) -> dict:
    """Polls Exotel Call Details API for a specific CallSid (helpful when testing without webhook)."""
    cfg = _load_exotel_env()
    if not (call_sid and cfg["sid"] and cfg["api_key"] and cfg["api_token"]):
        return {"success": False, "error": "Exotel credentials or CallSid missing"}

    url = f"https://{cfg['host']}/v1/Accounts/{cfg['sid']}/Calls/{call_sid}.json"
    try:
        resp = requests.get(url, auth=(cfg["api_key"], cfg["api_token"]), timeout=15)
        if not resp.ok:
            return {"success": False, "error": _extract_exotel_error(resp)}
        call = resp.json().get("Call", {}) or {}
        return {
            "success": True,
            "call_sid": call.get("Sid"),
            "status": (call.get("Status") or "").lower(),
            "duration": int(call.get("Duration") or 0),
            "direction": call.get("Direction"),
            "to": call.get("To"),
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}
