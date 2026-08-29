import React, { useEffect, useRef, useState } from "react";
import { View, Text, TouchableOpacity, StyleSheet, Alert, Linking } from "react-native";
import * as Location from "expo-location";
import { api } from "../api";

const COUNTDOWN_SECONDS = 10;

export default function EmergencyScreen({ userId, payload, onDone }) {
  const [secondsLeft, setSecondsLeft] = useState(COUNTDOWN_SECONDS);
  const [status, setStatus] = useState("counting");
  const [dispatchInfo, setDispatchInfo] = useState(null);
  const timerRef = useRef(null);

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
    return () => clearInterval(timerRef.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const cancel = () => {
    clearInterval(timerRef.current);
    setStatus("cancelled");
  };

  const getLiveLocation = async () => {
    let lat = 12.9716;
    let lon = 77.5946;
    try {
      const { status: permStatus } = await Location.requestForegroundPermissionsAsync();
      if (permStatus === "granted") {
        const position = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High });
        lat = position.coords.latitude;
        lon = position.coords.longitude;
      }
    } catch (err) {
      // GPS failed -> silently fall back to default coordinates above
    }
    return { lat, lon };
  };

  // 1. Helper function to launch native WhatsApp for each contact
  const triggerNativeWhatsAppSOS = async (phoneNumber, profileName, locationText, locationUrl, symptomText, ambulanceEta, hospitalName) => {
    const cleanPhone = phoneNumber.replace(/[^0-9]/g, '');
    
    const emergencyMessage = encodeURIComponent(
      `🚨 EMERGENCY SOS!\n` +
      `User: ${profileName}\n` +
      `Symptom: ${symptomText || 'Immediate Assistance Needed'}\n` +
      `Location: ${locationText}\n` +
      `Map: ${locationUrl}\n` +
      `Ambulance ETA: ${ambulanceEta} min\n` +
      `Hospital: ${hospitalName}`
    );

    const url = `whatsapp://send?phone=${cleanPhone}&text=${emergencyMessage}`;

    const supported = await Linking.canOpenURL(url);
    if (supported) {
      await Linking.openURL(url);
    } else {
      Alert.alert("Error", "WhatsApp is not installed on this device.");
    }
  };

  const fireEmergency = async () => {
    try {
      const { lat, lon } = await getLiveLocation();
      const res = await api.triggerEmergency({
        user_id: userId,
        lat,
        lon,
        symptom_text: payload?.symptom_text || "",
      });
      
      setDispatchInfo(res);
      setStatus("dispatched");

      // 2. Automatically trigger native WhatsApp for all contacts notified by backend
      if (res && res.contacts_notified && Array.isArray(res.contacts_notified)) {
        res.contacts_notified.forEach(async (label) => {
          // Extract phone number from label format like "Name (+91...)"
          const phoneMatch = label.match(/\(([^)]+)\)/);
          const phoneNumber = phoneMatch ? phoneMatch[1] : label;

          await triggerNativeWhatsAppSOS(
            phoneNumber,
            res.profile_name || "User",
            res.location,
            res.location_url,
            payload?.symptom_text || "",
            res.ambulance?.eta_minutes || 'N/A',
            res.hospital?.hospital || 'N/A'
          );
        });
      }
    } catch (err) {
      Alert.alert("Error", `Could not reach the backend: ${err.message}`);
      setStatus("dispatched");
    }
  };

  if (status === "cancelled") {
    return (
      <View style={styles.container}>
        <Text style={styles.okText}>Glad you're OK.</Text>
        <TouchableOpacity style={styles.doneButton} onPress={onDone}>
          <Text style={styles.buttonText}>Back to app</Text>
        </TouchableOpacity>
      </View>
    );
  }

  if (status === "dispatched") {
    return (
      <View style={styles.container}>
        <Text style={styles.dispatchTitle}>Help is on the way</Text>

        {dispatchInfo?.location_url ? (
          <TouchableOpacity onPress={() => Linking.openURL(dispatchInfo.location_url)}>
            <Text style={[styles.dispatchLine, { textDecorationLine: "underline" }]}>
              📍 {dispatchInfo.location} — Tap to open in Google Maps
            </Text>
          </TouchableOpacity>
        ) : (
          dispatchInfo?.location && <Text style={styles.dispatchLine}>Location: {dispatchInfo.location}</Text>
        )}

        {dispatchInfo?.ambulance && (
          <Text style={styles.dispatchLine}>Ambulance ETA {dispatchInfo.ambulance.eta_minutes} min</Text>
        )}
        {dispatchInfo?.hospital && <Text style={styles.dispatchLine}>Heading to {dispatchInfo.hospital.hospital}</Text>}
        {dispatchInfo?.contacts_notified?.length > 0 && (
          <Text style={styles.dispatchLine}>Family notified: {dispatchInfo.contacts_notified.join(", ")}</Text>
        )}
        {dispatchInfo?.contacts_failed?.length > 0 && (
          <Text style={styles.dispatchLineWarning}>Could not reach: {dispatchInfo.contacts_failed.join(", ")}</Text>
        )}
        <TouchableOpacity style={styles.doneButton} onPress={onDone}>
          <Text style={styles.buttonText}>Close</Text>
        </TouchableOpacity>
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <Text style={styles.title}>EMERGENCY DETECTED</Text>
      <Text style={styles.countdown}>{secondsLeft}</Text>
      <Text style={styles.subtitle}>Alerting family and dispatching help unless cancelled.</Text>
      <TouchableOpacity style={styles.cancelButton} onPress={cancel}>
        <Text style={styles.buttonText}>I'm OK — Cancel</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#e63946", alignItems: "center", justifyContent: "center", padding: 24 },
  title: { color: "#fff", fontSize: 26, fontWeight: "800", marginBottom: 20, textAlign: "center" },
  countdown: { color: "#fff", fontSize: 90, fontWeight: "900" },
  subtitle: { color: "#fff", fontSize: 15, textAlign: "center", marginVertical: 20 },
  cancelButton: { backgroundColor: "#fff", borderRadius: 30, paddingVertical: 18, paddingHorizontal: 40, marginTop: 20 },
  buttonText: { color: "#e63946", fontWeight: "800", fontSize: 16 },
  okText: { color: "#fff", fontSize: 22, fontWeight: "700", marginBottom: 20 },
  dispatchTitle: { color: "#fff", fontSize: 24, fontWeight: "800", marginBottom: 16 },
  dispatchLine: { color: "#fff", fontSize: 15, marginBottom: 8, textAlign: "center" },
  dispatchLineWarning: { color: "#ffe082", fontSize: 13, marginBottom: 8, textAlign: "center" },
  doneButton: { backgroundColor: "#fff", borderRadius: 20, paddingVertical: 14, paddingHorizontal: 30, marginTop: 24 },
});