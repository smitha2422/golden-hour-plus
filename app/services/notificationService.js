// app/services/notificationService.js
// Handles Expo Push Notification permissions, token registration with FastAPI,
// and incoming emergency call notification listeners.
import { Platform } from "react-native";
import Constants from "expo-constants";
import { api } from "../api";

// Only ever load `expo-notifications` when the native `ExpoApplication` module
// actually exists (i.e. inside a real dev/standalone build, never inside Expo Go).
// Checking without `require("expo-notifications")` prevents Metro/LogBox from
// triggering `Error: Cannot find native module 'ExpoApplication'`.
function hasNativeExpoNotificationsSupport() {
  try {
    if (Constants.executionEnvironment === "storeClient" || Constants.appOwnership === "expo") {
      return false;
    }
    const { requireOptionalNativeModule } = require("expo-modules-core");
    if (typeof requireOptionalNativeModule === "function") {
      const appMod = requireOptionalNativeModule("ExpoApplication");
      const tokenMod = requireOptionalNativeModule("ExpoPushTokenManager");
      return Boolean(appMod && tokenMod);
    }
  } catch (e) {
    return false;
  }
  return false;
}

let Notifications = null;
let _triedLoading = false;
function getNotificationsModule() {
  if (_triedLoading) return Notifications;
  _triedLoading = true;
  if (!hasNativeExpoNotificationsSupport()) {
    Notifications = null;
    return null;
  }
  try {
    Notifications = require("expo-notifications");
  } catch (e) {
    Notifications = null;
  }
  return Notifications;
}

export async function configureEmergencyNotificationChannel() {
  const mod = getNotificationsModule();
  if (!mod || Platform.OS !== "android" || !mod.setNotificationChannelAsync) {
    return;
  }
  try {
    await mod.setNotificationChannelAsync("emergency-calls", {
      name: "Emergency Calls",
      importance: mod.AndroidImportance?.MAX || 5,
      vibrationPattern: [0, 500, 250, 500, 250, 500],
      lightColor: "#ff2d55",
      sound: "default",
      lockscreenVisibility: mod.AndroidNotificationVisibility?.PUBLIC || 1,
    });
  } catch (err) {
    console.log("[CALL PUSH] Could not configure Android channel:", err.message);
  }
}

export async function registerDeviceForEmergencyCalls(userId) {
  if (!userId) {
    return { registered: false, reason: "Missing userId" };
  }
  const mod = getNotificationsModule();
  if (!mod) {
    return { registered: false, reason: "Expo Go / build without ExpoApplication uses foreground call polling." };
  }
  try {
    await configureEmergencyNotificationChannel();

    if (mod.requestPermissionsAsync) {
      const { status } = await mod.requestPermissionsAsync();
      if (status !== "granted") {
        return { registered: false, reason: "Notification permission denied" };
      }
    }

    if (!mod.getExpoPushTokenAsync) {
      return { registered: false, reason: "Push token API unavailable in this build" };
    }

    const tokenObj = await mod.getExpoPushTokenAsync();
    const pushToken = tokenObj?.data;
    if (!pushToken) {
      return { registered: false, reason: "Empty push token returned" };
    }

    const res = await api.registerPushDevice({
      user_id: userId,
      push_token: pushToken,
      platform: Platform.OS,
    });
    return { registered: true, pushToken, server: res };
  } catch (err) {
    console.log("[CALL PUSH] Registration skipped:", err.message);
    return { registered: false, reason: err.message };
  }
}

export function subscribeToIncomingCallNotifications(onIncomingCall) {
  const mod = getNotificationsModule();
  if (!mod) return () => { };

  const subs = [];
  const handlePayload = (data) => {
    if (data && data.type === "INCOMING_EMERGENCY_CALL" && data.session_id) {
      onIncomingCall(data);
    }
  };

  try {
    if (mod.addNotificationReceivedListener) {
      subs.push(
        mod.addNotificationReceivedListener((notification) => {
          handlePayload(notification?.request?.content?.data);
        })
      );
    }
    if (mod.addNotificationResponseReceivedListener) {
      subs.push(
        mod.addNotificationResponseReceivedListener((response) => {
          handlePayload(response?.notification?.request?.content?.data);
        })
      );
    }
  } catch (err) {
    console.log("[CALL PUSH] Listener setup skipped:", err.message);
  }

  return () => {
    subs.forEach((sub) => {
      try {
        sub?.remove?.();
      } catch (e) { }
    });
  };
}
