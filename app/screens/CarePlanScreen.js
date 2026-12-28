// app/screens/CarePlanScreen.js
import React, { useState, useEffect } from "react";
import {
  View,
  Text,
  TextInput,
  TouchableOpacity,
  StyleSheet,
  ScrollView,
  ActivityIndicator,
  Alert,
  Linking,
} from "react-native";
import { api } from "../api";
import { scheduleMedicationReminders, scheduleAppointmentReminders } from "../notifications";
import { useLanguage } from "../i18n/LanguageContext";

export default function CarePlanScreen({
  userId,
  onGoBack,
  onOpenRecords,
  onOpenTelehealth,
}) {
  const { t, language } = useLanguage();
  const [activeTab, setActiveTab] = useState("medications"); // medications | appointments | guidance
  const [medications, setMedications] = useState([]);
  const [adherence, setAdherence] = useState(null);
  const [appointments, setAppointments] = useState([]);
  const [careInstructions, setCareInstructions] = useState([]);
  const [generalGuidance, setGeneralGuidance] = useState(null);
  const [loading, setLoading] = useState(false);

  // Form states
  const [showAddMedModal, setShowAddMedModal] = useState(false);
  const [newMedName, setNewMedName] = useState("");
  const [newMedDosage, setNewMedDosage] = useState("");
  const [newMedFreq, setNewMedFreq] = useState("twice daily");
  const [newMedTimes, setNewMedTimes] = useState("09:00,21:00");

  const [showAddApptModal, setShowAddApptModal] = useState(false);
  const [newApptDoctor, setNewApptDoctor] = useState("");
  const [newApptHospital, setNewApptHospital] = useState("");
  const [newApptPurpose, setNewApptPurpose] = useState("");
  const [newApptDays, setNewApptDays] = useState("14");

  const [showAddCareModal, setShowAddCareModal] = useState(false);
  const [newCareCategory, setNewCareCategory] = useState("diet");
  const [newCareInstruction, setNewCareInstruction] = useState("");

  const loadData = async () => {
    if (!userId) return;
    setLoading(true);
    try {
      const [medsData, adhData, apptData, careData, guideData] = await Promise.allSettled([
        api.listMedications(userId),
        api.getMedicationAdherence(userId),
        api.listAppointments(userId),
        api.listCareInstructions(userId),
        api.getGeneralGuidance(userId),
      ]);

      if (medsData.status === "fulfilled" && Array.isArray(medsData.value)) {
        setMedications(medsData.value);
      }
      if (adhData.status === "fulfilled" && adhData.value) {
        setAdherence(adhData.value);
      }
      if (apptData.status === "fulfilled" && Array.isArray(apptData.value)) {
        setAppointments(apptData.value);
      }
      if (careData.status === "fulfilled" && Array.isArray(careData.value)) {
        setCareInstructions(careData.value);
      }
      if (guideData.status === "fulfilled" && guideData.value) {
        setGeneralGuidance(guideData.value);
      }
    } catch (err) {
      console.log("Error loading care plan data:", err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [userId]);

  // Medication actions
  const handleLogMed = async (medId, status) => {
    try {
      await api.logMedication(userId, medId, status);
      const adh = await api.getMedicationAdherence(userId);
      setAdherence(adh);
      Alert.alert(
        status === "taken" ? "Dose Recorded! 💊" : "Logged as Skipped",
        `Medication marked as ${status}. Adherence rate updated.`
      );
    } catch (err) {
      Alert.alert("Log Error", err.message || "Failed to record medication status.");
    }
  };

  const handleDeactivateMed = (medId, name) => {
    Alert.alert("Remove Medication", `Stop reminders and remove ${name}?`, [
      { text: "Cancel", style: "cancel" },
      {
        text: "Remove",
        style: "destructive",
        onPress: async () => {
          try {
            await api.deleteMedication(medId);
            setMedications((prev) => prev.filter((m) => m.id !== medId));
          } catch (e) {
            Alert.alert("Error", e.message);
          }
        },
      },
    ]);
  };

  const handleSaveMedication = async () => {
    if (!newMedName.trim()) {
      Alert.alert("Missing Name", "Please enter the medication name.");
      return;
    }
    try {
      const payload = {
        user_id: userId,
        name: newMedName.trim(),
        dosage: newMedDosage.trim(),
        frequency: newMedFreq.trim(),
        times: newMedTimes.trim() || "09:00",
      };
      const res = await api.addMedication(payload);
      if (res && res.id) {
        setMedications((prev) => [...prev, res]);
        await scheduleMedicationReminders(res);
        setShowAddMedModal(false);
        setNewMedName("");
        setNewMedDosage("");
        Alert.alert("Medication Added", `Daily reminders scheduled for ${res.name} at ${res.times}.`);
      }
    } catch (err) {
      Alert.alert("Error", err.message);
    }
  };

  // Appointment actions
  const handleSaveAppointment = async () => {
    if (!newApptDoctor.trim()) {
      Alert.alert("Missing Doctor", "Please enter the doctor's name.");
      return;
    }
    try {
      const daysAhead = parseInt(newApptDays || "7", 10);
      const scheduledDate = new Date(Date.now() + daysAhead * 24 * 60 * 60 * 1000);

      const payload = {
        user_id: userId,
        doctor_name: newApptDoctor.trim(),
        hospital: newApptHospital.trim() || "City Hospital",
        purpose: newApptPurpose.trim() || "General Checkup",
        scheduled_for: scheduledDate.toISOString(),
      };
      const res = await api.addAppointment(payload);
      if (res && res.id) {
        setAppointments((prev) => [...prev, res]);
        await scheduleAppointmentReminders(res);
        setShowAddApptModal(false);
        setNewApptDoctor("");
        setNewApptPurpose("");
        Alert.alert("Appointment Scheduled", `Follow-up scheduled with ${res.doctor_name} for ${scheduledDate.toLocaleDateString("en-IN")}.`);
      }
    } catch (err) {
      Alert.alert("Error", err.message);
    }
  };

  const handleCompleteAppt = async (apptId) => {
    try {
      await api.completeAppointment(apptId);
      setAppointments((prev) => prev.filter((a) => a.id !== apptId));
      Alert.alert("Checkup Completed", "Marked appointment as completed.");
    } catch (err) {
      Alert.alert("Error", err.message);
    }
  };

  // Care instruction actions
  const handleSaveCareInstruction = async () => {
    if (!newCareInstruction.trim()) {
      Alert.alert("Missing Instruction", "Please enter the doctor's instructions.");
      return;
    }
    try {
      const payload = {
        user_id: userId,
        category: newCareCategory,
        instruction: newCareInstruction.trim(),
        source: "doctor",
      };
      const res = await api.addCareInstruction(payload);
      if (res && res.id) {
        setCareInstructions((prev) => [res, ...prev]);
        setShowAddCareModal(false);
        setNewCareInstruction("");
        Alert.alert("Instruction Saved", "Doctor's care instruction added to your daily care plan.");
      }
    } catch (err) {
      Alert.alert("Error", err.message);
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      {/* Header */}
      <View style={styles.headerRow}>
        <TouchableOpacity style={styles.backBtn} onPress={onGoBack}>
          <Text style={styles.backBtnText}>← Back</Text>
        </TouchableOpacity>
        <Text style={styles.headerTitle}>🌿 Care Plan & Medications</Text>
      </View>

      {/* Segment Tab Switcher */}
      <View style={styles.tabBar}>
        <TouchableOpacity
          style={[styles.tabBtn, activeTab === "medications" && styles.tabBtnActive]}
          onPress={() => setActiveTab("medications")}
        >
          <Text style={[styles.tabBtnText, activeTab === "medications" && styles.tabBtnTextActive]}>
            💊 Meds ({medications.length})
          </Text>
        </TouchableOpacity>

        <TouchableOpacity
          style={[styles.tabBtn, activeTab === "appointments" && styles.tabBtnActive]}
          onPress={() => setActiveTab("appointments")}
        >
          <Text style={[styles.tabBtnText, activeTab === "appointments" && styles.tabBtnTextActive]}>
            🩺 Checkups ({appointments.length})
          </Text>
        </TouchableOpacity>

        <TouchableOpacity
          style={[styles.tabBtn, activeTab === "guidance" && styles.tabBtnActive]}
          onPress={() => setActiveTab("guidance")}
        >
          <Text style={[styles.tabBtnText, activeTab === "guidance" && styles.tabBtnTextActive]}>
            📋 Diet & Advice
          </Text>
        </TouchableOpacity>
      </View>

      {/* TAB 1: MEDICATIONS & ADHERENCE */}
      {activeTab === "medications" && (
        <View>
          {/* Adherence Summary Card */}
          {adherence && (
            <View style={styles.adherenceCard}>
              <View style={styles.adherenceHeader}>
                <Text style={styles.adherenceTitle}>📊 7-Day Medication Adherence</Text>
                <Text style={styles.adherencePct}>{adherence.adherence_percent ?? 100}%</Text>
              </View>
              <View style={styles.progressBarBg}>
                <View
                  style={[
                    styles.progressBarFill,
                    {
                      width: `${Math.min(adherence.adherence_percent ?? 100, 100)}%`,
                      backgroundColor:
                        (adherence.adherence_percent ?? 100) >= 80 ? "#2ecc71" : "#f59e0b",
                    },
                  ]}
                />
              </View>
              <Text style={styles.adherenceSub}>
                Doses Taken: <Text style={{ color: "#2ecc71", fontWeight: "bold" }}>{adherence.taken}</Text> • Skipped:{" "}
                <Text style={{ color: "#e63946", fontWeight: "bold" }}>{adherence.skipped}</Text>
              </Text>
            </View>
          )}

          {/* Quick Actions Row */}
          <View style={styles.actionBtnRow}>
            <TouchableOpacity style={styles.scanPrescriptionBtn} onPress={onOpenRecords}>
              <Text style={styles.scanPrescriptionText}>📷 Scan Prescription (OCR)</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={styles.addMedBtn}
              onPress={() => setShowAddMedModal(!showAddMedModal)}
            >
              <Text style={styles.addMedBtnText}>➕ Add Medicine</Text>
            </TouchableOpacity>
          </View>

          {/* Add Medicine Inline Form */}
          {showAddMedModal && (
            <View style={styles.modalCard}>
              <Text style={styles.modalTitle}>💊 Add Prescribed Medication</Text>
              <TextInput
                style={styles.input}
                placeholder="Medicine Name (e.g. Ecosprin, Metoprolol)"
                placeholderTextColor="#778092"
                value={newMedName}
                onChangeText={setNewMedName}
              />
              <TextInput
                style={styles.input}
                placeholder="Dosage (e.g. 75mg, 500mg, 10ml)"
                placeholderTextColor="#778092"
                value={newMedDosage}
                onChangeText={setNewMedDosage}
              />
              <View style={styles.row}>
                <TextInput
                  style={[styles.input, { flex: 1, marginRight: 8 }]}
                  placeholder="Frequency (e.g. twice daily)"
                  placeholderTextColor="#778092"
                  value={newMedFreq}
                  onChangeText={setNewMedFreq}
                />
                <TextInput
                  style={[styles.input, { flex: 1 }]}
                  placeholder="Times (e.g. 09:00,21:00)"
                  placeholderTextColor="#778092"
                  value={newMedTimes}
                  onChangeText={setNewMedTimes}
                />
              </View>
              <TouchableOpacity style={styles.saveBtn} onPress={handleSaveMedication}>
                <Text style={styles.saveBtnText}>Save & Set Reminders</Text>
              </TouchableOpacity>
            </View>
          )}

          {/* Active Medications List */}
          <Text style={styles.sectionHeader}>Active Daily Prescriptions</Text>
          {loading ? (
            <ActivityIndicator color="#38bdf8" style={{ marginTop: 20 }} />
          ) : medications.length === 0 ? (
            <View style={styles.emptyCard}>
              <Text style={styles.emptyText}>No active medications scheduled.</Text>
              <Text style={styles.emptySub}>
                Upload a prescription photo to automatically extract your medications, or add them manually.
              </Text>
            </View>
          ) : (
            medications.map((med) => (
              <View key={med.id} style={styles.medCard}>
                <View style={styles.medCardHeader}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.medTitle}>
                      💊 {med.name} {med.dosage ? `(${med.dosage})` : ""}
                    </Text>
                    <Text style={styles.medSchedule}>
                      Schedule: <Text style={{ color: "#38bdf8" }}>{med.frequency || "Daily"}</Text> • Reminder Times:{" "}
                      <Text style={{ color: "#2ecc71" }}>{med.times || "09:00"}</Text>
                    </Text>
                  </View>
                  <TouchableOpacity
                    style={styles.deleteBtn}
                    onPress={() => handleDeactivateMed(med.id, med.name)}
                  >
                    <Text style={styles.deleteBtnText}>✕</Text>
                  </TouchableOpacity>
                </View>

                {/* Taken / Skipped Action Buttons */}
                <View style={styles.logActionRow}>
                  <TouchableOpacity
                    style={styles.takenBtn}
                    onPress={() => handleLogMed(med.id, "taken")}
                  >
                    <Text style={styles.takenBtnText}>✅ Taken</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    style={styles.skippedBtn}
                    onPress={() => handleLogMed(med.id, "skipped")}
                  >
                    <Text style={styles.skippedBtnText}>❌ Skipped</Text>
                  </TouchableOpacity>
                </View>
              </View>
            ))
          )}
        </View>
      )}

      {/* TAB 2: APPOINTMENTS & FOLLOW-UPS */}
      {activeTab === "appointments" && (
        <View>
          <View style={styles.actionBtnRow}>
            <TouchableOpacity
              style={styles.addMedBtn}
              onPress={() => setShowAddApptModal(!showAddApptModal)}
            >
              <Text style={styles.addMedBtnText}>➕ Schedule Checkup</Text>
            </TouchableOpacity>
            <TouchableOpacity style={styles.scanPrescriptionBtn} onPress={() => onOpenTelehealth && onOpenTelehealth()}>
              <Text style={styles.scanPrescriptionText}>👨‍⚕️ Find Doctor</Text>
            </TouchableOpacity>
          </View>

          {/* Add Appointment Modal */}
          {showAddApptModal && (
            <View style={styles.modalCard}>
              <Text style={styles.modalTitle}>🩺 Schedule Follow-up Appointment</Text>
              <TextInput
                style={styles.input}
                placeholder="Doctor Name (e.g. Dr. C. N. Manjunath)"
                placeholderTextColor="#778092"
                value={newApptDoctor}
                onChangeText={setNewApptDoctor}
              />
              <TextInput
                style={styles.input}
                placeholder="Hospital (e.g. Sri Jayadeva Institute of Cardiovascular Sciences)"
                placeholderTextColor="#778092"
                value={newApptHospital}
                onChangeText={setNewApptHospital}
              />
              <TextInput
                style={styles.input}
                placeholder="Purpose (e.g. 3-Month Echo & ECG Follow-up)"
                placeholderTextColor="#778092"
                value={newApptPurpose}
                onChangeText={setNewApptPurpose}
              />
              <TextInput
                style={styles.input}
                placeholder="Days from today (e.g. 14)"
                placeholderTextColor="#778092"
                value={newApptDays}
                onChangeText={setNewApptDays}
                keyboardType="numeric"
              />
              <TouchableOpacity style={styles.saveBtn} onPress={handleSaveAppointment}>
                <Text style={styles.saveBtnText}>Save Appointment</Text>
              </TouchableOpacity>
            </View>
          )}

          <Text style={styles.sectionHeader}>Upcoming Medical Checkups</Text>
          {loading ? (
            <ActivityIndicator color="#38bdf8" style={{ marginTop: 20 }} />
          ) : appointments.length === 0 ? (
            <View style={styles.emptyCard}>
              <Text style={styles.emptyText}>No upcoming appointments.</Text>
              <Text style={styles.emptySub}>Schedule follow-ups with your cardiologist or specialist here.</Text>
            </View>
          ) : (
            appointments.map((appt) => {
              const apptDate = new Date(appt.scheduled_for);
              return (
                <View key={appt.id} style={styles.apptCard}>
                  <View style={styles.apptHeaderRow}>
                    <Text style={styles.apptDoctor}>👨‍⚕️ {appt.doctor_name}</Text>
                    <Text style={styles.apptDate}>
                      {apptDate.toLocaleDateString("en-IN", {
                        weekday: "short",
                        day: "numeric",
                        month: "short",
                      })}
                    </Text>
                  </View>
                  <Text style={styles.apptHospital}>🏥 {appt.hospital || "City Hospital"}</Text>
                  {appt.purpose ? <Text style={styles.apptPurpose}>Purpose: {appt.purpose}</Text> : null}

                  <View style={styles.apptActionRow}>
                    <TouchableOpacity
                      style={styles.completeApptBtn}
                      onPress={() => handleCompleteAppt(appt.id)}
                    >
                      <Text style={styles.completeApptBtnText}>✅ Mark Completed</Text>
                    </TouchableOpacity>
                  </View>
                </View>
              );
            })
          )}
        </View>
      )}

      {/* TAB 3: CARE INSTRUCTIONS & GUIDANCE */}
      {activeTab === "guidance" && (
        <View>
          {/* Doctor's Specific Instructions */}
          <View style={styles.actionBtnRow}>
            <Text style={[styles.sectionHeader, { flex: 1, marginBottom: 0 }]}>Doctor's Instructions</Text>
            <TouchableOpacity
              style={styles.smallAddBtn}
              onPress={() => setShowAddCareModal(!showAddCareModal)}
            >
              <Text style={styles.smallAddBtnText}>➕ Add Instruction</Text>
            </TouchableOpacity>
          </View>

          {showAddCareModal && (
            <View style={styles.modalCard}>
              <Text style={styles.modalTitle}>📋 Record Doctor's Advice</Text>
              <View style={styles.categoryPickerRow}>
                {["diet", "exercise", "lifestyle"].map((cat) => (
                  <TouchableOpacity
                    key={cat}
                    style={[styles.catBtn, newCareCategory === cat && styles.catBtnActive]}
                    onPress={() => setNewCareCategory(cat)}
                  >
                    <Text style={[styles.catBtnText, newCareCategory === cat && styles.catBtnTextActive]}>
                      {cat === "diet" ? "🥗 Diet" : cat === "exercise" ? "🏃 Exercise" : "🧘 Lifestyle"}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>
              <TextInput
                style={[styles.input, { height: 75 }]}
                placeholder="Exact instructions given by doctor (e.g. Low sodium, walk 20 mins daily after breakfast)"
                placeholderTextColor="#778092"
                value={newCareInstruction}
                onChangeText={setNewCareInstruction}
                multiline
              />
              <TouchableOpacity style={styles.saveBtn} onPress={handleSaveCareInstruction}>
                <Text style={styles.saveBtnText}>Save Doctor Instruction</Text>
              </TouchableOpacity>
            </View>
          )}

          {careInstructions.length === 0 ? (
            <Text style={styles.emptySubText}>
              No specific doctor instructions logged yet. Type what your doctor advised above.
            </Text>
          ) : (
            careInstructions.map((ci) => (
              <View key={ci.id} style={styles.doctorInstructionCard}>
                <View style={styles.instructionBadgeRow}>
                  <Text style={styles.instructionCatBadge}>
                    {ci.category === "diet" ? "🥗 DIET" : ci.category === "exercise" ? "🏃 EXERCISE" : "🧘 LIFESTYLE"}
                  </Text>
                  <Text style={styles.instructionSource}>Source: Doctor</Text>
                </View>
                <Text style={styles.instructionBody}>"{ci.instruction}"</Text>
              </View>
            ))
          )}

          {/* WHO / ICMR Certified General Education Section */}
          <View style={styles.guidanceSection}>
            <View style={styles.guidanceHeaderRow}>
              <Text style={styles.guidanceBadge}>🟢 PUBLIC HEALTH GUIDANCE</Text>
              <Text style={styles.guidanceSource}>WHO / ICMR Standards</Text>
            </View>
            <Text style={styles.guidanceDisclaimer}>
              General educational guidelines for {generalGuidance?.known_conditions || "Cardiac & Hypertension Care"}.
              Always follow your doctor's specific prescription.
            </Text>

            {generalGuidance?.guidelines?.map((group, gIdx) => (
              <View key={gIdx} style={styles.conditionGroupCard}>
                <Text style={styles.conditionGroupTitle}>🩺 {group.condition_name}</Text>
                <Text style={styles.conditionGroupSource}>Ref: {group.source}</Text>

                {group.guidelines.map((item, iIdx) => (
                  <View key={iIdx} style={styles.guidelineItem}>
                    <Text style={styles.guidelineTopic}>• {item.topic}</Text>
                    <Text style={styles.guidelineContent}>{item.content}</Text>
                  </View>
                ))}
              </View>
            ))}
          </View>
        </View>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: {
    padding: 16,
    paddingBottom: 40,
    backgroundColor: "#0f1115",
  },
  headerRow: {
    flexDirection: "row",
    alignItems: "center",
    marginBottom: 16,
  },
  backBtn: {
    backgroundColor: "#1e222b",
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 8,
    marginRight: 12,
    borderWidth: 1,
    borderColor: "#2c313d",
  },
  backBtnText: {
    color: "#fff",
    fontSize: 14,
    fontWeight: "bold",
  },
  headerTitle: {
    fontSize: 20,
    fontWeight: "bold",
    color: "#ffffff",
  },
  tabBar: {
    flexDirection: "row",
    backgroundColor: "#161920",
    borderRadius: 12,
    padding: 4,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: "#222733",
  },
  tabBtn: {
    flex: 1,
    paddingVertical: 10,
    alignItems: "center",
    borderRadius: 8,
  },
  tabBtnActive: {
    backgroundColor: "#2a6ef5",
  },
  tabBtnText: {
    color: "#8892a0",
    fontSize: 12,
    fontWeight: "bold",
  },
  tabBtnTextActive: {
    color: "#ffffff",
  },
  adherenceCard: {
    backgroundColor: "#161920",
    borderRadius: 14,
    padding: 16,
    marginBottom: 14,
    borderWidth: 1,
    borderColor: "#222733",
  },
  adherenceHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 8,
  },
  adherenceTitle: {
    color: "#ffffff",
    fontSize: 14,
    fontWeight: "bold",
  },
  adherencePct: {
    color: "#2ecc71",
    fontSize: 18,
    fontWeight: "bold",
  },
  progressBarBg: {
    height: 8,
    backgroundColor: "#272c38",
    borderRadius: 4,
    overflow: "hidden",
    marginBottom: 8,
  },
  progressBarFill: {
    height: "100%",
    borderRadius: 4,
  },
  adherenceSub: {
    color: "#94a3b8",
    fontSize: 12,
  },
  actionBtnRow: {
    flexDirection: "row",
    gap: 10,
    marginBottom: 14,
    alignItems: "center",
  },
  scanPrescriptionBtn: {
    flex: 1,
    backgroundColor: "rgba(56, 189, 248, 0.15)",
    borderWidth: 1,
    borderColor: "#38bdf8",
    paddingVertical: 12,
    borderRadius: 10,
    alignItems: "center",
  },
  scanPrescriptionText: {
    color: "#38bdf8",
    fontSize: 13,
    fontWeight: "bold",
  },
  addMedBtn: {
    flex: 1,
    backgroundColor: "#2a6ef5",
    paddingVertical: 12,
    borderRadius: 10,
    alignItems: "center",
  },
  addMedBtnText: {
    color: "#ffffff",
    fontSize: 13,
    fontWeight: "bold",
  },
  modalCard: {
    backgroundColor: "#181d26",
    borderRadius: 12,
    padding: 14,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: "#2a3242",
  },
  modalTitle: {
    color: "#ffffff",
    fontSize: 15,
    fontWeight: "bold",
    marginBottom: 10,
  },
  input: {
    backgroundColor: "#0d0f13",
    color: "#ffffff",
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#272c38",
    fontSize: 13,
    marginBottom: 8,
  },
  row: {
    flexDirection: "row",
  },
  saveBtn: {
    backgroundColor: "#2a6ef5",
    paddingVertical: 11,
    borderRadius: 8,
    alignItems: "center",
    marginTop: 4,
  },
  saveBtnText: {
    color: "#ffffff",
    fontSize: 13,
    fontWeight: "bold",
  },
  sectionHeader: {
    fontSize: 15,
    fontWeight: "bold",
    color: "#ffffff",
    marginBottom: 10,
  },
  emptyCard: {
    backgroundColor: "#161920",
    borderRadius: 12,
    padding: 20,
    alignItems: "center",
    borderWidth: 1,
    borderColor: "#222733",
  },
  emptyText: {
    color: "#ffffff",
    fontSize: 14,
    fontWeight: "bold",
    marginBottom: 4,
  },
  emptySub: {
    color: "#8892a0",
    fontSize: 12,
    textAlign: "center",
    lineHeight: 16,
  },
  emptySubText: {
    color: "#8892a0",
    fontSize: 12,
    fontStyle: "italic",
    marginBottom: 14,
  },
  medCard: {
    backgroundColor: "#161920",
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: "#222733",
  },
  medCardHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
    marginBottom: 10,
  },
  medTitle: {
    color: "#ffffff",
    fontSize: 15,
    fontWeight: "bold",
    marginBottom: 2,
  },
  medSchedule: {
    color: "#cbd5e1",
    fontSize: 12,
  },
  deleteBtn: {
    padding: 4,
  },
  deleteBtnText: {
    color: "#64748b",
    fontSize: 14,
  },
  logActionRow: {
    flexDirection: "row",
    gap: 8,
  },
  takenBtn: {
    flex: 1,
    backgroundColor: "rgba(46, 204, 113, 0.15)",
    borderWidth: 1,
    borderColor: "#2ecc71",
    paddingVertical: 8,
    borderRadius: 8,
    alignItems: "center",
  },
  takenBtnText: {
    color: "#2ecc71",
    fontSize: 12,
    fontWeight: "bold",
  },
  skippedBtn: {
    flex: 1,
    backgroundColor: "rgba(230, 57, 70, 0.15)",
    borderWidth: 1,
    borderColor: "#e63946",
    paddingVertical: 8,
    borderRadius: 8,
    alignItems: "center",
  },
  skippedBtnText: {
    color: "#e63946",
    fontSize: 12,
    fontWeight: "bold",
  },
  apptCard: {
    backgroundColor: "#161920",
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: "#222733",
  },
  apptHeaderRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 4,
  },
  apptDoctor: {
    color: "#ffffff",
    fontSize: 15,
    fontWeight: "bold",
  },
  apptDate: {
    color: "#38bdf8",
    fontSize: 12,
    fontWeight: "bold",
  },
  apptHospital: {
    color: "#94a3b8",
    fontSize: 12,
    marginBottom: 4,
  },
  apptPurpose: {
    color: "#cbd5e1",
    fontSize: 12,
    marginBottom: 8,
  },
  apptActionRow: {
    flexDirection: "row",
    justifyContent: "flex-end",
  },
  completeApptBtn: {
    backgroundColor: "#202736",
    borderWidth: 1,
    borderColor: "#38bdf8",
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 6,
  },
  completeApptBtnText: {
    color: "#38bdf8",
    fontSize: 11,
    fontWeight: "bold",
  },
  smallAddBtn: {
    backgroundColor: "#202531",
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: "#2e3646",
  },
  smallAddBtnText: {
    color: "#38bdf8",
    fontSize: 11,
    fontWeight: "bold",
  },
  categoryPickerRow: {
    flexDirection: "row",
    gap: 8,
    marginBottom: 10,
  },
  catBtn: {
    flex: 1,
    backgroundColor: "#0d0f13",
    borderWidth: 1,
    borderColor: "#272c38",
    paddingVertical: 8,
    borderRadius: 6,
    alignItems: "center",
  },
  catBtnActive: {
    borderColor: "#2a6ef5",
    backgroundColor: "rgba(42, 110, 245, 0.2)",
  },
  catBtnText: {
    color: "#8892a0",
    fontSize: 11,
    fontWeight: "bold",
  },
  catBtnTextActive: {
    color: "#ffffff",
  },
  doctorInstructionCard: {
    backgroundColor: "#161920",
    borderRadius: 10,
    padding: 12,
    marginBottom: 10,
    borderLeftWidth: 3,
    borderLeftColor: "#2a6ef5",
  },
  instructionBadgeRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: 4,
  },
  instructionCatBadge: {
    color: "#2a6ef5",
    fontSize: 10,
    fontWeight: "bold",
  },
  instructionSource: {
    color: "#64748b",
    fontSize: 10,
  },
  instructionBody: {
    color: "#ffffff",
    fontSize: 13,
    lineHeight: 18,
  },
  guidanceSection: {
    marginTop: 18,
    backgroundColor: "rgba(46, 204, 113, 0.05)",
    borderWidth: 1,
    borderColor: "rgba(46, 204, 113, 0.3)",
    borderRadius: 14,
    padding: 14,
  },
  guidanceHeaderRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 6,
  },
  guidanceBadge: {
    color: "#2ecc71",
    fontSize: 11,
    fontWeight: "bold",
    backgroundColor: "rgba(46, 204, 113, 0.15)",
    paddingHorizontal: 6,
    paddingVertical: 3,
    borderRadius: 4,
  },
  guidanceSource: {
    color: "#94a3b8",
    fontSize: 11,
  },
  guidanceDisclaimer: {
    color: "#cbd5e1",
    fontSize: 11,
    fontStyle: "italic",
    marginBottom: 12,
    lineHeight: 16,
  },
  conditionGroupCard: {
    backgroundColor: "#141a16",
    borderRadius: 10,
    padding: 12,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: "rgba(46, 204, 113, 0.2)",
  },
  conditionGroupTitle: {
    color: "#ffffff",
    fontSize: 14,
    fontWeight: "bold",
  },
  conditionGroupSource: {
    color: "#2ecc71",
    fontSize: 11,
    marginBottom: 8,
  },
  guidelineItem: {
    marginTop: 6,
  },
  guidelineTopic: {
    color: "#6ee7b7",
    fontSize: 12,
    fontWeight: "bold",
    marginBottom: 2,
  },
  guidelineContent: {
    color: "#cbd5e1",
    fontSize: 11,
    lineHeight: 16,
  },
});
