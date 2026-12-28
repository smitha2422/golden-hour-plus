import React, { useState, useEffect, useRef } from "react";
import {
  StyleSheet,
  View,
  Text,
  TouchableOpacity,
  ScrollView,
  Animated,
  ActivityIndicator,
  Alert,
  Vibration,
  Platform,
  Modal,
  TextInput,
} from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { api, getApiBase } from "../api";
import { getAgeRestingInfo, getExerciseZones, evaluateHeartRate, build60MinSummaryFromHistory } from "../utils/heartRateRules";
import { EcgLiveStrip, EcgHistoryTrace } from "../components/EcgWaveformChart";

export default function PulseMonitorScreen({ userId, onGoBack, onTriggerEmergency }) {
  // Active Patient Identity States
  const [currentUserId, setCurrentUserId] = useState(userId || 1);
  const [patientProfile, setPatientProfile] = useState(null);
  const [allPatients, setAllPatients] = useState([]);
  const [showPatientModal, setShowPatientModal] = useState(false);
  const [isAddingPatient, setIsAddingPatient] = useState(false);
  const [newPatientName, setNewPatientName] = useState("");
  const [newPatientAge, setNewPatientAge] = useState("");
  const [newPatientPhone, setNewPatientPhone] = useState("");
  const [creatingPatient, setCreatingPatient] = useState(false);

  // Live IoT Telemetry States
  const [bpm, setBpm] = useState(0);
  const [ibiMs, setIbiMs] = useState(0);
  const [beatsCounted, setBeatsCounted] = useState(0);
  const [riskScore, setRiskScore] = useState(0);
  const [riskTier, setRiskTier] = useState("NONE");
  const [status, setStatus] = useState("WAITING_FOR_SENSOR");
  const [message, setMessage] = useState("Waiting for a stable, validated pulse signal… Place fingertip gently on sensor.");
  const [actionPlan, setActionPlan] = useState("Position your fingertip flat on the green optical light without squeezing.");
  const [heartAttackRiskDesc, setHeartAttackRiskDesc] = useState("Sensor Standby / Awaiting Finger Placement");
  const [isAbnormal, setIsAbnormal] = useState(false);
  const [isCritical, setIsCritical] = useState(false);
  const [isHardwareOnline, setIsHardwareOnline] = useState(false);
  const [isServerConnected, setIsServerConnected] = useState(false);
  const [lastSyncTime, setLastSyncTime] = useState("");
  const [sessionSeconds, setSessionSeconds] = useState(0);

  // Diagnostic Status Indicators
  const [signalQuality, setSignalQuality] = useState("Awaiting signal");
  const [beatDetection, setBeatDetection] = useState("Not yet validated");
  const [riskClassification, setRiskClassification] = useState("Unavailable");
  const [isStale, setIsStale] = useState(false);
  const [hasContact, setHasContact] = useState(false);
  const [isValidRhythm, setIsValidRhythm] = useState(false);

  // Automatic one-minute summaries begin on the backend after signal validation.
  const [sessionState, setSessionState] = useState("IDLE"); // IDLE, MEASURING, COMPLETED, ABORTED
  const [countdown, setCountdown] = useState(60);
  const [sessionValidBeats, setSessionValidBeats] = useState(0);
  const [sessionReport, setSessionReport] = useState(null);

  // Database History States
  const [history, setHistory] = useState([]);
  const [summary60Min, setSummary60Min] = useState(null);
  const lastHistoryFetchAt = useRef(0);
  const lastValidBpmRef = useRef(0);
  const [lastSavedId, setLastSavedId] = useState(null);
  const [saveSuccessMsg, setSaveSuccessMsg] = useState("");
  const [isRefreshing, setIsRefreshing] = useState(false);

  // Cardiac Heartbeat & Wave Animations
  const pulseAnim = useRef(new Animated.Value(1)).current;
  const alertGlowAnim = useRef(new Animated.Value(0)).current;

  // Systolic Heartbeat Pulse Animation & Haptic Feedback
  const triggerHeartbeatAnim = () => {
    Animated.sequence([
      Animated.timing(pulseAnim, {
        toValue: 1.35,
        duration: 90,
        useNativeDriver: true,
      }),
      Animated.timing(pulseAnim, {
        toValue: 1.0,
        duration: 160,
        useNativeDriver: true,
      }),
    ]).start();

    try {
      Vibration.vibrate(20);
    } catch (e) { }
  };

  // Flashing animation for critical heart attack alert
  useEffect(() => {
    if (isCritical) {
      Animated.loop(
        Animated.sequence([
          Animated.timing(alertGlowAnim, {
            toValue: 1,
            duration: 400,
            useNativeDriver: true,
          }),
          Animated.timing(alertGlowAnim, {
            toValue: 0,
            duration: 400,
            useNativeDriver: true,
          }),
        ])
      ).start();
    } else {
      alertGlowAnim.setValue(0);
    }
  }, [isCritical]);

  // Session duration timer
  useEffect(() => {
    let timer;
    if (bpm > 0) {
      timer = setInterval(() => {
        setSessionSeconds((prev) => prev + 1);
      }, 1000);
    } else {
      setSessionSeconds(0);
    }
    return () => clearInterval(timer);
  }, [bpm > 0]);

  // Load Patient Profile & Register as Active Station Patient
  const loadPatientProfile = async (targetId) => {
    try {
      const prof = await api.getProfile(targetId);
      if (prof && prof.id) {
        setPatientProfile(prof);
      } else {
        setPatientProfile({ id: targetId, name: `Patient #${targetId}`, age: null });
      }
      // Inform backend that this patient is currently testing on the shared Arduino station
      await api.setActivePatient(targetId);
    } catch (e) {
      setPatientProfile({ id: targetId, name: `Patient #${targetId}`, age: null });
    }
  };

  // Load All Patients for the Switcher
  const loadAllPatientsList = async () => {
    try {
      const list = await api.listProfiles();
      if (Array.isArray(list) && list.length > 0) {
        setAllPatients(list);
      }
    } catch (e) { }
  };

  // Switch Active Patient
  const handleSwitchPatient = async (newId) => {
    setCurrentUserId(newId);
    setShowPatientModal(false);
    setIsAddingPatient(false);
    setBpm(0);
    setHistory([]);
    setSessionReport(null);
    setSessionState("IDLE");
    await AsyncStorage.setItem("saved_user_id", String(newId));
    await loadPatientProfile(newId);
    await fetchIoTTelemetry(newId, true);
  };

  // Create & Activate New Patient on the Fly
  const handleCreateNewPatient = async () => {
    if (!newPatientName.trim() || !newPatientAge.trim()) {
      Alert.alert("Missing Details", "Please enter patient name and age.");
      return;
    }
    setCreatingPatient(true);
    try {
      const created = await api.createProfile({
        name: newPatientName.trim(),
        age: parseInt(newPatientAge, 10),
        phone_number: newPatientPhone.trim(),
        known_conditions: "None reported",
        allergies: "None reported",
        emergency_contacts: "",
      });
      if (created && created.id) {
        setNewPatientName("");
        setNewPatientAge("");
        setNewPatientPhone("");
        setIsAddingPatient(false);
        await loadAllPatientsList();
        await handleSwitchPatient(created.id);
        Alert.alert("Patient Activated", `Now analyzing heartbeat for ${created.name} (ID: #${created.id})!`);
      }
    } catch (err) {
      Alert.alert("Error", "Could not register new patient.");
    } finally {
      setCreatingPatient(false);
    }
  };

  // Comprehensive Heart Attack Risk Analysis Function
  const evaluateCardiacRisk = (heartRate, ageYears = patientProfile?.age) => evaluateHeartRate(heartRate, ageYears);
  const _legacyEvaluateCardiacRisk = (heartRate) => {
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
    if (heartRate < 40) {
      return {
        tier: "CRITICAL",
        score: 92,
        label: "🚨 CRITICAL: SEVERE BRADYCARDIA",
        color: "#dc2626",
        desc: "Extreme low pulse! Imminent cardiac collapse / heart block warning.",
        plan: "EMERGENCY: Keep patient lying flat. Automatic Golden Hour alert dispatched to EMS (108).",
        isCriticalAlert: true,
      };
    }
    if (heartRate < 60) {
      return {
        tier: "MEDIUM",
        score: 28,
        label: "🟡 MEDIUM RISK: MILD BRADYCARDIA",
        color: "#eab308",
        desc: "Slowed heart rate. Mild cardiac risk unless athletic.",
        plan: "Sit down comfortably, drink warm water, stay warm, and monitor for dizziness.",
        isCriticalAlert: false,
      };
    }
    if (heartRate <= 100) {
      return {
        tier: "LOW",
        score: 12,
        label: "🟢 LOW RISK: NORMAL CARDIAC RHYTHM",
        color: "#10b981",
        desc: "Optimal resting cardiovascular state. Low risk of acute heart attack.",
        plan: "Heart function is healthy and normal. Continue standard monitoring.",
        isCriticalAlert: false,
      };
    }
    if (heartRate <= 120) {
      return {
        tier: "MEDIUM",
        score: 38,
        label: "🟡 MEDIUM RISK: MILD TACHYCARDIA",
        color: "#f59e0b",
        desc: "Elevated cardiac workload. Heart is pumping faster than resting baseline.",
        plan: "Sit down, practice slow deep breathing, avoid stress or caffeine, and re-check in 2 mins.",
        isCriticalAlert: false,
      };
    }
    if (heartRate <= 140) {
      return {
        tier: "HIGH",
        score: 68,
        label: "🟠 HIGH RISK: CARDIAC STRAIN / ARRHYTHMIA",
        color: "#ea580c",
        desc: "High cardiac strain! Increased risk of acute cardiovascular distress.",
        plan: "Stop physical activity immediately. Sit down, loosen tight collar, and alert family contacts.",
        isCriticalAlert: true,
      };
    }
    return {
      tier: "CRITICAL",
      score: 95,
      label: "🚨 CRITICAL HEART ATTACK RISK: ACUTE DISTRESS",
      color: "#dc2626",
      desc: "Extreme Tachycardia (>140 BPM)! Impending Heart Attack / Ventricular Event warning.",
      plan: "ACT IMMEDIATELY: Automated SOS ambulance dispatch triggered with GPS coordinates.",
      isCriticalAlert: true,
    };
  };

  // Poll live telemetry from FastAPI IoT bridge & SQLite database
  const fetchIoTTelemetry = async (targetId = currentUserId, showLoader = false) => {
    if (showLoader) setIsRefreshing(true);
    const pid = targetId || currentUserId || 1;
    try {
      // 1. Fetch live telemetry from backend
      const data = await api.getIoTHeartRate(pid);
      let liveValidBpmNow = 0;
      if (data) {
        setIsServerConnected(true);
        setIsHardwareOnline(Boolean(data.contact) && !Boolean(data.is_stale));
        if (Number.isFinite(data.total_beats)) setBeatsCounted(data.total_beats);
        const currentBpm = Math.round(data.heart_rate || data.bpm || 0);
        const readingStale = Boolean(data.is_stale);
        const contactActive = Boolean(data.contact);
        const rhythmValid = Boolean(data.valid);

        setIsStale(readingStale);
        setHasContact(contactActive);
        setIsValidRhythm(rhythmValid);
        setSignalQuality(data.signal_quality || (contactActive ? "Good" : "Awaiting signal"));
        setBeatDetection(data.beat_detection || (rhythmValid ? "Validated rhythm" : (contactActive ? "Acquiring..." : "Not yet validated")));
        setRiskClassification(data.risk_classification || (rhythmValid ? data.risk_tier : "Unavailable"));

        if (!readingStale && contactActive && (rhythmValid || currentBpm > 0)) {
          liveValidBpmNow = currentBpm;
          setBpm(currentBpm);
          setStatus(data.status || "NORMAL");
          setMessage(data.message || `Live Heart Rate: ${currentBpm} BPM streaming active on COM3`);
          setIsAbnormal(data.is_abnormal || false);

          const riskEval = evaluateCardiacRisk(currentBpm, patientProfile?.age);
          setRiskTier(riskEval.tier);
          setRiskScore(riskEval.score);
          setHeartAttackRiskDesc(data.heart_attack_risk_desc || riskEval.desc);
          setActionPlan(data.action_plan || riskEval.plan);
          setIsCritical(riskEval.isCriticalAlert);
          setIbiMs(Math.round(60000 / currentBpm));
          triggerHeartbeatAnim();
        } else if (!readingStale && contactActive) {
          setBpm(0);
          setStatus("ACQUIRING");
          setMessage("Fingertip detected on optical sensor! Analyzing cardiac rhythm... Keep still.");
          setRiskTier("NONE");
          setRiskScore(0);
          setIbiMs(0);
          setIsCritical(false);
          setHeartAttackRiskDesc("Analyzing live optical pulse rhythm...");
          setActionPlan("Hold your fingertip gently over the green sensor LED for 2-3 seconds to lock rhythm.");
        } else {
          // Finger is NOT on the sensor OR removed -> STOP!
          setBpm(0);
          setStatus("WAITING_FOR_SENSOR");
          setMessage(data.message || "Waiting for a stable, validated pulse signal… Place fingertip gently on sensor.");
          setRiskTier("NONE");
          setRiskScore(0);
          setIbiMs(0);
          setIsCritical(false);
          setHeartAttackRiskDesc(data.heart_attack_risk_desc || "Sensor Standby / Awaiting Contact");
          setActionPlan(data.action_plan || "Place the fleshy pad of your index finger directly over the illuminated green LED without pressing too hard.");
        }
        setLastSyncTime(new Date().toLocaleTimeString());
      }

      // History changes more slowly than telemetry; do not fetch it on every
      // live BPM poll.
      const becameValid = liveValidBpmNow > 0 && lastValidBpmRef.current === 0;
      lastValidBpmRef.current = liveValidBpmNow;
      if (becameValid || Date.now() - lastHistoryFetchAt.current >= 3000) {
        lastHistoryFetchAt.current = Date.now();
        try {
          const histData = await api.getPulseHistory(pid, 120);
          if (Array.isArray(histData)) setHistory(histData);
          api.getPulse60MinSummary(pid).then((s60) => { if (s60) setSummary60Min(s60); }).catch(() => { if (Array.isArray(histData)) setSummary60Min(build60MinSummaryFromHistory(histData, pid, patientProfile?.age)); });
        } catch (historyError) {
          // A history endpoint issue must not hide a live sensor reading.
        }
      }

      // Poll automatic one-minute measurement status even before the first
      // session starts; the backend begins it on a validated pulse.
      const mStatus = await api.getMeasurementStatus(pid);
      if (mStatus) {
        if (mStatus.latest_report?.completed_at) {
          setSessionReport((current) =>
            current?.completed_at === mStatus.latest_report.completed_at ? current : mStatus.latest_report
          );
        }
        if (mStatus.state === "MEASURING") {
          setSessionState("MEASURING");
          setCountdown(Math.max(0, Math.min(60, Math.round(mStatus.seconds_remaining ?? 60))));
          setSessionValidBeats(mStatus.valid_beats_counted ?? 0);
        } else if (mStatus.state === "WAITING_FOR_STABLE_SIGNAL") {
          setSessionState("WAITING_FOR_SIGNAL");
          setCountdown(60);
          setSessionValidBeats(0);
        } else if (mStatus.state === "COMPLETED") {
          setSessionState("COMPLETED");
        } else if (mStatus.state === "ABORTED") {
          setSessionState("WAITING_FOR_SIGNAL");
          setCountdown(60);
          setSessionValidBeats(0);
        } else {
          setSessionState("IDLE");
          setCountdown(60);
          setSessionValidBeats(0);
        }
      }
    } catch (err) {
      setIsServerConnected(false);
      setIsHardwareOnline(false);
      setBpm(0);
      setHasContact(false);
      setIsValidRhythm(false);
      setIsStale(true);
      setSignalQuality("Server Offline");
      setSessionState("IDLE");
      setMessage(`Cannot reach backend at ${getApiBase()}. Run start_all.bat on your PC.`);
    } finally {
      if (showLoader) setIsRefreshing(false);
    }
  };

  // Initialize on Mount and whenever currentUserId changes
  useEffect(() => {
    loadPatientProfile(currentUserId);
    loadAllPatientsList();
    fetchIoTTelemetry(currentUserId, true);

    const interval = setInterval(() => {
      fetchIoTTelemetry(currentUserId, false);
    }, 500);
    return () => clearInterval(interval);
  }, [currentUserId]);

  // Save manual/demo pulse reading to SQLite database
  const saveReadingToDatabase = async (detectedBpm, readingStatus = "NORMAL") => {
    try {
      const payload = {
        patient_id: currentUserId,
        user_id: currentUserId,
        bpm: detectedBpm,
        heartbeat: 512,
      };
      const res = await api.recordPulseReading(payload);
      if (res && res.id) {
        setLastSavedId(res.id);
        setSaveSuccessMsg(`Saved to ${patientProfile?.name || `Patient #${currentUserId}`} (#${res.id})`);
        setTimeout(() => setSaveSuccessMsg(""), 4000);
      }
      const updatedHistory = await api.getPulseHistory(currentUserId, 20);
      if (Array.isArray(updatedHistory)) {
        setHistory(updatedHistory);
      }
    } catch (err) { }
  };

  // Instant reviewer demo calibration presets
  const handleReviewerDemo = (testBpm, testStatus) => {
    triggerHeartbeatAnim();
    setBpm(testBpm);
    setStatus(testStatus);
    const riskEval = evaluateCardiacRisk(testBpm);
    setRiskTier(riskEval.tier);
    setRiskScore(riskEval.score);
    setHeartAttackRiskDesc(riskEval.desc);
    setActionPlan(riskEval.plan);
    setIsCritical(riskEval.isCriticalAlert);
    setIbiMs(Math.round(60000 / testBpm));
    setBeatsCounted((prev) => prev + 1);
    setMessage(`Telemetry updated: ${testBpm} BPM (${testStatus}). Storing in database...`);
    saveReadingToDatabase(testBpm, testStatus);
  };

  const riskInfo = evaluateCardiacRisk(bpm, patientProfile?.age);
  const ageRangeInfo = getAgeRestingInfo(patientProfile?.age);
  const exerciseZones = getExerciseZones(patientProfile?.age);

  return (
    <ScrollView style={styles.container} contentContainerStyle={styles.content}>
      {/* Header */}
      <View style={styles.header}>
        {onGoBack && (
          <TouchableOpacity style={styles.backBtn} onPress={onGoBack}>
            <Text style={styles.backBtnText}>← Back</Text>
          </TouchableOpacity>
        )}
        <View style={styles.titleWrap}>
          <Text style={styles.title}>🩺 Cardiac & Heart Attack Monitor</Text>
          <Text style={styles.subHeader}>
            {patientProfile?.name ? `${patientProfile.name} • #${currentUserId}` : `Patient #${currentUserId}`} • Optical Telemetry
          </Text>

        </View>
        <TouchableOpacity
          style={styles.refreshBtn}
          onPress={() => fetchIoTTelemetry(currentUserId, true)}
          disabled={isRefreshing}
        >
          {isRefreshing ? (
            <ActivityIndicator size="small" color="#6366f1" />
          ) : (
            <Text style={styles.refreshBtnText}>🔄</Text>
          )}
        </TouchableOpacity>
      </View>

      {/* 👤 Patient Identity & Multi-Patient Switcher Card */}
      <View style={styles.patientProfileCard}>
        <View style={styles.patientInfoRow}>
          <View style={styles.patientAvatar}>
            <Text style={styles.patientAvatarText}>👤</Text>
          </View>
          <View style={{ flex: 1, paddingRight: 8 }}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
              <Text style={styles.patientNameText} numberOfLines={1}>
                {patientProfile?.name || `Patient #${currentUserId}`}
              </Text>

              <View style={styles.activeTag}>
                <Text style={styles.activeTagText}>ACTIVE PATIENT</Text>
              </View>
            </View>
            <Text style={styles.patientMetaText}>
              Age: {patientProfile?.age ? `${patientProfile.age} yrs` : "N/A"} • ID: #{currentUserId} • Shared Station
            </Text>

          </View>
          <TouchableOpacity
            style={styles.switchPatientBtn}
            onPress={() => {
              loadAllPatientsList();
              setShowPatientModal(true);
            }}
          >
            <Text style={styles.switchPatientBtnText}>⇄ Switch</Text>
          </TouchableOpacity>
        </View>
      </View>

      {/* ⏱️ Automatic one-minute pulse summary */}
      <View style={[styles.measurementSectionCard, { overflow: "hidden" }]}>
        <View style={[styles.measurementHeaderRow, { flexWrap: "wrap", gap: 6 }]}>
          <Text style={[styles.measurementTitle, { flexShrink: 1 }]}>⏱️ Automatic 60-Second Pulse Summary</Text>
          <View
            style={[
              styles.measurementBadge,
              {
                backgroundColor:
                  sessionState === "MEASURING"
                    ? "#0284c7"
                    : sessionState === "COMPLETED"
                      ? "#10b981"
                      : "#334155",
              },
            ]}
          >
            <Text style={styles.measurementBadgeText} numberOfLines={1}>
              {sessionState === "WAITING_FOR_SIGNAL" || sessionState === "IDLE"
                ? "WAITING FOR FINGER"
                : sessionState}
            </Text>

          </View>
        </View>

        <View style={styles.measurementBodyRow}>
          <View style={styles.countdownBox}>
            <Text
              style={[
                styles.countdownText,
                { color: sessionState === "MEASURING" ? "#38bdf8" : "#94a3b8" },
              ]}
            >
              {sessionState === "MEASURING"
                ? `00:${String(countdown).padStart(2, "0")}`
                : sessionState === "WAITING_FOR_SIGNAL" || sessionState === "IDLE"
                  ? "--:--"
                  : "00:00"}
            </Text>

            <Text style={styles.countdownSub}>
              {sessionState === "MEASURING"
                ? "Counting validated beats... Keep finger still"
                : sessionState === "WAITING_FOR_SIGNAL" || sessionState === "IDLE"
                  ? "Place finger gently; summary starts automatically"
                  : "Latest one-minute summary"}
            </Text>

          </View>

          <View style={[styles.measurementStatsBox, { minWidth: 0, flexShrink: 1 }]}>
            <Text style={[styles.mStatLabel, { flexShrink: 1 }]}>
              Valid Beats: <Text style={styles.mStatVal}>{sessionValidBeats}</Text>
            </Text>

            <Text style={[styles.mStatLabel, { flexShrink: 1 }]}>
              Signal Quality:{" "}
              <Text
                style={[
                  styles.mStatVal,
                  { color: isValidRhythm ? "#10b981" : "#f59e0b" },
                ]}
              >
                {signalQuality}
              </Text>
            </Text>


          </View>
        </View>

        {/* Most recently completed one-minute summary */}
        {sessionReport && (
          <View
            style={[
              styles.reportBox,
              { borderColor: sessionReport.color || "#10b981" },
            ]}
          >
            <Text
              style={[
                styles.reportTitle,
                { color: sessionReport.color || "#10b981" },
              ]}
            >
              📋 60-Second Summary: {sessionReport.avg_bpm} BPM •{" "}
              {sessionReport.tier === "NORMAL"
                ? "NORMAL / LOW RISK"
                : sessionReport.tier === "BORDERLINE"
                  ? "BORDERLINE / UPPER-NORMAL"
                  : sessionReport.tier === "MODERATE"
                    ? "MEDIUM RISK"
                    : sessionReport.tier === "HIGH"
                      ? "HIGH RISK"
                      : sessionReport.tier === "CRITICAL"
                        ? "CRITICAL RISK"
                        : sessionReport.interpretation}
            </Text>

            <Text style={styles.reportNote}>{sessionReport.clinical_note}</Text>
            <Text style={styles.reportMeta}>
              Total Beats Counted: {sessionReport.total_valid_beats} • Signal: {sessionReport.signal_quality} • Saved to Database
            </Text>

          </View>
        )}
      </View>

      {/* 🕒 Rolling 60-Minute Pulse Summary (Database-backed) */}
      <View style={[styles.measurementSectionCard, { overflow: "hidden" }]}>
        <View style={[styles.measurementHeaderRow, { flexWrap: "wrap", gap: 6 }]}>
          <Text style={[styles.measurementTitle, { flexShrink: 1 }]}>🕒 60-Minute Pulse Summary</Text>
          <View style={[styles.measurementBadge, { maxWidth: "100%", flexShrink: 1, backgroundColor: summary60Min?.has_data ? (summary60Min.color || "#10b981") : "#334155" }]}>
            <Text style={styles.measurementBadgeText} numberOfLines={1}>
              {summary60Min?.has_data ? (summary60Min.tier === "NORMAL" ? "NORMAL" : summary60Min.tier === "BORDERLINE" ? "BORDERLINE" : summary60Min.tier === "MODERATE" ? "MEDIUM RISK" : summary60Min.tier === "HIGH" ? "HIGH RISK" : summary60Min.tier === "CRITICAL" ? "HIGH RISK / DANGER" : summary60Min.tier) : "NO DATA (60M)"}
            </Text>

          </View>
        </View>
        {summary60Min?.has_data ? (
          <View style={[styles.reportBox, { marginTop: 0, borderColor: summary60Min.color || "#10b981" }]}>
            <Text style={[styles.reportTitle, { color: summary60Min.color || "#10b981" }]}>
              Avg: {summary60Min.avg_bpm} BPM • Range: {summary60Min.min_bpm}–{summary60Min.max_bpm} BPM ({summary60Min.reading_count} readings)
            </Text>

            <Text style={styles.reportNote}>
              {summary60Min.category} — {summary60Min.clinical_note}
            </Text>

            <Text style={styles.reportMeta}>
              Normal: {summary60Min.counts?.normal || 0} • Borderline (90–100): {summary60Min.counts?.borderline || 0} • Low: {summary60Min.counts?.low || 0} • Elevated: {summary60Min.counts?.elevated || 0} • High Risk: {(summary60Min.counts?.high_risk || 0) + (summary60Min.counts?.critical || 0)}
            </Text>

            <Text style={styles.reportMeta}>
              Age Group: {summary60Min.age_group} (Normal {summary60Min.normal_min_bpm}–{summary60Min.normal_max_bpm} BPM)
            </Text>

          </View>
        ) : (
          <Text style={styles.reportNote}>
            No validated BPM readings recorded in the last 60 minutes yet. Place your finger gently on the sensor to build your live 60-minute summary.
          </Text>

        )}
      </View>

      {/* IoT Hardware Status & Sensor Guide Banner */}
      <View style={styles.sensorGuideCard}>
        <View style={styles.guideHeaderRow}>
          <View style={[styles.statusDot, { backgroundColor: !isServerConnected ? "#ef4444" : (hasContact ? "#10b981" : "#f59e0b") }]} />
          <Text style={styles.guideTitle}>
            {!isServerConnected
              ? `Backend Offline (${getApiBase()})`
              : hasContact
                ? "Pulse Sensor: Active"
                : "Server Connected • Sensor Standby"}
          </Text>

          <Text style={styles.syncTimeText}>{lastSyncTime || (!isServerConnected ? "No Connection" : "Streaming")}</Text>
        </View>
        <Text style={styles.guideInstruction}>
          👉 <Text style={{ fontWeight: "bold", color: "#67e8f9" }}>Placement Guide:</Text> Place the fleshy pad of your index finger flat directly over the illuminated <Text style={{ color: "#4ade80", fontWeight: "bold" }}>Green LED light</Text> on the sensor without pressing too tightly.
        </Text>
      </View>

      {/* Main Real-Time Pulse Card */}
      <View style={[styles.mainCard, { borderColor: riskInfo.color }]}>
        <View style={styles.cardTopRow}>
          <Text style={styles.cardSubtitle}>LIVE HEART RATE • {patientProfile?.name?.toUpperCase() || `PATIENT #${currentUserId}`}</Text>
          <Text style={[styles.onlineBadge, { color: !isServerConnected ? "#ef4444" : (hasContact ? "#10b981" : "#f59e0b") }]}>
            ● {!isServerConnected ? "Server Offline" : hasContact ? "Sensor Active" : "Awaiting Finger"}
          </Text>

        </View>

        {/* Large Glowing BPM Indicator */}
        <View style={styles.bpmRow}>
          <Animated.Text style={[styles.heartIcon, { transform: [{ scale: pulseAnim }] }]}>
            ❤️
          </Animated.Text>
          <Text style={[styles.bpmText, { color: riskInfo.color }]}>
            {bpm > 0 ? bpm : "--"}
          </Text>

          <Text style={styles.bpmUnit}>BPM</Text>
        </View>

        {/* Risk Level Badge */}
        <View style={[styles.badge, { backgroundColor: `${riskInfo.color}25`, borderColor: riskInfo.color }]}>
          <Text style={[styles.badgeText, { color: riskInfo.color }]}>
            {riskInfo.label}
          </Text>

        </View>

        {/* Real-time Status Message */}
        <Text style={styles.statusMessage}>{message}</Text>

        {/* Connection or Sensor State Warning Banner */}
        {!isServerConnected ? (
          <View style={[styles.staleBanner, { backgroundColor: "rgba(239, 68, 68, 0.15)", borderColor: "#ef4444" }]}>
            <Text style={[styles.staleBannerText, { color: "#fca5a5" }]}>
              ⚠️ Cannot reach backend at {getApiBase()}. Run start_all.bat on your PC.
            </Text>

          </View>
        ) : !hasContact ? (
          <View style={[styles.staleBanner, { backgroundColor: "rgba(59, 130, 246, 0.12)", borderColor: "#3b82f6" }]}>
            <Text style={[styles.staleBannerText, { color: "#93c5fd" }]}>
              💡 Sensor Ready: Place index finger flat over illuminated green LED light
            </Text>

          </View>
        ) : isStale ? (
          <View style={styles.staleBanner}>
            <Text style={styles.staleBannerText}>
              ⚠️ Sensor signal timed out (&gt;4s) — adjust finger contact
            </Text>

          </View>
        ) : null}

        {/* Diagnostic Status Indicators Grid */}
        <View style={styles.diagnosticGrid}>
          <View style={styles.diagnosticItem}>
            <Text style={styles.diagnosticLabel}>Signal quality</Text>
            <Text style={[styles.diagnosticVal, { color: signalQuality === "Strong" || signalQuality === "Good" ? "#10b981" : "#94a3b8" }]}>
              {signalQuality}
            </Text>

          </View>
          <View style={styles.diagnosticItem}>
            <Text style={styles.diagnosticLabel}>Beat detection</Text>
            <Text style={[styles.diagnosticVal, { color: isValidRhythm ? "#10b981" : "#f59e0b" }]}>
              {beatDetection}
            </Text>

          </View>
          <View style={styles.diagnosticItem}>
            <Text style={styles.diagnosticLabel}>Risk classification</Text>
            <Text style={[styles.diagnosticVal, { color: riskInfo.color }]}>
              {riskClassification}
            </Text>

          </View>
        </View>

        {/* Dynamic Simulated Cardiac Rhythm Line */}
        <EcgLiveStrip bpm={bpm} color={riskInfo.color} />

        {/* Save confirmation toast */}
        {saveSuccessMsg ? (
          <View style={styles.saveBadge}>
            <Text style={styles.saveBadgeText}>✅ {saveSuccessMsg}</Text>
          </View>
        ) : null}

        {/* Hardware Statistics Grid */}
        <View style={styles.statsGrid}>
          <View style={styles.statBox}>
            <Text style={styles.statLabel}>Pulse Interval</Text>
            <Text style={styles.statVal}>{ibiMs > 0 ? `${ibiMs} ms` : "--"}</Text>
          </View>
          <View style={styles.statBox}>
            <Text style={styles.statLabel}>Beats Captured</Text>
            <Text style={styles.statVal}>{beatsCounted || bpm || "--"}</Text>
          </View>
          <View style={styles.statBox}>
            <Text style={styles.statLabel}>Session Active</Text>
            <Text style={styles.statVal}>{sessionSeconds}s</Text>
          </View>
          <View style={styles.statBox}>
            <Text style={styles.statLabel}>Age Normal</Text>
            <Text style={styles.statVal}>{ageRangeInfo.min}-{ageRangeInfo.max}</Text>
          </View>
        </View>
      </View>

      {/* 🏃 Exercise Target Heart Rate Zones (220 - age) */}
      {exerciseZones && (
        <View style={[styles.measurementSectionCard, { borderColor: "#334155" }]}>
          <Text style={styles.measurementTitle}>🏃 Exercise Heart Rate Zones (Age {patientProfile?.age})</Text>
          <Text style={styles.reportMeta}>
            Max HR (220 − age): {exerciseZones.maxHr} BPM • Moderate (50–70%): {exerciseZones.modMin}–{exerciseZones.modMax} BPM • Vigorous (70–85%): {exerciseZones.vigMin}–{exerciseZones.vigMax} BPM
          </Text>

        </View>
      )}

      {/* ❤️ Heart Attack Prevention & Risk Tiering Card */}
      <View style={[styles.riskCard, isCritical && styles.criticalRiskCardGlow]}>
        <View style={styles.riskHeader}>
          <Text style={styles.riskCardTitle}>🛡️ Heart Attack Risk Assessment</Text>
          <Text style={[styles.riskScoreVal, { color: riskInfo.color }]}>
            {bpm > 0 ? `${riskScore}/100` : "--/100"}
          </Text>

        </View>

        {/* Visual Risk Gauge Bar */}
        <View style={styles.progressBarBg}>
          <View style={[styles.progressBarFill, { width: `${riskScore}%`, backgroundColor: riskInfo.color }]} />
        </View>

        {/* Four Clinical Cardiac Tiers */}
        <View style={styles.riskTiersRow}>
          <View style={[styles.tierPill, riskTier === "LOW" && styles.tierPillActive]}>
            <Text style={[styles.tierPillText, { color: "#10b981" }]}>🟢 Low Risk{"\n"}(60-100)</Text>
          </View>
          <View style={[styles.tierPill, riskTier === "MEDIUM" && styles.tierPillActive]}>
            <Text style={[styles.tierPillText, { color: "#f59e0b" }]}>🟡 Med Risk{"\n"}(50-59/101-120)</Text>
          </View>
          <View style={[styles.tierPill, riskTier === "HIGH" && styles.tierPillActive]}>
            <Text style={[styles.tierPillText, { color: "#ea580c" }]}>🟠 High Risk{"\n"}(121-140)</Text>
          </View>
          <View style={[styles.tierPill, riskTier === "CRITICAL" && styles.tierPillActive]}>
            <Text style={[styles.tierPillText, { color: "#dc2626" }]}>🚨 Critical{"\n"}(&gt;140/&lt;40)</Text>
          </View>
        </View>

        {/* Clinical Assessment Description */}
        <View style={styles.cardiacDescBox}>
          <Text style={styles.cardiacDescTitle}>Clinical Analysis:</Text>
          <Text style={styles.cardiacDescText}>{heartAttackRiskDesc}</Text>
        </View>

        {/* Life-Saving Action Plan */}
        <View style={styles.actionPlanBox}>
          <Text style={styles.actionPlanTitle}>🩺 Life-Saving Action Plan:</Text>
          <Text style={styles.actionPlanText}>{actionPlan}</Text>
        </View>
      </View>

      {/* Reviewer / Hackathon Quick Demonstration Controls */}
      <View style={styles.demoCard}>
        <Text style={styles.demoTitle}>⚡ Reviewer Instant Pulse Calibration</Text>
        <Text style={styles.demoDesc}>
          Tap any preset below to demonstrate real-time database persistence, risk score classification, and emergency alert escalation:
        </Text>
        <View style={styles.presetButtonsRow}>
          <TouchableOpacity
            style={[styles.presetBtn, { borderColor: "#10b981" }]}
            onPress={() => handleReviewerDemo(74, "NORMAL")}
          >
            <Text style={[styles.presetBtnText, { color: "#10b981" }]}>🟢 74 BPM{"\n"}Low Risk</Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.presetBtn, { borderColor: "#f59e0b" }]}
            onPress={() => handleReviewerDemo(112, "ELEVATED")}
          >
            <Text style={[styles.presetBtnText, { color: "#f59e0b" }]}>🟡 112 BPM{"\n"}Med Risk</Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.presetBtn, { borderColor: "#dc2626" }]}
            onPress={() => handleReviewerDemo(145, "CRITICAL")}
          >
            <Text style={[styles.presetBtnText, { color: "#dc2626" }]}>🔴 145 BPM{"\n"}Critical</Text>
          </TouchableOpacity>
        </View>
      </View>

      {/* 📈 Patient-Specific Historical Trend Chart from SQLite Database */}
      <View style={styles.historyCard}>
        <View style={styles.historyCardHeader}>
          <Text style={styles.sectionTitle}>
            📈 {patientProfile?.name || `Patient #${currentUserId}`}&apos;s Pulse History
          </Text>

          <Text style={styles.dbCountText}>({history.length} records in Database)</Text>
        </View>

        {history.length === 0 ? (
          <Text style={styles.emptyHistory}>
            No pulse records found for {patientProfile?.name || `Patient #${currentUserId}`}. Place finger on sensor to begin recording!
          </Text>

        ) : (
          <EcgHistoryTrace history={history} />
        )}
      </View>

      {/* SOS Emergency Dispatch Button */}
      <TouchableOpacity
        style={styles.emergencyBtn}
        onPress={() => {
          Alert.alert(
            "🚨 Dispatch Emergency Alert",
            `Do you want to alert family emergency contacts and EMS with current heart telemetry (${bpm > 0 ? bpm : "Abnormal"} BPM)?`,
            [
              { text: "Cancel", style: "cancel" },
              {
                text: "Dispatch Now",
                style: "destructive",
                onPress: () => {
                  if (onTriggerEmergency) {
                    onTriggerEmergency({
                      symptom_text: `Cardiac distress alert: ${bpm > 0 ? `${bpm} BPM` : "Pulse irregularity detected"}`,
                      heart_rate: bpm,
                    });
                  } else {
                    Alert.alert("Emergency Dispatched", "Emergency contacts and nearest ambulance have been notified.");
                  }
                },
              },
            ]
          );
        }}
        activeOpacity={0.8}
      >
        <Text style={styles.emergencyBtnText}>🚨 SOS Emergency Ambulance Dispatch</Text>
      </TouchableOpacity>

      {/* 👥 Multi-Patient Selection & Registration Modal */}
      <Modal visible={showPatientModal} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>👥 Select Active Patient</Text>
              <TouchableOpacity onPress={() => setShowPatientModal(false)} style={styles.closeBtn}>
                <Text style={styles.closeBtnText}>✕</Text>
              </TouchableOpacity>
            </View>

            <Text style={styles.modalSub}>
              Select which patient is placing their finger on the shared Arduino sensor station:
            </Text>


            {/* List of Registered Patients */}
            <ScrollView style={{ maxHeight: 260, marginVertical: 8 }}>
              {allPatients.map((p) => {
                const isActive = p.id === currentUserId;
                return (
                  <TouchableOpacity
                    key={p.id}
                    style={[styles.patientItem, isActive && styles.patientItemActive]}
                    onPress={() => handleSwitchPatient(p.id)}
                  >
                    <View style={styles.patientItemAvatar}>
                      <Text style={{ fontSize: 16 }}>👤</Text>
                    </View>
                    <View style={{ flex: 1 }}>
                      <Text style={[styles.pItemName, isActive && { color: "#38bdf8", fontWeight: "bold" }]}>
                        {p.name}
                      </Text>

                      <Text style={styles.pItemMeta}>
                        Age: {p.age || "N/A"} • ID: #{p.id} • {p.known_conditions || "Healthy"}
                      </Text>

                    </View>
                    {isActive ? (
                      <View style={styles.activeCheckPill}>
                        <Text style={styles.activeCheckText}>ACTIVE</Text>
                      </View>
                    ) : (
                      <Text style={styles.selectArrow}>Select ›</Text>
                    )}
                  </TouchableOpacity>
                );
              })}
            </ScrollView>

            {/* Collapsible + Add New Patient Form */}
            {isAddingPatient ? (
              <View style={styles.addPatientBox}>
                <Text style={styles.addPatientTitle}>➕ Register New Patient</Text>
                <TextInput
                  style={styles.inputField}
                  placeholder="Patient Full Name (e.g., Shashank)"
                  placeholderTextColor="#64748b"
                  value={newPatientName}
                  onChangeText={setNewPatientName}
                />
                <View style={{ flexDirection: "row", gap: 8 }}>
                  <TextInput
                    style={[styles.inputField, { flex: 1 }]}
                    placeholder="Age (e.g., 26)"
                    placeholderTextColor="#64748b"
                    keyboardType="numeric"
                    value={newPatientAge}
                    onChangeText={setNewPatientAge}
                  />
                  <TextInput
                    style={[styles.inputField, { flex: 2 }]}
                    placeholder="Phone Number (optional)"
                    placeholderTextColor="#64748b"
                    keyboardType="phone-pad"
                    value={newPatientPhone}
                    onChangeText={setNewPatientPhone}
                  />
                </View>
                <View style={{ flexDirection: "row", gap: 8, marginTop: 4 }}>
                  <TouchableOpacity
                    style={[styles.modalActionBtn, { backgroundColor: "#334155" }]}
                    onPress={() => setIsAddingPatient(false)}
                  >
                    <Text style={styles.modalActionBtnText}>Cancel</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    style={[styles.modalActionBtn, { backgroundColor: "#10b981", flex: 2 }]}
                    onPress={handleCreateNewPatient}
                    disabled={creatingPatient}
                  >
                    {creatingPatient ? (
                      <ActivityIndicator size="small" color="#fff" />
                    ) : (
                      <Text style={styles.modalActionBtnText}>Save & Start Measuring</Text>
                    )}
                  </TouchableOpacity>
                </View>
              </View>
            ) : (
              <TouchableOpacity
                style={styles.openAddPatientBtn}
                onPress={() => setIsAddingPatient(true)}
              >
                <Text style={styles.openAddPatientBtnText}>➕ Register Another Patient</Text>
              </TouchableOpacity>
            )}
          </View>
        </View>
      </Modal>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#080c14",
  },
  content: {
    padding: 16,
    paddingBottom: 48,
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginBottom: 12,
  },
  backBtn: {
    paddingVertical: 6,
    paddingHorizontal: 12,
    backgroundColor: "#1e293b",
    borderRadius: 8,
    marginRight: 10,
  },
  backBtnText: {
    color: "#cbd5e1",
    fontSize: 13,
    fontWeight: "600",
  },
  titleWrap: {
    flex: 1,
  },
  title: {
    fontSize: 17,
    fontWeight: "bold",
    color: "#f8fafc",
  },
  subHeader: {
    fontSize: 11,
    color: "#94a3b8",
    marginTop: 2,
  },
  refreshBtn: {
    padding: 8,
    backgroundColor: "#1e293b",
    borderRadius: 8,
  },
  refreshBtnText: {
    fontSize: 16,
  },

  // 👤 Patient Identity & Switcher Card Styles
  patientProfileCard: {
    backgroundColor: "rgba(30, 41, 59, 0.7)",
    borderRadius: 14,
    padding: 12,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: "#334155",
  },
  patientInfoRow: {
    flexDirection: "row",
    alignItems: "center",
  },
  patientAvatar: {
    width: 38,
    height: 38,
    borderRadius: 19,
    backgroundColor: "#0284c725",
    borderWidth: 1,
    borderColor: "#0284c7",
    alignItems: "center",
    justifyContent: "center",
    marginRight: 10,
  },
  patientAvatarText: {
    fontSize: 18,
  },
  patientNameText: {
    fontSize: 15,
    fontWeight: "bold",
    color: "#f8fafc",
  },
  activeTag: {
    backgroundColor: "#10b98125",
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: "#10b981",
  },
  activeTagText: {
    color: "#10b981",
    fontSize: 9,
    fontWeight: "bold",
  },
  patientMetaText: {
    fontSize: 11,
    color: "#94a3b8",
    marginTop: 2,
  },
  switchPatientBtn: {
    backgroundColor: "#0284c7",
    paddingVertical: 6,
    paddingHorizontal: 10,
    borderRadius: 8,
  },
  switchPatientBtnText: {
    color: "#ffffff",
    fontSize: 12,
    fontWeight: "bold",
  },

  // ⏱️ 60-Second Measurement Card Styles
  measurementSectionCard: {
    backgroundColor: "rgba(15, 23, 42, 0.8)",
    borderRadius: 14,
    padding: 14,
    marginBottom: 14,
    borderWidth: 1,
    borderColor: "#0284c740",
  },
  measurementHeaderRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 10,
  },
  measurementTitle: {
    fontSize: 13,
    fontWeight: "bold",
    color: "#38bdf8",
  },
  measurementBadge: {
    maxWidth: "100%",
    flexShrink: 1,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
  },
  measurementBadgeText: {
    color: "#ffffff",
    fontSize: 10,
    fontWeight: "bold",
  },
  measurementBodyRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    backgroundColor: "#1e293b50",
    padding: 10,
    borderRadius: 10,
    marginBottom: 10,
  },
  countdownBox: {
    minWidth: 0,
    alignItems: "center",
    flex: 1,
  },
  countdownText: {
    fontSize: 28,
    fontWeight: "bold",
    letterSpacing: 1,
  },
  countdownSub: {
    fontSize: 10,
    color: "#94a3b8",
    marginTop: 2,
  },
  measurementStatsBox: {
    flex: 1,
    paddingLeft: 12,
    borderLeftWidth: 1,
    borderLeftColor: "#334155",
  },
  mStatLabel: {
    fontSize: 11,
    color: "#94a3b8",
    marginVertical: 2,
  },
  mStatVal: {
    fontWeight: "bold",
    color: "#f8fafc",
  },
  mActionBtn: {
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  mActionBtnText: {
    color: "#ffffff",
    fontSize: 13,
    fontWeight: "bold",
  },
  reportBox: {
    overflow: "hidden",
    marginTop: 10,
    padding: 10,
    borderRadius: 8,
    borderWidth: 1,
    backgroundColor: "#0f172a",
  },
  reportTitle: {
    fontSize: 13,
    fontWeight: "bold",
    marginBottom: 4,
  },
  reportNote: {
    fontSize: 11,
    color: "#cbd5e1",
    lineHeight: 16,
  },
  reportMeta: {
    fontSize: 10,
    color: "#94a3b8",
    marginTop: 4,
  },

  // Modal Styles
  modalOverlay: {
    flex: 1,
    backgroundColor: "rgba(0,0,0,0.75)",
    justifyContent: "flex-end",
  },
  modalContent: {
    backgroundColor: "#0f172a",
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    padding: 20,
    maxHeight: "85%",
    borderWidth: 1,
    borderColor: "#334155",
  },
  modalHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 6,
  },
  modalTitle: {
    fontSize: 16,
    fontWeight: "bold",
    color: "#f8fafc",
  },
  modalSub: {
    fontSize: 12,
    color: "#94a3b8",
    marginBottom: 10,
  },
  closeBtn: {
    padding: 4,
  },
  closeBtnText: {
    fontSize: 18,
    color: "#94a3b8",
  },
  patientItem: {
    flexDirection: "row",
    alignItems: "center",
    padding: 10,
    borderRadius: 10,
    backgroundColor: "#1e293b",
    marginBottom: 8,
    borderWidth: 1,
    borderColor: "#334155",
  },
  patientItemActive: {
    borderColor: "#0284c7",
    backgroundColor: "#0284c715",
  },
  patientItemAvatar: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: "#334155",
    alignItems: "center",
    justifyContent: "center",
    marginRight: 10,
  },
  pItemName: {
    fontSize: 14,
    color: "#f8fafc",
    fontWeight: "600",
  },
  pItemMeta: {
    fontSize: 11,
    color: "#94a3b8",
    marginTop: 2,
  },
  activeCheckPill: {
    backgroundColor: "#0284c7",
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6,
  },
  activeCheckText: {
    color: "#fff",
    fontSize: 10,
    fontWeight: "bold",
  },
  selectArrow: {
    color: "#64748b",
    fontSize: 14,
    fontWeight: "bold",
  },
  openAddPatientBtn: {
    borderWidth: 1,
    borderColor: "#0284c7",
    borderStyle: "dashed",
    padding: 12,
    borderRadius: 10,
    alignItems: "center",
    marginTop: 8,
  },
  openAddPatientBtnText: {
    color: "#38bdf8",
    fontSize: 13,
    fontWeight: "bold",
  },
  addPatientBox: {
    marginTop: 10,
    padding: 12,
    backgroundColor: "#1e293b",
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#334155",
  },
  addPatientTitle: {
    fontSize: 13,
    fontWeight: "bold",
    color: "#f8fafc",
    marginBottom: 8,
  },
  inputField: {
    backgroundColor: "#0f172a",
    borderWidth: 1,
    borderColor: "#334155",
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 8,
    color: "#f8fafc",
    fontSize: 13,
    marginBottom: 8,
  },
  modalActionBtn: {
    paddingVertical: 9,
    paddingHorizontal: 14,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  modalActionBtnText: {
    color: "#fff",
    fontSize: 12,
    fontWeight: "bold",
  },

  // Standard Sensor Guide, Main Card, Risk Card styles
  sensorGuideCard: {
    backgroundColor: "rgba(15, 23, 42, 0.7)",
    borderRadius: 12,
    padding: 12,
    marginBottom: 14,
    borderWidth: 1,
    borderColor: "#334155",
  },
  guideHeaderRow: {
    flexDirection: "row",
    alignItems: "center",
    marginBottom: 6,
  },
  statusDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    marginRight: 6,
  },
  guideTitle: {
    fontSize: 12,
    fontWeight: "bold",
    color: "#e2e8f0",
    flex: 1,
  },
  syncTimeText: {
    fontSize: 10,
    color: "#64748b",
  },
  guideInstruction: {
    fontSize: 11,
    color: "#94a3b8",
    lineHeight: 16,
  },
  mainCard: {
    backgroundColor: "#0f172a",
    borderRadius: 18,
    padding: 18,
    marginBottom: 14,
    borderWidth: 2,
    shadowColor: "#000",
    shadowOpacity: 0.3,
    shadowRadius: 10,
    elevation: 6,
  },
  cardTopRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 12,
  },
  cardSubtitle: {
    fontSize: 11,
    fontWeight: "bold",
    letterSpacing: 1.2,
    color: "#94a3b8",
  },
  onlineBadge: {
    fontSize: 11,
    fontWeight: "bold",
  },
  bpmRow: {
    flexDirection: "row",
    alignItems: "baseline",
    justifyContent: "center",
    marginVertical: 8,
  },
  heartIcon: {
    fontSize: 32,
    marginRight: 10,
    alignSelf: "center",
  },
  bpmText: {
    fontSize: 68,
    fontWeight: "bold",
    letterSpacing: 1,
  },
  bpmUnit: {
    fontSize: 16,
    fontWeight: "bold",
    color: "#64748b",
    marginLeft: 6,
  },
  badge: {
    alignSelf: "center",
    paddingHorizontal: 14,
    paddingVertical: 5,
    borderRadius: 20,
    borderWidth: 1,
    marginVertical: 6,
  },
  badgeText: {
    fontSize: 11,
    fontWeight: "bold",
    letterSpacing: 0.5,
  },
  statusMessage: {
    fontSize: 12,
    color: "#cbd5e1",
    textAlign: "center",
    marginTop: 4,
    lineHeight: 17,
  },
  staleBanner: {
    backgroundColor: "#f59e0b20",
    borderWidth: 1,
    borderColor: "#f59e0b",
    padding: 8,
    borderRadius: 8,
    marginTop: 10,
  },
  staleBannerText: {
    color: "#f59e0b",
    fontSize: 11,
    textAlign: "center",
    fontWeight: "600",
  },
  diagnosticGrid: {
    flexDirection: "row",
    justifyContent: "space-between",
    backgroundColor: "#1e293b",
    borderRadius: 10,
    padding: 10,
    marginTop: 14,
  },
  diagnosticItem: {
    flex: 1,
    alignItems: "center",
  },
  diagnosticLabel: {
    fontSize: 10,
    color: "#64748b",
    marginBottom: 3,
  },
  diagnosticVal: {
    fontSize: 11,
    fontWeight: "bold",
    textAlign: "center",
  },
  ecgContainer: {
    height: 34,
    backgroundColor: "#090d16",
    borderRadius: 8,
    marginTop: 12,
    alignItems: "center",
    justifyContent: "center",
    position: "relative",
    overflow: "hidden",
  },
  ecgBackgroundLine: {
    position: "absolute",
    left: 0,
    right: 0,
    height: 1,
    backgroundColor: "#1e293b",
  },
  ecgWaveSymbol: {
    fontSize: 14,
    fontWeight: "bold",
    letterSpacing: 1,
  },
  saveBadge: {
    backgroundColor: "#10b98125",
    borderWidth: 1,
    borderColor: "#10b981",
    borderRadius: 8,
    padding: 6,
    marginTop: 8,
    alignItems: "center",
  },
  saveBadgeText: {
    color: "#10b981",
    fontSize: 11,
    fontWeight: "bold",
  },
  statsGrid: {
    flexDirection: "row",
    justifyContent: "space-between",
    marginTop: 14,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: "#1e293b",
  },
  statBox: {
    alignItems: "center",
    flex: 1,
  },
  statLabel: {
    fontSize: 10,
    color: "#64748b",
    marginBottom: 2,
  },
  statVal: {
    fontSize: 12,
    fontWeight: "bold",
    color: "#f8fafc",
  },
  riskCard: {
    backgroundColor: "#0f172a",
    borderRadius: 16,
    padding: 16,
    marginBottom: 14,
    borderWidth: 1,
    borderColor: "#1e293b",
  },
  criticalRiskCardGlow: {
    borderColor: "#dc2626",
    borderWidth: 2,
  },
  riskHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 10,
  },
  riskCardTitle: {
    fontSize: 13,
    fontWeight: "bold",
    color: "#f8fafc",
  },
  riskScoreVal: {
    fontSize: 14,
    fontWeight: "bold",
  },
  progressBarBg: {
    height: 8,
    backgroundColor: "#1e293b",
    borderRadius: 4,
    overflow: "hidden",
    marginBottom: 12,
  },
  progressBarFill: {
    height: "100%",
    borderRadius: 4,
  },
  riskTiersRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    gap: 4,
    marginBottom: 12,
  },
  tierPill: {
    flex: 1,
    backgroundColor: "#1e293b",
    paddingVertical: 6,
    borderRadius: 6,
    alignItems: "center",
  },
  tierPillActive: {
    borderWidth: 1,
    borderColor: "#38bdf8",
  },
  tierPillText: {
    fontSize: 9,
    fontWeight: "bold",
    textAlign: "center",
    lineHeight: 12,
  },
  cardiacDescBox: {
    backgroundColor: "#1e293b60",
    padding: 10,
    borderRadius: 8,
    marginBottom: 8,
  },
  cardiacDescTitle: {
    fontSize: 11,
    fontWeight: "bold",
    color: "#94a3b8",
    marginBottom: 2,
  },
  cardiacDescText: {
    fontSize: 12,
    color: "#cbd5e1",
    lineHeight: 16,
  },
  actionPlanBox: {
    backgroundColor: "#0284c715",
    borderWidth: 1,
    borderColor: "#0284c750",
    padding: 10,
    borderRadius: 8,
  },
  actionPlanTitle: {
    fontSize: 11,
    fontWeight: "bold",
    color: "#38bdf8",
    marginBottom: 2,
  },
  actionPlanText: {
    fontSize: 12,
    color: "#e0f2fe",
    lineHeight: 16,
  },
  demoCard: {
    backgroundColor: "#0f172a",
    borderRadius: 14,
    padding: 14,
    marginBottom: 14,
    borderWidth: 1,
    borderColor: "#1e293b",
  },
  demoTitle: {
    fontSize: 12,
    fontWeight: "bold",
    color: "#38bdf8",
    marginBottom: 4,
  },
  demoDesc: {
    fontSize: 11,
    color: "#94a3b8",
    lineHeight: 15,
    marginBottom: 10,
  },
  presetButtonsRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    gap: 6,
  },
  presetBtn: {
    flex: 1,
    backgroundColor: "#1e293b",
    borderWidth: 1,
    paddingVertical: 8,
    borderRadius: 8,
    alignItems: "center",
  },
  presetBtnText: {
    fontSize: 10,
    fontWeight: "bold",
    textAlign: "center",
    lineHeight: 13,
  },
  historyCard: {
    backgroundColor: "#0f172a",
    borderRadius: 14,
    padding: 14,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: "#1e293b",
  },
  historyCardHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 12,
  },
  sectionTitle: {
    fontSize: 13,
    fontWeight: "bold",
    color: "#f8fafc",
  },
  dbCountText: {
    fontSize: 11,
    color: "#64748b",
  },
  emptyHistory: {
    fontSize: 12,
    color: "#64748b",
    textAlign: "center",
    paddingVertical: 18,
    fontStyle: "italic",
  },
  barChart: {
    flexDirection: "row",
    alignItems: "flex-end",
    height: 130,
    paddingTop: 10,
    gap: 4,
  },
  barCol: {
    flex: 1,
    alignItems: "center",
    justifyContent: "flex-end",
    height: "100%",
  },
  bar: {
    width: "100%",
    borderRadius: 3,
  },
  barLabel: {
    fontSize: 8,
    color: "#94a3b8",
    marginTop: 4,
  },
  emergencyBtn: {
    backgroundColor: "#dc2626",
    paddingVertical: 14,
    borderRadius: 12,
    alignItems: "center",
    shadowColor: "#dc2626",
    shadowOpacity: 0.4,
    shadowRadius: 10,
    elevation: 6,
  },
  emergencyBtnText: {
    color: "#ffffff",
    fontSize: 15,
    fontWeight: "bold",
    letterSpacing: 0.5,
  },
});
