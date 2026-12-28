# Golden Hour+ pulse monitor: clean setup

This repository contains an Expo mobile app, a FastAPI backend, an Arduino Uno sketch, and a Python USB serial bridge. A working live-reading path is:

`Pulse Sensor -> Arduino A0 -> USB serial -> backend/iot_bridge.py -> FastAPI -> Expo app`

The supported wiring in the supplied sketch is an analog Pulse Sensor compatible with a 0–5 V Arduino Uno input. A MAX30102 or other I2C digital sensor will not work with this sketch without different firmware and a different data parser.

## 1. Check the hardware

1. Connect sensor `SIG` to Arduino `A0`, `VCC` to the voltage required by that exact sensor board, and `GND` to `GND`. Do not assume every sensor board tolerates 5 V.
2. For the optional I2C LCD, connect SDA to Uno `A4` and SCL to `A5`. The sketch expects address `0x27`; the address may differ on another LCD module.
3. Connect the Arduino by USB. Do not leave Arduino IDE Serial Monitor or Serial Plotter open while the Python bridge is running: Windows lets only one process own a serial port at a time.
4. In Arduino IDE, open `arduino/pulse_plotter/pulse_plotter.ino`, select the Uno and its detected port, compile, and upload. This sketch sends an explicit beat event at 115200 baud. The LCD version at `arduino/golden_hour_pulse/golden_hour_pulse.ino` is also supported if you need the display.

## 2. Start the backend on Windows

Open PowerShell in the repository folder and run:

```powershell
cd C:\Users\Smithasrinivas\Desktop\golden-hour-plus
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn main:app --app-dir backend --host 0.0.0.0 --port 8000
```

Keep this terminal open. On the same PC, open `http://127.0.0.1:8000/docs`. If that page does not load, fix the backend error in this terminal before starting the sensor bridge.

If PowerShell blocks activation, skip the activation command and use the virtual environment executable directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --host 0.0.0.0 --port 8000
```

## 3. Start the sensor bridge

In a second PowerShell window at the repository root, run:

```powershell
.\.venv\Scripts\python.exe .\backend\iot_bridge.py --port auto
```

If more than one serial device is connected, check the Arduino port in Windows Device Manager and pass it explicitly, for example `--port COM5`. The bridge prints each detected device. If the port is busy, close Serial Monitor/Plotter and restart the bridge.

## 4. Connect the phone app

1. Keep the phone and PC on the same Wi-Fi network. A guest Wi-Fi or hotspot client-isolation setting can prevent them from reaching one another.
2. Find the PC's current Wi-Fi IPv4 address with `ipconfig` (use the Wi-Fi adapter address, not `127.0.0.1`).
3. Start the app from another terminal:

   ```powershell
   cd .\app
   npm install
   npx expo start --lan
   ```

4. In the app, open **Profile > Server Connection**, enter `http://<PC-Wi-Fi-IPv4>:8000`, and use its connection check. The app derives a default from Expo's LAN host when possible; the manual setting is the fallback for a physical phone.
5. If Windows Firewall prompts for Python, allow private-network access. Do not expose port 8000 directly to the public internet.

## 5. Verify the data path in order

1. Backend: `http://127.0.0.1:8000/docs` opens on the PC.
2. Hardware: with the bridge stopped and Serial Monitor closed, run `python test_raw_sensor.py <COM-port>` from the project root. It should report samples. Stop it with its normal completion, then close Serial Monitor if you opened it.
3. Bridge: start `iot_bridge.py`; it should show the Arduino port and begin reporting acquired/validated readings when a finger is placed gently on the sensor.
4. API: open `http://127.0.0.1:8000/iot-heart-rate/1` on the PC. A recent sample should have a fresh timestamp/age and contact state. A zero BPM while the signal is acquiring is expected until the firmware validates beats.
5. Phone: confirm the API connection check succeeds, then open Pulse Monitor. The one-minute summary starts automatically after validated pulse data arrives; no Start button is needed. A stale reading means the bridge is not successfully posting current sensor data.

The app clears the live BPM when the sensor reports no recent beat or the finger is removed. In the current firmware this can take up to about two seconds for the missed-beat timeout, plus serial/network polling delay. A one-minute summary is discarded when contact is lost and restarts automatically after the signal validates again.

## Automatic high-pulse contact alert

The backend now sends one notification episode to the patient's configured emergency contacts only after validated readings remain above **120 BPM for 300 continuous seconds**. The timer resets when the reading falls to 120 BPM or below, contact is lost, or the signal becomes invalid. Configure and verify emergency contact phone/Telegram details and notification credentials before relying on this feature. It sends contact notifications; it does not determine blood pressure or diagnose a medical emergency.

The 120 BPM threshold is a project rule based on the existing app's “high” band, not a clinical emergency threshold. The [American Heart Association describes resting heart rate above 100 BPM as tachycardia](https://www.heart.org/en/health-topics/arrhythmia/about-arrhythmia/tachycardia--fast-heart-rate), but age, activity, health conditions, and symptoms matter. It advises urgent help for a suddenly very high or low pulse with concerning symptoms; do not wait for the app's five-minute timer. [AHA guidance](https://www.heart.org/en/health-topics/high-blood-pressure/the-facts-about-high-blood-pressure/all-about-heart-rate-pulse)

Only one process can read the Arduino port. Stop `iot_bridge.py` before Arduino upload, the raw sensor diagnostic, or direct serial dashboard mode. For normal use, run the dashboard in API mode so it does not attempt to open the Arduino port itself.

## What was breaking the supplied setup

- Expo logs show repeated connection failures to a fixed `10.x.x.x` backend address. That address can change with Wi-Fi and was also duplicated in the launcher. The mobile client now derives the Expo LAN host when available and no longer embeds that address in its error message or launch script.
- The full-system launcher assumed the sensor was always `COM3`. The bridge now auto-selects when exactly one serial device is present and fails with guidance when none or multiple devices are found.
- The file named `FastAPI)` contains only a truncated launcher message (`Starting IoT Bridge (COM3 -`) and is not Python, a FastAPI module, or a valid batch script. Ignore it; use `start_all.bat` or the explicit commands above.
- `app/AGENTS.md` referenced Expo SDK 54 while `app/package.json` declares SDK 57. The package manifest is the active configuration; use SDK 57 documentation and keep Expo packages aligned with it.

## Product and safety improvements to build next

1. Show connection state, last sample age, contact state, signal quality, and BPM as separate values. Keep the UI in “acquiring” when the signal is noisy; never turn missing data into 0 BPM.
2. Add calibration and signal-quality checks for finger placement, motion, and ambient-light interference. Save raw samples only with clear consent and a retention policy.
3. Add resting, post-activity, and recovery trends with timestamps and user notes. Make these wellness insights; do not describe a pulse-only sensor as detecting a heart attack, ECG rhythm, or arrhythmia.
4. Add authenticated user/device pairing before storing health data. The current backend's local HTTP setup is for a LAN prototype, not production deployment.
5. Before any medical use, validate readings against a reference device across users, skin tones, motion levels, and perfusion conditions, and get qualified clinical/regulatory review.

This is an educational prototype. An optical pulse sensor estimates pulse rate; it is not an ECG or a diagnostic device. Seek professional help for concerning symptoms regardless of the app reading.

## Project file audit

- `.env` contains local configuration/secrets. I did not read or print its values. The root `.gitignore` now excludes `.env` files, and the validated ZIP does not contain an `.env` file.
- `main.py` is a root ASGI wrapper; the actual API routes and pulse ingestion code live in `backend/main.py`. The backend creates/uses `backend/golden_hour.db`; the root `golden_hour.db` is a separate, older database file and is not the live API database.
- `backend/iot_bridge.py` owns the USB serial connection and posts readings to `/api/pulse/readings`. It trusts explicit contact/valid/beat fields from the Arduino and uses its Python detector only when those fields are absent; serial port ownership must stay with one process.
- `arduino/pulse_plotter/pulse_plotter.ino` is the recommended sensor firmware because it emits explicit beat events. `arduino/golden_hour_pulse/golden_hour_pulse.ino` adds the LCD. Contact state expires after a missed-beat window and the BPM history starts from actual intervals rather than placeholder intervals. Other sketches under `arduino/` are diagnostics/experiments; upload one sketch at a time.
- `pulse_dashboard.py` supports direct serial and API modes; use API mode alongside the bridge. `pulse_log.csv` is generated telemetry output, not the source of live readings.
- `start_all.bat` opens backend and bridge windows. `start_server.bat` starts only the API. `start_dashboard.bat` starts the API dashboard. `stop_all.bat`/`stop_server.ps1` stop processes; check they do not stop another app using port 8000 before running them.
- `test_raw_sensor.py` takes exclusive ownership of the serial port. `test_care_flow.py` creates profiles, medication, logs, and appointments in the live SQLite database, so do not run it against real project data without an isolated database copy.
- `generate_presentation.py`, `presentation.html`, and `Golden_Hour_Plus_Presentation.pptx` are presentation assets; they do not start or configure the sensor pipeline. `golden-hour-plus-validated.zip` contains a packaged copy of the project files but does not include the local `.env`, SQLite database, or generated pulse log.
- `FastAPI)` is a stray truncated text file, not executable source. It contains only part of a console message; remove it manually if you want to clean the project folder.
