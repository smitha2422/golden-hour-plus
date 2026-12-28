"""
general_guidance.py
Static, certified public-health educational content citing WHO, ICMR, and AHA.
This information is general public education and is never personalized medical advice.
"""

GUIDANCE_DATABASE = {
    "hypertension": {
        "condition_name": "Hypertension (High Blood Pressure)",
        "source": "WHO / ICMR Guidelines for Hypertension Management",
        "guidelines": [
            {
                "topic": "Sodium & Salt Intake",
                "content": "Limit dietary salt intake to less than 5g (approx. 1 level teaspoon) per day. Avoid processed foods, papads, pickles, and salty snacks.",
            },
            {
                "topic": "Physical Activity",
                "content": "Engage in at least 30 minutes of moderate-intensity aerobic exercise (e.g., brisk walking) 5 days a week, as approved by your doctor.",
            },
            {
                "topic": "Routine Monitoring",
                "content": "Measure resting blood pressure at the same time each day (morning and evening). Keep an adherence log for your doctor.",
            },
            {
                "topic": "Warning Signs",
                "content": "Seek emergency medical care if BP exceeds 180/120 mmHg or if accompanied by chest pain, shortness of breath, severe headache, or numbness.",
            },
        ],
    },
    "cardiac": {
        "condition_name": "Coronary Artery Disease & Heart Health",
        "source": "American Heart Association / Cardiological Society of India",
        "guidelines": [
            {
                "topic": "Heart-Healthy Diet",
                "content": "Emphasize vegetables, whole grains, legumes, nuts, and healthy fats (mustard oil, olive oil). Limit saturated fats and eliminate trans fats.",
            },
            {
                "topic": "Medication Timing",
                "content": "Take prescribed blood thinners (e.g. Aspirin/Ecosprin) and statins consistently as directed. Never stop cardiac medications abruptly.",
            },
            {
                "topic": "Stress Management",
                "content": "Practice deep breathing (Pranayama), adequate sleep (7-8 hours), and avoid tobacco smoking and secondhand smoke completely.",
            },
            {
                "topic": "Red Flag Symptoms",
                "content": "Pressure or squeezing in chest, pain radiating to left arm/jaw, sudden cold sweats, or unprovoked dizziness require immediate 108/EMS dispatch.",
            },
        ],
    },
    "diabetes": {
        "condition_name": "Type 2 Diabetes Mellitus",
        "source": "ICMR Guidelines for Management of Type 2 Diabetes",
        "guidelines": [
            {
                "topic": "Carbohydrate Distribution",
                "content": "Eat smaller, consistent meals with high fiber (millets, oats, vegetables) to prevent sudden post-meal blood sugar spikes.",
            },
            {
                "topic": "Foot Care",
                "content": "Inspect feet daily for cuts, blisters, or redness. Keep feet dry and wear comfortable, non-constricting footwear.",
            },
            {
                "topic": "Hypoglycemia Preparedness",
                "content": "Always carry 3-4 glucose tablets or 15g of sugar/candy in case of sudden dizziness, shaking, or sweating (sugar drop).",
            },
        ],
    },
    "asthma": {
        "condition_name": "Bronchial Asthma & Respiratory Care",
        "source": "Global Initiative for Asthma (GINA) / WHO",
        "guidelines": [
            {
                "topic": "Trigger Avoidance",
                "content": "Identify and avoid known triggers such as dust mites, cold air, incense smoke, pollen, and chemical aerosols.",
            },
            {
                "topic": "Inhaler Technique",
                "content": "Rinse mouth with water after using corticosteroid inhalers. Keep rescue inhaler (Salbutamol) readily accessible at all times.",
            },
        ],
    },
}


def get_guidance_for_conditions(known_conditions: str) -> list:
    """
    Returns educational guidance cards relevant to the user's known conditions.
    """
    conditions_lower = (known_conditions or "").lower()
    matched = []

    if any(k in conditions_lower for k in ["hypertension", "bp", "blood pressure", "high bp"]):
        matched.append(GUIDANCE_DATABASE["hypertension"])

    if any(k in conditions_lower for k in ["heart", "cardiac", "angina", "coronary", "cholesterol", "stent"]):
        matched.append(GUIDANCE_DATABASE["cardiac"])

    if any(k in conditions_lower for k in ["diabetes", "sugar", "diabetic", "glycemic"]):
        matched.append(GUIDANCE_DATABASE["diabetes"])

    if any(k in conditions_lower for k in ["asthma", "wheezing", "copd", "respiratory", "bronchitis"]):
        matched.append(GUIDANCE_DATABASE["asthma"])

    # Fallback to general cardiac and hypertension guidelines if none specified
    if not matched:
        matched.append(GUIDANCE_DATABASE["cardiac"])
        matched.append(GUIDANCE_DATABASE["hypertension"])

    return matched
