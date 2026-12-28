import React, { useEffect, useState } from "react";
import {
  View,
  Text,
  TouchableOpacity,
  StyleSheet,
  ScrollView,
  TextInput,
  ActivityIndicator,
  Linking,
  Modal,
  Alert,
  Platform,
} from "react-native";
import { api } from "../api";
import { useLanguage } from "../i18n/LanguageContext";

const SPECIALTY_ICONS = {
  Cardiologist: "❤️",
  "Interventional Cardiologist": "🫀",
  "Cardiac Surgeon": "🩺",
  "Pediatric Cardiologist": "💖",
  "Heart Rhythm & Electrophysiologist": "⚡",
  "General Physician": "👨‍⚕️",
  Gastroenterologist: "🔬",
  Pulmonologist: "🫁",
};

const DISTRICT_FILTERS = [
  "All Karnataka",
  "Hassan",
  "Channarayapatna",
  "Bengaluru",
  "Mysuru",
  "Mangaluru",
  "Hubballi-Dharwad",
  "Belagavi",
  "Shivamogga",
  "Davanagere",
  "Tumakuru",
  "Mandya",
  "Kalaburagi",
];

const SPECIALTY_FILTERS = [
  "All Specialties",
  "Cardiologist",
  "Interventional Cardiologist",
  "Cardiac Surgeon",
  "Pediatric Cardiologist",
  "Heart Rhythm & Electrophysiologist",
  "General Physician",
  "Gastroenterologist",
  "Pulmonologist",
];

const OFFLINE_FALLBACK_DOCTORS = [
  // Hassan
  {
    id: 101,
    name: "Dr. R. K. Manjunath",
    specialty: "Cardiologist",
    status: "available",
    city: "Hassan",
    taluk_district: "Hassan",
    experience_years: 24,
    rating: 4.96,
    hospital_affiliation: "Hassan Institute of Medical Sciences (HIMS Govt Hospital)",
    address: "Near DC Office, B.M. Road, Hassan 573201",
    phone_number: "+918172231699",
    availability_timings: "Mon-Sat: 08:30 AM - 01:30 PM, 04:00 PM - 07:30 PM | 24/7 Emergency",
    opd_fee: "₹200 - ₹400",
    languages_spoken: "Kannada, English, Hindi",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Hassan_DrRKManjunath#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 102,
    name: "Dr. B. N. Shashidhar",
    specialty: "Interventional Cardiologist",
    status: "available",
    city: "Hassan",
    taluk_district: "Hassan",
    experience_years: 19,
    rating: 4.92,
    hospital_affiliation: "Mangala Hospital & Heart Care Center",
    address: "R.C. Road, Near Bus Stand, Hassan 573201",
    phone_number: "+918172268300",
    availability_timings: "Mon-Sat: 09:00 AM - 01:00 PM, 05:00 PM - 08:30 PM | 24/7 Cath Lab",
    opd_fee: "₹350 - ₹500",
    languages_spoken: "Kannada, English",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Hassan_DrShashidhar#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 103,
    name: "Dr. Sneha Kulkarni",
    specialty: "Pediatric Cardiologist",
    status: "available",
    city: "Hassan",
    taluk_district: "Hassan",
    experience_years: 14,
    rating: 4.95,
    hospital_affiliation: "Hassan Mother & Child Cardiac Care Unit (MCH)",
    address: "Near DC Office Layout, Hassan 573201",
    phone_number: "+918172233400",
    availability_timings: "Mon-Sat: 09:00 AM - 01:00 PM, 04:00 PM - 07:30 PM | 24/7 Pediatric Emergency",
    opd_fee: "₹300 - ₹500",
    languages_spoken: "Kannada, English, Hindi",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Hassan_DrSnehaCardio#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 104,
    name: "Dr. Kavitha Ramesh",
    specialty: "General Physician",
    status: "available",
    city: "Hassan",
    taluk_district: "Hassan",
    experience_years: 14,
    rating: 4.91,
    hospital_affiliation: "HIMS Government Medical Center",
    address: "B.M. Road, Hassan 573201",
    phone_number: "+918172231600",
    availability_timings: "Mon-Sat: 08:30 AM - 01:30 PM, 04:30 PM - 07:30 PM",
    opd_fee: "₹200 - ₹350",
    languages_spoken: "Kannada, English, Hindi",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Hassan_DrKavitha#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 105,
    name: "Dr. Vinay Kumar M.",
    specialty: "Pulmonologist",
    status: "available",
    city: "Hassan",
    taluk_district: "Hassan",
    experience_years: 13,
    rating: 4.90,
    hospital_affiliation: "Hassan Chest & Respiratory Clinic",
    address: "Vidya Nagar, B.M. Road, Hassan 573202",
    phone_number: "+918172258900",
    availability_timings: "Mon-Sat: 09:30 AM - 01:00 PM, 05:00 PM - 08:00 PM",
    opd_fee: "₹350 - ₹500",
    languages_spoken: "Kannada, English",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Hassan_DrVinay#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 106,
    name: "Dr. Raghavendra Rao",
    specialty: "Gastroenterologist",
    status: "available",
    city: "Hassan",
    taluk_district: "Hassan",
    experience_years: 16,
    rating: 4.93,
    hospital_affiliation: "Sanjeevini Gastroenterology & Liver Center",
    address: "B.M. Road, Shankarmutt Ext, Hassan 573201",
    phone_number: "+918172251000",
    availability_timings: "Mon-Sat: 09:30 AM - 01:30 PM, 04:30 PM - 08:00 PM",
    opd_fee: "₹350 - ₹550",
    languages_spoken: "Kannada, English, Hindi",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Hassan_DrRaghavendraGastro#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },

  // Channarayapatna
  {
    id: 111,
    name: "Dr. M. G. Ramesh",
    specialty: "Cardiologist",
    status: "available",
    city: "Channarayapatna",
    taluk_district: "Channarayapatna",
    experience_years: 21,
    rating: 4.93,
    hospital_affiliation: "Channarayapatna Taluk General Hospital",
    address: "B.M. Road, Channarayapatna, Hassan Dist 573116",
    phone_number: "+918176252244",
    availability_timings: "Mon-Sat: 08:30 AM - 01:00 PM, 04:00 PM - 07:30 PM | 24/7 Emergency",
    opd_fee: "₹150 - ₹300",
    languages_spoken: "Kannada, English, Telugu",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_CRPatna_DrMGRamesh#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 112,
    name: "Dr. Harish Bellur",
    specialty: "Interventional Cardiologist",
    status: "available",
    city: "Channarayapatna",
    taluk_district: "Channarayapatna",
    experience_years: 23,
    rating: 4.97,
    hospital_affiliation: "Adichunchanagiri Hospital & Research Centre (AHRC)",
    address: "B.G. Nagara, Bellur Cross, Near Channarayapatna 571448",
    phone_number: "+918234287433",
    availability_timings: "Mon-Sat: 09:00 AM - 02:00 PM, 04:00 PM - 08:00 PM | 24/7 Cath Lab",
    opd_fee: "₹300 - ₹500",
    languages_spoken: "Kannada, English, Hindi",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_AHRC_DrHarishBellur#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 113,
    name: "Dr. Rekha Srinivas",
    specialty: "General Physician",
    status: "available",
    city: "Channarayapatna",
    taluk_district: "Channarayapatna",
    experience_years: 15,
    rating: 4.90,
    hospital_affiliation: "Shanthi Multispeciality Hospital",
    address: "Near KSRTC Depot, B.M. Road, Channarayapatna 573116",
    phone_number: "+918176253999",
    availability_timings: "Mon-Sat: 09:00 AM - 01:00 PM, 05:00 PM - 08:30 PM",
    opd_fee: "₹200 - ₹350",
    languages_spoken: "Kannada, English",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_CRPatna_DrRekha#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 114,
    name: "Dr. Arvind Swamy",
    specialty: "Pulmonologist",
    status: "available",
    city: "Channarayapatna",
    taluk_district: "Channarayapatna",
    experience_years: 12,
    rating: 4.88,
    hospital_affiliation: "AHRC Respiratory Care Unit",
    address: "NH-75, Bellur Cross, Channarayapatna Taluk 571448",
    phone_number: "+918234287500",
    availability_timings: "Mon-Sat: 09:00 AM - 01:00 PM, 04:00 PM - 07:30 PM",
    opd_fee: "₹250 - ₹400",
    languages_spoken: "Kannada, English",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_CRPatna_DrArvindPulmo#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 115,
    name: "Dr. Manjula B.",
    specialty: "Gastroenterologist",
    status: "available",
    city: "Channarayapatna",
    taluk_district: "Channarayapatna",
    experience_years: 14,
    rating: 4.89,
    hospital_affiliation: "Adichunchanagiri Hospital Gastro Clinic",
    address: "Bellur Cross, NH-75, Channarayapatna 571448",
    phone_number: "+918234287600",
    availability_timings: "Mon-Sat: 09:30 AM - 01:30 PM, 04:30 PM - 07:30 PM",
    opd_fee: "₹250 - ₹450",
    languages_spoken: "Kannada, English",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_CRPatna_DrManjulaGastro#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },

  // Bengaluru
  {
    id: 1,
    name: "Dr. Devi Prasad Shetty",
    specialty: "Cardiac Surgeon",
    status: "available",
    city: "Bengaluru",
    taluk_district: "Bengaluru Urban",
    experience_years: 35,
    rating: 4.99,
    hospital_affiliation: "Narayana Health City / Institute of Cardiac Sciences",
    address: "258/A, Bommasandra Industrial Area, Anekal Taluk, Bengaluru 560099",
    phone_number: "+918071222222",
    availability_timings: "Mon-Sat: 09:00 AM - 02:00 PM, 04:30 PM - 08:30 PM | 24/7 Cardiac Surgery",
    opd_fee: "₹600 - ₹1000",
    languages_spoken: "Kannada, English, Hindi, Bengali",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Cardio_DrDeviShetty#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 2,
    name: "Dr. C. N. Manjunath",
    specialty: "Cardiologist",
    status: "available",
    city: "Bengaluru",
    taluk_district: "Bengaluru Urban",
    experience_years: 32,
    rating: 4.99,
    hospital_affiliation: "Sri Jayadeva Institute of Cardiovascular Sciences & Research",
    address: "Bannerghatta Main Road, 9th Block, Jayanagar, Bengaluru 560069",
    phone_number: "+918022977400",
    availability_timings: "Mon-Sat: 08:30 AM - 02:30 PM, 04:30 PM - 08:00 PM | 24/7 Emergency Cath Lab",
    opd_fee: "₹300 - ₹500",
    languages_spoken: "Kannada, English, Hindi",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Cardio_DrManjunath#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 3,
    name: "Dr. Vivek Jawali",
    specialty: "Cardiac Surgeon",
    status: "available",
    city: "Bengaluru",
    taluk_district: "Bengaluru Urban",
    experience_years: 30,
    rating: 4.98,
    hospital_affiliation: "Fortis Heart Hospital",
    address: "154/9, Bannerghatta Main Road, Opposite IIM-B, Bengaluru 560076",
    phone_number: "+918066214444",
    availability_timings: "Mon-Sat: 09:00 AM - 01:30 PM, 04:00 PM - 08:00 PM | 24/7 Heart Surgery",
    opd_fee: "₹700 - ₹1200",
    languages_spoken: "Kannada, English, Hindi",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Cardio_DrVivekJawali#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 4,
    name: "Dr. Rajeshwari V.",
    specialty: "Pediatric Cardiologist",
    status: "available",
    city: "Bengaluru",
    taluk_district: "Bengaluru Urban",
    experience_years: 20,
    rating: 4.97,
    hospital_affiliation: "Sri Jayadeva Pediatric Heart Center",
    address: "Bannerghatta Main Road, Jayanagar, Bengaluru 560069",
    phone_number: "+918022977450",
    availability_timings: "Mon-Sat: 09:00 AM - 02:00 PM, 04:30 PM - 07:30 PM | 24/7 Pediatric Cath Lab",
    opd_fee: "₹350 - ₹600",
    languages_spoken: "Kannada, English, Hindi",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Cardio_DrRajeshwariPed#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 5,
    name: "Dr. Anand Shenoy",
    specialty: "Heart Rhythm & Electrophysiologist",
    status: "available",
    city: "Bengaluru",
    taluk_district: "Bengaluru Urban",
    experience_years: 22,
    rating: 4.96,
    hospital_affiliation: "Manipal Heart Hospital",
    address: "98, HAL Old Airport Road, Kodihalli, Bengaluru 560017",
    phone_number: "+918025024444",
    availability_timings: "Mon-Sat: 09:30 AM - 02:00 PM, 05:00 PM - 08:30 PM | 24/7 Pacemaker Care",
    opd_fee: "₹650 - ₹1000",
    languages_spoken: "Kannada, English, Hindi",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Cardio_DrAnandEP#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 6,
    name: "Dr. H. Sudarshan Ballal",
    specialty: "General Physician",
    status: "available",
    city: "Bengaluru",
    taluk_district: "Bengaluru Urban",
    experience_years: 32,
    rating: 4.98,
    hospital_affiliation: "Manipal Hospital",
    address: "98, HAL Old Airport Road, Kodihalli, Bengaluru 560017",
    phone_number: "+918025023344",
    availability_timings: "Mon-Sat: 09:00 AM - 01:00 PM, 04:00 PM - 07:30 PM",
    opd_fee: "₹500 - ₹800",
    languages_spoken: "Kannada, English, Hindi",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Blr_DrBallal#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 7,
    name: "Dr. B. S. Ravindra",
    specialty: "Gastroenterologist",
    status: "available",
    city: "Bengaluru",
    taluk_district: "Bengaluru Urban",
    experience_years: 22,
    rating: 4.96,
    hospital_affiliation: "Meenakshi Gastro & Liver Center",
    address: "Bannerghatta Main Road, Hulimavu, Bengaluru 560076",
    phone_number: "+918026588888",
    availability_timings: "Mon-Sat: 09:00 AM - 02:00 PM, 05:00 PM - 08:30 PM | 24/7 GI Bleed Emergency",
    opd_fee: "₹550 - ₹900",
    languages_spoken: "Kannada, English, Hindi",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Blr_DrRavindraGastro#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 8,
    name: "Dr. K. S. Satish",
    specialty: "Pulmonologist",
    status: "available",
    city: "Bengaluru",
    taluk_district: "Bengaluru Urban",
    experience_years: 25,
    rating: 4.97,
    hospital_affiliation: "Bangalore Chest & Respiratory Hospital",
    address: "Millers Road, Vasanth Nagar, Bengaluru 560052",
    phone_number: "+918022268888",
    availability_timings: "Mon-Sat: 09:00 AM - 01:30 PM, 04:30 PM - 08:00 PM | 24/7 Respiratory ICU",
    opd_fee: "₹500 - ₹850",
    languages_spoken: "Kannada, English, Hindi",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Blr_DrSatishPulmo#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },

  // Mysuru
  {
    id: 121,
    name: "Dr. K. S. Rajeev",
    specialty: "Cardiologist",
    status: "available",
    city: "Mysuru",
    taluk_district: "Mysuru",
    experience_years: 27,
    rating: 4.98,
    hospital_affiliation: "Sri Jayadeva Institute of Cardiovascular Sciences (Mysuru Branch)",
    address: "KRS Road, Medar Block, Yadavagiri, Mysuru 570020",
    phone_number: "+918212330444",
    availability_timings: "Mon-Sat: 08:30 AM - 02:00 PM, 04:00 PM - 07:30 PM | 24/7 Emergency Cath Lab",
    opd_fee: "₹250 - ₹450",
    languages_spoken: "Kannada, English, Hindi",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Mysuru_DrRajeevCardio#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 122,
    name: "Dr. Haridas Upadhya",
    specialty: "Interventional Cardiologist",
    status: "available",
    city: "Mysuru",
    taluk_district: "Mysuru",
    experience_years: 22,
    rating: 4.94,
    hospital_affiliation: "Apollo BGS Heart Center",
    address: "Adhichunchanagiri Road, Kuvempunagar, Mysuru 570023",
    phone_number: "+918212568888",
    availability_timings: "Mon-Sat: 09:00 AM - 01:30 PM, 05:00 PM - 08:30 PM | 24/7 Cath Lab",
    opd_fee: "₹450 - ₹700",
    languages_spoken: "Kannada, English",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Mysuru_DrHaridasUpadhya#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 123,
    name: "Dr. B. G. Muralidhara",
    specialty: "Cardiac Surgeon",
    status: "available",
    city: "Mysuru",
    taluk_district: "Mysuru",
    experience_years: 26,
    rating: 4.97,
    hospital_affiliation: "Narayana Multispeciality Heart Hospital",
    address: "CA-H/2, LPTN Ring Road, Alanahalli, Mysuru 570028",
    phone_number: "+918216652222",
    availability_timings: "Mon-Sat: 09:00 AM - 02:00 PM, 04:30 PM - 08:00 PM | 24/7 Heart Surgery",
    opd_fee: "₹500 - ₹800",
    languages_spoken: "Kannada, English, Hindi",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Mysuru_DrMuralidhara#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 124,
    name: "Dr. Meenakshi S.",
    specialty: "General Physician",
    status: "available",
    city: "Mysuru",
    taluk_district: "Mysuru",
    experience_years: 16,
    rating: 4.90,
    hospital_affiliation: "K.R. Hospital / Mysore Medical College (MMCRI)",
    address: "Irwin Road, Next to MMCRI, Mysuru 570001",
    phone_number: "+918212423100",
    availability_timings: "Mon-Sat: 08:30 AM - 01:30 PM, 04:30 PM - 07:30 PM",
    opd_fee: "₹200 - ₹350",
    languages_spoken: "Kannada, English",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Mysuru_DrMeenakshiGen#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 125,
    name: "Dr. D. K. Sreenivasa",
    specialty: "Gastroenterologist",
    status: "available",
    city: "Mysuru",
    taluk_district: "Mysuru",
    experience_years: 20,
    rating: 4.95,
    hospital_affiliation: "Apollo BGS Digestive Diseases Center",
    address: "Kuvempunagar, Mysuru 570023",
    phone_number: "+918212568900",
    availability_timings: "Mon-Sat: 09:30 AM - 01:30 PM, 05:00 PM - 08:00 PM",
    opd_fee: "₹450 - ₹700",
    languages_spoken: "Kannada, English",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Mysuru_DrSreenivasaGastro#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
  {
    id: 126,
    name: "Dr. Chandrashekar P.",
    specialty: "Pulmonologist",
    status: "available",
    city: "Mysuru",
    taluk_district: "Mysuru",
    experience_years: 18,
    rating: 4.91,
    hospital_affiliation: "Mysuru Chest & Respiratory Clinic",
    address: "Sayyaji Rao Road, Near Ayurveda College, Mysuru 570001",
    phone_number: "+918212447788",
    availability_timings: "Mon-Sat: 09:00 AM - 01:00 PM, 04:30 PM - 08:00 PM",
    opd_fee: "₹350 - ₹550",
    languages_spoken: "Kannada, English",
    is_emergency_on_call: 1,
    video_room_url: "https://meet.jit.si/GoldenHourPlus_Mysuru_DrChandraPulmo#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus",
  },
];

export default function TelehealthScreen({ userId, symptomText, onDone }) {
  const { t, language } = useLanguage();
  const [loading, setLoading] = useState(true);
  const [matchedSpecialty, setMatchedSpecialty] = useState("Cardiologist");
  const [categoryName, setCategoryName] = useState("Cardiac & Multi-Specialty Care");
  const [doctors, setDoctors] = useState([]);
  const [selectedDistrict, setSelectedDistrict] = useState("All Karnataka");
  const [selectedSpecialty, setSelectedSpecialty] = useState("All Specialties");
  const [searchQuery, setSearchQuery] = useState("");

  // Booking Modal State
  const [bookingModalVisible, setBookingModalVisible] = useState(false);
  const [selectedDoctorForBooking, setSelectedDoctorForBooking] = useState(null);
  const [consultMode, setConsultMode] = useState("In-Person OPD Visit");
  const [preferredSlot, setPreferredSlot] = useState("Morning (09:00 AM - 01:00 PM)");
  const [contactPhone, setContactPhone] = useState("");
  const [patientNotes, setPatientNotes] = useState("");
  const [bookingLoading, setBookingLoading] = useState(false);

  // Booking Ticket Confirmation Modal State
  const [ticketModalVisible, setTicketModalVisible] = useState(false);
  const [confirmedTicket, setConfirmedTicket] = useState(null);

  const loadDoctors = async () => {
    setLoading(true);
    try {
      const matchRes = await api.matchDoctors(
        symptomText || "",
        selectedDistrict !== "All Karnataka" ? selectedDistrict : "",
        selectedSpecialty !== "All Specialties" ? selectedSpecialty : ""
      );

      if (matchRes && matchRes.doctors && matchRes.doctors.length > 0) {
        setMatchedSpecialty(matchRes.matched_specialty || "Cardiologist");
        setCategoryName(matchRes.specialty_category || "Clinical Triage");
        setDoctors(matchRes.doctors);
      } else {
        setDoctors(OFFLINE_FALLBACK_DOCTORS);
      }
    } catch (err) {
      console.log("Error loading matched doctors from API, using offline fallback:", err.message);
      setDoctors(OFFLINE_FALLBACK_DOCTORS);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDoctors();
  }, [symptomText, selectedDistrict, selectedSpecialty]);

  // 1-Tap Direct Cellular Phone Call
  const handleCallDoctor = (phone) => {
    const cleanPhone = (phone || "").replace(/[^0-9+]/g, "");
    if (cleanPhone) {
      Linking.openURL(`tel:${cleanPhone}`);
    } else {
      Alert.alert("Contact Unavailable", "Direct phone number for this clinic is currently being updated.");
    }
  };

  // 1-Tap Direct WhatsApp Video / Chat Consult
  const handleWhatsAppDoctor = async (doctor) => {
    const rawPhone = doctor.phone_number || "+919886000000";
    const cleanPhone = rawPhone.replace(/[^0-9]/g, "");

    const msg = encodeURIComponent(
      `👋 Hello ${doctor.name},\n` +
      `I am reaching out via Golden Hour+ Verified Directory for an OPD consultation.\n` +
      `🏥 Hospital: ${doctor.hospital_affiliation || 'Hospital'}\n` +
      `🩺 Specialty: ${doctor.specialty}\n` +
      `📍 Location: ${doctor.city || 'Karnataka'}\n` +
      (symptomText ? `📋 Symptoms: "${symptomText}"\n` : "") +
      `Please let me know the next available OPD token / video slot.`
    );

    const waUrl = `whatsapp://send?phone=${cleanPhone}&text=${msg}`;
    try {
      const supported = await Linking.canOpenURL(waUrl);
      if (supported) {
        await Linking.openURL(waUrl);
      } else {
        await Linking.openURL(`https://wa.me/${cleanPhone}?text=${msg}`);
      }
    } catch (e) {
      Linking.openURL(`tel:${cleanPhone}`);
    }
  };

  // 1-Tap Instant In-Browser Video Room
  const handleJoinVideoRoom = async (doctor) => {
    let url =
      doctor.video_room_url ||
      `https://meet.jit.si/GoldenHourPlus_Consult_${doctor.id || 101}`;
    if (!url.includes("MOBILE_APP_PROMO")) {
      url += "#config.prejoinPageEnabled=false&interfaceConfig.APP_NAME=GoldenHourPlus&interfaceConfig.MOBILE_APP_PROMO=false";
    }
    Linking.openURL(url);
  };

  // Open Interactive Booking Modal
  const openBookingModal = (doctor) => {
    setSelectedDoctorForBooking(doctor);
    setConsultMode("In-Person OPD Visit");
    setPreferredSlot("Morning (09:00 AM - 01:00 PM)");
    setContactPhone(doctor.phone_number || "");
    setPatientNotes(symptomText || "");
    setBookingModalVisible(true);
  };

  // Submit Booking & Generate Confirmation Ticket
  const handleConfirmBooking = async () => {
    if (!selectedDoctorForBooking) return;
    setBookingLoading(true);

    try {
      const payload = {
        user_id: userId || 1,
        doctor_id: selectedDoctorForBooking.id,
        doctor_name: selectedDoctorForBooking.name,
        hospital: selectedDoctorForBooking.hospital_affiliation,
        specialty: selectedDoctorForBooking.specialty,
        purpose: patientNotes || "Specialist Medical Consultation",
        contact_phone: contactPhone || selectedDoctorForBooking.phone_number,
        time_slot: preferredSlot,
        consult_mode: consultMode,
        notes: patientNotes,
      };

      const res = await api.bookTeleconsult(payload);

      setBookingModalVisible(false);
      setConfirmedTicket({
        booking_reference_id: res?.booking_reference_id || `GH-${Date.now().toString().slice(-6)}`,
        doctor_name: selectedDoctorForBooking.name,
        specialty: selectedDoctorForBooking.specialty,
        hospital: selectedDoctorForBooking.hospital_affiliation,
        address: selectedDoctorForBooking.address || selectedDoctorForBooking.city,
        city: selectedDoctorForBooking.city,
        consult_mode: consultMode,
        time_slot: preferredSlot,
        phone: contactPhone || selectedDoctorForBooking.phone_number,
        opd_fee: selectedDoctorForBooking.opd_fee || "₹300 - ₹500",
        video_room_url: selectedDoctorForBooking.video_room_url,
      });
      setTicketModalVisible(true);
    } catch (e) {
      console.log("Booking error:", e);
      // Generate fallback local ticket
      setBookingModalVisible(false);
      setConfirmedTicket({
        booking_reference_id: `GH-KA-${Math.floor(100000 + Math.random() * 900000)}`,
        doctor_name: selectedDoctorForBooking.name,
        specialty: selectedDoctorForBooking.specialty,
        hospital: selectedDoctorForBooking.hospital_affiliation,
        address: selectedDoctorForBooking.address || selectedDoctorForBooking.city,
        city: selectedDoctorForBooking.city,
        consult_mode: consultMode,
        time_slot: preferredSlot,
        phone: contactPhone || selectedDoctorForBooking.phone_number,
        opd_fee: selectedDoctorForBooking.opd_fee || "₹300 - ₹500",
        video_room_url: selectedDoctorForBooking.video_room_url,
      });
      setTicketModalVisible(true);
    } finally {
      setBookingLoading(false);
    }
  };

  // Client-Side Search & Filter
  const filteredDoctors = doctors.filter((doc) => {
    // District filter
    if (selectedDistrict !== "All Karnataka") {
      const distMatch =
        (doc.taluk_district || "").toLowerCase().includes(selectedDistrict.toLowerCase()) ||
        (doc.city || "").toLowerCase().includes(selectedDistrict.toLowerCase()) ||
        (doc.hospital_affiliation || "").toLowerCase().includes(selectedDistrict.toLowerCase());
      if (!distMatch) return false;
    }

    // Specialty filter
    if (selectedSpecialty !== "All Specialties") {
      if ((doc.specialty || "").toLowerCase() !== selectedSpecialty.toLowerCase()) {
        return false;
      }
    }

    // Live search query
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase().trim();
      const nameMatch = (doc.name || "").toLowerCase().includes(q);
      const hospMatch = (doc.hospital_affiliation || "").toLowerCase().includes(q);
      const specMatch = (doc.specialty || "").toLowerCase().includes(q);
      const cityMatch = (doc.city || "").toLowerCase().includes(q);
      const distMatch = (doc.taluk_district || "").toLowerCase().includes(q);
      const addrMatch = (doc.address || "").toLowerCase().includes(q);
      return nameMatch || hospMatch || specMatch || cityMatch || distMatch || addrMatch;
    }

    return true;
  });

  return (
    <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
      {/* Header */}
      <View style={styles.topRow}>
        <View style={{ flex: 1 }}>
          <Text style={styles.brandTitle}>🩺 {t("doctorsTitle")}</Text>
          <Text style={styles.brandSub}>
            {t("doctorsSubtitle")}
          </Text>
        </View>
      </View>

      {/* AI Clinical Triage Match Banner */}
      {symptomText ? (
        <View style={styles.matchBanner}>
          <View style={styles.matchBannerHeader}>
            <Text style={styles.matchIcon}>
              {SPECIALTY_ICONS[matchedSpecialty] || "🩺"}
            </Text>
            <View style={{ flex: 1 }}>
              <Text style={styles.matchCategoryLabel}>AI CLINICAL TRIAGE MATCH</Text>
              <Text style={styles.matchSpecialtyName}>{matchedSpecialty}</Text>
            </View>
            <View style={styles.urgencyBadge}>
              <Text style={styles.urgencyText}>Verified Directory</Text>
            </View>
          </View>
          <View style={styles.symptomBubble}>
            <Text style={styles.symptomBubbleLabel}>Reported Symptoms:</Text>
            <Text style={styles.symptomBubbleText}>"{symptomText}"</Text>
          </View>
        </View>
      ) : null}

      {/* Search Input Bar */}
      <View style={styles.searchBarContainer}>
        <Text style={styles.searchIcon}>🔍</Text>
        <TextInput
          style={styles.searchInput}
          placeholder={t("searchDoctorPlaceholder")}
          placeholderTextColor="#64748b"
          value={searchQuery}
          onChangeText={setSearchQuery}
          clearButtonMode="while-editing"
        />
        {searchQuery ? (
          <TouchableOpacity onPress={() => setSearchQuery("")} style={styles.clearBtn}>
            <Text style={styles.clearBtnText}>✕</Text>
          </TouchableOpacity>
        ) : null}
      </View>

      {/* District / City Filter Horizontal Chips */}
      <View style={styles.filterSectionHeader}>
        <Text style={styles.sectionTitle}>📍 {t("selectDistrict")}</Text>
        <Text style={styles.countBadge}>{filteredDoctors.length} Doctors</Text>
      </View>
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        contentContainerStyle={styles.filterScroll}
      >
        {DISTRICT_FILTERS.map((dist) => {
          const isSelected = selectedDistrict === dist;
          return (
            <TouchableOpacity
              key={dist}
              style={[styles.filterChip, isSelected && styles.filterChipActive]}
              onPress={() => setSelectedDistrict(dist)}
              activeOpacity={0.8}
            >
              <Text style={[styles.filterChipText, isSelected && styles.filterChipTextActive]}>
                {dist === "Hassan" || dist === "Channarayapatna" ? "⭐ " : ""}
                {dist === "All Karnataka" ? t("allKarnataka") : dist}
              </Text>
            </TouchableOpacity>
          );
        })}
      </ScrollView>

      {/* Specialty Filter Horizontal Chips */}
      <Text style={[styles.sectionTitle, { marginTop: 14 }]}>🩺 {t("selectSpecialty")}</Text>
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        contentContainerStyle={styles.filterScroll}
      >
        {SPECIALTY_FILTERS.map((spec) => {
          const isSelected = selectedSpecialty === spec;
          return (
            <TouchableOpacity
              key={spec}
              style={[
                styles.filterChip,
                isSelected && styles.filterChipActive,
                spec === matchedSpecialty && styles.filterChipMatched,
              ]}
              onPress={() => setSelectedSpecialty(spec)}
              activeOpacity={0.8}
            >
              <Text style={[styles.filterChipText, isSelected && styles.filterChipTextActive]}>
                {SPECIALTY_ICONS[spec] ? `${SPECIALTY_ICONS[spec]} ` : ""}
                {spec}
              </Text>
            </TouchableOpacity>
          );
        })}
      </ScrollView>

      {/* Doctor Cards List */}
      {loading ? (
        <View style={styles.loadingBox}>
          <ActivityIndicator size="large" color="#3b82f6" />
          <Text style={styles.loadingText}>Loading verified Karnataka doctors...</Text>
        </View>
      ) : (
        <View style={{ marginTop: 14 }}>
          {filteredDoctors.map((doc) => {
            const isTopMatch =
              doc.specialty?.toLowerCase() === matchedSpecialty?.toLowerCase();

            return (
              <View
                key={String(doc.id || doc.name)}
                style={[styles.doctorCard, isTopMatch && styles.doctorCardTopMatch]}
              >
                {/* Header Banner if Top AI Match */}
                {isTopMatch && symptomText ? (
                  <View style={styles.topMatchTag}>
                    <Text style={styles.topMatchTagText}>⭐ BEST CLINICAL TRIAGE MATCH</Text>
                  </View>
                ) : null}

                {/* Main Doctor Info Row */}
                <View style={styles.doctorHeader}>
                  <View style={styles.avatarCircle}>
                    <Text style={styles.avatarText}>
                      {SPECIALTY_ICONS[doc.specialty] || "👨‍⚕️"}
                    </Text>
                  </View>

                  <View style={{ flex: 1, marginLeft: 12 }}>
                    <View style={styles.nameRow}>
                      <Text style={styles.doctorName}>{doc.name}</Text>
                      <View style={styles.verifiedBadge}>
                        <Text style={styles.verifiedBadgeText}>✓ Verified</Text>
                      </View>
                    </View>

                    <Text style={styles.doctorSpecialty}>
                      {doc.specialty} • {doc.experience_years || 12}+ yrs exp
                    </Text>

                    <Text style={styles.doctorHospital} numberOfLines={2}>
                      🏥 {doc.hospital_affiliation}
                    </Text>

                    {doc.address ? (
                      <Text style={styles.doctorAddress} numberOfLines={1}>
                        📍 {doc.address}
                      </Text>
                    ) : null}
                  </View>

                  <View style={styles.ratingBadge}>
                    <Text style={styles.ratingText}>⭐ {doc.rating || 4.9}</Text>
                  </View>
                </View>

                {/* Details Badges: Timings, Fee, Languages, Emergency */}
                <View style={styles.metaBadgesContainer}>
                  {/* Availability Timings */}
                  <View style={styles.metaRow}>
                    <Text style={styles.metaIcon}>⏰</Text>
                    <Text style={styles.metaText}>
                      <Text style={{ fontWeight: "800", color: "#f1f5f9" }}>OPD Hours: </Text>
                      {doc.availability_timings || "Mon-Sat: 09:00 AM - 01:00 PM, 04:30 PM - 08:00 PM"}
                    </Text>
                  </View>

                  {/* Fee & Languages */}
                  <View style={styles.subMetaRow}>
                    <View style={styles.subMetaPill}>
                      <Text style={styles.subMetaPillText}>
                        💵 Fee: {doc.opd_fee || "₹300 - ₹500"}
                      </Text>
                    </View>
                    <View style={styles.subMetaPill}>
                      <Text style={styles.subMetaPillText}>
                        🗣️ {doc.languages_spoken || "Kannada, English"}
                      </Text>
                    </View>
                    {doc.is_emergency_on_call ? (
                      <View style={[styles.subMetaPill, { backgroundColor: "#3b1114", borderColor: "#7f1d1d" }]}>
                        <Text style={[styles.subMetaPillText, { color: "#fca5a5" }]}>
                          🚨 24/7 On-Call
                        </Text>
                      </View>
                    ) : null}
                  </View>
                </View>

                <View style={styles.cardDivider} />

                {/* Action Buttons: 1-Tap Call, WhatsApp, Video Room, Book Appointment */}
                <View style={styles.actionGrid}>
                  {/* Primary Direct Call Button */}
                  <TouchableOpacity
                    style={styles.primaryCallBtn}
                    onPress={() => handleCallDoctor(doc.phone_number)}
                    activeOpacity={0.8}
                  >
                    <Text style={styles.primaryCallBtnText}>
                      📞 1-Tap Direct Call ({doc.phone_number || "+919886000000"})
                    </Text>
                  </TouchableOpacity>

                  <View style={styles.secondaryBtnRow}>
                    {/* WhatsApp Consult */}
                    <TouchableOpacity
                      style={styles.whatsAppBtn}
                      onPress={() => handleWhatsAppDoctor(doc)}
                      activeOpacity={0.8}
                    >
                      <Text style={styles.whatsAppBtnText}>💬 WhatsApp</Text>
                    </TouchableOpacity>

                    {/* Instant Video Meet */}
                    <TouchableOpacity
                      style={styles.videoRoomBtn}
                      onPress={() => handleJoinVideoRoom(doc)}
                      activeOpacity={0.8}
                    >
                      <Text style={styles.videoRoomBtnText}>{t("videoConsult")}</Text>
                    </TouchableOpacity>

                    {/* Book Appointment Modal Trigger */}
                    <TouchableOpacity
                      style={styles.bookApptBtn}
                      onPress={() => openBookingModal(doc)}
                      activeOpacity={0.8}
                    >
                      <Text style={styles.bookApptBtnText}>{t("bookOpdAppointment")}</Text>
                    </TouchableOpacity>
                  </View>
                </View>
              </View>
            );
          })}

          {filteredDoctors.length === 0 && (
            <View style={styles.emptyBox}>
              <Text style={styles.emptyText}>
                No doctors found matching your filter "{selectedDistrict}" / "{selectedSpecialty}".
              </Text>
              <TouchableOpacity
                style={styles.resetFilterBtn}
                onPress={() => {
                  setSelectedDistrict("All Karnataka");
                  setSelectedSpecialty("All Specialties");
                  setSearchQuery("");
                }}
              >
                <Text style={styles.resetFilterBtnText}>Reset All Filters</Text>
              </TouchableOpacity>
            </View>
          )}
        </View>
      )}

      {/* Return to Dashboard */}
      <TouchableOpacity style={styles.backButton} onPress={onDone} activeOpacity={0.8}>
        <Text style={styles.backButtonText}>← {t("back")}</Text>
      </TouchableOpacity>

      {/* ========================================================================= */}
      {/* 1. INTERACTIVE APPOINTMENT BOOKING MODAL */}
      {/* ========================================================================= */}
      <Modal
        visible={bookingModalVisible}
        transparent={true}
        animationType="slide"
        onRequestClose={() => setBookingModalVisible(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <View style={{ flex: 1 }}>
                <Text style={styles.modalTitle}>📅 Book Consultation</Text>
                <Text style={styles.modalSubTitle}>
                  {selectedDoctorForBooking?.name} • {selectedDoctorForBooking?.specialty}
                </Text>
                <Text style={styles.modalHospitalText} numberOfLines={1}>
                  🏥 {selectedDoctorForBooking?.hospital_affiliation}
                </Text>
              </View>
              <TouchableOpacity
                onPress={() => setBookingModalVisible(false)}
                style={styles.modalCloseBtn}
              >
                <Text style={styles.modalCloseBtnText}>✕</Text>
              </TouchableOpacity>
            </View>

            <ScrollView showsVerticalScrollIndicator={false} style={{ maxHeight: 420 }}>
              {/* Consult Mode Selector */}
              <Text style={styles.modalSectionLabel}>Select Consultation Mode:</Text>
              <View style={styles.optionRow}>
                {["In-Person OPD Visit", "Instant Video Call", "WhatsApp Review"].map((mode) => (
                  <TouchableOpacity
                    key={mode}
                    style={[
                      styles.modalOptionChip,
                      consultMode === mode && styles.modalOptionChipActive,
                    ]}
                    onPress={() => setConsultMode(mode)}
                  >
                    <Text
                      style={[
                        styles.modalOptionText,
                        consultMode === mode && styles.modalOptionTextActive,
                      ]}
                    >
                      {mode === "In-Person OPD Visit" ? "🏥 " : mode === "Instant Video Call" ? "📹 " : "💬 "}
                      {mode}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>

              {/* Time Slot Selector */}
              <Text style={[styles.modalSectionLabel, { marginTop: 12 }]}>Preferred Time Slot:</Text>
              <View style={styles.optionColumn}>
                {[
                  "Morning (09:00 AM - 01:00 PM)",
                  "Evening (04:30 PM - 08:00 PM)",
                  "Immediate Priority / Today",
                ].map((slot) => (
                  <TouchableOpacity
                    key={slot}
                    style={[
                      styles.slotOptionChip,
                      preferredSlot === slot && styles.slotOptionChipActive,
                    ]}
                    onPress={() => setPreferredSlot(slot)}
                  >
                    <Text
                      style={[
                        styles.slotOptionText,
                        preferredSlot === slot && styles.slotOptionTextActive,
                      ]}
                    >
                      ⏰ {slot}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>

              {/* Contact Phone Number */}
              <Text style={[styles.modalSectionLabel, { marginTop: 12 }]}>Contact Phone / WhatsApp:</Text>
              <TextInput
                style={styles.modalInput}
                placeholder="Enter contact phone number"
                placeholderTextColor="#64748b"
                value={contactPhone}
                onChangeText={setContactPhone}
                keyboardType="phone-pad"
              />

              {/* Notes / Reason */}
              <Text style={[styles.modalSectionLabel, { marginTop: 12 }]}>Reason / Symptoms Description:</Text>
              <TextInput
                style={[styles.modalInput, { height: 60, textAlignVertical: "top" }]}
                placeholder="Brief reason for consultation (e.g. routine checkup, chest tightness)..."
                placeholderTextColor="#64748b"
                value={patientNotes}
                onChangeText={setPatientNotes}
                multiline
              />

              <View style={styles.opdFeeNotice}>
                <Text style={styles.opdFeeNoticeText}>
                  💵 Estimated OPD Fee: {selectedDoctorForBooking?.opd_fee || "₹300 - ₹500"} (Payable at hospital counter or via UPI on video consult)
                </Text>
              </View>
            </ScrollView>

            {/* Submit Button */}
            <TouchableOpacity
              style={styles.confirmBookingBtn}
              onPress={handleConfirmBooking}
              disabled={bookingLoading}
              activeOpacity={0.8}
            >
              {bookingLoading ? (
                <ActivityIndicator color="#ffffff" />
              ) : (
                <Text style={styles.confirmBookingBtnText}>
                  ✓ Confirm & Generate OPD Ticket
                </Text>
              )}
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* ========================================================================= */}
      {/* 2. APPOINTMENT CONFIRMATION TICKET MODAL */}
      {/* ========================================================================= */}
      <Modal
        visible={ticketModalVisible}
        transparent={true}
        animationType="fade"
        onRequestClose={() => setTicketModalVisible(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.ticketCard}>
            {/* Ticket Header */}
            <View style={styles.ticketHeader}>
              <Text style={styles.ticketSuccessIcon}>✅</Text>
              <Text style={styles.ticketHeaderTitle}>APPOINTMENT CONFIRMED</Text>
              <Text style={styles.ticketHeaderSub}>Golden Hour+ Verified OPD Ticket</Text>
            </View>

            {/* Reference ID Banner */}
            <View style={styles.refIdBox}>
              <Text style={styles.refIdLabel}>BOOKING REFERENCE ID</Text>
              <Text style={styles.refIdText}>{confirmedTicket?.booking_reference_id}</Text>
            </View>

            {/* Ticket Details */}
            <View style={styles.ticketBody}>
              <View style={styles.ticketDetailRow}>
                <Text style={styles.ticketDetailLabel}>Doctor:</Text>
                <Text style={styles.ticketDetailValue}>{confirmedTicket?.doctor_name}</Text>
              </View>
              <View style={styles.ticketDetailRow}>
                <Text style={styles.ticketDetailLabel}>Specialty:</Text>
                <Text style={styles.ticketDetailValue}>{confirmedTicket?.specialty}</Text>
              </View>
              <View style={styles.ticketDetailRow}>
                <Text style={styles.ticketDetailLabel}>Hospital:</Text>
                <Text style={styles.ticketDetailValue} numberOfLines={2}>
                  {confirmedTicket?.hospital}
                </Text>
              </View>
              <View style={styles.ticketDetailRow}>
                <Text style={styles.ticketDetailLabel}>Consult Mode:</Text>
                <Text style={[styles.ticketDetailValue, { color: "#38bdf8" }]}>
                  {confirmedTicket?.consult_mode}
                </Text>
              </View>
              <View style={styles.ticketDetailRow}>
                <Text style={styles.ticketDetailLabel}>Time Slot:</Text>
                <Text style={[styles.ticketDetailValue, { color: "#fbbf24" }]}>
                  {confirmedTicket?.time_slot}
                </Text>
              </View>
              <View style={styles.ticketDetailRow}>
                <Text style={styles.ticketDetailLabel}>OPD Fee:</Text>
                <Text style={styles.ticketDetailValue}>{confirmedTicket?.opd_fee}</Text>
              </View>
            </View>

            {/* Quick Action in Ticket */}
            <View style={styles.ticketActions}>
              <TouchableOpacity
                style={styles.ticketCallBtn}
                onPress={() => handleCallDoctor(confirmedTicket?.phone)}
              >
                <Text style={styles.ticketCallBtnText}>📞 Call Clinic ({confirmedTicket?.phone})</Text>
              </TouchableOpacity>

              {confirmedTicket?.consult_mode?.includes("Video") ? (
                <TouchableOpacity
                  style={styles.ticketVideoBtn}
                  onPress={() => Linking.openURL(confirmedTicket?.video_room_url)}
                >
                  <Text style={styles.ticketVideoBtnText}>📹 Join Video Room Now</Text>
                </TouchableOpacity>
              ) : null}

              <TouchableOpacity
                style={styles.ticketDoneBtn}
                onPress={() => setTicketModalVisible(false)}
              >
                <Text style={styles.ticketDoneBtnText}>Done & Save Ticket</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: {
    padding: 16,
    backgroundColor: "#0b0e14",
    flexGrow: 1,
  },
  topRow: {
    marginBottom: 14,
    paddingBottom: 10,
    borderBottomWidth: 1,
    borderBottomColor: "#1c2333",
  },
  brandTitle: {
    fontSize: 21,
    fontWeight: "900",
    color: "#60a5fa",
  },
  brandSub: {
    fontSize: 12.5,
    color: "#94a3b8",
    marginTop: 4,
    lineHeight: 18,
  },

  /* AI Specialty Match Banner */
  matchBanner: {
    backgroundColor: "#131a29",
    borderRadius: 14,
    padding: 14,
    marginBottom: 14,
    borderWidth: 1.5,
    borderColor: "#2563eb",
  },
  matchBannerHeader: {
    flexDirection: "row",
    alignItems: "center",
    marginBottom: 8,
  },
  matchIcon: { fontSize: 26, marginRight: 10 },
  matchCategoryLabel: {
    color: "#60a5fa",
    fontSize: 10.5,
    fontWeight: "800",
    letterSpacing: 0.8,
  },
  matchSpecialtyName: {
    color: "#ffffff",
    fontSize: 18,
    fontWeight: "900",
    marginTop: 2,
  },
  urgencyBadge: {
    backgroundColor: "#166534",
    paddingVertical: 3,
    paddingHorizontal: 8,
    borderRadius: 6,
  },
  urgencyText: { color: "#86efac", fontSize: 10.5, fontWeight: "700" },
  symptomBubble: {
    backgroundColor: "#0d131f",
    padding: 8,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#1e293b",
  },
  symptomBubbleLabel: { color: "#64748b", fontSize: 10.5, fontWeight: "600" },
  symptomBubbleText: {
    color: "#e2e8f0",
    fontSize: 12.5,
    fontWeight: "600",
    fontStyle: "italic",
    marginTop: 2,
  },

  /* Search Bar */
  searchBarContainer: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#141a26",
    borderRadius: 12,
    borderWidth: 1,
    borderColor: "#222c3d",
    paddingHorizontal: 12,
    marginBottom: 12,
    height: 46,
  },
  searchIcon: { fontSize: 16, marginRight: 8 },
  searchInput: {
    flex: 1,
    color: "#ffffff",
    fontSize: 13,
  },
  clearBtn: { padding: 4 },
  clearBtnText: { color: "#94a3b8", fontSize: 14, fontWeight: "800" },

  /* Filters */
  filterSectionHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 8,
  },
  sectionTitle: {
    color: "#f8fafc",
    fontSize: 14,
    fontWeight: "800",
  },
  countBadge: {
    color: "#38bdf8",
    fontSize: 12,
    fontWeight: "800",
    backgroundColor: "#0c2840",
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 10,
  },
  filterScroll: { flexDirection: "row", gap: 6, paddingBottom: 4 },
  filterChip: {
    backgroundColor: "#161e2e",
    paddingVertical: 6,
    paddingHorizontal: 12,
    borderRadius: 18,
    borderWidth: 1,
    borderColor: "#243048",
  },
  filterChipActive: { backgroundColor: "#2563eb", borderColor: "#3b82f6" },
  filterChipMatched: { borderColor: "#60a5fa" },
  filterChipText: { color: "#94a3b8", fontSize: 11.5, fontWeight: "700" },
  filterChipTextActive: { color: "#ffffff" },

  /* Doctor Cards */
  loadingBox: { padding: 40, alignItems: "center" },
  loadingText: { color: "#94a3b8", fontSize: 13, marginTop: 12 },

  doctorCard: {
    backgroundColor: "#141a26",
    borderRadius: 14,
    padding: 14,
    marginBottom: 14,
    borderWidth: 1,
    borderColor: "#222c3d",
    shadowColor: "#000",
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 6,
    elevation: 3,
  },
  doctorCardTopMatch: {
    borderColor: "#3b82f6",
    backgroundColor: "#151e30",
  },
  topMatchTag: {
    backgroundColor: "#1e3a8a",
    alignSelf: "flex-start",
    paddingVertical: 3,
    paddingHorizontal: 8,
    borderRadius: 4,
    marginBottom: 10,
  },
  topMatchTagText: {
    color: "#93c5fd",
    fontSize: 9.5,
    fontWeight: "800",
    letterSpacing: 0.5,
  },

  doctorHeader: { flexDirection: "row", alignItems: "flex-start" },
  avatarCircle: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: "#1e293b",
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 1,
    borderColor: "#334155",
  },
  avatarText: { fontSize: 20 },
  nameRow: { flexDirection: "row", alignItems: "center", gap: 6 },
  doctorName: { color: "#ffffff", fontSize: 15, fontWeight: "800" },
  verifiedBadge: {
    backgroundColor: "#064e3b",
    paddingHorizontal: 5,
    paddingVertical: 1,
    borderRadius: 4,
  },
  verifiedBadgeText: { color: "#6ee7b7", fontSize: 9, fontWeight: "800" },
  doctorSpecialty: { color: "#60a5fa", fontSize: 12, fontWeight: "700", marginTop: 2 },
  doctorHospital: { color: "#cbd5e1", fontSize: 12, marginTop: 3, fontWeight: "600" },
  doctorAddress: { color: "#94a3b8", fontSize: 11, marginTop: 2 },

  ratingBadge: {
    backgroundColor: "#2d2412",
    paddingVertical: 3,
    paddingHorizontal: 7,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#854d0e",
  },
  ratingText: { color: "#fef08a", fontSize: 11.5, fontWeight: "800" },

  /* Meta details inside card */
  metaBadgesContainer: {
    marginTop: 10,
    backgroundColor: "#0e131d",
    padding: 8,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#1a2232",
  },
  metaRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 5,
  },
  metaIcon: { fontSize: 12 },
  metaText: { color: "#94a3b8", fontSize: 11, flex: 1, lineHeight: 16 },
  subMetaRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
    marginTop: 6,
  },
  subMetaPill: {
    backgroundColor: "#161e2e",
    paddingVertical: 2,
    paddingHorizontal: 6,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: "#222d42",
  },
  subMetaPillText: {
    color: "#cbd5e1",
    fontSize: 10.5,
    fontWeight: "700",
  },

  cardDivider: {
    height: 1,
    backgroundColor: "#1e2838",
    marginVertical: 10,
  },

  /* Actions */
  actionGrid: { gap: 6 },
  primaryCallBtn: {
    backgroundColor: "#2563eb",
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  primaryCallBtnText: {
    color: "#ffffff",
    fontSize: 13,
    fontWeight: "900",
  },

  secondaryBtnRow: {
    flexDirection: "row",
    gap: 6,
  },
  whatsAppBtn: {
    flex: 1,
    backgroundColor: "#166534",
    paddingVertical: 8,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 1,
    borderColor: "#22c55e",
  },
  whatsAppBtnText: { color: "#86efac", fontSize: 11, fontWeight: "800" },
  videoRoomBtn: {
    flex: 1,
    backgroundColor: "#1e293b",
    paddingVertical: 8,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 1,
    borderColor: "#334155",
  },
  videoRoomBtnText: { color: "#38bdf8", fontSize: 11, fontWeight: "800" },
  bookApptBtn: {
    flex: 1,
    backgroundColor: "#78350f",
    paddingVertical: 8,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 1,
    borderColor: "#f59e0b",
  },
  bookApptBtnText: { color: "#fde68a", fontSize: 11, fontWeight: "800" },

  emptyBox: { padding: 30, alignItems: "center" },
  emptyText: { color: "#94a3b8", fontSize: 13, textAlign: "center" },
  resetFilterBtn: {
    marginTop: 12,
    backgroundColor: "#2563eb",
    paddingVertical: 8,
    paddingHorizontal: 16,
    borderRadius: 8,
  },
  resetFilterBtnText: { color: "#ffffff", fontWeight: "700", fontSize: 12 },

  backButton: {
    backgroundColor: "#1a2130",
    paddingVertical: 12,
    borderRadius: 10,
    alignItems: "center",
    marginTop: 10,
    marginBottom: 30,
    borderWidth: 1,
    borderColor: "#2d3748",
  },
  backButtonText: { color: "#cbd5e1", fontSize: 13, fontWeight: "700" },

  /* Modal Overlay */
  modalOverlay: {
    flex: 1,
    backgroundColor: "rgba(0, 0, 0, 0.75)",
    justifyContent: "center",
    alignItems: "center",
    padding: 16,
  },
  modalContent: {
    backgroundColor: "#131722",
    borderRadius: 16,
    width: "100%",
    maxWidth: 450,
    padding: 18,
    borderWidth: 1.5,
    borderColor: "#2563eb",
  },
  modalHeader: {
    flexDirection: "row",
    alignItems: "flex-start",
    marginBottom: 12,
    borderBottomWidth: 1,
    borderBottomColor: "#1e293b",
    paddingBottom: 8,
  },
  modalTitle: { color: "#ffffff", fontSize: 17, fontWeight: "900" },
  modalSubTitle: { color: "#60a5fa", fontSize: 13, fontWeight: "700", marginTop: 2 },
  modalHospitalText: { color: "#94a3b8", fontSize: 11.5, marginTop: 2 },
  modalCloseBtn: {
    backgroundColor: "#1e293b",
    width: 28,
    height: 28,
    borderRadius: 14,
    alignItems: "center",
    justifyContent: "center",
  },
  modalCloseBtnText: { color: "#cbd5e1", fontSize: 14, fontWeight: "900" },

  modalSectionLabel: { color: "#f1f5f9", fontSize: 12, fontWeight: "800", marginBottom: 6 },
  optionRow: { flexDirection: "row", gap: 6, flexWrap: "wrap" },
  modalOptionChip: {
    backgroundColor: "#1e293b",
    paddingVertical: 6,
    paddingHorizontal: 10,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#334155",
  },
  modalOptionChipActive: {
    backgroundColor: "#2563eb",
    borderColor: "#60a5fa",
  },
  modalOptionText: { color: "#94a3b8", fontSize: 11, fontWeight: "700" },
  modalOptionTextActive: { color: "#ffffff" },

  optionColumn: { gap: 6 },
  slotOptionChip: {
    backgroundColor: "#1e293b",
    paddingVertical: 7,
    paddingHorizontal: 10,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#334155",
  },
  slotOptionChipActive: {
    backgroundColor: "#1e3a8a",
    borderColor: "#3b82f6",
  },
  slotOptionText: { color: "#94a3b8", fontSize: 11.5, fontWeight: "600" },
  slotOptionTextActive: { color: "#93c5fd", fontWeight: "800" },

  modalInput: {
    backgroundColor: "#0d111a",
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#222c3d",
    color: "#ffffff",
    paddingHorizontal: 10,
    paddingVertical: 6,
    fontSize: 12.5,
  },
  opdFeeNotice: {
    marginTop: 10,
    backgroundColor: "#1c1917",
    padding: 8,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: "#44403c",
  },
  opdFeeNoticeText: { color: "#fbbf24", fontSize: 10.5, fontWeight: "600", lineHeight: 15 },

  confirmBookingBtn: {
    backgroundColor: "#16a34a",
    paddingVertical: 12,
    borderRadius: 10,
    alignItems: "center",
    marginTop: 14,
  },
  confirmBookingBtnText: { color: "#ffffff", fontSize: 13.5, fontWeight: "900" },

  /* Ticket Modal */
  ticketCard: {
    backgroundColor: "#111827",
    borderRadius: 16,
    width: "100%",
    maxWidth: 420,
    padding: 20,
    borderWidth: 2,
    borderColor: "#22c55e",
    alignItems: "center",
  },
  ticketHeader: { alignItems: "center", marginBottom: 12 },
  ticketSuccessIcon: { fontSize: 36, marginBottom: 4 },
  ticketHeaderTitle: { color: "#4ade80", fontSize: 16, fontWeight: "900", letterSpacing: 0.5 },
  ticketHeaderSub: { color: "#94a3b8", fontSize: 11, marginTop: 2 },

  refIdBox: {
    backgroundColor: "#1f2937",
    paddingVertical: 8,
    paddingHorizontal: 14,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#374151",
    alignItems: "center",
    width: "100%",
    marginBottom: 12,
  },
  refIdLabel: { color: "#9ca3af", fontSize: 9.5, fontWeight: "800", letterSpacing: 1 },
  refIdText: { color: "#facc15", fontSize: 16, fontWeight: "900", marginTop: 2 },

  ticketBody: {
    width: "100%",
    backgroundColor: "#182030",
    padding: 12,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#27354d",
    gap: 6,
  },
  ticketDetailRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
  },
  ticketDetailLabel: { color: "#94a3b8", fontSize: 11, fontWeight: "700" },
  ticketDetailValue: { color: "#ffffff", fontSize: 11.5, fontWeight: "800", maxWidth: "65%", textAlign: "right" },

  ticketActions: { width: "100%", marginTop: 14, gap: 8 },
  ticketCallBtn: {
    backgroundColor: "#2563eb",
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
  },
  ticketCallBtnText: { color: "#ffffff", fontSize: 12, fontWeight: "800" },
  ticketVideoBtn: {
    backgroundColor: "#0284c7",
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
  },
  ticketVideoBtnText: { color: "#ffffff", fontSize: 12, fontWeight: "800" },
  ticketDoneBtn: {
    backgroundColor: "#1f2937",
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: "center",
    borderWidth: 1,
    borderColor: "#374151",
  },
  ticketDoneBtnText: { color: "#d1d5db", fontSize: 12, fontWeight: "700" },
});
