import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report
import joblib

RNG = np.random.default_rng(42)

CRITICAL_SYMPTOMS = ["chest pain", "cant breathe", "unconscious", "severe bleeding"]
MODERATE_SYMPTOMS = ["dizziness", "fever", "headache", "nausea", "breathlessness"]
LOW_SYMPTOMS = ["mild cough", "sore throat", "tiredness", "minor cut", "stomach ache"]
ALL_SYMPTOMS = CRITICAL_SYMPTOMS + MODERATE_SYMPTOMS + LOW_SYMPTOMS


def build_dataset(n=4000) -> pd.DataFrame:
    rows = []
    for _ in range(n):
        age = int(RNG.integers(5, 90))
        symptom = RNG.choice(ALL_SYMPTOMS)

        if symptom in CRITICAL_SYMPTOMS:
            heart_rate = RNG.normal(125, 20)
            label = 2  # Critical
        elif symptom in MODERATE_SYMPTOMS:
            heart_rate = RNG.normal(100, 15)
            label = 1  # Moderate
        else:
            heart_rate = RNG.normal(80, 10)
            label = 0  # Low

        heart_rate = float(np.clip(heart_rate, 45, 190))

        # small label noise so the model isn't a trivial lookup table
        if RNG.random() < 0.05:
            label = int(RNG.integers(0, 3))

        rows.append({
            "age": age,
            "heart_rate": heart_rate,
            "symptom_severity_score": ALL_SYMPTOMS.index(symptom) / len(ALL_SYMPTOMS),
            "label": label,
        })
    return pd.DataFrame(rows)


def main():
    df = build_dataset()
    X = df[["age", "heart_rate", "symptom_severity_score"]]
    y = df["label"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    model = RandomForestClassifier(n_estimators=200, random_state=42)
    model.fit(X_train, y_train)

    preds = model.predict(X_test)
    print("=== Classification report (save this for your project report) ===")
    print(classification_report(y_test, preds, target_names=["Low", "Moderate", "Critical"]))

    joblib.dump(model, "risk_model.pkl")
    print("Saved risk_model.pkl")


if __name__ == "__main__":
    main()