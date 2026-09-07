REAL_SYMPTOMS = {
    "chest pain", "dizziness", "breathlessness", "cant breathe", "can't breathe",
    "unconscious", "stroke", "paralysis", "bleeding", "fainting", "seizure",
    "heart attack", "cardiac", "wheezing"
}


def validate_before_escalation(readings: list, recent_activity: bool, symptom_text: str) -> bool:
    """Returns True if this should proceed to a Critical escalation."""
    symptom_text = (symptom_text or "").lower()
    has_symptom = any(s in symptom_text for s in REAL_SYMPTOMS)

    readings = [r for r in readings if r is not None]
    if not readings:
        readings = [80]

    last3 = readings[-3:]
    is_sustained = all(r > 120 for r in last3)
    is_erratic = (max(last3) - min(last3)) > 25 if len(last3) > 1 else False

    if recent_activity and not has_symptom:
        return False  # likely just exercise -> do not escalate

    if is_erratic or has_symptom:
        return True  # suspicious pattern or a real reported symptom -> escalate

    if is_sustained and not recent_activity:
        return True  # sustained high rate with no activity explanation

    return False