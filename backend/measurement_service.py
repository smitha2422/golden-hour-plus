"""
backend/measurement_service.py
Dedicated 60-Second Heart Rate Measurement Session Controller.

Manages:
  - Session lifecycle: IDLE -> WAITING_FOR_STABLE_SIGNAL -> MEASURING -> COMPLETED
  - Live 60-second countdown (00:60 -> 00:00)
  - Individual systolic beat accumulation and timestamp logging
  - Average BPM calculation: (valid_beats / duration_seconds) * 60
  - Signal completeness & quality validation
  - Clinical screening interpretation (Typical / Elevated / High / Low / Critical)
  - Database persistence into HeartRateSession table
"""

import time
import datetime
from typing import Optional, Dict, Any, List


def classify_session_bpm(avg_bpm: int, age_years: Optional[float] = None) -> Dict[str, Any]:
    """Age-adjusted heart rate screening categories using backend/heart_rate_rules.py."""
    try:
        from heart_rate_rules import classify_for_session
        return classify_for_session(avg_bpm, age_years=age_years)
    except Exception:
        pass

    if avg_bpm < 40:
        return {
            "category": "High Risk / Dangerous (Severe Bradycardia)",
            "tier": "CRITICAL",
            "clinical_note": "Significant bradycardia observed (<40 BPM). If accompanied by dizziness, fainting, or fatigue, seek immediate clinical evaluation.",
            "color": "#dc2626",
        }
    elif avg_bpm < 60:
        return {
            "category": "Low (Bradycardia)",
            "tier": "MODERATE",
            "clinical_note": "Resting pulse is below typical adult range (40-59 BPM). Often common in endurance athletes; monitor resting rhythm.",
            "color": "#f59e0b",
        }
    elif avg_bpm < 90:
        return {
            "category": "Normal",
            "tier": "NORMAL",
            "clinical_note": "Healthy resting cardiac rhythm (60-89 BPM). Normal cardiovascular workload.",
            "color": "#10b981",
        }
    elif avg_bpm <= 100:
        return {
            "category": "Borderline / Elevated (Normal Upper End)",
            "tier": "BORDERLINE",
            "clinical_note": "Still within normal clinical range (90-100 BPM); may reflect stress, dehydration, caffeine, or poor sleep.",
            "color": "#eab308",
        }
    elif avg_bpm <= 120:
        return {
            "category": "High (Tachycardia)",
            "tier": "MODERATE",
            "clinical_note": "Elevated resting pulse (101-120 BPM). Sit calmly, relax breathing, avoid stimulants, and recheck in 5 minutes.",
            "color": "#f59e0b",
        }
    elif avg_bpm <= 140:
        return {
            "category": "High Risk / Dangerous (Resting)",
            "tier": "HIGH",
            "clinical_note": "High resting heart rate (121-140 BPM). Without exercise, prompt medical evaluation is recommended.",
            "color": "#ea580c",
        }
    else:
        return {
            "category": "High Risk / Dangerous (Severe Tachycardia)",
            "tier": "CRITICAL",
            "clinical_note": "Acute resting tachycardia (>140 BPM). Seek prompt medical attention.",
            "color": "#dc2626",
        }


class ActiveMeasurementSession:
    def __init__(self, patient_id: int = 1, target_duration: int = 60, age_years: Optional[float] = None):
        self.patient_id = patient_id
        self.target_duration = target_duration
        self.age_years = age_years
        self.state = "WAITING_FOR_STABLE_SIGNAL"  # WAITING_FOR_STABLE_SIGNAL, MEASURING, COMPLETED, ABORTED
        self.created_at = time.time()
        self.start_time = 0.0
        self.completed_at = 0.0

        self.beat_timestamps: List[float] = []
        self.bpm_samples: List[int] = []
        self.total_frames = 0
        self.valid_frames = 0
        self.contact_lost_since = 0.0

        self.final_report: Optional[Dict[str, Any]] = None

    def update(self, now: float, is_contact: bool, is_valid: bool, is_beat: bool, current_bpm: int):
        self.total_frames += 1

        # Check contact loss (allow generous 5.0s grace window before discarding)
        if not is_contact and self.state == "MEASURING":
            if self.contact_lost_since == 0.0:
                self.contact_lost_since = now
            elif (now - self.contact_lost_since) > 5.0:
                # Discard a minute window if contact is lost for >5s
                self.state = "ABORTED"
                self.final_report = {
                    "patient_id": self.patient_id,
                    "target_duration_sec": self.target_duration,
                    "actual_duration_sec": round(now - (self.start_time or self.created_at), 1),
                    "total_valid_beats": len(self.beat_timestamps),
                    "avg_bpm": 0,
                    "is_valid": False,
                    "signal_quality": "Interrupted / Contact Lost",
                    "interpretation": "Measurement Aborted",
                    "clinical_note": "Finger contact was lost for over 5 seconds. Place finger steadily for an automatic 60-second measurement.",
                    "completed_at": datetime.datetime.utcnow().isoformat(),
                }
                return
        else:
            self.contact_lost_since = 0.0

        # State 1: WAITING_FOR_STABLE_SIGNAL
        if self.state == "WAITING_FOR_STABLE_SIGNAL":
            if is_contact and 35 <= current_bpm <= 190:
                self.state = "MEASURING"
                self.start_time = now
                if is_beat:
                    self.beat_timestamps.append(now)
                self.bpm_samples.append(current_bpm)
            return

        # State 2: MEASURING
        if self.state == "MEASURING":
            elapsed = now - self.start_time
            valid_bpm = 35 <= current_bpm <= 190
            if is_valid or valid_bpm:
                self.valid_frames += 1

            # 330ms refractory guard prevents double-counting the same heartbeat
            # (e.g., if Arduino and Python both emit is_beat slightly offset).
            if is_beat and (not self.beat_timestamps or (now - self.beat_timestamps[-1]) >= 0.33):
                self.beat_timestamps.append(now)

            if valid_bpm:
                self.bpm_samples.append(current_bpm)

            # Check if 60 seconds have elapsed
            if elapsed >= self.target_duration:
                self._finish_session(now)

    def _finish_session(self, now: float):
        self.state = "COMPLETED"
        self.completed_at = now
        actual_duration = max(1.0, round(now - self.start_time, 2))
        total_beats = len(self.beat_timestamps)

        # Robust sample summary (trimmed mean when >= 5 samples so one spike can't skew result)
        sample_bpm = 0
        if self.bpm_samples:
            sorted_samples = sorted(self.bpm_samples)
            if len(sorted_samples) >= 5:
                trim = max(1, int(len(sorted_samples) * 0.1))
                core = sorted_samples[trim:-trim] or sorted_samples
            else:
                core = sorted_samples
            sample_bpm = int(round(sum(core) / len(core)))

        # Cross-check beat-count BPM against validated sample BPM to prevent
        # missed/double-counted serial packets from crossing the physiological range.
        beat_rate_bpm = 0
        if actual_duration > 0 and total_beats > 0:
            beat_rate_bpm = int(round((float(total_beats) / actual_duration) * 60.0))

        if sample_bpm > 0 and beat_rate_bpm > 0:
            if abs(beat_rate_bpm - sample_bpm) <= 20 and 35 <= beat_rate_bpm <= 190:
                avg_bpm = beat_rate_bpm
            else:
                avg_bpm = sample_bpm
        elif sample_bpm > 0:
            avg_bpm = sample_bpm
        else:
            avg_bpm = beat_rate_bpm if (35 <= beat_rate_bpm <= 190) else 0

        if self.bpm_samples:
            min_bpm = min(self.bpm_samples)
            max_bpm = max(self.bpm_samples)
        else:
            min_bpm = avg_bpm
            max_bpm = avg_bpm

        validity_ratio = (float(self.valid_frames) / float(self.total_frames)) if self.total_frames > 0 else 0.0
        if validity_ratio >= 0.85:
            quality_str = "Strong"
        elif validity_ratio >= 0.70:
            quality_str = "Good"
        elif validity_ratio >= 0.50:
            quality_str = "Fair"
        else:
            quality_str = "Poor / Incomplete"

        # Validity check: must have captured at least 20 beats for a 60s window (min 35 BPM)
        is_clinically_valid = (total_beats >= 20 and avg_bpm >= 35)

        classification = classify_session_bpm(avg_bpm if is_clinically_valid else 0, age_years=self.age_years)

        self.final_report = {
            "patient_id": self.patient_id,
            "target_duration_sec": self.target_duration,
            "actual_duration_sec": actual_duration,
            "total_valid_beats": total_beats,
            "avg_bpm": avg_bpm if is_clinically_valid else 0,
            "min_bpm": min_bpm if is_clinically_valid else 0,
            "max_bpm": max_bpm if is_clinically_valid else 0,
            "signal_quality": quality_str,
            "validity_ratio": round(validity_ratio, 2),
            "is_valid": is_clinically_valid,
            "interpretation": classification["category"] if is_clinically_valid else "Incomplete / Low Confidence",
            "tier": classification["tier"] if is_clinically_valid else "NONE",
            "clinical_note": classification["clinical_note"] if is_clinically_valid else "Insufficient valid beats collected. Keep finger still and ensure gentle contact before retrying.",
            "color": classification["color"] if is_clinically_valid else "#64748b",
            "age_group": classification.get("age_group"),
            "normal_min_bpm": classification.get("normal_min_bpm"),
            "normal_max_bpm": classification.get("normal_max_bpm"),
            "exercise_zones": classification.get("exercise_zones"),
            "completed_at": datetime.datetime.utcnow().isoformat(),
        }


class MeasurementManager:
    """Singleton Manager for Active 60-Second Heart Rate Measurement Sessions."""
    def __init__(self):
        self._active_sessions: Dict[int, ActiveMeasurementSession] = {}
        self._latest_reports: Dict[int, Dict[str, Any]] = {}

    def start_session(self, patient_id: int = 1, duration_sec: int = 60) -> Dict[str, Any]:
        session = ActiveMeasurementSession(patient_id=patient_id, target_duration=duration_sec)
        self._active_sessions[patient_id] = session
        return {
            "status": "STARTED",
            "patient_id": patient_id,
            "target_duration_sec": duration_sec,
            "state": session.state,
            "message": "60-second measurement initiated. Awaiting stable pulse signal...",
        }

    def cancel_session(self, patient_id: int = 1) -> Dict[str, Any]:
        if patient_id in self._active_sessions:
            del self._active_sessions[patient_id]
        return {"status": "CANCELLED", "patient_id": patient_id}

    def ingest_sample(self, patient_id: int, is_contact: bool, is_valid: bool, is_beat: bool, current_bpm: int, db=None, age_years: Optional[float] = None):
        """Called on every telemetry packet received by backend/iot_bridge."""
        session = self._active_sessions.get(patient_id)
        if session is None or session.state in ("COMPLETED", "ABORTED"):
            # Start the next 60-second window automatically when a pulse arrives.
            if not (is_contact and current_bpm > 0):
                self._active_sessions.pop(patient_id, None)
                return
            session = ActiveMeasurementSession(patient_id=patient_id, target_duration=60, age_years=age_years)
            self._active_sessions[patient_id] = session
        elif age_years is not None and session.age_years is None:
            session.age_years = age_years

        now = time.time()
        session.update(now, is_contact, is_valid, is_beat, current_bpm)

        if session.state == "COMPLETED":
            report = session.final_report
            self._latest_reports[patient_id] = report
            # Save to database
            if db and report:
                try:
                    from models import HeartRateSession
                    db_record = HeartRateSession(
                        patient_id=patient_id,
                        target_duration_sec=report["target_duration_sec"],
                        actual_duration_sec=report["actual_duration_sec"],
                        total_valid_beats=report["total_valid_beats"],
                        avg_bpm=report["avg_bpm"],
                        min_bpm=report["min_bpm"],
                        max_bpm=report["max_bpm"],
                        signal_quality=report["signal_quality"],
                        validity_ratio=report["validity_ratio"],
                        is_valid=1 if report["is_valid"] else 0,
                        interpretation=report["interpretation"],
                        clinical_note=report["clinical_note"],
                    )
                    db.add(db_record)
                    db.commit()
                except Exception as e:
                    print(f"[MEASUREMENT DB SAVE NOTICE]: {e}")

    def get_status(self, patient_id: int = 1) -> Dict[str, Any]:
        session = self._active_sessions.get(patient_id)
        if not session:
            latest = self._latest_reports.get(patient_id)
            return {
                "patient_id": patient_id,
                "state": "IDLE",
                "seconds_remaining": 60,
                "elapsed_seconds": 0.0,
                "valid_beats_counted": 0,
                "current_bpm": 0,
                "signal_quality": "Ready to measure",
                "latest_report": latest,
            }

        now = time.time()
        if session.state == "WAITING_FOR_STABLE_SIGNAL":
            rem = session.target_duration
            elapsed = 0.0
            qual = "Awaiting stable pulse rhythm..."
        elif session.state == "MEASURING":
            elapsed = round(now - session.start_time, 1)
            rem = max(0, int(round(session.target_duration - elapsed)))
            qual = "Measuring... Keep still"
        else:
            elapsed = session.target_duration
            rem = 0
            qual = "Finished"

        return {
            "patient_id": patient_id,
            "state": session.state,
            "seconds_remaining": rem,
            "elapsed_seconds": elapsed,
            "valid_beats_counted": len(session.beat_timestamps),
            "current_bpm": session.bpm_samples[-1] if session.bpm_samples else 0,
            "running_avg_bpm": (
                round(sum(session.bpm_samples) / len(session.bpm_samples), 1)
                if session.bpm_samples else 0
            ),
            "validity_ratio": (
                round(session.valid_frames / session.total_frames, 2)
                if session.total_frames else 0
            ),
            "signal_quality": qual,
            "latest_report": self._latest_reports.get(patient_id),
        }


# Global singleton instance
measurement_manager = MeasurementManager()
