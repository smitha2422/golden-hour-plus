import React, { useState } from "react";
import { View, Text, TextInput, TouchableOpacity, Switch, StyleSheet, Alert, ScrollView } from "react-native";
import { Audio } from "expo-av";
import { api, API_BASE } from "../api";

const TIER_COLORS = { Low: "#2ecc71", Moderate: "#f4a300", Critical: "#e63946" };

export default function SymptomScreen({ userId, onCritical, onManageContacts, onResetProfile }) {
  const [symptomText, setSymptomText] = useState("");
  const [heartRate, setHeartRate] = useState("");
  const [exercising, setExercising] = useState(false);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [recordSecondsLeft, setRecordSecondsLeft] = useState(8);

  const handleSubmit = async () => {
    if (!symptomText) {
      Alert.alert("Enter a symptom", "Please describe what you're feeling, or use the mic button.");
      return;
    }
    setLoading(true);
    try {
      const payload = {
        user_id: userId,
        symptom_text: symptomText,
        heart_rate: heartRate ? parseFloat(heartRate) : null,
        recent_activity: exercising,
      };
      const res = await api.processSymptom(payload);
      setResult(res);
      if (res.risk_tier === "Critical" && res.escalated) {
        onCritical({ symptom_text: symptomText });
      }
    } catch (err) {
      Alert.alert("Error", `Could not reach the backend: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleTeleconsult = async () => {
    try {
      const data = await api.bookTeleconsult(userId);
      Alert.alert(data.available ? "Connected" : "Unavailable", data.message);
    } catch (err) {
      Alert.alert("Error", `Could not book teleconsult: ${err.message}`);
    }
  };

  const recordAndSubmit = async () => {
    try {
      const { status } = await Audio.requestPermissionsAsync();
      if (status !== "granted") {
        Alert.alert("Permission needed", "Microphone access was denied. Enable it in phone Settings > Apps > Expo Go > Permissions > Microphone.");
        return;
      }

      await Audio.setAudioModeAsync({ allowsRecordingIOS: true, playsInSilentModeIOS: true });

      const recording = new Audio.Recording();
      await recording.prepareToRecordAsync(Audio.RecordingOptionsPresets.HIGH_QUALITY);
      await recording.startAsync();
      setIsRecording(true);
      setRecordSecondsLeft(8);

      const countdown = setInterval(() => {
        setRecordSecondsLeft((s) => (s > 1 ? s - 1 : 1));
      }, 1000);

      // Increased duration to 8 seconds to prevent cutting users off
      await new Promise((resolve) => setTimeout(resolve, 8000));
      clearInterval(countdown);

      await recording.stopAndUnloadAsync();
      setIsRecording(false);
      const uri = recording.getURI();

      if (!uri) {
        Alert.alert("Recording failed", "No audio was captured. Try again.");
        return;
      }

      const extension = uri.split(".").pop();
      const mimeType = extension === "m4a" ? "audio/m4a" : extension === "caf" ? "audio/x-caf" : "audio/wav";

      const formData = new FormData();
      formData.append("audio", { uri, name: `symptom.${extension}`, type: mimeType });

      setLoading(true);
      const res = await fetch(`${API_BASE}/voice-symptom?user_id=${userId}`, {
        method: "POST",
        body: formData,
        headers: { "Content-Type": "multipart/form-data" },
      });

      if (!res.ok) {
        const errText = await res.text();
        throw new Error(`Backend returned ${res.status}: ${errText}`);
      }

      const data = await res.json();
      if (data.transcribed_text) {
        setSymptomText(data.transcribed_text);
      } else {
        Alert.alert("No speech detected", "Try speaking louder or closer to the mic.");
      }
      setResult(data);
      if (data.risk_tier === "Critical" && data.escalated) {
        onCritical({ symptom_text: data.transcribed_text || symptomText });
      }
    } catch (err) {
      Alert.alert("Voice recording error", err.message || String(err));
      setIsRecording(false);
    } finally {
      setLoading(false);
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <View style={styles.topLinksRow}>
        <TouchableOpacity onPress={onManageContacts}>
          <Text style={styles.linkText}>Manage Contacts</Text>
        </TouchableOpacity>
        <TouchableOpacity onPress={onResetProfile}>
          <Text style={[styles.linkText, { color: "#e63946" }]}>Reset Profile</Text>
        </TouchableOpacity>
      </View>

      <Text style={styles.title}>How are you feeling?</Text>

      <TextInput
        style={[styles.input, { height: 90 }]}
        placeholder="Describe your symptom, e.g. 'chest pain' or 'mild headache'"
        placeholderTextColor="#888"
        value={symptomText}
        onChangeText={setSymptomText}
        multiline
      />
      <TextInput
        style={styles.input}
        placeholder="Heart rate (optional, bpm)"
        placeholderTextColor="#888"
        value={heartRate}
        onChangeText={setHeartRate}
        keyboardType="numeric"
      />

      <View style={styles.switchRow}>
        <Text style={styles.switchLabel}>I'm currently exercising</Text>
        <Switch value={exercising} onValueChange={setExercising} />
      </View>

      <TouchableOpacity style={styles.voiceButton} onPress={recordAndSubmit} disabled={isRecording}>
        <Text style={styles.buttonText}>{isRecording ? `🔴 Recording... ${recordSecondsLeft}s` : "🎤 Speak Symptom Instead"}</Text>
      </TouchableOpacity>

      <TouchableOpacity style={styles.button} onPress={handleSubmit} disabled={loading}>
        <Text style={styles.buttonText}>{loading ? "Checking..." : "Submit"}</Text>
      </TouchableOpacity>

      {result && (
        <View style={[styles.resultCard, { borderColor: TIER_COLORS[result.risk_tier] || "#666" }]}>
          <Text style={[styles.resultTier, { color: TIER_COLORS[result.risk_tier] || "#fff" }]}>
            {result.risk_tier} risk
          </Text>
          {result.note && <Text style={styles.resultNote}>{result.note}</Text>}
          {result.teleconsult?.available && (
            <TouchableOpacity style={styles.teleconsultButton} onPress={handleTeleconsult}>
              <Text style={styles.buttonText}>Connect to {result.teleconsult.doctor}</Text>
            </TouchableOpacity>
          )}
        </View>
      )}

      <TouchableOpacity
        style={styles.sosButton}
        onPress={() => onCritical({ symptom_text: "SOS manually triggered by user" })}
      >
        <Text style={styles.sosButtonText}>🆘 SOS — Emergency Now</Text>
      </TouchableOpacity>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 24, flexGrow: 1 },
  topLinksRow: { flexDirection: "row", justifyContent: "space-between", marginBottom: 20 },
  linkText: { color: "#2a6ef5" },
  title: { fontSize: 22, fontWeight: "700", color: "#fff", marginBottom: 20 },
  input: { backgroundColor: "#1c1f26", color: "#fff", borderRadius: 10, padding: 14, marginBottom: 12, fontSize: 15, textAlignVertical: "top" },
  switchRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 16 },
  switchLabel: { color: "#ccc", fontSize: 15 },
  voiceButton: { backgroundColor: "#2a6ef5", borderRadius: 10, padding: 14, alignItems: "center", marginBottom: 12 },
  button: { backgroundColor: "#e63946", borderRadius: 10, padding: 16, alignItems: "center" },
  buttonText: { color: "#fff", fontWeight: "700", fontSize: 16 },
  resultCard: { marginTop: 24, padding: 18, borderRadius: 12, borderWidth: 2, backgroundColor: "#1c1f26" },
  resultTier: { fontSize: 22, fontWeight: "800" },
  resultNote: { color: "#aaa", marginTop: 8, fontSize: 13 },
  teleconsultButton: { marginTop: 14, backgroundColor: "#2a6ef5", borderRadius: 10, padding: 14, alignItems: "center" },
  sosButton: { backgroundColor: "#8b0000", borderRadius: 14, padding: 20, alignItems: "center", marginTop: 30 },
  sosButtonText: { color: "#fff", fontWeight: "900", fontSize: 18 },
});