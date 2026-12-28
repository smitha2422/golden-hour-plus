"""
backend/calling/push_service.py
Dispatches incoming-call notifications to the active emergency contact via:
  1. Expo Push Notifications (if contact has an ExponentPushToken / Expo push token)
  2. Telegram Bot backup alert (if contact has a telegram_chat_id configured)

Note: Normal push notifications alert the device in foreground/background, but
full lock-screen VoIP ringing requires a native incoming-call integration
(e.g. CallKeep / ConnectionService / PushKit) in an Expo development build.
"""

import requests
from notify import send_telegram_alert

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"


def send_expo_push(push_token: str, title: str, body: str, data: dict) -> dict:
    token = (push_token or "").strip()
    if not token:
        return {"success": False, "error": "No push token registered for this contact"}
    if not (token.startswith("ExponentPushToken[") or token.startswith("ExpoPushToken[")):
        return {"success": False, "error": "Push token is not a valid Expo push token format"}

    payload = {
        "to": token,
        "title": title,
        "body": body,
        "sound": "default",
        "priority": "high",
        "channelId": "emergency-calls",
        "data": data or {},
    }
    try:
        resp = requests.post(
            EXPO_PUSH_URL,
            json=payload,
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            timeout=8,
        )
        if resp.status_code == 200:
            body_json = resp.json()
            item = body_json.get("data") or {}
            if isinstance(item, list):
                item = item[0] if item else {}
            if item.get("status") == "error":
                return {"success": False, "error": item.get("message", "Expo push error"), "details": item}
            return {"success": True, "provider": "expo_push", "ticket": item}
        return {"success": False, "error": f"HTTP {resp.status_code}: {resp.text[:200]}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def alert_contact_for_call(
    contact: dict,
    session_id: str,
    patient_name: str,
    symptom_text: str,
    attempt_number: int,
    total_contacts: int,
    ring_timeout_sec: int,
    call_mode: str = "audio",
) -> dict:
    """Notifies the single contact whose turn it is to answer."""
    title = f"🚨 Emergency {call_mode.upper()} Call — {patient_name}"
    body = (
        f"SOS Call ({attempt_number}/{total_contacts}): {symptom_text or 'Medical Emergency'}. "
        f"Open Golden Hour+ within {ring_timeout_sec}s to answer."
    )
    data = {
        "type": "INCOMING_EMERGENCY_CALL",
        "session_id": session_id,
        "patient_name": patient_name,
        "symptom_text": symptom_text,
        "contact_id": contact.get("id"),
        "contact_name": contact.get("name", ""),
        "attempt_number": attempt_number,
        "total_contacts": total_contacts,
        "ring_timeout_sec": ring_timeout_sec,
        "call_mode": call_mode,
    }

    push_res = send_expo_push(contact.get("push_token", ""), title, body, data)

    tg_chat_id = (contact.get("telegram_chat_id") or "").strip()
    tg_res = {"success": False, "skipped": True}
    if tg_chat_id:
        tg_msg = (
            f"📞 [GOLDEN HOUR+ SEQUENTIAL SOS CALL #{attempt_number}/{total_contacts}]\n"
            f"Patient: {patient_name}\n"
            f"Condition: {symptom_text or 'Critical Medical Emergency'}\n"
            f"Status: Ringing you now for {ring_timeout_sec}s ({call_mode.upper()} call).\n"
            f"Please open the Golden Hour+ app immediately to answer!"
        )
        tg_res = send_telegram_alert(tg_chat_id, tg_msg)

    return {"push": push_res, "telegram": tg_res}
