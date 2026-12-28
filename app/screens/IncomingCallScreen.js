// app/screens/IncomingCallScreen.js
import React, { useEffect, useState } from "react";
import { View, Text, TouchableOpacity, StyleSheet, ActivityIndicator, Vibration } from "react-native";
import { api } from "../api";

export default function IncomingCallScreen({ callData, userId, onAccept, onReject }) {
  const [secondsLeft, setSecondsLeft] = useState(callData?.seconds_remaining || callData?.ring_timeout_sec || 25);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    try {
      Vibration.vibrate([0, 600, 400, 600], true);
    } catch (e) {}

    const timer = setInterval(() => {
      setSecondsLeft((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);

    return () => {
      clearInterval(timer);
      try {
        Vibration.cancel();
      } catch (e) {}
    };
  }, []);

  const handleAnswer = async (mode = "audio") => {
    setBusy(true);
    try {
      Vibration.cancel();
    } catch (e) {}
    try {
      const contactId = callData?.current_contact?.id || callData?.contact_id || null;
      const res = await api.answerCall(callData.session_id, {
        contact_id: contactId,
        user_id: userId,
      });
      if (mode === "video") {
        api.setCallMode(callData.session_id, "video").catch(() => {});
      }
      onAccept({
        session: res.session || callData,
        agora: res.agora || null,
        initialMode: mode,
        role: "caregiver",
      });
    } catch (err) {
      onReject(err.message || "Call could not be answered.");
    } finally {
      setBusy(false);
    }
  };

  const handleReject = async () => {
    setBusy(true);
    try {
      Vibration.cancel();
    } catch (e) {}
    try {
      const contactId = callData?.current_contact?.id || callData?.contact_id || null;
      await api.rejectCall(callData.session_id, {
        contact_id: contactId,
        reason: "rejected",
      });
    } catch (e) {}
    setBusy(false);
    onReject("rejected");
  };

  return (
    <View style={styles.container}>
      <View style={styles.badge}>
        <Text style={styles.badgeText}>🚨 INCOMING EMERGENCY CALL</Text>
      </View>

      <Text style={styles.patientName}>{callData?.patient_name || "Patient"}</Text>
      <Text style={styles.symptom}>
        {callData?.symptom_text || "Critical Medical Emergency"}
      </Text>
      <Text style={styles.meta}>
        Priority Call #{callData?.attempt_number || 1} of {callData?.total_contacts || 1} • {secondsLeft}s remaining
      </Text>

      <View style={styles.pulseCircle}>
        <Text style={styles.pulseIcon}>{callData?.call_mode === "video" ? "📹" : "📞"}</Text>
      </View>

      <Text style={styles.helper}>
        Accepting stops calling the next emergency contact immediately. You can switch between audio and video anytime during the call.
      </Text>

      {busy ? (
        <ActivityIndicator size="large" color="#22c55e" style={{ marginTop: 24 }} />
      ) : (
        <View style={styles.actions}>
          <TouchableOpacity style={[styles.btn, styles.rejectBtn]} onPress={handleReject}>
            <Text style={styles.btnIcon}>✕</Text>
            <Text style={styles.btnLabel}>Reject (Call Next)</Text>
          </TouchableOpacity>

          <TouchableOpacity style={[styles.btn, styles.acceptBtn]} onPress={() => handleAnswer("audio")}>
            <Text style={styles.btnIcon}>📞</Text>
            <Text style={styles.btnLabel}>Accept Audio</Text>
          </TouchableOpacity>

          <TouchableOpacity style={[styles.btn, styles.videoBtn]} onPress={() => handleAnswer("video")}>
            <Text style={styles.btnIcon}>📹</Text>
            <Text style={styles.btnLabel}>Accept Video</Text>
          </TouchableOpacity>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#090b10",
    alignItems: "center",
    justifyContent: "center",
    padding: 24,
  },
  badge: {
    backgroundColor: "rgba(230, 57, 70, 0.25)",
    borderColor: "#e63946",
    borderWidth: 1.5,
    paddingHorizontal: 14,
    paddingVertical: 6,
    borderRadius: 20,
    marginBottom: 18,
  },
  badgeText: { color: "#ff6b78", fontWeight: "900", fontSize: 12.5, letterSpacing: 0.8 },
  patientName: { color: "#fff", fontSize: 32, fontWeight: "900", textAlign: "center" },
  symptom: { color: "#fca5a5", fontSize: 16, fontWeight: "700", textAlign: "center", marginTop: 8 },
  meta: { color: "#94a3b8", fontSize: 13, marginTop: 8, textAlign: "center" },
  pulseCircle: {
    width: 130,
    height: 130,
    borderRadius: 65,
    backgroundColor: "rgba(230, 57, 70, 0.2)",
    borderWidth: 3,
    borderColor: "#e63946",
    alignItems: "center",
    justifyContent: "center",
    marginVertical: 30,
  },
  pulseIcon: { fontSize: 52 },
  helper: { color: "#94a3b8", fontSize: 12.5, textAlign: "center", lineHeight: 18, marginBottom: 24 },
  actions: { flexDirection: "row", gap: 10, width: "100%", justifyContent: "space-between" },
  btn: {
    flex: 1,
    paddingVertical: 16,
    borderRadius: 14,
    alignItems: "center",
    justifyContent: "center",
  },
  rejectBtn: { backgroundColor: "#dc2626" },
  acceptBtn: { backgroundColor: "#16a34a" },
  videoBtn: { backgroundColor: "#2563eb" },
  btnIcon: { fontSize: 22, color: "#fff", marginBottom: 4 },
  btnLabel: { color: "#fff", fontSize: 11.5, fontWeight: "800", textAlign: "center" },
});
