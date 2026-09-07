import React, { useEffect, useRef, useState } from "react";
import {
  View,
  Text,
  TouchableOpacity,
  StyleSheet,
  Alert,
  Linking,
  ScrollView,
  ActivityIndicator,
} from "react-native";
import * as Location from "expo-location";
import { api, API_BASE } from "../api";
import {
  selectNearestAmbulanceOffline,
  matchHospitalOffline,
  computeOfflineRoute,
} from "../offline/offlineRouting";
import { offlineStorage } from "../offline/offlineStorage";

const COUNTDOWN_SECONDS = 10;

export default function EmergencyScreen({ userId, payload, onDone }) {
  const [secondsLeft, setSecondsLeft] = useState(COUNTDOWN_SECONDS);
  const [status, setStatus] = useState("counting");
  const [dispatchInfo, setDispatchInfo] = useState(null);
  const [verificationStatus, setVerificationStatus] = useState("pending");
  const [checkingStatus, setCheckingStatus] = useState(false);
  const [isOfflineEmergency, setIsOfflineEmergency] = useState(false);
  const timerRef = useRef(null);
  const pollIntervalRef = useRef(null);

  useEffect(() => {
    timerRef.current = setInterval(() => {
      setSecondsLeft((s) => {
        if (s <= 1) {
          clearInterval(timerRef.current);
          fireEmergency();
          return 0;
        }
        return s - 1;
      });
    }, 1000);

    return () => {
      clearInterval(timerRef.current);
      if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const cancel = () => {
    clearInterval(timerRef.current);
    if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
    setStatus("cancelled");
  };

  const getLiveLocation = async () => {
    let lat = 12.9716;
    let lon = 77.5946;
    try {
      const { status: permStatus } =
        await Location.requestForegroundPermissionsAsync();
      if (permStatus === "granted") {
        const position = await Location.getCurrentPositionAsync({
          accuracy: Location.Accuracy.High,
        });
        lat = position.coords.latitude;
        lon = position.coords.longitude;
      }
    } catch (err) {
      // Fallback to default
    }
    return { lat, lon };
  };

  const openWhatsAppDirect = async (
    phone,
    profileName,
    locationText,
    locationUrl,
    symptomText,
    ambulanceEta,
    hospitalName
  ) => {
    const cleanPhone = (phone || "").replace(/[^0-9]/g, "");
    if (!cleanPhone) return;

    const message = encodeURIComponent(
      `🚨 EMERGENCY SOS!\n` +
        `User: ${profileName || "User"}\n` +
        `Symptom: ${symptomText || "Immediate Assistance Needed"}\n` +
        `Location: ${locationText || "Location shared"}\n` +
        `Map: ${locationUrl || ""}\n` +
        `Ambulance ETA: ${ambulanceEta || "N/A"} min\n` +
        `Hospital: ${hospitalName || "N/A"}`
    );

    const url = `whatsapp://send?phone=${cleanPhone}&text=${message}`;
    try {
      const supported = await Linking.canOpenURL(url);
      if (supported) {
        await Linking.openURL(url);
      } else {
        await Linking.openURL(`https://wa.me/${cleanPhone}?text=${message}`);
      }
    } catch (e) {
      Alert.alert(
        "WhatsApp Error",
        "Could not open WhatsApp. Opening direct phone dialer instead."
      );
      Linking.openURL(`tel:${cleanPhone}`);
    }
  };

  const openPhoneCall = (phone) => {
    const cleanPhone = (phone || "").replace(/[^0-9+]/g, "");
    if (cleanPhone) {
      Linking.openURL(`tel:${cleanPhone}`);
    }
  };

  const openSingleSMS = (phone, message) => {
    const cleanPhone = (phone || "").replace(/[^0-9+]/g, "");
    const encodedMsg = encodeURIComponent(
      message || "🚨 EMERGENCY: I need immediate medical help!"
    );
    Linking.openURL(`sms:${cleanPhone}?body=${encodedMsg}`);
  };

  const openMultiSMS = (contacts, message) => {
    if (!contacts || contacts.length === 0) return;
    const phoneList = contacts
      .map((c) => (c.phone || c.phone_number || "").replace(/[^0-9+]/g, ""))
      .filter(Boolean)
      .join(",");
    const encodedMsg = encodeURIComponent(
      message || "🚨 EMERGENCY: I need immediate medical help!"
    );
    Linking.openURL(`sms:${phoneList}?body=${encodedMsg}`);
  };

  const refreshDispatchStatus = async (dispatchId) => {
    if (!dispatchId || isOfflineEmergency) return;
    setCheckingStatus(true);
    try {
      const res = await api.getDispatchStatus(dispatchId);
      if (res && res.verification_status) {
        setVerificationStatus(res.verification_status);
      }
    } catch (err) {
      console.log("Status check error:", err.message);
    } finally {
      setCheckingStatus(false);
    }
  };

  const fireEmergency = async () => {
    const { lat, lon } = await getLiveLocation();
    const querySymptom = payload?.symptom_text || "Critical Medical Emergency";

    try {
      const res = await api.triggerEmergency({
        user_id: userId,
        lat,
        lon,
        symptom_text: querySymptom,
        repeat_calls: 2,
      });

      setDispatchInfo(res);
      setVerificationStatus(res.verification_status || "pending");
      setIsOfflineEmergency(false);
      setStatus("dispatched");

      // Set up periodic polling for driver verification status
      if (res.dispatch_id) {
        pollIntervalRef.current = setInterval(() => {
          refreshDispatchStatus(res.dispatch_id);
        }, 6000);
      }
    } catch (err) {
      console.log("Cloud unreachable. Running On-Device Offline Emergency Loop (Airplane Mode)...");
      setIsOfflineEmergency(true);

      // 1. On-Device Nearest Ambulance Selection (Phase 6 Offline)
      const offlineAmbulance = selectNearestAmbulanceOffline(lat, lon);

      // 2. On-Device Specialty Hospital Match (Phase 7 Offline)
      const offlineHospital = matchHospitalOffline(querySymptom, lat, lon);

      // 3. On-Device Route Graph Computation
      const offlineRoute = computeOfflineRoute(
        offlineAmbulance.driver_lat,
        offlineAmbulance.driver_lon,
        lat,
        lon
      );

      // 4. Cached Profile & Contacts
      const cachedProfile = await offlineStorage.getCachedProfile();
      const cachedContacts = await offlineStorage.getCachedContacts();

      const profileName = cachedProfile?.name || "Patient";
      const locText = `Lat: ${lat.toFixed(4)}, Lon: ${lon.toFixed(4)} (Bengaluru)`;
      const locUrl = `https://maps.google.com/?q=${lat},${lon}`;

      const offlineEmergencyMsg =
        `🚨 EMERGENCY SOS (Offline Native SMS)!\n` +
        `Patient: ${profileName}\n` +
        `Symptom: ${querySymptom}\n` +
        `Location: ${locText}\n` +
        `Map: ${locUrl}\n` +
        `Ambulance ETA: ${offlineAmbulance.eta_minutes} min (${offlineAmbulance.driver_name})\n` +
        `Hospital: ${offlineHospital.hospital}`;

      const offlinePayload = {
        status: "dispatched offline via cellular SMS",
        is_offline: true,
        dispatch_id: `offline_disp_${Date.now()}`,
        verification_status: "verified_locally",
        profile_name: profileName,
        location: locText,
        location_url: locUrl,
        ambulance: offlineAmbulance,
        hospital: offlineHospital,
        route_optimization: offlineRoute,
        emergency_message: offlineEmergencyMsg,
        all_contacts: cachedContacts.length > 0 ? cachedContacts : [
          { name: "Family Contact 1", phone_number: "+919353905332" },
          { name: "Family Contact 2", phone_number: "+917019844239" },
        ],
      };

      // 5. Enqueue event for cloud sync when connection returns
      await offlineStorage.enqueueEvent("trigger_emergency", {
        user_id: userId,
        lat,
        lon,
        symptom_text: querySymptom,
        offline_timestamp: new Date().toISOString(),
      });

      setDispatchInfo(offlinePayload);
      setVerificationStatus("verified_locally");
      setStatus("dispatched");

      // 6. Automatically trigger Native Cellular SMS to family
      openMultiSMS(offlinePayload.all_contacts, offlineEmergencyMsg);
    }
  };

  if (status === "cancelled") {
    return (
      <View style={styles.containerCenter}>
        <Text style={styles.okText}>Glad you're OK.</Text>
        <Text style={styles.okSubtext}>The emergency countdown was stopped.</Text>
        <TouchableOpacity style={styles.doneButton} onPress={onDone}>
          <Text style={styles.buttonText}>Back to App</Text>
        </TouchableOpacity>
      </View>
    );
  }

  if (status === "dispatched") {
    const contactsList = dispatchInfo?.all_contacts || [];
    const contactDetails = dispatchInfo?.contact_details || [];
    const ambulance = dispatchInfo?.ambulance;
    const dispatchId = dispatchInfo?.dispatch_id;
    const routeOpt = dispatchInfo?.route_optimization;

    const isVerified = verificationStatus === "verified";
    const isFalseAlarm = verificationStatus === "false_alarm";

    return (
      <ScrollView contentContainerStyle={styles.scrollContainer}>
        {/* Header */}
        <View style={styles.headerBox}>
          <Text style={styles.dispatchTitle}>
            {dispatchInfo?.is_offline ? "🚨 Offline Emergency SOS Active" : "🚨 Emergency Broadcast Active"}
          </Text>
          <Text style={styles.dispatchSubtitle}>
            {dispatchInfo?.is_offline
              ? "⚡ Zero-Internet Mode: Emergency broadcasted via Native Cellular SMS. Route estimated from on-device road network graph."
              : "Voice calls & SMS alerts dispatched with patient GPS & anti-prank callback numbers."}
          </Text>
          {dispatchInfo?.is_offline && (
            <View style={{ marginTop: 8, backgroundColor: "rgba(245, 158, 11, 0.2)", padding: 6, borderRadius: 6, borderWidth: 1, borderColor: "#f59e0b" }}>
              <Text style={{ color: "#fbbf24", fontSize: 11, fontWeight: "bold", textAlign: "center" }}>
                🛰️ AIRPLANE / OFFLINE MODE: Route Estimated (No Live Traffic) • Native Cellular SMS Active
              </Text>
            </View>
          )}
        </View>

        {/* Feature 1: Ambulance Dispatch & Anti-Prank Verification Status Card */}
        <View style={styles.driverCard}>
          <View style={styles.driverCardHeader}>
            <View style={{ flex: 1 }}>
              <Text style={styles.driverCardLabel}>
                🚑 ASSIGNED AMBULANCE & DRIVER
              </Text>
              <Text style={styles.driverName}>
                {ambulance?.driver_name || "EMS Rapid Responder"}
              </Text>
              <Text style={styles.driverVehicle}>
                Vehicle: {ambulance?.vehicle_number || "KA-01-EA-1081"} • {ambulance?.base_station || "Central Hub"}
              </Text>
            </View>

            <TouchableOpacity
              style={styles.refreshBtn}
              onPress={() => refreshDispatchStatus(dispatchId)}
              disabled={checkingStatus}
            >
              {checkingStatus ? (
                <ActivityIndicator size="small" color="#38bdf8" />
              ) : (
                <Text style={styles.refreshBtnText}>🔄 Refresh</Text>
              )}
            </TouchableOpacity>
          </View>

          {/* Anti-Prank Verification Status Badge */}
          <View style={styles.antiPrankBox}>
            <Text style={styles.antiPrankTitle}>
              🛡️ Anti-Prank Driver Verification Protocol:
            </Text>
            <View
              style={[
                styles.verificationBadge,
                isVerified
                  ? styles.badgeVerified
                  : isFalseAlarm
                  ? styles.badgeRejected
                  : styles.badgePending,
              ]}
            >
              <Text
                style={[
                  styles.verificationBadgeText,
                  isVerified
                    ? styles.badgeTextVerified
                    : isFalseAlarm
                    ? styles.badgeTextRejected
                    : styles.badgeTextPending,
                ]}
              >
                {isVerified
                  ? "✅ DRIVER VERIFIED — EN ROUTE (ROUTE LOCKED)"
                  : isFalseAlarm
                  ? "❌ CANCELLED / FALSE ALARM FLAGGED"
                  : "🟡 VERIFICATION IN PROGRESS (Driver Calling Patient)"}
              </Text>
            </View>
            <Text style={styles.antiPrankSub}>
              {isVerified
                ? "The ambulance driver has verbally confirmed your emergency and activated Green Corridor priority navigation."
                : "Driver is calling patient & emergency contact before vehicle rollout to prevent prank/false alarms."}
            </Text>
          </View>

          {/* Driver Actions & Web Portals */}
          <View style={styles.driverActionsRow}>
            {ambulance?.driver_phone && (
              <TouchableOpacity
                style={styles.driverCallBtn}
                onPress={() => openPhoneCall(ambulance.driver_phone)}
              >
                <Text style={styles.driverCallBtnText}>
                  📞 Call Driver ({ambulance.driver_phone})
                </Text>
              </TouchableOpacity>
            )}

            {dispatchId && (
              <TouchableOpacity
                style={styles.driverPortalBtn}
                onPress={() =>
                  Linking.openURL(
                    `${API_BASE}/driver-verification/${dispatchId}`
                  )
                }
              >
                <Text style={styles.driverPortalBtnText}>
                  🛡️ Driver Verification Portal
                </Text>
              </TouchableOpacity>
            )}
          </View>

          {/* SUMO & Route Optimization Simulation Button */}
          <TouchableOpacity
            style={styles.sumoSimBtn}
            onPress={() => Linking.openURL(`${API_BASE}/simulation/sumo`)}
          >
            <Text style={styles.sumoSimBtnText}>
              🚦 View SUMO Route Optimization Simulation
            </Text>
            <Text style={styles.sumoSimSub}>
              Green wave traffic preemption & live telemetry
            </Text>
          </TouchableOpacity>
        </View>

        {/* Lock Screen Direct SMS Broadcast Button */}
        <TouchableOpacity
          style={styles.broadcastSmsBtn}
          onPress={() =>
            openMultiSMS(
              contactsList.length > 0 ? contactsList : contactDetails,
              dispatchInfo?.emergency_message
            )
          }
        >
          <Text style={styles.broadcastSmsBtnText}>
            ✉️ Send Lock-Screen SMS to All Contacts
          </Text>
          <Text style={styles.broadcastSmsSubtext}>
            Pops up on contacts' lock screen immediately when unlocked
          </Text>
        </TouchableOpacity>

        {/* GPS Location Card */}
        {dispatchInfo?.location_url && (
          <TouchableOpacity
            style={styles.cardLocation}
            onPress={() => Linking.openURL(dispatchInfo.location_url)}
          >
            <Text style={styles.cardLocationTitle}>
              📍 Dispatched GPS Location (Tap to view map)
            </Text>
            <Text style={styles.cardLocationText}>{dispatchInfo.location}</Text>
          </TouchableOpacity>
        )}

        {/* Stats Row */}
        <View style={styles.infoRow}>
          {ambulance && (
            <View style={styles.infoBox}>
              <Text style={styles.infoLabel}>Ambulance ETA</Text>
              <Text style={styles.infoValue}>
                {ambulance.eta_minutes} mins ({ambulance.distance_km} km)
              </Text>
            </View>
          )}
          {dispatchInfo?.hospital && (
            <View style={styles.infoBox}>
              <Text style={styles.infoLabel}>Target Hospital</Text>
              <Text style={styles.infoValue} numberOfLines={1}>
                {dispatchInfo.hospital.hospital}
              </Text>
            </View>
          )}
        </View>

        {/* Emergency Contacts List */}
        <Text style={styles.sectionHeader}>
          Emergency Contacts ({contactsList.length || contactDetails.length})
        </Text>

        {(contactDetails.length > 0 ? contactDetails : contactsList).map(
          (contact, index) => {
            const name = contact.name || `Contact ${index + 1}`;
            const phone = contact.phone || contact.phone_number || "";
            const callSuccess = contact.call?.success;
            const waSuccess = contact.whatsapp?.success;

            return (
              <View key={index} style={styles.contactCard}>
                <View style={styles.contactHeader}>
                  <Text style={styles.contactName}>{name}</Text>
                  <Text style={styles.contactPhone}>{phone}</Text>
                </View>

                <View style={styles.statusPills}>
                  <Text
                    style={[
                      styles.pill,
                      callSuccess ? styles.pillSuccess : styles.pillNeutral,
                    ]}
                  >
                    📞 Twilio Voice:{" "}
                    {callSuccess
                      ? "Dispatched & Ringing (Live)"
                      : "Direct Dialing Active"}
                  </Text>

                  <Text
                    style={[
                      styles.pill,
                      waSuccess ? styles.pillSuccess : styles.pillNeutral,
                    ]}
                  >
                    💬 WhatsApp: Live GPS Ready
                  </Text>
                </View>

                <View style={styles.actionButtonsRow}>
                  <TouchableOpacity
                    style={[styles.actionBtn, styles.btnCall]}
                    onPress={() => openPhoneCall(phone)}
                  >
                    <Text style={styles.actionBtnText}>📞 Call Now</Text>
                  </TouchableOpacity>

                  <TouchableOpacity
                    style={[styles.actionBtn, styles.btnWA]}
                    onPress={() =>
                      openWhatsAppDirect(
                        phone,
                        dispatchInfo?.profile_name,
                        dispatchInfo?.location,
                        dispatchInfo?.location_url,
                        payload?.symptom_text,
                        dispatchInfo?.ambulance?.eta_minutes,
                        dispatchInfo?.hospital?.hospital
                      )
                    }
                  >
                    <Text style={styles.actionBtnText}>💬 WhatsApp</Text>
                  </TouchableOpacity>

                  <TouchableOpacity
                    style={[styles.actionBtn, styles.btnSMS]}
                    onPress={() =>
                      openSingleSMS(phone, dispatchInfo?.emergency_message)
                    }
                  >
                    <Text style={styles.actionBtnText}>✉️ SMS</Text>
                  </TouchableOpacity>
                </View>
              </View>
            );
          }
        )}

        {/* National 108 Hotline */}
        <TouchableOpacity
          style={styles.nationalEmergencyBtn}
          onPress={() => Linking.openURL("tel:108")}
        >
          <Text style={styles.nationalEmergencyText}>
            🚑 Call 108 / 112 National Ambulance
          </Text>
        </TouchableOpacity>

        {/* Return Button */}
        <TouchableOpacity style={styles.closeButton} onPress={onDone}>
          <Text style={styles.closeButtonText}>Close & Return to Dashboard</Text>
        </TouchableOpacity>
      </ScrollView>
    );
  }

  return (
    <View style={styles.containerCenter}>
      <Text style={styles.title}>CRITICAL EMERGENCY</Text>
      <Text style={styles.countdown}>{secondsLeft}</Text>
      <Text style={styles.subtitle}>
        Automatically alerting nearby ambulance fleet & calling emergency contacts with Anti-Prank verification.
      </Text>
      <TouchableOpacity style={styles.cancelButton} onPress={cancel}>
        <Text style={styles.cancelButtonText}>I'm OK — Cancel SOS</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  containerCenter: {
    flex: 1,
    backgroundColor: "#c1121f",
    alignItems: "center",
    justifyContent: "center",
    padding: 24,
  },
  scrollContainer: { padding: 18, backgroundColor: "#0b0c10", flexGrow: 1 },
  title: {
    color: "#fff",
    fontSize: 26,
    fontWeight: "900",
    marginBottom: 12,
    textAlign: "center",
    letterSpacing: 1,
  },
  countdown: {
    color: "#fff",
    fontSize: 96,
    fontWeight: "900",
    marginVertical: 10,
  },
  subtitle: {
    color: "#ffe5ec",
    fontSize: 15,
    textAlign: "center",
    marginVertical: 16,
    lineHeight: 22,
  },
  cancelButton: {
    backgroundColor: "#fff",
    borderRadius: 30,
    paddingVertical: 18,
    paddingHorizontal: 40,
    marginTop: 24,
    elevation: 6,
  },
  cancelButtonText: { color: "#c1121f", fontWeight: "900", fontSize: 17 },
  okText: { color: "#fff", fontSize: 28, fontWeight: "800", marginBottom: 8 },
  okSubtext: { color: "#ccc", fontSize: 15, marginBottom: 24 },
  doneButton: {
    backgroundColor: "#fff",
    borderRadius: 20,
    paddingVertical: 14,
    paddingHorizontal: 36,
  },
  buttonText: { color: "#c1121f", fontWeight: "800", fontSize: 16 },

  headerBox: {
    backgroundColor: "#780000",
    padding: 16,
    borderRadius: 14,
    marginBottom: 14,
  },
  dispatchTitle: {
    color: "#fff",
    fontSize: 20,
    fontWeight: "800",
    marginBottom: 4,
  },
  dispatchSubtitle: { color: "#ffccd5", fontSize: 13, lineHeight: 18 },

  /* Driver & Anti-Prank Card */
  driverCard: {
    backgroundColor: "#131a28",
    borderRadius: 14,
    padding: 16,
    marginBottom: 14,
    borderWidth: 1.5,
    borderColor: "#3b82f6",
  },
  driverCardHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 12,
  },
  driverCardLabel: {
    color: "#60a5fa",
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 0.8,
  },
  driverName: {
    color: "#ffffff",
    fontSize: 18,
    fontWeight: "900",
    marginTop: 2,
  },
  driverVehicle: { color: "#94a3b8", fontSize: 12, marginTop: 2 },
  refreshBtn: {
    backgroundColor: "#1e293b",
    paddingVertical: 6,
    paddingHorizontal: 10,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#334155",
  },
  refreshBtnText: { color: "#38bdf8", fontSize: 11, fontWeight: "700" },

  antiPrankBox: {
    backgroundColor: "#0d131f",
    padding: 12,
    borderRadius: 10,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: "#1e293b",
  },
  antiPrankTitle: {
    color: "#cbd5e1",
    fontSize: 12,
    fontWeight: "800",
    marginBottom: 6,
  },
  verificationBadge: {
    paddingVertical: 6,
    paddingHorizontal: 10,
    borderRadius: 6,
    alignItems: "center",
    marginBottom: 6,
  },
  badgeVerified: { backgroundColor: "#14532d" },
  badgeRejected: { backgroundColor: "#7f1d1d" },
  badgePending: { backgroundColor: "#713f12" },
  verificationBadgeText: { fontSize: 11, fontWeight: "900" },
  badgeTextVerified: { color: "#4ade80" },
  badgeTextRejected: { color: "#f87171" },
  badgeTextPending: { color: "#facc15" },
  antiPrankSub: { color: "#94a3b8", fontSize: 11, lineHeight: 16 },

  driverActionsRow: { flexDirection: "row", gap: 8, marginBottom: 10 },
  driverCallBtn: {
    flex: 1,
    backgroundColor: "#059669",
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
  },
  driverCallBtnText: { color: "#fff", fontWeight: "700", fontSize: 12 },
  driverPortalBtn: {
    flex: 1,
    backgroundColor: "#2563eb",
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
  },
  driverPortalBtnText: { color: "#fff", fontWeight: "700", fontSize: 12 },

  sumoSimBtn: {
    backgroundColor: "#1e293b",
    padding: 12,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#334155",
    alignItems: "center",
  },
  sumoSimBtnText: { color: "#38bdf8", fontWeight: "800", fontSize: 13 },
  sumoSimSub: { color: "#94a3b8", fontSize: 10, marginTop: 2 },

  broadcastSmsBtn: {
    backgroundColor: "#023e8a",
    padding: 14,
    borderRadius: 12,
    marginBottom: 14,
    borderWidth: 1,
    borderColor: "#0077b6",
    alignItems: "center",
  },
  broadcastSmsBtnText: { color: "#fff", fontWeight: "800", fontSize: 15 },
  broadcastSmsSubtext: { color: "#90e0ef", fontSize: 11, marginTop: 2 },

  cardLocation: {
    backgroundColor: "#1c212d",
    padding: 14,
    borderRadius: 12,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: "#333b4f",
  },
  cardLocationTitle: {
    color: "#4cc9f0",
    fontSize: 12,
    fontWeight: "700",
    marginBottom: 4,
  },
  cardLocationText: { color: "#fff", fontSize: 14, lineHeight: 20 },

  infoRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: 16,
    gap: 10,
  },
  infoBox: {
    flex: 1,
    backgroundColor: "#1c212d",
    padding: 12,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#2b3244",
  },
  infoLabel: { color: "#8892b0", fontSize: 11, fontWeight: "600" },
  infoValue: { color: "#fff", fontSize: 15, fontWeight: "700", marginTop: 2 },

  sectionHeader: {
    color: "#fff",
    fontSize: 17,
    fontWeight: "800",
    marginBottom: 10,
    marginTop: 6,
  },
  contactCard: {
    backgroundColor: "#181b24",
    padding: 14,
    borderRadius: 14,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: "#282d3d",
  },
  contactHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 8,
  },
  contactName: { color: "#fff", fontSize: 16, fontWeight: "700" },
  contactPhone: { color: "#4cc9f0", fontSize: 14 },
  statusPills: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
    marginBottom: 12,
  },
  pill: {
    fontSize: 11,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
    overflow: "hidden",
    fontWeight: "600",
  },
  pillSuccess: { backgroundColor: "#1b4332", color: "#40916c" },
  pillError: { backgroundColor: "#4a0e17", color: "#ff85a1" },
  pillPending: { backgroundColor: "#2d3748", color: "#a0aec0" },
  pillNeutral: { backgroundColor: "#1f2430", color: "#718096" },

  actionButtonsRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    gap: 6,
  },
  actionBtn: {
    flex: 1,
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  actionBtnText: { color: "#fff", fontWeight: "700", fontSize: 12 },
  btnCall: { backgroundColor: "#2b9348" },
  btnWA: { backgroundColor: "#25d366" },
  btnSMS: { backgroundColor: "#3a86ff" },

  nationalEmergencyBtn: {
    backgroundColor: "#e63946",
    padding: 16,
    borderRadius: 12,
    alignItems: "center",
    marginTop: 8,
    marginBottom: 14,
  },
  nationalEmergencyText: { color: "#fff", fontWeight: "800", fontSize: 15 },
  closeButton: {
    backgroundColor: "#232836",
    padding: 14,
    borderRadius: 12,
    alignItems: "center",
    marginBottom: 20,
    borderWidth: 1,
    borderColor: "#3a4154",
  },
  closeButtonText: { color: "#fff", fontWeight: "700", fontSize: 14 },
});