/*
  golden_hour_pulse.ino
  Golden Hour+ / Hackathon Pulse Monitor with LCD Display & Cardiac Risk Scoring
  
  Outputs: Heartbeat:<raw>,BPM:<bpm>,Beats:<beats>,Risk:<risk>,Status:<status>,Valid:<valid>
  Hardware:
    - Pulse Sensor SIG -> Pin A0
    - I2C LCD SDA -> Pin A4 (Uno)
    - I2C LCD SCL -> Pin A5 (Uno)
    - Built-in LED -> Pin 13
*/

#include <Arduino.h>
#include <Wire.h>
#include "LiquidCrystal_I2C.h"

LiquidCrystal_I2C lcd(0x27, 16, 2);

const int PULSE_PIN = A0;
const int LED_PIN = LED_BUILTIN;

int rawSignal = 512;
float smoothSignal = 512.0;

// Dynamic Peak & Trough Tracking
float signalPeak = 530.0;
float signalTrough = 490.0;
float threshold = 510.0;
float amplitude = 40.0;
bool pulseActive = false;
bool hasContact = false;
const unsigned long BEAT_LOSS_TIMEOUT_MS = 1800;

unsigned long lastBeatTime = 0;
unsigned long lastSampleTime = 0;
unsigned long lastSerialStream = 0;
unsigned long lastLcdUpdate = 0;
unsigned long lastDecayTime = 0;

int bpm = 0;
int stableBpm = 0;
int totalBeatsCounted = 0;
int consecutiveValidBeats = 0;

int ibiHistory[5] = {800, 800, 800, 800, 800};
int ibiIndex = 0;
int ibiCount = 0;

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);

  // Initialize LCD safely
  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0);
  lcd.print("Golden Hour+");
  lcd.setCursor(0, 1);
  lcd.print("Cardiac Monitor");
  delay(1200);
  lcd.clear();

  // Fast initial calibration on pin A0
  long sum = 0;
  for (int i = 0; i < 20; i++) {
    sum += analogRead(PULSE_PIN);
    delay(5);
  }
  smoothSignal = (float)sum / 20.0;
  signalPeak = smoothSignal + 20.0;
  signalTrough = smoothSignal - 20.0;
  threshold = smoothSignal;
}

void loop() {
  unsigned long now = millis();

  // 1. High-frequency Sampling at 200Hz (every 5ms)
  if (now - lastSampleTime >= 5) {
    lastSampleTime = now;

    rawSignal = analogRead(PULSE_PIN);

    // Fast-response low-pass filter
    smoothSignal = (smoothSignal * 0.70) + ((float)rawSignal * 0.30);

    // Track dynamic Peak and Trough
    if (smoothSignal > signalPeak) {
      signalPeak = smoothSignal;
    }
    if (smoothSignal < signalTrough) {
      signalTrough = smoothSignal;
    }

    // Adaptive envelope decay every 20ms
    if (now - lastDecayTime >= 20) {
      lastDecayTime = now;
      amplitude = signalPeak - signalTrough;

      // Gentle envelope decay towards baseline
      signalPeak -= amplitude * 0.02;
      signalTrough += amplitude * 0.02;

      // Keep minimum baseline gap without false-triggering on zero contact
      if (amplitude < 4.0) {
        signalPeak = smoothSignal + 2.0;
        signalTrough = smoothSignal - 2.0;
        amplitude = 4.0;
      }

      threshold = signalTrough + (amplitude * 0.55);
    }

    // 2. Physical Finger Contact Validation:
    // A fleshy fingertip over the optical LED produces ADC within optical reflection range
    // and distinct AC cardiac pulsatile amplitude (>= 12 ADC counts).
    // Open air / ambient room noise produces amplitude < 8 ADC counts.
    bool opticalSignalPresent = (rawSignal > 80 && rawSignal < 980 && amplitude >= 12.0);

    // 3. Systolic Beat Detection with Physiological Refractory Window
    unsigned long timeSinceLastBeat = now - lastBeatTime;

    if (opticalSignalPresent && (smoothSignal > threshold) && !pulseActive && (timeSinceLastBeat >= 300)) {
      pulseActive = true;
      digitalWrite(LED_PIN, HIGH);

      if (lastBeatTime > 0) {
        unsigned long ibi = timeSinceLastBeat;

        // Human physiological heart rate: 40 - 180 BPM (IBI: 333ms - 1500ms)
        if (ibi >= 333 && ibi <= 1500) {
          ibiHistory[ibiIndex] = ibi;
          ibiIndex = (ibiIndex + 1) % 5;
          if (ibiCount < 5) ibiCount++;
          consecutiveValidBeats++;
          totalBeatsCounted++;

          long ibiSum = 0;
          for (int i = 0; i < ibiCount; i++) {
            ibiSum += ibiHistory[i];
          }
          int avgBpm = 60000 / (ibiSum / ibiCount);

          // Fast, responsive real-time evaluation: updates quickly with live heart rate changes
          if (stableBpm == 0) {
            stableBpm = avgBpm;
          } else {
            stableBpm = (stableBpm * 5 + avgBpm * 5) / 10;
          }

          bpm = stableBpm;
        }
      }

      lastBeatTime = now;
    }

    // 4. Falling edge reset (Hysteresis)
    if (smoothSignal < (threshold - (amplitude * 0.15)) && pulseActive) {
      pulseActive = false;
      digitalWrite(LED_PIN, LOW);
    }

    // A recent valid pulse is required to keep contact/BPM active. This clears
    // the reading shortly after a finger is removed or the waveform disappears.
    bool hasRecentPulseSignal = opticalSignalPresent && lastBeatTime > 0 &&
                                (now - lastBeatTime <= BEAT_LOSS_TIMEOUT_MS);
    hasContact = hasRecentPulseSignal && consecutiveValidBeats >= 2;

    // 5. Clear stale pulse data after contact loss or a missed beat window.
    if (!hasRecentPulseSignal) {
      bpm = 0;
      stableBpm = 0;
      consecutiveValidBeats = 0;
      ibiCount = 0;
      pulseActive = false;
      digitalWrite(LED_PIN, LOW);
    }
  }

  // 6. Cardiac Risk Score Calculation
  int riskScore = 0;
  if (bpm > 0) {
    if (bpm >= 60 && bpm <= 100) riskScore = 12;      // Low Risk (Healthy Normal)
    else if (bpm >= 50 && bpm < 60) riskScore = 28;   // Mild Bradycardia
    else if (bpm > 100 && bpm <= 115) riskScore = 38; // Mild Tachycardia
    else if (bpm > 115 && bpm <= 130) riskScore = 65; // Cardiac Strain
    else riskScore = 90;                              // Critical Emergency
  }

  // 7. Stream Standard Unified Telemetry at 20Hz (every 50ms)
  if (now - lastSerialStream >= 50) {
    lastSerialStream = now;

    int outputBpm = (consecutiveValidBeats >= 2 && hasContact && bpm > 0) ? bpm : 0;
    int isContact = hasContact ? 1 : 0;
    int isValid = (consecutiveValidBeats >= 2 && isContact) ? 1 : 0;

    const char* statusStr = "NORMAL";
    if (outputBpm == 0) statusStr = isContact ? "ACQUIRING" : "NO_SIGNAL";
    else if (outputBpm < 40) statusStr = "CRITICAL_LOW";
    else if (outputBpm < 60) statusStr = "LOW";
    else if (outputBpm <= 100) statusStr = "NORMAL";
    else if (outputBpm <= 120) statusStr = "ELEVATED";
    else statusStr = "HIGH";

    // Format: Heartbeat:<raw>,BPM:<bpm>,Contact:<0|1>,Valid:<0|1>,Amp:<amp>,Risk:<risk>,Beats:<beats>,Status:<status>
    Serial.print("Heartbeat:");
    Serial.print(rawSignal);
    Serial.print(",BPM:");
    Serial.print(outputBpm);
    Serial.print(",Contact:");
    Serial.print(isContact);
    Serial.print(",Valid:");
    Serial.print(isValid);
    Serial.print(",Amp:");
    Serial.print((int)amplitude);
    Serial.print(",Risk:");
    Serial.print(riskScore);
    Serial.print(",Beats:");
    Serial.print(totalBeatsCounted);
    Serial.print(",Status:");
    Serial.println(statusStr);
  }

  // 8. Update LCD display every 300ms
  if (now - lastLcdUpdate >= 300) {
    lastLcdUpdate = now;
    lcd.setCursor(0, 0);

    if (bpm > 0 && hasContact) {
      lcd.print("HR: ");
      lcd.print(bpm);
      lcd.print(" BPM [");
      lcd.print(totalBeatsCounted);
      lcd.print("]  ");

      lcd.setCursor(0, 1);
      if (riskScore <= 20) lcd.print("Risk: LOW [OK]  ");
      else if (riskScore <= 40) lcd.print("Risk: MODERATE  ");
      else if (riskScore <= 70) lcd.print("Risk: ELEVATED  ");
      else lcd.print("Risk: EMERGENCY ");
    } else if (hasContact) {
      lcd.print("Measuring...    ");
      lcd.setCursor(0, 1);
      lcd.print("Hold still...   ");
    } else {
      lcd.print("No Pulse Detect ");
      lcd.setCursor(0, 1);
      lcd.print("Place finger... ");
    }
  }
}
