/*
  raw_sensor_test.ino - Golden Hour+ Step 4 Hardware Diagnostic
  Reads raw analog values directly from Pin A0 at 100Hz (every 10ms).
  No BPM calculation or filtering - purely inspects hardware sensor voltage & optical response.
*/

const int PULSE_PIN = A0;

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println("GOLDEN HOUR PLUS - RAW SENSOR TEST");
}

void loop() {
  int rawValue = analogRead(PULSE_PIN);
  Serial.print("RAW:");
  Serial.println(rawValue);
  delay(10);
}
