/**
 * offlineRiskEngine.js
 * On-device AI Clinical Risk Classification Engine (Phase 2 Offline).
 * Uses bundled Random Forest decision trees (risk_model_weights.json) to classify
 * symptoms and vitals directly on the mobile device with 0 network calls.
 */

import weights from "./risk_model_weights.json";

const CRITICAL_SYMPTOMS = [
  "chest pain", "cant breathe", "can't breathe", "unconscious",
  "severe bleeding", "heart attack", "stroke", "paralysis", "wheezing"
];

const MODERATE_SYMPTOMS = [
  "tooth pain", "toothache", "tooth", "teeth", "dental", "gum pain", "jaw pain", "cavity",
  "headache", "migraine", "dizziness", "fever", "nausea", "vomiting", "breathlessness",
  "stomach ache", "stomach pain", "abdominal pain", "gastric", "acid reflux", "diarrhea",
  "joint pain", "back pain", "knee pain", "bone pain", "sprain", "swelling", "muscle pain",
  "ear pain", "earache", "sore throat", "throat pain", "sinus", "cough",
  "skin rash", "rash", "itching", "eye pain", "eye infection"
];

const ALL_SYMPTOMS_ORDER = [
  "chest pain", "cant breathe", "unconscious", "severe bleeding",
  "tooth pain", "ear pain", "stomach pain", "joint pain", "back pain",
  "dizziness", "fever", "headache", "nausea", "breathlessness",
  "mild cough", "sore throat", "tiredness", "minor cut", "skin rash"
];

function calculateSeverityScore(symptomText = "") {
  const lower = (symptomText || "").toLowerCase().trim();
  for (let i = 0; i < ALL_SYMPTOMS_ORDER.length; i++) {
    if (lower.includes(ALL_SYMPTOMS_ORDER[i])) {
      return i / ALL_SYMPTOMS_ORDER.length;
    }
  }
  return 0.5;
}

function evaluateSingleTree(tree, features) {
  let node = 0;
  while (tree.children_left[node] !== -1 && tree.children_right[node] !== -1) {
    const featIdx = tree.feature[node];
    const threshold = tree.threshold[node];
    const val = features[featIdx];

    if (val <= threshold) {
      node = tree.children_left[node];
    } else {
      node = tree.children_right[node];
    }
  }
  // Return class distribution at leaf
  const classProbs = tree.value[node][0];
  return classProbs;
}

export function classifyRiskOffline(age = 30, heartRate = 80, symptomText = "") {
  const lower = (symptomText || "").toLowerCase().trim();

  // 1. Hard Safety Rule (Immediate Life-Threatening Override)
  if (CRITICAL_SYMPTOMS.some((k) => lower.includes(k))) {
    return {
      risk_tier: "Critical",
      confidence: 0.99,
      method: "On-Device Rule Override (Critical Safety Trigger)",
      offline: true,
    };
  }

  // 2. Moderate Symptoms Rule
  if (MODERATE_SYMPTOMS.some((k) => lower.includes(k)) || (heartRate && heartRate > 105)) {
    return {
      risk_tier: "Moderate",
      confidence: 0.95,
      method: "On-Device Clinical Symptom Matcher",
      offline: true,
    };
  }

  // 3. Evaluate On-Device Random Forest Decision Trees
  try {
    const severityScore = calculateSeverityScore(symptomText);
    const features = [age, heartRate || 80, severityScore];

    const totalVotes = [0, 0, 0]; // [Low, Moderate, Critical]
    const trees = weights.trees || [];

    for (const tree of trees) {
      const probs = evaluateSingleTree(tree, features);
      const predictedClass = probs.indexOf(Math.max(...probs));
      totalVotes[predictedClass]++;
    }

    const winnerClassIdx = totalVotes.indexOf(Math.max(...totalVotes));
    const classes = weights.classes || ["Low", "Moderate", "Critical"];
    const riskTier = classes[winnerClassIdx] || "Moderate";
    const confidence = totalVotes[winnerClassIdx] / (trees.length || 1);

    return {
      risk_tier: riskTier,
      confidence: parseFloat(confidence.toFixed(2)),
      method: `On-Device Random Forest (${trees.length} Trees)`,
      offline: true,
    };
  } catch (err) {
    console.warn("Offline tree evaluation fallback:", err.message);
    return {
      risk_tier: "Moderate",
      confidence: 0.85,
      method: "On-Device Safe Fallback",
      offline: true,
    };
  }
}
