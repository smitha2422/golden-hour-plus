// app/api.js

export const API_BASE = "http://172.31.229.195:8000";

async function request(path, options = {}) {
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
      ...options,
    });

    if (!res.ok) {
      let errorDetail = `Request failed: ${res.status}`;
      try {
        const errorJson = await res.json();
        if (errorJson.detail) errorDetail = errorJson.detail;
      } catch (e) {
        // Fallback if response isn't JSON
      }
      throw new Error(errorDetail);
    }

    return await res.json();
  } catch (err) {
    console.error(`API Error on [${options.method || "GET"} ${path}]:`, err.message);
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
  createProfile: (payload) => post("/profile", payload),
  getProfile: (userId) => get(`/profile/${userId}`),
  updateProfile: (userId, payload) => put(`/profile/${userId}`, payload),
  addContact: (payload) => post("/emergency-contact", payload),
  listContacts: (userId) => get(`/emergency-contacts/${userId}`),
  deleteContact: (contactId) => del(`/emergency-contact/${contactId}`),
  processSymptom: (payload) => post("/process-symptom", payload),
  triggerEmergency: (payload) => post("/trigger-emergency", payload),
  listSymptoms: (userId) => get(`/symptoms/${userId}`),
  bookTeleconsult: (userId, doctorId = null, specialty = null) =>
    post(`/book-teleconsult?user_id=${userId}`, { doctor_id: doctorId, specialty }),
  matchDoctors: (symptom = "", city = "Bengaluru") =>
    get(`/doctors/match?symptom=${encodeURIComponent(symptom)}&city=${encodeURIComponent(city)}`),
  listDoctors: () => get("/doctors"),
  getDispatch: (dispatchId) => get(`/dispatch/${dispatchId}`),
  getDispatchStatus: (dispatchId) => get(`/dispatch/${dispatchId}/status`),
  verifyDispatch: (dispatchId, notes = "") => post(`/dispatch/${dispatchId}/verify`, { notes }),
  rejectDispatch: (dispatchId, reason = "") => post(`/dispatch/${dispatchId}/reject`, { reason }),
  getOptimizedRoute: (startLat, startLon, endLat, endLon, traffic = "medium") =>
    get(`/route-optimize?start_lat=${startLat}&start_lon=${startLon}&end_lat=${endLat}&end_lon=${endLon}&traffic_density=${traffic}`),
  simulateSumo: (payload) => post("/simulate-sumo-dispatch", payload),
  getTwilioStatus: () => get("/twilio/status"),
  verifyTwilioCallerId: (phoneNumber, friendlyName = "") =>
    post("/twilio/verify-caller-id", { phone_number: phoneNumber, friendly_name: friendlyName }),
  testTwilioCall: (phoneNumber, patientName = "Demo User") =>
    post("/twilio/test-call", { phone_number: phoneNumber, patient_name: patientName }),
  transcribeVoice: async (formData) => {
    const res = await fetch(`${API_BASE}/transcribe-voice`, {
      method: "POST",
      body: formData,
      headers: { "Content-Type": "multipart/form-data" },
    });
    if (!res.ok) {
      const errText = await res.text();
      throw new Error(`Transcription error (${res.status}): ${errText}`);
    }
    return await res.json();
  },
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