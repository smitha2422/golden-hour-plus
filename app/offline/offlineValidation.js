/**
 * offlineValidation.js
 * On-device Pre-Dispatch Validation Layer (Phase 3 Offline).
 * Filters out false alarms (e.g. exercise spikes) without requiring cloud server validation.
 */

const REAL_SYMPTOMS = new Set([
  "chest pain", "dizziness", "breathlessness", "cant breathe", "can't breathe",
  "unconscious", "stroke", "paralysis", "bleeding", "fainting", "seizure",
  "heart attack", "cardiac", "wheezing"
]);

export function validateBeforeEscalationOffline(readings = [], recentActivity = false, symptomText = "") {
  const lower = (symptomText || "").toLowerCase();
  const hasRealSymptom = Array.from(REAL_SYMPTOMS).some((s) => lower.includes(s));

  const validReadings = readings.filter((r) => r != null && !isNaN(r));
  const activeReadings = validReadings.length > 0 ? validReadings : [80];

  const last3 = activeReadings.slice(-3);
  const isSustained = last3.every((r) => r > 120);
  const isErratic = last3.length > 1 ? (Math.max(...last3) - Math.min(...last3)) > 25 : false;

  // 1. If recent exercise/activity and no real acute symptom, filter as exercise exertion
  if (recentActivity && !hasRealSymptom) {
    return false;
  }

  // 2. Suspicious irregular arrhythmia or acute clinical symptom -> Confirm Escalation
  if (isErratic || hasRealSymptom) {
    return true;
  }

  // 3. Sustained high heart rate with no activity explanation -> Escalate
  if (isSustained && !recentActivity) {
    return true;
  }

  return false;
}
