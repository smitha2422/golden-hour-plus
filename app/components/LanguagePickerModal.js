import React from "react";
import {
  View,
  Text,
  Modal,
  TouchableOpacity,
  ScrollView,
  StyleSheet,
  Platform,
} from "react-native";
import { useLanguage } from "../i18n/LanguageContext";

export default function LanguagePickerModal({ visible, onClose }) {
  const { language, setLanguage, languagesList, t } = useLanguage();

  const handleSelect = async (code) => {
    await setLanguage(code);
    onClose();
  };

  return (
    <Modal
      visible={visible}
      transparent
      animationType="slide"
      onRequestClose={onClose}
    >
      <View style={styles.modalOverlay}>
        <View style={styles.modalContent}>
          {/* Header */}
          <View style={styles.headerRow}>
            <View>
              <Text style={styles.headerTitle}>🌐 {t("selectLanguage")}</Text>
              <Text style={styles.headerSub}>
                Karnataka & All-India Languages
              </Text>
            </View>
            <TouchableOpacity onPress={onClose} style={styles.closeBtn}>
              <Text style={styles.closeBtnText}>✕</Text>
            </TouchableOpacity>
          </View>

          {/* Languages List */}
          <ScrollView style={styles.languagesList} contentContainerStyle={{ paddingBottom: 20 }}>
            {languagesList.map((item) => {
              const isSelected = item.code === language;
              return (
                <TouchableOpacity
                  key={item.code}
                  style={[
                    styles.langCard,
                    isSelected && styles.langCardSelected,
                  ]}
                  onPress={() => handleSelect(item.code)}
                  activeOpacity={0.7}
                >
                  <Text style={styles.langFlag}>{item.flag}</Text>
                  <View style={{ flex: 1, marginLeft: 12 }}>
                    <Text
                      style={[
                        styles.langNativeName,
                        isSelected && styles.langNativeNameSelected,
                      ]}
                    >
                      {item.name}
                    </Text>
                    <Text style={styles.langEnglishName}>
                      {item.englishName} • {item.region}
                    </Text>
                  </View>
                  {isSelected && (
                    <View style={styles.selectedBadge}>
                      <Text style={styles.selectedBadgeText}>✓</Text>
                    </View>
                  )}
                </TouchableOpacity>
              );
            })}
          </ScrollView>

          {/* Bottom Close Button */}
          <TouchableOpacity style={styles.doneBtn} onPress={onClose}>
            <Text style={styles.doneBtnText}>{t("done") || "Done"}</Text>
          </TouchableOpacity>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  modalOverlay: {
    flex: 1,
    backgroundColor: "rgba(0, 0, 0, 0.75)",
    justifyContent: "flex-end",
  },
  modalContent: {
    backgroundColor: "#131722",
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    borderWidth: 1,
    borderColor: "#2a3449",
    paddingTop: 20,
    paddingHorizontal: 20,
    paddingBottom: Platform.OS === "android" ? 24 : 36,
    maxHeight: "82%",
  },
  headerRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 16,
    paddingBottom: 12,
    borderBottomWidth: 1,
    borderBottomColor: "#222a3d",
  },
  headerTitle: {
    fontSize: 19,
    fontWeight: "800",
    color: "#fff",
  },
  headerSub: {
    fontSize: 12,
    color: "#94a3b8",
    marginTop: 2,
  },
  closeBtn: {
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: "#1c2438",
    alignItems: "center",
    justifyContent: "center",
  },
  closeBtnText: {
    color: "#cbd5e1",
    fontSize: 16,
    fontWeight: "700",
  },
  languagesList: {
    marginVertical: 6,
  },
  langCard: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#1a2133",
    borderRadius: 14,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1.5,
    borderColor: "#26324b",
  },
  langCardSelected: {
    backgroundColor: "rgba(230, 57, 70, 0.15)",
    borderColor: "#e63946",
  },
  langFlag: {
    fontSize: 24,
  },
  langNativeName: {
    fontSize: 17,
    fontWeight: "800",
    color: "#f8fafc",
  },
  langNativeNameSelected: {
    color: "#ff6b78",
  },
  langEnglishName: {
    fontSize: 12,
    color: "#94a3b8",
    marginTop: 2,
  },
  selectedBadge: {
    width: 26,
    height: 26,
    borderRadius: 13,
    backgroundColor: "#e63946",
    alignItems: "center",
    justifyContent: "center",
  },
  selectedBadgeText: {
    color: "#fff",
    fontSize: 14,
    fontWeight: "900",
  },
  doneBtn: {
    backgroundColor: "#e63946",
    borderRadius: 12,
    paddingVertical: 14,
    alignItems: "center",
    marginTop: 10,
  },
  doneBtnText: {
    color: "#fff",
    fontSize: 15,
    fontWeight: "800",
  },
});
