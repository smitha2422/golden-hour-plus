"""
Live Cardiac Pulse Dashboard for Arduino Optical Pulse Sensor
Golden Hour+ Validated Waveform & BPM Monitor

Requires Arduino sketch pulse_plotter.ino running on COM3 at 115200 baud.
Prints lines like: Heartbeat:535,BPM:74,Contact:1,Valid:1,Amp:45,Risk:12,Beats:15

Install:   pip install pyserial matplotlib
Run:       python pulse_dashboard.py [optional_port]
           e.g. python pulse_dashboard.py COM3

NOTE: Closes Arduino Serial Monitor / Plotter first (only one program can use COM3).
PROTOTYPE NOTICE: For demonstration & education. Not a certified clinical diagnostic tool alone.
"""

import csv
import sys
import time
import datetime
import collections
import requests

import serial
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation

# ---------------- SETTINGS ----------------
PORT = "COM3"
API_URL = "http://127.0.0.1:8000"
SOURCE_MODE = "AUTO"  # "SERIAL", "API", or "AUTO"

if len(sys.argv) > 1:
    arg = sys.argv[1].strip()
    if arg.startswith("http://") or arg.startswith("https://"):
        API_URL = arg
        SOURCE_MODE = "API"
    elif arg == "--api":
        SOURCE_MODE = "API"
    elif not arg.startswith("-"):
        PORT = arg
        SOURCE_MODE = "SERIAL"

BAUD = 115200
WAVE_POINTS = 300        # ~6 seconds of photoplethysmogram (PPG) waveform
TREND_POINTS = 300       # ~5 minutes of BPM history
ALERT_AFTER_SEC = 10     # abnormal sustained this long -> emergency banner
LOG_FILE = "pulse_log.csv"
# ------------------------------------------

GREEN = "#10b981"
AMBER = "#f59e0b"
ORANGE = "#ea580c"
RED = "#dc2626"
GRAY = "#64748b"


def classify_cardiac_state(bpm, is_valid, has_contact, is_stale=False):
    """
    Returns (label, color, signal_quality, beat_detection, risk_classification, is_abnormal)
    Separates physical sensor contact from heart-rate risk classification.
    """
    if is_stale:
        return (
            "Sensor Disconnected / Stale Data",
            GRAY,
            "No signal (timeout)",
            "Awaiting fresh packets",
            "Unavailable",
            False,
        )

    if not has_contact or bpm <= 0:
        return (
            "Waiting for a stable, validated pulse signal…",
            GRAY,
            "Awaiting signal",
            "Not yet validated",
            "Unavailable",
            False,
        )

    if not is_valid:
        return (
            "Acquiring pulse rhythm... Keep still",
            AMBER,
            "Acquiring signal",
            "Validating rhythm (need 3 consistent beats)",
            "Pending validation",
            False,
        )

    if bpm < 40:
        return (
            "CRITICAL: Severe Bradycardia (<40 BPM)",
            RED,
            "Good",
            "Validated rhythm",
            "Critical",
            True,
        )
    elif bpm < 60:
        return (
            "MILD BRADYCARDIA: Low Resting Pulse (40-59 BPM)",
            AMBER,
            "Good",
            "Validated rhythm",
            "Medium",
            False,
        )
    elif bpm <= 100:
        return (
            "NORMAL: Healthy Resting Cardiac Rhythm (60-100 BPM)",
            GREEN,
            "Strong",
            "Validated rhythm",
            "Low Risk (Normal)",
            False,
        )
    elif bpm <= 120:
        return (
            "ELEVATED: Mild Tachycardia (101-120 BPM)",
            AMBER,
            "Good",
            "Validated rhythm",
            "Medium Risk",
            False,
        )
    elif bpm <= 140:
        return (
            "HIGH PULSE: Cardiac Strain (121-140 BPM)",
            ORANGE,
            "Good",
            "Validated rhythm",
            "High Risk",
            True,
        )
    else:
        return (
            "CRITICAL: Acute Tachycardia (>140 BPM)",
            RED,
            "Good",
            "Validated rhythm",
            "Critical Heart Attack Risk",
            True,
        )


ser = None

if SOURCE_MODE == "AUTO":
    # Prioritize FastAPI API first so Arduino COM3 remains free for iot_bridge.py
    try:
        r = requests.get(f"{API_URL}/iot-heart-rate/1", timeout=0.6)
        if r.status_code == 200:
            SOURCE_MODE = "API"
            print(f"[MODE: FASTAPI API] Connected to live backend at {API_URL}.")
            print("  (Arduino COM3 is managed exclusively by iot_bridge.py — zero port contention!)")
    except Exception:
        pass

    if SOURCE_MODE == "AUTO":
        # Fallback to direct serial only if FastAPI is offline
        try:
            ser = serial.Serial(PORT, BAUD, timeout=0.05)
            SOURCE_MODE = "SERIAL"
            print(f"[MODE: SERIAL] Connected directly to Arduino on {PORT} at {BAUD} baud.")
            time.sleep(1.0)
        except Exception as e:
            print(f"Cannot connect to FastAPI ({API_URL}) or open serial port {PORT}: {e}")
            print("Start backend first: python -m uvicorn main:app --app-dir backend --port 8000")
            sys.exit(1)
elif SOURCE_MODE == "API":
    print(f"[MODE: FASTAPI API] Reading live telemetry from {API_URL}/iot-heart-rate/1...")
else:
    try:
        ser = serial.Serial(PORT, BAUD, timeout=0.05)
        print(f"[MODE: SERIAL] Connected directly to Arduino on {PORT} at {BAUD} baud.")
        time.sleep(1.0)
    except Exception as e:
        print(f"Cannot open {PORT}: {e}")
        print("Tip: If iot_bridge.py is running, launch dashboard in API mode: python pulse_dashboard.py --api")
        sys.exit(1)

wave = collections.deque([512] * WAVE_POINTS, maxlen=WAVE_POINTS)
trend = collections.deque(maxlen=TREND_POINTS)
bpm_now = 0
contact_now = False
valid_now = False
last_packet_time = 0.0
session = []
abnormal_since = None
last_log = 0

try:
    logf = open(LOG_FILE, "a", newline="")
    logw = csv.writer(logf)
    if logf.tell() == 0:
        logw.writerow(["time", "bpm", "signal_quality", "beat_detection", "risk_classification"])
except Exception:
    logf = None
    logw = None

from matplotlib.widgets import Button

# ---------------- FIGURE SETUP ----------------
fig = plt.figure(figsize=(12, 8.0), facecolor="#0f172a")
fig.canvas.manager.set_window_title("Golden Hour+ Validated Pulse Monitor & 60s Measurement")

# Waveform and Trend axes
ax_wave = fig.add_axes([0.08, 0.35, 0.86, 0.22], facecolor="#1e293b")
ax_trend = fig.add_axes([0.08, 0.07, 0.86, 0.22], facecolor="#1e293b")

# Mode 1: Header and Continuous Live Heart Rate
txt_title = fig.text(0.5, 0.965, "GOLDEN HOUR+ REAL-TIME CARDIAC MONITOR", ha="center", fontsize=15, weight="bold", color="#f8fafc")
txt_bpm = fig.text(0.36, 0.84, "--", ha="center", va="center", fontsize=66, weight="bold", color=GRAY)
txt_bpm_unit = fig.text(0.36, 0.77, "LIVE BPM", ha="center", fontsize=12, weight="bold", color="#94a3b8")
txt_status = fig.text(0.36, 0.725, "Waiting for a stable, validated pulse signal…", ha="center", fontsize=13, weight="bold", color=GRAY)
txt_details = fig.text(0.36, 0.675, "Signal: Awaiting signal  |  Detection: Not yet validated  |  Risk: Unavailable", ha="center", fontsize=10, color="#94a3b8")
txt_alert = fig.text(0.36, 0.625, "", ha="center", fontsize=12, weight="bold", color="white")

# Mode 2: Dedicated 60-Second Measurement Panel
ax_btn = fig.add_axes([0.72, 0.89, 0.22, 0.05])
btn_start = Button(ax_btn, 'Start 60s Test [Space]', color='#0284c7', hovercolor='#0369a1')
btn_start.label.set_color('white')
btn_start.label.set_fontsize(10)
btn_start.label.set_weight('bold')

txt_sess_title = fig.text(0.83, 0.855, "60-SECOND MEASUREMENT", ha="center", fontsize=11, weight="bold", color="#38bdf8")
txt_timer = fig.text(0.83, 0.795, "00:60", ha="center", va="center", fontsize=38, weight="bold", color="#64748b")
txt_sess_state = fig.text(0.83, 0.735, "Status: Ready to measure", ha="center", fontsize=10, color="#94a3b8")
txt_sess_beats = fig.text(0.83, 0.705, "Valid Beats: --", ha="center", fontsize=11, weight="bold", color="#cbd5e1")
txt_report_box = fig.text(
    0.83, 0.635,
    "Final Report: Awaiting 60s test",
    ha="center", va="center", fontsize=9, color="#cbd5e1",
    bbox=dict(facecolor="#1e293b", edgecolor="#334155", boxstyle="round,pad=0.5")
)

(line_wave,) = ax_wave.plot(range(WAVE_POINTS), list(wave), color="#38bdf8", lw=1.8)
ax_wave.set_ylim(0, 1023)
ax_wave.set_xlim(0, WAVE_POINTS)
ax_wave.set_title("Live Optical Photoplethysmogram (PPG) Waveform", fontsize=11, color="#cbd5e1")
ax_wave.set_xticks([])
ax_wave.grid(alpha=0.2, color="#64748b")
for spine in ax_wave.spines.values():
    spine.set_color("#334155")

ax_trend.axhspan(60, 100, color=GREEN, alpha=0.15, label="Normal Resting Range (60-100 BPM)")
(line_trend,) = ax_trend.plot([], [], color="#38bdf8", lw=2)
ax_trend.set_ylim(30, 160)
ax_trend.set_xlim(0, TREND_POINTS)
ax_trend.set_title("BPM Trend History (Valid Beats Only)", fontsize=11, color="#cbd5e1")
ax_trend.set_ylabel("BPM", color="#94a3b8")
ax_trend.tick_params(colors="#94a3b8")
ax_trend.grid(alpha=0.2, color="#64748b")
for spine in ax_trend.spines.values():
    spine.set_color("#334155")
legend = ax_trend.legend(loc="upper right", fontsize=9, facecolor="#1e293b", edgecolor="#334155")
for text in legend.get_texts():
    text.set_color("#cbd5e1")


def read_serial():
    global bpm_now, contact_now, valid_now, last_packet_time
    while ser.in_waiting:
        line = ser.readline().decode(errors="ignore").strip()
        if not line or "BPM:" not in line.upper():
            continue
        try:
            parts = {}
            for item in line.split(","):
                if ":" in item:
                    k, v = item.split(":", 1)
                    parts[k.strip().lower()] = v.strip()

            def _to_int(val, default=0):
                try:
                    return int(round(float(val)))
                except Exception:
                    return default

            last_packet_time = time.time()

            if "bpm" in parts:
                bpm_now = _to_int(parts["bpm"], 0)

            if "contact" in parts:
                c_val = str(parts["contact"]).lower()
                contact_now = c_val in ("1", "true", "yes", "good")
            elif "signal" in parts:
                contact_now = (parts["signal"].upper() == "GOOD") or (bpm_now > 0)
            else:
                contact_now = (bpm_now > 0)

            if "valid" in parts:
                v_val = str(parts["valid"]).lower()
                valid_now = (v_val in ("1", "true", "yes")) or (_to_int(v_val) >= 1)
            elif "signal" in parts:
                valid_now = (parts["signal"].upper() == "GOOD" and bpm_now > 0)
            else:
                valid_now = (bpm_now > 0)

            if not contact_now:
                bpm_now = 0
                valid_now = False

            # Genuine optical waveform only - no simulated fallbacks
            if "heartbeat" in parts:
                wave.append(_to_int(parts["heartbeat"], 512))
        except Exception:
            continue


ACTIVE_PATIENT_ID = 1


def _resolve_active_patient_id():
    global ACTIVE_PATIENT_ID
    try:
        r = requests.get(f"{API_URL}/api/pulse/active-patient", timeout=1.0)
        if r.status_code == 200:
            pid = r.json().get("active_patient_id") or r.json().get("patient_id")
            if pid:
                ACTIVE_PATIENT_ID = int(pid)
                return ACTIVE_PATIENT_ID
    except Exception:
        pass
    try:
        r = requests.get(f"{API_URL}/profiles", timeout=1.0)
        if r.status_code == 200:
            profs = r.json()
            if isinstance(profs, list) and profs:
                ACTIVE_PATIENT_ID = int(profs[-1]["id"])
    except Exception:
        pass
    return ACTIVE_PATIENT_ID


def read_api():
    global bpm_now, contact_now, valid_now, last_packet_time
    try:
        r = requests.get(f"{API_URL}/iot-heart-rate/{ACTIVE_PATIENT_ID}", timeout=0.8)
        if r.status_code == 200:
            d = r.json()
            is_stale = d.get("is_stale", False)
            if not is_stale:
                last_packet_time = time.time()
                try:
                    bpm_now = int(round(float(d.get("bpm", 0))))
                except Exception:
                    bpm_now = 0
                contact_now = bool(d.get("contact", False))
                valid_now = bool(d.get("valid", False))
                if "raw_heartbeat" in d:
                    try:
                        wave.append(int(round(float(d["raw_heartbeat"]))))
                    except Exception:
                        pass
            else:
                bpm_now = 0
                contact_now = False
                valid_now = False
    except Exception:
        pass


def read_data():
    if SOURCE_MODE == "API":
        read_api()
    elif ser is not None:
        read_serial()


last_session_poll = 0.0
last_patient_poll = 0.0


def on_start_clicked(event=None):
    if SOURCE_MODE == "API":
        try:
            requests.post(f"{API_URL}/api/pulse/measurement/start", json={"patient_id": ACTIVE_PATIENT_ID, "duration_sec": 60}, timeout=1.0)
        except Exception as e:
            print(f"[START ERROR]: {e}")
    else:
        try:
            from backend.measurement_service import measurement_manager
            measurement_manager.start_session(patient_id=ACTIVE_PATIENT_ID, duration_sec=60)
        except Exception as e:
            print(f"[START ERROR]: {e}")


btn_start.on_clicked(on_start_clicked)


def on_key_press(event):
    if event.key == ' ':
        on_start_clicked()


fig.canvas.mpl_connect('key_press_event', on_key_press)


def update(_frame):
    global abnormal_since, last_log, bpm_now, contact_now, valid_now, last_session_poll, last_patient_poll
    now = time.time()
    if SOURCE_MODE == "API" and (now - last_patient_poll >= 5.0 or last_patient_poll == 0.0):
        last_patient_poll = now
        _resolve_active_patient_id()
    read_data()

    # Problem 2 Fix: Clear stale reading if no fresh packet received within 1.8 seconds
    is_stale = (last_packet_time == 0.0) or (now - last_packet_time > 1.8)
    if is_stale:
        bpm_now = 0
        valid_now = False
        contact_now = False

    label, colour, sig_qual, beat_det, risk_class, abnormal = classify_cardiac_state(
        bpm_now, valid_now, contact_now, is_stale=is_stale
    )

    # Poll 60-Second Measurement Status every 200ms
    if now - last_session_poll >= 0.20:
        last_session_poll = now
        sess_data = None
        if SOURCE_MODE == "API":
            try:
                sr = requests.get(f"{API_URL}/api/pulse/measurement/status/{ACTIVE_PATIENT_ID}", timeout=0.8)
                if sr.status_code == 200:
                    sess_data = sr.json()
            except Exception:
                pass
        else:
            try:
                from backend.measurement_service import measurement_manager
                sess_data = measurement_manager.get_status(ACTIVE_PATIENT_ID)
            except Exception:
                pass

        if sess_data:
            state = sess_data.get("state", "IDLE")
            rem = sess_data.get("seconds_remaining", 60)
            beats_cnt = sess_data.get("valid_beats_counted", 0)
            report = sess_data.get("latest_report")

            if state == "MEASURING":
                txt_timer.set_text(f"00:{rem:02d}")
                txt_timer.set_color("#38bdf8")
                txt_sess_state.set_text("Measuring... Keep hand relaxed")
                txt_sess_beats.set_text(f"Valid Beats: {beats_cnt} / 60s")
            elif state == "WAITING_FOR_STABLE_SIGNAL":
                txt_timer.set_text("00:60")
                txt_timer.set_color(AMBER)
                txt_sess_state.set_text("Waiting for stable rhythm...")
                txt_sess_beats.set_text("Valid Beats: Awaiting lock")
            elif state == "COMPLETED" and report:
                txt_timer.set_text("00:00")
                txt_timer.set_color(GREEN)
                txt_sess_state.set_text("Measurement Complete!")
                txt_sess_beats.set_text(f"Final Count: {report.get('total_valid_beats', 0)} beats")
                cat = report.get("interpretation", "Completed")
                avg = report.get("avg_bpm", 0)
                txt_report_box.set_text(
                    f"FINAL 60s REPORT\nAvg Rate: {avg} BPM\nCategory: {cat}\nQuality: {report.get('signal_quality', 'Good')}"
                )
                txt_report_box.set_bbox(dict(facecolor="#1e293b", edgecolor=report.get("color", GREEN), boxstyle="round,pad=0.5"))
            elif state == "ABORTED":
                txt_timer.set_text("ABORT")
                txt_timer.set_color(RED)
                txt_sess_state.set_text("Contact lost during test")
                txt_sess_beats.set_text("Valid Beats: --")
                txt_report_box.set_text("Measurement Aborted:\nFinger removed during test")
                txt_report_box.set_bbox(dict(facecolor="#1e293b", edgecolor=RED, boxstyle="round,pad=0.5"))

    # Log once per second
    if now - last_log >= 1.0:
        last_log = now
        if valid_now and bpm_now > 0:
            trend.append(bpm_now)
            session.append(bpm_now)
        else:
            trend.append(float("nan"))

        if logw and logf:
            try:
                logw.writerow([
                    datetime.datetime.now().isoformat(timespec="seconds"),
                    bpm_now if valid_now else 0,
                    sig_qual,
                    beat_det,
                    risk_class,
                ])
                logf.flush()
            except Exception:
                pass

    # Sustained abnormal evaluation (only for validated genuine beats)
    if valid_now and abnormal:
        if abnormal_since is None:
            abnormal_since = now
    else:
        abnormal_since = None

    display_bpm = str(bpm_now) if (valid_now and bpm_now > 0) else "--"
    txt_bpm.set_text(display_bpm)
    txt_bpm.set_color(colour)
    txt_status.set_text(label)
    txt_status.set_color(colour)

    txt_details.set_text(
        f"Signal quality: {sig_qual}   |   Beat detection: {beat_det}   |   Risk: {risk_class}"
    )

    if abnormal_since and (now - abnormal_since >= ALERT_AFTER_SEC):
        secs = int(now - abnormal_since)
        txt_alert.set_text(f"🚨 ALERT: Sustained abnormal cardiac rhythm for {secs}s! Seek medical evaluation.")
        txt_alert.set_bbox(dict(facecolor=RED, edgecolor="none", pad=6))
    else:
        txt_alert.set_text("")
        txt_alert.set_bbox(dict(facecolor="none", edgecolor="none", pad=0))

    line_wave.set_ydata(list(wave))
    line_trend.set_data(range(len(trend)), list(trend))
    return line_wave, line_trend


ani = FuncAnimation(fig, update, interval=50, blit=False, cache_frame_data=False)

try:
    plt.show()
finally:
    if ser:
        try:
            ser.close()
        except Exception:
            pass
    if logf:
        try:
            logf.close()
        except Exception:
            pass
