import React, { useState, useEffect } from "react";
import { SafeAreaView, StyleSheet, ActivityIndicator, View, StatusBar, Platform } from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";
import ProfileScreen from "./screens/ProfileScreen";
import SymptomScreen from "./screens/SymptomScreen";
import EmergencyScreen from "./screens/EmergencyScreen";
import ContactsScreen from "./screens/ContactsScreen";
import TelehealthScreen from "./screens/TelehealthScreen";

export default function App() {
  const [loading, setLoading] = useState(true);
  const [screen, setScreen] = useState("profile");
  const [userId, setUserId] = useState(null);
  const [emergencyPayload, setEmergencyPayload] = useState(null);
  const [telehealthSymptom, setTelehealthSymptom] = useState("");

  useEffect(() => {
    // Check if profile was previously saved on device
    AsyncStorage.getItem("saved_user_id").then((id) => {
      if (id) {
        setUserId(parseInt(id, 10));
        setScreen("symptom");
      }
      setLoading(false);
    });
  }, []);

  const handleProfileCreated = async (id) => {
    setUserId(id);
    await AsyncStorage.setItem("saved_user_id", id.toString());
    setScreen("contacts");
  };

  const resetProfile = async () => {
    await AsyncStorage.removeItem("saved_user_id");
    setUserId(null);
    setScreen("profile");
  };

  const handleOpenTelehealth = (symptomText = "") => {
    setTelehealthSymptom(symptomText || "");
    setScreen("telehealth");
  };

  if (loading) {
    return (
      <View style={[styles.container, { justifyContent: "center", alignItems: "center" }]}>
        <StatusBar barStyle="light-content" backgroundColor="#0f1115" />
        <ActivityIndicator size="large" color="#e63946" />
      </View>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <StatusBar barStyle="light-content" backgroundColor="#0f1115" />
      {screen === "profile" && (
        <ProfileScreen onProfileCreated={handleProfileCreated} />
      )}
      {screen === "contacts" && (
        <ContactsScreen userId={userId} onDone={() => setScreen("symptom")} />
      )}
      {screen === "emergency" && (
        <EmergencyScreen userId={userId} payload={emergencyPayload} onDone={() => setScreen("symptom")} />
      )}
      {screen === "telehealth" && (
        <TelehealthScreen
          userId={userId}
          symptomText={telehealthSymptom}
          onDone={() => setScreen("symptom")}
        />
      )}
      {screen === "symptom" && (
        <SymptomScreen
          userId={userId}
          onCritical={(payload) => { setEmergencyPayload(payload); setScreen("emergency"); }}
          onManageContacts={() => setScreen("contacts")}
          onResetProfile={resetProfile}
          onOpenTelehealth={handleOpenTelehealth}
        />
      )}
    </SafeAreaView>
  );
}

const ANDROID_STATUS_BAR_HEIGHT = StatusBar.currentHeight || 28;

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#0f1115",
    paddingTop: Platform.OS === "android" ? ANDROID_STATUS_BAR_HEIGHT + 14 : 14,
  },
});