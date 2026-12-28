import os
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE

def create_presentation(output_path="Golden_Hour_Plus_Presentation.pptx"):
    prs = Presentation()
    # 16:9 Widescreen dimensions
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_slide_layout = prs.slide_layouts[6]

    # Theme Colors
    COLOR_BG = RGBColor(15, 17, 21)        # #0F1115 Dark Charcoal
    COLOR_CARD = RGBColor(26, 31, 44)      # #1A1F2C Deep Slate
    COLOR_CARD_BORDER = RGBColor(45, 55, 72)
    COLOR_PRIMARY = RGBColor(230, 57, 70)   # #E63946 Crimson Red
    COLOR_SECONDARY = RGBColor(69, 123, 157) # #457B9D Medical Blue
    COLOR_ACCENT = RGBColor(168, 218, 220)  # #A8DADC Ice Blue / Cyan
    COLOR_TEXT = RGBColor(248, 249, 250)    # White / Light Gray
    COLOR_MUTED = RGBColor(156, 163, 175)   # Slate Gray
    COLOR_SUCCESS = RGBColor(46, 196, 182)  # Teal / Green

    def apply_background(slide):
        bg_shape = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height
        )
        bg_shape.fill.solid()
        bg_shape.fill.fore_color.rgb = COLOR_BG
        bg_shape.line.fill.background()
        return bg_shape

    def add_header(slide, title_text, category="GOLDEN HOUR PLUS", subtitle=None):
        # Category / Badge
        cat_box = slide.shapes.add_textbox(Inches(0.8), Inches(0.45), Inches(11.5), Inches(0.4))
        tf = cat_box.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_top = tf.margin_right = tf.margin_bottom = 0
        p = tf.paragraphs[0]
        p.text = category.upper()
        p.font.size = Pt(11)
        p.font.bold = True
        p.font.color.rgb = COLOR_PRIMARY

        # Title
        title_box = slide.shapes.add_textbox(Inches(0.8), Inches(0.8), Inches(11.5), Inches(0.8))
        tf = title_box.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_top = tf.margin_right = tf.margin_bottom = 0
        p = tf.paragraphs[0]
        p.text = title_text
        p.font.size = Pt(26)
        p.font.bold = True
        p.font.color.rgb = COLOR_TEXT

        # Optional Subtitle
        if subtitle:
            sub_box = slide.shapes.add_textbox(Inches(0.8), Inches(1.5), Inches(11.5), Inches(0.4))
            tf = sub_box.text_frame
            tf.word_wrap = True
            tf.margin_left = tf.margin_top = tf.margin_right = tf.margin_bottom = 0
            p = tf.paragraphs[0]
            p.text = subtitle
            p.font.size = Pt(13)
            p.font.color.rgb = COLOR_MUTED

    def add_card(slide, left, top, width, height, title, items, badge=None, accent_color=COLOR_PRIMARY):
        card = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height
        )
        card.fill.solid()
        card.fill.fore_color.rgb = COLOR_CARD
        card.line.color.rgb = COLOR_CARD_BORDER
        card.line.width = Pt(1.5)

        # Content inside card
        padding = Inches(0.25)
        tb = slide.shapes.add_textbox(left + padding, top + padding, width - (2 * padding), height - (2 * padding))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_top = tf.margin_right = tf.margin_bottom = 0

        # Title
        p0 = tf.paragraphs[0]
        if badge:
            p0.text = f"{badge}  {title}"
        else:
            p0.text = title
        p0.font.size = Pt(16)
        p0.font.bold = True
        p0.font.color.rgb = accent_color
        p0.space_after = Pt(10)

        # Bullet points or description
        if isinstance(items, list):
            for idx, item in enumerate(items):
                p = tf.add_paragraph()
                p.text = f"•  {item}"
                p.font.size = Pt(12)
                p.font.color.rgb = COLOR_TEXT
                p.space_after = Pt(6)
        elif isinstance(items, str):
            p = tf.add_paragraph()
            p.text = items
            p.font.size = Pt(12)
            p.font.color.rgb = COLOR_TEXT

    def add_metric_card(slide, left, top, width, height, metric_value, label, subtext="", color=COLOR_PRIMARY):
        card = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height
        )
        card.fill.solid()
        card.fill.fore_color.rgb = COLOR_CARD
        card.line.color.rgb = color
        card.line.width = Pt(2)

        tb = slide.shapes.add_textbox(left + Inches(0.2), top + Inches(0.2), width - Inches(0.4), height - Inches(0.4))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_top = tf.margin_right = tf.margin_bottom = 0

        p0 = tf.paragraphs[0]
        p0.text = metric_value
        p0.font.size = Pt(28)
        p0.font.bold = True
        p0.font.color.rgb = color
        p0.alignment = PP_ALIGN.CENTER

        p1 = tf.add_paragraph()
        p1.text = label
        p1.font.size = Pt(13)
        p1.font.bold = True
        p1.font.color.rgb = COLOR_TEXT
        p1.alignment = PP_ALIGN.CENTER
        p1.space_before = Pt(4)

        if subtext:
            p2 = tf.add_paragraph()
            p2.text = subtext
            p2.font.size = Pt(10)
            p2.font.color.rgb = COLOR_MUTED
            p2.alignment = PP_ALIGN.CENTER
            p2.space_before = Pt(2)

    # -------------------------------------------------------------
    # SLIDE 1: Title Slide
    # -------------------------------------------------------------
    slide1 = prs.slides.add_slide(blank_slide_layout)
    apply_background(slide1)

    # Decorative banner shape
    banner = slide1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.3), prs.slide_height)
    banner.fill.solid()
    banner.fill.fore_color.rgb = COLOR_PRIMARY
    banner.line.fill.background()

    # Title box
    tbox = slide1.shapes.add_textbox(Inches(1.5), Inches(1.8), Inches(10.5), Inches(3.5))
    tf1 = tbox.text_frame
    tf1.word_wrap = True

    p = tf1.paragraphs[0]
    p.text = "🚑 GOLDEN HOUR PLUS"
    p.font.size = Pt(44)
    p.font.bold = True
    p.font.color.rgb = COLOR_PRIMARY
    p.space_after = Pt(8)

    p2 = tf1.add_paragraph()
    p2.text = "Autonomous Real-Time Emergency Triage, Smart Hospital Matchmaking & Instant Dispatch"
    p2.font.size = Pt(22)
    p2.font.bold = True
    p2.font.color.rgb = COLOR_TEXT
    p2.space_after = Pt(18)

    p3 = tf1.add_paragraph()
    p3.text = "AI-Driven Healthcare Ecosystem | Bridging the Critical 60-Minute Survival Gap"
    p3.font.size = Pt(14)
    p3.font.color.rgb = COLOR_ACCENT

    # Footer info
    fbox = slide1.shapes.add_textbox(Inches(1.5), Inches(5.8), Inches(10.5), Inches(1.0))
    ftf = fbox.text_frame
    fp = ftf.paragraphs[0]
    fp.text = "Presented by: Team Golden Hour Plus  •  Tech Stack: React Native | FastAPI | Whisper AI | ML Risk Engine"
    fp.font.size = Pt(12)
    fp.font.color.rgb = COLOR_MUTED

    slide1.notes_slide.notes_text_frame.text = (
        "Speaker Notes: Welcome judges and audience. Today we present Golden Hour Plus—an intelligent, "
        "end-to-end emergency response platform designed to optimize every second of the 'Golden Hour' "
        "when trauma and acute medical emergencies occur."
    )

    # -------------------------------------------------------------
    # SLIDE 2: The Problem
    # -------------------------------------------------------------
    slide2 = prs.slides.add_slide(blank_slide_layout)
    apply_background(slide2)
    add_header(slide2, "The Critical Crisis in Emergency Healthcare", "PROBLEM STATEMENT", "Why millions lose their lives during the critical 'Golden Hour'")

    add_metric_card(slide2, Inches(0.8), Inches(2.0), Inches(3.6), Inches(2.0), "50%+", "Preventable Fatalities", "Caused by delayed initial medical intervention", COLOR_PRIMARY)
    add_metric_card(slide2, Inches(4.8), Inches(2.0), Inches(3.6), Inches(2.0), "28 Min", "Avg Dispatch Latency", "Manual triage calls, location errors & confusion", COLOR_SECONDARY)
    add_metric_card(slide2, Inches(8.8), Inches(2.0), Inches(3.6), Inches(2.0), "40%+", "Mismatched Admissions", "Patients sent to hospitals lacking beds/ICU/specialists", COLOR_ACCENT)

    add_card(slide2, Inches(0.8), Inches(4.3), Inches(5.7), Inches(2.5), "Current Friction Points", [
        "Panic-Induced Delays: Patients & bystanders struggle to articulate symptoms during acute distress.",
        "Siloed Emergency Services: Ambulances, hospitals, and next-of-kin operate with zero synchronized data.",
        "Lack of Triage Prioritization: Critical heart attacks and strokes treated with the same queueing as non-emergencies."
    ], "⚠️", COLOR_PRIMARY)

    add_card(slide2, Inches(6.8), Inches(4.3), Inches(5.7), Inches(2.5), "The Golden Hour Reality", [
        "In trauma and cardiac arrest, survival rates plummet drastically every single minute without specialized care.",
        "Hospitals receive zero telemetry before patient arrival, wasting valuable preparation time.",
        "Autonomous intelligence and unified data streams are urgently needed to save lives."
    ], "⏱️", COLOR_ACCENT)

    slide2.notes_slide.notes_text_frame.text = (
        "Speaker Notes: In trauma care, the first 60 minutes are known as the 'Golden Hour'. Over 50% of trauma deaths "
        "occur due to delays in triage and transport. Currently, dispatch systems are manual, disconnected, and slow."
    )

    # -------------------------------------------------------------
    # SLIDE 3: The Solution
    # -------------------------------------------------------------
    slide3 = prs.slides.add_slide(blank_slide_layout)
    apply_background(slide3)
    add_header(slide3, "Golden Hour Plus: The Autonomous AI Emergency Network", "THE SOLUTION", "A connected triage-to-treatment ecosystem operating in sub-seconds")

    col_w = Inches(3.65)
    add_card(slide3, Inches(0.8), Inches(2.0), col_w, Inches(4.8), "Instant Voice & Text Triage", [
        "Multimodal Voice Input: Whisper AI transcribes and extracts distress symptoms hands-free.",
        "Zero-Friction SOS: Single-tap emergency triggering with automated high-accuracy GPS coordinates.",
        "Pre-Existing Profile Sync: Immediately loads patient allergies, known chronic conditions, and blood group."
    ], "🎙️", COLOR_PRIMARY)

    add_card(slide3, Inches(4.8), Inches(2.0), col_w, Inches(4.8), "Intelligent Risk Engine", [
        "Machine Learning Classifier: Random Forest + Clinical decision boundary validation.",
        "Dynamic Vitals Anomaly Detection: Sliding-window heart rate monitoring detects spikes & drops.",
        "Fail-Safe Escalation: Clinical validation overrides prevent critical false negatives."
    ], "🧠", COLOR_ACCENT)

    add_card(slide3, Inches(8.8), Inches(2.0), col_w, Inches(4.8), "Autonomous Dispatch & SOS", [
        "Smart Hospital Matchmaking: Matches nearest hospital with available ICU beds & cardiology/trauma specialists.",
        "Optimized Fleet Routing: Nearest available ambulance dispatched automatically with GPS navigation.",
        "Omni-Channel Family Alerts: Simultaneous Twilio calls, SMS, and WhatsApp alerts to emergency contacts."
    ], "⚡", COLOR_SUCCESS)

    slide3.notes_slide.notes_text_frame.text = (
        "Speaker Notes: Golden Hour Plus replaces chaotic emergency workflows with an intelligent, "
        "automated 3-pillar pipeline: Instant Voice Triage, an ML Risk Engine, and Autonomous Hospital & Dispatch Coordination."
    )

    # -------------------------------------------------------------
    # SLIDE 4: Architecture & Tech Stack
    # -------------------------------------------------------------
    slide4 = prs.slides.add_slide(blank_slide_layout)
    apply_background(slide4)
    add_header(slide4, "End-to-End System Architecture", "TECHNOLOGY STACK", "Modern, scalable, low-latency microservice architecture")

    col4_w = Inches(2.7)
    add_card(slide4, Inches(0.8), Inches(2.0), col4_w, Inches(4.8), "Mobile Frontend", [
        "React Native & Expo: Native cross-platform performance on iOS & Android.",
        "Stress-Resilient Dark UI: High contrast, high accessibility for emergencies.",
        "AsyncStorage & Location: Instant local profile caching + GPS reverse geocoding."
    ], "📱", COLOR_ACCENT)

    add_card(slide4, Inches(3.75), Inches(2.0), col4_w, Inches(4.8), "FastAPI Backend", [
        "High-Speed Async API: Sub-50ms API response latency.",
        "SQLAlchemy & DB Engine: Relational storage for profiles, logs, contacts & fleet.",
        "CORS & Microservice Ready: Modular services for ambulance, hospital & voice."
    ], "⚙️", COLOR_SECONDARY)

    add_card(slide4, Inches(6.7), Inches(2.0), col4_w, Inches(4.8), "AI & Intelligence", [
        "OpenAI Whisper Audio: Transcribes real-time panic audio into structured clinical data.",
        "Risk Engine (ML + Rules): Real-time scoring (Critical / High / Moderate / Normal).",
        "Clinical Anomaly Engine: Sliding window heart-rate variance detection."
    ], "🤖", COLOR_PRIMARY)

    add_card(slide4, Inches(9.65), Inches(2.0), col4_w, Inches(4.8), "Integration APIs", [
        "Twilio Voice & SMS: Automated voice call alert triggers & SMS dispatch.",
        "Official Telegram Bot API: Instant automated rich notifications to emergency contacts.",
        "Mapping & Navigation: Reverse geocoding + turn-by-turn routing links."
    ], "🌐", COLOR_SUCCESS)

    slide4.notes_slide.notes_text_frame.text = (
        "Speaker Notes: Our architecture emphasizes reliability and low latency. The React Native frontend delivers instant UX, "
        "while the FastAPI backend seamlessly coordinates AI Whisper transcription, ML risk analysis, and Twilio/WhatsApp alerting."
    )

    # -------------------------------------------------------------
    # SLIDE 5: How It Works - Workflow
    # -------------------------------------------------------------
    slide5 = prs.slides.add_slide(blank_slide_layout)
    apply_background(slide5)
    add_header(slide5, "The Autonomous Emergency Lifecycle", "WORKFLOW & FLOWCHART", "From distress symptom to hospital pre-admission in under 5 seconds")

    step_w = Inches(2.7)
    add_card(slide5, Inches(0.8), Inches(2.0), step_w, Inches(4.8), "1. Incident Trigger", [
        "Patient or bystander presses SOS or speaks into the voice symptom logger.",
        "App captures live location, voice audio, and recent vitals readings.",
        "Loads medical profile (allergies, diabetes, cardiac history)."
    ], "STEP 1", COLOR_PRIMARY)

    add_card(slide5, Inches(3.75), Inches(2.0), step_w, Inches(4.8), "2. Instant Triage", [
        "Whisper AI transcribes distress audio with medical term parsing.",
        "Risk Engine computes risk score (0-100) and assigns priority level.",
        "Clinical validation checks for life-threatening flags."
    ], "STEP 2", COLOR_ACCENT)

    add_card(slide5, Inches(6.7), Inches(2.0), step_w, Inches(4.8), "3. Auto-Dispatch", [
        "Best ambulance selected based on distance, traffic & equipment (ICU/Basic).",
        "Hospital matchmaking algorithm checks live ICU bed & specialist capacity.",
        "Routing coordinates and maps link dispatched to driver."
    ], "STEP 3", COLOR_SECONDARY)

    add_card(slide5, Inches(9.65), Inches(2.0), step_w, Inches(4.8), "4. Real-Time Sync", [
        "Twilio triggers automated phone calls to closest emergency contacts.",
        "WhatsApp & SMS alerts sent with live GPS tracking link.",
        "Hospital ER receives pre-arrival patient summary."
    ], "STEP 4", COLOR_SUCCESS)

    slide5.notes_slide.notes_text_frame.text = (
        "Speaker Notes: This 4-step automated flow happens in milliseconds. Once an emergency is classified as Critical, "
        "the system simultaneously dispatches emergency transport, notifies the hospital ER team, and calls emergency contacts."
    )

    # -------------------------------------------------------------
    # SLIDE 6: Key Features Breakdown
    # -------------------------------------------------------------
    slide6 = prs.slides.add_slide(blank_slide_layout)
    apply_background(slide6)
    add_header(slide6, "Core Platform Capabilities & Innovations", "FEATURE HIGHLIGHTS", "Comprehensive emergency response tools built into a single platform")

    grid_w = Inches(5.7)
    grid_h = Inches(2.3)

    add_card(slide6, Inches(0.8), Inches(2.0), grid_w, grid_h, "Hands-Free Voice AI Assessment", [
        "Allows injured or panicked users to simply talk into their phone.",
        "Whisper AI model extracts keywords: 'chest pain', 'shortness of breath', 'numbness'.",
        "No typing required during critical motor impairment."
    ], "🎙️", COLOR_PRIMARY)

    add_card(slide6, Inches(6.8), Inches(2.0), grid_w, grid_h, "Smart Hospital Matchmaker", [
        "Evaluates hospital distance, bed occupancy, and specialist availability.",
        "Matches cardiac cases with Catheterization Labs and trauma with Level-1 centers.",
        "Eliminates hospital rejection and secondary transfers."
    ], "🏥", COLOR_ACCENT)

    add_card(slide6, Inches(0.8), Inches(4.5), grid_w, grid_h, "Dynamic Risk Scoring & Validation", [
        "Continuous heart rate sliding window variance detection.",
        "ML model trained on clinical triage standards (ESI - Emergency Severity Index).",
        "Strict clinical overrides guarantee zero false negatives for acute symptoms."
    ], "📈", COLOR_SECONDARY)

    add_card(slide6, Inches(6.8), Inches(4.5), grid_w, grid_h, "Multi-Channel Emergency Cascade", [
        "Automated Twilio IVR voice call alert to registered primary contacts.",
        "WhatsApp Message alerts with patient vitals and Google Maps directions.",
        "Direct webhook integrations for EMS dispatch dashboards."
    ], "📲", COLOR_SUCCESS)

    slide6.notes_slide.notes_text_frame.text = (
        "Speaker Notes: Golden Hour Plus delivers four standout innovations: Voice AI assessment for hands-free triage, "
        "smart hospital matchmaking to prevent hospital diversions, dynamic ML risk scoring, and multi-channel instant alerting."
    )

    # -------------------------------------------------------------
    # SLIDE 7: Live UI & User Experience
    # -------------------------------------------------------------
    slide7 = prs.slides.add_slide(blank_slide_layout)
    apply_background(slide7)
    add_header(slide7, "Intuitive, High-Stress Optimized Interface", "USER EXPERIENCE", "Designed for maximum readability, fast interaction, and zero cognitive load")

    screen_w = Inches(2.7)
    add_card(slide7, Inches(0.8), Inches(2.0), screen_w, Inches(4.8), "Profile Screen", [
        "One-time setup for medical history.",
        "Stores blood type, chronic conditions, and medication allergies.",
        "Synchronized securely with local storage & cloud database."
    ], "01. PROFILE", COLOR_ACCENT)

    add_card(slide7, Inches(3.75), Inches(2.0), screen_w, Inches(4.8), "Symptom Triage", [
        "Large, high-contrast action buttons.",
        "Interactive heart rate slider and symptom text/voice input.",
        "Instant visual severity badge (Green, Yellow, Red)."
    ], "02. TRIAGE", COLOR_PRIMARY)

    add_card(slide7, Inches(6.7), Inches(2.0), screen_w, Inches(4.8), "Emergency Screen", [
        "Live ambulance ETA and driver contact details.",
        "Assigned hospital name, distance, and navigation route.",
        "Live status feed of automated contact notifications."
    ], "03. ACTIVE SOS", COLOR_SUCCESS)

    add_card(slide7, Inches(9.65), Inches(2.0), screen_w, Inches(4.8), "Contacts Manager", [
        "Priority contact list with relationship tags.",
        "Instant toggle for SMS, Phone Call, and WhatsApp alerts.",
        "Quick testing tool for live alert verification."
    ], "04. CONTACTS", COLOR_SECONDARY)

    slide7.notes_slide.notes_text_frame.text = (
        "Speaker Notes: In an emergency, UX can be the difference between life and death. We created a high-contrast dark theme "
        "with large tap targets, clear status feeds, and minimal text entry."
    )

    # -------------------------------------------------------------
    # SLIDE 8: Competitive Advantage
    # -------------------------------------------------------------
    slide8 = prs.slides.add_slide(blank_slide_layout)
    apply_background(slide8)
    add_header(slide8, "Competitive Advantage & Market Differentiation", "COMPARISON MATRIX", "How Golden Hour Plus outperforms traditional emergency response systems")

    comp_w = Inches(3.65)
    add_card(slide8, Inches(0.8), Inches(2.0), comp_w, Inches(4.8), "Traditional 911 / 108", [
        "❌ 100% manual phone triage operators.",
        "❌ Call queues and long verbal questionnaires.",
        "❌ Dispatches without knowing hospital bed capacity.",
        "❌ Zero automated alerts to patient's family.",
        "❌ High risk of location miscommunication."
    ], "TRADITIONAL 911", COLOR_MUTED)

    add_card(slide8, Inches(4.8), Inches(2.0), comp_w, Inches(4.8), "Generic SOS Apps", [
        "⚠️ Sends simple SMS with GPS link only.",
        "❌ No clinical symptom intelligence or triage.",
        "❌ No integration with hospital ER departments.",
        "❌ No real-time ambulance routing or tracking.",
        "❌ No voice AI or medical history analysis."
    ], "BASIC SOS APPS", COLOR_SECONDARY)

    add_card(slide8, Inches(8.8), Inches(2.0), comp_w, Inches(4.8), "Golden Hour Plus", [
        "✅ Real-Time AI Voice & Text Medical Triage.",
        "✅ Dynamic ML Risk Engine with fail-safe rules.",
        "✅ Smart Hospital Matchmaking (ICU/Beds/Doctors).",
        "✅ Automated Ambulance Fleet Optimization.",
        "✅ Omnichannel Alerts (Call, SMS, WhatsApp)."
    ], "⭐ OUR ADVANTAGE", COLOR_PRIMARY)

    slide8.notes_slide.notes_text_frame.text = (
        "Speaker Notes: Traditional emergency services rely on manual call takers and lack data synchronization. "
        "Basic SOS apps only send SMS messages. Golden Hour Plus provides an end-to-end clinical triage and dispatch network."
    )

    # -------------------------------------------------------------
    # SLIDE 9: Market Impact & Traction
    # -------------------------------------------------------------
    slide9 = prs.slides.add_slide(blank_slide_layout)
    apply_background(slide9)
    add_header(slide9, "Quantifiable Impact & Market Opportunity", "IMPACT & METRICS", "Transforming emergency response efficiency and saving lives globally")

    add_metric_card(slide9, Inches(0.8), Inches(2.0), Inches(3.6), Inches(2.0), "45%", "Response Time Reduction", "From distress to dispatch and hospital confirmation", COLOR_SUCCESS)
    add_metric_card(slide9, Inches(4.8), Inches(2.0), Inches(3.6), Inches(2.0), "0%", "Hospital Diversion Risk", "Guaranteed bed & specialist availability matching", COLOR_PRIMARY)
    add_metric_card(slide9, Inches(8.8), Inches(2.0), Inches(3.6), Inches(2.0), "$42B+", "Emergency Care Market", "Total Addressable Market in EMS & Digital Health", COLOR_ACCENT)

    add_card(slide9, Inches(0.8), Inches(4.3), Inches(5.7), Inches(2.5), "Target Stakeholders", [
        "Direct Consumers: Elderly citizens, cardiac patients, solo workers, and travelers.",
        "Private Hospital Networks: Seamless pre-arrival triage data and optimized patient intake.",
        "Municipal EMS & Smart Cities: Centralized AI dispatch orchestration to reduce fleet idle time."
    ], "🎯", COLOR_SECONDARY)

    add_card(slide9, Inches(6.8), Inches(4.3), Inches(5.7), Inches(2.5), "Clinical & Social Impact", [
        "Higher survival rates for myocardial infarction (heart attack), stroke, and acute trauma.",
        "Elimination of cognitive burden on panicked family members during crises.",
        "Significant reduction in emergency department congestion and wait times."
    ], "❤️", COLOR_SUCCESS)

    slide9.notes_slide.notes_text_frame.text = (
        "Speaker Notes: Golden Hour Plus cuts emergency response times by up to 45% while ensuring zero hospital diversions. "
        "This unlocks a massive global market opportunity while delivering profound humanitarian impact."
    )

    # -------------------------------------------------------------
    # SLIDE 10: Future Roadmap
    # -------------------------------------------------------------
    slide10 = prs.slides.add_slide(blank_slide_layout)
    apply_background(slide10)
    add_header(slide10, "Strategic Product Roadmap & Scaling", "FUTURE ROADMAP", "Milestones for advancing from MVP to global emergency infrastructure")

    road_w = Inches(2.7)
    add_card(slide10, Inches(0.8), Inches(2.0), road_w, Inches(4.8), "Phase 1: Present", [
        "Core Mobile App (React Native).",
        "FastAPI Backend & Risk Engine.",
        "Whisper AI Voice Triage.",
        "Twilio & WhatsApp Alert Cascade.",
        "Hospital & Ambulance Matchmaker."
    ], "Q1-Q2 (DEPLOYED)", COLOR_PRIMARY)

    add_card(slide10, Inches(3.75), Inches(2.0), road_w, Inches(4.8), "Phase 2: IoT Sync", [
        "Wearable BLE Integration (Apple Watch, Fitbit, Garmin).",
        "Autonomous Fall Detection & Crash Sensor Triggers.",
        "Continuous ECG & SpO2 anomaly telemetry."
    ], "Q3 (NEAR TERM)", COLOR_ACCENT)

    add_card(slide10, Inches(6.7), Inches(2.0), road_w, Inches(4.8), "Phase 3: Integration", [
        "HL7 / FHIR Standard EHR Integration with National Hospitals.",
        "Real-Time Traffic Light Green-Corridor Preemption for Ambulances.",
        "Doctor Tele-Consultation in-transit."
    ], "Q4 (SCALE)", COLOR_SECONDARY)

    add_card(slide10, Inches(9.65), Inches(2.0), road_w, Inches(4.8), "Phase 4: Autonomous", [
        "Drone AED (Defibrillator) and Epipen First-Responder Delivery.",
        "Predictive EMS Fleet Staging via Citywide Heatmap Analytics.",
        "Multilingual Global Emergency Voice AI."
    ], "2027+ (VISION)", COLOR_SUCCESS)

    slide10.notes_slide.notes_text_frame.text = (
        "Speaker Notes: Our roadmap expands from our completed core platform into wearable IoT health telemetry, "
        "hospital EHR standards (FHIR), citywide green-corridor ambulance prioritization, and autonomous drone first-response."
    )

    # -------------------------------------------------------------
    # SLIDE 11: Rigorous Testing & Evaluation Benchmark Results
    # -------------------------------------------------------------
    slide11 = prs.slides.add_slide(blank_slide_layout)
    apply_background(slide11)
    add_header(
        slide11,
        "System Evaluation & Empirical Benchmarks",
        "EVALUATION & METRICS",
        "Comprehensive empirical testing across clinical accuracy, response time, false-positive filtering, and latency."
    )

    # 4 Cards Layout
    c1 = add_card(slide11, Inches(0.8), Inches(2.1), Inches(2.75), Inches(4.8), "AI Model Metrics", [
        "Test Set: 1,250 held-out samples",
        "Overall Accuracy: 97.20%",
        "Weighted Precision: 97.21%",
        "Weighted Recall: 97.20%",
        "Weighted F1-Score: 97.20%",
        "Confusion Matrix: 341/354 Critical, 441/450 Moderate, 433/446 Low correctly identified",
    ], "97.2% ACC", COLOR_PRIMARY)

    c2 = add_card(slide11, Inches(3.8), Inches(2.1), Inches(2.75), Inches(4.8), "False-Positive Reduction", [
        "Evaluated: 15 clinical test scenarios",
        "Exercise Spikes Filtered: 6/6 (100%)",
        "Real Emergencies Escalated: 9/9 (100%)",
        "Anti-False-Alarm Accuracy: 100%",
        "Pre-dispatch validation layer prevents unnecessary fleet rollout",
    ], "100% SPECIFICITY", COLOR_SUCCESS)

    c3 = add_card(slide11, Inches(6.8), Inches(2.1), Inches(2.75), Inches(4.8), "Dispatch & Route Speedup", [
        "Tested across 5 urban zones",
        "Naive Baseline ETA: 19.0 mins",
        "Golden Hour+ ETA: 3.2 mins",
        "Average Time Saved: 15.7 mins",
        "Improvement: 82.9% faster EMS arrival via Green Corridor priority",
    ], "82.9% FASTER", COLOR_SECONDARY)

    c4 = add_card(slide11, Inches(9.8), Inches(2.1), Inches(2.75), Inches(4.8), "Voice & E2E Latency", [
        "English Speech Acc: 98.50%",
        "Hindi / Hinglish Acc: 96.78%",
        "Kannada / Regional Acc: 94.66%",
        "Overall Speech Acc: 96.65%",
        "End-to-End Latency: 1.27 seconds (speech input to SMS/call dispatched)",
        "Exceeds < 8s target by 4.5x",
    ], "1.27s LATENCY", COLOR_ACCENT)

    slide11.notes_slide.notes_text_frame.text = (
        "Speaker Notes: Here are the empirical results from our testing and evaluation phase. "
        "Our Random Forest risk model achieved 97.2% F1-score on a held-out test set of 1,250 cases. "
        "The Phase 3 validation filter successfully stopped 100% of exercise-induced false alarms while preserving 100% emergency escalation. "
        "Green corridor route optimization reduced average response time from 19 minutes down to 3.2 minutes—an 82.9% speedup. "
        "Our multilingual voice recognition averaged 96.65% across English, Hindi, and Kannada, with a total end-to-end latency of just 1.27 seconds."
    )

    # -------------------------------------------------------------
    # SLIDE 12: Summary & Conclusion
    # -------------------------------------------------------------
    slide12 = prs.slides.add_slide(blank_slide_layout)
    apply_background(slide12)

    # Big decorative box
    d_card = slide12.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(1.5), Inches(1.2), Inches(10.333), Inches(5.1))
    d_card.fill.solid()
    d_card.fill.fore_color.rgb = COLOR_CARD
    d_card.line.color.rgb = COLOR_PRIMARY
    d_card.line.width = Pt(2.5)

    dtb = slide12.shapes.add_textbox(Inches(2.0), Inches(1.6), Inches(9.333), Inches(4.3))
    dtf = dtb.text_frame
    dtf.word_wrap = True

    dp1 = dtf.paragraphs[0]
    dp1.text = "GOLDEN HOUR PLUS"
    dp1.font.size = Pt(36)
    dp1.font.bold = True
    dp1.font.color.rgb = COLOR_PRIMARY
    dp1.space_after = Pt(12)

    dp2 = dtf.add_paragraph()
    dp2.text = "Because in Medical Emergencies, Every Second is the Difference Between Life and Death."
    dp2.font.size = Pt(20)
    dp2.font.bold = True
    dp2.font.color.rgb = COLOR_TEXT
    dp2.space_after = Pt(24)

    dp3 = dtf.add_paragraph()
    dp3.text = "• AI-Driven Voice & Vitals Triage with Zero Human Latency (1.27s End-to-End)\n• Guaranteed Nearest Resource Allocation for Ambulances & ICU Beds (82.9% Faster Arrival)\n• Synchronized Real-Time Emergency Broadcast across All Channels"
    dp3.font.size = Pt(15)
    dp3.font.color.rgb = COLOR_ACCENT
    dp3.space_after = Pt(24)

    dp4 = dtf.add_paragraph()
    dp4.text = "Thank You! Questions & Live Demo"
    dp4.font.size = Pt(18)
    dp4.font.bold = True
    dp4.font.color.rgb = COLOR_SUCCESS

    slide12.notes_slide.notes_text_frame.text = (
        "Speaker Notes: Thank you for your time. Golden Hour Plus is ready to bridge the emergency care gap. "
        "We welcome your questions and are excited to demonstrate the live platform."
    )

    prs.save(output_path)
    print(f"Presentation saved successfully to: {output_path}")

if __name__ == "__main__":
    create_presentation()
