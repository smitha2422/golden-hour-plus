"""
location.py
Converts lat/lon into a human-readable address using OpenStreetMap's free
Nominatim reverse-geocoding API — no signup, no API key required.
"""
import requests


def reverse_geocode(lat: float, lon: float) -> str:
    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={"lat": lat, "lon": lon, "format": "json"},
            headers={"User-Agent": "GoldenHourPlusApp/1.0 (student project)"},
            timeout=5,
        )
        data = resp.json()
        return data.get("display_name", f"{lat},{lon}")
    except Exception:
        return f"{lat},{lon}"

def maps_link(lat: float, lon: float) -> str:
    """Generates a standard tappable Google Maps URL for a given latitude and longitude."""
    return f"https://www.google.com/maps?q={lat},{lon}"