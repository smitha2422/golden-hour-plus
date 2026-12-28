/*
  =============================================================================
  GOLDEN HOUR PLUS - PRECISION UNIVERSAL CARDIAC PULSE FIRMWARE
  =============================================================================
  Hardware Setup:
    - Pulse Sensor Signal -> Pin A0 (Analog 0)
    - Pulse Sensor VCC    -> 5V or 3.3V
    - Pulse Sensor GND    -> GND
    - Onboard Heartbeat LED -> Pin 13 (LED_BUILTIN)

  Serial Configuration:
    - Baud Rate: 115200 baud
    - Unified Telemetry Stream Format:
      Heartbeat:<raw>,BPM:<bpm>,Contact:<0|1>,Valid:<0|1>,Beat:<0|1>,Beats:<count>,Amp:<amp>,Risk:<risk>,Signal:<GOOD|POOR>,Status:<status>

  Compatible with:
    - Arduino Serial Monitor & Serial Plotter
    - backend/iot_bridge.py
    - pulse_dashboard.py (Direct Serial & FastAPI API mode)
    - Mobile App (PulseMonitorScreen.js via FastAPI /iot-heart-rate/{id})
  =============================================================================
*/

#include <Arduino.h>

const int PULSE_PIN = A0;
const int LED_PIN = LED_BUILTIN;

int rawSignal = 512;
int P = 512;
int T = 512;
int thresh = 512;
int amp = 0;
bool pulseActive = false;
bool firstBeat = true;
bool secondBeat = false;
bool beatPending = false;
bool hasContact = false;

unsigned long lastBeatTime = 0;
unsigned long lastSampleTime = 0;
unsigned long lastSerialStream = 0;

int currentBpm = 0;
int totalBeatsCounted = 0;
int consecutiveValidBeats = 0;

// 8-sample IBI moving average array
int rateHistory[8] = {800, 800, 800, 800, 800, 800, 800, 800};

void setup() {
  Serial.begin(115200);
  pinMode(PULSE_PIN, INPUT);
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);

  delay(250);

  // Fast initial baseline calibration
  long sum = 0;
  for (int i = 0; i < 30; i++) {
    sum += analogRead(PULSE_PIN);
    delay(5);
  }
  rawSignal = (int)(sum / 30);
  P = rawSignal;
  T = rawSignal;
  thresh = rawSignal;

  Serial.println("GOLDEN_HOUR_PLUS_READY");
  Serial.println("Place finger gently on pulse sensor.");
}

void loop() {
  unsigned long now = millis();

  // 1. High-frequency Sampling at 200Hz (every 5ms)
  if (now - lastSampleTime >= 5) {
    lastSampleTime = now;
    rawSignal = analogRead(PULSE_PIN);

    unsigned long timeSinceLastBeat =
        (lastBeatTime > 0) ? (now - lastBeatTime) : 9999;

    // Dynamic Trough and Peak tracking (during refractory baseline period >
    // 250ms)
    if (timeSinceLastBeat > 250) {
      if (rawSignal < thresh && rawSignal < T) {
        T = rawSignal;
      }
      if (rawSignal > thresh && rawSignal > P) {
        P = rawSignal;
      }
    }

    // Dynamic amplitude of the pulsatile PPG wave
    amp = P - T;

    // Physical Contact Detection:
    // Sensor in optical range (50-980) and either active pulse, amplitude, or
    // finger placement
    hasContact = (rawSignal >= 50 && rawSignal <= 980) &&
                 (amp >= 15 || totalBeatsCounted > 0 || pulseActive);

    // 2. Rising Edge Crossing -> Systolic Beat Detected!
    // Refractory lockout >= 300ms (max 200 BPM)
    if (hasContact && (rawSignal > thresh) && !pulseActive &&
        (timeSinceLastBeat >= 300) && (amp >= 12 || totalBeatsCounted > 0)) {
      pulseActive = true;
      beatPending = true;
      digitalWrite(LED_PIN, HIGH); // Flash Pin 13 LED on heartbeat!

      if (lastBeatTime > 0) {
        unsigned long ibi = now - lastBeatTime;

        // Human physiological heart rate: 40 - 190 BPM (IBI: 315ms - 1500ms)
        if (ibi >= 315 && ibi <= 1500) {
          consecutiveValidBeats++;
          totalBeatsCounted++;

          if (firstBeat) {
            firstBeat = false;
            secondBeat = true;
          } else if (secondBeat) {
            secondBeat = false;
            // Instant lock on beat #2: seed all 8 slots for immediate BPM lock
            for (int i = 0; i < 8; i++) {
              rateHistory[i] = (int)ibi;
            }
            currentBpm = (int)(60000 / ibi);
          } else {
            // Shift array and add new IBI
            for (int i = 0; i < 7; i++) {
              rateHistory[i] = rateHistory[i + 1];
            }
            rateHistory[7] = (int)ibi;

            long ibiSum = 0;
            for (int i = 0; i < 8; i++) {
              ibiSum += rateHistory[i];
            }
            currentBpm = (int)(60000 / (ibiSum / 8));
          }
        }
      } else {
        firstBeat = false;
        secondBeat = true;
      }
      lastBeatTime = now;
    }

    // 3. Falling Edge Crossing -> Reset Pulse Active!
    // Signal drops below dynamic midpoint threshold: guarantees pulseActive
    // resets every cycle!
    if (pulseActive && (rawSignal < thresh)) {
      pulseActive = false;
      digitalWrite(LED_PIN, LOW); // Turn Pin 13 LED off
      amp = P - T;
      thresh = (amp / 2) + T; // Re-center threshold to exact midpoint
      P = thresh;
      T = thresh;
    }

    // 4. Stuck-state & Finger-removal guard:
    // Re-center P/T/thresh to actual live rawSignal (never hardcoded 512)
    // so DC baseline shifts when placing a finger cannot freeze beat detection.
    // Note: Do NOT reset during acquisition just because amplitude > 80 counts!
    if (pulseActive && lastBeatTime > 0 && (timeSinceLastBeat > 1800)) {
      pulseActive = false;
      thresh = rawSignal;
      P = rawSignal;
      T = rawSignal;
      digitalWrite(LED_PIN, LOW);
    }

    if (lastBeatTime > 0 && (timeSinceLastBeat > 2400)) {
      thresh = rawSignal;
      P = rawSignal;
      T = rawSignal;
      lastBeatTime = 0;
      firstBeat = true;
      secondBeat = false;
      currentBpm = 0;
      totalBeatsCounted = 0;
      consecutiveValidBeats = 0;
      pulseActive = false;
      hasContact = false;
      digitalWrite(LED_PIN, LOW);
    }
  }

  // 2. Cardiac Risk Score Calculation
  int riskScore = 0;
  if (currentBpm > 0) {
    if (currentBpm >= 60 && currentBpm <= 100)
      riskScore = 12; // Healthy Normal
    else if (currentBpm >= 50 && currentBpm < 60)
      riskScore = 28; // Mild Bradycardia
    else if (currentBpm > 100 && currentBpm <= 115)
      riskScore = 38; // Mild Tachycardia
    else if (currentBpm > 115 && currentBpm <= 130)
      riskScore = 65; // Cardiac Strain
    else
      riskScore = 90; // Critical Risk
  }

  // 3. Stream Unified Telemetry at 20Hz (every 50ms)
  if (now - lastSerialStream >= 50) {
    lastSerialStream = now;

    int isContact = hasContact ? 1 : 0;
    int isValid = (currentBpm >= 40 && currentBpm <= 180 && hasContact) ? 1 : 0;
    int outBpm = isValid ? currentBpm : 0;

    const char *statusStr = "NORMAL";
    if (outBpm == 0)
      statusStr = isContact ? "ACQUIRING" : "NO_SIGNAL";
    else if (outBpm < 40)
      statusStr = "CRITICAL_LOW";
    else if (outBpm < 60)
      statusStr = "LOW";
    else if (outBpm <= 100)
      statusStr = "NORMAL";
    else if (outBpm <= 120)
      statusStr = "ELEVATED";
    else
      statusStr = "HIGH";

    Serial.print("Heartbeat:");
    Serial.print(rawSignal);

    Serial.print(",BPM:");
    Serial.print(outBpm);

    Serial.print(",Contact:");
    Serial.print(isContact);

    Serial.print(",Valid:");
    Serial.print(isValid);

    Serial.print(",Beat:");
    Serial.print(beatPending ? 1 : 0);
    beatPending = false;

    Serial.print(",Beats:");
    Serial.print(totalBeatsCounted);

    Serial.print(",Amp:");
    Serial.print(amp);

    Serial.print(",Risk:");
    Serial.print(riskScore);

    Serial.print(",Signal:");
    Serial.print(isContact ? "GOOD" : "POOR");

    Serial.print(",Status:");
    Serial.println(statusStr);
  }
}
