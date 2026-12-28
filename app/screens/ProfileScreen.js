import React, { useState, useEffect } from "react";
import {
  View,
  Text,
  TextInput,
  TouchableOpacity,
  StyleSheet,
  Alert,
  ScrollView,
  ActivityIndicator,
} from "react-native";
import { api, getApiBase, setCustomApiBase, resetToAutoApiBase, isNetworkError } from "../api";
import { offlineStorage } from "../offline/offlineStorage";
import { useLanguage } from "../i18n/LanguageContext";

export default function ProfileScreen({ onProfileCreated, onOpenLangModal }) {
  const { language, setLanguage, languagesList, t } = useLanguage();

  const [name, setName] = useState("");
  const [age, setAge] = useState("");
  const [phone, setPhone] = useState("");
  const [conditions, setConditions] = useState("");
  const [allergies, setAllergies] = useState("");
  const [loading, setLoading] = useState(false);
  const [existingProfiles, setExistingProfiles] = useState([]);

  // Server connection status & config
  const [serverUrl, setServerUrl] = useState(getApiBase());
  const [isTestingServer, setIsTestingServer] = useState(false);
  const [serverStatus, setServerStatus] = useState(null); // 'connected' | 'unreachable' | null
  const [showServerConfig, setShowServerConfig] = useState(false);

  useEffect(() => {
    checkServerHealth();
  }, []);

  const loadExistingProfiles = async () => {
    try {
      const list = await api.listProfiles();
      if (Array.isArray(list)) {
        setExistingProfiles(list);
      }
    } catch (e) {
      // Ignore quietly if unreachable
    }
  };

  const checkServerHealth = async (urlToCheck = null) => {
    setIsTestingServer(true);
    const target = urlToCheck || getApiBase();
    const isUp = await api.pingServer(target);
    setServerUrl(getApiBase());
    setServerStatus(isUp ? "connected" : "unreachable");
    if (isUp) {
      loadExistingProfiles();
    }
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
    Alert.alert(t("success"), `App backend URL set to: ${updated}`);
  };

  const handleSubmit = async () => {
    if (!name.trim() || !age.trim()) {
      Alert.alert(t("missingInfo"), t("nameAgeRequired"));
      return;
    }
    const parsedAge = parseInt(age.trim(), 10);
    if (isNaN(parsedAge) || parsedAge < 1 || parsedAge > 130) {
      Alert.alert("Invalid Age", "Please enter a valid age between 1 and 130.");
      return;
    }
    setLoading(true);
    try {
      const profile = await api.createProfile({
        name: name.trim(),
        age: parsedAge,
        phone_number: phone.trim(),
        known_conditions: conditions.trim(),
        allergies: allergies.trim(),
        emergency_contacts: "",
      });
      if (!profile || !profile.id) {
        throw new Error(profile?.detail || profile?.error || "Server did not return a saved profile.");
      }
      setServerStatus("connected");
      await offlineStorage.cacheProfile(profile);
      onProfileCreated(profile.id);
    } catch (err) {
      if (isNetworkError(err)) {
        setServerStatus("unreachable");
        Alert.alert(
          t("serverUnreachable"),
          `Could not connect to ${getApiBase()}.\n\nFix Steps:\n1. Ensure your phone and PC are on the SAME Wi-Fi network.\n2. Run start_all.bat on your PC.\n3. Tap '⚙️ Config Server IP' below to verify or auto-detect your PC's IP.`,
          [
            { text: t("close") },
            {
              text: "⚙️ Config Server IP",
              onPress: () => setShowServerConfig(true),
            },
          ]
        );
      } else {
        Alert.alert("Profile Save Error", err.message || "Could not create profile. Please check your details.");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container} showsVerticalScrollIndicator={false}>
      {/* Title & Subtitle */}
      <Text style={styles.title}>{t("loginTitle")}</Text>
      <Text style={styles.subtitle}>{t("loginSubtitle")}</Text>

      {/* Prominent Language Selection Section */}
      <View style={styles.langSectionCard}>
        <View style={styles.langSectionHeader}>
          <Text style={styles.langSectionTitle}>🌐 {t("choosePreferredLanguage")}</Text>
          <Text style={styles.langKarnatakaBadge}>ಕರ್ನಾಟಕ & ಭಾರತದ ಭಾಷೆಗಳು</Text>
        </View>

        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.langChipsContainer}
        >
          {languagesList.map((item) => {
            const isSelected = item.code === language;
            return (
              <TouchableOpacity
                key={item.code}
                style={[
                  styles.langChip,
                  isSelected && styles.langChipSelected,
                ]}
                onPress={() => setLanguage(item.code)}
                activeOpacity={0.7}
              >
                <Text style={styles.langChipFlag}>{item.flag}</Text>
                <View style={{ alignItems: "center" }}>
                  <Text
                    style={[
                      styles.langChipNative,
                      isSelected && styles.langChipNativeSelected,
                    ]}
                  >
                    {item.name}
                  </Text>
                  <Text
                    style={[
                      styles.langChipEng,
                      isSelected && styles.langChipEngSelected,
                    ]}
                  >
                    {item.englishName}
                  </Text>
                </View>
                {isSelected && (
                  <View style={styles.chipCheckmark}>
                    <Text style={styles.chipCheckmarkText}>✓</Text>
                  </View>
                )}
              </TouchableOpacity>
            );
          })}
        </ScrollView>
      </View>

      {/* Live Server Connection Status Pill */}
      <TouchableOpacity
        style={[
          styles.serverStatusCard,
          serverStatus === "connected"
            ? styles.statusCardConnected
            : serverStatus === "unreachable"
              ? styles.statusCardUnreachable
              : styles.statusCardChecking,
        ]}
        onPress={() => setShowServerConfig(!showServerConfig)}
        activeOpacity={0.8}
      >
        <View style={styles.statusRow}>
          <Text style={styles.statusDot}>
            {serverStatus === "connected"
              ? "🟢"
              : serverStatus === "unreachable"
                ? "🔴"
                : "🟡"}
          </Text>
          <View style={{ flex: 1, marginLeft: 8 }}>
            <Text style={styles.serverStatusTitle}>
              {serverStatus === "connected"
                ? t("serverConnected")
                : serverStatus === "unreachable"
                  ? t("serverUnreachable")
                  : t("checkingServer")}
            </Text>
            <Text style={styles.serverStatusSub} numberOfLines={1}>
              {getApiBase()}
            </Text>
          </View>
          <Text style={styles.serverStatusAction}>
            {showServerConfig ? "▲ Hide" : "⚙️ Config"}
          </Text>
        </View>
      </TouchableOpacity>

      {/* Expandable Server Config Box */}
      {showServerConfig && (
        <View style={styles.configBox}>
          <Text style={styles.configLabel}>PC / Server Backend URL or IP:</Text>
          <TextInput
            style={styles.configInput}
            value={serverUrl}
            onChangeText={setServerUrl}
            placeholder="http://192.168.1.50:8000"
            placeholderTextColor="#666"
            autoCapitalize="none"
            autoCorrect={false}
          />
          <View style={styles.configActionsRow}>
            <TouchableOpacity
              style={styles.testPingBtn}
              onPress={() => checkServerHealth(serverUrl)}
              disabled={isTestingServer}
            >
              {isTestingServer ? (
                <ActivityIndicator size="small" color="#fff" />
              ) : (
                <Text style={styles.testPingBtnText}>⚡ Test Ping</Text>
              )}
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.saveServerBtn}
              onPress={handleSaveCustomServer}
            >
              <Text style={styles.saveServerBtnText}>💾 Save Server</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.autoDetectBtn}
              onPress={handleAutoDetectServer}
            >
              <Text style={styles.saveServerBtnText}>🔄 Auto</Text>
            </TouchableOpacity>
          </View>
          <Text style={styles.configHelpText}>
            💡 Tip: Both phone & computer must be on the same Wi-Fi. If your PC IP changes, tap Auto or update it here.
          </Text>
        </View>
      )}

      {/* Existing Profiles Quick Switch */}
      {existingProfiles.length > 0 && (
        <View style={styles.existingProfilesCard}>
          <Text style={styles.existingProfilesTitle}>👥 Continue as Existing Profile:</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
            {existingProfiles.slice(-6).reverse().map((p) => (
              <TouchableOpacity
                key={String(p.id)}
                style={styles.existingChip}
                onPress={async () => {
                  await offlineStorage.cacheProfile(p);
                  onProfileCreated(p.id);
                }}
              >
                <Text style={styles.existingChipName}>{p.name}</Text>
                <Text style={styles.existingChipMeta}>#{p.id} • Age {p.age}</Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
        </View>
      )}

      {/* Input Fields */}
      <View style={styles.formContainer}>
        <Text style={styles.fieldLabel}>{t("fullName")} *</Text>
        <TextInput
          style={styles.input}
          placeholder={t("namePlaceholder")}
          placeholderTextColor="#64748b"
          value={name}
          onChangeText={setName}
        />

        <Text style={styles.fieldLabel}>{t("age")} *</Text>
        <TextInput
          style={styles.input}
          placeholder={t("agePlaceholder")}
          placeholderTextColor="#64748b"
          value={age}
          onChangeText={setAge}
          keyboardType="numeric"
        />

        <Text style={styles.fieldLabel}>{t("phone")}</Text>
        <TextInput
          style={styles.input}
          placeholder={t("phonePlaceholder")}
          placeholderTextColor="#64748b"
          value={phone}
          onChangeText={setPhone}
          keyboardType="phone-pad"
        />

        <Text style={styles.fieldLabel}>{t("conditions")}</Text>
        <TextInput
          style={styles.input}
          placeholder={t("conditionsPlaceholder")}
          placeholderTextColor="#64748b"
          value={conditions}
          onChangeText={setConditions}
        />

        <Text style={styles.fieldLabel}>{t("allergies")}</Text>
        <TextInput
          style={styles.input}
          placeholder={t("allergiesPlaceholder")}
          placeholderTextColor="#64748b"
          value={allergies}
          onChangeText={setAllergies}
        />
      </View>

      <TouchableOpacity
        style={styles.button}
        onPress={handleSubmit}
        disabled={loading}
        activeOpacity={0.8}
      >
        {loading ? (
          <ActivityIndicator color="#fff" />
        ) : (
          <Text style={styles.buttonText}>{t("createProfileBtn")}</Text>
        )}
      </TouchableOpacity>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: {
    padding: 20,
    paddingBottom: 40,
    backgroundColor: "#0f1115",
  },
  title: {
    fontSize: 26,
    fontWeight: "900",
    color: "#fff",
    textAlign: "center",
    letterSpacing: 0.5,
  },
  subtitle: {
    fontSize: 14,
    color: "#94a3b8",
    textAlign: "center",
    marginBottom: 16,
    marginTop: 4,
  },

  /* Language Selector Section */
  langSectionCard: {
    backgroundColor: "#161c2b",
    borderRadius: 16,
    padding: 14,
    marginBottom: 16,
    borderWidth: 1.5,
    borderColor: "#253047",
  },
  langSectionHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 12,
  },
  langSectionTitle: {
    color: "#f8fafc",
    fontSize: 13.5,
    fontWeight: "800",
  },
  langKarnatakaBadge: {
    color: "#f59e0b",
    fontSize: 11,
    fontWeight: "700",
  },
  langChipsContainer: {
    flexDirection: "row",
    gap: 8,
    paddingVertical: 2,
  },
  langChip: {
    backgroundColor: "#1f283d",
    paddingVertical: 8,
    paddingHorizontal: 12,
    borderRadius: 12,
    borderWidth: 1.5,
    borderColor: "#2e3c59",
    alignItems: "center",
    minWidth: 86,
    position: "relative",
  },
  langChipSelected: {
    backgroundColor: "rgba(230, 57, 70, 0.2)",
    borderColor: "#e63946",
  },
  langChipFlag: {
    fontSize: 16,
    marginBottom: 2,
  },
  langChipNative: {
    color: "#cbd5e1",
    fontSize: 13,
    fontWeight: "800",
  },
  langChipNativeSelected: {
    color: "#ff6b78",
  },
  langChipEng: {
    color: "#64748b",
    fontSize: 10,
    fontWeight: "600",
  },
  langChipEngSelected: {
    color: "#fda4af",
  },
  chipCheckmark: {
    position: "absolute",
    top: 3,
    right: 4,
    width: 14,
    height: 14,
    borderRadius: 7,
    backgroundColor: "#e63946",
    alignItems: "center",
    justifyContent: "center",
  },
  chipCheckmarkText: {
    color: "#fff",
    fontSize: 9,
    fontWeight: "900",
  },

  /* Server Status Card */
  serverStatusCard: {
    borderRadius: 12,
    padding: 12,
    marginBottom: 16,
    borderWidth: 1,
  },
  statusCardConnected: {
    backgroundColor: "rgba(34, 197, 94, 0.12)",
    borderColor: "rgba(34, 197, 94, 0.35)",
  },
  statusCardUnreachable: {
    backgroundColor: "rgba(239, 68, 68, 0.15)",
    borderColor: "rgba(239, 68, 68, 0.4)",
  },
  statusCardChecking: {
    backgroundColor: "rgba(245, 158, 11, 0.12)",
    borderColor: "rgba(245, 158, 11, 0.35)",
  },
  statusRow: {
    flexDirection: "row",
    alignItems: "center",
  },
  statusDot: {
    fontSize: 16,
  },
  serverStatusTitle: {
    color: "#fff",
    fontWeight: "700",
    fontSize: 13,
  },
  serverStatusSub: {
    color: "#94a3b8",
    fontSize: 11,
    marginTop: 1,
  },
  serverStatusAction: {
    color: "#38bdf8",
    fontSize: 12,
    fontWeight: "700",
  },

  /* Config Box */
  configBox: {
    backgroundColor: "#161b22",
    borderRadius: 12,
    padding: 14,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: "#30363d",
  },
  configLabel: {
    color: "#c9d1d9",
    fontSize: 12,
    fontWeight: "600",
    marginBottom: 6,
  },
  configInput: {
    backgroundColor: "#0d1117",
    color: "#fff",
    borderRadius: 8,
    padding: 10,
    fontSize: 13,
    borderWidth: 1,
    borderColor: "#30363d",
    marginBottom: 10,
  },
  configActionsRow: {
    flexDirection: "row",
    gap: 10,
  },
  testPingBtn: {
    flex: 1,
    backgroundColor: "#238636",
    borderRadius: 8,
    paddingVertical: 9,
    alignItems: "center",
  },
  testPingBtnText: {
    color: "#fff",
    fontSize: 12,
    fontWeight: "700",
  },
  saveServerBtn: {
    flex: 1,
    backgroundColor: "#1f6feb",
    borderRadius: 8,
    paddingVertical: 9,
    alignItems: "center",
  },
  saveServerBtnText: {
    color: "#fff",
    fontSize: 12,
    fontWeight: "700",
  },
  autoDetectBtn: {
    backgroundColor: "#6366f1",
    borderRadius: 8,
    paddingVertical: 9,
    paddingHorizontal: 12,
    alignItems: "center",
  },
  existingProfilesCard: {
    backgroundColor: "#161c2b",
    borderRadius: 12,
    padding: 12,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: "#253047",
  },
  existingProfilesTitle: {
    color: "#cbd5e1",
    fontSize: 12.5,
    fontWeight: "700",
    marginBottom: 8,
  },
  existingChip: {
    backgroundColor: "#1f283d",
    borderRadius: 10,
    paddingVertical: 8,
    paddingHorizontal: 12,
    borderWidth: 1,
    borderColor: "#334155",
  },
  existingChipName: {
    color: "#f8fafc",
    fontSize: 13,
    fontWeight: "800",
  },
  existingChipMeta: {
    color: "#94a3b8",
    fontSize: 11,
    marginTop: 2,
  },
  configHelpText: {
    color: "#8b949e",
    fontSize: 11,
    marginTop: 8,
    lineHeight: 15,
  },

  /* Form Container & Inputs */
  formContainer: {
    marginBottom: 12,
  },
  fieldLabel: {
    color: "#cbd5e1",
    fontSize: 13,
    fontWeight: "700",
    marginBottom: 6,
    marginLeft: 2,
  },
  input: {
    backgroundColor: "#161b26",
    color: "#fff",
    borderRadius: 10,
    padding: 13,
    marginBottom: 14,
    fontSize: 14.5,
    borderWidth: 1,
    borderColor: "#262f42",
  },
  button: {
    backgroundColor: "#e63946",
    borderRadius: 12,
    padding: 16,
    alignItems: "center",
    marginTop: 6,
    elevation: 4,
    shadowColor: "#e63946",
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 6,
  },
  buttonText: {
    color: "#fff",
    fontWeight: "800",
    fontSize: 16,
    letterSpacing: 0.5,
  },
});
