"""
backend/calling/agora_service.py
High-level Agora RTC helpers for Golden Hour+ emergency calls.
Never exposes AGORA_APP_CERTIFICATE outside the backend.
"""

import re
from .call_tokens import generate_rtc_token, get_token_builder_info


def build_channel_name(session_id: str) -> str:
    """Builds a deterministic, Agora-safe RTC channel name (<=64 chars)."""
    clean = re.sub(r"[^a-zA-Z0-9_]", "", str(session_id or "sos"))
    return f"gh_sos_{clean}"[:60]


def get_agora_config_status() -> dict:
    info = get_token_builder_info()
    return {
        "provider": "agora_rtc",
        "ready": info["ready"],
        "app_id_configured": info["app_id_configured"],
        "certificate_configured": info["certificate_configured"],
        "temp_token_configured": info["temp_token_configured"],
        "token_builder": info["token_builder"],
        "note": (
            "Agora RTC supports in-app audio and video calls between registered Golden Hour+ users. "
            "It cannot ring ordinary PSTN phone numbers without a separate telephony/SIP gateway."
        ),
    }


def generate_call_credentials(
    channel_name: str,
    uid: int,
    role: str = "publisher",
    ttl_sec: int = 3600,
) -> dict:
    return generate_rtc_token(channel_name=channel_name, uid=uid, role=role, ttl_sec=ttl_sec)
