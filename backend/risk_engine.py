import os
import joblib
import pandas as pd
import warnings

CRITICAL_SYMPTOMS = {"chest pain", "cant breathe", "can't breathe", "unconscious", "severe bleeding"}
MODERATE_SYMPTOMS = {"dizziness", "fever", "headache", "nausea", "breathlessness"}

ALL_SYMPTOMS_ORDER = [
    "chest pain", "cant breathe", "unconscious", "severe bleeding",
    "dizziness", "fever", "headache", "nausea", "breathlessness",
    "mild cough", "sore throat", "tiredness", "minor cut", "stomach ache",
]

_MODEL_PATH = os.path.join(os.path.dirname(__file__), "risk_model.pkl")
_model = None
if os.path.exists(_MODEL_PATH):
    _model = joblib.load(_MODEL_PATH)


def _severity_score(symptom_text: str) -> float:
    symptom_text = (symptom_text or "").lower().strip()
    for i, s in enumerate(ALL_SYMPTOMS_ORDER):
        if s in symptom_text:
            return i / len(ALL_SYMPTOMS_ORDER)
    return 0.6  # unknown text -> treat as moderately concerning by default


def classify_risk(age: int, heart_rate: float, symptom_text: str) -> str:
    symptom_text = (symptom_text or "").lower().strip()

    # Hard safety rule: these always escalate, regardless of what the model says.
    if any(k in symptom_text for k in CRITICAL_SYMPTOMS):
        return "Critical"

    if _model is not None:
        features = pd.DataFrame(
            [[age, heart_rate or 80, _severity_score(symptom_text)]],
            columns=["age", "heart_rate", "symptom_severity_score"],
        )
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            pred = _model.predict(features)[0]
        tier = {0: "Low", 1: "Moderate", 2: "Critical"}[int(pred)]
    else:
        if any(k in symptom_text for k in MODERATE_SYMPTOMS) or (heart_rate and heart_rate > 110):
            tier = "Moderate"
        else:
            tier = "Low"

    if tier == "Low" and any(k in symptom_text for k in MODERATE_SYMPTOMS):
        tier = "Moderate"

    return tier