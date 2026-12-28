import React, { useState, useEffect, useRef } from "react";
import {
  View,
  Text,
  TextInput,
  TouchableOpacity,
  Switch,
  StyleSheet,
  Alert,
  ScrollView,
  ActivityIndicator,
  Linking,
  Platform,
} from "react-native";
import {
  AudioModule,
  RecordingPresets,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
} from "expo-audio";
import * as FileSystem from "expo-file-system";
import { api, getApiBase } from "../api";
import { classifyRiskOffline } from "../offline/offlineRiskEngine";
import { validateBeforeEscalationOffline } from "../offline/offlineValidation";
import { offlineStorage } from "../offline/offlineStorage";
import { useLanguage } from "../i18n/LanguageContext";

const TIER_COLORS = { Low: "#2ecc71", Moderate: "#f59e0b", Critical: "#e63946" };

export default function SymptomScreen({
  userId,
  onCritical,
  onManageContacts,
  onResetProfile,
  onOpenTelehealth,
}) {
  const { t, language } = useLanguage();
  const [profile, setProfile] = useState(null);
  const [serverOnline, setServerOnline] = useState(true);
  const [symptomText, setSymptomText] = useState("");
  const [heartRate, setHeartRate] = useState("");
  const [iotHeartRateLive, setIotHeartRateLive] = useState(null);
  const [exercising, setExercising] = useState(false);
  const [result, setResult] = useState(null);
  const [isOfflineMode, setIsOfflineMode] = useState(false);
  const [loading, setLoading] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [recordSecondsLeft, setRecordSecondsLeft] = useState(8);

  const activeRecorderRef = useRef(null);

  // Visual Speech-to-Text & Review states
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [isTypingAnimation, setIsTypingAnimation] = useState(false);
  const [voiceTranscript, setVoiceTranscript] = useState("");
  const [reviewCountdown, setReviewCountdown] = useState(null);

  const countdownTimerRef = useRef(null);
  const typewriterTimerRef = useRef(null);
  const recordingTimerRef = useRef(null);

  const checkServerStatus = async () => {
    const isUp = await api.pingServer();
    setServerOnline(isUp);
  };

  const fetchProfile = async () => {
    if (!userId) return;
    try {
      const data = await api.getProfile(userId);
      if (data && !data.error) {
        setProfile(data);
        setServerOnline(true);
        await offlineStorage.cacheProfile(data);
      }
    } catch (err) {
      console.log("Could not load profile from cloud, checking local storage...");
      setServerOnline(false);
      const cached = await offlineStorage.getCachedProfile();
      if (cached) setProfile(cached);
    }
  };

  useEffect(() => {
    fetchProfile();
    checkServerStatus();
    // Try background sync if pending items exist
    offlineStorage.syncQueuedDataToBackend();

    // Auto-poll IoT pulse sensor readings live from Arduino hardware
    const ENABLE_IOT_POLLING = true;
    let iotInterval = null;
    if (ENABLE_IOT_POLLING && userId) {
      iotInterval = setInterval(async () => {
        try {
          const res = await fetch(`${getApiBase()}/iot-heart-rate/${userId}`);
          if (res.ok) {
            const data = await res.json();
            if (data && data.heart_rate && data.heart_rate > 0) {
              setIotHeartRateLive(data.heart_rate);
              setHeartRate(String(Math.round(data.heart_rate)));
            }
          }
        } catch (err) {
          // Ignore network errors in silent background poll
        }
      }, 3000);
    }

    return () => {
      if (iotInterval) clearInterval(iotInterval);
      if (countdownTimerRef.current) clearInterval(countdownTimerRef.current);
      if (typewriterTimerRef.current) clearInterval(typewriterTimerRef.current);
      if (recordingTimerRef.current) clearInterval(recordingTimerRef.current);
      if (activeRecorderRef.current) {
        try {
          activeRecorderRef.current.stop();
        } catch (e) { }
      }
    };
  }, [userId]);

  const handleResetConfirmation = () => {
    Alert.alert(
      "Reset Profile",
      "Are you sure you want to reset your profile and emergency setup on this device?",
      [
        { text: "Cancel", style: "cancel" },
        {
          text: "Reset",
          style: "destructive",
          onPress: onResetProfile,
        },
      ]
    );
  };

  // Executes the clinical triage analysis (Online API + Seamless Offline-First Fallback)
  const executeTriage = async (textToProcess = null) => {
    const queryText = (textToProcess !== null ? textToProcess : symptomText).trim();
    if (!queryText) {
      Alert.alert(
        "Enter a symptom",
        "Please describe what you're feeling, or use the mic button."
      );
      return;
    }

    // Clear any active countdown
    if (countdownTimerRef.current) clearInterval(countdownTimerRef.current);
    setReviewCountdown(null);

    setLoading(true);
    const parsedHr = heartRate ? parseFloat(heartRate) : null;
    const payload = {
      user_id: userId,
      symptom_text: queryText,
      heart_rate: parsedHr,
      recent_activity: exercising,
    };

    try {
      const res = await api.processSymptom(payload);
      setResult(res);
      setIsOfflineMode(false);
      if (res.risk_tier === "Critical" && res.escalated) {
        onCritical({ symptom_text: queryText, is_offline: false });
      }
    } catch (err) {
      console.log("Cloud unreachable. Running On-Device Offline AI Triage (Airplane Mode)...");
      setIsOfflineMode(true);

      // 1. On-Device Risk Classification (Phase 2 Offline)
      const offlineRisk = classifyRiskOffline(profile?.age || 30, parsedHr || 80, queryText);
      let tier = offlineRisk.risk_tier;
      let isEscalated = false;

      // 2. On-Device Pre-Dispatch Validation (Phase 3 Offline)
      if (tier === "Critical") {
        const shouldEscalate = validateBeforeEscalationOffline(
          [parsedHr || 80],
          exercising,
          queryText
        );
        if (shouldEscalate) {
          isEscalated = true;
        } else {
          tier = "Moderate";
        }
      }

      // 3. Store in local sync queue
      await offlineStorage.enqueueEvent("process_symptom", payload);

      const localResult = {
        symptom_log_id: `local_${Date.now()}`,
        risk_tier: tier,
        escalated: isEscalated,
        is_offline: true,
        method: offlineRisk.method,
        note: isEscalated
          ? "Critical Emergency validated locally by On-Device AI."
          : "Evaluated locally with zero network connectivity.",
        teleconsult: {
          available: tier === "Moderate",
          doctor: "Dr. Arvind Swaminathan (Cached Directory)",
          specialty: "General & Specialty Care",
          phone_number: "+919886012345",
          suggestion_note: "Moderate triage: Connect via cellular phone call or offline SMS.",
        },
      };

      setResult(localResult);

      if (tier === "Critical" && isEscalated) {
        onCritical({ symptom_text: queryText, is_offline: true, offline_result: localResult });
      }
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = () => {
    executeTriage();
  };

  const handleWhatsAppDoctor = async (doctor, symptom) => {
    const rawPhone = doctor?.phone_number || "+919886111001";
    const cleanPhone = rawPhone.replace(/[^0-9]/g, "");
    const msg = encodeURIComponent(
      `👋 Hello ${doctor?.doctor || 'Doctor'},\n` +
      `I am consulting you via Golden Hour+ regarding my symptoms: "${symptom || symptomText}".\n` +
      `Specialty: ${doctor?.specialty || 'General'}\n` +
      `Please let me know if we can start a consultation.`
    );
    const waUrl = `whatsapp://send?phone=${cleanPhone}&text=${msg}`;
    try {
      const supported = await Linking.canOpenURL(waUrl);
      if (supported) {
        await Linking.openURL(waUrl);
      } else {
        await Linking.openURL(`https://wa.me/${cleanPhone}?text=${msg}`);
      }
    } catch (e) {
      Linking.openURL(`tel:${cleanPhone}`);
    }
  };

  const handleCallDoctorDirectly = (phone) => {
    const cleanPhone = (phone || "").replace(/[^0-9+]/g, "");
    if (cleanPhone) {
      Linking.openURL(`tel:${cleanPhone}`);
    }
  };

  // Real-time typewriter effect: types recognized text smoothly into the input box
  const startTypewriterAnimation = (fullText) => {
    if (!fullText) return;
    setIsTypingAnimation(true);
    setSymptomText("");

    let currentIdx = 0;
    const stepSize = fullText.length > 50 ? 3 : 2;

    typewriterTimerRef.current = setInterval(() => {
      currentIdx += stepSize;
      if (currentIdx >= fullText.length) {
        clearInterval(typewriterTimerRef.current);
        setSymptomText(fullText);
        setIsTypingAnimation(false);
        startReviewCountdown(fullText);
      } else {
        setSymptomText(fullText.substring(0, currentIdx));
      }
    }, 28);
  };

  // 3-second review countdown before auto-analyzing
  const startReviewCountdown = (finalText) => {
    if (countdownTimerRef.current) clearInterval(countdownTimerRef.current);
    let seconds = 3;
    setReviewCountdown(3);

    countdownTimerRef.current = setInterval(() => {
      seconds -= 1;
      if (seconds <= 0) {
        clearInterval(countdownTimerRef.current);
        setReviewCountdown(null);
        executeTriage(finalText);
      } else {
        setReviewCountdown(seconds);
      }
    }, 1000);
  };

  const pauseReviewCountdown = () => {
    if (countdownTimerRef.current) clearInterval(countdownTimerRef.current);
    setReviewCountdown(null);
  };

  const startVoiceRecording = async () => {
    try {
      const { granted } = await requestRecordingPermissionsAsync();
      if (!granted) {
        Alert.alert(
          "Microphone Permission Required",
          "Microphone access was denied. Please enable it in Settings > Apps > Expo Go > Permissions > Microphone so you can speak or whisper symptoms hands-free."
        );
        return;
      }

      await setAudioModeAsync({
        allowsRecording: true,
        playsInSilentMode: true,
      });

      const options =
        RecordingPresets?.HIGH_QUALITY ||
        (Platform.OS === "android"
          ? {
            extension: ".m4a",
            sampleRate: 44100,
            numberOfChannels: 1,
            bitRate: 128000,
            isMeteringEnabled: false,
            outputFormat: "mpeg4",
            audioEncoder: "aac",
          }
          : {
            extension: ".m4a",
            sampleRate: 44100,
            numberOfChannels: 1,
            bitRate: 128000,
            isMeteringEnabled: false,
            outputFormat: "aac ",
            audioQuality: 96,
          });

      const recorder = new AudioModule.AudioRecorder(options);
      activeRecorderRef.current = recorder;

      await recorder.prepareToRecordAsync();
      recorder.record();
      setIsRecording(true);
      setRecordSecondsLeft(8);
      setVoiceTranscript("");
      pauseReviewCountdown();

      let remaining = 8;
      if (recordingTimerRef.current) clearInterval(recordingTimerRef.current);
      recordingTimerRef.current = setInterval(async () => {
        remaining -= 1;
        if (remaining <= 0) {
          if (recordingTimerRef.current) {
            clearInterval(recordingTimerRef.current);
            recordingTimerRef.current = null;
          }
          await stopVoiceRecording();
        } else {
          setRecordSecondsLeft(remaining);
        }
      }, 1000);
    } catch (err) {
      console.error("Recording start error:", err);
      setIsRecording(false);
      Alert.alert("Voice Error", err.message || "Failed to start audio recording.");
    }
  };

  const stopVoiceRecording = async () => {
    if (recordingTimerRef.current) {
      clearInterval(recordingTimerRef.current);
      recordingTimerRef.current = null;
    }
    const recorder = activeRecorderRef.current;
    setIsRecording(false);
    if (!recorder) return;

    try {
      await recorder.stop();
      const uri = recorder.uri;
      activeRecorderRef.current = null;

      if (!uri) {
        Alert.alert("Recording failed", "No audio was captured. Please try speaking again.");
        return;
      }

      const extension = uri.split(".").pop() || "m4a";

      setIsTranscribing(true);

      // Convert audio file into Base64 using FileSystem (lossless binary, avoids React Native 0.86 Blob bug)
      let data = null;
      try {
        let base64Audio = null;
        try {
          base64Audio = await FileSystem.readAsStringAsync(uri, {
            encoding: FileSystem.EncodingType?.Base64 || "base64",
          });
        } catch (fsErr) {
          console.log("FileSystem readAsStringAsync notice:", fsErr.message);
        }

        if (!base64Audio) {
          const audioResponse = await fetch(uri);
          const audioBlob = await audioResponse.blob();
          base64Audio = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onloadend = () => {
              const res = reader.result;
              const cleanB64 =
                typeof res === "string" && res.includes(",")
                  ? res.split(",")[1]
                  : res;
              resolve(cleanB64);
            };
            reader.onerror = reject;
            reader.readAsDataURL(audioBlob);
          });
        }

        if (base64Audio) {
          data = await api.transcribeVoiceBase64(base64Audio, extension);
        } else {
          throw new Error("Could not encode audio to Base64");
        }
      } catch (uploadErr) {
        console.log("Base64 upload fallback, attempting standard formData:", uploadErr.message);
        const formData = new FormData();
        formData.append("audio", {
          uri,
          name: `symptom_${Date.now()}.${extension}`,
          type: extension === "m4a" ? "audio/m4a" : "audio/wav",
        });
        data = await api.transcribeVoice(formData);
      }

      setIsTranscribing(false);

      const recognized = (data?.transcribed_text || "").trim();

      if (recognized) {
        setVoiceTranscript(recognized);
        startTypewriterAnimation(recognized);
      } else {
        const reason = (data?.error || "").trim();
        const diag =
          data?.audio_size_bytes > 0
            ? `\n\n(Audio: ${data.audio_duration_sec || "?"}s • ${Math.round(data.audio_size_bytes / 1024)} KB • mic peak: ${data.raw_peak ?? "?"})`
            : "";
        Alert.alert(
          reason ? "Voice Transcription Issue" : "No Speech Detected",
          (reason ||
            "Could not clearly transcribe your whisper/voice. Check that no Bluetooth headset is capturing silence, speak closer to the mic, or type directly into the box.") +
            diag
        );
      }
    } catch (err) {
      setIsTranscribing(false);
      activeRecorderRef.current = null;
      console.error("Transcription error:", err);
      Alert.alert("Voice Error", err.message || "Failed to process audio.");
    }
  };

  const handleVoiceButtonPress = () => {
    if (isRecording) {
      stopVoiceRecording();
    } else {
      startVoiceRecording();
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      {/* Clean Modern Top Header with Brand Badge, Status Pill, and Prominent Reset Button */}
      <View style={styles.topHeaderContainer}>
        <View style={styles.brandRow}>
          <View style={styles.brandBadge}>
            <Text style={styles.brandText}>🚑 Golden Hour+</Text>
          </View>
          <View style={styles.headerRightGroup}>
            <TouchableOpacity
              style={[
                styles.statusPill,
                serverOnline
                  ? { backgroundColor: "rgba(34, 197, 94, 0.15)", borderColor: "rgba(34, 197, 94, 0.4)" }
                  : { backgroundColor: "rgba(239, 68, 68, 0.2)", borderColor: "rgba(239, 68, 68, 0.5)" },
              ]}
              onPress={onManageContacts}
              activeOpacity={0.7}
            >
              <Text
                style={[
                  styles.statusPillText,
                  serverOnline ? { color: "#4ade80" } : { color: "#f87171" },
                ]}
              >
                {serverOnline ? "🟢 Cloud" : "🔴 Offline"}
              </Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.headerResetBtn}
              onPress={handleResetConfirmation}
              activeOpacity={0.7}
            >
              <Text style={styles.headerResetBtnText}>🔄 Reset</Text>
            </TouchableOpacity>
          </View>
        </View>
      </View>

      {/* Patient Profile Card & Quick Info */}
      {profile && (
        <View style={styles.profileChip}>
          <View style={{ flex: 1 }}>
            <Text style={styles.profileChipName}>
              👤 {profile.name || "Patient"}{" "}
              {profile.age ? `(${profile.age} yrs)` : ""}
            </Text>
            <Text style={styles.profileChipDetails} numberOfLines={1}>
              Conditions: {profile.known_conditions || "None"} • Allergies:{" "}
              {profile.allergies || "None"}
            </Text>
          </View>
          <TouchableOpacity
            style={styles.editChipBtn}
            onPress={onManageContacts}
          >
            <Text style={styles.editChipText}>✏️ Edit</Text>
          </TouchableOpacity>
        </View>
      )}

      <Text style={styles.title}>{t("describeSymptom")}</Text>
      <Text style={styles.subtitle}>
        {profile ? t("welcomeUser", { name: profile.name || "User" }) : t("tagline")}
      </Text>

      {/* Voice Recognition & Typing Feedback Banner */}
      {isTranscribing && (
        <View style={styles.transcribingBanner}>
          <ActivityIndicator size="small" color="#38bdf8" />
          <Text style={styles.transcribingText}>
            🔄 {t("speechTranscribing")}
          </Text>
        </View>
      )}

      {isTypingAnimation && (
        <View style={styles.typingBanner}>
          <Text style={styles.typingText}>
            ✍️ {t("speechTranscribing")}
          </Text>
        </View>
      )}

      {reviewCountdown !== null && (
        <View style={styles.reviewBanner}>
          <View style={styles.reviewHeaderRow}>
            <Text style={styles.reviewBadge}>🎤 SPEECH RECOGNIZED</Text>
            <Text style={styles.countdownBadge}>
              Auto-checking in {reviewCountdown}s
            </Text>
          </View>

          <Text style={styles.recognizedQuote}>"{voiceTranscript}"</Text>

          <View style={styles.reviewActionsRow}>
            <TouchableOpacity
              style={styles.pauseBtn}
              onPress={pauseReviewCountdown}
            >
              <Text style={styles.pauseBtnText}>✏️ Edit / Pause</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.analyzeNowBtn}
              onPress={() => executeTriage(symptomText)}
            >
              <Text style={styles.analyzeNowBtnText}>⚡ {t("analyzeBtn")}</Text>
            </TouchableOpacity>
          </View>
        </View>
      )}

      {/* Symptom Input Text Box */}
      <View style={styles.inputContainer}>
        <TextInput
          style={[styles.input, { height: 95 }]}
          placeholder={t("symptomPlaceholder")}
          placeholderTextColor="#778092"
          value={symptomText}
          onChangeText={(val) => {
            pauseReviewCountdown();
            setSymptomText(val);
          }}
          multiline
        />
        {isTypingAnimation && (
          <View style={styles.typingIndicatorDot} />
        )}
      </View>

      {/* IoT Heart Rate Live Status Indicator */}
      {iotHeartRateLive ? (
        <View style={styles.iotBadge}>
          <Text style={styles.iotBadgeText}>
            📡 {t("pulseSensor", { hr: Math.round(iotHeartRateLive) })}
          </Text>
        </View>
      ) : null}

      <TextInput
        style={styles.input}
        placeholder={t("heartRatePlaceholder")}
        placeholderTextColor="#778092"
        value={heartRate}
        onChangeText={setHeartRate}
        keyboardType="numeric"
      />

      <View style={styles.switchRow}>
        <Text style={styles.switchLabel}>{t("exercisingLabel")}</Text>
        <Switch
          value={exercising}
          onValueChange={setExercising}
          trackColor={{ false: "#2c313d", true: "#2a6ef5" }}
          thumbColor={exercising ? "#ffffff" : "#8892a0"}
        />
      </View>

      {/* Hands-Free Speak Button */}
      <TouchableOpacity
        style={[
          styles.voiceButton,
          isRecording && styles.voiceButtonRecording,
        ]}
        onPress={handleVoiceButtonPress}
        disabled={isTranscribing}
      >
        <Text style={styles.buttonText}>
          {isRecording
            ? t("recordingVoice", { sec: recordSecondsLeft })
            : isTranscribing
              ? t("speechTranscribing")
              : t("voiceRecordBtn")}
        </Text>
      </TouchableOpacity>

      {/* Submit Button */}
      <TouchableOpacity
        style={styles.button}
        onPress={handleSubmit}
        disabled={loading || isTranscribing}
      >
        {loading ? (
          <ActivityIndicator color="#fff" />
        ) : (
          <Text style={styles.buttonText}>{t("analyzeBtn")}</Text>
        )}
      </TouchableOpacity>

      {/* Result Card for Moderate / Low / Critical Symptoms */}
      {result && (
        <View
          style={[
            styles.resultCard,
            { borderColor: TIER_COLORS[result.risk_tier] || "#666" },
          ]}
        >
          <View style={styles.resultHeaderRow}>
            <Text
              style={[
                styles.resultTier,
                { color: TIER_COLORS[result.risk_tier] || "#fff" },
              ]}
            >
              {result.risk_tier} Risk Assessment
            </Text>
            {result.risk_tier === "Moderate" && (
              <View style={styles.moderatePill}>
                <Text style={styles.moderatePillText}>Doctor Consult Recommended</Text>
              </View>
            )}
          </View>

          {result.note && <Text style={styles.resultNote}>{result.note}</Text>}

          {/* Matched Specialist Category Banner */}
          {result.specialty_match && (
            <View style={styles.specialtyMatchBox}>
              <Text style={styles.specialtyMatchTitle}>
                🎯 Matched Medical Specialty: {result.specialty_match.specialty}
              </Text>
              <Text style={styles.specialtyMatchSub}>
                Category: {result.specialty_match.category} • Urgency:{" "}
                {result.specialty_match.urgency}
              </Text>
            </View>
          )}

          {/* Doctor Suggestion & Direct Connection Actions */}
          {result.teleconsult?.available && (
            <View style={styles.doctorSuggestionCard}>
              <View style={styles.doctorSuggestionHeader}>
                <Text style={styles.doctorSuggestionTitle}>
                  👨‍⚕️ Suggested Specialist: {result.teleconsult.doctor}
                </Text>
                <Text style={styles.doctorSuggestionHospital}>
                  🏥 {result.teleconsult.hospital} • ⭐ {result.teleconsult.rating || 4.9}
                </Text>
              </View>

              {/* Direct 1-Tap WhatsApp & Call Action Buttons */}
              <View style={styles.directContactRow}>
                <TouchableOpacity
                  style={styles.whatsAppBtn}
                  onPress={() => handleWhatsAppDoctor(result.teleconsult, symptomText)}
                  activeOpacity={0.8}
                >
                  <Text style={styles.whatsAppBtnText}>
                    💬 WhatsApp Consult
                  </Text>
                </TouchableOpacity>

                <TouchableOpacity
                  style={styles.phoneCallBtn}
                  onPress={() => handleCallDoctorDirectly(result.teleconsult.phone_number)}
                  activeOpacity={0.8}
                >
                  <Text style={styles.phoneCallBtnText}>📞 Call</Text>
                </TouchableOpacity>
              </View>

              <TouchableOpacity
                style={styles.viewAllSpecialistsBtn}
                onPress={() =>
                  onOpenTelehealth && onOpenTelehealth(symptomText)
                }
                activeOpacity={0.8}
              >
                <Text style={styles.viewAllSpecialistsBtnText}>
                  🩺 View All {result.specialty_match?.specialty || 'Specialist'} Doctors →
                </Text>
              </TouchableOpacity>
            </View>
          )}
        </View>
      )}

      {/* SOS Immediate Emergency Button */}
      <TouchableOpacity
        style={styles.sosButton}
        onPress={() =>
          onCritical({
            symptom_text: symptomText || "SOS manually triggered by user",
          })
        }
      >
        <Text style={styles.sosButtonText}>🆘 SOS — Immediate Emergency</Text>
        <Text style={styles.sosSubText}>
          Dispatches ambulance & alerts emergency contacts
        </Text>
      </TouchableOpacity>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 18, backgroundColor: "#0f1115", flexGrow: 1 },

  /* Clean Top Header Styling */
  topHeaderContainer: {
    backgroundColor: "#131824",
    borderRadius: 14,
    paddingVertical: 10,
    paddingHorizontal: 14,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: "#1e2838",
  },
  brandRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
  },
  brandBadge: {
    backgroundColor: "#1c2230",
    paddingVertical: 5,
    paddingHorizontal: 10,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#2a3449",
  },
  brandText: {
    color: "#e63946",
    fontWeight: "900",
    fontSize: 15,
  },
  headerRightGroup: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
  },
  statusPill: {
    backgroundColor: "#0d2818",
    paddingVertical: 5,
    paddingHorizontal: 8,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: "#166534",
  },
  statusPillText: {
    color: "#4ade80",
    fontSize: 11,
    fontWeight: "700",
  },
  headerResetBtn: {
    backgroundColor: "#3a151b",
    paddingVertical: 6,
    paddingHorizontal: 10,
    borderRadius: 8,
    borderWidth: 1.2,
    borderColor: "#ef4444",
  },
  headerResetBtnText: {
    color: "#fee2e2",
    fontWeight: "800",
    fontSize: 11,
  },

  /* Profile Summary Chip */
  profileChip: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    backgroundColor: "#161b26",
    padding: 12,
    borderRadius: 10,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: "#263043",
  },
  profileChipName: {
    color: "#f8f9fa",
    fontSize: 14,
    fontWeight: "700",
  },
  profileChipDetails: {
    color: "#94a3b8",
    fontSize: 12,
    marginTop: 2,
  },
  editChipBtn: {
    backgroundColor: "#1f293d",
    paddingVertical: 6,
    paddingHorizontal: 10,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: "#3b82f6",
  },
  editChipText: {
    color: "#60a5fa",
    fontSize: 11,
    fontWeight: "700",
  },

  /* Content */
  title: { fontSize: 24, fontWeight: "800", color: "#fff", marginBottom: 4 },
  subtitle: { fontSize: 13, color: "#8892a0", marginBottom: 16 },

  /* Speech Banners & Typewriter Feedback */
  transcribingBanner: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#0c2340",
    padding: 12,
    borderRadius: 10,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: "#0284c7",
    gap: 10,
  },
  transcribingText: { color: "#38bdf8", fontSize: 13, fontWeight: "700" },

  typingBanner: {
    backgroundColor: "#1e1b4b",
    padding: 10,
    borderRadius: 8,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: "#6366f1",
  },
  typingText: { color: "#a5b4fc", fontSize: 12, fontWeight: "700" },

  reviewBanner: {
    backgroundColor: "#111c2e",
    borderRadius: 12,
    padding: 14,
    marginBottom: 14,
    borderWidth: 1.5,
    borderColor: "#2563eb",
  },
  reviewHeaderRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 8,
  },
  reviewBadge: {
    color: "#60a5fa",
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 0.5,
  },
  countdownBadge: {
    backgroundColor: "#1e3a8a",
    color: "#93c5fd",
    fontSize: 11,
    fontWeight: "800",
    paddingVertical: 3,
    paddingHorizontal: 8,
    borderRadius: 6,
  },
  recognizedQuote: {
    color: "#f1f5f9",
    fontSize: 14,
    fontWeight: "700",
    fontStyle: "italic",
    marginBottom: 12,
    lineHeight: 20,
  },
  reviewActionsRow: {
    flexDirection: "row",
    gap: 8,
  },
  pauseBtn: {
    flex: 1,
    backgroundColor: "#1e293b",
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
    borderWidth: 1,
    borderColor: "#334155",
  },
  pauseBtnText: { color: "#cbd5e1", fontSize: 12, fontWeight: "700" },
  analyzeNowBtn: {
    flex: 1,
    backgroundColor: "#2563eb",
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
  },
  analyzeNowBtnText: { color: "#ffffff", fontSize: 12, fontWeight: "800" },

  /* Input */
  inputContainer: { position: "relative" },
  input: {
    backgroundColor: "#1c212c",
    color: "#fff",
    borderRadius: 10,
    padding: 14,
    marginBottom: 12,
    fontSize: 15,
    borderWidth: 1,
    borderColor: "#283244",
    textAlignVertical: "top",
  },
  typingIndicatorDot: {
    position: "absolute",
    right: 14,
    top: 14,
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: "#60a5fa",
  },

  switchRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 16,
    backgroundColor: "#161b26",
    padding: 12,
    borderRadius: 10,
  },
  switchLabel: { color: "#cbd5e1", fontSize: 14, fontWeight: "500" },

  voiceButton: {
    backgroundColor: "#2563eb",
    borderRadius: 10,
    padding: 15,
    alignItems: "center",
    marginBottom: 12,
    borderWidth: 1,
    borderColor: "#3b82f6",
  },
  voiceButtonRecording: {
    backgroundColor: "#dc2626",
    borderColor: "#ef4444",
  },
  button: {
    backgroundColor: "#e63946",
    borderRadius: 10,
    padding: 16,
    alignItems: "center",
    shadowColor: "#e63946",
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 8,
    elevation: 4,
  },
  buttonText: { color: "#fff", fontWeight: "700", fontSize: 15 },

  /* Results Card */
  resultCard: {
    marginTop: 20,
    padding: 18,
    borderRadius: 14,
    borderWidth: 2,
    backgroundColor: "#151a24",
  },
  resultHeaderRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
  },
  resultTier: { fontSize: 20, fontWeight: "800" },
  moderatePill: {
    backgroundColor: "#451a03",
    paddingVertical: 3,
    paddingHorizontal: 8,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: "#d97706",
  },
  moderatePillText: { color: "#fcd34d", fontSize: 10, fontWeight: "800" },
  resultNote: { color: "#cbd5e1", marginTop: 8, fontSize: 13, lineHeight: 18 },

  specialtyMatchBox: {
    backgroundColor: "#0d131f",
    padding: 12,
    borderRadius: 8,
    marginTop: 12,
    borderWidth: 1,
    borderColor: "#1e3a8a",
  },
  specialtyMatchTitle: { color: "#60a5fa", fontWeight: "800", fontSize: 13 },
  specialtyMatchSub: { color: "#94a3b8", fontSize: 11, marginTop: 2 },

  /* Doctor Suggestion & Direct Connection Card */
  doctorSuggestionCard: {
    backgroundColor: "#101827",
    borderRadius: 10,
    padding: 14,
    marginTop: 12,
    borderWidth: 1,
    borderColor: "#1f293d",
  },
  doctorSuggestionHeader: { marginBottom: 10 },
  doctorSuggestionTitle: { color: "#ffffff", fontSize: 15, fontWeight: "800" },
  doctorSuggestionHospital: { color: "#94a3b8", fontSize: 12, marginTop: 2 },

  directContactRow: { flexDirection: "row", gap: 8, marginBottom: 8 },
  whatsAppBtn: {
    flex: 2,
    backgroundColor: "#25d366",
    paddingVertical: 12,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  whatsAppBtnText: { color: "#000", fontWeight: "900", fontSize: 13 },
  phoneCallBtn: {
    flex: 1,
    backgroundColor: "#2563eb",
    paddingVertical: 12,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  phoneCallBtnText: { color: "#fff", fontWeight: "800", fontSize: 13 },

  viewAllSpecialistsBtn: {
    backgroundColor: "#1a2233",
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
    borderWidth: 1,
    borderColor: "#2d3748",
  },
  viewAllSpecialistsBtnText: { color: "#38bdf8", fontWeight: "700", fontSize: 12 },

  sosButton: {
    backgroundColor: "#8b0000",
    borderRadius: 14,
    padding: 18,
    alignItems: "center",
    marginTop: 28,
    borderWidth: 1,
    borderColor: "#e63946",
  },
  sosButtonText: { color: "#fff", fontWeight: "900", fontSize: 17 },
  sosSubText: { color: "#fca5a5", fontSize: 11, marginTop: 4 },

  iotBadge: {
    backgroundColor: "#0d2818",
    borderWidth: 1,
    borderColor: "#2ecc71",
    borderRadius: 8,
    paddingVertical: 6,
    paddingHorizontal: 12,
    marginBottom: 8,
    flexDirection: "row",
    alignItems: "center",
  },
  iotBadgeText: {
    color: "#2ecc71",
    fontSize: 12,
    fontWeight: "800",
  },
});
