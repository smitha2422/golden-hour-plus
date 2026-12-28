// app/api.js
import AsyncStorage from "@react-native-async-storage/async-storage";
import Constants from "expo-constants";

function _extractHostFromUri(rawUri) {
  if (!rawUri || typeof rawUri !== "string") return "";
  const cleaned = rawUri.replace(/^[a-zA-Z0-9+.-]+:\/\//, "");
  return (cleaned.split("/")[0] || "").split(":")[0].trim();
}

function computeDefaultApiBase() {
  const configuredBase = process.env.EXPO_PUBLIC_API_BASE_URL?.trim();
  if (configuredBase) return configuredBase.replace(/\/$/, "");

  const hostCandidates = [
    Constants.expoConfig?.hostUri,
    Constants.expoGoConfig?.debuggerHost,
    Constants.manifest2?.extra?.expoClient?.hostUri,
    Constants.manifest?.debuggerHost,
    Constants.linkingUri,
  ];
  for (const candidate of hostCandidates) {
    const host = _extractHostFromUri(candidate);
    if (host && host !== "localhost" && host !== "127.0.0.1" && !host.includes("exp.direct")) {
      return `http://${host}:8000`;
    }
  }

  // Android emulator maps 10.0.2.2 to the host computer. On a physical phone,
  // set EXPO_PUBLIC_API_BASE_URL or use the app's custom API URL setting.
  if (Constants.platform?.android) return "http://10.0.2.2:8000";
  return "http://127.0.0.1:8000";
}

let activeApiBase = computeDefaultApiBase();

// Initialize custom URL from local storage, but prioritize live Expo LAN host if available
AsyncStorage.getItem("custom_api_base")
  .then((stored) => {
    const liveDefault = computeDefaultApiBase();
    if (stored && stored.trim()) {
      const clean = stored.trim().replace(/\/$/, "");

      const isLanHost = (url) => {
        if (!url) return false;
        return (
          url.startsWith("http://10.") ||
          url.startsWith("http://172.") ||
          url.startsWith("http://192.168.")
        );
      };

      // If liveDefault is a valid LAN IP (from Expo) and stored has a different host,
      // prefer the live Expo host so DHCP/Wi-Fi changes don't brick the app.
      if (isLanHost(liveDefault)) {
        const liveHost = liveDefault.split("://")[1]?.split(":")[0];
        const storedHost = clean.split("://")[1]?.split(":")[0];
        if (liveHost && storedHost && liveHost !== storedHost) {
          console.log("[API] Detected active Expo LAN IP change. Using live host:", liveDefault, "(was stored:", clean, ")");
          activeApiBase = liveDefault;
          AsyncStorage.setItem("custom_api_base", liveDefault).catch(() => { });
        } else {
          activeApiBase = clean;
          console.log("[API] Loaded stored custom API_BASE:", activeApiBase);
        }
      } else {
        activeApiBase = clean;
        console.log("[API] Loaded stored custom API_BASE:", activeApiBase, "| liveDefault:", liveDefault);
      }
    } else {
      activeApiBase = liveDefault;
    }
  })
  .catch(() => { });

export const computeApiBase = computeDefaultApiBase;

export const getApiBase = () => activeApiBase || computeDefaultApiBase();

export const resetToAutoApiBase = async () => {
  const autoBase = computeDefaultApiBase();
  activeApiBase = autoBase;
  await AsyncStorage.removeItem("custom_api_base");
  console.log("[API] Reset API_BASE to auto-detected host:", activeApiBase);
  return activeApiBase;
};

export const setCustomApiBase = async (newUrl) => {
  if (!newUrl || !newUrl.trim()) {
    activeApiBase = computeDefaultApiBase();
    await AsyncStorage.removeItem("custom_api_base");
  } else {
    let clean = newUrl.trim();
    if (!clean.startsWith("http://") && !clean.startsWith("https://")) {
      clean = `http://${clean}`;
    }
    if (clean.endsWith("/")) {
      clean = clean.slice(0, -1);
    }
    activeApiBase = clean;
    await AsyncStorage.setItem("custom_api_base", clean);
  }
  console.log("[API] Updated active API_BASE to:", activeApiBase);
  return activeApiBase;
};

export const API_BASE = activeApiBase;
export const API_BASE_URL = activeApiBase;

export function isNetworkError(err) {
  if (!err) return false;
  if (err.isNetworkError) return true;
  const msg = String(err.message || "").toLowerCase();
  return (
    err.name === "AbortError" ||
    msg.includes("network request failed") ||
    msg.includes("failed to fetch") ||
    msg.includes("cannot reach backend") ||
    msg.includes("timed out") ||
    msg.includes("timeout") ||
    msg.includes("aborted") ||
    msg.includes("canceled")
  );
}

let _lastBgConnWarnAt = 0;

async function request(path, options = {}) {
  let currentBase = activeApiBase || computeDefaultApiBase();
  const timeoutMs = options.timeout || (path.includes("iot-heart-rate") ? 3500 : (path.includes("transcribe-voice") ? 45000 : 10000));
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);
  const { headers: optHeaders, timeout: _ignoredTimeout, ...restOptions } = options;

  const fetchOpts = {
    ...restOptions,
    headers: {
      "Content-Type": "application/json",
      ...(optHeaders || {}),
    },
    signal: controller.signal,
  };

  try {
    const res = await fetch(`${currentBase}${path}`, fetchOpts);
    clearTimeout(timeoutId);

    if (!res.ok) {
      let errorDetail = `Request failed with status ${res.status}`;
      try {
        const errorJson = await res.json();
        if (errorJson.detail) {
          errorDetail = Array.isArray(errorJson.detail)
            ? errorJson.detail.map((d) => d.msg || JSON.stringify(d)).join(", ")
            : String(errorJson.detail);
        } else if (errorJson.error) {
          errorDetail = String(errorJson.error);
        }
      } catch (e) {
        // Fallback if response isn't JSON
      }
      const httpErr = new Error(errorDetail);
      httpErr.status = res.status;
      httpErr.isHttpError = true;
      throw httpErr;
    }

    return await res.json();
  } catch (err) {
    clearTimeout(timeoutId);

    // Only attempt fallback host on actual network/connectivity failures, NOT HTTP 4xx/5xx responses
    if (!err.isHttpError) {
      const fallbackBase = computeDefaultApiBase();
      if (fallbackBase && fallbackBase !== currentBase) {
        const fbController = new AbortController();
        const fbTimeout = setTimeout(() => fbController.abort(), 3500);
        try {
          const fallbackRes = await fetch(`${fallbackBase}${path}`, {
            ...restOptions,
            headers: {
              "Content-Type": "application/json",
              ...(optHeaders || {}),
            },
            signal: fbController.signal,
          });
          clearTimeout(fbTimeout);
          if (fallbackRes.ok) {
            activeApiBase = fallbackBase;
            AsyncStorage.setItem("custom_api_base", fallbackBase).catch(() => { });
            console.log("[API Auto-Recovery] Reconnected via live Expo IP:", fallbackBase);
            return await fallbackRes.json();
          }
        } catch (fbErr) {
          clearTimeout(fbTimeout);
        }
      }

      const serverMsg = `Cannot reach backend server at ${currentBase}${path}. Check that the backend is running, the phone and PC share a network, and this API URL is the PC's current LAN address.`;
      const netErr = new Error(serverMsg);
      netErr.isNetworkError = true;
      const isBgPoll = path.includes("/api/calls/incoming") || path.includes("/iot-heart-rate");
      const now = Date.now();
      if (!isBgPoll || now - _lastBgConnWarnAt >= 30000) {
        if (isBgPoll) _lastBgConnWarnAt = now;
        console.warn(`[API Connection Notice] ${serverMsg}`);
      }
      throw netErr;
    }

    if (!options.silent && !(path.includes("/api/pulse/summary/60min/") && String(err.message).includes("Not Found"))) {
      console.error(`API Error on [${options.method || "GET"} ${path}]:`, err.message);
    }
    throw err;
  }
}

async function post(path, body) {
  return request(path, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

async function get(path) {
  return request(path, { method: "GET" });
}

async function put(path, body) {
  return request(path, {
    method: "PUT",
    body: JSON.stringify(body),
  });
}

async function del(path) {
  return request(path, { method: "DELETE" });
}

export const api = {
  getApiBase: () => getApiBase(),
  setCustomApiBase: (newUrl) => setCustomApiBase(newUrl),
  resetToAutoApiBase: () => resetToAutoApiBase(),
  createProfile: (payload) => post("/profile", payload),
  getProfile: (userId) => get(`/profile/${userId}`),
  updateProfile: (userId, payload) => put(`/profile/${userId}`, payload),
  addContact: (payload) => post("/emergency-contact", payload),
  listContacts: (userId) => get(`/emergency-contacts/${userId}`),
  updateContact: (contactId, payload) => put(`/emergency-contact/${contactId}`, payload),
  deleteContact: (contactId) => del(`/emergency-contact/${contactId}`),
  testTelegram: (chatId, message = "") =>
    get(`/test-telegram?chat_id=${encodeURIComponent(chatId)}${message ? `&message=${encodeURIComponent(message)}` : ""}`),
  getTelegramUpdates: () => get("/telegram/updates"),
  processSymptom: (payload) => post("/process-symptom", payload),
  triggerEmergency: (payload) => post("/trigger-emergency", payload),
  bookTeleconsult: (payloadOrUserId, doctorId = null, specialty = null) => {
    if (typeof payloadOrUserId === "object" && payloadOrUserId !== null) {
      return post("/book-teleconsult", payloadOrUserId);
    }
    return post(`/book-teleconsult?user_id=${payloadOrUserId}`, { doctor_id: doctorId, specialty });
  },
  matchDoctors: (symptom = "", district = "", specialty = "") => {
    let query = `/doctors/match?symptom=${encodeURIComponent(symptom || "")}`;
    if (district) query += `&district=${encodeURIComponent(district)}`;
    if (specialty) query += `&specialty=${encodeURIComponent(specialty)}`;
    return get(query);
  },
  listDoctors: (params = {}) => {
    const queryParts = [];
    if (params.district) queryParts.push(`district=${encodeURIComponent(params.district)}`);
    if (params.city) queryParts.push(`city=${encodeURIComponent(params.city)}`);
    if (params.specialty) queryParts.push(`specialty=${encodeURIComponent(params.specialty)}`);
    if (params.search) queryParts.push(`search=${encodeURIComponent(params.search)}`);
    const qs = queryParts.length > 0 ? `?${queryParts.join("&")}` : "";
    return get(`/doctors${qs}`);
  },
  getAppointments: (userId = null) =>
    get(`/appointments${userId ? `?user_id=${userId}` : ""}`),
  getDispatch: (dispatchId) => get(`/dispatch/${dispatchId}`),
  getDispatchStatus: (dispatchId) => get(`/dispatch/${dispatchId}/status`),
  verifyDispatch: (dispatchId, notes = "") => post(`/dispatch/${dispatchId}/verify`, { notes }),
  rejectDispatch: (dispatchId, reason = "") => post(`/dispatch/${dispatchId}/reject`, { reason }),
  getOptimizedRoute: (startLat, startLon, endLat, endLon, traffic = "medium") =>
    get(`/route-optimize?start_lat=${startLat}&start_lon=${startLon}&end_lat=${endLat}&end_lon=${endLon}&traffic_density=${traffic}`),
  simulateSumo: (payload) => post("/simulate-sumo-dispatch", payload),
  getCallingStatus: () => get("/api/calls/status"),
  getCallProviders: () => get("/api/calls/providers"),
  getExotelStatus: () => get("/exotel/status"),
  testExotelCall: (phoneNumber, emergencyId = "manual-demo") =>
    post("/exotel/test-call", { phone_number: phoneNumber, emergency_id: emergencyId }),
  acknowledgeCall: (sessionId, contactId = null, digits = "1") =>
    post(`/api/calls/session/${sessionId}/acknowledge`, { contact_id: contactId, digits }),
  getCallHistory: (patientId = null, limit = 25) =>
    get(patientId ? `/api/calls/history/${patientId}?limit=${limit}` : `/api/calls/history?limit=${limit}`),
  registerPushDevice: (payload) => post("/api/calls/register-device", payload),
  startEmergencyCall: (payload) => post("/api/calls/start", payload),
  getCallSession: (sessionId) => get(`/api/calls/session/${sessionId}`),
  answerCall: (sessionId, payload = {}) => post(`/api/calls/session/${sessionId}/answer`, payload),
  rejectCall: (sessionId, payload = {}) => post(`/api/calls/session/${sessionId}/reject`, payload),
  endCall: (sessionId) => post(`/api/calls/session/${sessionId}/end`, {}),
  cancelCall: (sessionId) => post(`/api/calls/session/${sessionId}/cancel`, {}),
  retryCall: (sessionId) => post(`/api/calls/session/${sessionId}/retry`, {}),
  setCallMode: (sessionId, callMode = "video") =>
    post(`/api/calls/session/${sessionId}/mode`, { call_mode: callMode }),
  getCallToken: (sessionId, uid, role = "publisher") =>
    get(`/api/calls/session/${sessionId}/token?uid=${encodeURIComponent(uid)}&role=${encodeURIComponent(role)}`),
  getIncomingCalls: (userId = null, contactId = null) => {
    const params = [];
    if (userId) params.push(`user_id=${encodeURIComponent(userId)}`);
    if (contactId) params.push(`contact_id=${encodeURIComponent(contactId)}`);
    return get(`/api/calls/incoming${params.length ? `?${params.join("&")}` : ""}`);
  },
  // Legacy helpers kept for backward compatibility warnings (replaced by /api/calls/*)
  getTwilioStatus: () => get("/api/calls/status"),
  verifyTwilioCallerId: () => Promise.resolve({ success: false, error: "Twilio calling replaced by Agora in-app calling." }),
  testTwilioCall: () => Promise.resolve({ success: false, error: "Twilio calling replaced by Agora in-app calling." }),
  pingServer: async (customUrl = null) => {
    const target = customUrl || getApiBase();
    try {
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 3500);
      const res = await fetch(`${target}/docs`, { method: "GET", signal: controller.signal });
      clearTimeout(timeoutId);
      return res.status === 200 || res.status === 404 || res.ok;
    } catch (e) {
      return false;
    }
  },

  transcribeVoiceBase64: (base64Audio, format = "m4a") =>
    post("/transcribe-voice", { audio_base64: base64Audio, format }),
  transcribeVoice: async (formData) => {
    const currentBase = getApiBase();
    const res = await fetch(`${currentBase}/transcribe-voice`, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      const errText = await res.text();
      throw new Error(`Transcription error (${res.status}): ${errText}`);
    }
    return await res.json();
  },
  getIoTHeartRate: (userId) => get(`/iot-heart-rate/${userId}`),
  recordPulseReading: (payload) => post("/api/pulse/readings", payload),
  getPulseHistory: (userId, limit = 25) => get(`/api/pulse/readings/${userId}?limit=${limit}`),
  getPulse60MinSummary: (userId) => get(`/api/pulse/summary/60min/${userId}`),
  listProfiles: () => get("/profiles"),
  setActivePatient: (patientId) => post("/api/pulse/active-patient", { patient_id: patientId }),
  getActivePatient: () => get("/api/pulse/active-patient"),
  startMeasurement: (patientId, durationSec = 60) =>
    post("/api/pulse/measurement/start", { patient_id: patientId, duration_sec: durationSec }),
  getMeasurementStatus: (patientId) => get(`/api/pulse/measurement/status/${patientId}`),
  cancelMeasurement: (patientId) => post(`/api/pulse/measurement/cancel/${patientId}`, {}),
  getMeasurementHistory: (patientId, limit = 10) =>
    get(`/api/pulse/measurement/history/${patientId}?limit=${limit}`),
  uploadEmergencyPhoto: (payload) => post("/emergency-photo", payload),
  uploadEmergencyVideo: async (userId, videoUri, symptomText = "") => {
    const formData = new FormData();
    formData.append("video", {
      uri: videoUri,
      name: `emergency_${Date.now()}.mp4`,
      type: "video/mp4",
    });
    const url = `${getApiBase()}/emergency-video?user_id=${userId}&symptom_text=${encodeURIComponent(symptomText)}`;
    const res = await fetch(url, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      const errText = await res.text();
      throw new Error(`Video upload error (${res.status}): ${errText}`);
    }
    return await res.json();
  },
  uploadMedicalRecord: async (
    userId,
    fileUri,
    fileName = "prescription.jpg",
    title = "Prescription",
    doctorName = "",
    hospitalName = "",
    recordType = "prescription",
    directBase64 = null
  ) => {
    let base64Data = directBase64;
    if (!base64Data && fileUri) {
      try {
        const FileSystem = require("expo-file-system");
        if (FileSystem && FileSystem.readAsStringAsync) {
          base64Data = await FileSystem.readAsStringAsync(fileUri, {
            encoding: FileSystem.EncodingType?.Base64 || "base64",
          });
        }
      } catch (fsErr) {
        console.log("FileSystem readAsStringAsync notice:", fsErr.message);
      }
    }

    if (!base64Data && fileUri) {
      try {
        const response = await fetch(fileUri);
        const blob = await response.blob();
        base64Data = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onloadend = () => {
            const res = reader.result;
            const cleanB64 =
              typeof res === "string" && res.includes(",")
                ? res.split(",")[1]
                : res;
            resolve(cleanB64);
          };
          reader.onerror = reject;
          reader.readAsDataURL(blob);
        });
      } catch (blobErr) {
        console.log("Blob reader notice:", blobErr.message);
      }
    }

    if (base64Data) {
      return await post("/medical-record", {
        user_id: userId,
        title,
        record_type: recordType,
        doctor_name: doctorName,
        hospital_name: hospitalName,
        file_base64: base64Data,
        file_name: fileName,
      });
    }

    // Fallback to FormData for environments where FormDataPart works
    const extension = fileName.split(".").pop() || "jpg";
    const mimeType =
      extension === "pdf"
        ? "application/pdf"
        : `image/${extension === "png" ? "png" : "jpeg"}`;
    const formData = new FormData();
    formData.append("file", {
      uri: fileUri,
      name: fileName,
      type: mimeType,
    });
    const url = `${getApiBase()}/medical-record?user_id=${userId}&title=${encodeURIComponent(
      title
    )}&doctor_name=${encodeURIComponent(
      doctorName
    )}&hospital_name=${encodeURIComponent(
      hospitalName
    )}&record_type=${encodeURIComponent(recordType)}`;
    const res = await fetch(url, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      const errText = await res.text();
      throw new Error(`Upload error (${res.status}): ${errText}`);
    }
    return await res.json();
  },
  listMedicalRecords: (userId) => get(`/medical-records/${userId}`),
  addMedication: (payload) => post("/medication", payload),
  listMedications: (userId) => get(`/medications/${userId}`),
  deleteMedication: (medicationId) => del(`/medication/${medicationId}`),
  logMedication: (userId, medicationId, status = "taken") =>
    post(`/medication-log?user_id=${userId}&medication_id=${medicationId}&status=${status}`, {}),
  getMedicationAdherence: (userId, days = 7) => get(`/medication-adherence/${userId}?days=${days}`),
  addAppointment: (payload) => post("/appointment", payload),
  listAppointments: (userId) => get(`/appointments/${userId}`),
  completeAppointment: (appointmentId) => put(`/appointment/${appointmentId}/complete`, {}),
  addCareInstruction: (payload) => post("/care-instruction", payload),
  listCareInstructions: (userId) => get(`/care-instructions/${userId}`),
  getGeneralGuidance: (userId) => get(`/general-guidance/${userId}`),
};


// Generic API caller for standalone requests
export async function apiCall(endpoint, method = "GET", body = null) {
  const options = { method };
  if (body) {
    options.body = body;
  }
  try {
    const data = await request(endpoint, options);
    return { ok: true, data };
  } catch (error) {
    return { ok: false, error: error.message || "Network request failed" };
  }
}
