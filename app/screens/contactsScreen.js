import React, { useEffect, useState } from "react";
import { View, Text, TextInput, TouchableOpacity, FlatList, StyleSheet, Alert } from "react-native";
import { api } from "../api";

export default function ContactsScreen({ userId, onDone }) {
  const [contacts, setContacts] = useState([]);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [relationship, setRelationship] = useState("");
  const [loading, setLoading] = useState(false);

  const loadContacts = async () => {
    try {
      const data = await api.listContacts(userId);
      setContacts(data);
    } catch (err) {
      Alert.alert("Error", `Could not load contacts: ${err.message}`);
    }
  };

  useEffect(() => { loadContacts(); }, []);

  const handleAdd = async () => {
    if (!name || !phone) {
      Alert.alert("Missing info", "Name and phone number are required.");
      return;
    }
    setLoading(true);
    try {
      await api.addContact({ user_id: userId, name, phone_number: phone, relationship });
      setName(""); setPhone(""); setRelationship("");
      await loadContacts();
    } catch (err) {
      Alert.alert("Could not save contact", err.message || String(err));
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (id) => {
    try {
      await api.deleteContact(id);
      loadContacts();
    } catch (err) {
      Alert.alert("Error", `Could not delete contact: ${err.message}`);
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Emergency Contacts</Text>

      <FlatList
        data={contacts}
        keyExtractor={(item) => String(item.id)}
        renderItem={({ item }) => (
          <View style={styles.contactRow}>
            <View>
              <Text style={styles.contactName}>{item.name} {item.relationship ? `(${item.relationship})` : ""}</Text>
              <Text style={styles.contactPhone}>{item.phone_number}</Text>
            </View>
            <TouchableOpacity onPress={() => handleDelete(item.id)}>
              <Text style={styles.deleteText}>Remove</Text>
            </TouchableOpacity>
          </View>
        )}
        ListEmptyComponent={<Text style={styles.empty}>No contacts yet — add one below.</Text>}
      />

      <TextInput style={styles.input} placeholder="Contact name" placeholderTextColor="#888" value={name} onChangeText={setName} />
      <TextInput style={styles.input} placeholder="Phone number, e.g. +919876543210" placeholderTextColor="#888" value={phone} onChangeText={setPhone} keyboardType="phone-pad" />
      <TextInput style={styles.input} placeholder="Relationship (optional), e.g. Mother" placeholderTextColor="#888" value={relationship} onChangeText={setRelationship} />

      <TouchableOpacity style={styles.button} onPress={handleAdd} disabled={loading}>
        <Text style={styles.buttonText}>{loading ? "Saving..." : "Add Contact"}</Text>
      </TouchableOpacity>

      <TouchableOpacity style={styles.doneButton} onPress={onDone}>
        <Text style={styles.buttonText}>Done</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 24, backgroundColor: "#0f1115" },
  title: { fontSize: 22, fontWeight: "700", color: "#fff", marginBottom: 16 },
  contactRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", backgroundColor: "#1c1f26", padding: 14, borderRadius: 10, marginBottom: 8 },
  contactName: { color: "#fff", fontSize: 15, fontWeight: "600" },
  contactPhone: { color: "#aaa", fontSize: 13, marginTop: 2 },
  deleteText: { color: "#e63946", fontWeight: "600" },
  empty: { color: "#888", textAlign: "center", marginVertical: 20 },
  input: { backgroundColor: "#1c1f26", color: "#fff", borderRadius: 10, padding: 14, marginBottom: 10, marginTop: 12 },
  button: { backgroundColor: "#2a6ef5", borderRadius: 10, padding: 14, alignItems: "center", marginTop: 8 },
  doneButton: { backgroundColor: "#333", borderRadius: 10, padding: 14, alignItems: "center", marginTop: 10 },
  buttonText: { color: "#fff", fontWeight: "700" },
});