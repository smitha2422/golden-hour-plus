import math

HOSPITALS = [
    {"id": 1, "name": "City Cardiac Institute", "lat": 12.9716, "lon": 77.5946,
     "has_cardiac_icu": True, "has_stroke_unit": False, "available_beds": 5},
    {"id": 2, "name": "General Hospital", "lat": 12.9611, "lon": 77.6387,
     "has_cardiac_icu": False, "has_stroke_unit": False, "available_beds": 12},
    {"id": 3, "name": "Neuro & Stroke Center", "lat": 12.9279, "lon": 77.6271,
     "has_cardiac_icu": False, "has_stroke_unit": True, "available_beds": 3},
    {"id": 4, "name": "Community Multispecialty", "lat": 12.9184, "lon": 77.6086,
     "has_cardiac_icu": True, "has_stroke_unit": True, "available_beds": 8},
]


def _haversine_km(lat1, lon1, lat2, lon2) -> float:
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def _condition_from_symptom(symptom_text: str) -> str | None:
    symptom_text = (symptom_text or "").lower()
    if "chest pain" in symptom_text or "heart" in symptom_text:
        return "cardiac"
    if "stroke" in symptom_text or "numbness" in symptom_text or "slurred" in symptom_text:
        return "stroke"
    return None


def match_hospital(symptom_text: str, patient_lat: float, patient_lon: float):
    condition = _condition_from_symptom(symptom_text)

    required_field = {"cardiac": "has_cardiac_icu", "stroke": "has_stroke_unit"}.get(condition)

    candidates = [
        h for h in HOSPITALS
        if h["available_beds"] > 0 and (required_field is None or h[required_field])
    ]

    if not candidates:
        candidates = [h for h in HOSPITALS if h["available_beds"] > 0]

    if not candidates:
        return None

    candidates.sort(key=lambda h: _haversine_km(h["lat"], h["lon"], patient_lat, patient_lon))
    best = candidates[0]

    return {
        "hospital": best["name"],
        "distance_km": round(_haversine_km(best["lat"], best["lon"], patient_lat, patient_lon), 2),
        "matched_for_condition": condition or "general",
    }