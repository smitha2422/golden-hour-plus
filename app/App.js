import React, { useState, useEffect } from "react";
import {
  StyleSheet,
  ActivityIndicator,
  View,
  Text,
  TouchableOpacity,
  StatusBar,
  Platform,
} from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { LanguageProvider, useLanguage } from "./i18n/LanguageContext";
import LanguagePickerModal from "./components/LanguagePickerModal";

import ProfileScreen from "./screens/ProfileScreen";
import SymptomScreen from "./screens/SymptomScreen";
import EmergencyScreen from "./screens/EmergencyScreen";
import ContactsScreen from "./screens/contactsScreen";
import TelehealthScreen from "./screens/TelehealthScreen";
import HealthRecordsScreen from "./screens/HealthRecordsScreen";
import CarePlanScreen from "./screens/CarePlanScreen";
import PulseMonitorScreen from "./screens/PulseMonitorScreen";
import IncomingCallScreen from "./screens/IncomingCallScreen";
import ActiveCallScreen from "./screens/ActiveCallScreen";
import { api } from "./api";
import {
  registerDeviceForEmergencyCalls,
  subscribeToIncomingCallNotifications,
} from "./services/notificationService";

function AppContent() {
  const [loading, setLoading] = useState(true);
  const [screen, setScreen] = useState("profile");
  const [userId, setUserId] = useState(null);
  const [emergencyPayload, setEmergencyPayload] = useState(null);
  const [telehealthSymptom, setTelehealthSymptom] = useState("");
  const [showLanguagePicker, setShowLanguagePicker] = useState(false);
  const [incomingCall, setIncomingCall] = useState(null);
  const [activeCall, setActiveCall] = useState(null);

  const { t, currentLanguageInfo } = useLanguage();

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

  // Register push token & listen/poll for incoming sequential emergency calls
  useEffect(() => {
    if (!userId) return;
    registerDeviceForEmergencyCalls(userId).catch(() => {});

    const unsubscribe = subscribeToIncomingCallNotifications(async (data) => {
      if (activeCall) return;
      try {
        const latest = await api.getCallSession(data.session_id);
        if (latest && latest.status === "ringing") {
          setIncomingCall(latest);
        }
      } catch (e) {
        setIncomingCall(data);
      }
    });

    const poll = setInterval(async () => {
      if (activeCall || incomingCall) return;
      try {
        const res = await api.getIncomingCalls(userId);
        const list = res?.incoming || [];
        if (list.length > 0 && list[0].patient_id !== userId) {
          setIncomingCall(list[0]);
        }
      } catch (e) {}
    }, 4500);

    return () => {
      unsubscribe();
      clearInterval(poll);
    };
  }, [userId, Boolean(activeCall), Boolean(incomingCall)]);

  const handleProfileCreated = async (id) => {
    setUserId(id);
    await AsyncStorage.setItem("saved_user_id", id.toString());
    setScreen("contacts");
  };

  const handleSwitchUser = async (id) => {
    setUserId(id);
    await AsyncStorage.setItem("saved_user_id", id.toString());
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
      <View style={[styles.loadingContainer, { justifyContent: "center", alignItems: "center" }]}>
        <StatusBar barStyle="light-content" backgroundColor="#0f1115" />
        <ActivityIndicator size="large" color="#e63946" />
      </View>
    );
  }

  if (activeCall) {
    return (
      <SafeAreaView style={styles.container} edges={["top", "left", "right"]}>
        <StatusBar barStyle="light-content" backgroundColor="#090b10" />
        <ActiveCallScreen
          session={activeCall.session}
          agora={activeCall.agora}
          userId={userId}
          role={activeCall.role || "patient"}
          initialMode={activeCall.initialMode || "audio"}
          onClose={() => setActiveCall(null)}
        />
      </SafeAreaView>
    );
  }

  if (incomingCall) {
    return (
      <SafeAreaView style={styles.container} edges={["top", "left", "right"]}>
        <StatusBar barStyle="light-content" backgroundColor="#090b10" />
        <IncomingCallScreen
          callData={incomingCall}
          userId={userId}
          onAccept={(accepted) => {
            setIncomingCall(null);
            setActiveCall(accepted);
          }}
          onReject={() => setIncomingCall(null)}
        />
      </SafeAreaView>
    );
  }

  const showBottomNav = userId && screen !== "profile" && screen !== "emergency";
  const showHeaderLangBar = screen !== "emergency";

  return (
    <SafeAreaView style={styles.container} edges={["top", "left", "right"]}>
      <StatusBar barStyle="light-content" backgroundColor="#0f1115" />

      {/* Global Header Language Switcher Bar */}
      {showHeaderLangBar && (
        <View style={styles.topHeaderBar}>
          <View style={styles.headerBranding}>
            <Text style={styles.headerLogo}>🚑 Golden Hour+</Text>
          </View>
          <TouchableOpacity
            style={styles.langPill}
            onPress={() => setShowLanguagePicker(true)}
            activeOpacity={0.7}
          >
            <Text style={styles.langPillFlag}>{currentLanguageInfo.flag}</Text>
            <Text style={styles.langPillText}>{currentLanguageInfo.name}</Text>
            <Text style={styles.langPillArrow}>▾</Text>
          </TouchableOpacity>
        </View>
      )}

      <View style={styles.screenContent}>
        {screen === "profile" && (
          <ProfileScreen
            onProfileCreated={handleProfileCreated}
            onOpenLangModal={() => setShowLanguagePicker(true)}
          />
        )}
        {screen === "contacts" && (
          <ContactsScreen
            userId={userId}
            onDone={() => setScreen("symptom")}
            onSwitchUser={handleSwitchUser}
            onResetProfile={resetProfile}
          />
        )}
        {screen === "emergency" && (
          <EmergencyScreen
            userId={userId}
            payload={emergencyPayload}
            onDone={() => setScreen("symptom")}
            onOpenCall={(callState) => setActiveCall(callState)}
          />
        )}
        {screen === "telehealth" && (
          <TelehealthScreen
            userId={userId}
            symptomText={telehealthSymptom}
            onDone={() => setScreen("symptom")}
          />
        )}
        {screen === "records" && (
          <HealthRecordsScreen
            userId={userId}
            onGoBack={() => setScreen("symptom")}
            onOpenCarePlan={() => setScreen("care_plan")}
          />
        )}
        {screen === "care_plan" && (
          <CarePlanScreen
            userId={userId}
            onGoBack={() => setScreen("symptom")}
            onOpenRecords={() => setScreen("records")}
            onOpenTelehealth={handleOpenTelehealth}
          />
        )}
        {screen === "pulse" && (
          <PulseMonitorScreen
            userId={userId}
            onGoBack={() => setScreen("symptom")}
            onTriggerEmergency={(payload) => {
              setEmergencyPayload(payload);
              setScreen("emergency");
            }}
          />
        )}
        {screen === "symptom" && (
          <SymptomScreen
            userId={userId}
            onCritical={(payload) => {
              setEmergencyPayload(payload);
              setScreen("emergency");
            }}
            onManageContacts={() => setScreen("contacts")}
            onResetProfile={resetProfile}
            onOpenTelehealth={handleOpenTelehealth}
            onOpenCarePlan={() => setScreen("care_plan")}
            onOpenRecords={() => setScreen("records")}
          />
        )}
      </View>

      {/* Persistent Bottom Navigation Bar */}
      {showBottomNav && (
        <View style={styles.bottomNav}>
          <TouchableOpacity
            style={[styles.navTab, screen === "symptom" && styles.activeNavTab]}
            onPress={() => setScreen("symptom")}
            activeOpacity={0.7}
          >
            <Text style={styles.navIcon}>🚨</Text>
            <Text
              style={[
                styles.navLabel,
                screen === "symptom" && styles.activeNavLabelEmergency,
              ]}
              numberOfLines={1}
            >
              {t("nav_triage")}
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.navTab, screen === "pulse" && styles.activeNavTab]}
            onPress={() => setScreen("pulse")}
            activeOpacity={0.7}
          >
            <Text style={styles.navIcon}>💓</Text>
            <Text
              style={[
                styles.navLabel,
                screen === "pulse" && styles.activeNavLabelPulse,
              ]}
              numberOfLines={1}
            >
              Pulse
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.navTab, screen === "care_plan" && styles.activeNavTab]}
            onPress={() => setScreen("care_plan")}
            activeOpacity={0.7}
          >
            <Text style={styles.navIcon}>💊</Text>
            <Text
              style={[
                styles.navLabel,
                screen === "care_plan" && styles.activeNavLabelCare,
              ]}
              numberOfLines={1}
            >
              {t("nav_care")}
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.navTab, screen === "records" && styles.activeNavTab]}
            onPress={() => setScreen("records")}
            activeOpacity={0.7}
          >
            <Text style={styles.navIcon}>📷</Text>
            <Text
              style={[
                styles.navLabel,
                screen === "records" && styles.activeNavLabelRecords,
              ]}
              numberOfLines={1}
            >
              {t("nav_records")}
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.navTab, screen === "telehealth" && styles.activeNavTab]}
            onPress={() => setScreen("telehealth")}
            activeOpacity={0.7}
          >
            <Text style={styles.navIcon}>🩺</Text>
            <Text
              style={[
                styles.navLabel,
                screen === "telehealth" && styles.activeNavLabelTelehealth,
              ]}
              numberOfLines={1}
            >
              {t("nav_doctors")}
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.navTab, screen === "contacts" && styles.activeNavTab]}
            onPress={() => setScreen("contacts")}
            activeOpacity={0.7}
          >
            <Text style={styles.navIcon}>👤</Text>
            <Text
              style={[
                styles.navLabel,
                screen === "contacts" && styles.activeNavLabelProfile,
              ]}
              numberOfLines={1}
            >
              {t("nav_profile")}
            </Text>
          </TouchableOpacity>
        </View>
      )}

      {/* Interactive Global Language Picker Modal */}
      <LanguagePickerModal
        visible={showLanguagePicker}
        onClose={() => setShowLanguagePicker(false)}
      />
    </SafeAreaView>
  );
}

export default function App() {
  return (
    <SafeAreaProvider>
      <LanguageProvider>
        <AppContent />
      </LanguageProvider>
    </SafeAreaProvider>
  );
}

const ANDROID_STATUS_BAR_HEIGHT = StatusBar.currentHeight || 28;

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#0f1115",
    paddingTop: Platform.OS === "android" ? ANDROID_STATUS_BAR_HEIGHT : 0,
  },
  loadingContainer: {
    flex: 1,
    backgroundColor: "#0f1115",
  },
  topHeaderBar: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingHorizontal: 16,
    paddingVertical: 10,
    backgroundColor: "#131722",
    borderBottomWidth: 1,
    borderBottomColor: "#1f2738",
  },
  headerBranding: {
    flexDirection: "row",
    alignItems: "center",
  },
  headerLogo: {
    fontSize: 16,
    fontWeight: "900",
    color: "#ff4d5e",
    letterSpacing: 0.5,
  },
  langPill: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#1e2638",
    paddingVertical: 5,
    paddingHorizontal: 10,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: "#334155",
  },
  langPillFlag: {
    fontSize: 14,
    marginRight: 6,
  },
  langPillText: {
    fontSize: 12.5,
    fontWeight: "800",
    color: "#f8fafc",
    marginRight: 4,
  },
  langPillArrow: {
    fontSize: 11,
    color: "#94a3b8",
  },
  screenContent: {
    flex: 1,
  },
  bottomNav: {
    flexDirection: "row",
    backgroundColor: "#131722",
    borderTopWidth: 1.5,
    borderTopColor: "#222a3d",
    paddingTop: 8,
    paddingBottom: Platform.OS === "android" ? 12 : 20,
    paddingHorizontal: 4,
    justifyContent: "space-between",
    alignItems: "center",
    elevation: 8,
    shadowColor: "#000",
    shadowOffset: { width: 0, height: -3 },
    shadowOpacity: 0.3,
    shadowRadius: 5,
  },
  navTab: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: 6,
    paddingHorizontal: 1,
    borderRadius: 10,
    minHeight: 54,
  },
  activeNavTab: {
    backgroundColor: "#1c2438",
    borderWidth: 1,
    borderColor: "#2e3c59",
  },
  navIcon: {
    fontSize: 22,
    marginBottom: 3,
  },
  navLabel: {
    fontSize: 10.5,
    color: "#94a3b8",
    fontWeight: "700",
    textAlign: "center",
  },
  activeNavLabelEmergency: {
    color: "#ff4d5e",
    fontWeight: "900",
  },
  activeNavLabelPulse: {
    color: "#ec4899",
    fontWeight: "900",
  },
  activeNavLabelCare: {
    color: "#38bdf8",
    fontWeight: "900",
  },
  activeNavLabelRecords: {
    color: "#c084fc",
    fontWeight: "900",
  },
  activeNavLabelTelehealth: {
    color: "#34d399",
    fontWeight: "900",
  },
  activeNavLabelProfile: {
    color: "#fbbf24",
    fontWeight: "900",
  },
});