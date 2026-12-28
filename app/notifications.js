// app/notifications.js
import { Platform } from "react-native";
import Constants from "expo-constants";

// Check for native `ExpoApplication` safely via `requireOptionalNativeModule`
// BEFORE calling `require("expo-notifications")`, so Expo Go / builds without
// `ExpoApplication` never trigger a red-screen error.
function hasNativeNotificationsSupport() {
  try {
    if (Constants.executionEnvironment === "storeClient" || Constants.appOwnership === "expo") {
      return false;
    }
    const { requireOptionalNativeModule } = require("expo-modules-core");
    if (typeof requireOptionalNativeModule === "function") {
      return Boolean(requireOptionalNativeModule("ExpoApplication"));
    }
  } catch (e) {
    return false;
  }
  return false;
}

let Notifications = null;
let _initialized = false;

function getNotifications() {
  if (_initialized) return Notifications;
  _initialized = true;
  if (!hasNativeNotificationsSupport()) {
    Notifications = null;
    return null;
  }
  try {
    Notifications = require("expo-notifications");
    if (Notifications && typeof Notifications.setNotificationHandler === "function") {
      Notifications.setNotificationHandler({
        handleNotification: async () => ({
          shouldShowAlert: true,
          shouldPlaySound: true,
          shouldSetBadge: false,
        }),
      });
    }
  } catch (e) {
    Notifications = null;
  }
  return Notifications;
}

export async function requestNotificationPermission() {
  const mod = getNotifications();
  if (!mod || !mod.requestPermissionsAsync) return false;
  try {
    const { status } = await mod.requestPermissionsAsync();
    return status === "granted";
  } catch (err) {
    return false;
  }
}

// Schedules a repeating daily reminder for each time in "09:00,21:00"
export async function scheduleMedicationReminders(medication) {
  const mod = getNotifications();
  if (!mod || !mod.scheduleNotificationAsync) return [];
  const times = (medication.times || "").split(",").filter(Boolean);
  const ids = [];

  for (const t of times) {
    const parts = t.trim().split(":").map(Number);
    if (parts.length < 2 || isNaN(parts[0]) || isNaN(parts[1])) continue;
    const [hour, minute] = parts;

    try {
      const id = await mod.scheduleNotificationAsync({
        content: {
          title: "💊 Medication Reminder",
          body: `Time to take ${medication.name}${medication.dosage ? ` (${medication.dosage})` : ""} - ${medication.frequency || "as prescribed"}`,
          data: { medicationId: medication.id },
        },
        trigger: { hour, minute, repeats: true },
      });
      ids.push(id);
    } catch (err) {
      console.log(`[NOTIFICATIONS] Failed to schedule reminder for ${t}:`, err.message);
    }
  }
  return ids;
}

// Reminds 1 day before, and on the morning of, the appointment
export async function scheduleAppointmentReminders(appointment) {
  const mod = getNotifications();
  if (!mod || !mod.scheduleNotificationAsync) return [];
  const apptDate = new Date(appointment.scheduled_for);
  const ids = [];
  const now = new Date();

  const dayBefore = new Date(apptDate.getTime() - 24 * 60 * 60 * 1000);
  if (dayBefore > now) {
    try {
      const id1 = await mod.scheduleNotificationAsync({
        content: {
          title: "🩺 Checkup Tomorrow",
          body: `${appointment.purpose || "Doctor Appointment"} with ${appointment.doctor_name} tomorrow${appointment.hospital ? ` at ${appointment.hospital}` : ""}`,
        },
        trigger: dayBefore,
      });
      ids.push(id1);
    } catch (e) { }
  }

  if (apptDate > now) {
    try {
      const id2 = await mod.scheduleNotificationAsync({
        content: {
          title: "🩺 Checkup Today",
          body: `${appointment.purpose || "Doctor Appointment"} with ${appointment.doctor_name} today${appointment.hospital ? ` at ${appointment.hospital}` : ""}`,
        },
        trigger: apptDate,
      });
      ids.push(id2);
    } catch (e) { }
  }

  return ids;
}

export async function cancelAllReminders() {
  const mod = getNotifications();
  if (mod && mod.cancelAllScheduledNotificationsAsync) {
    try {
      await mod.cancelAllScheduledNotificationsAsync();
    } catch (e) { }
  }
}
