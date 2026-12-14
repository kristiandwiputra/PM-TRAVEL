// PM-TRAVEL: isolated SIM800L diagnostics. No GPS, MQTT, TLS, relay, or telemetry.
// Upload only when the hardware is safe. This sketch replaces the main firmware
// until the main sketch is uploaded again.
#define TINY_GSM_MODEM_SIM800
#define TINY_GSM_RX_BUFFER 1024

#include <Arduino.h>
#include <HardwareSerial.h>
#include <TinyGsmClient.h>

constexpr int SIM800_RX = 18;
constexpr int SIM800_TX = 19;
constexpr uint32_t BAUD = 115200;

HardwareSerial sim800(1);
TinyGsm modem(sim800);
bool initRan = false;
bool restartRan = false;

struct Probe {
  const char *command;
  uint32_t timeoutMs;
};

const Probe PROBES[] = {
  {"AT", 3000},
  {"AT+CPIN?", 5000},
  {"AT+CFUN?", 5000},
  {"AT+CSQ", 5000},
  {"AT+CREG?", 5000},
  {"AT+CGREG?", 5000},
  {"AT+COPS?", 15000},
  {"AT+CBC", 5000},
};

void printPendingModemBytes() {
  while (sim800.available()) Serial.write(sim800.read());
}

// Print every modem byte verbatim. The line buffer is used only to detect
// terminal responses; the raw response itself is never replaced by parsing.
void sendRawCommand(const Probe &probe) {
  printPendingModemBytes();
  Serial.printf("\n[AT BEGIN] t=%lu command=%s\n", (unsigned long)millis(), probe.command);
  sim800.print(probe.command);
  sim800.print('\r');

  char line[96] = {};
  size_t lineLength = 0;
  bool terminalSeen = false;
  uint32_t terminalAt = 0;
  uint32_t startedAt = millis();

  while (millis() - startedAt < probe.timeoutMs) {
    while (sim800.available()) {
      char ch = (char)sim800.read();
      Serial.write(ch);
      if (ch == '\r' || ch == '\n') {
        line[lineLength] = '\0';
        String complete(line);
        complete.trim();
        if (complete == "OK" || complete == "ERROR" ||
            complete.startsWith("+CME ERROR:") || complete.startsWith("+CMS ERROR:")) {
          terminalSeen = true;
          terminalAt = millis();
        }
        lineLength = 0;
      } else if (lineLength < sizeof(line) - 1) {
        line[lineLength++] = ch;
      }
    }
    if (terminalSeen && millis() - terminalAt >= 300) break;
    delay(2);
  }
  Serial.printf("\n[AT END] t=%lu command=%s terminal=%s elapsed_ms=%lu\n",
                (unsigned long)millis(), probe.command,
                terminalSeen ? "yes" : "no/timeout",
                (unsigned long)(millis() - startedAt));
}

void snapshot(const char *phase) {
  Serial.printf("\n========== %s t=%lu ==========\n", phase, (unsigned long)millis());
  for (const Probe &probe : PROBES) {
    sendRawCommand(probe);
    delay(200);
  }
  Serial.printf("========== END %s t=%lu ==========\n", phase, (unsigned long)millis());
}

void printHelp() {
  Serial.println("[HELP] p = raw AT before/after one modem.init() (once per boot)");
  Serial.println("[HELP] s = raw AT snapshot without changing modem state");
  Serial.println("[HELP] r = one controlled modem.restart() and raw AT snapshot (after p only)");
  Serial.println("[HELP] No automatic modem restart; no network/MQTT publish.");
}

void setup() {
  Serial.begin(BAUD);
  sim800.begin(BAUD, SERIAL_8N1, SIM800_RX, SIM800_TX);
  delay(1500);
  Serial.printf("\nSIM800L DIAGNOSTIC | boot_ms=%lu | RX=18 TX=19 baud=115200\n",
                (unsigned long)millis());
  printHelp();
}

void loop() {
  if (Serial.available()) {
    char action = (char)Serial.read();
    if (action == 'p' || action == 'P') {
      if (initRan) {
        Serial.println("[SKIP] modem.init() already tested in this boot");
      } else {
        snapshot("BEFORE_INIT");
        Serial.printf("[INIT BEGIN] t=%lu\n", (unsigned long)millis());
        bool ok = modem.init();
        initRan = true;
        Serial.printf("[INIT END] t=%lu result=%s (not proof of GSM registration)\n",
                      (unsigned long)millis(), ok ? "OK" : "FAIL");
        snapshot("AFTER_INIT");
      }
    } else if (action == 'r' || action == 'R') {
      if (!initRan || restartRan) {
        Serial.println("[SKIP] restart requires completed p and is allowed once per boot");
      } else {
        Serial.printf("[RESTART BEGIN] t=%lu\n", (unsigned long)millis());
        bool ok = modem.restart();
        restartRan = true;
        Serial.printf("[RESTART END] t=%lu result=%s (not proof of GSM registration)\n",
                      (unsigned long)millis(), ok ? "OK" : "FAIL");
        snapshot("AFTER_RESTART");
      }
    } else if (action == 's' || action == 'S') {
      snapshot("STATUS_ONLY");
    } else if (action == 'h' || action == 'H') {
      printHelp();
    }
  }
  // Preserve unsolicited modem messages rather than silently discarding them.
  printPendingModemBytes();
  delay(10);
}
