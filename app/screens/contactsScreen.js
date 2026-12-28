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
import { api, getApiBase, setCustomApiBase, resetToAutoApiBase, isNetworkError } from "../api";
import { offlineStorage } from "../offline/offlineStorage";
import { useLanguage } from "../i18n/LanguageContext";

export default function ContactsScreen({ userId, onDone, onSwitchUser, onResetProfile }) {
  const { t, language } = useLanguage();
  // Active Tab: 'contacts', 'profile', or 'server'
  const [activeTab, setActiveTab] = useState("contacts");

  // Server connection state
  const [serverUrl, setServerUrl] = useState(getApiBase());
  const [isTestingServer, setIsTestingServer] = useState(false);
  const [serverStatus, setServerStatus] = useState(null);
  const [showServerConfig, setShowServerConfig] = useState(false);

  // Profile state
  const [profileLoading, setProfileLoading] = useState(false);
  const [profileSaving, setProfileSaving] = useState(false);
  const [profileLoadError, setProfileLoadError] = useState("");
  const [allProfiles, setAllProfiles] = useState([]);
  const [name, setName] = useState("");
  const [age, setAge] = useState("");
  const [ownPhone, setOwnPhone] = useState("");
  const [conditions, setConditions] = useState("");
  const [allergies, setAllergies] = useState("");

  // Contacts state
  const [contacts, setContacts] = useState([]);
  const [contactName, setContactName] = useState("");
  const [contactPhone, setContactPhone] = useState("");
  const [relationship, setRelationship] = useState("");
  const [telegramChatId, setTelegramChatId] = useState("");
  const [priorityOrder, setPriorityOrder] = useState("");
  const [appUserId, setAppUserId] = useState("");
  const [contactLoading, setContactLoading] = useState(false);
  const [testingPhone, setTestingPhone] = useState(null);
  const [testingTelegram, setTestingTelegram] = useState(null);
  const [detectingTelegram, setDetectingTelegram] = useState(false);
  const [botInfo, setBotInfo] = useState(null);
  const [recentTelegramUsers, setRecentTelegramUsers] = useState([]);

  // Existing contact inline Telegram edit state
  const [editingContactId, setEditingContactId] = useState(null);
  const [editChatIdText, setEditChatIdText] = useState("");
  const [savingEditId, setSavingEditId] = useState(false);

  const checkServerHealth = async (urlToCheck = null) => {
    setIsTestingServer(true);
    const target = urlToCheck || getApiBase();
    const isUp = await api.pingServer(target);
    setServerUrl(getApiBase());
    setServerStatus(isUp ? "connected" : "unreachable");
    setIsTestingServer(false);
  };

  const handleAutoDetectServer = async () => {
    const autoUrl = await resetToAutoApiBase();
    setServerUrl(autoUrl);
    await checkServerHealth(autoUrl);
    Alert.alert("Auto-Detect Complete", `Using Expo LAN backend URL: ${autoUrl}`);
  };

  const handleSaveCustomServer = async () => {
    if (!serverUrl.trim()) return;
    const updated = await setCustomApiBase(serverUrl.trim());
    setServerUrl(updated);
    await checkServerHealth(updated);
    Alert.alert("Server Config Updated", `App backend URL set to: ${updated}`);
  };

  // Load all registered profiles for easy switching
  const loadAllProfiles = async () => {
    try {
      const list = await api.listProfiles();
      if (Array.isArray(list)) {
        setAllProfiles(list);
      }
    } catch (err) {
      // Ignore quietly
    }
  };

  // Load profile details
  const loadProfile = async () => {
    if (!userId) return;
    setProfileLoading(true);
    setProfileLoadError("");
    try {
      const data = await api.getProfile(userId);
      if (data && data.id && !data.error) {
        setName(data.name || "");
        setAge(data.age ? String(data.age) : "");
        setOwnPhone(data.phone_number || "");
        setConditions(data.known_conditions || "");
        setAllergies(data.allergies || "");
        await offlineStorage.cacheProfile(data);
      } else {
        setProfileLoadError(`Profile #${userId} was not found on the server.`);
      }
    } catch (err) {
      console.log("Could not load profile:", err.message);
      if (isNetworkError(err)) {
        setProfileLoadError(`Offline: cannot reach ${getApiBase()}. Showing cached details if available.`);
        const cached = await offlineStorage.getCachedProfile();
        if (cached && cached.id === userId) {
          setName(cached.name || "");
          setAge(cached.age ? String(cached.age) : "");
          setOwnPhone(cached.phone_number || "");
          setConditions(cached.known_conditions || "");
          setAllergies(cached.allergies || "");
        }
      } else {
        setProfileLoadError(err.message || `Could not load Profile #${userId}`);
      }
    } finally {
      setProfileLoading(false);
    }
  };

  // Load emergency contacts
  const loadContacts = async () => {
    if (!userId) return;
    try {
      const data = await api.listContacts(userId);
      if (Array.isArray(data)) {
        setContacts(data);
        await offlineStorage.cacheContacts(data);
      }
    } catch (err) {
      console.log("Could not load contacts:", err.message);
      const cached = await offlineStorage.getCachedContacts();
      if (Array.isArray(cached) && cached.length > 0 && contacts.length === 0) {
        setContacts(cached);
      }
    }
  };

  useEffect(() => {
    loadProfile();
    loadContacts();
    loadAllProfiles();
    checkServerHealth();
  }, [userId]);

  // Save profile updates
  const handleSaveProfile = async () => {
    if (!name.trim()) {
      Alert.alert("Missing Name", "Please provide your full name.");
      return;
    }
    const parsedAge = age.trim() ? parseInt(age.trim(), 10) : 30;
    if (isNaN(parsedAge) || parsedAge < 1 || parsedAge > 130) {
      Alert.alert("Invalid Age", "Please enter a valid age between 1 and 130.");
      return;
    }
    setProfileSaving(true);
    try {
      const payload = {
        name: name.trim(),
        age: parsedAge,
        phone_number: ownPhone.trim(),
        known_conditions: conditions.trim(),
        allergies: allergies.trim(),
      };
      const updated = await api.updateProfile(userId, payload);
      if (!updated || updated.error || !updated.id) {
        throw new Error(updated?.detail || updated?.error || "Profile could not be saved.");
      }
      setProfileLoadError("");
      await offlineStorage.cacheProfile(updated);
      await loadAllProfiles();
      Alert.alert("Profile Updated", "Your health information and phone number have been saved successfully!");
    } catch (err) {
      if (err.status === 404 || String(err.message || "").toLowerCase().includes("not found")) {
        Alert.alert(
          "Profile Not Found",
          `Profile #${userId} does not exist on the server. Would you like to save these details as a new profile?`,
          [
            { text: "Cancel", style: "cancel" },
            {
              text: "Save as New Profile",
              onPress: async () => {
                try {
                  const created = await api.createProfile({
                    name: name.trim(),
                    age: parsedAge,
                    phone_number: ownPhone.trim(),
                    known_conditions: conditions.trim(),
                    allergies: allergies.trim(),
                    emergency_contacts: "",
                  });
                  if (created && created.id) {
                    await offlineStorage.cacheProfile(created);
                    if (onSwitchUser) await onSwitchUser(created.id);
                    await loadAllProfiles();
                    Alert.alert("Profile Created", `Saved ${created.name} as Profile #${created.id}!`);
                  }
                } catch (createErr) {
                  Alert.alert("Error Creating Profile", createErr.message || String(createErr));
                }
              },
            },
          ]
        );
      } else {
        Alert.alert("Error saving profile", err.message || String(err));
      }
    } finally {
      setProfileSaving(false);
    }
  };

  // Add emergency contact
  const handleAddContact = async () => {
    if (!contactName.trim() || !contactPhone.trim()) {
      Alert.alert("Missing Info", "Contact name and phone number are required.");
      return;
    }

    // Check if entered number matches user's own profile phone
    const cleanContact = contactPhone.replace(/[^0-9]/g, "");
    const cleanOwn = ownPhone.replace(/[^0-9]/g, "");
    if (cleanOwn && cleanContact && (cleanOwn === cleanContact || cleanOwn.endsWith(cleanContact) || cleanContact.endsWith(cleanOwn))) {
      Alert.alert(
        "Invalid Contact Number",
        "This number matches your own profile number. Emergency contacts must be a different person's phone (e.g. family member, friend, doctor)."
      );
      return;
    }

    setContactLoading(true);
    try {
      const parsedPriority = priorityOrder.trim() ? parseInt(priorityOrder.trim(), 10) : (contacts.length + 1);
      const parsedAppUserId = appUserId.trim() ? parseInt(appUserId.trim(), 10) : null;
      const res = await api.addContact({
        user_id: userId,
        name: contactName.trim(),
        phone_number: contactPhone.trim(),
        relationship: relationship.trim(),
        telegram_chat_id: telegramChatId.trim(),
        priority_order: isNaN(parsedPriority) || parsedPriority < 1 ? contacts.length + 1 : parsedPriority,
        app_user_id: parsedAppUserId && !isNaN(parsedAppUserId) ? parsedAppUserId : null,
        is_app_registered: parsedAppUserId && !isNaN(parsedAppUserId) ? 1 : 0,
      });
      if (res && res.error) {
        Alert.alert("Contact Error", res.error);
        return;
      }
      setContactName("");
      setContactPhone("");
      setRelationship("");
      setTelegramChatId("");
      setPriorityOrder("");
      setAppUserId("");
      await loadContacts();
      Alert.alert(
        "✅ Emergency Contact Saved",
        `${contactName.trim()} was saved as Priority #${res.priority_order || contacts.length + 1}. During SOS, Golden Hour+ calls contacts one-by-one (Contact #1 → #2 → #3) via Agora in-app audio/video, with Telegram & SMS backup.`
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

  // Automated Telegram Bot Test
  const handleTestTelegram = async (chatId, cName) => {
    if (!chatId || !String(chatId).trim()) {
      Alert.alert(
        "Telegram Chat ID Missing",
        `To test free automated Telegram delivery, add the Telegram Chat ID for ${cName || "this contact"}.\n\nHow to get it:\n1. Contact opens Telegram and searches for @goldenhourplus_alert_bot.\n2. Tap 'Start' or send any message.\n3. Tap 'Auto-Detect Chat ID' to capture it automatically.`
      );
      return;
    }
    setTestingTelegram(chatId);
    try {
      const res = await api.testTelegram(
        chatId,
        `🚨 [GOLDEN HOUR TEST ALERT] Automated Telegram alert for ${name || "User"}. System is active and ready!`
      );
      if (res && (res.delivered || res.result?.success)) {
        Alert.alert(
          "✅ Automated Telegram Alert Delivered!",
          `An automated emergency broadcast message was delivered to Telegram Chat ID ${chatId} (${cName || "Contact"}).\n\nCheck the Telegram app on their phone!`
        );
      } else {
        Alert.alert(
          "Telegram Delivery Notice",
          `Response: ${res?.result?.error || res?.error || "Unable to deliver to this chat ID."}\n\nTip: Ensure the contact opened @goldenhourplus_alert_bot in Telegram and tapped 'Start'.`
        );
      }
    } catch (err) {
      Alert.alert("Telegram Test Error", err.message || String(err));
    } finally {
      setTestingTelegram(null);
    }
  };

  // Auto-Detect Telegram Chat IDs from Bot Updates
  const handleDetectTelegram = async (targetContactId = null) => {
    setDetectingTelegram(true);
    try {
      const res = await api.getTelegramUpdates();
      if (res && res.success) {
        setBotInfo({
          username: res.bot_username,
          name: res.bot_name,
          link: res.bot_link,
        });
        const users = res.recent_users || [];
        setRecentTelegramUsers(users);

        if (users.length === 1) {
          const u = users[0];
          if (targetContactId) {
            setEditChatIdText(u.chat_id);
          } else {
            setTelegramChatId(u.chat_id);
          }
          Alert.alert(
            "✅ Telegram Chat ID Auto-Detected!",
            `Found recent user: ${u.first_name || ""} ${u.last_name || ""} (@${u.username || "user"})\nChat ID: ${u.chat_id}\n\nAuto-filled!`
          );
        } else if (users.length > 1) {
          Alert.alert(
            "🔍 Multiple Telegram Users Found",
            `Found ${users.length} contacts who interacted with the bot. Tap any user chip to select their Chat ID.`
          );
        } else {
          Alert.alert(
            "🤖 No Recent Bot Interactions Found",
            `Bot: @${res.bot_username || "goldenhourplus_alert_bot"}\n\nPlease have the contact open Telegram, search @${res.bot_username || "goldenhourplus_alert_bot"} and tap 'Start', then tap Auto-Detect again.`,
            [
              { text: "OK", style: "cancel" },
              {
                text: "📲 Open Bot in Telegram",
                onPress: () => handleOpenTelegramBot(res.bot_link),
              },
            ]
          );
        }
      } else {
        Alert.alert(
          "Telegram Bot Config Notice",
          `${res?.error || "Could not fetch updates."}\n\nEnsure TELEGRAM_BOT_TOKEN is configured in backend/.env`
        );
      }
    } catch (err) {
      Alert.alert("Auto-Detect Error", err.message || String(err));
    } finally {
      setDetectingTelegram(false);
    }
  };

  // Save existing contact Telegram Chat ID
  const handleSaveExistingTelegram = async (contactId) => {
    if (!editChatIdText.trim()) {
      Alert.alert("Empty Chat ID", "Please enter or auto-detect a Telegram Chat ID.");
      return;
    }
    setSavingEditId(true);
    try {
      await api.updateContact(contactId, { telegram_chat_id: editChatIdText.trim() });
      setEditingContactId(null);
      setEditChatIdText("");
      await loadContacts();
      Alert.alert("✅ Telegram Linked", "Emergency contact Telegram Chat ID saved successfully!");
    } catch (err) {
      Alert.alert("Error", err.message || String(err));
    } finally {
      setSavingEditId(false);
    }
  };

  // 1-Tap Open Telegram Bot
  const handleOpenTelegramBot = (customLink = null) => {
    const link = customLink || botInfo?.bot_link || "https://t.me/goldenhourplus_alert_bot";
    Linking.openURL(link);
  };

  // Primary Ordinary Phone Call Test via Exotel (with SIM fallback)
  const handleTestTwilioVoice = async (phoneNumber, cName) => {
    setTestingPhone(phoneNumber);
    try {
      const exStatus = await api.getExotelStatus();
      if (!exStatus?.configured) {
        Alert.alert(
          "Exotel Not Configured Yet",
          `Missing in backend .env: ${(exStatus?.missing_keys || []).join(", ")}.\n\nExotel is used for ordinary Indian mobile calls (leading-zero format 0XXXXXXXXXX). You can still call directly using your phone SIM below.`,
          [
            { text: "Cancel", style: "cancel" },
            { text: "📱 Call via SIM", onPress: () => handleDirectCall(phoneNumber) },
          ]
        );
        return;
      }
      const res = await api.testExotelCall(phoneNumber, `test_${Date.now()}`);
      if (res?.success) {
        Alert.alert(
          "✅ Exotel Accepted Call Request",
          `To: ${res.call?.to || phoneNumber} (${cName || "Contact"})\nStatus: ${res.call?.status || "queued"}\nCall SID: ${res.call?.call_sid || "N/A"}\n\nNote: On Exotel Trial accounts, calls only ring verified account numbers until KYC is approved.`
        );
      } else {
        throw new Error(res?.detail || res?.error || "Exotel call request failed.");
      }
    } catch (err) {
      Alert.alert(
        "Exotel Call Failed",
        `${err.message || String(err)}\n\nWould you like to place a regular SIM call directly?`,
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
    const text = encodeURIComponent(
      `🚨 [GOLDEN HOUR TEST ALERT] Hi ${cName || "Family"}, this is an emergency test notification from ${name || "User"}. System is active and ready.`
    );
    Linking.openURL(`sms:${cleanPhone}?body=${text}`);
  };

  // Direct WhatsApp message to contact
  const handleDirectWhatsApp = (phoneNumber) => {
    let cleanNumber = (phoneNumber || "").replace(/[^0-9]/g, "");
    if (cleanNumber.length === 10) cleanNumber = "91" + cleanNumber;
    const text = encodeURIComponent(
      `🚨 [GOLDEN HOUR EMERGENCY ALERT]\nPatient: ${name || "User"}\nEmergency Contact: Active\nLive tracking and response team ready.`
    );
    Linking.openURL(`https://wa.me/${cleanNumber}?text=${text}`);
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      {/* Header */}
      <View style={styles.headerRow}>
        <Text style={styles.mainTitle}>⚙️ Settings & Emergency Contacts</Text>
        <Text style={styles.mainSubtitle}>
          Configure your personal health profile, server connection, and alert dispatch network.
        </Text>
      </View>

      {/* Tabs */}
      <View style={styles.tabBar}>
        <TouchableOpacity
          style={[styles.tabButton, activeTab === "contacts" && styles.tabButtonActive]}
          onPress={() => setActiveTab("contacts")}
        >
          <Text style={[styles.tabButtonText, activeTab === "contacts" && styles.tabButtonTextActive]}>
            👥 Contacts & Bot ({contacts.length})
          </Text>
        </TouchableOpacity>

        <TouchableOpacity
          style={[styles.tabButton, activeTab === "profile" && styles.tabButtonActive]}
          onPress={() => setActiveTab("profile")}
        >
          <Text style={[styles.tabButtonText, activeTab === "profile" && styles.tabButtonTextActive]}>
            👤 Health Profile
          </Text>
        </TouchableOpacity>

        <TouchableOpacity
          style={[styles.tabButton, activeTab === "server" && styles.tabButtonActive]}
          onPress={() => setActiveTab("server")}
        >
          <Text style={[styles.tabButtonText, activeTab === "server" && styles.tabButtonTextActive]}>
            🌐 Server IP
          </Text>
        </TouchableOpacity>
      </View>

      {/* TAB 1: SERVER IP / DIAGNOSTICS */}
      {activeTab === "server" && (
        <View style={styles.sectionCard}>
          <Text style={styles.cardHeader}>🌐 Backend Server Connection</Text>
          <Text style={styles.cardSub}>
            Set the local network IP or cloud URL of the Golden Hour+ FastAPI backend.
          </Text>

          {serverStatus && (
            <View
              style={[
                styles.serverStatusPill,
                serverStatus === "connected"
                  ? styles.serverStatusPillConnected
                  : styles.serverStatusPillUnreachable,
              ]}
            >
              <Text style={styles.serverStatusPillText}>
                {serverStatus === "connected"
                  ? `🟢 Server Online & Connected (${serverUrl})`
                  : `🔴 Server Unreachable at ${serverUrl}`}
              </Text>
            </View>
          )}

          <Text style={styles.inputLabel}>FastAPI Server URL</Text>
          <TextInput
            style={styles.input}
            placeholder="e.g. http://192.168.1.50:8000"
            placeholderTextColor="#778092"
            value={serverUrl}
            onChangeText={setServerUrl}
            autoCapitalize="none"
            autoCorrect={false}
          />

          <View style={{ flexDirection: "row", gap: 10, marginTop: 4 }}>
            <TouchableOpacity
              style={styles.testServerPingBtn}
              onPress={() => checkServerHealth(serverUrl)}
              disabled={isTestingServer}
            >
              {isTestingServer ? (
                <ActivityIndicator size="small" color="#fff" />
              ) : (
                <Text style={styles.testServerPingBtnText}>⚡ Test Connection</Text>
              )}
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.saveServerCustomBtn}
              onPress={handleSaveCustomServer}
            >
              <Text style={styles.saveServerCustomBtnText}>💾 Save URL</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={[styles.saveServerCustomBtn, { backgroundColor: "#6366f1" }]}
              onPress={handleAutoDetectServer}
            >
              <Text style={styles.saveServerCustomBtnText}>🔄 Auto</Text>
            </TouchableOpacity>
          </View>

          <View style={styles.serverDiagnosticBox}>
            <Text style={styles.serverDiagnosticTitle}>🛠️ Troubleshooting Wi-Fi Connection:</Text>
            <Text style={styles.serverDiagnosticItem}>
              1. Make sure your phone and laptop/PC are connected to the SAME Wi-Fi network.
            </Text>
            <Text style={styles.serverDiagnosticItem}>
              2. Double-click <Text style={{ color: "#38bdf8" }}>start_all.bat</Text> on your PC to start the backend and IoT bridge.
            </Text>
            <Text style={styles.serverDiagnosticItem}>
              3. If your Wi-Fi changed, run <Text style={{ color: "#38bdf8" }}>start_expo.bat</Text> and tap <Text style={{ color: "#38bdf8" }}>🔄 Auto</Text> above.
            </Text>
          </View>
        </View>
      )}

      {/* TAB 3: USER HEALTH PROFILE */}
      {activeTab === "profile" && (
        <View style={styles.sectionCard}>
          <Text style={styles.cardHeader}>👤 Personal Health & Emergency Profile (#{userId})</Text>
          <Text style={styles.cardSub}>
            This information is spoken out loud to the ambulance paramedic and transmitted to the ER triage dashboard during an SOS dispatch.
          </Text>

          {!!profileLoadError && (
            <View style={[styles.serverStatusPill, styles.serverStatusPillUnreachable, { marginBottom: 12 }]}>
              <Text style={styles.serverStatusPillText}>⚠️ {profileLoadError}</Text>
            </View>
          )}

          {profileLoading ? (
            <ActivityIndicator color="#38bdf8" style={{ marginVertical: 20 }} />
          ) : (
            <>
              <Text style={styles.inputLabel}>Full Name</Text>
              <TextInput
                style={styles.input}
                placeholder="e.g. Smitha Srinivas"
                placeholderTextColor="#778092"
                value={name}
                onChangeText={setName}
              />

              <Text style={styles.inputLabel}>Age</Text>
              <TextInput
                style={styles.input}
                placeholder="e.g. 28"
                placeholderTextColor="#778092"
                value={age}
                onChangeText={setAge}
                keyboardType="numeric"
              />

              <Text style={styles.inputLabel}>Your Own Phone Number (Patient Phone)</Text>
              <TextInput
                style={styles.input}
                placeholder="e.g. +918711916729"
                placeholderTextColor="#778092"
                value={ownPhone}
                onChangeText={setOwnPhone}
                keyboardType="phone-pad"
              />

              <Text style={styles.inputLabel}>Known Medical Conditions</Text>
              <TextInput
                style={[styles.input, styles.multilineInput]}
                placeholder="e.g. Hypertension, Diabetes Type 2, Asthma"
                placeholderTextColor="#778092"
                value={conditions}
                onChangeText={setConditions}
                multiline
              />

              <Text style={styles.inputLabel}>Drug / Food Allergies</Text>
              <TextInput
                style={[styles.input, styles.multilineInput]}
                placeholder="e.g. Penicillin, Peanuts, Sulfa drugs"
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

              {/* Quick Switch / Register New Person */}
              <View style={{ marginTop: 18, paddingTop: 14, borderTopWidth: 1, borderTopColor: "#263043" }}>
                <Text style={styles.inputLabel}>👥 Switch Active Person or Register New Profile</Text>
                {allProfiles.length > 0 && (
                  <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8, marginBottom: 12 }}>
                    {allProfiles.slice(-8).reverse().map((p) => {
                      const isActive = p.id === userId;
                      return (
                        <TouchableOpacity
                          key={String(p.id)}
                          style={{
                            paddingVertical: 8,
                            paddingHorizontal: 12,
                            borderRadius: 10,
                            borderWidth: 1,
                            borderColor: isActive ? "#38bdf8" : "#334155",
                            backgroundColor: isActive ? "rgba(56, 189, 248, 0.2)" : "#161b26",
                          }}
                          onPress={() => {
                            if (onSwitchUser && p.id !== userId) {
                              onSwitchUser(p.id);
                            }
                          }}
                        >
                          <Text style={{ color: "#f8fafc", fontWeight: "700", fontSize: 12.5 }}>
                            {isActive ? "✓ " : ""}{p.name}
                          </Text>
                          <Text style={{ color: "#94a3b8", fontSize: 10.5 }}>
                            #{p.id} • Age {p.age}
                          </Text>
                        </TouchableOpacity>
                      );
                    })}
                  </ScrollView>
                )}
                {onResetProfile && (
                  <TouchableOpacity
                    style={{
                      backgroundColor: "#1e293b",
                      borderWidth: 1,
                      borderColor: "#475569",
                      borderRadius: 10,
                      paddingVertical: 11,
                      alignItems: "center",
                    }}
                    onPress={onResetProfile}
                  >
                    <Text style={{ color: "#38bdf8", fontWeight: "700", fontSize: 13 }}>
                      + Register / Add New Person Profile
                    </Text>
                  </TouchableOpacity>
                )}
              </View>
            </>
          )}
        </View>
      )}

      {/* TAB 2: EMERGENCY CONTACTS */}
      {activeTab === "contacts" && (
        <View>
          {/* Emergency Alert Ready Banner */}
          <View style={styles.alertReadyBanner}>
            <Text style={styles.alertReadyTitle}>⚡ 100% Free Automated Emergency Dispatch</Text>
            <Text style={styles.alertReadySubtitle}>
              When SOS is triggered, the backend automatically dispatches:{"\n"}
              • ✈️ <Text style={{ fontWeight: "700", color: "#38bdf8" }}>Official Telegram Bot (@goldenhourplus_alert_bot)</Text> instant automated alerts with live GPS map & ambulance contact{"\n"}
              • 📞 <Text style={{ fontWeight: "700", color: "#60a5fa" }}>Exotel Outbound Calling (1 → 2 → 3)</Text> ordinary Indian mobile calls with Press-1 acknowledgement{"\n"}
              • ✉️ <Text style={{ fontWeight: "700", color: "#818cf8" }}>Direct SIM & SMS</Text> cellular backup{"\n"}
              • 💬 <Text style={{ fontWeight: "700", color: "#34d399" }}>Direct WhatsApp</Text> 1-tap dispatch
            </Text>
          </View>

          {/* Contact List */}
          <View style={styles.sectionCard}>
            <Text style={styles.cardHeader}>📞 Registered Alert Contacts ({contacts.length})</Text>
            <Text style={styles.cardSub}>
              Alerts will be sent directly to these contacts (NOT to your own phone).
            </Text>

            {contacts.map((item, idx) => (
              <View key={String(item.id)} style={styles.contactRow}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.contactName}>
                    #{item.priority_order || idx + 1} • {item.name} {item.relationship ? `(${item.relationship})` : ""}
                  </Text>
                  <Text style={styles.contactPhone}>📞 {item.phone_number}</Text>
                  <Text style={{ color: item.is_app_registered ? "#34d399" : "#94a3b8", fontSize: 11.5, marginTop: 2 }}>
                    {item.is_app_registered
                      ? `📱 In-App Calling Linked (User #${item.app_user_id || "?"})${item.push_token ? " • Push Ready" : " • Polling Ready"}`
                      : "📱 In-App Calling: Link Caregiver App User ID for Agora call ringing"}
                  </Text>
                  
                  {item.telegram_chat_id ? (
                    <Text style={styles.badgeTGActive}>
                      ✈️ Official Telegram Bot: ACTIVE (Chat ID: {item.telegram_chat_id})
                    </Text>
                  ) : (
                    <Text style={styles.badgeTGNone}>
                      ✈️ Telegram Bot: Not connected
                    </Text>
                  )}

                  {/* Inline Telegram Linking Box if editing this contact */}
                  {editingContactId === item.id && (
                    <View style={styles.inlineEditBox}>
                      <Text style={styles.inlineEditTitle}>
                        🔗 Link Telegram Chat ID for {item.name}:
                      </Text>
                      <View style={{ flexDirection: "row", gap: 6, marginBottom: 8 }}>
                        <TouchableOpacity
                          style={styles.miniBtn}
                          onPress={() => handleOpenTelegramBot()}
                        >
                          <Text style={styles.miniBtnText}>📲 Open Bot</Text>
                        </TouchableOpacity>
                        <TouchableOpacity
                          style={[styles.miniBtn, { backgroundColor: "#0284c7" }]}
                          onPress={() => handleDetectTelegram(item.id)}
                        >
                          <Text style={styles.miniBtnText}>🔍 Auto-Detect</Text>
                        </TouchableOpacity>
                      </View>
                      <View style={{ flexDirection: "row", gap: 6 }}>
                        <TextInput
                          style={[styles.input, { flex: 1, marginBottom: 0, paddingVertical: 8 }]}
                          placeholder="Paste or enter Chat ID"
                          placeholderTextColor="#778092"
                          value={editChatIdText}
                          onChangeText={setEditChatIdText}
                          keyboardType="numeric"
                        />
                        <TouchableOpacity
                          style={styles.saveMiniBtn}
                          onPress={() => handleSaveExistingTelegram(item.id)}
                          disabled={savingEditId}
                        >
                          {savingEditId ? (
                            <ActivityIndicator size="small" color="#fff" />
                          ) : (
                            <Text style={styles.saveMiniBtnText}>💾 Save</Text>
                          )}
                        </TouchableOpacity>
                        <TouchableOpacity
                          style={styles.cancelMiniBtn}
                          onPress={() => setEditingContactId(null)}
                        >
                          <Text style={styles.cancelMiniBtnText}>✕</Text>
                        </TouchableOpacity>
                      </View>
                    </View>
                  )}

                  {/* Actions for this contact */}
                  <View style={styles.contactActionButtonsRow}>
                    {item.telegram_chat_id ? (
                      <>
                        <TouchableOpacity
                          style={styles.telegramBtn}
                          onPress={() => handleTestTelegram(item.telegram_chat_id, item.name)}
                          disabled={testingTelegram === item.telegram_chat_id}
                        >
                          {testingTelegram === item.telegram_chat_id ? (
                            <ActivityIndicator size="small" color="#fff" />
                          ) : (
                            <Text style={styles.telegramBtnText}>✈️ Test Telegram</Text>
                          )}
                        </TouchableOpacity>

                        <TouchableOpacity
                          style={styles.editTgBtn}
                          onPress={() => {
                            setEditingContactId(item.id);
                            setEditChatIdText(item.telegram_chat_id || "");
                          }}
                        >
                          <Text style={styles.editTgBtnText}>✏️ Edit ID</Text>
                        </TouchableOpacity>
                      </>
                    ) : (
                      <TouchableOpacity
                        style={styles.linkTgBtn}
                        onPress={() => {
                          setEditingContactId(item.id);
                          setEditChatIdText("");
                        }}
                      >
                        <Text style={styles.linkTgBtnText}>🔗 Link Telegram</Text>
                      </TouchableOpacity>
                    )}

                    <TouchableOpacity
                      style={styles.twilioCallBtn}
                      onPress={() => handleTestTwilioVoice(item.phone_number, item.name)}
                      disabled={testingPhone === item.phone_number}
                    >
                      {testingPhone === item.phone_number ? (
                        <ActivityIndicator size="small" color="#fff" />
                      ) : (
                        <Text style={styles.twilioCallBtnText}>📞 Exotel Test</Text>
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
              <Text style={styles.empty}>No emergency contacts added yet. Add your family or primary contact below.</Text>
            )}
          </View>

          {/* Add Contact Card */}
          <View style={styles.sectionCard}>
            <Text style={styles.cardHeader}>+ Add New Emergency Contact</Text>
            <Text style={styles.cardSub}>
              Enter your family member or caregiver's details below (must be a different phone number from yours).
            </Text>

            <Text style={styles.inputLabel}>Contact Name</Text>
            <TextInput
              style={styles.input}
              placeholder="e.g. Karna (Brother), Mom, Doctor"
              placeholderTextColor="#778092"
              value={contactName}
              onChangeText={setContactName}
            />

            <Text style={styles.inputLabel}>Emergency Contact Phone Number</Text>
            <TextInput
              style={styles.input}
              placeholder="e.g. +919353905332 or 9353905332"
              placeholderTextColor="#778092"
              value={contactPhone}
              onChangeText={setContactPhone}
              keyboardType="phone-pad"
            />

            <Text style={styles.inputLabel}>Relationship (Optional)</Text>
            <TextInput
              style={styles.input}
              placeholder="e.g. Brother, Spouse, Mother, Doctor, Friend"
              placeholderTextColor="#778092"
              value={relationship}
              onChangeText={setRelationship}
            />

            <View style={{ flexDirection: "row", gap: 10 }}>
              <View style={{ flex: 1 }}>
                <Text style={styles.inputLabel}>Call Priority (1, 2, 3...)</Text>
                <TextInput
                  style={styles.input}
                  placeholder={String(contacts.length + 1)}
                  placeholderTextColor="#778092"
                  value={priorityOrder}
                  onChangeText={setPriorityOrder}
                  keyboardType="numeric"
                />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.inputLabel}>Caregiver App User ID</Text>
                <TextInput
                  style={styles.input}
                  placeholder="Optional (e.g. 19)"
                  placeholderTextColor="#778092"
                  value={appUserId}
                  onChangeText={setAppUserId}
                  keyboardType="numeric"
                />
              </View>
            </View>

            {/* Telegram Bot Automated Alerts Setup Box (Primary Free Channel) */}
            <View style={styles.telegramGuideBox}>
              <Text style={styles.telegramGuideTitle}>
                ✈️ Official Telegram Bot Direct Alerts (100% Free & Automated)
              </Text>
              <Text style={styles.telegramGuideText}>
                Zero human intervention. Instant automated emergency message with GPS, driver phone & hospital sent to Telegram app when SOS triggers.{"\n"}
                1. Contact opens Telegram & taps <Text style={{ fontWeight: "700", color: "#38bdf8" }}>Start</Text> on <Text style={{ fontWeight: "700", color: "#38bdf8" }}>@goldenhourplus_alert_bot</Text>.{"\n"}
                2. Tap <Text style={{ fontWeight: "700", color: "#38bdf8" }}>Auto-Detect</Text> below or enter their Chat ID directly.
              </Text>

              <View style={{ flexDirection: "row", gap: 8, marginBottom: 10 }}>
                <TouchableOpacity
                  style={styles.telegramOpenBtn}
                  onPress={() => handleOpenTelegramBot()}
                >
                  <Text style={styles.telegramOpenBtnText}>
                    🤖 1-Tap Open Bot in Telegram
                  </Text>
                </TouchableOpacity>

                <TouchableOpacity
                  style={styles.detectChatIdBtn}
                  onPress={() => handleDetectTelegram()}
                  disabled={detectingTelegram}
                >
                  {detectingTelegram ? (
                    <ActivityIndicator size="small" color="#fff" />
                  ) : (
                    <Text style={styles.detectChatIdBtnText}>
                      🔍 Auto-Detect Chat ID
                    </Text>
                  )}
                </TouchableOpacity>
              </View>

              {/* Quick Select Chips if users found */}
              {recentTelegramUsers.length > 0 && (
                <View style={styles.detectedUsersContainer}>
                  <Text style={styles.detectedUsersLabel}>Select detected user:</Text>
                  <View style={styles.chipsRow}>
                    {recentTelegramUsers.map((u, idx) => (
                      <TouchableOpacity
                        key={idx}
                        style={[
                          styles.userChip,
                          telegramChatId === u.chat_id && styles.userChipSelected,
                        ]}
                        onPress={() => setTelegramChatId(u.chat_id)}
                      >
                        <Text style={styles.userChipText}>
                          👤 {u.first_name || "User"} ({u.chat_id})
                        </Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                </View>
              )}

              <Text style={[styles.inputLabel, { marginTop: 4 }]}>Telegram Chat ID (e.g. 123456789)</Text>
              <View style={{ flexDirection: "row", gap: 8 }}>
                <TextInput
                  style={[styles.input, { flex: 1, marginBottom: 0 }]}
                  placeholder="e.g. 9353905332 (tap Auto-Detect above)"
                  placeholderTextColor="#778092"
                  value={telegramChatId}
                  onChangeText={setTelegramChatId}
                  keyboardType="numeric"
                />
                <TouchableOpacity
                  style={styles.testTgInputBtn}
                  onPress={() => handleTestTelegram(telegramChatId, contactName || "New Contact")}
                  disabled={!telegramChatId.trim() || testingTelegram === telegramChatId}
                >
                  {testingTelegram === telegramChatId ? (
                    <ActivityIndicator size="small" color="#fff" />
                  ) : (
                    <Text style={styles.testTgInputBtnText}>⚡ Test</Text>
                  )}
                </TouchableOpacity>
              </View>
            </View>

            <TouchableOpacity
              style={styles.addContactButton}
              onPress={handleAddContact}
              disabled={contactLoading}
            >
              {contactLoading ? (
                <ActivityIndicator color="#fff" />
              ) : (
                <Text style={styles.buttonText}>+ Save Emergency Contact</Text>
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
  tabButtonText: {
    color: "#8892a0",
    fontSize: 12,
    fontWeight: "700",
  },
  tabButtonTextActive: {
    color: "#fff",
  },

  /* Alert Ready Banner */
  alertReadyBanner: {
    backgroundColor: "rgba(14, 165, 233, 0.12)",
    borderWidth: 1,
    borderColor: "rgba(14, 165, 233, 0.35)",
    padding: 14,
    borderRadius: 12,
    marginBottom: 16,
  },
  alertReadyTitle: {
    color: "#38bdf8",
    fontSize: 14,
    fontWeight: "800",
    marginBottom: 4,
  },
  alertReadySubtitle: {
    color: "#94a3b8",
    fontSize: 12,
    lineHeight: 18,
  },

  /* Section Card */
  sectionCard: {
    backgroundColor: "#161b26",
    borderRadius: 14,
    padding: 18,
    marginBottom: 20,
    borderWidth: 1,
    borderColor: "#263043",
  },
  cardHeader: {
    fontSize: 16,
    fontWeight: "800",
    color: "#fff",
    marginBottom: 4,
  },
  cardSub: {
    fontSize: 12,
    color: "#8892a0",
    marginBottom: 14,
  },

  /* Form Elements */
  inputLabel: {
    color: "#cbd5e1",
    fontSize: 12,
    fontWeight: "700",
    marginBottom: 6,
    marginTop: 10,
  },
  input: {
    backgroundColor: "#0d1117",
    color: "#fff",
    paddingHorizontal: 14,
    paddingVertical: 12,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#2b3445",
    fontSize: 14,
    marginBottom: 8,
  },
  multilineInput: {
    minHeight: 64,
    textAlignVertical: "top",
  },

  /* Contacts List */
  contactRow: {
    backgroundColor: "#0d1117",
    padding: 14,
    borderRadius: 10,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: "#263043",
  },
  contactName: {
    color: "#fff",
    fontSize: 15,
    fontWeight: "700",
  },
  contactPhone: {
    color: "#94a3b8",
    fontSize: 13,
    marginTop: 2,
    marginBottom: 6,
  },
  badgeTGActive: {
    color: "#38bdf8",
    fontSize: 11,
    fontWeight: "700",
    backgroundColor: "rgba(56, 189, 248, 0.12)",
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6,
    alignSelf: "flex-start",
    borderWidth: 1,
    borderColor: "rgba(56, 189, 248, 0.3)",
    marginBottom: 4,
  },
  badgeTGNone: {
    color: "#94a3b8",
    fontSize: 11,
    fontStyle: "italic",
    marginBottom: 4,
  },

  /* Inline Edit Box */
  inlineEditBox: {
    backgroundColor: "#161f30",
    padding: 10,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#38bdf8",
    marginVertical: 8,
  },
  inlineEditTitle: {
    color: "#38bdf8",
    fontSize: 12,
    fontWeight: "700",
    marginBottom: 6,
  },
  miniBtn: {
    backgroundColor: "#334155",
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 6,
  },
  miniBtnText: {
    color: "#fff",
    fontSize: 11,
    fontWeight: "700",
  },
  saveMiniBtn: {
    backgroundColor: "#10b981",
    paddingHorizontal: 12,
    borderRadius: 8,
    justifyContent: "center",
    alignItems: "center",
  },
  saveMiniBtnText: {
    color: "#fff",
    fontWeight: "700",
    fontSize: 12,
  },
  cancelMiniBtn: {
    backgroundColor: "#334155",
    paddingHorizontal: 10,
    borderRadius: 8,
    justifyContent: "center",
    alignItems: "center",
  },
  cancelMiniBtnText: {
    color: "#cbd5e1",
    fontWeight: "700",
    fontSize: 13,
  },

  /* Telegram Guide Box */
  telegramGuideBox: {
    backgroundColor: "rgba(14, 165, 233, 0.08)",
    borderWidth: 1,
    borderColor: "rgba(14, 165, 233, 0.3)",
    padding: 14,
    borderRadius: 10,
    marginVertical: 12,
  },
  telegramGuideTitle: {
    color: "#38bdf8",
    fontSize: 13,
    fontWeight: "800",
    marginBottom: 6,
  },
  telegramGuideText: {
    color: "#cbd5e1",
    fontSize: 11,
    lineHeight: 17,
    marginBottom: 10,
  },
  telegramOpenBtn: {
    flex: 1,
    backgroundColor: "#0284c7",
    paddingVertical: 9,
    paddingHorizontal: 10,
    borderRadius: 8,
    alignItems: "center",
  },
  telegramOpenBtnText: {
    color: "#fff",
    fontSize: 12,
    fontWeight: "700",
  },
  detectChatIdBtn: {
    flex: 1,
    backgroundColor: "#059669",
    paddingVertical: 9,
    paddingHorizontal: 10,
    borderRadius: 8,
    alignItems: "center",
  },
  detectChatIdBtnText: {
    color: "#fff",
    fontSize: 12,
    fontWeight: "700",
  },
  detectedUsersContainer: {
    backgroundColor: "#0d1117",
    padding: 8,
    borderRadius: 8,
    marginBottom: 8,
  },
  detectedUsersLabel: {
    color: "#94a3b8",
    fontSize: 11,
    fontWeight: "700",
    marginBottom: 4,
  },
  chipsRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
  },
  userChip: {
    backgroundColor: "#1e293b",
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: "#334155",
  },
  userChipSelected: {
    borderColor: "#38bdf8",
    backgroundColor: "rgba(56, 189, 248, 0.2)",
  },
  userChipText: {
    color: "#38bdf8",
    fontSize: 11,
    fontWeight: "600",
  },
  testTgInputBtn: {
    backgroundColor: "#0284c7",
    paddingHorizontal: 14,
    borderRadius: 8,
    justifyContent: "center",
    alignItems: "center",
  },
  testTgInputBtnText: {
    color: "#fff",
    fontSize: 12,
    fontWeight: "700",
  },

  /* Contact Action Buttons */
  contactActionButtonsRow: {
    flexDirection: "row",
    alignItems: "center",
    marginTop: 10,
    gap: 6,
    flexWrap: "wrap",
  },
  telegramBtn: {
    backgroundColor: "#0284c7",
    paddingVertical: 7,
    paddingHorizontal: 10,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  telegramBtnText: {
    color: "#ffffff",
    fontSize: 12,
    fontWeight: "700",
  },
  editTgBtn: {
    backgroundColor: "#334155",
    paddingVertical: 7,
    paddingHorizontal: 8,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  editTgBtnText: {
    color: "#38bdf8",
    fontSize: 11,
    fontWeight: "700",
  },
  linkTgBtn: {
    backgroundColor: "rgba(56, 189, 248, 0.2)",
    borderWidth: 1,
    borderColor: "#38bdf8",
    paddingVertical: 7,
    paddingHorizontal: 10,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  linkTgBtnText: {
    color: "#38bdf8",
    fontSize: 11,
    fontWeight: "700",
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
    backgroundColor: "#4f46e5",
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

  /* Server Diagnostics Styles */
  serverStatusPill: {
    padding: 10,
    borderRadius: 8,
    marginBottom: 14,
    borderWidth: 1,
    alignItems: "center",
  },
  serverStatusPillConnected: {
    backgroundColor: "rgba(34, 197, 94, 0.15)",
    borderColor: "rgba(34, 197, 94, 0.4)",
  },
  serverStatusPillUnreachable: {
    backgroundColor: "rgba(239, 68, 68, 0.15)",
    borderColor: "rgba(239, 68, 68, 0.4)",
  },
  serverStatusPillText: {
    color: "#fff",
    fontWeight: "700",
    fontSize: 13,
  },
  testServerPingBtn: {
    flex: 1,
    backgroundColor: "#059669",
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
  },
  testServerPingBtnText: {
    color: "#fff",
    fontWeight: "700",
    fontSize: 12,
  },
  saveServerCustomBtn: {
    flex: 1,
    backgroundColor: "#2563eb",
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
  },
  saveServerCustomBtnText: {
    color: "#fff",
    fontWeight: "700",
    fontSize: 12,
  },
  serverDiagnosticBox: {
    backgroundColor: "#0d1117",
    padding: 12,
    borderRadius: 8,
    marginTop: 14,
    borderWidth: 1,
    borderColor: "#21262d",
  },
  serverDiagnosticTitle: {
    color: "#f59e0b",
    fontWeight: "700",
    fontSize: 12,
    marginBottom: 6,
  },
  serverDiagnosticItem: {
    color: "#8b949e",
    fontSize: 11,
    lineHeight: 16,
    marginBottom: 6,
  },
});
