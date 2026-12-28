import os
import joblib
import warnings

CRITICAL_SYMPTOMS = {
    "chest pain", "cant breathe", "can't breathe", "unconscious",
    "severe bleeding", "heart attack", "stroke", "paralysis"
}

MODERATE_SYMPTOMS = {
    # Dental & Oral
    "tooth pain", "toothache", "tooth", "teeth", "dental", "gum pain", "jaw pain", "cavity",
    # General pains & aches
    "headache", "migraine", "dizziness", "fever", "nausea", "vomiting", "breathlessness",
    # Abdominal & Gastro
    "stomach ache", "stomach pain", "abdominal pain", "gastric", "acid reflux", "diarrhea",
    # Orthopedic & Musculoskeletal
    "joint pain", "back pain", "knee pain", "bone pain", "sprain", "swelling", "muscle pain", "body pain",
    # ENT & Respiratory
    "ear pain", "earache", "sore throat", "throat pain", "sinus", "cough",
    # Dermatology & Ophthalmology
    "skin rash", "rash", "itching", "eye pain", "eye infection",
}

ALL_SYMPTOMS_ORDER = [
    "chest pain", "cant breathe", "unconscious", "severe bleeding",
    "tooth pain", "ear pain", "stomach pain", "joint pain", "back pain",
    "dizziness", "fever", "headache", "nausea", "breathlessness",
    "mild cough", "sore throat", "tiredness", "minor cut", "skin rash",
]

_MODEL_PATH = os.path.join(os.path.dirname(__file__), "risk_model.pkl")
_model = None
if os.path.exists(_MODEL_PATH):
    try:
        _model = joblib.load(_MODEL_PATH)
    except Exception:
        _model = None


def _severity_score(symptom_text: str) -> float:
    symptom_text = (symptom_text or "").lower().strip()
    for i, s in enumerate(ALL_SYMPTOMS_ORDER):
        if s in symptom_text:
            return i / len(ALL_SYMPTOMS_ORDER)
    return 0.5


def classify_risk(age: int, heart_rate: float, symptom_text: str) -> str:
    symptom_text = (symptom_text or "").lower().strip()

    # Hard safety rule: critical conditions always escalate to emergency
    if any(k in symptom_text for k in CRITICAL_SYMPTOMS):
        return "Critical"

    # Moderate conditions (tooth pain, stomach pain, joint pain, etc.)
    if any(k in symptom_text for k in MODERATE_SYMPTOMS) or (heart_rate and heart_rate > 105):
        return "Moderate"

    if _model is not None:
        try:
            import pandas as pd
            features = pd.DataFrame(
                [[age, heart_rate or 80, _severity_score(symptom_text)]],
                columns=["age", "heart_rate", "symptom_severity_score"],
            )
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                pred = _model.predict(features)[0]
            tier = {0: "Low", 1: "Moderate", 2: "Critical"}.get(int(pred), "Moderate")
            if any(k in symptom_text for k in MODERATE_SYMPTOMS):
                tier = "Moderate"
            return tier
        except Exception:
            return "Moderate" if any(k in symptom_text for k in MODERATE_SYMPTOMS) else "Low"

    return "Moderate" if any(k in symptom_text for k in MODERATE_SYMPTOMS) else "Low"