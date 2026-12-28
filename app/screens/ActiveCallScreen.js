// app/screens/ActiveCallScreen.js
// Unified Emergency Calling Screen:
//  - Primary ordinary phone calls: Exotel PSTN (shows real provider status, failure reasons & Press-1 ack)
//  - Manual fallback: Android SIM dialler (tel:...)
//  - Optional in-app audio/video: Agora RTC (ONLY loaded/shown when session.provider === "agora")
import React, { useEffect, useRef, useState } from "react";
import { View, Text, TouchableOpacity, StyleSheet, ScrollView, Alert, Linking } from "react-native";
import { api } from "../api";
import {
  joinEmergencyChannel,
  leaveEmergencyChannel,
  setMicrophoneMuted,
  setSpeakerphoneEnabled,
  setVideoEnabled,
  isNativeAgoraAvailable,
  getAgoraComponents,
} from "../services/callingService";

export default function ActiveCallScreen({
  session: initialSession,
  agora: initialAgora,
  userId,
  role = "patient",
  initialMode = "audio",
  onClose,
}) {
  const [session, setSession] = useState(initialSession);
  const [muted, setMuted] = useState(false);
  const [speaker, setSpeaker] = useState(true);
  const [videoOn, setVideoOn] = useState(initialMode === "video");
  const [remoteUid, setRemoteUid] = useState(null);
  const [mediaNotice, setMediaNotice] = useState("");
  const [durationSec, setDurationSec] = useState(0);
  const [retrying, setRetrying] = useState(false);
  const joinedRef = useRef(false);

  const sessionId = session?.session_id;
  const provider = session?.provider || "exotel";
  const isAgoraCall = provider === "agora";
  const { RtcSurfaceView } = getAgoraComponents();

  // Poll authoritative session status from FastAPI
  useEffect(() => {
    if (!sessionId) return;
    const poll = setInterval(async () => {
      try {
        const latest = await api.getCallSession(sessionId);
        if (latest) {
          setSession(latest);
        }
      } catch (e) {}
    }, 1500);
    return () => clearInterval(poll);
  }, [sessionId]);

  // Call duration timer once answered or acknowledged
  useEffect(() => {
    if (session?.status !== "answered" && session?.status !== "acknowledged") return;
    const t = setInterval(() => setDurationSec((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [session?.status]);

  // Join Agora RTC channel ONLY when provider is explicitly "agora"
  useEffect(() => {
    if (!isAgoraCall) return;
    let active = true;
    const shouldJoin =
      sessionId &&
      !joinedRef.current &&
      (session?.status === "answered" || (role === "patient" && session?.status === "ringing"));

    if (!shouldJoin) return;

    (async () => {
      let creds = initialAgora || initialSession?.patient_credentials;
      if (!creds || !creds.token) {
        try {
          creds = await api.getCallToken(sessionId, userId || 1, "publisher");
        } catch (err) {
          if (active) setMediaNotice(`Token error: ${err.message}`);
          return;
        }
      }

      if (!creds?.app_id) {
        if (active) setMediaNotice(creds?.error || "Agora App ID not configured on backend.");
        return;
      }

      joinedRef.current = true;
      const result = await joinEmergencyChannel({
        appId: creds.app_id,
        token: creds.token,
        channelName: creds.channel_name || session?.channel_name,
        uid: creds.uid || userId || 1,
        enableVideo: videoOn,
        onRemoteUserJoined: (rUid) => active && setRemoteUid(rUid),
        onRemoteUserLeft: () => active && setRemoteUid(null),
        onError: (_code, msg) => active && setMediaNotice(msg || "Agora call error"),
      });

      if (active && result.nativeRequired) {
        setMediaNotice(result.message);
      } else if (active && !result.connected && result.message) {
        setMediaNotice(result.message);
      } else {
        setSpeakerphoneEnabled(true);
      }
    })();

    return () => {
      active = false;
    };
  }, [isAgoraCall, sessionId, session?.status, role]);

  useEffect(() => {
    return () => {
      if (isAgoraCall) leaveEmergencyChannel();
    };
  }, [isAgoraCall]);

  const toggleMute = () => {
    const next = !muted;
    setMuted(next);
    setMicrophoneMuted(next);
  };

  const toggleSpeaker = () => {
    const next = !speaker;
    setSpeaker(next);
    setSpeakerphoneEnabled(next);
  };

  const toggleVideo = async () => {
    const next = !videoOn;
    setVideoOn(next);
    setVideoEnabled(next);
    if (sessionId) {
      try {
        await api.setCallMode(sessionId, next ? "video" : "audio");
      } catch (e) {}
    }
  };

  const openSimCall = (phoneNumber) => {
    const clean = String(phoneNumber || "").replace(/[^0-9+]/g, "");
    if (!clean) {
      Alert.alert("No Phone Number", "This contact has no phone number saved.");
      return;
    }
    Linking.openURL(`tel:${clean}`);
  };

  const handleEndOrCancel = async () => {
    try {
      if (sessionId) {
        if (session?.status === "ringing" || session?.status === "queued") {
          await api.cancelCall(sessionId);
        } else if (session?.status === "answered" || session?.status === "acknowledged") {
          await api.endCall(sessionId);
        }
      }
    } catch (e) {}
    if (isAgoraCall) leaveEmergencyChannel();
    onClose();
  };

  const handleRetry = async () => {
    if (!sessionId || retrying) return;
    setRetrying(true);
    try {
      const res = await api.retryCall(sessionId);
      if (res?.session) {
        joinedRef.current = false;
        setDurationSec(0);
        setSession(res.session);
      }
    } catch (err) {
      Alert.alert("Retry Error", err.message || "Could not restart emergency call escalation.");
    } finally {
      setRetrying(false);
    }
  };

  const fmtTime = (secs) => {
    const m = Math.floor(secs / 60).toString().padStart(2, "0");
    const s = (secs % 60).toString().padStart(2, "0");
    return `${m}:${s}`;
  };

  const status = session?.status || "ringing";
  const isAcknowledged = status === "acknowledged" || Boolean(session?.acknowledged);
  const isAnswered = status === "answered" || isAcknowledged;
  const isUnreachable = status === "unreachable";
  const providerStatus = (session?.provider_status || status).toUpperCase();
  const attempts = session?.attempts_log || [];
  const totalContacts = session?.total_contacts || session?.contacts_queue?.length || attempts.length || 0;
  const attemptNum = session?.attempt_number || 0;
  const latestFailure = attempts.length > 0 ? attempts[attempts.length - 1]?.failure_reason : "";

  const headerLabel = isAcknowledged
    ? `✅ ACKNOWLEDGED (PRESS-1) • ${fmtTime(durationSec)}`
    : isAnswered
    ? `🟢 ANSWERED • ${fmtTime(durationSec)}`
    : isUnreachable
    ? "🔴 ALL CONTACTS UNREACHABLE"
    : !session?.provider_confirmed && provider === "exotel"
    ? `⚠️ EXOTEL: ${providerStatus}`
    : `📞 CALLING ${attemptNum}/${totalContacts} • ${providerStatus} (${session?.seconds_remaining ?? 0}s)`;

  return (
    <View style={styles.container}>
      {isAgoraCall && videoOn && isNativeAgoraAvailable() && RtcSurfaceView && remoteUid ? (
        <RtcSurfaceView canvas={{ uid: remoteUid }} style={styles.remoteVideo} />
      ) : null}

      <View style={styles.overlay}>
        <Text style={{ color: "#38bdf8", fontWeight: "900", fontSize: 11.5, textAlign: "center", letterSpacing: 0.7, marginBottom: 4 }}>
          {isAgoraCall ? "● ONLINE – AGORA VIDEO / VOICE" : "● OFFLINE – SIM PHONE CALL"}
        </Text>
        <View style={[styles.statusPill, isAnswered ? styles.pillGreen : isUnreachable ? styles.pillRed : styles.pillAmber]}>
          <Text style={styles.statusPillText}>{headerLabel}</Text>
        </View>

        <Text style={styles.title}>
          {isAnswered
            ? session?.answered_contact?.name || session?.patient_name || "Emergency Contact"
            : session?.current_contact?.name || "No Contact Available"}
        </Text>

        <Text style={styles.subtitle}>
          {provider === "exotel"
            ? isAcknowledged
              ? "Contact pressed 1 to confirm receipt. Escalation stopped."
              : isUnreachable
              ? "No emergency contact acknowledged the SOS. Retained for retry."
              : !session?.exotel_configured
              ? "Exotel credentials are not configured in backend .env yet. Use Direct SIM Call below."
              : `Ordinary mobile call via Exotel (${providerStatus}). Escalates automatically if unanswered.`
            : provider === "sim"
            ? "Manual Android SIM call fallback."
            : isAnswered
            ? `Optional Agora in-app ${videoOn ? "Video" : "Audio"} call connected.`
            : "Optional Agora in-app calling."}
        </Text>

        {!!latestFailure && (
          <View style={styles.errBox}>
            <Text style={styles.errText}>⚠️ Last Failure Reason: {latestFailure}</Text>
          </View>
        )}

        {/* Only show Agora notice when user explicitly chose Agora in-app calling */}
        {isAgoraCall && !!mediaNotice && (
          <View style={styles.noticeBox}>
            <Text style={styles.noticeText}>ℹ️ {mediaNotice}</Text>
          </View>
        )}

        {/* Call Attempt Timeline with Provider Status & Individual Failure Reasons */}
        <ScrollView style={styles.timeline} contentContainerStyle={{ gap: 8 }}>
          {attempts.map((a, idx) => (
            <View key={`${a.contact_id || idx}_${idx}`} style={styles.attemptRow}>
              <View style={{ flex: 1 }}>
                <Text style={styles.attemptName}>
                  #{idx + 1} {a.contact_name || "Contact"} ({a.phone_number || "no number"})
                </Text>
                {!!a.exotel_call_sid && (
                  <Text style={styles.attemptMeta}>Exotel SID: {a.exotel_call_sid}</Text>
                )}
                {!!a.failure_reason && (
                  <Text style={styles.attemptErr}>Reason: {a.failure_reason}</Text>
                )}
              </View>
              <Text style={[styles.attemptStatus, (a.status === "acknowledged" || a.status === "answered") && { color: "#4ade80" }, (a.status === "failed" || a.status === "no-answer" || a.status === "busy" || a.status === "not_configured") && { color: "#f87171" }]}>
                {(a.exotel_status || a.status || "").toUpperCase()}
              </Text>
            </View>
          ))}
        </ScrollView>

        {/* Controls: SIM fallback for ordinary calls, Agora A/V controls only for Agora */}
        {isAgoraCall ? (
          <View style={styles.controlsRow}>
            <TouchableOpacity style={[styles.ctrlBtn, muted && styles.ctrlBtnActive]} onPress={toggleMute}>
              <Text style={styles.ctrlIcon}>{muted ? "🔇" : "🎙️"}</Text>
              <Text style={styles.ctrlText}>{muted ? "Unmute" : "Mute"}</Text>
            </TouchableOpacity>

            <TouchableOpacity style={[styles.ctrlBtn, speaker && styles.ctrlBtnActive]} onPress={toggleSpeaker}>
              <Text style={styles.ctrlIcon}>🔊</Text>
              <Text style={styles.ctrlText}>{speaker ? "Speaker" : "Earpiece"}</Text>
            </TouchableOpacity>

            <TouchableOpacity style={[styles.ctrlBtn, videoOn && styles.ctrlBtnVideo]} onPress={toggleVideo}>
              <Text style={styles.ctrlIcon}>{videoOn ? "📹" : "📷"}</Text>
              <Text style={styles.ctrlText}>{videoOn ? "Video On" : "Turn Video"}</Text>
            </TouchableOpacity>
          </View>
        ) : (
          <View style={styles.controlsRow}>
            <TouchableOpacity
              style={[styles.ctrlBtn, { backgroundColor: "#059669", borderColor: "#10b981" }]}
              onPress={() => openSimCall(session?.current_contact?.phone_number)}
            >
              <Text style={styles.ctrlIcon}>📱</Text>
              <Text style={styles.ctrlText}>Call via SIM</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={[styles.ctrlBtn, { backgroundColor: "#b91c1c", borderColor: "#ef4444" }]}
              onPress={() => openSimCall("112")}
            >
              <Text style={styles.ctrlIcon}>🚑</Text>
              <Text style={styles.ctrlText}>Call 112</Text>
            </TouchableOpacity>
          </View>
        )}

        <View style={styles.bottomActions}>
          {isUnreachable && (
            <TouchableOpacity style={styles.retryBtn} onPress={handleRetry} disabled={retrying}>
              <Text style={styles.bottomBtnText}>{retrying ? "Retrying..." : "🔄 Retry Calling Contacts"}</Text>
            </TouchableOpacity>
          )}
          <TouchableOpacity style={styles.endBtn} onPress={handleEndOrCancel}>
            <Text style={styles.bottomBtnText}>
              {status === "ringing" || status === "queued" ? "✕ Cancel SOS Call" : isUnreachable ? "← Close" : "📵 End Call"}
            </Text>
          </TouchableOpacity>
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#090b10" },
  remoteVideo: { ...StyleSheet.absoluteFillObject },
  overlay: { flex: 1, padding: 24, justifyContent: "space-between", backgroundColor: "rgba(9,11,16,0.9)" },
  statusPill: { alignSelf: "center", paddingHorizontal: 14, paddingVertical: 6, borderRadius: 20, marginTop: 12 },
  pillGreen: { backgroundColor: "rgba(34,197,94,0.22)", borderWidth: 1, borderColor: "#22c55e" },
  pillAmber: { backgroundColor: "rgba(245,158,11,0.22)", borderWidth: 1, borderColor: "#f59e0b" },
  pillRed: { backgroundColor: "rgba(239,68,68,0.25)", borderWidth: 1, borderColor: "#ef4444" },
  statusPillText: { color: "#fff", fontWeight: "900", fontSize: 12 },
  title: { color: "#fff", fontSize: 28, fontWeight: "900", textAlign: "center", marginTop: 14 },
  subtitle: { color: "#cbd5e1", fontSize: 13.5, textAlign: "center", marginTop: 6, lineHeight: 19 },
  errBox: { backgroundColor: "rgba(239,68,68,0.16)", borderColor: "#ef4444", borderWidth: 1, borderRadius: 10, padding: 10, marginTop: 10 },
  errText: { color: "#fecaca", fontSize: 12, textAlign: "center", lineHeight: 16 },
  noticeBox: { backgroundColor: "rgba(56,189,248,0.14)", borderColor: "#38bdf8", borderWidth: 1, borderRadius: 10, padding: 10, marginTop: 10 },
  noticeText: { color: "#bae6fd", fontSize: 11.5, textAlign: "center", lineHeight: 16 },
  timeline: { maxHeight: 200, marginVertical: 14 },
  attemptRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", backgroundColor: "#141925", padding: 10, borderRadius: 8, borderWidth: 1, borderColor: "#243044", gap: 8 },
  attemptName: { color: "#f8fafc", fontWeight: "700", fontSize: 13 },
  attemptMeta: { color: "#94a3b8", fontSize: 11, marginTop: 2 },
  attemptErr: { color: "#fca5a5", fontSize: 11, marginTop: 2 },
  attemptStatus: { color: "#38bdf8", fontWeight: "800", fontSize: 11.5 },
  controlsRow: { flexDirection: "row", justifyContent: "space-between", gap: 10, marginBottom: 14 },
  ctrlBtn: { flex: 1, backgroundColor: "#1e293b", borderRadius: 14, paddingVertical: 14, alignItems: "center", borderWidth: 1, borderColor: "#334155" },
  ctrlBtnActive: { backgroundColor: "#0f766e", borderColor: "#14b8a6" },
  ctrlBtnVideo: { backgroundColor: "#1d4ed8", borderColor: "#60a5fa" },
  ctrlIcon: { fontSize: 22, marginBottom: 4 },
  ctrlText: { color: "#fff", fontSize: 12, fontWeight: "700" },
  bottomActions: { gap: 10 },
  retryBtn: { backgroundColor: "#f59e0b", borderRadius: 14, paddingVertical: 15, alignItems: "center" },
  endBtn: { backgroundColor: "#dc2626", borderRadius: 14, paddingVertical: 15, alignItems: "center" },
  bottomBtnText: { color: "#fff", fontSize: 15, fontWeight: "900" },
});
