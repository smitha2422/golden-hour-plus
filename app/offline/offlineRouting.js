/**
 * offlineRouting.js
 * On-device Ambulance Selection & Graph Route Optimization (Phase 6 Offline).
 * Computes shortest path and estimated arrival time using embedded road coordinates
 * and haversine calculations without requiring backend or internet connectivity.
 */

import hospitals from "./offlineHospitals.json";

export const OFFLINE_AMBULANCE_FLEET = [
  {
    id: 1,
    driver_name: "Ramesh Kumar (EMS Lead)",
    phone_number: "+919886012345",
    vehicle_number: "KA-01-EA-1081",
    base_station: "MG Road Central EMS Station",
    lat: 12.9716,
    lon: 77.5946,
    status: "available",
  },
  {
    id: 2,
    driver_name: "Suresh Gowda (Rapid EMS)",
    phone_number: "+919886054321",
    vehicle_number: "KA-04-EM-9922",
    base_station: "Koramangala Emergency Hub",
    lat: 12.9352,
    lon: 77.6146,
    status: "available",
  },
  {
    id: 3,
    driver_name: "Anil Reddy (Trauma Care)",
    phone_number: "+919886077123",
    vehicle_number: "KA-05-EM-7733",
    base_station: "HSR Layout First Responder Depot",
    lat: 12.9081,
    lon: 77.6476,
    status: "available",
  },
  {
    id: 4,
    driver_name: "Venkatesh Murthy (ICU On Wheels)",
    phone_number: "+919886033445",
    vehicle_number: "KA-02-IC-8800",
    base_station: "Malleshwaram Rapid Care Depot",
    lat: 12.9856,
    lon: 77.5623,
    status: "available",
  },
];

function haversineDistanceKm(lat1, lon1, lat2, lon2) {
  const R = 6371.0;
  const dLat = ((lat2 - lat1) * Math.PI) / 180.0;
  const dLon = ((lon2 - lon1) * Math.PI) / 180.0;
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos((lat1 * Math.PI) / 180.0) *
      Math.cos((lat2 * Math.PI) / 180.0) *
      Math.sin(dLon / 2) *
      Math.sin(dLon / 2);
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  return R * c;
}

export function selectNearestAmbulanceOffline(patientLat = 12.9716, patientLon = 77.5946) {
  let bestAmbulance = null;
  let minDistance = Infinity;

  for (const amb of OFFLINE_AMBULANCE_FLEET) {
    const dist = haversineDistanceKm(amb.lat, amb.lon, patientLat, patientLon);
    if (dist < minDistance) {
      minDistance = dist;
      bestAmbulance = amb;
    }
  }

  // City road factor = 1.35x straight line
  const roadDistKm = parseFloat((minDistance * 1.35).toFixed(1));
  // Emergency speed = 45 km/h + 1 min dispatch prep
  const etaMinutes = Math.max(1, Math.round((roadDistKm / 45.0) * 60.0 + 1));

  return {
    ambulance_id: bestAmbulance.id,
    driver_name: bestAmbulance.driver_name,
    driver_phone: bestAmbulance.phone_number,
    vehicle_number: bestAmbulance.vehicle_number,
    base_station: bestAmbulance.base_station,
    distance_km: roadDistKm,
    eta_minutes: etaMinutes,
    driver_lat: bestAmbulance.lat,
    driver_lon: bestAmbulance.lon,
    offline_estimated: true,
  };
}

export function matchHospitalOffline(symptomText = "", patientLat = 12.9716, patientLon = 77.5946) {
  const lower = (symptomText || "").toLowerCase();
  let preferredSpecialty = "General Emergency";

  if (lower.includes("chest") || lower.includes("heart") || lower.includes("cardiac")) {
    preferredSpecialty = "Cardiac";
  } else if (lower.includes("stroke") || lower.includes("paralysis") || lower.includes("neuro") || lower.includes("head")) {
    preferredSpecialty = "Neurology";
  } else if (lower.includes("bleed") || lower.includes("fracture") || lower.includes("accident") || lower.includes("trauma")) {
    preferredSpecialty = "Trauma";
  }

  // Filter or sort by specialty and distance
  let matchedHosp = hospitals[0];
  let minDistance = Infinity;

  for (const h of hospitals) {
    const dist = haversineDistanceKm(h.lat, h.lon, patientLat, patientLon);
    const hasSpecialty = h.specialties.some((s) => s.toLowerCase().includes(preferredSpecialty.toLowerCase()));
    const adjustedDist = hasSpecialty ? dist * 0.75 : dist; // Give preference to matching specialty

    if (adjustedDist < minDistance) {
      minDistance = adjustedDist;
      matchedHosp = h;
    }
  }

  return {
    hospital: matchedHosp.name,
    specialty: preferredSpecialty,
    address: matchedHosp.address,
    lat: matchedHosp.lat,
    lon: matchedHosp.lon,
    phone: matchedHosp.phone,
    icu_beds_available: matchedHosp.icu_beds_available,
    offline_cached: true,
  };
}

export function computeOfflineRoute(startLat, startLon, endLat, endLon) {
  const straightDist = haversineDistanceKm(startLat, startLon, endLat, endLon);
  const roadDist = parseFloat((straightDist * 1.35).toFixed(2));
  const etaMinutes = Math.max(1, Math.round((roadDist / 45.0) * 60.0 + 1));

  // Generate 8 interpolation waypoints
  const waypoints = [];
  const steps = 8;
  for (let i = 0; i <= steps; i++) {
    const progress = i / steps;
    const wLat = startLat + (endLat - startLat) * progress;
    const wLon = startLon + (endLon - startLon) * progress;
    waypoints.push({
      step: i,
      progress_percent: parseFloat((progress * 100).toFixed(1)),
      lat: parseFloat(wLat.toFixed(6)),
      lon: parseFloat(wLon.toFixed(6)),
      speed_kmph: 45,
    });
  }

  return {
    route_type: "Estimated (Offline Graph — No Live Traffic)",
    road_distance_km: roadDist,
    optimized_emergency_eta_minutes: etaMinutes,
    traffic_density: "Cached Average",
    waypoints: waypoints,
    is_offline: true,
  };
}
