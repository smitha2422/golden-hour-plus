import math

# Mock ambulance fleet — lat/lon around Bengaluru as an example. Replace with
# your own city's coordinates for your demo.
AMBULANCES = [
    {"id": 1, "lat": 12.9716, "lon": 77.5946, "status": "available"},
    {"id": 2, "lat": 12.9352, "lon": 77.6146, "status": "available"},
    {"id": 3, "lat": 12.9784, "lon": 77.6408, "status": "busy"},
    {"id": 4, "lat": 12.9081, "lon": 77.6476, "status": "available"},
]

AVERAGE_CITY_SPEED_KMPH = 30  # rough average with traffic


def _haversine_km(lat1, lon1, lat2, lon2) -> float:
    """Straight-line distance between two lat/lon points, in km."""
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def select_best_ambulance(patient_lat: float, patient_lon: float):
    best = None
    best_eta = float("inf")

    for amb in AMBULANCES:
        if amb["status"] != "available":
            continue
        distance_km = _haversine_km(amb["lat"], amb["lon"], patient_lat, patient_lon)
        eta_minutes = (distance_km / AVERAGE_CITY_SPEED_KMPH) * 60
        if eta_minutes < best_eta:
            best = amb
            best_eta = eta_minutes

    if not best:
        return None

    return {
        "ambulance_id": best["id"],
        "distance_km": round(_haversine_km(best["lat"], best["lon"], patient_lat, patient_lon), 2),
        "eta_minutes": round(best_eta, 1),
    }