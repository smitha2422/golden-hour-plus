"""
backend/heart_rate_rules.py
Single source of truth for age-adjusted resting heart rate ranges,
clinical screening categories, and exercise target zones (220 - age).

Note: Screening prototype only — not a clinically validated diagnostic tool.
"""

from typing import Optional, Dict, Any, Tuple


def get_age_resting_range(age_years: Optional[float] = None) -> Dict[str, Any]:
    """
    Returns normal resting heart rate range (BPM) by age:
      - Newborns (0–1 month):        100–205 BPM
      - Infants (1–12 months):       100–180 BPM
      - Toddlers (1–3 years):         98–140 BPM
      - Preschoolers (3–5 years):     80–120 BPM
      - School-age (5–12 years):      75–118 BPM
      - Teens & Adults (13+ years):   60–100 BPM
    """
    if age_years is None:
        return {
            "age_group": "Teen / Adult (13+ yrs)",
            "min_bpm": 60,
            "max_bpm": 100,
            "is_pediatric": False,
        }

    try:
        age = float(age_years)
    except (TypeError, ValueError):
        return {
            "age_group": "Teen / Adult (13+ yrs)",
            "min_bpm": 60,
            "max_bpm": 100,
            "is_pediatric": False,
        }

    if age < 0:
        age = 0.0

    if age < (1.0 / 12.0):
        return {"age_group": "Newborn (0–1 mo)", "min_bpm": 100, "max_bpm": 205, "is_pediatric": True}
    if age < 1.0:
        return {"age_group": "Infant (1–12 mo)", "min_bpm": 100, "max_bpm": 180, "is_pediatric": True}
    if age < 3.0:
        return {"age_group": "Toddler (1–3 yrs)", "min_bpm": 98, "max_bpm": 140, "is_pediatric": True}
    if age < 5.0:
        return {"age_group": "Preschooler (3–5 yrs)", "min_bpm": 80, "max_bpm": 120, "is_pediatric": True}
    if age < 13.0:
        return {"age_group": "School-age (5–12 yrs)", "min_bpm": 75, "max_bpm": 118, "is_pediatric": True}
    return {"age_group": "Teen / Adult (13+ yrs)", "min_bpm": 60, "max_bpm": 100, "is_pediatric": False}


def get_exercise_zones(age_years: Optional[float] = None) -> Optional[Dict[str, int]]:
    """
    Estimates exercise target heart rate zones using max HR = 220 - age:
      - Moderate exercise: 50%–70% of max HR
      - Vigorous exercise: 70%–85% of max HR
    Returns None when age is missing or < 5 years (pediatric exercise formulas differ).
    """
    if age_years is None:
        return None
    try:
        age = float(age_years)
    except (TypeError, ValueError):
        return None
    if age < 5.0 or age > 120.0:
        return None

    max_hr = int(round(220.0 - age))
    return {
        "max_hr": max_hr,
        "moderate_min": int(round(max_hr * 0.50)),
        "moderate_max": int(round(max_hr * 0.70)),
        "vigorous_min": int(round(max_hr * 0.70)),
        "vigorous_max": int(round(max_hr * 0.85)),
    }


def classify_heart_rate(
    bpm: int,
    age_years: Optional[float] = None,
    is_valid: bool = True,
    has_contact: bool = True,
    is_stale: bool = False,
) -> Dict[str, Any]:
    """
    Full clinical screening classification combining resting BPM categories,
    age-adjusted normal range, Borderline/Elevated (90-100 for adults),
    and exercise target zones (220 - age).
    """
    age_info = get_age_resting_range(age_years)
    min_n = age_info["min_bpm"]
    max_n = age_info["max_bpm"]
    age_group = age_info["age_group"]
    is_ped = age_info["is_pediatric"]
    zones = get_exercise_zones(age_years)

    meta = {
        "age_group": age_group,
        "normal_min_bpm": min_n,
        "normal_max_bpm": max_n,
        "exercise_zones": zones,
    }

    if is_stale:
        return {
            "status": "STALE",
            "category": "Unavailable",
            "signal_quality": "Signal timed out (>4s)",
            "beat_detection": "Not yet validated",
            "risk_classification": "Unavailable",
            "message": "No fresh telemetry received from sensor. Check finger placement.",
            "is_abnormal": False,
            "is_critical": False,
            "risk_tier": "NONE",
            "risk_score": 0,
            "heart_attack_risk_desc": "Sensor Telemetry Timed Out",
            "action_plan": "Ensure sensor is securely placed on fingertip and Arduino is powered.",
            **meta,
        }

    if not has_contact:
        return {
            "status": "WAITING_FOR_SENSOR",
            "category": "Awaiting finger",
            "signal_quality": "Awaiting signal",
            "beat_detection": "Not yet validated",
            "risk_classification": "Unavailable",
            "message": "Place fingertip gently on pulse sensor.",
            "is_abnormal": False,
            "is_critical": False,
            "risk_tier": "NONE",
            "risk_score": 0,
            "heart_attack_risk_desc": "Sensor Standby / Awaiting Contact",
            "action_plan": "Place the fleshy pad of your index finger directly over the illuminated green LED without pressing too hard.",
            **meta,
        }

    if not is_valid or bpm <= 0:
        return {
            "status": "ACQUIRING",
            "category": "Acquiring",
            "signal_quality": "Finger detected — acquiring pulse",
            "beat_detection": "Locking heart rhythm...",
            "risk_classification": "Pending validation",
            "message": "Finger detected on sensor! Locking rhythm... Keep hand still.",
            "is_abnormal": False,
            "is_critical": False,
            "risk_tier": "NONE",
            "risk_score": 0,
            "heart_attack_risk_desc": "Rhythm validation in progress",
            "action_plan": "Hold finger steady on the green LED for 2-3 seconds.",
            **meta,
        }

    # --- Pediatric age-adjusted screening (< 13 years) ---
    if is_ped:
        low_crit = max(35, min_n - 20)
        high_crit = max_n + 25
        if bpm < low_crit:
            return {
                "status": "CRITICAL",
                "category": "High Risk / Dangerous (Very Low)",
                "signal_quality": "Good",
                "beat_detection": "Validated rhythm",
                "risk_classification": "Critical",
                "message": f"Very low resting pulse ({bpm} BPM) for {age_group} (normal {min_n}–{max_n} BPM).",
                "is_abnormal": True,
                "is_critical": True,
                "risk_tier": "CRITICAL",
                "risk_score": 92,
                "heart_attack_risk_desc": f"CRITICAL LOW: Below {age_group} resting range",
                "action_plan": "If symptomatic (lethargy, dizziness, poor breathing), seek urgent medical care.",
                **meta,
            }
        if bpm < min_n:
            return {
                "status": "LOW",
                "category": "Low (Bradycardia)",
                "signal_quality": "Good",
                "beat_detection": "Validated rhythm",
                "risk_classification": "Medium",
                "message": f"Below normal resting range ({min_n}–{max_n} BPM) for {age_group}.",
                "is_abnormal": True,
                "is_critical": False,
                "risk_tier": "MEDIUM",
                "risk_score": 30,
                "heart_attack_risk_desc": f"LOW FOR AGE ({age_group}): Recheck at rest",
                "action_plan": "Recheck quietly and consult a pediatrician if persistent or symptomatic.",
                **meta,
            }
        if bpm <= max_n:
            return {
                "status": "NORMAL",
                "category": "Normal",
                "signal_quality": "Strong",
                "beat_detection": "Validated rhythm",
                "risk_classification": "Normal",
                "message": f"Normal resting heart rate ({min_n}–{max_n} BPM) for {age_group}.",
                "is_abnormal": False,
                "is_critical": False,
                "risk_tier": "LOW",
                "risk_score": 12,
                "heart_attack_risk_desc": f"LOW RISK: Normal for {age_group}",
                "action_plan": "Heart rate is within the expected resting range for age.",
                **meta,
            }
        if bpm <= high_crit:
            return {
                "status": "ELEVATED",
                "category": "High (Tachycardia)",
                "signal_quality": "Good",
                "beat_detection": "Validated rhythm",
                "risk_classification": "Elevated",
                "message": f"Above normal resting range ({min_n}–{max_n} BPM) for {age_group}. May reflect crying, fever, or activity.",
                "is_abnormal": True,
                "is_critical": False,
                "risk_tier": "MEDIUM",
                "risk_score": 40,
                "heart_attack_risk_desc": f"ELEVATED FOR AGE ({age_group}): Check for fever/activity",
                "action_plan": "Keep calm at rest and recheck in 5 minutes; consult a doctor if fever or distress is present.",
                **meta,
            }
        return {
            "status": "CRITICAL",
            "category": "High Risk / Dangerous (Very High)",
            "signal_quality": "Good",
            "beat_detection": "Validated rhythm",
            "risk_classification": "Critical",
            "message": f"Significantly elevated heart rate ({bpm} BPM) for {age_group} (normal {min_n}–{max_n} BPM).",
            "is_abnormal": True,
            "is_critical": True,
            "risk_tier": "CRITICAL",
            "risk_score": 90,
            "heart_attack_risk_desc": f"HIGH RISK FOR AGE ({age_group})",
            "action_plan": "Seek prompt medical evaluation if resting and persistent.",
            **meta,
        }

    # --- Teens & Adults (13+ years): exact user reference bands ---
    if bpm < 40:
        return {
            "status": "CRITICAL",
            "category": "High Risk / Dangerous (Severe Bradycardia)",
            "signal_quality": "Good",
            "beat_detection": "Validated rhythm",
            "risk_classification": "Critical",
            "message": "Very low resting pulse (<40 BPM — Severe Bradycardia). Prompt medical care needed.",
            "is_abnormal": True,
            "is_critical": True,
            "risk_tier": "CRITICAL",
            "risk_score": 92,
            "heart_attack_risk_desc": "HIGH RISK / DANGEROUS: Severe Bradycardia (<40 BPM)",
            "action_plan": "If dizzy, faint, or short of breath, lie flat and seek immediate emergency care (112 / 108).",
            **meta,
        }
    if bpm < 50:
        return {
            "status": "HIGH",
            "category": "Low / High Risk if Symptomatic (40–49 BPM)",
            "signal_quality": "Good",
            "beat_detection": "Validated rhythm",
            "risk_classification": "High",
            "message": "Resting pulse 40–49 BPM. May occur during sleep or in athletes, but high risk with fatigue/dizziness.",
            "is_abnormal": True,
            "is_critical": False,
            "risk_tier": "HIGH",
            "risk_score": 58,
            "heart_attack_risk_desc": "HIGH RISK IF SYMPTOMATIC: Bradycardia (40–49 BPM)",
            "action_plan": "Check for dizziness, fatigue, or fainting. Non-athletes should consult a doctor promptly.",
            **meta,
        }
    if bpm < 60:
        return {
            "status": "LOW",
            "category": "Low (Bradycardia)",
            "signal_quality": "Good",
            "beat_detection": "Validated rhythm",
            "risk_classification": "Medium",
            "message": "Low resting pulse (50–59 BPM). Often healthy for athletes or during sleep; monitor if fatigued or dizzy.",
            "is_abnormal": True,
            "is_critical": False,
            "risk_tier": "MEDIUM",
            "risk_score": 28,
            "heart_attack_risk_desc": "MEDIUM RISK: Mild Bradycardia (50–59 BPM)",
            "action_plan": "Sit calmly, stay hydrated and warm. See a doctor if consistently below 60 with symptoms.",
            **meta,
        }
    if bpm < 90:
        return {
            "status": "NORMAL",
            "category": "Normal",
            "signal_quality": "Strong",
            "beat_detection": "Validated rhythm",
            "risk_classification": "Normal",
            "message": "Optimal healthy resting heart rate (60–89 BPM, within standard 60–100 BPM range).",
            "is_abnormal": False,
            "is_critical": False,
            "risk_tier": "LOW",
            "risk_score": 12,
            "heart_attack_risk_desc": "LOW RISK: Healthy Adult Resting Range (60–89 BPM)",
            "action_plan": "Cardiovascular metrics are in the comfortable resting range. Continue standard monitoring.",
            **meta,
        }
    if bpm <= 100:
        return {
            "status": "BORDERLINE",
            "category": "Borderline / Elevated (Normal Upper End)",
            "signal_quality": "Strong",
            "beat_detection": "Validated rhythm",
            "risk_classification": "Borderline",
            "message": "Borderline / upper-normal resting rate (90–100 BPM). Still clinically normal; can reflect stress, dehydration, caffeine, or poor sleep.",
            "is_abnormal": False,
            "is_critical": False,
            "risk_tier": "LOW",
            "risk_score": 22,
            "heart_attack_risk_desc": "BORDERLINE / UPPER NORMAL (90–100 BPM)",
            "action_plan": "Rest, hydrate, reduce caffeine/stress, and track whether it stays near 90–100 BPM at rest.",
            **meta,
        }
    if bpm <= 120:
        return {
            "status": "ELEVATED",
            "category": "High (Tachycardia)",
            "signal_quality": "Good",
            "beat_detection": "Validated rhythm",
            "risk_classification": "Elevated",
            "message": "High resting pulse (101–120 BPM — Tachycardia). Temporary triggers include fever, anxiety, anemia, or thyroid issues.",
            "is_abnormal": True,
            "is_critical": False,
            "risk_tier": "MEDIUM",
            "risk_score": 38,
            "heart_attack_risk_desc": "MEDIUM RISK: Elevated / Mild Tachycardia (101–120 BPM)",
            "action_plan": "Sit calmly, breathe slowly, hydrate, avoid caffeine, and recheck after 5 minutes of rest.",
            **meta,
        }
    if bpm <= 140:
        return {
            "status": "HIGH",
            "category": "High Risk / Dangerous (Resting)",
            "signal_quality": "Good",
            "beat_detection": "Validated rhythm",
            "risk_classification": "High",
            "message": "High risk resting pulse (121–140 BPM). If not exercising, prompt medical evaluation is recommended.",
            "is_abnormal": True,
            "is_critical": True,
            "risk_tier": "HIGH",
            "risk_score": 68,
            "heart_attack_risk_desc": "HIGH RISK / DANGEROUS: Resting Rate 121–140 BPM",
            "action_plan": "Stop physical activity immediately, sit down, loosen tight clothing, and contact a doctor/caregiver.",
            **meta,
        }
    return {
        "status": "CRITICAL",
        "category": "High Risk / Dangerous (Severe Tachycardia)",
        "signal_quality": "Good",
        "beat_detection": "Validated rhythm",
        "risk_classification": "Critical",
        "message": "Dangerous resting tachycardia (>140 BPM)! Seek prompt emergency medical care if not exercising.",
        "is_abnormal": True,
        "is_critical": True,
        "risk_tier": "CRITICAL",
        "risk_score": 95,
        "heart_attack_risk_desc": "HIGH RISK / DANGEROUS: Severe Tachycardia (>140 BPM)",
        "action_plan": "Stop activity and seek immediate medical care (112 / 108), especially with chest pain or breathlessness.",
        **meta,
    }


def classify_for_session(avg_bpm: int, age_years: Optional[float] = None) -> Dict[str, Any]:
    """Compact category/tier/color mapping for 60-second & 60-minute summaries."""
    if avg_bpm <= 0:
        return {
            "category": "Incomplete / Low Confidence",
            "tier": "NONE",
            "clinical_note": "Insufficient valid beats collected. Keep finger still and ensure gentle contact.",
            "color": "#64748b",
        }

    profile = classify_heart_rate(avg_bpm, age_years=age_years, is_valid=True, has_contact=True, is_stale=False)
    tier_map = {
        "LOW": "NORMAL",
        "MEDIUM": "MODERATE",
        "HIGH": "HIGH",
        "CRITICAL": "CRITICAL",
    }
    status = profile["status"]
    if status == "BORDERLINE":
        tier = "BORDERLINE"
        color = "#eab308"
    elif status == "NORMAL":
        tier = "NORMAL"
        color = "#10b981"
    elif status in ("LOW", "ELEVATED"):
        tier = "MODERATE"
        color = "#f59e0b"
    elif status == "HIGH":
        tier = "HIGH"
        color = "#ea580c"
    elif status == "CRITICAL":
        tier = "CRITICAL"
        color = "#dc2626"
    else:
        tier = tier_map.get(profile["risk_tier"], "NONE")
        color = "#64748b"

    return {
        "category": profile["category"],
        "tier": tier,
        "clinical_note": profile["message"],
        "color": color,
        "age_group": profile["age_group"],
        "normal_min_bpm": profile["normal_min_bpm"],
        "normal_max_bpm": profile["normal_max_bpm"],
        "exercise_zones": profile["exercise_zones"],
    }


def summarize_bucket(bpm: int, age_years: Optional[float] = None) -> str:
    """Bucket key for 60-minute distribution counts."""
    status = classify_heart_rate(bpm, age_years=age_years, is_valid=True, has_contact=True, is_stale=False)["status"]
    if status == "NORMAL":
        return "normal"
    if status == "BORDERLINE":
        return "borderline"
    if status == "LOW":
        return "low"
    if status == "ELEVATED":
        return "elevated"
    if status == "HIGH":
        return "high_risk"
    if status == "CRITICAL":
        return "critical"
    return "other"
