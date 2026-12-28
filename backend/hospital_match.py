import math

HOSPITALS = [
    # ------------------ HASSAN DISTRICT ------------------
    {
        "id": 101,
        "name": "Hassan Institute of Medical Sciences (HIMS Govt Hospital)",
        "city": "Hassan",
        "district": "Hassan",
        "lat": 13.0072,
        "lon": 76.1018,
        "phone": "+918172231699",
        "address": "Near DC Office, B.M. Road, Hassan, Karnataka 573201",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 35,
        "specialties": ["Cardiac ICU", "Trauma & Emergency", "General Medicine", "Pediatrics", "Orthopedics", "Dentistry", "ENT"],
    },
    {
        "id": 102,
        "name": "Mangala Hospital & Trauma Care Center",
        "city": "Hassan",
        "district": "Hassan",
        "lat": 13.0034,
        "lon": 76.0965,
        "phone": "+918172268300",
        "address": "R.C. Road, Near Bus Stand, Hassan, Karnataka 573201",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 18,
        "specialties": ["Cardiology", "Trauma Care", "Neurology", "General Surgery", "Orthopedics"],
    },
    {
        "id": 103,
        "name": "Sanjeevini Multispecialty Hospital",
        "city": "Hassan",
        "district": "Hassan",
        "lat": 13.0019,
        "lon": 76.1054,
        "phone": "+918172251000",
        "address": "B.M. Road, Shankarmutt Extension, Hassan, Karnataka 573201",
        "has_cardiac_icu": True,
        "has_stroke_unit": False,
        "available_beds": 15,
        "specialties": ["Cardiology", "Emergency ICU", "Orthopedics", "Gastroenterology"],
    },
    {
        "id": 104,
        "name": "Sri Chamarajendra District Hospital",
        "city": "Hassan",
        "district": "Hassan",
        "lat": 13.0058,
        "lon": 76.0988,
        "phone": "+918172265222",
        "address": "Hospital Road, Hassan, Karnataka 573201",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 28,
        "specialties": ["Trauma", "Cardiac Emergency", "General Surgery", "Pediatrics"],
    },

    # ------------------ CHANNARAYAPATNA TALUK ------------------
    {
        "id": 111,
        "name": "Channarayapatna Taluk General Hospital",
        "city": "Channarayapatna",
        "district": "Hassan",
        "lat": 12.9056,
        "lon": 76.3912,
        "phone": "+918176252244",
        "address": "B.M. Road, Channarayapatna, Hassan District, Karnataka 573116",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 20,
        "specialties": ["24/7 Emergency", "Cardiology First Aid", "Trauma", "General Medicine", "Pediatrics", "Dentistry"],
    },
    {
        "id": 112,
        "name": "Adichunchanagiri Hospital & Research Centre (AHRC)",
        "city": "Channarayapatna",
        "district": "Hassan",
        "lat": 12.9867,
        "lon": 76.7214,
        "phone": "+918234287433",
        "address": "B.G. Nagara, Bellur Cross, Near Channarayapatna, Karnataka 571448",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 45,
        "specialties": ["Advanced Cardiac Care", "Neurosurgery & Stroke", "Emergency & Polytrauma", "ICU / Cath Lab", "Pediatrics"],
    },
    {
        "id": 113,
        "name": "Shanthi Multispeciality Hospital",
        "city": "Channarayapatna",
        "district": "Hassan",
        "lat": 12.9082,
        "lon": 76.3887,
        "phone": "+918176253999",
        "address": "Near KSRTC Bus Stand, B.M. Road, Channarayapatna 573116",
        "has_cardiac_icu": False,
        "has_stroke_unit": False,
        "available_beds": 12,
        "specialties": ["General Medicine", "Pediatrics", "Emergency Care", "Gynecology"],
    },

    # ------------------ MYSURU DISTRICT ------------------
    {
        "id": 121,
        "name": "Sri Jayadeva Institute of Cardiovascular Sciences (Mysuru Branch)",
        "city": "Mysuru",
        "district": "Mysuru",
        "lat": 12.3168,
        "lon": 76.6432,
        "phone": "+918212336000",
        "address": "KRS Road, Medar Block, Yadavagiri, Mysuru, Karnataka 570020",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 40,
        "specialties": ["Cardiac Arrest Emergency", "Cath Lab & Angioplasty", "ICU", "Cardiothoracic Surgery"],
    },
    {
        "id": 122,
        "name": "Apollo BGS Hospitals",
        "city": "Mysuru",
        "district": "Mysuru",
        "lat": 12.3023,
        "lon": 76.6341,
        "phone": "+918212568888",
        "address": "Adhichunchanagiri Road, Kuvempu Nagar, Mysuru, Karnataka 570023",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 26,
        "specialties": ["Cardiac Sciences", "Neuro & Stroke Unit", "Emergency & Polytrauma", "Orthopedics", "Dentistry", "Gastroenterology"],
    },
    {
        "id": 123,
        "name": "JSS Hospital & Medical College",
        "city": "Mysuru",
        "district": "Mysuru",
        "lat": 12.2981,
        "lon": 76.6578,
        "phone": "+918212335555",
        "address": "M.G. Road, Agrahara, Fort Mohalla, Mysuru, Karnataka 570004",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 50,
        "specialties": ["Trauma Care", "Critical Care & ICU", "Cardiology", "Neurology", "Pediatrics", "ENT", "Dermatology"],
    },
    {
        "id": 124,
        "name": "K.R. Hospital & Mysore Medical College (MMCRI)",
        "city": "Mysuru",
        "district": "Mysuru",
        "lat": 12.3142,
        "lon": 76.6515,
        "phone": "+918212420000",
        "address": "Irwin Road, Mysuru, Karnataka 570001",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 60,
        "specialties": ["24/7 Government Emergency", "Trauma", "General Surgery", "Cardiology", "Burn Care"],
    },

    # ------------------ MANGALURU & UDUPI ------------------
    {
        "id": 131,
        "name": "KMC Hospital (Kasturba Medical College)",
        "city": "Mangaluru",
        "district": "Dakshina Kannada",
        "lat": 12.8711,
        "lon": 74.8458,
        "phone": "+918242445858",
        "address": "Ambedkar Circle, Hampankatta, Mangaluru, Karnataka 575001",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 32,
        "specialties": ["Cardiology & Cath Lab", "Neurology", "Emergency & Trauma", "Pulmonology", "Dentistry", "Orthopedics"],
    },
    {
        "id": 132,
        "name": "Father Muller Medical College Hospital",
        "city": "Mangaluru",
        "district": "Dakshina Kannada",
        "lat": 12.8596,
        "lon": 74.8612,
        "phone": "+918242238000",
        "address": "Father Muller Road, Kankanady, Mangaluru, Karnataka 575002",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 42,
        "specialties": ["Trauma", "Cardiac Care", "Pediatrics", "General Medicine", "Dermatology", "ENT"],
    },
    {
        "id": 133,
        "name": "Kasturba Hospital Manipal",
        "city": "Udupi",
        "district": "Udupi",
        "lat": 13.3525,
        "lon": 74.7865,
        "phone": "+918202922761",
        "address": "Tiger Circle, Madhav Nagar, Manipal, Karnataka 576104",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 48,
        "specialties": ["Advanced Cardiac Care", "Neuro & Stroke", "Emergency Triage", "Pediatrics", "Oncology"],
    },

    # ------------------ HUBBALLI-DHARWAD & BELAGAVI ------------------
    {
        "id": 141,
        "name": "KIMS Hospital (Karnataka Institute of Medical Sciences)",
        "city": "Hubballi",
        "district": "Dharwad",
        "lat": 15.3582,
        "lon": 75.1328,
        "phone": "+918362272044",
        "address": "Vidyanagar, Hubballi, Karnataka 580022",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 55,
        "specialties": ["24/7 Regional Emergency", "Cardiology", "Trauma & Polytrauma", "Neurology", "Dentistry", "General Surgery"],
    },
    {
        "id": 142,
        "name": "SDM College of Medical Sciences & Hospital",
        "city": "Dharwad",
        "district": "Dharwad",
        "lat": 15.4241,
        "lon": 75.0567,
        "phone": "+918362477777",
        "address": "Manjushree Nagar, Sattur, Dharwad, Karnataka 580009",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 35,
        "specialties": ["Cardiac ICU", "Neuroscience", "Trauma", "Pediatrics", "ENT"],
    },
    {
        "id": 143,
        "name": "KLE Dr. Prabhakar Kore Hospital & Medical Research Centre",
        "city": "Belagavi",
        "district": "Belagavi",
        "lat": 15.8821,
        "lon": 74.5245,
        "phone": "+918312470700",
        "address": "Nehru Nagar, Belagavi, Karnataka 590010",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 60,
        "specialties": ["Cardiology & Cath Lab", "Stroke Unit", "Emergency Care", "Pediatrics", "Dentistry", "Orthopedics"],
    },

    # ------------------ SHIVAMOGGA, DAVANAGERE & TUMAKURU ------------------
    {
        "id": 151,
        "name": "Sahyadri Narayana Multispeciality Hospital",
        "city": "Shivamogga",
        "district": "Shivamogga",
        "lat": 13.9324,
        "lon": 75.5689,
        "phone": "+918182245000",
        "address": "NT Road, Harakere, Shivamogga, Karnataka 577202",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 25,
        "specialties": ["Cardiac Emergency", "Neurology", "Trauma", "General Medicine"],
    },
    {
        "id": 152,
        "name": "Bapuji Hospital & J.J.M. Medical College",
        "city": "Davanagere",
        "district": "Davanagere",
        "lat": 14.4644,
        "lon": 75.9218,
        "phone": "+918192220555",
        "address": "MCC B Block, Davanagere, Karnataka 577004",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 40,
        "specialties": ["Cardiology", "Trauma & Fracture Care", "Pediatrics", "Dentistry", "General Surgery"],
    },
    {
        "id": 153,
        "name": "Siddaganga Hospital & Research Centre",
        "city": "Tumakuru",
        "district": "Tumakuru",
        "lat": 13.3379,
        "lon": 77.1012,
        "phone": "+918162272444",
        "address": "B.H. Road, Near Town Hall, Tumakuru, Karnataka 572102",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 22,
        "specialties": ["Cardiology", "Emergency ICU", "Neurology", "Orthopedics"],
    },

    # ------------------ MANDYA & KALABURAGI ------------------
    {
        "id": 161,
        "name": "Mandya Institute of Medical Sciences (MIMS Govt Hospital)",
        "city": "Mandya",
        "district": "Mandya",
        "lat": 12.5273,
        "lon": 76.8981,
        "phone": "+918232224055",
        "address": "Bangalore-Mysore Highway, Mandya, Karnataka 571401",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 35,
        "specialties": ["Highway Trauma & Emergency", "Cardiology", "General Medicine", "Pediatrics", "Orthopedics"],
    },
    {
        "id": 162,
        "name": "Gulbarga Institute of Medical Sciences (GIMS Hospital)",
        "city": "Kalaburagi",
        "district": "Kalaburagi",
        "lat": 17.3324,
        "lon": 76.8342,
        "phone": "+918472278600",
        "address": "Sedam Road, Kalaburagi (Gulbarga), Karnataka 585105",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 45,
        "specialties": ["24/7 Regional Emergency", "Cardiology", "Stroke Unit", "Pediatrics", "General Surgery"],
    },

    # ------------------ BENGALURU CAPITAL REGION ------------------
    {
        "id": 1,
        "name": "Sri Jayadeva Institute of Cardiovascular Sciences & Research",
        "city": "Bengaluru",
        "district": "Bengaluru Urban",
        "lat": 12.9237,
        "lon": 77.5992,
        "phone": "+918022977400",
        "address": "Bannerghatta Main Rd, 9th Block, Jayanagar, Bengaluru 560069",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 65,
        "specialties": ["India Premier Cardiac Emergency", "Cath Lab", "ICU", "Cardiac Arrest Triage"],
    },
    {
        "id": 2,
        "name": "Narayana Health City (Cardiac & Multi-Specialty)",
        "city": "Bengaluru",
        "district": "Bengaluru Urban",
        "lat": 12.8095,
        "lon": 77.6946,
        "phone": "+918071222222",
        "address": "258/A, Bommasandra Industrial Area, Anekal Taluk, Bengaluru 560099",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 50,
        "specialties": ["Cardiology & CCU", "Neurosciences", "Organ Transplant", "Pediatric Emergency"],
    },
    {
        "id": 3,
        "name": "Manipal Hospital, HAL Old Airport Road",
        "city": "Bengaluru",
        "district": "Bengaluru Urban",
        "lat": 12.9592,
        "lon": 77.6474,
        "phone": "+918025024444",
        "address": "98, HAL Old Airport Rd, Kodihalli, Bengaluru 560017",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 35,
        "specialties": ["Cardiology", "Stroke & Neuro", "Emergency & Polytrauma", "ICU", "Dentistry", "ENT"],
    },
    {
        "id": 4,
        "name": "Apollo Hospitals, Bannerghatta Road",
        "city": "Bengaluru",
        "district": "Bengaluru Urban",
        "lat": 12.8937,
        "lon": 77.5979,
        "phone": "+918026304050",
        "address": "154/11, Bannerghatta Main Rd, Opp. IIMB, Bengaluru 560076",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 28,
        "specialties": ["Cardiology", "Stroke", "Emergency Trauma", "Orthopedics", "Dentistry"],
    },
    {
        "id": 5,
        "name": "NIMHANS (National Institute of Mental Health & Neurosciences)",
        "city": "Bengaluru",
        "district": "Bengaluru Urban",
        "lat": 12.9385,
        "lon": 77.5936,
        "phone": "+918026995000",
        "address": "Hosur Road, Near Dairy Circle, Bengaluru 560029",
        "has_cardiac_icu": False,
        "has_stroke_unit": True,
        "available_beds": 30,
        "specialties": ["Premier Stroke Unit", "Neurosurgery", "Brain & Spine Trauma", "Neuro ICU"],
    },
    {
        "id": 6,
        "name": "Fortis Hospital, Cunningham Road",
        "city": "Bengaluru",
        "district": "Bengaluru Urban",
        "lat": 12.9873,
        "lon": 77.5968,
        "phone": "+918041994444",
        "address": "14, Cunningham Rd, Vasanth Nagar, Bengaluru 560052",
        "has_cardiac_icu": True,
        "has_stroke_unit": False,
        "available_beds": 18,
        "specialties": ["Cardiology", "Emergency", "Cardiac Catheterization", "Vascular Surgery"],
    },
    {
        "id": 7,
        "name": "St. John's Medical College & Hospital",
        "city": "Bengaluru",
        "district": "Bengaluru Urban",
        "lat": 12.9312,
        "lon": 77.6186,
        "phone": "+918022065000",
        "address": "Sarjapur - Marathahalli Rd, John Nagar, Koramangala, Bengaluru 560034",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 45,
        "specialties": ["Trauma Care", "Burn ICU", "Cardiac Sciences", "Pediatric Emergency", "General Surgery"],
    },
    {
        "id": 8,
        "name": "Victoria Hospital & BMCRI Trauma Center",
        "city": "Bengaluru",
        "district": "Bengaluru Urban",
        "lat": 12.9634,
        "lon": 77.5756,
        "phone": "+918026701150",
        "address": "Near City Market, Fort, K.R. Road, Bengaluru 560002",
        "has_cardiac_icu": True,
        "has_stroke_unit": True,
        "available_beds": 55,
        "specialties": ["24/7 Apex Trauma Center", "Emergency ICU", "Cardiology", "Burn Care", "Polytrauma"],
    },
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
    if any(w in symptom_text for w in ["chest pain", "heart", "cardiac", "heart attack", "palpitation", "collapse"]):
        return "cardiac"
    if any(w in symptom_text for w in ["stroke", "numbness", "slurred", "paralysis", "face droop", "brain"]):
        return "stroke"
    if any(w in symptom_text for w in ["fracture", "accident", "bleeding", "trauma", "bone", "wound"]):
        return "trauma"
    if any(w in symptom_text for w in ["tooth", "teeth", "dental", "gum", "jaw"]):
        return "dental"
    return None


def match_hospital(symptom_text: str, patient_lat: float, patient_lon: float):
    """
    Finds the nearest specialized emergency hospital anywhere in Karnataka
    (Hassan, Channarayapatna, Mysuru, Mangaluru, Hubballi, Belagavi, Bengaluru, etc.)
    matching the patient's critical condition.
    """
    condition = _condition_from_symptom(symptom_text)

    required_field = None
    if condition == "cardiac":
        required_field = "has_cardiac_icu"
    elif condition == "stroke":
        required_field = "has_stroke_unit"

    candidates = [
        h for h in HOSPITALS
        if h.get("available_beds", 0) > 0 and (required_field is None or h.get(required_field, False))
    ]

    if not candidates:
        candidates = [h for h in HOSPITALS if h.get("available_beds", 0) > 0]

    if not candidates:
        candidates = HOSPITALS

    # Sort by exact Haversine distance from patient
    candidates.sort(key=lambda h: _haversine_km(h["lat"], h["lon"], patient_lat, patient_lon))
    best = candidates[0]

    dist = round(_haversine_km(best["lat"], best["lon"], patient_lat, patient_lon), 2)
    # Estimate arrival time in minutes (45 km/h emergency speed)
    eta = max(1, round((dist * 1.35 / 45.0) * 60.0 + 1))

    return {
        "hospital": best["name"],
        "city": best.get("city", "Bengaluru"),
        "district": best.get("district", "Karnataka"),
        "phone": best.get("phone", "+918026304050"),
        "address": best.get("address", "Karnataka"),
        "distance_km": dist,
        "eta_minutes": eta,
        "available_beds": best.get("available_beds", 10),
        "has_cardiac_icu": best.get("has_cardiac_icu", False),
        "has_stroke_unit": best.get("has_stroke_unit", False),
        "specialties": best.get("specialties", []),
        "matched_for_condition": condition or "general",
    }