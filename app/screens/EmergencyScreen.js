import React, { useEffect, useRef, useState } from "react";
import {
  View,
  Text,
  TouchableOpacity,
  StyleSheet,
  Alert,
  Linking,
  ScrollView,
  ActivityIndicator,
  Platform,
} from "react-native";
import * as Location from "expo-location";
import { Camera, CameraView } from "expo-camera";
import { api, getApiBase } from "../api";
import {
  selectNearestAmbulanceOffline,
  matchHospitalOffline,
  computeOfflineRoute,
} from "../offline/offlineRouting";
import { offlineStorage } from "../offline/offlineStorage";
import { useLanguage } from "../i18n/LanguageContext";

const COUNTDOWN_SECONDS = 10;

export default function EmergencyScreen({ userId, payload, onDone, onOpenCall }) {
  const { t, language } = useLanguage();
  const [secondsLeft, setSecondsLeft] = useState(COUNTDOWN_SECONDS);
  const [status, setStatus] = useState("counting");
  const [dispatchInfo, setDispatchInfo] = useState(null);
  const [callSession, setCallSession] = useState(null);
  const [verificationStatus, setVerificationStatus] = useState("pending");
  const [checkingStatus, setCheckingStatus] = useState(false);
  const [isOfflineEmergency, setIsOfflineEmergency] = useState(false);
  const [hasCameraPermission, setHasCameraPermission] = useState(false);
  const [capturedPhotoFilename, setCapturedPhotoFilename] = useState(null);
  const [capturedVideoFilename, setCapturedVideoFilename] = useState(null);
  const [videoAnalysisResult, setVideoAnalysisResult] = useState(null);
  const [isRecordingVideo, setIsRecordingVideo] = useState(false);
  const cameraRef = useRef(null);
  const timerRef = useRef(null);
  const pollIntervalRef = useRef(null);

  useEffect(() => {
    // Request camera permission for emergency photo snapshot
    (async () => {
      try {
        if (Camera && Camera.requestCameraPermissionsAsync) {
          const { status: permStatus } = await Camera.requestCameraPermissionsAsync();
          setHasCameraPermission(permStatus === "granted");
        }
      } catch (err) {
        console.log("Camera permission check:", err.message);
      }
    })();
  }, []);

  useEffect(() => {
    timerRef.current = setInterval(() => {
      setSecondsLeft((s) => {
        if (s <= 1) {
          clearInterval(timerRef.current);
          fireEmergency();
          return 0;
        }
        return s - 1;
      });
    }, 1000);

    return () => {
      clearInterval(timerRef.current);
      if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const cancel = () => {
    clearInterval(timerRef.current);
    if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
    setStatus("cancelled");
  };

  const getLiveLocation = async () => {
    let lat = 12.9716;
    let lon = 77.5946;
    try {
      const { status: permStatus } =
        await Location.requestForegroundPermissionsAsync();
      if (permStatus === "granted") {
        const position = await Location.getCurrentPositionAsync({
          accuracy: Location.Accuracy.High,
        });
        lat = position.coords.latitude;
        lon = position.coords.longitude;
      }
    } catch (err) {
      // Fallback to default
    }
    return { lat, lon };
  };

  const openWhatsAppDirect = async (
    phone,
    profileName,
    locationText,
    locationUrl,
    symptomText,
    ambulanceEta,
    hospitalName,
    customMessage
  ) => {
    let cleanPhone = (phone || "").replace(/[^0-9]/g, "");
    if (cleanPhone.length === 10) {
      cleanPhone = "91" + cleanPhone;
    }
    if (!cleanPhone) return;

    let textToSend = customMessage;
    if (!textToSend) {
      textToSend =
        `🚨 EMERGENCY SOS ALERT!\n` +
        `Patient: ${profileName || "User"}\n` +
        `Condition: ${symptomText || "Immediate Assistance Needed"}\n` +
        `Location: ${locationText || "Location shared"}\n` +
        `Map: ${locationUrl || ""}\n` +
        `Ambulance ETA: ${ambulanceEta || "N/A"} min\n` +
        `Hospital: ${hospitalName || "N/A"}`;
    }

    const message = encodeURIComponent(textToSend);
    const url = `whatsapp://send?phone=${cleanPhone}&text=${message}`;
    try {
      const supported = await Linking.canOpenURL(url);
      if (supported) {
        await Linking.openURL(url);
      } else {
        await Linking.openURL(`https://wa.me/${cleanPhone}?text=${message}`);
      }
    } catch (e) {
      openSingleSMS(phone, textToSend);
    }
  };

  const openPhoneCall = (phone) => {
    const cleanPhone = (phone || "").replace(/[^0-9+]/g, "");
    if (cleanPhone) {
      Linking.openURL(`tel:${cleanPhone}`);
    }
  };

  const openSingleSMS = (phone, message) => {
    let cleanPhone = (phone || "").replace(/[^0-9+]/g, "");
    if (cleanPhone.length === 10 && !cleanPhone.startsWith("+")) {
      cleanPhone = "+91" + cleanPhone;
    }
    const encodedMsg = encodeURIComponent(
      message || "🚨 EMERGENCY: I need immediate medical help!"
    );
    const separator = Platform.OS === "ios" ? "&" : "?";
    Linking.openURL(`sms:${cleanPhone}${separator}body=${encodedMsg}`);
  };

  const openMultiSMS = (contacts, message) => {
    if (!contacts || contacts.length === 0) return;
    const phoneList = contacts
      .map((c) => {
        let p = (c.phone || c.phone_number || "").replace(/[^0-9+]/g, "");
        if (p.length === 10 && !p.startsWith("+")) {
          p = "+91" + p;
        }
        return p;
      })
      .filter(Boolean)
      .join(Platform.OS === "ios" ? "&" : ",");
    const encodedMsg = encodeURIComponent(
      message || "🚨 EMERGENCY: I need immediate medical help!"
    );
    const separator = Platform.OS === "ios" ? "&" : "?";
    Linking.openURL(`sms:${phoneList}${separator}body=${encodedMsg}`);
  };

  const refreshDispatchStatus = async (dispatchId) => {
    if (!dispatchId || isOfflineEmergency) return;
    setCheckingStatus(true);
    try {
      const res = await api.getDispatchStatus(dispatchId);
      if (res && res.verification_status) {
        setVerificationStatus(res.verification_status);
      }
    } catch (err) {
      console.log("Status check error:", err.message);
    } finally {
      setCheckingStatus(false);
    }
  };

  const captureEmergencyPhoto = async () => {
    if (!cameraRef.current || !hasCameraPermission) return null;
    try {
      const photo = await cameraRef.current.takePictureAsync({
        quality: 0.35,
        base64: true,
        skipProcessing: true,
      });
      if (photo && photo.base64) {
        const res = await api.uploadEmergencyPhoto({
          user_id: userId,
          image_base64: photo.base64,
        });
        return res?.filename || null;
      }
    } catch (err) {
      console.log("Silent emergency photo capture:", err.message);
    }
    return null;
  };

  const captureEmergencyVideoAndAnalyze = async (querySymptom) => {
    if (!cameraRef.current || !hasCameraPermission) return null;
    try {
      setIsRecordingVideo(true);
      const videoPromise = cameraRef.current.recordAsync
        ? cameraRef.current.recordAsync({ maxDuration: 5 })
        : null;

      if (!videoPromise) return null;
      const videoData = await videoPromise;
      setIsRecordingVideo(false);

      if (videoData && videoData.uri) {
        const uploadRes = await api.uploadEmergencyVideo(userId, videoData.uri, querySymptom);
        if (uploadRes?.filename) {
          setCapturedVideoFilename(uploadRes.filename);
          if (uploadRes.video_analysis) {
            setVideoAnalysisResult(uploadRes.video_analysis);
          }
          return uploadRes.filename;
        }
      }
    } catch (err) {
      console.log("Emergency video capture error:", err.message);
      setIsRecordingVideo(false);
    }
    return null;
  };

  const fireEmergency = async () => {
    const { lat, lon } = await getLiveLocation();
    const querySymptom = payload?.symptom_text || "Critical Medical Emergency";

    // 1. Silently capture snapshot photo
    let photoFilename = null;
    try {
      photoFilename = await captureEmergencyPhoto();
      if (photoFilename) setCapturedPhotoFilename(photoFilename);
    } catch (err) {
      // Graceful fallback
    }

    // 2. Silently capture distress video clip and evaluate reaction
    let videoFilename = null;
    try {
      videoFilename = await captureEmergencyVideoAndAnalyze(querySymptom);
      if (videoFilename) setCapturedVideoFilename(videoFilename);
    } catch (err) {
      // Graceful fallback
    }

    try {
      const res = await api.triggerEmergency({
        user_id: userId,
        lat,
        lon,
        symptom_text: querySymptom,
        repeat_calls: 2,
        photo_filename: photoFilename,
        video_filename: videoFilename,
      });

      setDispatchInfo(res);
      if (res.call_session) {
        setCallSession(res.call_session);
      }
      setVerificationStatus(res.verification_status || "pending");
      setIsOfflineEmergency(false);
      setStatus("dispatched");

      // Set up periodic polling for driver verification & sequential call escalation status
      if (res.dispatch_id || res.call_session?.session_id) {
        const activeSid = res.call_session?.session_id;
        pollIntervalRef.current = setInterval(async () => {
          if (res.dispatch_id) refreshDispatchStatus(res.dispatch_id);
          if (activeSid) {
            try {
              const latestCall = await api.getCallSession(activeSid);
              if (latestCall) setCallSession(latestCall);
            } catch (e) { }
          }
        }, 2000);
      }
    } catch (err) {
      console.log("Cloud unreachable. Running On-Device Offline Emergency Loop (Airplane Mode)...");
      setIsOfflineEmergency(true);

      // 1. On-Device Nearest Ambulance Selection (Phase 6 Offline)
      const offlineAmbulance = selectNearestAmbulanceOffline(lat, lon);

      // 2. On-Device Specialty Hospital Match (Phase 7 Offline)
      const offlineHospital = matchHospitalOffline(querySymptom, lat, lon);

      // 3. On-Device Route Graph Computation
      const offlineRoute = computeOfflineRoute(
        offlineAmbulance.driver_lat,
        offlineAmbulance.driver_lon,
        lat,
        lon
      );

      // 4. Cached Profile & Contacts
      const cachedProfile = await offlineStorage.getCachedProfile();
      const cachedContacts = await offlineStorage.getCachedContacts();

      const profileName = cachedProfile?.name || "Patient";
      const locText = `Lat: ${lat.toFixed(4)}, Lon: ${lon.toFixed(4)} (Bengaluru)`;
      const locUrl = `https://maps.google.com/?q=${lat},${lon}`;

      const offlineEmergencyMsg =
        `🚨 RAPID EMERGENCY DISPATCH (Offline SMS)\n` +
        `━━━━━━━━━━━━━━━━━━━━━━━━━\n` +
        `👤 PATIENT: ${profileName}\n` +
        `⚠️ CONDITION: ${querySymptom}\n` +
        `📍 GPS LOCATION: ${locText}\n` +
        `🗺️ LIVE MAP: ${locUrl}\n` +
        `━━━━━━━━━━━━━━━━━━━━━━━━━\n` +
        `🚑 AMBULANCE: ${offlineAmbulance.driver_name} (${offlineAmbulance.vehicle_number || "KA-01-108"})\n` +
        ` • Driver Phone: ${offlineAmbulance.driver_phone || "+919886012345"}\n` +
        ` • Distance & ETA: ${offlineAmbulance.distance_km || "3.5"} km | ${offlineAmbulance.eta_minutes} min\n` +
        `━━━━━━━━━━━━━━━━━━━━━━━━━\n` +
        `🏥 DESTINATION HOSPITAL:\n` +
        ` • Hospital: ${offlineHospital.hospital}\n` +
        ` • ER Desk Phone: ${offlineHospital.phone || "+918026304050"}\n` +
        ` • Address: ${offlineHospital.address || "Bengaluru"}`;

      const offlinePayload = {
        status: "dispatched offline via cellular SMS",
        is_offline: true,
        dispatch_id: `offline_disp_${Date.now()}`,
        verification_status: "verified_locally",
        profile_name: profileName,
        location: locText,
        location_url: locUrl,
        ambulance: offlineAmbulance,
        hospital: offlineHospital,
        route_optimization: offlineRoute,
        emergency_message: offlineEmergencyMsg,
        all_contacts: cachedContacts.length > 0 ? cachedContacts : [
          { name: "Family Contact 1", phone_number: "+919353905332" },
          { name: "Family Contact 2", phone_number: "+917019844239" },
        ],
      };

      // 5. Enqueue event for cloud sync when connection returns
      await offlineStorage.enqueueEvent("trigger_emergency", {
        user_id: userId,
        lat,
        lon,
        symptom_text: querySymptom,
        offline_timestamp: new Date().toISOString(),
      });

      setDispatchInfo(offlinePayload);
      setVerificationStatus("verified_locally");
      setStatus("dispatched");
    }
  };


  if (status === "cancelled") {
    return (
      <View style={styles.containerCenter}>
        <Text style={styles.okText}>Glad you're OK.</Text>
        <Text style={styles.okSubtext}>The emergency countdown was stopped.</Text>
        <TouchableOpacity style={styles.doneButton} onPress={onDone}>
          <Text style={styles.buttonText}>Back to App</Text>
        </TouchableOpacity>
      </View>
    );
  }

  if (status === "dispatched") {
    const contactsList = dispatchInfo?.all_contacts || [];
    const contactDetails = dispatchInfo?.contact_details || [];
    const ambulance = dispatchInfo?.ambulance;
    const dispatchId = dispatchInfo?.dispatch_id;
    const routeOpt = dispatchInfo?.route_optimization;

    const isVerified = verificationStatus === "verified";
    const isFalseAlarm = verificationStatus === "false_alarm";

    return (
      <ScrollView contentContainerStyle={styles.scrollContainer}>
        {/* Header — Hybrid Calling Mode (ONLINE: Agora A/V | OFFLINE: SIM Dialler) */}
        <View style={styles.headerBox}>
          <Text style={styles.dispatchTitle}>
            {dispatchInfo?.is_offline
              ? "OFFLINE – SIM Phone Call"
              : callSession?.status === "answered" || callSession?.status === "acknowledged" || callSession?.provider_confirmed
                ? "🚨 Emergency Broadcast Active"
                : "ONLINE – Agora Video/Voice"}
          </Text>
          <Text style={styles.dispatchSubtitle}>
            {dispatchInfo?.is_offline
              ? "Internet unavailable. SOS is saved locally. Use your phone's SIM dialler below to place a normal voice call (video requires internet)."
              : callSession?.provider === "agora"
                ? "Online mode active: sequential Agora audio/video calling (1 → 2 → 3) with Telegram backup and SIM fallback."
                : "Check individual contact status below. Use SIM Call or 112 anytime if needed."}
          </Text>
          {capturedPhotoFilename && (
            <View style={{ marginTop: 8, backgroundColor: "rgba(56, 189, 248, 0.15)", padding: 6, borderRadius: 6, borderWidth: 1, borderColor: "#38bdf8" }}>
              <Text style={{ color: "#38bdf8", fontSize: 11, fontWeight: "bold", textAlign: "center" }}>
                📸 Emergency Snapshot Photo Sent to Responders ({capturedPhotoFilename})
              </Text>
            </View>
          )}
          {capturedVideoFilename && (
            <View style={{ marginTop: 8, backgroundColor: "rgba(168, 85, 247, 0.15)", padding: 6, borderRadius: 6, borderWidth: 1, borderColor: "#a855f7" }}>
              <Text style={{ color: "#c084fc", fontSize: 11, fontWeight: "bold", textAlign: "center" }}>
                🎥 Live Distress Video Stream Attached ({capturedVideoFilename})
              </Text>
            </View>
          )}
          {dispatchInfo?.is_offline && (
            <View style={{ marginTop: 10, gap: 8 }}>
              <View style={{ backgroundColor: "rgba(245, 158, 11, 0.2)", padding: 6, borderRadius: 6, borderWidth: 1, borderColor: "#f59e0b" }}>
                <Text style={{ color: "#fbbf24", fontSize: 11, fontWeight: "bold", textAlign: "center" }}>
                  🛰️ OFFLINE MODE: Call directly using your Phone SIM (No Internet Needed)
                </Text>
              </View>
              <View style={{ flexDirection: "row", gap: 8 }}>
                {contactsList[0]?.phone_number && (
                  <TouchableOpacity
                    style={{ flex: 1, backgroundColor: "#059669", paddingVertical: 11, borderRadius: 10, alignItems: "center" }}
                    onPress={() => openPhoneCall(contactsList[0].phone_number)}
                  >
                    <Text style={{ color: "#fff", fontWeight: "800", fontSize: 12.5 }}>
                      📱 Call {contactsList[0].name || "Contact 1"}
                    </Text>
                  </TouchableOpacity>
                )}
                {contactsList[0]?.phone_number && (
                  <TouchableOpacity
                    style={{ backgroundColor: "#0284c7", paddingVertical: 11, paddingHorizontal: 14, borderRadius: 10, alignItems: "center" }}
                    onPress={() => openSingleSMS(contactsList[0].phone_number, dispatchInfo?.emergency_message)}
                  >
                    <Text style={{ color: "#fff", fontWeight: "800", fontSize: 12.5 }}>✉️ SMS</Text>
                  </TouchableOpacity>
                )}
                <TouchableOpacity
                  style={{ backgroundColor: "#dc2626", paddingVertical: 11, paddingHorizontal: 14, borderRadius: 10, alignItems: "center" }}
                  onPress={() => openPhoneCall("112")}
                >
                  <Text style={{ color: "#fff", fontWeight: "900", fontSize: 12.5 }}>🚑 112</Text>
                </TouchableOpacity>
              </View>
            </View>
          )}
        </View>

        {/* Hybrid Emergency Calling Card (ONLINE: Agora A/V | SIM fallback) */}
        {callSession && !dispatchInfo?.is_offline && (
          <View style={{ backgroundColor: "#141925", borderRadius: 14, padding: 14, marginBottom: 14, borderWidth: 1.5, borderColor: (callSession.status === "acknowledged" || callSession.status === "answered") ? "#22c55e" : callSession.status === "unreachable" ? "#ef4444" : "#38bdf8" }}>
            <Text style={{ color: "#38bdf8", fontWeight: "800", fontSize: 11, marginBottom: 4, letterSpacing: 0.6 }}>
              {callSession.provider === "agora" ? "● ONLINE – AGORA VIDEO / VOICE" : `● ${(callSession.provider || "EXOTEL").toUpperCase()} CALLING`}
            </Text>
            <Text style={{ color: "#fff", fontWeight: "900", fontSize: 14, marginBottom: 4 }}>
              {callSession.status === "acknowledged"
                ? `✅ Acknowledged (Press-1) by ${callSession.answered_contact?.name || "Contact"}`
                : callSession.status === "answered"
                  ? `🟢 Connected to ${callSession.answered_contact?.name || "Emergency Contact"}`
                  : callSession.status === "unreachable"
                    ? "🔴 Emergency Contacts Unreachable — SOS Retained"
                    : `📞 Calling ${callSession.attempt_number || 1}/${callSession.total_contacts || 1}: ${callSession.current_contact?.name || "Contact"} (${(callSession.provider_status || callSession.status || "").toUpperCase()})`}
            </Text>
            <Text style={{ color: "#94a3b8", fontSize: 12, marginBottom: 8 }}>
              {callSession.status === "acknowledged" || callSession.status === "answered"
                ? "Escalation stopped automatically. You can toggle video on/off inside the same Agora call."
                : callSession.status === "unreachable"
                  ? "Nobody answered. Retry restarts sequentially from Contact #1 (or use SIM Call below)."
                  : `Ringing sequentially (${callSession.seconds_remaining ?? 0}s left before moving to next contact).`}
            </Text>

            {/* Per-contact attempt reasons */}
            {Array.isArray(callSession.attempts_log) && callSession.attempts_log.length > 0 && (
              <View style={{ gap: 4, marginBottom: 10 }}>
                {callSession.attempts_log.map((a, idx) => (
                  <View key={`${a.contact_id || idx}_${idx}`} style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start" }}>
                    <Text style={{ color: "#cbd5e1", fontSize: 11.5, flex: 1 }}>
                      #{idx + 1} {a.contact_name}: {(a.exotel_status || a.status || "").toUpperCase()}
                      {a.failure_reason ? ` — ${a.failure_reason}` : ""}
                    </Text>
                  </View>
                ))}
              </View>
            )}

            <View style={{ flexDirection: "row", gap: 8, flexWrap: "wrap" }}>
              {onOpenCall && (callSession.status === "ringing" || callSession.status === "answered" || callSession.status === "acknowledged") && (
                <TouchableOpacity
                  style={{ flex: 1, backgroundColor: "#2563eb", paddingVertical: 10, borderRadius: 10, alignItems: "center" }}
                  onPress={() => onOpenCall({ session: callSession, agora: callSession.patient_credentials, role: "patient", initialMode: callSession.call_mode || "audio" })}
                >
                  <Text style={{ color: "#fff", fontWeight: "800", fontSize: 12.5 }}>
                    {callSession.provider === "agora" ? "📹 Open Agora Call" : "📞 View Call Status"}
                  </Text>
                </TouchableOpacity>
              )}
              {callSession.current_contact?.phone_number && (
                <TouchableOpacity
                  style={{ backgroundColor: "#059669", paddingVertical: 10, paddingHorizontal: 12, borderRadius: 10, alignItems: "center" }}
                  onPress={() => openPhoneCall(callSession.current_contact.phone_number)}
                >
                  <Text style={{ color: "#fff", fontWeight: "800", fontSize: 12.5 }}>
                    📱 Call {callSession.current_contact.name || "Contact"} (SIM)
                  </Text>
                </TouchableOpacity>
              )}
              {callSession.status === "unreachable" && (
                <TouchableOpacity
                  style={{ flex: 1, backgroundColor: "#f59e0b", paddingVertical: 10, borderRadius: 10, alignItems: "center" }}
                  onPress={async () => {
                    try {
                      const ret = await api.retryCall(callSession.session_id);
                      if (ret?.session) setCallSession(ret.session);
                    } catch (e) { }
                  }}
                >
                  <Text style={{ color: "#fff", fontWeight: "800", fontSize: 12.5 }}>🔄 Retry Calling</Text>
                </TouchableOpacity>
              )}
              {callSession.status === "ringing" && (
                <TouchableOpacity
                  style={{ backgroundColor: "#dc2626", paddingVertical: 10, paddingHorizontal: 14, borderRadius: 10, alignItems: "center" }}
                  onPress={async () => {
                    try {
                      const c = await api.cancelCall(callSession.session_id);
                      if (c?.session) setCallSession(c.session);
                    } catch (e) { }
                  }}
                >
                  <Text style={{ color: "#fff", fontWeight: "800", fontSize: 12.5 }}>Cancel</Text>
                </TouchableOpacity>
              )}
            </View>
          </View>
        )}

        {/* AI Video Reaction & Distress Detection Telemetry Card */}
        {videoAnalysisResult && (
          <View style={styles.videoAnalysisCard}>
            <View style={styles.videoAnalysisHeader}>
              <Text style={styles.videoAnalysisTitle}>
                🧠 AI VIDEO REACTION & DISTRESS ANALYSIS
              </Text>
              <View style={styles.aiBadge}>
                <Text style={styles.aiBadgeText}>
                  {Math.round((videoAnalysisResult.distress_score || 0.95) * 100)}% DISTRESS
                </Text>
              </View>
            </View>

            <Text style={styles.primaryReactionText}>
              🩺 {videoAnalysisResult.primary_reaction}
            </Text>

            {videoAnalysisResult.observed_symptoms && (
              <View style={styles.symptomsList}>
                {videoAnalysisResult.observed_symptoms.map((sym, idx) => (
                  <Text key={idx} style={styles.symptomBullet}>
                    • {sym}
                  </Text>
                ))}
              </View>
            )}

            <Text style={styles.clinicalSummaryText}>
              📋 <Text style={{ fontWeight: "700" }}>EMS Summary:</Text> {videoAnalysisResult.clinical_summary}
            </Text>

            {capturedVideoFilename && (
              <TouchableOpacity
                style={styles.watchVideoBtn}
                onPress={() => Linking.openURL(`${getApiBase()}/emergency-video/${capturedVideoFilename}`)}
              >
                <Text style={styles.watchVideoBtnText}>
                  ▶️ Watch Emergency Video Clip
                </Text>
              </TouchableOpacity>
            )}
          </View>
        )}

        {/* Feature 1: Ambulance Dispatch & Anti-Prank Verification Status Card */}
        <View style={styles.driverCard}>
          <View style={styles.driverCardHeader}>
            <View style={{ flex: 1 }}>
              <Text style={styles.driverCardLabel}>
                🚑 ASSIGNED AMBULANCE & DRIVER
              </Text>
              <Text style={styles.driverName}>
                {ambulance?.driver_name || "EMS Rapid Responder"}
              </Text>
              <Text style={styles.driverVehicle}>
                Vehicle: {ambulance?.vehicle_number || "KA-01-EA-1081"} • {ambulance?.base_station || "Central Hub"}
              </Text>
            </View>

            <TouchableOpacity
              style={styles.refreshBtn}
              onPress={() => refreshDispatchStatus(dispatchId)}
              disabled={checkingStatus}
            >
              {checkingStatus ? (
                <ActivityIndicator size="small" color="#38bdf8" />
              ) : (
                <Text style={styles.refreshBtnText}>🔄 Refresh</Text>
              )}
            </TouchableOpacity>
          </View>

          {/* Anti-Prank Verification Status Badge */}
          <View style={styles.antiPrankBox}>
            <Text style={styles.antiPrankTitle}>
              🛡️ Anti-Prank Driver Verification Protocol:
            </Text>
            <View
              style={[
                styles.verificationBadge,
                isVerified
                  ? styles.badgeVerified
                  : isFalseAlarm
                    ? styles.badgeRejected
                    : styles.badgePending,
              ]}
            >
              <Text
                style={[
                  styles.verificationBadgeText,
                  isVerified
                    ? styles.badgeTextVerified
                    : isFalseAlarm
                      ? styles.badgeTextRejected
                      : styles.badgeTextPending,
                ]}
              >
                {isVerified
                  ? "✅ DRIVER VERIFIED — EN ROUTE (ROUTE LOCKED)"
                  : isFalseAlarm
                    ? "❌ CANCELLED / FALSE ALARM FLAGGED"
                    : "🟡 VERIFICATION IN PROGRESS (Driver Calling Patient)"}
              </Text>
            </View>
            <Text style={styles.antiPrankSub}>
              {isVerified
                ? "The ambulance driver has verbally confirmed your emergency and activated Green Corridor priority navigation."
                : "Driver is calling patient & emergency contact before vehicle rollout to prevent prank/false alarms."}
            </Text>
          </View>

          {/* Driver Actions & Web Portals */}
          <View style={styles.driverActionsRow}>
            {ambulance?.driver_phone && (
              <TouchableOpacity
                style={styles.driverCallBtn}
                onPress={() => openPhoneCall(ambulance.driver_phone)}
              >
                <Text style={styles.driverCallBtnText}>
                  📞 Call Driver ({ambulance.driver_phone})
                </Text>
              </TouchableOpacity>
            )}

            {dispatchId && (
              <TouchableOpacity
                style={styles.driverPortalBtn}
                onPress={() =>
                  Linking.openURL(
                    `${getApiBase()}/driver-verification/${dispatchId}`
                  )
                }
              >
                <Text style={styles.driverPortalBtnText}>
                  🛡️ Driver Verification Portal
                </Text>
              </TouchableOpacity>
            )}
          </View>

          {/* SUMO & Route Optimization Simulation Button */}
          <TouchableOpacity
            style={styles.sumoSimBtn}
            onPress={() => Linking.openURL(`${getApiBase()}/simulation/sumo`)}
          >
            <Text style={styles.sumoSimBtnText}>
              🚦 View SUMO Route Optimization Simulation
            </Text>
            <Text style={styles.sumoSimSub}>
              Green wave traffic preemption & live telemetry
            </Text>
          </TouchableOpacity>
        </View>

        {/* Rapid Multi-Channel Broadcast Actions */}
        <View style={styles.broadcastActionCard}>
          <Text style={styles.broadcastActionTitle}>
            📢 ALERT TARGET: EMERGENCY CONTACT
          </Text>
          <Text style={styles.broadcastActionSub}>
            Emergency alerts are dispatched directly to your emergency contact's phone number below (NOT to your own phone):
          </Text>

          {contactsList.length > 0 && (
            <View style={{ backgroundColor: "rgba(56, 189, 248, 0.1)", padding: 8, borderRadius: 8, marginBottom: 12, borderWidth: 1, borderColor: "rgba(56, 189, 248, 0.3)" }}>
              <Text style={{ color: "#38bdf8", fontWeight: "700", fontSize: 13 }}>
                👤 Recipient Contact: {contactsList[0]?.name || "Emergency Contact"} ({contactsList[0]?.phone || contactsList[0]?.phone_number})
              </Text>
              <Text style={{ color: "#94a3b8", fontSize: 11, marginTop: 2 }}>
                Tapping the buttons below will send the alert message to their number.
              </Text>
            </View>
          )}

          <View style={styles.broadcastBtnRow}>
            <TouchableOpacity
              style={styles.broadcastSmsBtnLarge}
              onPress={() => {
                const targetContacts = contactsList.length > 0 ? contactsList : contactDetails;
                const firstContact = targetContacts[0];
                const fallbackMsg = `🚨 EMERGENCY ALERT for ${dispatchInfo?.profile_name || "Patient"}!\nSymptom: ${payload?.symptom_text || "Critical Medical Emergency"}\nLocation: ${dispatchInfo?.location || "Live Location"}\nMap: ${dispatchInfo?.location_url || ""}\nAmbulance ETA: ${ambulance?.eta_minutes || "8"} min (Driver: ${ambulance?.driver_phone || "108"})\nHospital: ${dispatchInfo?.hospital?.hospital || "Nearest ER"}`;
                openMultiSMS(targetContacts, dispatchInfo?.emergency_message || fallbackMsg);
              }}
            >
              <Text style={styles.broadcastBtnLargeText}>📲 Send SMS to Contact</Text>
              <Text style={styles.broadcastBtnLargeSub}>Direct SIM • Free</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.broadcastWABtnLarge}
              onPress={() => {
                const targetContacts = contactsList.length > 0 ? contactsList : contactDetails;
                const firstContact = targetContacts[0];
                const phone = firstContact?.phone || firstContact?.phone_number || "";
                const fallbackMsg = `🚨 EMERGENCY ALERT for ${dispatchInfo?.profile_name || "Patient"}!\nSymptom: ${payload?.symptom_text || "Critical Medical Emergency"}\nLocation: ${dispatchInfo?.location || "Live Location"}\nMap: ${dispatchInfo?.location_url || ""}\nAmbulance ETA: ${ambulance?.eta_minutes || "8"} min (Driver: ${ambulance?.driver_phone || "108"})\nHospital: ${dispatchInfo?.hospital?.hospital || "Nearest ER"}`;
                openWhatsAppDirect(
                  phone,
                  dispatchInfo?.profile_name,
                  dispatchInfo?.location,
                  dispatchInfo?.location_url,
                  payload?.symptom_text,
                  ambulance?.eta_minutes,
                  dispatchInfo?.hospital?.hospital,
                  dispatchInfo?.emergency_message || fallbackMsg
                );
              }}
            >
              <Text style={styles.broadcastBtnLargeText}>💬 Send WhatsApp to Contact</Text>
              <Text style={styles.broadcastBtnLargeSub}>Live GPS Map & ETA</Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* GPS Location Card */}
        {dispatchInfo?.location_url && (
          <TouchableOpacity
            style={styles.cardLocation}
            onPress={() => Linking.openURL(dispatchInfo.location_url)}
          >
            <Text style={styles.cardLocationTitle}>
              📍 Dispatched GPS Location (Tap to view map)
            </Text>
            <Text style={styles.cardLocationText}>{dispatchInfo.location}</Text>
          </TouchableOpacity>
        )}

        {/* Stats Row */}
        <View style={styles.infoRow}>
          {ambulance && (
            <View style={styles.infoBox}>
              <Text style={styles.infoLabel}>Ambulance Unit</Text>
              <Text style={styles.infoValue}>
                {ambulance.eta_minutes} mins ({ambulance.distance_km} km)
              </Text>
              <Text style={{ color: "#94a3b8", fontSize: 11, marginTop: 2 }}>
                Driver: {ambulance.driver_phone || "108"}
              </Text>
            </View>
          )}
          {dispatchInfo?.hospital && (
            <TouchableOpacity
              style={[styles.infoBox, { borderColor: "#38bdf8", borderWidth: 1 }]}
              onPress={() => {
                const hospPhone = dispatchInfo.hospital.phone || "+918026304050";
                openPhoneCall(hospPhone);
              }}
            >
              <Text style={styles.infoLabel}>Target Hospital (Tap to Call)</Text>
              <Text style={styles.infoValue} numberOfLines={1}>
                {dispatchInfo.hospital.hospital}
              </Text>
              <Text style={{ color: "#38bdf8", fontSize: 11, marginTop: 2, fontWeight: "700" }}>
                📞 ER Desk: {dispatchInfo.hospital.phone || "+918026304050"}
              </Text>
            </TouchableOpacity>
          )}
        </View>

        {/* Emergency Contacts List */}
        <Text style={styles.sectionHeader}>
          Emergency Contact Alert Recipients ({contactsList.length || contactDetails.length})
        </Text>

        {(contactDetails.length > 0 ? contactDetails : contactsList).map(
          (contact, index) => {
            const name = contact.name || `Contact ${index + 1}`;
            const phone = contact.phone || contact.phone_number || "";
            const telegramChatId = contact.telegram_chat_id || "";
            const tgSuccess = contact.telegram?.success;
            const callSuccess = contact.call?.success;
            const waSuccess = contact.whatsapp?.success;

            const contactMsg = dispatchInfo?.emergency_message ||
              `🚨 EMERGENCY ALERT for ${dispatchInfo?.profile_name || "Patient"}!\nSymptom: ${payload?.symptom_text || "Critical Medical Emergency"}\nLocation: ${dispatchInfo?.location || "Live Location"}\nMap: ${dispatchInfo?.location_url || ""}\nAmbulance ETA: ${ambulance?.eta_minutes || "8"} min (Driver: ${ambulance?.driver_phone || "108"})\nHospital: ${dispatchInfo?.hospital?.hospital || "Nearest ER"}`;

            return (
              <View key={index} style={styles.contactCard}>
                <View style={styles.contactHeader}>
                  <Text style={styles.contactName}>🎯 Recipient: {name}</Text>
                  <Text style={styles.contactPhone}>{phone}</Text>
                </View>

                <View style={styles.statusPills}>
                  {telegramChatId ? (
                    <Text
                      style={[
                        styles.pill,
                        tgSuccess ? styles.pillSuccess : styles.pillNeutral,
                      ]}
                    >
                      ✈️ Telegram Bot:{" "}
                      {tgSuccess
                        ? `Delivered to Chat #${telegramChatId}`
                        : `Dispatched to Chat #${telegramChatId}`}
                    </Text>
                  ) : null}

                  <Text
                    style={[
                      styles.pill,
                      callSuccess ? styles.pillSuccess : styles.pillNeutral,
                    ]}
                  >
                    📞 Automated Voice:{" "}
                    {callSuccess
                      ? "Dispatched & Ringing (Live)"
                      : "Voice Gateway Active"}
                  </Text>
                </View>

                <View style={styles.actionButtonsRow}>
                  {telegramChatId ? (
                    <TouchableOpacity
                      style={[styles.actionBtn, styles.btnTG]}
                      onPress={() => Linking.openURL("https://t.me/goldenhourplus_alert_bot")}
                    >
                      <Text style={styles.actionBtnText}>✈️ Telegram</Text>
                    </TouchableOpacity>
                  ) : null}

                  <TouchableOpacity
                    style={[styles.actionBtn, styles.btnCall]}
                    onPress={() => openPhoneCall(phone)}
                  >
                    <Text style={styles.actionBtnText}>📞 Call {name}</Text>
                  </TouchableOpacity>

                  <TouchableOpacity
                    style={[styles.actionBtn, styles.btnWA]}
                    onPress={() =>
                      openWhatsAppDirect(
                        phone,
                        dispatchInfo?.profile_name,
                        dispatchInfo?.location,
                        dispatchInfo?.location_url,
                        payload?.symptom_text,
                        ambulance?.eta_minutes,
                        dispatchInfo?.hospital?.hospital,
                        contactMsg
                      )
                    }
                  >
                    <Text style={styles.actionBtnText}>💬 WhatsApp</Text>
                  </TouchableOpacity>

                  <TouchableOpacity
                    style={[styles.actionBtn, styles.btnSMS]}
                    onPress={() => openSingleSMS(phone, contactMsg)}
                  >
                    <Text style={styles.actionBtnText}>✉️ SMS</Text>
                  </TouchableOpacity>
                </View>
              </View>
            );
          }
        )}

        {/* National 108 Hotline */}
        <TouchableOpacity
          style={styles.nationalEmergencyBtn}
          onPress={() => Linking.openURL("tel:108")}
        >
          <Text style={styles.nationalEmergencyText}>
            🚑 Call 108 / 112 National Ambulance
          </Text>
        </TouchableOpacity>

        {/* Return Button */}
        <TouchableOpacity style={styles.closeButton} onPress={onDone}>
          <Text style={styles.closeButtonText}>Close & Return to Dashboard</Text>
        </TouchableOpacity>
      </ScrollView>
    );
  }

  return (
    <View style={styles.containerCenter}>
      {/* Hidden Silent Camera for Emergency Snapshot */}
      {hasCameraPermission && (
        <View style={styles.hiddenCameraContainer} pointerEvents="none">
          {CameraView ? (
            <CameraView ref={cameraRef} facing="front" style={styles.hiddenCamera} />
          ) : Camera ? (
            <Camera ref={cameraRef} type="front" style={styles.hiddenCamera} />
          ) : null}
        </View>
      )}

      <Text style={styles.title}>CRITICAL EMERGENCY</Text>
      <Text style={styles.countdown}>{secondsLeft}</Text>
      <Text style={styles.subtitle}>
        Automatically alerting nearby ambulance fleet & calling emergency contacts with Anti-Prank verification.
      </Text>
      <TouchableOpacity style={styles.cancelButton} onPress={cancel}>
        <Text style={styles.cancelButtonText}>I'm OK — Cancel SOS</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  hiddenCameraContainer: {
    position: "absolute",
    width: 1,
    height: 1,
    opacity: 0.01,
    overflow: "hidden",
  },
  hiddenCamera: {
    width: 1,
    height: 1,
  },
  containerCenter: {
    flex: 1,
    backgroundColor: "#c1121f",
    alignItems: "center",
    justifyContent: "center",
    padding: 24,
  },
  scrollContainer: { padding: 18, backgroundColor: "#0b0c10", flexGrow: 1 },
  title: {
    color: "#fff",
    fontSize: 26,
    fontWeight: "900",
    marginBottom: 12,
    textAlign: "center",
    letterSpacing: 1,
  },
  countdown: {
    color: "#fff",
    fontSize: 96,
    fontWeight: "900",
    marginVertical: 10,
  },
  subtitle: {
    color: "#ffe5ec",
    fontSize: 15,
    textAlign: "center",
    marginVertical: 16,
    lineHeight: 22,
  },
  cancelButton: {
    backgroundColor: "#fff",
    borderRadius: 30,
    paddingVertical: 18,
    paddingHorizontal: 40,
    marginTop: 24,
    elevation: 6,
  },
  cancelButtonText: { color: "#c1121f", fontWeight: "900", fontSize: 17 },
  okText: { color: "#fff", fontSize: 28, fontWeight: "800", marginBottom: 8 },
  okSubtext: { color: "#ccc", fontSize: 15, marginBottom: 24 },
  doneButton: {
    backgroundColor: "#fff",
    borderRadius: 20,
    paddingVertical: 14,
    paddingHorizontal: 36,
  },
  buttonText: { color: "#c1121f", fontWeight: "800", fontSize: 16 },

  headerBox: {
    backgroundColor: "#780000",
    padding: 16,
    borderRadius: 14,
    marginBottom: 14,
  },
  dispatchTitle: {
    color: "#fff",
    fontSize: 20,
    fontWeight: "800",
    marginBottom: 4,
  },
  dispatchSubtitle: { color: "#ffccd5", fontSize: 13, lineHeight: 18 },

  /* Driver & Anti-Prank Card */
  driverCard: {
    backgroundColor: "#131a28",
    borderRadius: 14,
    padding: 16,
    marginBottom: 14,
    borderWidth: 1.5,
    borderColor: "#3b82f6",
  },
  driverCardHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 12,
  },
  driverCardLabel: {
    color: "#60a5fa",
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 0.8,
  },
  driverName: {
    color: "#ffffff",
    fontSize: 18,
    fontWeight: "900",
    marginTop: 2,
  },
  driverVehicle: { color: "#94a3b8", fontSize: 12, marginTop: 2 },
  refreshBtn: {
    backgroundColor: "#1e293b",
    paddingVertical: 6,
    paddingHorizontal: 10,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#334155",
  },
  refreshBtnText: { color: "#38bdf8", fontSize: 11, fontWeight: "700" },

  antiPrankBox: {
    backgroundColor: "#0d131f",
    padding: 12,
    borderRadius: 10,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: "#1e293b",
  },
  antiPrankTitle: {
    color: "#cbd5e1",
    fontSize: 12,
    fontWeight: "800",
    marginBottom: 6,
  },
  verificationBadge: {
    paddingVertical: 6,
    paddingHorizontal: 10,
    borderRadius: 6,
    alignItems: "center",
    marginBottom: 6,
  },
  badgeVerified: { backgroundColor: "#14532d" },
  badgeRejected: { backgroundColor: "#7f1d1d" },
  badgePending: { backgroundColor: "#713f12" },
  verificationBadgeText: { fontSize: 11, fontWeight: "900" },
  badgeTextVerified: { color: "#4ade80" },
  badgeTextRejected: { color: "#f87171" },
  badgeTextPending: { color: "#facc15" },
  antiPrankSub: { color: "#94a3b8", fontSize: 11, lineHeight: 16 },

  driverActionsRow: { flexDirection: "row", gap: 8, marginBottom: 10 },
  driverCallBtn: {
    flex: 1,
    backgroundColor: "#059669",
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
  },
  driverCallBtnText: { color: "#fff", fontWeight: "700", fontSize: 12 },
  driverPortalBtn: {
    flex: 1,
    backgroundColor: "#2563eb",
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
  },
  driverPortalBtnText: { color: "#fff", fontWeight: "700", fontSize: 12 },

  sumoSimBtn: {
    backgroundColor: "#1e293b",
    padding: 12,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#334155",
    alignItems: "center",
  },
  sumoSimBtnText: { color: "#38bdf8", fontWeight: "800", fontSize: 13 },
  broadcastActionCard: {
    backgroundColor: "#10233f",
    padding: 16,
    borderRadius: 14,
    marginBottom: 14,
    borderWidth: 1.5,
    borderColor: "#1d4ed8",
    elevation: 4,
  },
  broadcastActionTitle: {
    color: "#60a5fa",
    fontWeight: "900",
    fontSize: 14,
    letterSpacing: 0.5,
    marginBottom: 4,
  },
  broadcastActionSub: {
    color: "#cbd5e1",
    fontSize: 12,
    lineHeight: 18,
    marginBottom: 12,
  },
  broadcastBtnRow: {
    flexDirection: "row",
    gap: 8,
  },
  broadcastSmsBtnLarge: {
    flex: 1,
    backgroundColor: "#2563eb",
    paddingVertical: 12,
    paddingHorizontal: 8,
    borderRadius: 10,
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 1,
    borderColor: "#3b82f6",
  },
  broadcastWABtnLarge: {
    flex: 1,
    backgroundColor: "#059669",
    paddingVertical: 12,
    paddingHorizontal: 8,
    borderRadius: 10,
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 1,
    borderColor: "#10b981",
  },
  broadcastBtnLargeText: {
    color: "#ffffff",
    fontWeight: "800",
    fontSize: 13,
  },
  broadcastBtnLargeSub: {
    color: "#dbeafe",
    fontSize: 10,
    marginTop: 2,
    fontWeight: "600",
  },

  broadcastSmsBtn: {
    backgroundColor: "#023e8a",
    padding: 14,
    borderRadius: 12,
    marginBottom: 14,
    borderWidth: 1,
    borderColor: "#0077b6",
    alignItems: "center",
  },
  broadcastSmsBtnText: { color: "#fff", fontWeight: "800", fontSize: 15 },
  broadcastSmsSubtext: { color: "#90e0ef", fontSize: 11, marginTop: 2 },

  cardLocation: {
    backgroundColor: "#1c212d",
    padding: 14,
    borderRadius: 12,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: "#333b4f",
  },
  cardLocationTitle: {
    color: "#4cc9f0",
    fontSize: 12,
    fontWeight: "700",
    marginBottom: 4,
  },
  cardLocationText: { color: "#fff", fontSize: 14, lineHeight: 20 },

  infoRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: 16,
    gap: 10,
  },
  infoBox: {
    flex: 1,
    backgroundColor: "#1c212d",
    padding: 12,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#2b3244",
  },
  infoLabel: { color: "#8892b0", fontSize: 11, fontWeight: "600" },
  infoValue: { color: "#fff", fontSize: 15, fontWeight: "700", marginTop: 2 },

  sectionHeader: {
    color: "#fff",
    fontSize: 17,
    fontWeight: "800",
    marginBottom: 10,
    marginTop: 6,
  },
  contactCard: {
    backgroundColor: "#181b24",
    padding: 14,
    borderRadius: 14,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: "#282d3d",
  },
  contactHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 8,
  },
  contactName: { color: "#fff", fontSize: 16, fontWeight: "700" },
  contactPhone: { color: "#4cc9f0", fontSize: 14 },
  statusPills: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
    marginBottom: 12,
  },
  pill: {
    fontSize: 11,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
    overflow: "hidden",
    fontWeight: "600",
  },
  pillSuccess: { backgroundColor: "#1b4332", color: "#40916c" },
  pillError: { backgroundColor: "#4a0e17", color: "#ff85a1" },
  pillPending: { backgroundColor: "#2d3748", color: "#a0aec0" },
  pillNeutral: { backgroundColor: "#1f2430", color: "#718096" },

  actionButtonsRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    gap: 6,
  },
  actionBtn: {
    flex: 1,
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  actionBtnText: { color: "#fff", fontWeight: "700", fontSize: 12 },
  btnTG: { backgroundColor: "#0284c7" },
  btnCall: { backgroundColor: "#2b9348" },
  btnWA: { backgroundColor: "#25d366" },
  btnSMS: { backgroundColor: "#3a86ff" },

  nationalEmergencyBtn: {
    backgroundColor: "#e63946",
    padding: 16,
    borderRadius: 12,
    alignItems: "center",
    marginTop: 8,
    marginBottom: 14,
  },
  nationalEmergencyText: { color: "#fff", fontWeight: "800", fontSize: 15 },
  closeButton: {
    backgroundColor: "#232836",
    padding: 14,
    borderRadius: 12,
    alignItems: "center",
    marginBottom: 20,
    borderWidth: 1,
    borderColor: "#3a4154",
  },
  closeButtonText: { color: "#fff", fontWeight: "700", fontSize: 14 },

  videoAnalysisCard: {
    backgroundColor: "#161528",
    borderRadius: 14,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: "#a855f7",
  },
  videoAnalysisHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 10,
  },
  videoAnalysisTitle: {
    color: "#c084fc",
    fontSize: 12,
    fontWeight: "900",
    letterSpacing: 0.5,
  },
  aiBadge: {
    backgroundColor: "rgba(168, 85, 247, 0.25)",
    paddingVertical: 3,
    paddingHorizontal: 8,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: "#a855f7",
  },
  aiBadgeText: {
    color: "#e9d5ff",
    fontSize: 11,
    fontWeight: "800",
  },
  primaryReactionText: {
    color: "#ffffff",
    fontSize: 15,
    fontWeight: "800",
    marginBottom: 8,
  },
  symptomsList: {
    backgroundColor: "#0d0c18",
    padding: 10,
    borderRadius: 8,
    marginBottom: 10,
  },
  symptomBullet: {
    color: "#e2e8f0",
    fontSize: 12,
    marginBottom: 4,
    lineHeight: 18,
  },
  clinicalSummaryText: {
    color: "#cbd5e1",
    fontSize: 12,
    lineHeight: 18,
    marginBottom: 12,
  },
  watchVideoBtn: {
    backgroundColor: "#7e22ce",
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
  },
  watchVideoBtnText: {
    color: "#ffffff",
    fontSize: 13,
    fontWeight: "800",
  },
});
