import React, { createContext, useContext, useState, useEffect } from "react";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { LANGUAGES, TRANSLATIONS } from "./translations";

const LanguageContext = createContext({
  language: "kn", // Default to Kannada for Karnataka region
  setLanguage: () => {},
  t: (key) => key,
  languagesList: LANGUAGES,
});

const STORAGE_KEY = "golden_hour_selected_language";

export function LanguageProvider({ children }) {
  const [language, setLangState] = useState("kn"); // Default to Kannada

  useEffect(() => {
    // Load previously saved language preference
    AsyncStorage.getItem(STORAGE_KEY).then((saved) => {
      if (saved && TRANSLATIONS[saved]) {
        setLangState(saved);
      }
    });
  }, []);

  const setLanguage = async (newLang) => {
    if (TRANSLATIONS[newLang]) {
      setLangState(newLang);
      try {
        await AsyncStorage.setItem(STORAGE_KEY, newLang);
      } catch (e) {
        console.log("Could not persist language:", e);
      }
    }
  };

  /**
   * Translate key with optional parameter substitution:
   * e.g. t('welcomeUser', { name: 'Smitha' }) -> "ನಮಸ್ಕಾರ, Smitha 👋"
   */
  const t = (key, params = {}) => {
    const currentDict = TRANSLATIONS[language] || TRANSLATIONS.en;
    const fallbackDict = TRANSLATIONS.en;

    let text = currentDict[key] || fallbackDict[key] || key;

    if (params && typeof params === "object") {
      Object.keys(params).forEach((paramKey) => {
        text = text.replace(new RegExp(`\\{${paramKey}\\}`, "g"), params[paramKey]);
      });
    }

    return text;
  };

  const currentLangObj = LANGUAGES.find((l) => l.code === language) || LANGUAGES[0];

  return (
    <LanguageContext.Provider
      value={{
        language,
        setLanguage,
        t,
        languagesList: LANGUAGES,
        currentLanguageInfo: currentLangObj,
      }}
    >
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage() {
  const context = useContext(LanguageContext);
  if (!context) {
    throw new Error("useLanguage must be used within a LanguageProvider");
  }
  return context;
}
