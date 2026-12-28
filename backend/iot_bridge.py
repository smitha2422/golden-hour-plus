"""
Golden Hour+ Validated IoT Bridge & Cardiac Telemetry Gateway
Connects Arduino Uno PulseSensor (auto-detected serial port, 115200 baud) to FastAPI backend.
Transmits live BPM, contact detection, and rhythm validation state.
"""

import argparse
import time
import re
import sys
import os

# Ensure safe console printing on Windows cmd / PowerShell cp1252
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import serial
import serial.tools.list_ports
import requests


DEFAULT_PORT = "auto"
DEFAULT_BAUD = 115200
DEFAULT_USER_ID = 1
BACKEND_URL = "http://127.0.0.1:8000/api/pulse/readings"


def list_available_ports():
    ports = serial.tools.list_ports.comports()
    if not ports:
        print("  [WARN] No COM ports detected.")
        return []
    print("  Available ports:")
    for p in ports:
        print(f"    - {p.device}: {p.description}")
    return [p.device for p in ports]


def _pick_preferred_port(all_ports=None):
    """Prefer Arduino / FTDI / CH340 / CP210 / USB Serial over virtual Bluetooth ports."""
    if all_ports is None:
        all_ports = list(serial.tools.list_ports.comports())
    if not all_ports:
        return None
    preferred = [
        p.device
        for p in all_ports
        if any(
            k in f"{p.description} {p.hwid}".upper()
            for k in ("ARDUINO", "USB SERIAL", "FTDI", "0403:6001", "CH340", "CP210", "1A86")
        )
    ]
    return preferred[0] if preferred else all_ports[0].device


def parse_pulse_data(raw_line):
    """
    Parses structured telemetry OR raw test sketch lines:
      1. Heartbeat:<raw>,BPM:<bpm>,Contact:<0|1>,Valid:<0|1>,Amp:<amp>,Risk:<risk>,Beats:<count>
      2. RAW:<raw> (from arduino/raw_sensor_test/raw_sensor_test.ino)
      3. S<raw> (PulseSensor Playground standard raw signal output)
      4. Bare integer ADC reading (e.g. "520") from simple Serial Monitor test sketch
    """
    if not raw_line:
        return None

    clean_line = raw_line.strip()
    upper_line = clean_line.upper()

    # Support RAW:<val> test sketch
    if upper_line.startswith("RAW:"):
        try:
            raw_val = int(round(float(clean_line.split(":", 1)[1].strip())))
            if 0 <= raw_val <= 1023:
                return {
                    "bpm": 0,
                    "heartbeat": raw_val,
                    "contact": False,
                    "valid": False,
                    "amp": 0,
                    "risk": 0,
                    "beats": 0,
                    "is_beat": False,
                    "has_contact_field": False,
                    "has_valid_field": False,
                    "has_beat_field": False,
                }
        except Exception:
            return None

    # Support PulseSensor Playground S<val> format (e.g. "S512")
    if len(clean_line) >= 2 and clean_line[0] in ("S", "s") and clean_line[1:].isdigit():
        raw_val = int(clean_line[1:])
        if 0 <= raw_val <= 1023:
            return {
                "bpm": 0,
                "heartbeat": raw_val,
                "contact": False,
                "valid": False,
                "amp": 0,
                "risk": 0,
                "beats": 0,
                "is_beat": False,
                "has_contact_field": False,
                "has_valid_field": False,
                "has_beat_field": False,
            }

    # Support bare integer reading (0..1023)
    if clean_line.isdigit():
        raw_val = int(clean_line)
        if 0 <= raw_val <= 1023:
            return {
                "bpm": 0,
                "heartbeat": raw_val,
                "contact": False,
                "valid": False,
                "amp": 0,
                "risk": 0,
                "beats": 0,
                "is_beat": False,
                "has_contact_field": False,
                "has_valid_field": False,
                "has_beat_field": False,
            }

    if "BPM:" not in upper_line and "HEARTBEAT:" not in upper_line:
        return None

    try:
        parts = {}
        for item in raw_line.split(","):
            if ":" in item:
                k, v = item.split(":", 1)
                parts[k.strip().lower()] = v.strip()

        def _to_int(val, default=0):
            try:
                return int(round(float(val)))
            except Exception:
                return default

        bpm = _to_int(parts.get("bpm", 0))
        heartbeat = _to_int(parts.get("heartbeat", 512), 512)

        if "contact" in parts:
            c_val = str(parts.get("contact", "")).lower()
            contact = c_val in ("1", "true", "yes", "good")
        elif "signal" in parts:
            contact = (parts.get("signal", "").upper() == "GOOD") or (bpm > 0)
        else:
            contact = (bpm > 0) or (80 < heartbeat < 980)

        if "valid" in parts:
            v_val = str(parts.get("valid", "")).lower()
            valid = (v_val in ("1", "true", "yes")) or (_to_int(v_val) >= 1)
        elif "signal" in parts:
            valid = (parts.get("signal", "").upper() == "GOOD" and bpm > 0)
        else:
            valid = (bpm > 0)

        amp = _to_int(parts.get("amp", 0))
        risk = _to_int(parts.get("risk", 0))
        beats = _to_int(parts.get("beats", parts.get("beats60", 0)))
        is_beat = _to_int(parts.get("beat", 0)) == 1

        return {
            "bpm": bpm,
            "heartbeat": heartbeat,
            "contact": contact,
            "valid": valid,
            "amp": amp,
            "risk": risk,
            "beats": beats,
            "is_beat": is_beat,
            "has_contact_field": "contact" in parts,
            "has_valid_field": "valid" in parts,
            "has_beat_field": "beat" in parts,
        }
    except Exception:
        return None


def get_risk_assessment(bpm, is_valid):
    if not is_valid or bpm <= 0:
        return "[AWAITING SIGNAL]", "Waiting for a stable, validated pulse signal…", False
    if bpm < 40:
        return "[CRITICAL / SEVERE BRADYCARDIA]", "Severe low pulse — emergency evaluation recommended", True
    elif bpm < 60:
        return "[MILD BRADYCARDIA]", "Mild low pulse — monitor resting rhythm", False
    elif bpm <= 100:
        return "[NORMAL / LOW RISK]", "Healthy typical adult resting cardiac range", False
    elif bpm <= 120:
        return "[ELEVATED / MILD TACHYCARDIA]", "Mildly fast pulse — sit down, rest and recheck", False
    elif bpm <= 140:
        return "[HIGH RISK / CARDIAC STRAIN]", "High cardiac strain — cease activity and rest", True
    else:
        return "[CRITICAL / EMERGENCY TACHYCARDIA]", "Severe tachycardia — immediate medical attention required", True


_last_backend_warning = 0.0
_http_session = requests.Session()


def send_reading(backend_url, payload):
    """Post a reading with short timeout + keep-alive so serial sampling never stalls."""
    global _last_backend_warning
    try:
        response = _http_session.post(backend_url, json=payload, timeout=0.6)
        if not response.ok and time.time() - _last_backend_warning >= 5:
            print(f"[BACKEND ERROR] POST returned HTTP {response.status_code}: {response.text[:200]}")
            _last_backend_warning = time.time()
        return response
    except requests.RequestException as err:
        if time.time() - _last_backend_warning >= 5:
            print(f"[BACKEND ERROR] Cannot reach {backend_url}: {err}")
            _last_backend_warning = time.time()
        return None


def main():
    parser = argparse.ArgumentParser(description="Golden Hour+ IoT Bridge")
    parser.add_argument("--port", default=DEFAULT_PORT, help="Arduino serial port (default: auto-detect)")
    parser.add_argument("--baud", type=int, default=DEFAULT_BAUD, help="Baud rate (default: 115200)")
    parser.add_argument("--user-id", type=int, default=DEFAULT_USER_ID, help="Patient User ID")
    parser.add_argument("--backend", default=BACKEND_URL, help="FastAPI backend URL")

    args = parser.parse_args()
    port = args.port
    baud = args.baud
    user_id = args.user_id
    backend_url = args.backend

    print("=" * 68)
    print("  [GOLDEN HOUR+] VALIDATED IOT CARDIAC MONITOR & SERIAL BRIDGE")
    print("=" * 68)
    if port.lower() == "auto":
        all_ports = list(serial.tools.list_ports.comports())
        detected_ports = list_available_ports()
        if not detected_ports:
            print("  [WAIT] No Arduino COM port found yet. Plug in USB cable — waiting automatically...")
            while not detected_ports:
                time.sleep(2)
                all_ports = list(serial.tools.list_ports.comports())
                detected_ports = [p.device for p in all_ports]
            list_available_ports()
        if len(detected_ports) > 1:
            port = _pick_preferred_port(all_ports)
            print(f"  [AUTO] Multiple ports found; selected USB serial port: {port}")
        else:
            port = detected_ports[0]

    print(f"Connecting to Arduino on {port} at {baud} baud...")

    # Auto-detect latest user profile from database
    try:
        import sqlite3
        script_dir = os.path.dirname(os.path.abspath(__file__))
        db_candidates = [
            os.path.join(script_dir, "golden_hour.db"),
            os.path.join(os.getcwd(), "golden_hour.db"),
            os.path.join(os.getcwd(), "backend", "golden_hour.db"),
        ]
        for db_p in db_candidates:
            if os.path.exists(db_p):
                conn = sqlite3.connect(db_p)
                cur = conn.cursor()
                row = cur.execute("SELECT id, name FROM user_profiles ORDER BY id DESC LIMIT 1").fetchone()
                if row and row[0]:
                    user_id = row[0]
                    p_name = row[1] if len(row) > 1 else f"Patient #{user_id}"
                    print(f"  [PATIENT] Active Patient #{user_id} ({p_name}) detected from database")
                conn.close()
                break
    except Exception:
        pass

    is_auto = (args.port.lower() == "auto")
    ser = None
    retry_notice_shown = False
    retries = 0
    while ser is None:
        try:
            if is_auto and retries > 0 and (retries % 5 == 0):
                list_available_ports()
                best_port = _pick_preferred_port()
                if best_port and best_port != port:
                    port = best_port
                    print(f"  [AUTO] Detected Arduino on new port: {port}")

            ser = serial.Serial(port=port, baudrate=baud, timeout=1)
            print(f"  [OK] Connected to Pulse Sensor on {port} successfully!\n")
        except (serial.SerialException, PermissionError, OSError) as err:
            if not retry_notice_shown:
                print(f"  [WARN] Port {port} is busy or locked: {err}")
                print("  [TIP] If Arduino IDE Serial Plotter / Monitor is open, close it.")
                print(f"  [WAIT] Waiting for {port} to become available (Ctrl+C to stop)...")
                list_available_ports()
                retry_notice_shown = True
            elif retries % 15 == 0:
                print(f"  [WAIT] Still waiting for {port}... (Ensure Arduino Serial Monitor is closed)")
            retries += 1
            time.sleep(2)
        except Exception as general_err:
            print(f"  [ERROR] Error opening {port}: {general_err}")
            time.sleep(2)

    time.sleep(1.5)
    try:
        ser.reset_input_buffer()
    except Exception:
        pass

    # Wait for FastAPI backend to be responsive (auto-checks port 8000 and fallback 8080)
    candidate_bases = [backend_url.rsplit("/api/", 1)[0]]
    if "127.0.0.1:8000" in backend_url and "http://127.0.0.1:8080" not in candidate_bases:
        candidate_bases.append("http://127.0.0.1:8080")
    backend_ready = False
    for attempt in range(12):
        for base in candidate_bases:
            try:
                resp = requests.get(f"{base}/docs", timeout=1.0)
                if resp.status_code == 200:
                    backend_url = f"{base}/api/pulse/readings"
                    backend_ready = True
                    break
            except Exception:
                pass
        if backend_ready:
            break
        if attempt == 0:
            print("  [WAIT] Waiting for FastAPI server (port 8000 / 8080) to be ready...")
        time.sleep(1.0)
    if backend_ready:
        print(f"  [OK] FastAPI backend is online at {backend_url}!\n")
    else:
        print(f"  [WARN] FastAPI not reachable yet; will keep retrying {backend_url}...\n")

    print("-" * 68)
    print("  [SYSTEM READY] Monitoring live optical pulse sensor on A0.")
    print("  - Fingertip Contact: Gently cover green LED without excessive pressure.")
    print("  - Multi-Beat Validation: Requires 3 consistent beats before lock.")
    print("  - Press Ctrl+C to stop.")
    print("-" * 68)

    last_backend_send = 0
    last_acquire_log = 0.0
    last_standby_log = 0.0
    last_empty_log = 0.0
    unparsed_logged = 0
    last_state = "INIT"
    last_reported_bpm = 0
    last_beat_sent_at = 0.0

    # Ensure backend directory is in path
    cur_dir = os.path.dirname(os.path.abspath(__file__))
    if cur_dir not in sys.path:
        sys.path.insert(0, cur_dir)

    try:
        from heartbeat_detector import HeartbeatDetector
        detector = HeartbeatDetector()
    except Exception:
        detector = None

    try:
        while True:
            try:
                raw_line = ser.readline().decode("utf-8", errors="ignore").strip()
            except (serial.SerialException, OSError) as ser_err:
                print(f"\n  [USB DISCONNECTED] Lost connection to {port}: {ser_err}")
                print("  [AUTO-RECONNECT] Waiting for Arduino USB port to come back (Ctrl+C to stop)...")
                try:
                    ser.close()
                except Exception:
                    pass
                ser = None
                if detector is not None:
                    detector.reset()
                last_state = "INIT"
                last_reported_bpm = 0
                last_beat_sent_at = 0.0
                retries = 0
                while ser is None:
                    time.sleep(2)
                    try:
                        if is_auto:
                            best_port = _pick_preferred_port()
                            if best_port:
                                if best_port != port:
                                    print(f"  [AUTO-RECONNECT] Arduino detected on {best_port} (was {port})")
                                port = best_port
                        ser = serial.Serial(port=port, baudrate=baud, timeout=1)
                        time.sleep(1.5)
                        try:
                            ser.reset_input_buffer()
                        except Exception:
                            pass
                        print(f"  [RECONNECTED] Resumed live Pulse Sensor stream on {port}!\n")
                    except (serial.SerialException, PermissionError, OSError):
                        retries += 1
                        if retries % 10 == 0:
                            print(f"  [WAIT] Still waiting for Arduino on {port}...")
                continue
            now = time.time()
            if not raw_line:
                if now - last_empty_log >= 3.0:
                    last_empty_log = now
                    print(f"  [WAITING FOR ARDUINO] No serial data from {port} (check USB cable, baud=115200, or upload pulse_plotter.ino).")
                continue

            data = parse_pulse_data(raw_line)
            if not data:
                if unparsed_logged < 3:
                    unparsed_logged += 1
                    print(f"  [SERIAL INFO] Received line: {raw_line[:120]}")
                continue

            bpm = data["bpm"]
            heartbeat = data["heartbeat"]
            contact = data["contact"]
            valid = data["valid"]
            risk = data["risk"]
            beats = data["beats"]
            now = time.time()

            is_beat = data.get("is_beat", False)
            det_amp = 0.0
            # Real-time adaptive PPG processing (Dual-Engine Signal Fusion)
            if detector is not None:
                det_beat, det_bpm, det_contact, det_valid, det_amp = detector.process(heartbeat, now)
                if not data.get("has_contact_field"):
                    contact = det_contact
                elif det_contact:
                    contact = True
                if det_beat:
                    is_beat = True
                if bpm <= 0 and det_bpm > 0 and det_valid:
                    bpm = det_bpm
                    valid = True
                    contact = True
                    beats = detector.total_beats
                elif bpm > 0:
                    valid = True
                    contact = True

            # Deduplicate double-triggered beats (330ms refractory window) and drop out-of-range BPM spikes
            if is_beat:
                if (now - last_beat_sent_at) < 0.33:
                    is_beat = False
                else:
                    last_beat_sent_at = now
            if valid and not (35 <= bpm <= 190):
                valid = False
                bpm = 0


            # State 1: No Contact (finger not on sensor)
            if not contact:
                state_changed = last_state != "NO_CONTACT"
                if state_changed:
                    print(f"\n[SENSOR STANDBY] Waiting for finger touch... (raw={heartbeat}, amp={int(det_amp)})")
                    last_state = "NO_CONTACT"
                    last_reported_bpm = 0
                    last_standby_log = now
                elif now - last_standby_log >= 2.0:
                    last_standby_log = now
                    print(f"  [STANDBY] raw={heartbeat:4d} | amp={int(det_amp):3d} | place fingertip flat on green LED...")

                # Clear the displayed BPM immediately on contact loss, then
                # heartbeat the waiting state periodically.
                if state_changed or now - last_backend_send >= 1.0:
                    last_backend_send = now
                    try:
                        send_reading(
                            backend_url,
                            {
                                "patient_id": user_id,
                                "user_id": user_id,
                                "bpm": 0,
                                "heartbeat": heartbeat,
                                "contact": False,
                                "valid": False,
                                "is_beat": False,
                            },
                        )
                    except Exception:
                        pass
                continue

            # State 2: Contact detected, but rhythm still validating
            if contact and not valid:
                state_changed = last_state != "VALIDATING"
                if state_changed:
                    print(f"[ACQUIRING SIGNAL] Contact detected (raw={heartbeat}, amp={int(det_amp)}) — analyzing pulse rhythm... Keep still.")
                    last_state = "VALIDATING"
                    last_reported_bpm = 0
                    last_acquire_log = now
                elif now - last_acquire_log >= 1.0:
                    last_acquire_log = now
                    print(f"  [ACQUIRING] raw={heartbeat:4d} | amp={int(det_amp):3d} | waiting for consistent beats...")

                if state_changed or is_beat or (now - last_backend_send >= 0.15):
                    last_backend_send = now
                    try:
                        send_reading(
                            backend_url,
                            {
                                "patient_id": user_id,
                                "user_id": user_id,
                                "bpm": 0,
                                "heartbeat": heartbeat,
                                "contact": True,
                                "valid": False,
                                "is_beat": is_beat,
                            },
                        )
                    except Exception:
                        pass
                continue

            # State 3: Validated Genuine Beat Rhythm
            if valid and bpm > 0:
                # Send on every detected beat or at least once every 0.5s for live countdown
                should_send = is_beat or (now - last_backend_send >= 0.25) or abs(bpm - last_reported_bpm) >= 1 or last_state != "VALIDATED"
                if should_send:
                    last_backend_send = now
                    last_reported_bpm = bpm
                    last_state = "VALIDATED"

                    status_label, status_desc, is_alert = get_risk_assessment(bpm, True)
                    if risk <= 0:
                        if bpm < 40:
                            risk = 92
                        elif bpm < 60:
                            risk = 28
                        elif bpm <= 100:
                            risk = 12
                        elif bpm <= 120:
                            risk = 38
                        elif bpm <= 140:
                            risk = 68
                        else:
                            risk = 95

                    emergency_flag = False
                    try:
                        resp = send_reading(
                            backend_url,
                            {
                                "patient_id": user_id,
                                "user_id": user_id,
                                "bpm": bpm,
                                "heartbeat": heartbeat,
                                "contact": True,
                                "valid": True,
                                "is_beat": is_beat,
                            },
                        )
                        if resp and resp.ok:
                            emergency_flag = resp.json().get("emergency", False)
                    except Exception:
                        pass

                    sos_notice = "  🚨 [EMERGENCY ALERT SENT]" if emergency_flag else ""

                    print(
                        f"[VALIDATED PULSE]  "
                        f"HR: {bpm:3d} BPM  |  "
                        f"Status: {status_label:<28}  |  "
                        f"Beats: {beats:3d}  |  "
                        f"Amp: {int(det_amp):3d}  |  "
                        f"Risk: {risk}/100{sos_notice}"
                    )

    except KeyboardInterrupt:
        print("\n\n[STOPPED] Pulse Monitor Bridge stopped.")
    finally:
        if ser and ser.is_open:
            ser.close()
        print(f"[DISCONNECTED] Port {port} closed.")


if __name__ == "__main__":
    main()
