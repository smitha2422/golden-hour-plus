"""
backend/calling/call_manager.py
Authoritative Sequential One-by-One Emergency Call Escalation Manager.

Exact Guarantee:
  1. Calls Emergency Contact #1 (by priority_order ASC, id ASC).
  2. Waits `ring_timeout_sec` (default 25s).
  3. If Contact #1 answers -> ATOMICALLY marks session `answered` and cancels timers so
     NO timeout or second call can ever fire.
  4. If Contact #1 rejects or times out -> immediately advances to Contact #2, then #3, ...
  5. If nobody answers -> marks session `unreachable` and retains it for retry.
  6. Duplicate SOS requests while a session is already ringing/answered return the existing session.
  7. Supports switching `audio` <-> `video` inside the same active Agora call session.
"""

import json
import uuid
import datetime
import threading
from typing import Optional

from sqlalchemy import update
from sqlalchemy.orm import Session

from database import SessionLocal
from models import EmergencyCallSession, EmergencyContact, UserProfile
from exotel_service import make_emergency_call_safe, get_exotel_status
from notify import place_twilio_voice_call, get_twilio_call_status
from .agora_service import build_channel_name, generate_call_credentials
from .push_service import alert_contact_for_call

DEFAULT_RING_TIMEOUT_SEC = 25


class EmergencyCallManager:
    def __init__(self):
        self._lock = threading.Lock()
        self._timers: dict[str, threading.Timer] = {}

    def _cancel_timer(self, session_id: str):
        timer = self._timers.pop(session_id, None)
        if timer is not None:
            try:
                timer.cancel()
            except Exception:
                pass

    def _schedule_timeout(self, session_id: str, expected_index: int, timeout_sec: int):
        self._cancel_timer(session_id)
        t = threading.Timer(
            max(1, int(timeout_sec)),
            self._handle_timeout,
            args=(session_id, expected_index),
        )
        t.daemon = True
        self._timers[session_id] = t
        t.start()

    @staticmethod
    def _load_contacts_ordered(db: Session, patient_id: int) -> list[dict]:
        rows = (
            db.query(EmergencyContact)
            .filter(EmergencyContact.user_id == patient_id)
            .order_by(EmergencyContact.priority_order.asc(), EmergencyContact.id.asc())
            .all()
        )
        result = []
        for idx, c in enumerate(rows):
            result.append({
                "id": c.id,
                "name": c.name or f"Contact #{idx + 1}",
                "phone_number": c.phone_number or "",
                "relationship": c.relationship or "",
                "telegram_chat_id": getattr(c, "telegram_chat_id", "") or "",
                "app_user_id": getattr(c, "app_user_id", None),
                "push_token": getattr(c, "push_token", "") or "",
                "priority_order": getattr(c, "priority_order", None) or (idx + 1),
                "is_app_registered": bool(getattr(c, "is_app_registered", 0)),
            })
        return result

    @staticmethod
    def _parse_json(raw: str, default):
        try:
            val = json.loads(raw or "")
            return val if val is not None else default
        except Exception:
            return default

    def serialize_session(self, s: EmergencyCallSession) -> dict:
        contacts = self._parse_json(s.contact_order_json, [])
        attempts = self._parse_json(s.attempts_log_json, [])
        now = datetime.datetime.utcnow()
        remaining = 0
        if s.status in ("ringing", "queued", "awaiting_ack") and s.attempt_started_at:
            elapsed = (now - s.attempt_started_at).total_seconds()
            remaining = max(0, int(round((s.ring_timeout_sec or DEFAULT_RING_TIMEOUT_SEC) - elapsed)))

        latest_attempt = attempts[-1] if attempts else {}
        exotel_cfg = get_exotel_status()
        twilio_cfg = get_twilio_call_status()
        provider = latest_attempt.get("provider") or (
            "exotel" if exotel_cfg.get("configured") else ("twilio" if twilio_cfg.get("configured") else "agora")
        )
        is_confirmed = bool(latest_attempt.get("provider_confirmed")) or s.status in ("answered", "acknowledged")
        provider_status = latest_attempt.get("exotel_status") or latest_attempt.get("status") or s.status

        return {
            "session_id": s.session_id,
            "patient_id": s.patient_id,
            "patient_name": s.patient_name,
            "symptom_text": s.symptom_text,
            "dispatch_id": s.dispatch_id,
            "channel_name": s.channel_name,
            "call_mode": s.call_mode or "audio",
            "provider": provider,
            "provider_confirmed": is_confirmed,
            "provider_status": provider_status,
            "exotel_configured": bool(exotel_cfg.get("configured")),
            "exotel_missing_keys": exotel_cfg.get("missing_keys", []),
            "twilio_configured": bool(twilio_cfg.get("configured")),
            "status": s.status,
            "acknowledged": s.status == "acknowledged" or bool(latest_attempt.get("acknowledged")),
            "ring_timeout_sec": s.ring_timeout_sec or DEFAULT_RING_TIMEOUT_SEC,
            "seconds_remaining": remaining,
            "current_contact_index": s.current_contact_index or 0,
            "attempt_number": (s.current_contact_index or 0) + 1 if contacts else 0,
            "total_contacts": len(contacts),
            "current_contact": (
                {
                    "id": s.current_contact_id,
                    "name": s.current_contact_name,
                    "phone_number": s.current_contact_phone,
                    "app_user_id": s.current_contact_app_user_id,
                }
                if s.current_contact_id or s.current_contact_name
                else None
            ),
            "answered_contact": (
                {
                    "id": s.answered_contact_id,
                    "name": s.answered_contact_name,
                }
                if s.status in ("answered", "acknowledged", "ended") and (s.answered_contact_id or s.answered_contact_name)
                else None
            ),
            "contacts_queue": [
                {
                    "id": c.get("id"),
                    "name": c.get("name"),
                    "phone_number": c.get("phone_number"),
                    "priority_order": c.get("priority_order"),
                    "is_app_registered": c.get("is_app_registered", False),
                    "has_push_token": bool(c.get("push_token")),
                    "has_telegram": bool(c.get("telegram_chat_id")),
                }
                for c in contacts
            ],
            "attempts_log": attempts,
            "created_at": s.created_at.isoformat() if s.created_at else None,
            "attempt_started_at": s.attempt_started_at.isoformat() if s.attempt_started_at else None,
            "answered_at": s.answered_at.isoformat() if s.answered_at else None,
            "ended_at": s.ended_at.isoformat() if s.ended_at else None,
            "can_retry": s.status in ("unreachable", "ended", "cancelled", "dispatch_failed"),
        }

    def _notify_async(self, contact: dict, session_data: dict):
        def _worker():
            session_id = session_data["session_id"]
            attempt_index = int(session_data.get("current_contact_index") or 0)
            phone = (contact.get("phone_number") or "").strip()
            requested_provider = (session_data.get("provider") or "auto").lower()
            exotel_cfg = get_exotel_status()
            twilio_cfg = get_twilio_call_status()

            # 1. Place a REAL phone call to the registered mobile number!
            #    Priority: Exotel (best for India) -> Twilio (fallback if configured)
            pstn_res = {"success": False, "skipped": True, "provider": requested_provider, "status": "not_configured"}
            failure_reason = ""
            actual_provider = requested_provider

            if requested_provider != "sim":
                if not phone:
                    pstn_res = {"success": False, "provider": "none", "status": "failed", "error": "Contact has no phone number saved."}
                    failure_reason = pstn_res["error"]
                elif exotel_cfg.get("configured") and requested_provider in ("auto", "exotel"):
                    actual_provider = "exotel"
                    pstn_res = make_emergency_call_safe(
                        phone_number=phone,
                        emergency_id=session_id,
                        timeout_sec=session_data.get("ring_timeout_sec") or DEFAULT_RING_TIMEOUT_SEC,
                        custom_field=f"{session_id}:{attempt_index}",
                        patient_name=session_data.get("patient_name", ""),
                        symptom_text=session_data.get("symptom_text", ""),
                    )
                    if not pstn_res.get("success"):
                        failure_reason = pstn_res.get("error") or "Exotel call request failed."
                elif (
                    twilio_cfg.get("configured")
                    and not twilio_cfg.get("india_caller_id_blocked")
                    and requested_provider in ("auto", "twilio", "agora")
                ):
                    actual_provider = "twilio"
                    pstn_res = place_twilio_voice_call(
                        to_number=phone,
                        patient_name=session_data.get("patient_name", "Patient"),
                        symptom_text=session_data.get("symptom_text", "Critical Medical Emergency"),
                    )
                    if not pstn_res.get("success"):
                        failure_reason = pstn_res.get("error") or "Twilio call request failed."
                elif requested_provider in ("auto", "exotel"):
                    missing = ", ".join(exotel_cfg.get("missing_keys", []))
                    twilio_note = (
                        "Twilio +91 caller ID blocked for India"
                        if twilio_cfg.get("india_caller_id_blocked")
                        else "Twilio not configured"
                    )
                    pstn_res = {
                        "success": False,
                        "provider": "exotel",
                        "status": "not_configured",
                        "error": f"No PSTN caller ready (Exotel missing: {missing}; {twilio_note}). Tap SIM Call to ring {phone} directly.",
                    }
                    failure_reason = pstn_res["error"]
                elif requested_provider == "agora":
                    # Even in Agora mode, explain clearly why an ordinary phone won't ring without app/PSTN
                    if not contact.get("is_app_registered"):
                        failure_reason = (
                            f"{contact.get('name', 'Contact')} is not linked to an in-app Agora user ID. "
                            f"Use SIM Call to ring {phone} directly, or configure Exotel/Twilio in .env."
                        )

                # Persist exact provider status, CallSid & failure reason on the attempt row
                try:
                    _db = SessionLocal()
                    try:
                        with self._lock:
                            row = (
                                _db.query(EmergencyCallSession)
                                .filter_by(session_id=session_id)
                                .first()
                            )
                            if row:
                                attempts = self._parse_json(row.attempts_log_json, [])
                                for entry in reversed(attempts):
                                    if entry.get("index") == attempt_index:
                                        entry["provider"] = actual_provider
                                        entry["provider_confirmed"] = bool(pstn_res.get("success"))
                                        if pstn_res.get("call_sid"):
                                            entry["exotel_call_sid"] = pstn_res.get("call_sid")
                                        if pstn_res.get("status") and not pstn_res.get("skipped"):
                                            entry["exotel_status"] = pstn_res.get("status")
                                            entry["status"] = pstn_res.get("status")
                                        if failure_reason:
                                            entry["failure_reason"] = failure_reason
                                        break
                                row.attempts_log_json = json.dumps(attempts)
                                _db.commit()
                    finally:
                        _db.close()
                except Exception as db_err:
                    print(f"[CALL ATTEMPT LOG WARNING] {db_err}")

            # 2. Send optional Telegram backup (+ Expo Push when contact is app-registered)
            try:
                res = alert_contact_for_call(
                    contact=contact,
                    session_id=session_id,
                    patient_name=session_data["patient_name"],
                    symptom_text=session_data["symptom_text"],
                    attempt_number=session_data["attempt_number"],
                    total_contacts=session_data["total_contacts"],
                    ring_timeout_sec=session_data["ring_timeout_sec"],
                    call_mode=session_data["call_mode"],
                )
                print(
                    f"[CALL ESCALATION] Contact #{session_data['attempt_number']}/{session_data['total_contacts']} "
                    f"({contact.get('name')} / {phone}) for session {session_id} | "
                    f"provider={actual_provider} status={pstn_res.get('status')} sid={pstn_res.get('call_sid')} "
                    f"tg={res['telegram'].get('success')} push={res['push'].get('success')}"
                )
            except Exception as err:
                print(f"[CALL ESCALATION NOTIFY ERROR] {err}")

        threading.Thread(target=_worker, daemon=True).start()

    def start_session(
        self,
        db: Session,
        patient_id: int,
        symptom_text: str = "Critical Medical Emergency",
        dispatch_id: Optional[int] = None,
        ring_timeout_sec: int = DEFAULT_RING_TIMEOUT_SEC,
        call_mode: str = "audio",
        force_new: bool = False,
        provider: str = "auto",
    ) -> dict:
        with self._lock:
            # 1. Deduplicate active ringing/answered session for the same patient
            if not force_new:
                existing = (
                    db.query(EmergencyCallSession)
                    .filter(
                        EmergencyCallSession.patient_id == patient_id,
                        EmergencyCallSession.status.in_(["ringing", "answered"]),
                    )
                    .order_by(EmergencyCallSession.id.desc())
                    .first()
                )
                if existing:
                    data = self.serialize_session(existing)
                    data["duplicate"] = True
                    data["patient_credentials"] = generate_call_credentials(
                        existing.channel_name,
                        uid=int(patient_id),
                        role="publisher",
                    )
                    return data

            profile = db.query(UserProfile).filter(UserProfile.id == patient_id).first()
            patient_name = profile.name if profile else f"Patient #{patient_id}"
            contacts = self._load_contacts_ordered(db, patient_id)
            timeout_val = max(5, min(120, int(ring_timeout_sec or DEFAULT_RING_TIMEOUT_SEC)))
            mode_val = "video" if str(call_mode).lower() == "video" else "audio"

            session_id = uuid.uuid4().hex[:12]
            channel_name = build_channel_name(session_id)
            now = datetime.datetime.utcnow()

            if not contacts:
                session = EmergencyCallSession(
                    session_id=session_id,
                    patient_id=patient_id,
                    patient_name=patient_name,
                    symptom_text=symptom_text or "Critical Medical Emergency",
                    dispatch_id=dispatch_id,
                    channel_name=channel_name,
                    call_mode=mode_val,
                    status="unreachable",
                    ring_timeout_sec=timeout_val,
                    contact_order_json="[]",
                    current_contact_index=0,
                    attempts_log_json=json.dumps([
                        {
                            "event": "no_contacts",
                            "message": "No emergency contacts registered for this patient.",
                            "timestamp": now.isoformat(),
                        }
                    ]),
                    created_at=now,
                    ended_at=now,
                )
                db.add(session)
                db.commit()
                db.refresh(session)
                data = self.serialize_session(session)
                data["duplicate"] = False
                data["message"] = "No emergency contacts registered. Add contacts and retry."
                return data

            provider_val = str(provider or "auto").strip().lower()
            if provider_val not in ("auto", "exotel", "twilio", "agora", "sim"):
                provider_val = "auto"

            first = contacts[0]
            attempts_log = [
                {
                    "index": 0,
                    "contact_id": first["id"],
                    "contact_name": first["name"],
                    "phone_number": first["phone_number"],
                    "provider": provider_val,
                    "provider_confirmed": False,
                    "status": "dispatch_requested",
                    "started_at": now.isoformat(),
                }
            ]

            session = EmergencyCallSession(
                session_id=session_id,
                patient_id=patient_id,
                patient_name=patient_name,
                symptom_text=symptom_text or "Critical Medical Emergency",
                dispatch_id=dispatch_id,
                channel_name=channel_name,
                call_mode=mode_val,
                status="ringing",
                ring_timeout_sec=timeout_val,
                contact_order_json=json.dumps(contacts),
                current_contact_index=0,
                current_contact_id=first["id"],
                current_contact_name=first["name"],
                current_contact_phone=first["phone_number"],
                current_contact_app_user_id=first.get("app_user_id"),
                attempts_log_json=json.dumps(attempts_log),
                attempt_started_at=now,
                created_at=now,
            )
            db.add(session)
            db.commit()
            db.refresh(session)

            data = self.serialize_session(session)
            data["provider"] = provider_val
            data["duplicate"] = False
            data["patient_credentials"] = (
                generate_call_credentials(
                    channel_name,
                    uid=int(patient_id),
                    role="publisher",
                )
                if provider_val == "agora"
                else None
            )

            # Schedule server-authoritative timeout for Contact #1
            self._schedule_timeout(session_id, expected_index=0, timeout_sec=timeout_val)

        # Notify Contact #1 outside the lock
        self._notify_async(first, data)
        return data

    def _advance_locked(
        self,
        db: Session,
        session_id: str,
        expected_index: int,
        reason: str,
    ) -> Optional[dict]:
        """Must be called with self._lock held. Atomically advances to next contact or unreachable."""
        session = (
            db.query(EmergencyCallSession)
            .filter(EmergencyCallSession.session_id == session_id)
            .first()
        )
        if not session or session.status != "ringing" or session.current_contact_index != expected_index:
            return None

        contacts = self._parse_json(session.contact_order_json, [])
        attempts = self._parse_json(session.attempts_log_json, [])
        now = datetime.datetime.utcnow()

        # Mark the current attempt outcome (covers dispatch_requested / queued / provider_accepted / ringing)
        active_attempt_states = ("dispatch_requested", "dispatching", "queued", "initiated", "provider_accepted", "ringing", "awaiting_ack")
        prev_provider = "auto"
        for entry in reversed(attempts):
            if entry.get("index") == expected_index:
                prev_provider = entry.get("provider") or prev_provider
                if entry.get("status") in active_attempt_states:
                    entry["status"] = reason
                    entry["ended_at"] = now.isoformat()
                break

        next_index = expected_index + 1
        if next_index < len(contacts):
            nxt = contacts[next_index]
            attempts.append({
                "index": next_index,
                "contact_id": nxt["id"],
                "contact_name": nxt["name"],
                "phone_number": nxt["phone_number"],
                "provider": prev_provider,
                "provider_confirmed": False,
                "status": "dispatch_requested",
                "started_at": now.isoformat(),
            })

            res = db.execute(
                update(EmergencyCallSession)
                .where(
                    EmergencyCallSession.session_id == session_id,
                    EmergencyCallSession.status == "ringing",
                    EmergencyCallSession.current_contact_index == expected_index,
                )
                .values(
                    current_contact_index=next_index,
                    current_contact_id=nxt["id"],
                    current_contact_name=nxt["name"],
                    current_contact_phone=nxt["phone_number"],
                    current_contact_app_user_id=nxt.get("app_user_id"),
                    attempts_log_json=json.dumps(attempts),
                    attempt_started_at=now,
                )
            )
            db.commit()
            if res.rowcount != 1:
                return None

            db.expire_all()
            updated = db.query(EmergencyCallSession).filter_by(session_id=session_id).first()
            data = self.serialize_session(updated)
            self._schedule_timeout(
                session_id,
                expected_index=next_index,
                timeout_sec=updated.ring_timeout_sec or DEFAULT_RING_TIMEOUT_SEC,
            )
            return {"advanced": True, "contact": nxt, "session": data}

        # No more contacts left -> retain SOS alert as unreachable for retry
        res = db.execute(
            update(EmergencyCallSession)
            .where(
                EmergencyCallSession.session_id == session_id,
                EmergencyCallSession.status == "ringing",
                EmergencyCallSession.current_contact_index == expected_index,
            )
            .values(
                status="unreachable",
                attempts_log_json=json.dumps(attempts),
                ended_at=now,
            )
        )
        db.commit()
        if res.rowcount != 1:
            return None

        self._cancel_timer(session_id)
        db.expire_all()
        updated = db.query(EmergencyCallSession).filter_by(session_id=session_id).first()
        data = self.serialize_session(updated)
        print(f"[CALL ESCALATION] Session {session_id}: ALL contacts unreachable. Retained for retry.")
        return {"advanced": False, "contact": None, "session": data}

    def _handle_timeout(self, session_id: str, expected_index: int):
        db = SessionLocal()
        notify_info = None
        try:
            with self._lock:
                notify_info = self._advance_locked(db, session_id, expected_index, reason="timeout")
        except Exception as err:
            print(f"[CALL TIMEOUT ERROR] {err}")
        finally:
            db.close()

        if notify_info and notify_info.get("advanced") and notify_info.get("contact"):
            self._notify_async(notify_info["contact"], notify_info["session"])

    def answer_session(
        self,
        db: Session,
        session_id: str,
        contact_id: Optional[int] = None,
        user_id: Optional[int] = None,
    ) -> dict:
        with self._lock:
            session = (
                db.query(EmergencyCallSession)
                .filter(EmergencyCallSession.session_id == session_id)
                .first()
            )
            if not session:
                return {"success": False, "status_code": 404, "error": "Call session not found"}

            if session.status != "ringing":
                return {
                    "success": False,
                    "status_code": 409,
                    "error": f"Call session is already '{session.status}' and cannot be answered.",
                    "session": self.serialize_session(session),
                }

            now = datetime.datetime.utcnow()
            attempts = self._parse_json(session.attempts_log_json, [])
            cur_idx = session.current_contact_index or 0
            ans_id = contact_id or session.current_contact_id
            ans_name = session.current_contact_name or "Emergency Contact"

            # Resolve exact contact name if contact_id provided
            if contact_id:
                for c in self._parse_json(session.contact_order_json, []):
                    if c.get("id") == contact_id:
                        ans_name = c.get("name", ans_name)
                        break

            for entry in reversed(attempts):
                if entry.get("index") == cur_idx and entry.get("status") == "ringing":
                    entry["status"] = "answered"
                    entry["ended_at"] = now.isoformat()
                    break

            # ATOMIC transition ringing -> answered so timeout cannot trigger a second call!
            res = db.execute(
                update(EmergencyCallSession)
                .where(
                    EmergencyCallSession.session_id == session_id,
                    EmergencyCallSession.status == "ringing",
                )
                .values(
                    status="answered",
                    answered_contact_id=ans_id,
                    answered_contact_name=ans_name,
                    answered_at=now,
                    attempts_log_json=json.dumps(attempts),
                )
            )
            db.commit()
            if res.rowcount != 1:
                db.expire_all()
                latest = db.query(EmergencyCallSession).filter_by(session_id=session_id).first()
                return {
                    "success": False,
                    "status_code": 409,
                    "error": "Call was already handled by another event.",
                    "session": self.serialize_session(latest) if latest else None,
                }

            # Cancel timeout immediately!
            self._cancel_timer(session_id)
            db.expire_all()
            updated = db.query(EmergencyCallSession).filter_by(session_id=session_id).first()
            callee_uid = int(user_id or (100000 + int(ans_id or 1)))
            creds = generate_call_credentials(updated.channel_name, uid=callee_uid, role="publisher")
            print(f"[CALL ANSWERED] Session {session_id} answered by {ans_name}. Escalation stopped.")
            return {
                "success": True,
                "session": self.serialize_session(updated),
                "agora": creds,
            }

    def reject_session(
        self,
        db: Session,
        session_id: str,
        contact_id: Optional[int] = None,
        reason: str = "rejected",
    ) -> dict:
        notify_info = None
        with self._lock:
            session = (
                db.query(EmergencyCallSession)
                .filter(EmergencyCallSession.session_id == session_id)
                .first()
            )
            if not session:
                return {"success": False, "status_code": 404, "error": "Call session not found"}
            if session.status != "ringing":
                return {
                    "success": False,
                    "status_code": 409,
                    "error": f"Call session is already '{session.status}'.",
                    "session": self.serialize_session(session),
                }
            if contact_id is not None and session.current_contact_id is not None and contact_id != session.current_contact_id:
                return {
                    "success": False,
                    "status_code": 409,
                    "error": "This contact is not the currently ringing contact.",
                    "session": self.serialize_session(session),
                }

            notify_info = self._advance_locked(
                db,
                session_id,
                expected_index=session.current_contact_index or 0,
                reason=reason or "rejected",
            )
            if not notify_info:
                db.expire_all()
                latest = db.query(EmergencyCallSession).filter_by(session_id=session_id).first()
                return {
                    "success": False,
                    "status_code": 409,
                    "error": "Call state changed concurrently.",
                    "session": self.serialize_session(latest) if latest else None,
                }

        if notify_info.get("advanced") and notify_info.get("contact"):
            self._notify_async(notify_info["contact"], notify_info["session"])

        return {"success": True, "advanced": notify_info["advanced"], "session": notify_info["session"]}

    def end_or_cancel(self, db: Session, session_id: str, target_status: str = "ended") -> dict:
        status_val = target_status if target_status in ("ended", "cancelled") else "ended"
        with self._lock:
            session = (
                db.query(EmergencyCallSession)
                .filter(EmergencyCallSession.session_id == session_id)
                .first()
            )
            if not session:
                return {"success": False, "status_code": 404, "error": "Call session not found"}
            self._cancel_timer(session_id)
            if session.status in ("ringing", "answered"):
                session.status = status_val
                session.ended_at = datetime.datetime.utcnow()
                db.commit()
                db.refresh(session)
            return {"success": True, "session": self.serialize_session(session)}

    def retry_session(self, db: Session, session_id: str) -> dict:
        session = db.query(EmergencyCallSession).filter_by(session_id=session_id).first()
        if not session:
            return {"success": False, "status_code": 404, "error": "Call session not found"}
        new_session = self.start_session(
            db=db,
            patient_id=session.patient_id,
            symptom_text=session.symptom_text,
            dispatch_id=session.dispatch_id,
            ring_timeout_sec=session.ring_timeout_sec or DEFAULT_RING_TIMEOUT_SEC,
            call_mode=session.call_mode or "audio",
            force_new=True,
            provider="auto",
        )
        return {"success": True, "session": new_session}

    def set_call_mode(self, db: Session, session_id: str, call_mode: str) -> dict:
        mode = "video" if str(call_mode).lower() == "video" else "audio"
        with self._lock:
            session = db.query(EmergencyCallSession).filter_by(session_id=session_id).first()
            if not session:
                return {"success": False, "status_code": 404, "error": "Call session not found"}
            session.call_mode = mode
            db.commit()
            db.refresh(session)
            return {"success": True, "session": self.serialize_session(session)}

    def get_session(self, db: Session, session_id: str) -> Optional[dict]:
        session = db.query(EmergencyCallSession).filter_by(session_id=session_id).first()
        return self.serialize_session(session) if session else None

    def acknowledge_session(
        self,
        db: Session,
        session_id: str,
        contact_id: Optional[int] = None,
        digits: str = "1",
    ) -> dict:
        """
        Records active press-1 acknowledgement from the emergency contact so voicemail
        does not falsely stop escalation. Atomically stops escalation immediately.
        """
        if str(digits or "1").strip() != "1":
            return {"success": False, "status_code": 200, "action": "ignored_digit", "digits": str(digits)}

        with self._lock:
            session = db.query(EmergencyCallSession).filter_by(session_id=session_id).first()
            if not session:
                return {"success": False, "status_code": 404, "error": "Call session not found"}
            if session.status == "acknowledged":
                return {"success": True, "action": "already_acknowledged", "session": self.serialize_session(session)}
            if session.status in ("cancelled", "ended", "unreachable"):
                return {
                    "success": False,
                    "status_code": 409,
                    "error": f"Call session is already '{session.status}'.",
                    "session": self.serialize_session(session),
                }

            now = datetime.datetime.utcnow()
            attempts = self._parse_json(session.attempts_log_json, [])
            cur_idx = session.current_contact_index or 0
            ans_id = contact_id or session.current_contact_id
            ans_name = session.current_contact_name or "Emergency Contact"
            for entry in reversed(attempts):
                if entry.get("index") == cur_idx:
                    entry["status"] = "acknowledged"
                    entry["acknowledged"] = True
                    entry["acknowledged_digit"] = str(digits or "1")
                    entry["ended_at"] = now.isoformat()
                    break

            db.execute(
                update(EmergencyCallSession)
                .where(
                    EmergencyCallSession.session_id == session_id,
                    EmergencyCallSession.status.in_(["ringing", "queued", "awaiting_ack", "answered"]),
                )
                .values(
                    status="acknowledged",
                    answered_contact_id=ans_id,
                    answered_contact_name=ans_name,
                    answered_at=session.answered_at or now,
                    attempts_log_json=json.dumps(attempts),
                )
            )
            db.commit()
            self._cancel_timer(session_id)
            db.expire_all()
            updated = db.query(EmergencyCallSession).filter_by(session_id=session_id).first()
            print(f"[CALL ACKNOWLEDGED (Press-1)] Session {session_id} acknowledged by {ans_name}. Escalation stopped.")
            return {"success": True, "action": "acknowledged_stopped_escalation", "session": self.serialize_session(updated)}

    def handle_exotel_callback(self, db: Session, callback_data: dict) -> dict:
        """
        Processes Exotel status webhook callbacks atomically.
        IMPORTANT:
          - Never treats `queued`, `ringing`, or `in-progress` as proof someone answered.
          - On `answered` (or `completed` with positive answered duration): stops escalation.
          - On `no-answer`, `busy`, `failed`, `canceled` (or `completed` with 0s duration):
            advances sequentially to the next contact, or marks session `unreachable`.
        """
        raw_status = str(
            callback_data.get("Status")
            or callback_data.get("CallStatus")
            or callback_data.get("EventType")
            or ""
        ).strip().lower()
        call_sid = str(callback_data.get("CallSid") or callback_data.get("Sid") or "").strip()
        custom_field = str(callback_data.get("CustomField") or "").strip()

        def _parse_int(val):
            try:
                return int(float(val))
            except Exception:
                return 0

        duration = max(
            _parse_int(callback_data.get("Duration")),
            _parse_int(callback_data.get("DialCallDuration")),
            _parse_int(callback_data.get("ConversationDuration")),
        )

        session_id = custom_field.split(":", 1)[0].strip() if custom_field else ""
        expected_index = None
        if ":" in custom_field:
            try:
                expected_index = int(custom_field.split(":", 1)[1].strip())
            except Exception:
                expected_index = None

        if not session_id:
            return {"received": True, "matched": False, "reason": "No session CustomField provided"}

        # Ignore non-terminal intermediate states unless explicitly `answered`
        if raw_status in ("queued", "ringing", "in-progress", "initiated", ""):
            return {"received": True, "matched": True, "session_id": session_id, "action": "ignored_intermediate", "status": raw_status}

        is_answered = (raw_status == "answered") or (raw_status == "completed" and duration > 0)
        is_failed_attempt = raw_status in ("no-answer", "busy", "failed", "canceled", "cancelled") or (
            raw_status == "completed" and duration == 0
        )

        notify_info = None
        with self._lock:
            session = db.query(EmergencyCallSession).filter_by(session_id=session_id).first()
            if not session:
                return {"received": True, "matched": False, "session_id": session_id, "reason": "Session not found"}

            # Record latest Exotel webhook state on the matching attempt
            attempts = self._parse_json(session.attempts_log_json, [])
            target_idx = expected_index if expected_index is not None else (session.current_contact_index or 0)
            for entry in reversed(attempts):
                if entry.get("index") == target_idx or (call_sid and entry.get("exotel_call_sid") == call_sid):
                    entry["exotel_status"] = raw_status
                    entry["exotel_duration_sec"] = duration
                    if call_sid:
                        entry["exotel_call_sid"] = call_sid
                    break
            session.attempts_log_json = json.dumps(attempts)
            db.commit()

            if is_answered:
                if session.status == "ringing":
                    now = datetime.datetime.utcnow()
                    res = db.execute(
                        update(EmergencyCallSession)
                        .where(
                            EmergencyCallSession.session_id == session_id,
                            EmergencyCallSession.status == "ringing",
                        )
                        .values(
                            status="answered",
                            answered_contact_id=session.current_contact_id,
                            answered_contact_name=session.current_contact_name,
                            answered_at=now,
                        )
                    )
                    db.commit()
                    if res.rowcount == 1:
                        self._cancel_timer(session_id)
                        print(f"[EXOTEL ANSWERED] Session {session_id} answered by {session.current_contact_name}. Escalation stopped.")
                        return {"received": True, "matched": True, "session_id": session_id, "action": "answered_stopped_escalation"}
                return {"received": True, "matched": True, "session_id": session_id, "action": "already_handled", "current_status": session.status}

            if is_failed_attempt:
                if session.status == "ringing" and (expected_index is None or session.current_contact_index == expected_index):
                    notify_info = self._advance_locked(
                        db,
                        session_id,
                        expected_index=session.current_contact_index or 0,
                        reason=raw_status or "no-answer",
                    )
                else:
                    return {"received": True, "matched": True, "session_id": session_id, "action": "stale_callback_ignored", "current_status": session.status}

        if notify_info and notify_info.get("advanced") and notify_info.get("contact"):
            self._notify_async(notify_info["contact"], notify_info["session"])
            return {
                "received": True,
                "matched": True,
                "session_id": session_id,
                "action": "escalated_next_contact",
                "next_contact": notify_info["contact"].get("name"),
            }
        if notify_info:
            return {"received": True, "matched": True, "session_id": session_id, "action": "marked_unreachable"}

        return {"received": True, "matched": True, "session_id": session_id, "action": "recorded", "status": raw_status}

    def get_call_history(
        self,
        db: Session,
        patient_id: Optional[int] = None,
        limit: int = 25,
    ) -> list[dict]:
        query = db.query(EmergencyCallSession)
        if patient_id is not None:
            query = query.filter(EmergencyCallSession.patient_id == patient_id)
        rows = query.order_by(EmergencyCallSession.id.desc()).limit(max(1, min(100, int(limit)))).all()
        return [self.serialize_session(s) for s in rows]

    def get_incoming_calls(
        self,
        db: Session,
        user_id: Optional[int] = None,
        contact_id: Optional[int] = None,
    ) -> list[dict]:
        rows = (
            db.query(EmergencyCallSession)
            .filter(EmergencyCallSession.status == "ringing")
            .order_by(EmergencyCallSession.id.desc())
            .all()
        )
        matches = []
        for s in rows:
            if contact_id is not None and s.current_contact_id == contact_id:
                matches.append(self.serialize_session(s))
            elif user_id is not None and s.current_contact_app_user_id == user_id:
                matches.append(self.serialize_session(s))
        return matches


call_manager = EmergencyCallManager()
