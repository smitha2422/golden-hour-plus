"""
backend/calling/call_tokens.py
Short-lived Agora RTC token generator.
Keeps AGORA_APP_CERTIFICATE strictly server-side (never returned to clients).

Resolution order:
  1. Official AccessToken2 (`RtcTokenBuilder2.py` placed in backend/calling/ or on sys.path)
  2. PyPI `agora-token-builder` (`RtcTokenBuilder`, AccessToken v1)
  3. Fallback `AGORA_TEMP_TOKEN` from backend/.env (for local development testing)
"""

import importlib
import importlib.util
import os
import time
from dotenv import load_dotenv

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(BACKEND_DIR)
BACKEND_ENV_PATH = os.path.join(BACKEND_DIR, ".env")
ROOT_ENV_PATH = os.path.join(ROOT_DIR, ".env")


def _load_agora_env():
    # Load both root .env and backend/.env so Agora works regardless of which file stores the keys.
    if os.path.exists(ROOT_ENV_PATH):
        load_dotenv(ROOT_ENV_PATH, override=False)
    if os.path.exists(BACKEND_ENV_PATH):
        load_dotenv(BACKEND_ENV_PATH, override=False)
    app_id = (os.getenv("AGORA_APP_ID") or "").strip()
    app_certificate = (os.getenv("AGORA_APP_CERTIFICATE") or "").strip()
    temp_token = (os.getenv("AGORA_TEMP_TOKEN") or "").strip()
    return app_id, app_certificate, temp_token


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def _load_optional_rtc_builder(module_name: str):
    if not _has_module(module_name):
        return None
    try:
        mod = importlib.import_module(module_name)
        return getattr(mod, "RtcTokenBuilder", None)
    except Exception:
        return None


def get_token_builder_info() -> dict:
    """Reports which token backend is active without exposing any secret values."""
    app_id, app_certificate, temp_token = _load_agora_env()
    builder_mode = "unconfigured"

    if _has_module("calling.RtcTokenBuilder2"):
        builder_mode = "access_token_2_local"
    elif _has_module("RtcTokenBuilder2"):
        builder_mode = "access_token_2"
    elif _has_module("agora_token_builder"):
        builder_mode = "agora_token_builder_v1"
    elif temp_token:
        builder_mode = "temp_token_fallback"

    return {
        "app_id_configured": bool(app_id),
        "certificate_configured": bool(app_certificate),
        "temp_token_configured": bool(temp_token),
        "token_builder": builder_mode,
        "ready": bool(app_id and (app_certificate or temp_token)),
    }


def generate_rtc_token(
    channel_name: str,
    uid: int,
    role: str = "publisher",
    ttl_sec: int = 3600,
) -> dict:
    """
    Generates a short-lived Agora RTC token for joining `channel_name` as `uid`.
    Never returns AGORA_APP_CERTIFICATE.
    """
    app_id, app_certificate, temp_token = _load_agora_env()
    if not app_id:
        return {
            "success": False,
            "error": "AGORA_APP_ID is not configured in backend/.env",
            "app_id": "",
            "token": "",
            "channel_name": channel_name,
            "uid": int(uid),
            "expires_in": 0,
            "token_source": "missing",
        }

    role_int = 1 if role == "publisher" else 2
    uid_int = max(1, int(uid) & 0xFFFFFFFF)
    expires_at = int(time.time()) + int(ttl_sec)

    # 1. Official Agora AccessToken2 module if copied into backend/calling/ or installed
    for module_name in ("calling.RtcTokenBuilder2", "RtcTokenBuilder2"):
        builder = _load_optional_rtc_builder(module_name)
        if builder is not None and app_certificate:
            try:
                token = builder.build_token_with_uid(
                    app_id,
                    app_certificate,
                    channel_name,
                    uid_int,
                    role_int,
                    int(ttl_sec),
                    int(ttl_sec),
                )
                return {
                    "success": True,
                    "app_id": app_id,
                    "token": token,
                    "channel_name": channel_name,
                    "uid": uid_int,
                    "role": role,
                    "expires_in": int(ttl_sec),
                    "expires_at": expires_at,
                    "token_source": "access_token_2",
                }
            except Exception:
                continue

    # 2. PyPI `agora-token-builder` (AccessToken v1)
    if app_certificate:
        builder_v1 = _load_optional_rtc_builder("agora_token_builder")
        if builder_v1 is not None:
            try:
                token = builder_v1.buildTokenWithUid(
                    app_id,
                    app_certificate,
                    channel_name,
                    uid_int,
                    role_int,
                    expires_at,
                )
                return {
                    "success": True,
                    "app_id": app_id,
                    "token": token,
                    "channel_name": channel_name,
                    "uid": uid_int,
                    "role": role,
                    "expires_in": int(ttl_sec),
                    "expires_at": expires_at,
                    "token_source": "agora_token_builder_v1",
                }
            except Exception:
                pass

    # 3. Development fallback using AGORA_TEMP_TOKEN (only works for the temp channel it was minted for)
    if temp_token:
        return {
            "success": True,
            "app_id": app_id,
            "token": temp_token,
            "channel_name": channel_name,
            "uid": uid_int,
            "role": role,
            "expires_in": int(ttl_sec),
            "expires_at": expires_at,
            "token_source": "temp_token_fallback",
            "warning": (
                "Using AGORA_TEMP_TOKEN fallback. For production dynamic channels, "
                "install `agora-token-builder` or copy Agora's official `RtcTokenBuilder2.py` "
                "and `AccessToken2.py` into `backend/calling/`."
            ),
        }

    return {
        "success": False,
        "error": (
            "No Agora token builder available. Install `agora-token-builder` "
            "or place Agora's official `RtcTokenBuilder2.py` + `AccessToken2.py` in `backend/calling/`."
        ),
        "app_id": app_id,
        "token": "",
        "channel_name": channel_name,
        "uid": uid_int,
        "expires_in": 0,
        "token_source": "unavailable",
    }
