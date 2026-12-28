"""
test_raw_sensor.py - Golden Hour+ Sensor Diagnostic Companion
Tests raw analog readings from Arduino Uno on COM3 at 115200 baud.
Compatible with both:
  1. arduino/raw_sensor_test/raw_sensor_test.ino (prints 'RAW:<val>')
  2. arduino/pulse_plotter/pulse_plotter.ino (prints 'Heartbeat:<val>...')
"""

import sys
import time
import serial
import serial.tools.list_ports

PORT = "COM3"
BAUD = 115200
DURATION = 10

if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
    PORT = sys.argv[1]

print("=" * 64)
print("  GOLDEN HOUR+ HARDWARE SENSOR DIAGNOSTIC")
print(f"  Target: {PORT} @ {BAUD} baud | Duration: {DURATION} seconds")
print("=" * 64)

# Verify COM port availability
available = [p.device for p in serial.tools.list_ports.comports()]
if PORT not in available:
    print(f"\n[ERROR] {PORT} not found. Detected ports: {available}")
    sys.exit(1)

try:
    ser = serial.Serial(PORT, BAUD, timeout=1)
except serial.SerialException as e:
    print(f"\n[ERROR] Cannot open {PORT}: {e}")
    print("Ensure Arduino IDE Serial Monitor / Plotter and pulse_dashboard.py are closed.")
    sys.exit(1)

print("\nConnecting to Arduino (waiting 2s for bootloader reset)...")
time.sleep(2.0)
ser.reset_input_buffer()

print(f"\nStarting {DURATION}-second sample collection. Keep sensor state steady...")
samples = []
start_time = time.time()

while time.time() - start_time < DURATION:
    line = ser.readline().decode("utf-8", errors="ignore").strip()
    if not line:
        continue

    val = None
    # Support RAW:xxx format
    if "RAW:" in line:
        try:
            val = int(line.split("RAW:")[1].strip())
        except ValueError:
            pass
    # Support Heartbeat:xxx format
    elif "Heartbeat:" in line:
        for part in line.split(","):
            if part.startswith("Heartbeat:"):
                try:
                    val = int(part.split(":")[1].strip())
                except ValueError:
                    pass

    if val is not None:
        samples.append(val)
        elapsed = time.time() - start_time
        bar_len = min(40, max(1, int((val / 1023.0) * 40)))
        bar = "#" * bar_len
        sys.stdout.write(f"\r[{elapsed:4.1f}s] Sample #{len(samples):<4} ADC: {val:<4} |{bar:<40}|")
        sys.stdout.flush()

ser.close()
print("\n")

if not samples:
    print("[FAIL] No analog readings received. Check baud rate (115200) and serial connection.")
    sys.exit(1)

s_min = min(samples)
s_max = max(samples)
s_avg = sum(samples) / len(samples)
s_amp = s_max - s_min

print("=" * 64)
print("  DIAGNOSTIC RESULTS:")
print(f"  - Total Samples Captured: {len(samples)} (~{len(samples)/DURATION:.1f} Hz)")
print(f"  - Minimum ADC Value:     {s_min}")
print(f"  - Maximum ADC Value:     {s_max}")
print(f"  - Baseline Average ADC:  {s_avg:.1f} / 1023 ({s_avg * 5.0 / 1023:.2f}V)")
print(f"  - Peak-to-Peak Amplitude:{s_amp} counts")
print("=" * 64)

# Clinical / hardware assessment
if s_min < 50 or s_max > 990:
    print("[WARNING] Signal is saturated near rail (0V or 5V). Check 5V/GND wiring.")
elif s_amp < 12:
    print("[INFO] Low amplitude oscillation (<12 counts).")
    print("       If finger is OFF: Normal resting ambient baseline.")
    print("       If finger is ON:  Press lightly (do not blanch capillary bed).")
else:
    print("[SUCCESS] Strong pulsatile optical modulation detected!")
    print(f"          Recommended dynamic midpoint threshold: {int(s_avg)} counts.")
