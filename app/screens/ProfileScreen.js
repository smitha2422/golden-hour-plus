import React, { useState } from "react";
import { View, Text, TextInput, TouchableOpacity, StyleSheet, Alert, ScrollView } from "react-native";
import { api } from "../api";

export default function ProfileScreen({ onProfileCreated }) {
  const [name, setName] = useState("");
  const [age, setAge] = useState("");
  const [conditions, setConditions] = useState("");
  const [allergies, setAllergies] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async () => {
    if (!name || !age) {
      Alert.alert("Missing info", "Name and age are required.");
      return;
    }
    setLoading(true);
    try {
      const profile = await api.createProfile({
        name,
        age: parseInt(age, 10),
        known_conditions: conditions,
        allergies,
        emergency_contacts: "",
      });
      onProfileCreated(profile.id);
    } catch (err) {
      Alert.alert("Error", "Could not reach the backend. Check API_BASE in api.js and that the server is running with --host 0.0.0.0.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.title}>Golden Hour+</Text>
      <Text style={styles.subtitle}>Set up your health profile</Text>

      <TextInput style={styles.input} placeholder="Full name" placeholderTextColor="#888" value={name} onChangeText={setName} />
      <TextInput style={styles.input} placeholder="Age" placeholderTextColor="#888" value={age} onChangeText={setAge} keyboardType="numeric" />
      <TextInput style={styles.input} placeholder="Known conditions (comma separated)" placeholderTextColor="#888" value={conditions} onChangeText={setConditions} />
      <TextInput style={styles.input} placeholder="Allergies (comma separated)" placeholderTextColor="#888" value={allergies} onChangeText={setAllergies} />

      <TouchableOpacity style={styles.button} onPress={handleSubmit} disabled={loading}>
        <Text style={styles.buttonText}>{loading ? "Saving..." : "Create Profile"}</Text>
      </TouchableOpacity>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 24, flexGrow: 1, justifyContent: "center" },
  title: { fontSize: 28, fontWeight: "700", color: "#fff", textAlign: "center" },
  subtitle: { fontSize: 15, color: "#aaa", textAlign: "center", marginBottom: 24 },
  input: { backgroundColor: "#1c1f26", color: "#fff", borderRadius: 10, padding: 14, marginBottom: 12, fontSize: 15 },
  button: { backgroundColor: "#e63946", borderRadius: 10, padding: 16, marginTop: 8, alignItems: "center" },
  buttonText: { color: "#fff", fontWeight: "700", fontSize: 16 },
});