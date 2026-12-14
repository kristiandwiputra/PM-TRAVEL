// Isolated relay-input polarity test for ESP32 Dev Module.
// Do not upload until SIM800L is disconnected from relay NC1, IN1 electrical
// compatibility with 3.3 V GPIO is measured, and the shared ground is verified.
// No modem, GPS, MQTT, TLS, or production telemetry is used here.
#include <Arduino.h>

constexpr int RELAY_TEST_PIN = 23;
constexpr unsigned long PULSE_MS = 1500;

bool pulseActive = false;
unsigned long pulseStarted = 0;

void setup() {
  pinMode(RELAY_TEST_PIN, INPUT); // High impedance: never drive IN1 on boot.
  Serial.begin(115200);
  Serial.println("Relay GPIO23 isolated diagnostic; load must be disconnected.");
  Serial.println("Commands: H = HIGH 1.5 s, L = LOW 1.5 s, X = high impedance.");
  Serial.println("Observe IN1 voltage and COM1-NC1 continuity for each state.");
}

void loop() {
  if (pulseActive && millis() - pulseStarted >= PULSE_MS) {
    pinMode(RELAY_TEST_PIN, INPUT);
    pulseActive = false;
    Serial.println("GPIO23 returned to high impedance");
  }
  while (Serial.available()) {
    const char command = static_cast<char>(Serial.read());
    if (command == 'X' || command == 'x') {
      pinMode(RELAY_TEST_PIN, INPUT);
      pulseActive = false;
      Serial.println("GPIO23 high impedance");
    } else if (command == 'H' || command == 'h' || command == 'L' || command == 'l') {
      if (pulseActive) {
        Serial.println("Pulse already active; wait for completion");
        continue;
      }
      const bool high = command == 'H' || command == 'h';
      digitalWrite(RELAY_TEST_PIN, high ? HIGH : LOW);
      pinMode(RELAY_TEST_PIN, OUTPUT);
      pulseStarted = millis();
      pulseActive = true;
      Serial.printf("GPIO23 %s for 1.5 s\n", high ? "HIGH" : "LOW");
    }
  }
  delay(10);
}
