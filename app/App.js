import React, { useState, useEffect } from "react";
import { SafeAreaView, StyleSheet, ActivityIndicator, View } from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";
import ProfileScreen from "./screens/ProfileScreen";
import SymptomScreen from "./screens/SymptomScreen";
import EmergencyScreen from "./screens/EmergencyScreen";
import ContactsScreen from "./screens/ContactsScreen";

export default function App() {
  const [loading, setLoading] = useState(true);
  const [screen, setScreen] = useState("profile");
  const [userId, setUserId] = useState(null);
  const [emergencyPayload, setEmergencyPayload] = useState(null);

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

  if (loading) {
    return (
      <View style={[styles.container, { justifyContent: "center", alignItems: "center" }]}>
        <ActivityIndicator size="large" color="#e63946" />
      </View>
    );
  }

  if (screen === "profile") {
    return (
      <SafeAreaView style={styles.container}>
        <ProfileScreen onProfileCreated={handleProfileCreated} />
      </SafeAreaView>
    );
  }
  if (screen === "contacts") {
    return (
      <SafeAreaView style={styles.container}>
        <ContactsScreen userId={userId} onDone={() => setScreen("symptom")} />
      </SafeAreaView>
    );
  }
  if (screen === "emergency") {
    return (
      <SafeAreaView style={styles.container}>
        <EmergencyScreen userId={userId} payload={emergencyPayload} onDone={() => setScreen("symptom")} />
      </SafeAreaView>
    );
  }
  return (
    <SafeAreaView style={styles.container}>
      <SymptomScreen
        userId={userId}
        onCritical={(payload) => { setEmergencyPayload(payload); setScreen("emergency"); }}
        onManageContacts={() => setScreen("contacts")}
        onResetProfile={resetProfile}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#0f1115" },
});