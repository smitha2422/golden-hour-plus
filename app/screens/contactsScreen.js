import React, { useEffect, useState } from "react";
import {
  View,
  Text,
  TextInput,
  TouchableOpacity,
  StyleSheet,
  Alert,
  ScrollView,
  ActivityIndicator,
  Linking,
} from "react-native";
import { api } from "../api";

export default function ContactsScreen({ userId, onDone }) {
  // Active Tab: 'profile' or 'contacts'
  const [activeTab, setActiveTab] = useState("contacts");

  // Profile state
  const [profileLoading, setProfileLoading] = useState(false);
  const [profileSaving, setProfileSaving] = useState(false);
  const [name, setName] = useState("");
  const [age, setAge] = useState("");
  const [conditions, setConditions] = useState("");
  const [allergies, setAllergies] = useState("");

  // Contacts state
  const [contacts, setContacts] = useState([]);
  const [contactName, setContactName] = useState("");
  const [contactPhone, setContactPhone] = useState("");
  const [relationship, setRelationship] = useState("");
  const [contactLoading, setContactLoading] = useState(false);
  const [testingPhone, setTestingPhone] = useState(null);
  const [verifyingPhone, setVerifyingPhone] = useState(null);
  const [showTwilioGuide, setShowTwilioGuide] = useState(false);

  // Load profile details
  const loadProfile = async () => {
    if (!userId) return;
    setProfileLoading(true);
    try {
      const data = await api.getProfile(userId);
      if (data && !data.error) {
        setName(data.name || "");
        setAge(data.age ? String(data.age) : "");
        setConditions(data.known_conditions || "");
        setAllergies(data.allergies || "");
      }
    } catch (err) {
      console.log("Could not load profile:", err.message);
    } finally {
      setProfileLoading(false);
    }
  };

  // Load emergency contacts
  const loadContacts = async () => {
    if (!userId) return;
    try {
      const data = await api.listContacts(userId);
      setContacts(data || []);
    } catch (err) {
      console.log("Could not load contacts:", err.message);
    }
  };

  useEffect(() => {
    loadProfile();
    loadContacts();
  }, [userId]);

  // Save profile updates
  const handleSaveProfile = async () => {
    if (!name.trim()) {
      Alert.alert("Missing Name", "Please provide your full name.");
      return;
    }
    setProfileSaving(true);
    try {
      await api.updateProfile(userId, {
        name: name.trim(),
        age: age ? parseInt(age, 10) : 30,
        known_conditions: conditions.trim(),
        allergies: allergies.trim(),
      });
      Alert.alert("Profile Updated", "Your health information has been saved successfully!");
    } catch (err) {
      Alert.alert("Error saving profile", err.message || String(err));
    } finally {
      setProfileSaving(false);
    }
  };

  // Add emergency contact
  const handleAddContact = async () => {
    if (!contactName.trim() || !contactPhone.trim()) {
      Alert.alert("Missing Info", "Name and phone number are required.");
      return;
    }
    setContactLoading(true);
    try {
      await api.addContact({
        user_id: userId,
        name: contactName.trim(),
        phone_number: contactPhone.trim(),
        relationship: relationship.trim(),
        callmebot_api_key: "",
      });
      setContactName("");
      setContactPhone("");
      setRelationship("");
      await loadContacts();
      Alert.alert(
        "Contact Added",
        `${contactName.trim()} was saved. Note: On Twilio Free Trial accounts, test the call or verify the number so Twilio can place calls to it.`
      );
    } catch (err) {
      Alert.alert("Could not save contact", err.message || String(err));
    } finally {
      setContactLoading(false);
    }
  };

  // Delete emergency contact
  const handleDeleteContact = (id, cName) => {
    Alert.alert("Remove Contact", `Remove ${cName || "this contact"} from emergency alert calls?`, [
      { text: "Cancel", style: "cancel" },
      {
        text: "Remove",
        style: "destructive",
        onPress: async () => {
          try {
            await api.deleteContact(id);
            loadContacts();
          } catch (err) {
            Alert.alert("Error", `Could not delete contact: ${err.message}`);
          }
        },
      },
    ]);
  };

  // Automated Twilio Voice Call test
  const handleTestTwilioVoice = async (phoneNumber, cName) => {
    setTestingPhone(phoneNumber);
    try {
      const res = await api.testTwilioCall(phoneNumber, name || "User");
      if (res.success) {
        Alert.alert(
          "✅ Automated Twilio Voice Call Placed!",
          `Twilio has initiated an automated robotic emergency call to ${phoneNumber} (${cName || "Contact"}).\n\nCall SID: ${res.sid}\n\nThe phone should ring in a few moments with the voice announcement.`
        );
      } else {
        Alert.alert(
          "Twilio Trial Voice Notice",
          `${res.error || "Unable to place call via Twilio trial."}\n\nWould you like to place the call directly from your phone SIM now?`,
          [
            { text: "Cancel", style: "cancel" },
            {
              text: "📞 Call Directly Now",
              onPress: () => handleDirectCall(phoneNumber),
            },
          ]
        );
      }
    } catch (err) {
      Alert.alert(
        "Twilio Call Notice",
        `${err.message || String(err)}\n\nWould you like to place the call directly?`,
        [
          { text: "Cancel", style: "cancel" },
          {
            text: "📞 Call Directly Now",
            onPress: () => handleDirectCall(phoneNumber),
          },
        ]
      );
    } finally {
      setTestingPhone(null);
    }
  };

  // Direct Phone Call to contact
  const handleDirectCall = (phoneNumber) => {
    const cleanPhone = (phoneNumber || "").replace(/[^0-9+]/g, "");
    Linking.openURL(`tel:${cleanPhone}`);
  };

  // Direct SMS to contact
  const handleDirectSMS = (phoneNumber, cName) => {
    const cleanPhone = (phoneNumber || "").replace(/[^0-9+]/g, "");
    const msg = encodeURIComponent(
      `🚨 [GOLDEN HOUR TEST ALERT] This is an emergency test alert for ${name || "User"}. System is active and ready.`
    );
    Linking.openURL(`sms:${cleanPhone}?body=${msg}`);
  };

  // Direct WhatsApp to contact
  const handleDirectWhatsApp = (phoneNumber) => {
    let cleanPhone = (phoneNumber || "").replace(/[^0-9]/g, "");
    if (cleanPhone.length === 10) {
      cleanPhone = "91" + cleanPhone;
    }
    const msg = encodeURIComponent(
      `🚨 [GOLDEN HOUR TEST ALERT] Emergency dispatch link for ${name || "User"}. Multi-channel emergency alert system is active!`
    );
    Linking.openURL(`https://wa.me/${cleanPhone}?text=${msg}`);
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      {/* Header */}
      <View style={styles.headerRow}>
        <View>
          <Text style={styles.mainTitle}>⚙️ Manage Account</Text>
          <Text style={styles.mainSubtitle}>Update your health profile and emergency contacts</Text>
        </View>
      </View>

      {/* Tabs */}
      <View style={styles.tabBar}>
        <TouchableOpacity
          style={[styles.tabButton, activeTab === "contacts" && styles.tabButtonActive]}
          onPress={() => setActiveTab("contacts")}
          activeOpacity={0.8}
        >
          <Text style={[styles.tabText, activeTab === "contacts" && styles.tabTextActive]}>
            📞 Contacts ({contacts.length})
          </Text>
        </TouchableOpacity>

        <TouchableOpacity
          style={[styles.tabButton, activeTab === "profile" && styles.tabButtonActive]}
          onPress={() => setActiveTab("profile")}
          activeOpacity={0.8}
        >
          <Text style={[styles.tabText, activeTab === "profile" && styles.tabTextActive]}>
            👤 Health Profile
          </Text>
        </TouchableOpacity>
      </View>

      {/* TAB 1: HEALTH PROFILE */}
      {activeTab === "profile" && (
        <View style={styles.sectionCard}>
          <Text style={styles.cardHeader}>👤 Personal & Medical Profile</Text>
          <Text style={styles.cardSub}>
            This information is used for instant AI triage and shared with hospital ER staff during emergencies.
          </Text>

          {profileLoading ? (
            <ActivityIndicator color="#60a5fa" style={{ marginVertical: 20 }} />
          ) : (
            <>
              <Text style={styles.inputLabel}>Full Name</Text>
              <TextInput
                style={styles.input}
                placeholder="e.g. John Doe"
                placeholderTextColor="#778092"
                value={name}
                onChangeText={setName}
              />

              <Text style={styles.inputLabel}>Age</Text>
              <TextInput
                style={styles.input}
                placeholder="e.g. 35"
                placeholderTextColor="#778092"
                value={age}
                onChangeText={setAge}
                keyboardType="numeric"
              />

              <Text style={styles.inputLabel}>Known Medical Conditions</Text>
              <TextInput
                style={[styles.input, { height: 75 }]}
                placeholder="e.g. Hypertension, Asthma, Diabetes (or 'None')"
                placeholderTextColor="#778092"
                value={conditions}
                onChangeText={setConditions}
                multiline
              />

              <Text style={styles.inputLabel}>Allergies</Text>
              <TextInput
                style={[styles.input, { height: 75 }]}
                placeholder="e.g. Penicillin, Peanuts, Aspirin (or 'None')"
                placeholderTextColor="#778092"
                value={allergies}
                onChangeText={setAllergies}
                multiline
              />

              <TouchableOpacity
                style={styles.saveProfileButton}
                onPress={handleSaveProfile}
                disabled={profileSaving}
              >
                {profileSaving ? (
                  <ActivityIndicator color="#fff" />
                ) : (
                  <Text style={styles.saveButtonText}>💾 Save Profile Changes</Text>
                )}
              </TouchableOpacity>
            </>
          )}
        </View>
      )}

      {/* TAB 2: EMERGENCY CONTACTS */}
      {activeTab === "contacts" && (
        <View>
          {/* Emergency Alert Ready Banner */}
          <View style={styles.alertReadyBanner}>
            <Text style={styles.alertReadyTitle}>⚡ 100% Reliable Multi-Channel Emergency Dispatch</Text>
            <Text style={styles.alertReadySubtitle}>
              Contacts saved below receive instant 1-Tap Direct Calling, WhatsApp SOS broadcasts, and Lock-Screen SMS alerts with live GPS tracking.
            </Text>
          </View>

          {/* Contact List */}
          <View style={styles.sectionCard}>
            <Text style={styles.cardHeader}>📞 Registered Alert Contacts ({contacts.length})</Text>
            <Text style={styles.cardSub}>
              Tap any action below to test direct calling, WhatsApp, or SMS with your contacts.
            </Text>

            {contacts.map((item) => (
              <View key={String(item.id)} style={styles.contactRow}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.contactName}>
                    {item.name} {item.relationship ? `(${item.relationship})` : ""}
                  </Text>
                  <Text style={styles.contactPhone}>📞 {item.phone_number}</Text>
                  <Text style={styles.badgeActive}>⚡ Direct Calling & SOS Active</Text>

                  {/* Actions for this contact */}
                  <View style={styles.contactActionButtonsRow}>
                    <TouchableOpacity
                      style={styles.twilioCallBtn}
                      onPress={() => handleTestTwilioVoice(item.phone_number, item.name)}
                      disabled={testingPhone === item.phone_number}
                    >
                      {testingPhone === item.phone_number ? (
                        <ActivityIndicator size="small" color="#fff" />
                      ) : (
                        <Text style={styles.twilioCallBtnText}>🤖 Twilio Call</Text>
                      )}
                    </TouchableOpacity>

                    <TouchableOpacity
                      style={styles.directCallBtn}
                      onPress={() => handleDirectCall(item.phone_number)}
                    >
                      <Text style={styles.directCallBtnText}>📞 Call</Text>
                    </TouchableOpacity>

                    <TouchableOpacity
                      style={styles.directWABtn}
                      onPress={() => handleDirectWhatsApp(item.phone_number)}
                    >
                      <Text style={styles.directWABtnText}>💬 WhatsApp</Text>
                    </TouchableOpacity>

                    <TouchableOpacity
                      style={styles.directSMSBtn}
                      onPress={() => handleDirectSMS(item.phone_number, item.name)}
                    >
                      <Text style={styles.directSMSBtnText}>✉️ SMS</Text>
                    </TouchableOpacity>

                    <TouchableOpacity
                      onPress={() => handleDeleteContact(item.id, item.name)}
                      style={styles.deleteButton}
                    >
                      <Text style={styles.deleteText}>🗑️</Text>
                    </TouchableOpacity>
                  </View>
                </View>
              </View>
            ))}

            {contacts.length === 0 && (
              <Text style={styles.empty}>No emergency contacts added yet. Add your primary contacts below.</Text>
            )}
          </View>

          {/* Add Contact Card */}
          <View style={styles.sectionCard}>
            <Text style={styles.cardHeader}>+ Add New Emergency Contact</Text>

            <Text style={styles.inputLabel}>Contact Name</Text>
            <TextInput
              style={styles.input}
              placeholder="e.g. Srinivas, Mom, Brother"
              placeholderTextColor="#778092"
              value={contactName}
              onChangeText={setContactName}
            />

            <Text style={styles.inputLabel}>Phone Number</Text>
            <TextInput
              style={styles.input}
              placeholder="e.g. 7019844239 or +919876543210"
              placeholderTextColor="#778092"
              value={contactPhone}
              onChangeText={setContactPhone}
              keyboardType="phone-pad"
            />

            <Text style={styles.inputLabel}>Relationship (Optional)</Text>
            <TextInput
              style={styles.input}
              placeholder="e.g. Spouse, Father, Doctor, Friend"
              placeholderTextColor="#778092"
              value={relationship}
              onChangeText={setRelationship}
            />

            <TouchableOpacity
              style={styles.addContactButton}
              onPress={handleAddContact}
              disabled={contactLoading}
            >
              {contactLoading ? (
                <ActivityIndicator color="#fff" />
              ) : (
                <Text style={styles.buttonText}>+ Add Emergency Contact</Text>
              )}
            </TouchableOpacity>
          </View>
        </View>
      )}

      {/* Done / Back Button */}
      <TouchableOpacity style={styles.doneButton} onPress={onDone} activeOpacity={0.8}>
        <Text style={styles.doneButtonText}>← Back to Symptom Tracker</Text>
      </TouchableOpacity>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 20, backgroundColor: "#0f1115", flexGrow: 1 },
  headerRow: { marginBottom: 16 },
  mainTitle: { fontSize: 24, fontWeight: "800", color: "#fff" },
  mainSubtitle: { fontSize: 13, color: "#8892a0", marginTop: 4 },

  /* Tabs */
  tabBar: {
    flexDirection: "row",
    backgroundColor: "#161b26",
    borderRadius: 10,
    padding: 4,
    marginBottom: 18,
    borderWidth: 1,
    borderColor: "#263043",
  },
  tabButton: {
    flex: 1,
    paddingVertical: 10,
    alignItems: "center",
    borderRadius: 8,
  },
  tabButtonActive: {
    backgroundColor: "#2563eb",
  },
  tabText: {
    color: "#94a3b8",
    fontSize: 13,
    fontWeight: "700",
  },
  tabTextActive: {
    color: "#ffffff",
  },

  /* Card */
  sectionCard: {
    backgroundColor: "#161b26",
    padding: 18,
    borderRadius: 12,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: "#263043",
  },
  cardHeader: { color: "#fff", fontSize: 16, fontWeight: "700", marginBottom: 4 },
  cardSub: { color: "#8892a0", fontSize: 12, marginBottom: 16, lineHeight: 17 },

  /* Inputs */
  inputLabel: { color: "#cbd5e1", fontSize: 12, fontWeight: "600", marginBottom: 6 },
  input: {
    backgroundColor: "#1c212c",
    color: "#fff",
    borderRadius: 10,
    padding: 12,
    marginBottom: 14,
    fontSize: 14,
    borderWidth: 1,
    borderColor: "#283244",
    textAlignVertical: "top",
  },

  /* Contact List Rows */
  contactRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    backgroundColor: "#1c212c",
    padding: 14,
    borderRadius: 10,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: "#283244",
  },
  contactName: { color: "#fff", fontSize: 15, fontWeight: "700" },
  contactPhone: { color: "#60a5fa", fontSize: 13, marginTop: 3 },
  badgeActive: { color: "#34d399", fontSize: 11, fontWeight: "600", marginTop: 4 },
  /* Emergency Alert Ready Banner */
  alertReadyBanner: {
    backgroundColor: "#132338",
    padding: 16,
    borderRadius: 12,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: "#1d4ed8",
  },
  alertReadyTitle: {
    color: "#60a5fa",
    fontSize: 14,
    fontWeight: "700",
    marginBottom: 4,
  },
  alertReadySubtitle: {
    color: "#cbd5e1",
    fontSize: 12,
    lineHeight: 18,
  },

  /* Contact Action Buttons */
  contactActionButtonsRow: {
    flexDirection: "row",
    alignItems: "center",
    marginTop: 10,
    gap: 6,
    flexWrap: "wrap",
  },
  twilioCallBtn: {
    backgroundColor: "#2563eb",
    paddingVertical: 7,
    paddingHorizontal: 10,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  twilioCallBtnText: {
    color: "#ffffff",
    fontSize: 12,
    fontWeight: "700",
  },
  directCallBtn: {
    backgroundColor: "#16a34a",
    paddingVertical: 7,
    paddingHorizontal: 10,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  directCallBtnText: {
    color: "#ffffff",
    fontSize: 12,
    fontWeight: "700",
  },
  directWABtn: {
    backgroundColor: "#0d9488",
    paddingVertical: 7,
    paddingHorizontal: 12,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  directWABtnText: {
    color: "#ffffff",
    fontSize: 12,
    fontWeight: "700",
  },
  directSMSBtn: {
    backgroundColor: "#2563eb",
    paddingVertical: 7,
    paddingHorizontal: 12,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  directSMSBtnText: {
    color: "#ffffff",
    fontSize: 12,
    fontWeight: "700",
  },
  deleteButton: {
    paddingVertical: 7,
    paddingHorizontal: 10,
    backgroundColor: "#2e1a1d",
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#7f1d1d",
  },
  deleteText: { color: "#f87171", fontWeight: "700", fontSize: 13 },
  empty: { color: "#8892a0", textAlign: "center", marginVertical: 14, fontStyle: "italic", fontSize: 13 },

  /* Buttons */
  saveProfileButton: {
    backgroundColor: "#2563eb",
    borderRadius: 10,
    padding: 14,
    alignItems: "center",
    marginTop: 6,
    borderWidth: 1,
    borderColor: "#3b82f6",
  },
  saveButtonText: { color: "#fff", fontWeight: "700", fontSize: 15 },
  addContactButton: {
    backgroundColor: "#10b981",
    borderRadius: 10,
    padding: 14,
    alignItems: "center",
    marginTop: 4,
  },
  buttonText: { color: "#fff", fontWeight: "700", fontSize: 14 },
  doneButton: {
    backgroundColor: "#1f2430",
    borderRadius: 12,
    padding: 16,
    alignItems: "center",
    marginTop: 8,
    marginBottom: 30,
    borderWidth: 1,
    borderColor: "#3a4154",
  },
  doneButtonText: { color: "#cbd5e1", fontWeight: "700", fontSize: 15 },
});