/**
 * app/utils/heartRateRules.js
 * Age-adjusted resting heart rate ranges, clinical screening categories,
 * Borderline/Upper-Normal (90–100 BPM), and exercise zones (220 - age).
 *
 * Mirrors backend/heart_rate_rules.py. Screening prototype only.
 */

export function getAgeRestingInfo(ageYears) {
  const age = Number(ageYears);
  if (!Number.isFinite(age) || ageYears === null || ageYears === undefined || ageYears === "") {
    return { ageGroup: "Teen / Adult (13+ yrs)", min: 60, max: 100, isPediatric: false };
  }
  if (age < 1 / 12) return { ageGroup: "Newborn (0–1 mo)", min: 100, max: 205, isPediatric: true };
  if (age < 1) return { ageGroup: "Infant (1–12 mo)", min: 100, max: 180, isPediatric: true };
  if (age < 3) return { ageGroup: "Toddler (1–3 yrs)", min: 98, max: 140, isPediatric: true };
  if (age < 5) return { ageGroup: "Preschooler (3–5 yrs)", min: 80, max: 120, isPediatric: true };
  if (age < 13) return { ageGroup: "School-age (5–12 yrs)", min: 75, max: 118, isPediatric: true };
  return { ageGroup: "Teen / Adult (13+ yrs)", min: 60, max: 100, isPediatric: false };
}

export function getExerciseZones(ageYears) {
  const age = Number(ageYears);
  if (!Number.isFinite(age) || age < 5 || age > 120) return null;
  const maxHr = Math.round(220 - age);
  return {
    maxHr,
    modMin: Math.round(maxHr * 0.5),
    modMax: Math.round(maxHr * 0.7),
    vigMin: Math.round(maxHr * 0.7),
    vigMax: Math.round(maxHr * 0.85),
  };
}

export function evaluateHeartRate(heartRate, ageYears = null) {
  const ageInfo = getAgeRestingInfo(ageYears);
  if (heartRate <= 0) {
    return {
      tier: "NONE",
      score: 0,
      label: "⚪ WAITING FOR FINGER TOUCH",
      color: "#64748b",
      desc: "Sensor Standby / Awaiting Contact",
      plan: "Cover the green optical light completely with your fingertip. Keep relaxed and still.",
      isCriticalAlert: false,
    };
  }

  if (ageInfo.isPediatric) {
    const lowCrit = Math.max(35, ageInfo.min - 20);
    const highCrit = ageInfo.max + 25;
    if (heartRate < lowCrit) {
      return {
        tier: "CRITICAL",
        score: 92,
        label: `🚨 CRITICAL: VERY LOW (${ageInfo.ageGroup})`,
        color: "#dc2626",
        desc: `Below normal ${ageInfo.ageGroup} resting range (${ageInfo.min}–${ageInfo.max} BPM).`,
        plan: "Seek urgent medical evaluation, especially if symptomatic.",
        isCriticalAlert: true,
      };
    }
    if (heartRate < ageInfo.min) {
      return {
        tier: "MEDIUM",
        score: 30,
        label: `🟡 LOW FOR AGE (${ageInfo.min}–${ageInfo.max} BPM)`,
        color: "#f59e0b",
        desc: `Below expected resting range for ${ageInfo.ageGroup}.`,
        plan: "Recheck at rest and consult a pediatrician if persistent or symptomatic.",
        isCriticalAlert: false,
      };
    }
    if (heartRate <= ageInfo.max) {
      return {
        tier: "LOW",
        score: 12,
        label: `🟢 NORMAL FOR ${ageInfo.ageGroup.toUpperCase()}`,
        color: "#10b981",
        desc: `Within normal resting range (${ageInfo.min}–${ageInfo.max} BPM).`,
        plan: "Healthy resting range for age. Continue standard monitoring.",
        isCriticalAlert: false,
      };
    }
    if (heartRate <= highCrit) {
      return {
        tier: "MEDIUM",
        score: 40,
        label: `🟡 HIGH FOR AGE (${ageInfo.min}–${ageInfo.max} BPM)`,
        color: "#f59e0b",
        desc: `Above normal ${ageInfo.ageGroup} range — may reflect activity, crying, or fever.`,
        plan: "Rest calmly and recheck in 5 minutes; see a doctor if fever or distress is present.",
        isCriticalAlert: false,
      };
    }
    return {
      tier: "CRITICAL",
      score: 90,
      label: `🚨 HIGH RISK (${ageInfo.ageGroup})`,
      color: "#dc2626",
      desc: `Significantly above ${ageInfo.ageGroup} resting range (${ageInfo.min}–${ageInfo.max} BPM).`,
      plan: "Seek prompt medical care if resting and persistent.",
      isCriticalAlert: true,
    };
  }

  // Teens & Adults (13+ yrs)
  if (heartRate < 40) {
    return {
      tier: "CRITICAL",
      score: 92,
      label: "🚨 HIGH RISK: SEVERE BRADYCARDIA (<40)",
      color: "#dc2626",
      desc: "Dangerous low resting pulse! Imminent cardiac collapse / heart block warning.",
      plan: "If dizzy, faint, or short of breath, lie flat and seek immediate emergency care (112 / 108).",
      isCriticalAlert: true,
    };
  }
  if (heartRate < 50) {
    return {
      tier: "HIGH",
      score: 58,
      label: "🟠 LOW / HIGH RISK IF SYMPTOMATIC (40–49)",
      color: "#ea580c",
      desc: "Below 50 BPM. May occur during sleep or in athletes; high risk if dizzy or fatigued.",
      plan: "Check for fatigue, dizziness, or fainting. Non-athletes should consult a doctor promptly.",
      isCriticalAlert: false,
    };
  }
  if (heartRate < 60) {
    return {
      tier: "MEDIUM",
      score: 28,
      label: "🟡 LOW (BRADYCARDIA: 50–59 BPM)",
      color: "#f59e0b",
      desc: "Often healthy for athletes or during sleep. Warrants review if consistently low with symptoms.",
      plan: "Sit comfortably, stay hydrated and warm, and monitor for dizziness or fatigue.",
      isCriticalAlert: false,
    };
  }
  if (heartRate < 90) {
    return {
      tier: "LOW",
      score: 12,
      label: "🟢 NORMAL: HEALTHY RESTING (60–89 BPM)",
      color: "#10b981",
      desc: "Optimal comfortable resting heart rate within standard adult 60–100 BPM range.",
      plan: "Heart function is in the healthy resting range. Continue standard monitoring.",
      isCriticalAlert: false,
    };
  }
  if (heartRate <= 100) {
    return {
      tier: "LOW",
      score: 22,
      label: "🟡 BORDERLINE / UPPER-NORMAL (90–100 BPM)",
      color: "#eab308",
      desc: "Still within normal clinical range, but upper end may reflect stress, dehydration, caffeine, or poor sleep.",
      plan: "Rest, hydrate, reduce caffeine/stress, and recheck if consistently near 90–100 BPM at rest.",
      isCriticalAlert: false,
    };
  }
  if (heartRate <= 120) {
    return {
      tier: "MEDIUM",
      score: 38,
      label: "🟡 HIGH (TACHYCARDIA: 101–120 BPM)",
      color: "#f59e0b",
      desc: "Elevated for a resting adult. May be triggered by fever, anxiety, anemia, or thyroid issues.",
      plan: "Sit down, breathe slowly, hydrate, avoid caffeine, and re-check in 5 mins.",
      isCriticalAlert: false,
    };
  }
  if (heartRate <= 140) {
    return {
      tier: "HIGH",
      score: 68,
      label: "🟠 HIGH RISK / DANGEROUS (121–140 BPM)",
      color: "#ea580c",
      desc: "High resting heart rate without exercise requires prompt medical care.",
      plan: "Stop physical activity immediately. Sit down, loosen tight collar, and alert family contacts.",
      isCriticalAlert: true,
    };
  }
  return {
    tier: "CRITICAL",
    score: 95,
    label: "🚨 HIGH RISK / DANGEROUS (>140 BPM)",
    color: "#dc2626",
    desc: "Severe tachycardia (>140 BPM) at rest! Immediate medical evaluation required.",
    plan: "ACT IMMEDIATELY: Seek emergency care (112 / 108) especially with chest pain or breathlessness.",
    isCriticalAlert: true,
  };
}

export function build60MinSummaryFromHistory(history, patientId, ageYears = null) {
  const ageInfo = getAgeRestingInfo(ageYears);
  const zones = getExerciseZones(ageYears);
  const counts = { normal: 0, borderline: 0, low: 0, elevated: 0, high_risk: 0, critical: 0 };

  const cutoffMs = Date.now() - 60 * 60 * 1000;
  const recent = (Array.isArray(history) ? history : []).filter((r) => {
    const bpm = Math.round(Number(r?.bpm || 0));
    if (bpm < 35 || bpm > 200) return false;
    if (!r?.timestamp) return true;
    const rawTs = String(r.timestamp);
    // Backend stores UTC ISO strings without trailing 'Z'
    const tsMs = Date.parse(rawTs.endsWith("Z") || rawTs.includes("+") ? rawTs : `${rawTs}Z`);
    return Number.isFinite(tsMs) ? tsMs >= cutoffMs : true;
  });

  if (recent.length === 0) {
    return {
      patient_id: patientId,
      window_minutes: 60,
      has_data: false,
      reading_count: 0,
      avg_bpm: 0,
      min_bpm: 0,
      max_bpm: 0,
      counts,
      category: "No readings in last 60 min",
      tier: "NONE",
      color: "#64748b",
      clinical_note: "No validated BPM readings recorded in the last 60 minutes. Place your finger gently on the sensor to record live readings.",
      age_group: ageInfo.ageGroup,
      normal_min_bpm: ageInfo.min,
      normal_max_bpm: ageInfo.max,
      exercise_zones: zones,
    };
  }

  const bpms = recent.map((r) => Math.round(Number(r.bpm)));
  let sum = 0;
  let minBpm = bpms[0];
  let maxBpm = bpms[0];

  for (const b of bpms) {
    sum += b;
    if (b < minBpm) minBpm = b;
    if (b > maxBpm) maxBpm = b;
    if (ageInfo.isPediatric) {
      if (b < Math.max(35, ageInfo.min - 20)) counts.critical += 1;
      else if (b < ageInfo.min) counts.low += 1;
      else if (b <= ageInfo.max) counts.normal += 1;
      else if (b <= ageInfo.max + 25) counts.elevated += 1;
      else counts.critical += 1;
    } else if (b < 40) counts.critical += 1;
    else if (b < 50) counts.high_risk += 1;
    else if (b < 60) counts.low += 1;
    else if (b < 90) counts.normal += 1;
    else if (b <= 100) counts.borderline += 1;
    else if (b <= 120) counts.elevated += 1;
    else if (b <= 140) counts.high_risk += 1;
    else counts.critical += 1;
  }

  const sorted = [...bpms].sort((a, b) => a - b);
  const core = sorted.length >= 5
    ? sorted.slice(Math.max(1, Math.floor(sorted.length * 0.1)), -Math.max(1, Math.floor(sorted.length * 0.1)))
    : sorted;
  const avgCore = core.length > 0 ? core : sorted;
  const avgBpm = Math.round(avgCore.reduce((acc, v) => acc + v, 0) / avgCore.length);
  const evalAvg = evaluateHeartRate(avgBpm, ageYears);
  let tier = "NORMAL";
  let color = evalAvg.color || "#10b981";
  if (!ageInfo.isPediatric && avgBpm >= 90 && avgBpm <= 100) {
    tier = "BORDERLINE";
    color = "#eab308";
  } else if (evalAvg.tier === "LOW") {
    tier = "NORMAL";
  } else if (evalAvg.tier === "MEDIUM") {
    tier = "MODERATE";
  } else if (evalAvg.tier === "HIGH") {
    tier = "HIGH";
  } else if (evalAvg.tier === "CRITICAL") {
    tier = "CRITICAL";
  }

  return {
    patient_id: patientId,
    window_minutes: 60,
    has_data: true,
    reading_count: bpms.length,
    avg_bpm: avgBpm,
    min_bpm: minBpm,
    max_bpm: maxBpm,
    counts,
    category: evalAvg.label,
    tier,
    color,
    clinical_note: evalAvg.desc,
    age_group: ageInfo.ageGroup,
    normal_min_bpm: ageInfo.min,
    normal_max_bpm: ageInfo.max,
    exercise_zones: zones,
  };
}
