// app/screens/HealthRecordsScreen.js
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
  Image,
  Platform,
} from "react-native";
import * as ImagePicker from "expo-image-picker";
import * as DocumentPicker from "expo-document-picker";
import { api } from "../api";
import { scheduleMedicationReminders } from "../notifications";
import { useLanguage } from "../i18n/LanguageContext";

export default function HealthRecordsScreen({
  userId,
  onGoBack,
  onOpenCarePlan,
}) {
  const { t, language } = useLanguage();
  const [records, setRecords] = useState([]);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null); // { uri, name, size, isPdf }
  const [doctorName, setDoctorName] = useState("");
  const [hospitalName, setHospitalName] = useState("");
  const [recordTitle, setRecordTitle] = useState("Doctor Prescription");
  const [latestResult, setLatestResult] = useState(null);
  const [confirmedMeds, setConfirmedMeds] = useState({});

  const fetchRecords = async () => {
    if (!userId) return;
    setLoading(true);
    try {
      const data = await api.listMedicalRecords(userId);
      if (Array.isArray(data)) {
        setRecords(data);
      }
    } catch (err) {
      console.log("Error loading medical records:", err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchRecords();
  }, [userId]);

  const handlePickImage = async (useCamera = false) => {
    try {
      let result;
      if (useCamera) {
        const { status } = await ImagePicker.requestCameraPermissionsAsync();
        if (status !== "granted") {
          Alert.alert("Permission Required", "Camera access is needed to capture prescription photos.");
          return;
        }
        result = await ImagePicker.launchCameraAsync({
          mediaTypes: ImagePicker.MediaTypeOptions.Images,
          allowsEditing: true,
          quality: 0.85,
          base64: true,
        });
      } else {
        const { status } = await ImagePicker.requestMediaLibraryPermissionsAsync();
        if (status !== "granted") {
          Alert.alert("Permission Required", "Gallery access is needed to select prescription images.");
          return;
        }
        result = await ImagePicker.launchImageLibraryAsync({
          mediaTypes: ImagePicker.MediaTypeOptions.Images,
          allowsEditing: true,
          quality: 0.85,
          base64: true,
        });
      }

      if (!result.canceled && result.assets && result.assets.length > 0) {
        const asset = result.assets[0];
        const fname = asset.fileName || asset.uri.split("/").pop() || "prescription.jpg";
        setSelectedFile({
          uri: asset.uri,
          name: fname,
          size: asset.fileSize,
          base64: asset.base64 || null,
          isPdf: false,
        });
      }
    } catch (err) {
      Alert.alert("Image Error", err.message || "Could not select photo.");
    }
  };

  const handlePickDocument = async () => {
    try {
      const result = await DocumentPicker.getDocumentAsync({
        type: ["application/pdf", "image/*", "*/*"],
        copyToCacheDirectory: true,
      });

      if (!result.canceled && result.assets && result.assets.length > 0) {
        const file = result.assets[0];
        const isPdf =
          (file.name || "").toLowerCase().endsWith(".pdf") ||
          (file.mimeType || "").includes("pdf");
        setSelectedFile({
          uri: file.uri,
          name: file.name || (isPdf ? "prescription_document.pdf" : "medical_record.jpg"),
          size: file.size,
          base64: null,
          isPdf,
        });
      }
    } catch (err) {
      Alert.alert("Document Error", err.message || "Could not pick PDF document.");
    }
  };

  const handleUploadAndOCR = async () => {
    if (!selectedFile) {
      Alert.alert("Select File", "Please take a photo, pick an image, or upload a PDF first.");
      return;
    }

    setUploading(true);
    setLatestResult(null);
    try {
      const res = await api.uploadMedicalRecord(
        userId,
        selectedFile.uri,
        selectedFile.name,
        recordTitle || "Prescription",
        doctorName || "Treating Doctor",
        hospitalName || "Hospital / Clinic",
        selectedFile.isPdf ? "lab_report" : "prescription",
        selectedFile.base64 || null
      );

      setLatestResult(res);
      setSelectedFile(null);
      fetchRecords();

      Alert.alert(
        "Prescription Processed!",
        `Extracted text from ${selectedFile.isPdf ? "PDF Document" : "Prescription Image"}. Found ${res?.suggested_medications?.length || 0} candidate medications. Review below to confirm reminders.`
      );
    } catch (err) {
      Alert.alert("Upload / OCR Error", err.message || "Failed to process prescription.");
    } finally {
      setUploading(false);
    }
  };

  const handleConfirmMedication = async (suggestion, index) => {
    try {
      const payload = {
        user_id: userId,
        record_id: latestResult?.record?.id || null,
        name: suggestion.name,
        dosage: suggestion.dosage,
        frequency: suggestion.frequency,
        times: suggestion.times || "09:00",
        notes: `Extracted from ${recordTitle || "Prescription"}`,
      };

      const added = await api.addMedication(payload);
      if (added && added.id) {
        setConfirmedMeds((prev) => ({ ...prev, [index]: true }));
        await scheduleMedicationReminders(added);
        Alert.alert(
          "Medication Scheduled! 💊",
          `${added.name} (${added.dosage || ""}) has been added to your daily schedule at ${added.times}.`
        );
      }
    } catch (err) {
      Alert.alert("Error Adding Med", err.message || "Could not save medication.");
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      {/* Header */}
      <View style={styles.headerRow}>
        <TouchableOpacity style={styles.backBtn} onPress={onGoBack}>
          <Text style={styles.backBtnText}>← Back</Text>
        </TouchableOpacity>
        <Text style={styles.headerTitle}>📋 Health Records & OCR</Text>
      </View>

      {/* Intro Safety Card */}
      <View style={styles.safetyCard}>
        <Text style={styles.safetyTitle}>🛡️ Faithful Assistant Principle</Text>
        <Text style={styles.safetyText}>
          Golden Hour+ reads doctor prescriptions to organize reminders and track compliance. We never generate synthetic medical advice — always review OCR suggestions before confirming.
        </Text>
      </View>

      {/* Prescription Upload Card */}
      <View style={styles.card}>
        <Text style={styles.cardTitle}>📤 Upload Prescription or PDF Document</Text>
        <Text style={styles.cardSub}>
          Snap a photo, pick an image from gallery, or upload a PDF report/slip to automatically extract prescribed medicines and times.
        </Text>

        <TextInput
          style={styles.input}
          placeholder="Prescription Title (e.g. Cardiology Follow-up / Lab Report)"
          placeholderTextColor="#778092"
          value={recordTitle}
          onChangeText={setRecordTitle}
        />
        <View style={styles.row}>
          <TextInput
            style={[styles.input, { flex: 1, marginRight: 8 }]}
            placeholder="Doctor Name"
            placeholderTextColor="#778092"
            value={doctorName}
            onChangeText={setDoctorName}
          />
          <TextInput
            style={[styles.input, { flex: 1 }]}
            placeholder="Hospital Name"
            placeholderTextColor="#778092"
            value={hospitalName}
            onChangeText={setHospitalName}
          />
        </View>

        {/* Selected File Preview (Image or PDF) */}
        {selectedFile && (
          <View style={styles.previewContainer}>
            {selectedFile.isPdf ? (
              <View style={styles.pdfPreviewBox}>
                <Text style={styles.pdfIcon}>📄</Text>
                <View style={{ flex: 1, marginLeft: 10 }}>
                  <Text style={styles.pdfFileName} numberOfLines={1}>
                    {selectedFile.name}
                  </Text>
                  <Text style={styles.pdfSubText}>
                    PDF Document • {selectedFile.size ? `${Math.round(selectedFile.size / 1024)} KB` : "Ready to scan"}
                  </Text>
                </View>
              </View>
            ) : (
              <Image source={{ uri: selectedFile.uri }} style={styles.previewImage} />
            )}
            <TouchableOpacity style={styles.clearImageBtn} onPress={() => setSelectedFile(null)}>
              <Text style={styles.clearImageText}>✕ Remove</Text>
            </TouchableOpacity>
          </View>
        )}

        {/* 3-Button Action Row: Camera, Gallery, and PDF */}
        <View style={styles.btnRow}>
          <TouchableOpacity style={styles.mediaBtn} onPress={() => handlePickImage(true)}>
            <Text style={styles.mediaBtnText}>📸 Camera</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.mediaBtn} onPress={() => handlePickImage(false)}>
            <Text style={styles.mediaBtnText}>🖼️ Gallery</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.mediaBtnPdf} onPress={handlePickDocument}>
            <Text style={styles.mediaBtnTextPdf}>📄 Upload PDF</Text>
          </TouchableOpacity>
        </View>

        <TouchableOpacity
          style={[styles.submitBtn, (!selectedFile || uploading) && styles.submitBtnDisabled]}
          onPress={handleUploadAndOCR}
          disabled={!selectedFile || uploading}
        >
          {uploading ? (
            <View style={styles.loadingRow}>
              <ActivityIndicator color="#fff" size="small" />
              <Text style={[styles.submitBtnText, { marginLeft: 10 }]}>Extracting Text via AI & OCR...</Text>
            </View>
          ) : (
            <Text style={styles.submitBtnText}>🔍 Scan & Extract Prescription</Text>
          )}
        </TouchableOpacity>
      </View>

      {/* Latest OCR Results & Suggested Medications */}
      {latestResult && (
        <View style={styles.resultsCard}>
          <View style={styles.badgeRow}>
            <Text style={styles.resultBadge}>✨ OCR EXTRACTION COMPLETE</Text>
            <Text style={styles.confidenceText}>Review & Confirm</Text>
          </View>

          {/* Extracted Text Preview */}
          <Text style={styles.sectionHeading}>📜 Extracted Prescription Text:</Text>
          <View style={styles.extractedTextBox}>
            <Text style={styles.extractedTextContent}>
              {latestResult.extracted_text || "No text detected in image. You can manually enter medications in the Care Plan screen."}
            </Text>
          </View>

          {/* Candidate Suggested Medications */}
          <Text style={[styles.sectionHeading, { marginTop: 14 }]}>
            💊 Detected Medications ({latestResult.suggested_medications?.length || 0}):
          </Text>

          {latestResult.suggested_medications?.length === 0 ? (
            <Text style={styles.noMedsText}>
              No specific dosage patterns (e.g. 500mg, 1-0-1) found. You can add them manually in your Care Plan.
            </Text>
          ) : (
            latestResult.suggested_medications.map((item, idx) => {
              const isConfirmed = confirmedMeds[idx];
              return (
                <View key={idx} style={styles.medSuggestionItem}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.medNameText}>
                      💊 {item.name || "Medication"} {item.dosage ? `(${item.dosage})` : ""}
                    </Text>
                    <Text style={styles.medDetailText}>
                      Frequency: <Text style={{ color: "#38bdf8" }}>{item.frequency || "As prescribed"}</Text> • Times:{" "}
                      <Text style={{ color: "#2ecc71" }}>{item.times || "09:00"}</Text>
                    </Text>
                    <Text style={styles.rawLineText}>Line: "{item.raw_line}"</Text>
                  </View>

                  <TouchableOpacity
                    style={[styles.confirmMedBtn, isConfirmed && styles.confirmedMedBtn]}
                    onPress={() => handleConfirmMedication(item, idx)}
                    disabled={isConfirmed}
                  >
                    <Text style={styles.confirmMedBtnText}>{isConfirmed ? "✅ Added" : "➕ Confirm"}</Text>
                  </TouchableOpacity>
                </View>
              );
            })
          )}

          <TouchableOpacity style={styles.jumpCarePlanBtn} onPress={onOpenCarePlan}>
            <Text style={styles.jumpCarePlanText}>📋 Open My Medications & Care Plan →</Text>
          </TouchableOpacity>
        </View>
      )}

      {/* Historical Medical Records List */}
      <View style={styles.historyCard}>
        <Text style={styles.cardTitle}>📂 Past Medical Records & Slips</Text>

        {loading ? (
          <ActivityIndicator color="#38bdf8" style={{ marginTop: 15 }} />
        ) : records.length === 0 ? (
          <Text style={styles.noHistoryText}>No past prescriptions uploaded yet.</Text>
        ) : (
          records.map((rec) => (
            <View key={rec.id} style={styles.recordItem}>
              <View style={styles.recordItemHeader}>
                <Text style={styles.recordItemTitle}>📄 {rec.title || "Prescription"}</Text>
                <Text style={styles.recordDate}>
                  {new Date(rec.uploaded_at).toLocaleDateString("en-IN", {
                    day: "numeric",
                    month: "short",
                    year: "numeric",
                  })}
                </Text>
              </View>
              {rec.doctor_name ? (
                <Text style={styles.recordSub}>
                  👨‍⚕️ {rec.doctor_name} {rec.hospital_name ? `• 🏥 ${rec.hospital_name}` : ""}
                </Text>
              ) : null}
              {rec.extracted_text ? (
                <Text style={styles.recordSnippet} numberOfLines={2}>
                  "{rec.extracted_text.replace(/\n/g, " ").trim()}"
                </Text>
              ) : null}
            </View>
          ))
        )}
      </View>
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
  safetyCard: {
    backgroundColor: "rgba(56, 189, 248, 0.08)",
    borderWidth: 1,
    borderColor: "#0284c7",
    borderRadius: 12,
    padding: 14,
    marginBottom: 16,
  },
  safetyTitle: {
    fontSize: 14,
    fontWeight: "bold",
    color: "#38bdf8",
    marginBottom: 4,
  },
  safetyText: {
    fontSize: 12,
    color: "#cbd5e1",
    lineHeight: 17,
  },
  card: {
    backgroundColor: "#161920",
    borderRadius: 14,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: "#222733",
  },
  cardTitle: {
    fontSize: 17,
    fontWeight: "bold",
    color: "#ffffff",
    marginBottom: 4,
  },
  cardSub: {
    fontSize: 13,
    color: "#8892a0",
    marginBottom: 14,
    lineHeight: 18,
  },
  input: {
    backgroundColor: "#0d0f13",
    color: "#ffffff",
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#272c38",
    fontSize: 14,
    marginBottom: 10,
  },
  row: {
    flexDirection: "row",
    marginBottom: 4,
  },
  btnRow: {
    flexDirection: "row",
    gap: 10,
    marginBottom: 14,
  },
  mediaBtn: {
    flex: 1,
    backgroundColor: "#202531",
    borderWidth: 1,
    borderColor: "#303746",
    paddingVertical: 12,
    borderRadius: 10,
    alignItems: "center",
  },
  mediaBtnText: {
    color: "#e2e8f0",
    fontSize: 12.5,
    fontWeight: "bold",
  },
  mediaBtnPdf: {
    flex: 1.1,
    backgroundColor: "#1e1e38",
    borderWidth: 1.5,
    borderColor: "#818cf8",
    paddingVertical: 12,
    borderRadius: 10,
    alignItems: "center",
  },
  mediaBtnTextPdf: {
    color: "#a5b4fc",
    fontSize: 12.5,
    fontWeight: "bold",
  },
  previewContainer: {
    position: "relative",
    marginBottom: 14,
    alignItems: "center",
    width: "100%",
  },
  pdfPreviewBox: {
    width: "100%",
    backgroundColor: "#181829",
    borderRadius: 10,
    borderWidth: 1.5,
    borderColor: "#6366f1",
    padding: 14,
    flexDirection: "row",
    alignItems: "center",
  },
  pdfIcon: {
    fontSize: 28,
  },
  pdfFileName: {
    color: "#ffffff",
    fontSize: 14,
    fontWeight: "bold",
  },
  pdfSubText: {
    color: "#a5b4fc",
    fontSize: 12,
    marginTop: 2,
  },
  previewImage: {
    width: "100%",
    height: 180,
    borderRadius: 10,
    backgroundColor: "#000",
  },
  clearImageBtn: {
    position: "absolute",
    top: 8,
    right: 8,
    backgroundColor: "rgba(0,0,0,0.75)",
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 6,
  },
  clearImageText: {
    color: "#ff6b6b",
    fontSize: 12,
    fontWeight: "bold",
  },
  submitBtn: {
    backgroundColor: "#2a6ef5",
    paddingVertical: 14,
    borderRadius: 10,
    alignItems: "center",
  },
  submitBtnDisabled: {
    backgroundColor: "#1e293b",
    opacity: 0.6,
  },
  submitBtnText: {
    color: "#ffffff",
    fontSize: 15,
    fontWeight: "bold",
  },
  loadingRow: {
    flexDirection: "row",
    alignItems: "center",
  },
  resultsCard: {
    backgroundColor: "#131b24",
    borderRadius: 14,
    padding: 16,
    marginBottom: 16,
    borderWidth: 1.5,
    borderColor: "#0284c7",
  },
  badgeRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 10,
  },
  resultBadge: {
    color: "#38bdf8",
    fontSize: 12,
    fontWeight: "bold",
    backgroundColor: "rgba(56, 189, 248, 0.15)",
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6,
  },
  confidenceText: {
    color: "#94a3b8",
    fontSize: 11,
  },
  sectionHeading: {
    fontSize: 14,
    fontWeight: "bold",
    color: "#ffffff",
    marginBottom: 6,
  },
  extractedTextBox: {
    backgroundColor: "#0d131a",
    padding: 10,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#1e293b",
    maxHeight: 120,
  },
  extractedTextContent: {
    color: "#cbd5e1",
    fontSize: 12,
    lineHeight: 17,
  },
  noMedsText: {
    color: "#94a3b8",
    fontSize: 13,
    fontStyle: "italic",
    marginTop: 6,
  },
  medSuggestionItem: {
    backgroundColor: "#1e2836",
    borderRadius: 10,
    padding: 12,
    marginTop: 8,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    borderWidth: 1,
    borderColor: "#2d3c4e",
  },
  medNameText: {
    color: "#ffffff",
    fontSize: 14,
    fontWeight: "bold",
    marginBottom: 2,
  },
  medDetailText: {
    color: "#cbd5e1",
    fontSize: 12,
  },
  rawLineText: {
    color: "#64748b",
    fontSize: 10,
    fontStyle: "italic",
    marginTop: 2,
  },
  confirmMedBtn: {
    backgroundColor: "#2a6ef5",
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 8,
    marginLeft: 8,
  },
  confirmedMedBtn: {
    backgroundColor: "#059669",
  },
  confirmMedBtnText: {
    color: "#ffffff",
    fontSize: 12,
    fontWeight: "bold",
  },
  jumpCarePlanBtn: {
    backgroundColor: "rgba(42, 110, 245, 0.2)",
    borderWidth: 1,
    borderColor: "#2a6ef5",
    borderRadius: 10,
    paddingVertical: 12,
    alignItems: "center",
    marginTop: 16,
  },
  jumpCarePlanText: {
    color: "#60a5fa",
    fontSize: 14,
    fontWeight: "bold",
  },
  historyCard: {
    backgroundColor: "#161920",
    borderRadius: 14,
    padding: 16,
    borderWidth: 1,
    borderColor: "#222733",
  },
  noHistoryText: {
    color: "#64748b",
    fontSize: 13,
    fontStyle: "italic",
    marginTop: 8,
  },
  recordItem: {
    backgroundColor: "#1e222b",
    borderRadius: 10,
    padding: 12,
    marginTop: 10,
    borderWidth: 1,
    borderColor: "#2a303c",
  },
  recordItemHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 4,
  },
  recordItemTitle: {
    color: "#ffffff",
    fontSize: 14,
    fontWeight: "bold",
  },
  recordDate: {
    color: "#94a3b8",
    fontSize: 11,
  },
  recordSub: {
    color: "#38bdf8",
    fontSize: 12,
    marginBottom: 4,
  },
  recordSnippet: {
    color: "#94a3b8",
    fontSize: 11,
    fontStyle: "italic",
  },
});
