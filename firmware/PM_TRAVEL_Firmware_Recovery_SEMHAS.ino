/* PM-TRAVEL — firmware buffer FIFO + software modem recovery (ESP32 / NEO-6M / SIM800L)
 * Berdasarkan firmware native PM_08 dan kontrak PM_03 bagian 8.
 * RAM: 60 pesan, drop-oldest; tidak bertahan jika ESP32 reset/mati.
 * Broker privat AWS, TLS pada ESP32 melalui TCP SIM800L.
 * Revisi: TCP IP langsung, identitas DNS TLS, task jaringan 24 KiB, TLS 1.2.
 * Sertifikat DNS sudah terpasang; isi password sebelum upload.
 * Library: TinyGPSPlus, TinyGSM, ArduinoMqttClient, ArduinoJson 7.
 */
#define TINY_GSM_MODEM_SIM800
#define TINY_GSM_RX_BUFFER 1024
#include <Arduino.h>
#include <HardwareSerial.h>
#include <TinyGPS++.h>
#include <TinyGsmClient.h>
#include <ESP_SSLClient.h>
#include <time.h>
#include <ArduinoMqttClient.h>
#include <ArduinoJson.h>
#include <esp_system.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <freertos/semphr.h>
#include <stdint.h>
#include <string.h>
#include <math.h>

// Identitas non-rahasia untuk mencocokkan log serial dengan source yang dikompilasi.
constexpr char FIRMWARE_BUILD_ID[] = "recovery-aws-radio-diag-20261213";

// Pin, baud, identitas, format payload dan topik dipertahankan.
constexpr int SIM800_RX = 18, SIM800_TX = 19;
constexpr int GPS_RX = 16, GPS_TX = 17;
// Antarmuka kontrol terpasang membalik logika modul LOW trigger:
// GPIO23 HIGH mengaktifkan relay, GPIO23 LOW melepas relay (firmware relay lokal).
constexpr bool RELAY_ENABLED = true;
constexpr bool AUTO_HW_RECOVERY_ENABLED = true; // uji manual relay dan daya SIM800L berhasil
constexpr int RELAY_PIN = 23;
constexpr uint8_t RELAY_ACTIVE = HIGH, RELAY_IDLE = LOW;
constexpr uint32_t RELAY_OFF_MS = 5000, MODEM_BOOT_MS = 8000;
constexpr uint8_t MAX_HW_RESTARTS = 3;
static_assert(RELAY_ACTIVE != RELAY_IDLE, "Relay active and idle must differ");
static_assert(RELAY_PIN != SIM800_RX && RELAY_PIN != SIM800_TX &&
              RELAY_PIN != GPS_RX && RELAY_PIN != GPS_TX, "Relay pin conflicts with UART");
static_assert(!AUTO_HW_RECOVERY_ENABLED || RELAY_ENABLED,
              "Automatic hardware recovery requires an enabled relay");
uint8_t hardwareAttempts = 0;
static void setRelayActive(bool active) {
  digitalWrite(RELAY_PIN, active ? RELAY_ACTIVE : RELAY_IDLE);
  pinMode(RELAY_PIN, OUTPUT);
  Serial.printf("[HW] GPIO%d %s | level terbaca=%d\n", RELAY_PIN,
                active ? "HIGH aktif" : "LOW idle", digitalRead(RELAY_PIN));
}
uint8_t initFailures = 0;
bool hardwareRecoveryPending = false;
bool hardwareRecoveryRequiresNoAT = false;
const char *hardwareRecoveryReason = nullptr;

HardwareSerial sim800(1), gpsSerial(2);
TinyGPSPlus gpsParser;
TinyGsm modem(sim800);
class FixedIPClient : public TinyGsmClient {
public:
    explicit FixedIPClient(TinyGsm& modem) : TinyGsmClient(modem) {}
    using TinyGsmClient::connect;

    int connect(const char* host, uint16_t port) override {
        return connect(host, port, 30);
    }

    int connect(const char* host, uint16_t port, int timeout_s) override {
        if (!host) return 0;
        uint32_t started = millis();
        int result;
        if (port == 8883 && strcmp(host,
            "nexus-tracker.duckdns.org") == 0) {
            Serial.println("[TCP] Connecting directly to AWS IP");
            result = TinyGsmClient::connect("3.24.114.164", port, timeout_s);
        } else {
            result = TinyGsmClient::connect(host, port, timeout_s);
        }
        Serial.printf("[TIMING] TCP connect=%s durasi=%lu ms\n",
                      result ? "OK" : "GAGAL", (unsigned long)(millis() - started));
        return result;
    }
};

FixedIPClient gsmClient(modem);
class TimedTlsClient : public ESP_SSLClient {
public:
    int connect(const char* host, uint16_t port) override {
        uint32_t started = millis();
        int result = ESP_SSLClient::connect(host, port);
        Serial.printf("[TIMING] TLS connect=%s durasi=%lu ms (termasuk TCP)\n",
                      result ? "OK" : "GAGAL", (unsigned long)(millis() - started));
        return result;
    }
};
TimedTlsClient tlsClient;
MqttClient mqttClient(tlsClient);
const char DEVICE_ID[] = "PMT-001";
const char MQTT_HOST[] =
    "nexus-tracker.duckdns.org";
constexpr uint16_t MQTT_PORT = 8883;
const char MQTT_USERNAME[] = "REDACTED_MQTT_USERNAME";
const char MQTT_PASSWORD[] = "REDACTED_MQTT_PASSWORD";
static const char MQTT_CA[] = R"PEM(
-----BEGIN CERTIFICATE-----
MIIDXTCCAkWgAwIBAgIUJEDeUeGNy8B/60ATfIvf5UKv5j4wDQYJKoZIhvcNAQEL
BQAwJDEiMCAGA1UEAwwZbmV4dXMtdHJhY2tlci5kdWNrZG5zLm9yZzAeFw0yNjEy
MTExNjM1MzJaFw0yNzEyMTExNjM1MzJaMCQxIjAgBgNVBAMMGW5leHVzLXRyYWNr
ZXIuZHVja2Rucy5vcmcwggEiMA0GCSqGSIb3DQEBAQUAA4IBDwAwggEKAoIBAQC4
+/ecgAgMltv+uxxN6j5j3kYyUy6y4icd518A9ivF2ZfG5Sdo1DZeVSm+9kl9TNJ/
QjNWBJiPtsSmQDcNR0i//n7cTWe+ju+dlU8MizalkBOXH9ExJCjjUU7Dx18TQauo
j6h+3c/ucEcjQ+DMlNJ3CWMlPy8joFWkF0jdImae63F/0XpJHKl30WnK97DVJJNy
tqE9hB0SPmKjMQlRQYHUF8RFeE8nBbYyY7gEbc3ZSVapAGxq8K3V59TcvUBoW3Hr
gvBgI5BCf5uXEwlFml5l/09ynfShzKXZHHInB8AKyPL6r5nPnHHOR7lSBb8sokSi
C5VrybBML0l+B7eP84XHAgMBAAGjgYYwgYMwHQYDVR0OBBYEFDo5iovXA8EQadub
Mt6PNBFJwq45MB8GA1UdIwQYMBaAFDo5iovXA8EQadubMt6PNBFJwq45MA8GA1Ud
EwEB/wQFMAMBAf8wMAYDVR0RBCkwJ4IZbmV4dXMtdHJhY2tlci5kdWNrZG5zLm9y
Z4cEAxhypIcEfwAAATANBgkqhkiG9w0BAQsFAAOCAQEAuA+Vuk82sUUjZcXzinXD
B5HKPdGGKLpApiFjl2CqYNuZryBqnUrf1Gsu4VXayaZ8kR9V5Ki9qJVPfSlRmb5A
KdSLh8/2oJERcl6kmdyEevX/7aFZuLg6qJZ57xwKE/5nijIDVUlmKhCgK0Y//He4
0aPgMW5J2UeYUFVVjjdTeFWDm6Lax11jSw3yEpOBdhxVPxymdhY3A2cDjCwBOWgc
kisT+aBCxL94jQJQJhCGK6ctCB6QZINFUf6BEuZSMdcNdEj5007eIFM2X2pwE4Us
/8cdEIsqr6y5EImGkOPasrUlVeHuRb1Lu9HiVGLU1gaTbzdK96JAqxaENVRlX4GF
yQ==
-----END CERTIFICATE-----
)PEM";
const char MQTT_CLIENT_ID[] = "PMT-001-ESP32";
const char MQTT_TOPIC[] = "pmtravel/PMT-001/telemetry";
const char MQTT_ACK_TOPIC[] = "pmtravel/PMT-001/ack";
const char APN[] = "internet";
const char APN_USER[] = "REDACTED_APN_USER", APN_PASS[] = "REDACTED_APN_PASS";

constexpr uint32_t SAMPLE_MS = 10000, MONITOR_MS = 1000;
constexpr uint32_t GPS_MAX_AGE = 5000, GPS_MAX_SKEW = 1500;
constexpr uint32_t NET_CHECK_MS = 10000, RECONNECT_MIN = 3000;
constexpr uint32_t RECONNECT_MAX = 15000, RETRY_MAX = 60000;
constexpr uint32_t AT_CHECK_MS = 2000, AT_TIMEOUT_MS = 2000, AT_RETRY_GAP_MS = 1000;
constexpr uint8_t AT_FAILURE_LIMIT = 3;
constexpr uint32_t ACK_TIMEOUT = 20000, DRAIN_GAP = 1000;
constexpr uint32_t RADIO_FAILURE_MS = 60000, MODEM_RESTART_COOLDOWN = 30000;
constexpr bool AUTO_SOFTWARE_RESTART_ENABLED = true; // Hanya GSM/GPRS gagal terus >= 60 detik
constexpr uint32_t RADIO_DIAG_INTERVAL_MS = 60000;
constexpr uint8_t MAX_AUTO_RESTARTS = 3;
constexpr size_t MAX_PAYLOAD = 512, CAPACITY = 60;
char bootId[32] = {};
// Hanya task GPS yang menulis sequenceId / lastObserved.
uint32_t sequenceId = 0;
char lastObserved[25] = {};

// BEGIN FIFO (logika murni C++, diuji terpisah di host).
struct Telemetry {
  char id[64];
  char payload[MAX_PAYLOAD + 1];
  uint16_t len;
  bool attempted;
};
class TelemetryBuffer {
  Telemetry entries[CAPACITY] = {};
  size_t head = 0, count = 0;
  uint32_t dropped = 0;
public:
  // Seluruh akses dari firmware dilindungi mutex.
  bool push(const Telemetry &item) {
    bool overflow = count == CAPACITY;
    if (overflow) {
      head = (head + 1) % CAPACITY;
      --count;
      ++dropped;
    }
    entries[(head + count) % CAPACITY] = item;
    ++count;
    return overflow;
  }
  bool peek(Telemetry &out) const {
    if (!count) return false;
    out = entries[head];
    return true;
  }
  bool markAttempt(const char *id) {
    if (!count || strcmp(entries[head].id, id) != 0) return false;
    entries[head].attempted = true;
    return true;
  }
  bool ack(const char *id) {
    if (!count || !entries[head].attempted || strcmp(entries[head].id, id) != 0)
      return false;
    head = (head + 1) % CAPACITY;
    --count;
    return true;
  }
  size_t size() const { return count; }
  uint32_t lost() const { return dropped; }
};
// END FIFO
TelemetryBuffer queue;
StaticSemaphore_t mutexStorage;
SemaphoreHandle_t queueMutex = nullptr;
// Waktu UTC dari GPS; akses lintas task menggunakan mutex yang sama.
static time_t gpsEpoch = 0;
static uint32_t gpsEpochMillis = 0;

// Hanya loop Arduino/callback MQTT yang mengakses variabel berikut.
bool modemInitialized = false, ackSubscribed = false, pauseTest = false;
uint32_t reconnectDelay = RECONNECT_MIN, nextConnect = 0, lastNetCheck = 0, nextAtCheck = 0;
uint32_t nextSend = 0, lastAttemptAt = 0, retryDelay = ACK_TIMEOUT;
uint32_t retries = 0;
char lastAttemptId[64] = {};
bool attemptedThisSession = false;
uint32_t lastRadioDiagnosticAt = 0;
// BEGIN RECOVERY POLICY (pure C++; diuji di host).
class RecoveryPolicy {
  bool radioFailed = false, restarted = false;
  uint32_t failedSince = 0, restartedAt = 0;
  uint8_t autoAttempts = 0, atFailures = 0;
public:
  void radioFailure(uint32_t now) {
    if (!radioFailed) { radioFailed = true; failedSince = now; }
  }
  void radioHealthy() { radioFailed = false; }
  void deliveryHealthy() { radioFailed = false; autoAttempts = 0; }
  void clearRadioTimer() { radioFailed = false; }
  void atOK() { atFailures = 0; }
  uint8_t noAT() {
    // AT dan GSM/GPRS adalah dua diagnosis berbeda; satu AT gagal sementara
    // tidak boleh mengulang timer kegagalan radio 60 detik.
    if (atFailures < 255) ++atFailures;
    return atFailures;
  }
  bool cooldownOK(uint32_t now) const {
    return !restarted || uint32_t(now - restartedAt) >= MODEM_RESTART_COOLDOWN;
  }
  bool autoDue(uint32_t now) const {
    return radioFailed && uint32_t(now - failedSince) >= RADIO_FAILURE_MS &&
           autoAttempts < MAX_AUTO_RESTARTS && cooldownOK(now);
  }
  bool radioTimedOut(uint32_t now) const {
    return radioFailed && uint32_t(now - failedSince) >= RADIO_FAILURE_MS;
  }
  void recordRestart(uint32_t now, bool automatic) {
    restarted = true; restartedAt = now;
    if (automatic && autoAttempts < MAX_AUTO_RESTARTS) ++autoAttempts;
    clearRadioTimer();
  }
  uint8_t attempts() const { return autoAttempts; }
};
// END RECOVERY POLICY
RecoveryPolicy recovery;
bool manualRestartRequested = false;

// Prototipe eksplisit untuk tipe custom (Arduino sketch preprocessor).
static bool makeTelemetry(Telemetry &item);
static void addTelemetry(const Telemetry &item);
static bool snapshotHead(Telemetry &out);
static bool deadlineReached(uint32_t now, uint32_t deadline) {
  return static_cast<int32_t>(now - deadline) >= 0;
}
static uint32_t backoff(uint32_t ms) { return ms >= RETRY_MAX / 2 ? RETRY_MAX : ms * 2; }
static void addTelemetry(const Telemetry &item) {
  xSemaphoreTake(queueMutex, portMAX_DELAY);
  bool overflow = queue.push(item);
  unsigned n = queue.size();
  unsigned long lost = queue.lost();
  xSemaphoreGive(queueMutex);
  Serial.printf("[BUFFER] %u/60 | seq=%lu | dropped=%lu%s\n", n,
                (unsigned long)sequenceId, lost, overflow ? " | DROP_OLDEST" : "");
}
static bool snapshotHead(Telemetry &out) {
  xSemaphoreTake(queueMutex, portMAX_DELAY);
  bool ok = queue.peek(out);
  xSemaphoreGive(queueMutex);
  return ok;
}

// GPS: validitas, usia dan kecocokan waktu; tidak membuat timestamp palsu.
static bool validCalendar(unsigned y, unsigned m, unsigned d) {
  if (y < 2020 || y > 2099 || m < 1 || m > 12 || d < 1) return false;
  const unsigned days[] = {31,28,31,30,31,30,31,31,30,31,30,31};
  unsigned maxDay = days[m-1] + ((m == 2 && y % 4 == 0) ? 1 : 0);
  return d <= maxDay;
}
// Dipanggil hanya dari task GPS; tidak memerlukan fix posisi.
static void updateTlsClock() {
  if (!gpsParser.date.isValid() || !gpsParser.time.isValid() ||
      gpsParser.date.age() >= GPS_MAX_AGE || gpsParser.time.age() >= GPS_MAX_AGE) return;
  unsigned y = gpsParser.date.year(), m = gpsParser.date.month(), d = gpsParser.date.day();
  unsigned h = gpsParser.time.hour(), mi = gpsParser.time.minute(), sec = gpsParser.time.second();
  if (!validCalendar(y, m, d) || h >= 24 || mi >= 60 || sec >= 60) return;
  // Kalender UTC 1970-2099, tanpa zona waktu lokal.
  uint64_t days = 0;
  for (unsigned yr = 1970; yr < y; ++yr) days += 365 + (yr % 4 == 0 && (yr % 100 != 0 || yr % 400 == 0));
  const unsigned md[] = {31,28,31,30,31,30,31,31,30,31,30,31};
  for (unsigned mo = 1; mo < m; ++mo) days += md[mo-1] + (mo == 2 && y % 4 == 0);
  days += d - 1;
  time_t utc = (time_t)(days * 86400ULL + h * 3600UL + mi * 60UL + sec);
  xSemaphoreTake(queueMutex, portMAX_DELAY);
  gpsEpoch = utc;
  gpsEpochMillis = millis();
  xSemaphoreGive(queueMutex);
}

static bool prepareTlsClock() {
  xSemaphoreTake(queueMutex, portMAX_DELAY);
  time_t utc = gpsEpoch;
  uint32_t age = millis() - gpsEpochMillis;
  xSemaphoreGive(queueMutex);
  if (!utc || age > 3600000UL) return false;
  tlsClient.setX509Time(utc + age / 1000UL);
  return true;
}

static bool gpsFresh() {
  if (!gpsParser.location.isValid() || !gpsParser.date.isValid() ||
      !gpsParser.time.isValid() || !gpsParser.speed.isValid()) return false;
  unsigned long la = gpsParser.location.age(), ta = gpsParser.time.age();
  unsigned long skew = la > ta ? la - ta : ta - la;
  if (la >= GPS_MAX_AGE || ta >= GPS_MAX_AGE ||
      gpsParser.date.age() >= GPS_MAX_AGE || gpsParser.speed.age() >= GPS_MAX_AGE ||
      skew > GPS_MAX_SKEW) return false;
  const double lat = gpsParser.location.lat(), lon = gpsParser.location.lng();
  const double speed = gpsParser.speed.kmph();
  return isfinite(lat) && isfinite(lon) && isfinite(speed) &&
         lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180 && speed >= 0 &&
         validCalendar(gpsParser.date.year(), gpsParser.date.month(), gpsParser.date.day()) &&
         gpsParser.time.hour() < 24 && gpsParser.time.minute() < 60 &&
         gpsParser.time.second() < 60;
}
static bool makeTelemetry(Telemetry &item) {
  item = Telemetry{};
  ++sequenceId;
  int idLen = snprintf(item.id, sizeof(item.id), "%s-%s-%lu", DEVICE_ID, bootId,
                       (unsigned long)sequenceId);
  if (idLen < 0 || (size_t)idLen >= sizeof(item.id)) return false;
  bool valid = gpsFresh();
  char stamp[25] = {}, observed[28] = "null";
  char lat[32] = "null", lon[32] = "null", speed[32] = "null";
  char sat[24] = "null", hdop[32] = "null";
  if (valid) {
    int n = snprintf(stamp, sizeof(stamp), "%04u-%02u-%02uT%02u:%02u:%02uZ",
      (unsigned)gpsParser.date.year(), (unsigned)gpsParser.date.month(),
      (unsigned)gpsParser.date.day(), (unsigned)gpsParser.time.hour(),
      (unsigned)gpsParser.time.minute(), (unsigned)gpsParser.time.second());
    valid = n == 20 && (!lastObserved[0] || strcmp(stamp, lastObserved) > 0);
  }
  if (valid) {
    snprintf(observed, sizeof(observed), "\"%s\"", stamp);
    snprintf(lat, sizeof(lat), "%.6f", gpsParser.location.lat());
    snprintf(lon, sizeof(lon), "%.6f", gpsParser.location.lng());
    int n = snprintf(speed, sizeof(speed), "%.2f", gpsParser.speed.kmph());
    if (n < 0 || (size_t)n >= sizeof(speed)) return false;
  }
  if (gpsParser.satellites.isValid() && gpsParser.satellites.age() < GPS_MAX_AGE)
    snprintf(sat, sizeof(sat), "%lu", (unsigned long)gpsParser.satellites.value());
  if (gpsParser.hdop.isValid() && gpsParser.hdop.age() < GPS_MAX_AGE &&
      isfinite(gpsParser.hdop.hdop()) && gpsParser.hdop.hdop() >= 0)
    snprintf(hdop, sizeof(hdop), "%.2f", gpsParser.hdop.hdop());
  // trip_id null: backend mencocokkan trip berdasarkan observed_at, bukan waktu terima.
  int n = snprintf(item.payload, sizeof(item.payload),
    "{\"device_id\":\"%s\",\"boot_id\":\"%s\",\"sequence_id\":%lu,"
    "\"message_id\":\"%s\",\"trip_id\":null,\"observed_at\":%s,"
    "\"latitude\":%s,\"longitude\":%s,\"speed_kmh\":%s,\"gps_valid\":%s,"
    "\"satellites\":%s,\"hdop\":%s}",
    DEVICE_ID, bootId, (unsigned long)sequenceId, item.id, observed,
    lat, lon, speed, valid ? "true" : "false", sat, hdop);
  if (n <= 0 || (size_t)n > MAX_PAYLOAD) return false;
  item.len = (uint16_t)n;
  if (valid) memcpy(lastObserved, stamp, sizeof(lastObserved));
  return true;
}
static void gpsTask(void *) {
  uint32_t lastSample = millis(), lastMonitor = lastSample;
  for (;;) {
    while (gpsSerial.available()) gpsParser.encode(gpsSerial.read());
    uint32_t now = millis();
    if (now - lastMonitor >= MONITOR_MS) {
      lastMonitor = now;
      updateTlsClock();
      if (gpsFresh()) {
        Serial.printf("[GPS] VALID | lat=%.6f | lon=%.6f | km/jam=%.2f | age_ms=%lu\n",
                      gpsParser.location.lat(), gpsParser.location.lng(), gpsParser.speed.kmph(),
                      (unsigned long)gpsParser.location.age());
      } else {
        Serial.printf("[GPS] INVALID | age_ms=%lu | chars=%lu\n",
                      (unsigned long)gpsParser.location.age(), (unsigned long)gpsParser.charsProcessed());
      }
    }
    if (now - lastSample >= SAMPLE_MS) {
      lastSample = now; // Tidak mengarang sampel yang terlewat.
      Telemetry item;
      if (makeTelemetry(item)) addTelemetry(item);
      else Serial.printf("[BUFFER] Payload gagal dibuat | seq=%lu\n", (unsigned long)sequenceId);
    }
    vTaskDelay(pdMS_TO_TICKS(10));
  }
}

// ACK callback dapat dipanggil di dalam endMessage()/poll().
// Tidak melakukan operasi modem lain atau memegang mutex selama operasi jaringan.
static void onAck(int messageSize) {
  String topic = mqttClient.messageTopic();
  int retained = mqttClient.messageRetain();
  int qos = mqttClient.messageQoS();
  // Payload di luar batas akan dibuang oleh poll() library.
  if (messageSize <= 0 || messageSize > (int)MAX_PAYLOAD) return;
  char raw[MAX_PAYLOAD + 1];
  int received = mqttClient.read((uint8_t *)raw, (size_t)messageSize);
  if (received != messageSize || topic != MQTT_ACK_TOPIC || retained != 0 || qos != 1) return;
  size_t n = (size_t)received;
  raw[n] = '\0';
  JsonDocument doc;
  if (deserializeJson(doc, raw, n) || !doc.is<JsonObject>()) return;
  const char *device = doc["device_id"].as<const char *>();
  const char *id = doc["message_id"].as<const char *>();
  const char *status = doc["status"].as<const char *>();
  if (!device || !id || !status || strcmp(device, DEVICE_ID) != 0 ||
      (strcmp(status, "stored") != 0 && strcmp(status, "duplicate") != 0)) return;
  xSemaphoreTake(queueMutex, portMAX_DELAY);
  bool removed = queue.ack(id);
  unsigned remaining = queue.size();
  xSemaphoreGive(queueMutex);
  if (removed) {
    // Hanya ACK aplikasi yang membuktikan jalur penuh kembali sehat.
    recovery.deliveryHealthy();
    hardwareAttempts = 0;
    initFailures = 0;
    hardwareRecoveryPending = false;
    hardwareRecoveryRequiresNoAT = false;
    Serial.printf("[ACK BACKEND] %s | %s | buffer=%u/60\n", id, status, remaining);
  } else {
    Serial.printf("[ACK] Diabaikan (bukan head yang sudah dicoba): %s\n", id);
  }
}

static void scheduleReconnect(const char *reason) {
  ackSubscribed = false;
  nextConnect = millis() + reconnectDelay;
  Serial.printf("[KONEKSI] %s | retry dalam %lu ms\n", reason, (unsigned long)reconnectDelay);
  reconnectDelay = reconnectDelay >= RECONNECT_MAX / 2 ? RECONNECT_MAX : reconnectDelay * 2;
}
static void disconnectMqtt() {
  ackSubscribed = false;
  // ArduinoMqttClient::stop() memanggil ESP_SSLClient::stop(), yang menutup
  // socket TinyGSM baik setelah handshake sukses maupun gagal.
  uint32_t started = millis();
  mqttClient.stop();
  attemptedThisSession = false;
  Serial.printf("[SOCKET] MQTT/TLS/TCP ditutup sebelum reconnect | durasi=%lu ms\n",
                (unsigned long)(millis() - started));
}
// Hanya loop Arduino yang memanggil fungsi ini. Task GPS tetap berjalan.
static bool restartModemHardware(bool automatic, const char *reason) {
  if (!RELAY_ENABLED || !recovery.cooldownOK(millis()) ||
      (automatic && hardwareAttempts >= MAX_HW_RESTARTS)) return false;
  if (automatic) ++hardwareAttempts;
  manualRestartRequested = false;
  disconnectMqtt();
  // Hindari TX aktif saat modem tidak diberi daya. Isolasi hardware tetap
  // diperlukan bila pengukuran menunjukkan suplai balik dari rangkaian lain.
  sim800.end();
  pinMode(SIM800_RX, INPUT);
  pinMode(SIM800_TX, INPUT);
  modemInitialized = false;
  Serial.printf("[HW] Power cycle SIM800L | alasan=%s | %s | auto=%u/%u\n",
                reason, automatic ? "otomatis" : "manual",
                (unsigned)hardwareAttempts, (unsigned)MAX_HW_RESTARTS);
  setRelayActive(true);
  Serial.printf("[HW] Daya modem diputus %lu ms\n", (unsigned long)RELAY_OFF_MS);
  delay(RELAY_OFF_MS);
  setRelayActive(false);
  Serial.println("[HW] Daya modem kembali; tunggu boot");
  delay(MODEM_BOOT_MS);
  sim800.begin(115200, SERIAL_8N1, SIM800_RX, SIM800_TX);
  recovery.recordRestart(millis(), false); // cooldown bersama; kuota software tidak berubah
  reconnectDelay = RECONNECT_MIN;
  scheduleReconnect("Hardware recovery selesai; cek AT dan koneksi ulang");
  return true;
}
static bool requestHardwareRecovery(const char *reason, bool requiresNoAT = false) {
  if (!RELAY_ENABLED || !AUTO_HW_RECOVERY_ENABLED) {
    Serial.printf("[HW] Eskalasi %s ditahan: relay/auto belum diverifikasi\n", reason);
    return false;
  }
  if (hardwareAttempts >= MAX_HW_RESTARTS) {
    Serial.printf("[HW] Eskalasi %s ditahan: batas %u percobaan tercapai\n",
                  reason, (unsigned)MAX_HW_RESTARTS);
    return false;
  }
  // Tiga AT gagal tidak menunggu RADIO_FAILURE_MS atau putaran networkTask.
  // Hanya cooldown yang boleh menunda tindakan hardware otomatis.
  if (recovery.cooldownOK(millis())) {
    Serial.printf("[HW] Eskalasi langsung: %s\n", reason);
    return restartModemHardware(true, reason);
  }
  if (!hardwareRecoveryPending)
    Serial.printf("[HW] Eskalasi menunggu cooldown %lu ms: %s\n",
                  (unsigned long)MODEM_RESTART_COOLDOWN, reason);
  hardwareRecoveryReason = reason;
  hardwareRecoveryRequiresNoAT = requiresNoAT;
  hardwareRecoveryPending = true;
  return true;
}
static bool handleNoAT(bool scheduleRetry) {
  uint8_t failures = recovery.noAT();
  Serial.printf("[RECOVERY] AT gagal (batas %lu ms) | %u/%u berturut-turut\n",
                (unsigned long)AT_TIMEOUT_MS, (unsigned)failures,
                (unsigned)AT_FAILURE_LIMIT);
  if (failures < AT_FAILURE_LIMIT) return false;
  modemInitialized = false;
  recovery.clearRadioTimer(); // Tiga AT gagal: modem tidak dapat dinilai sebagai radio sehat.
  // AT tidak responsif: eskalasi segera tanpa menunggu RADIO_FAILURE_MS.
  if (!requestHardwareRecovery("AT gagal 3 kali berturut-turut", true) && scheduleRetry)
    scheduleReconnect("AT tidak merespons; relay otomatis belum tersedia");
  return true;
}
static bool probeAT(bool scheduleRetry = true) {
  for (uint8_t attempt = 0; attempt < AT_FAILURE_LIMIT; ++attempt) {
    if (modem.testAT(AT_TIMEOUT_MS)) {
      recovery.atOK();
      nextAtCheck = millis() + AT_CHECK_MS;
      return true;
    }
    if (handleNoAT(scheduleRetry)) {
      nextAtCheck = millis() + AT_CHECK_MS;
      return false;
    }
    Serial.printf("[RECOVERY] Ulang AT setelah %lu ms\n", (unsigned long)AT_RETRY_GAP_MS);
    vTaskDelay(pdMS_TO_TICKS(AT_RETRY_GAP_MS));
  }
  nextAtCheck = millis() + AT_CHECK_MS;
  return false;
}
static void restartModemSoftware(bool automatic) {
  // Dipanggil dari loop, setelah MQTT ditutup. GPS task dan FIFO tidak disentuh.
  if (!recovery.cooldownOK(millis())) {
    scheduleReconnect("Restart ditunda: cooldown");
    return;
  }
  // Cek ulang AT sebelum restart: jangan kirim restart pada modem yang hang total.
  if (!probeAT()) return;
  disconnectMqtt();
  Serial.printf("[RECOVERY] Software restart SIM800L | %s\n", automatic ? "otomatis" : "uji manual");
  uint32_t started = millis();
  modemInitialized = modem.restart(); // TinyGSM melakukan restart + init, bukan ESP.restart().
  recovery.recordRestart(millis(), automatic);
  Serial.printf("[RECOVERY] Hasil restart=%s | durasi=%lu ms | auto=%u/%u\n",
                modemInitialized ? "OK" : "GAGAL", (unsigned long)(millis() - started),
                (unsigned)recovery.attempts(),
                (unsigned)MAX_AUTO_RESTARTS);
  if (modemInitialized) reconnectDelay = RECONNECT_MIN;
  // Jika AT masih responsif, kegagalan restart software tidak otomatis
  // memutus daya. Probe berikutnya yang memutuskan apakah modem hang.
  scheduleReconnect(modemInitialized ? "Modem diinisialisasi; sambung ulang" : "Restart modem gagal");
}
static void logRadioDiagnostics(const char *reason) {
  uint32_t now = millis();
  if (lastRadioDiagnosticAt && uint32_t(now - lastRadioDiagnosticAt) < RADIO_DIAG_INTERVAL_MS) return;
  lastRadioDiagnosticAt = now;
  Serial.printf("[RADIO-DIAG] alasan=%s | heap=%lu | stack_free=%lu\n", reason,
                (unsigned long)ESP.getFreeHeap(),
                (unsigned long)uxTaskGetStackHighWaterMark(nullptr));
  const char *commands[] = {"+CPIN?", "+CFUN?", "+CSQ", "+CREG?",
                            "+CGREG?", "+COPS?", "+CBC"};
  // Hanya dari network task, dan hanya ketika koneksi MQTT tidak aktif.
  for (const char *command : commands) {
    modem.sendAT(command);
    String response;
    int result = modem.waitResponse(1500L, response);
    response.replace("\r", " ");
    response.replace("\n", " ");
    if (response.length() > 96) response.remove(96);
    Serial.printf("[RADIO-DIAG] AT%s rc=%d respons=%s\n", command, result,
                  response.c_str());
  }
}
static bool handleRadioFailure(const char *reason) {
  logRadioDiagnostics(reason);
  if (!AUTO_SOFTWARE_RESTART_ENABLED) {
    recovery.clearRadioTimer();
    Serial.printf("[RECOVERY] %s; AT responsif, reconnect tanpa restart modem otomatis\n", reason);
    scheduleReconnect(reason);
    return false;
  }
  uint32_t now = millis();
  recovery.radioFailure(now);
  Serial.printf("[RECOVERY] %s | radio gagal >=%lu ms untuk restart software | auto=%u/%u\n",
                reason, (unsigned long)RADIO_FAILURE_MS,
                (unsigned)recovery.attempts(), (unsigned)MAX_AUTO_RESTARTS);
  if (recovery.autoDue(now)) {
    restartModemSoftware(true);
  } else {
    if (recovery.radioTimedOut(now) && recovery.attempts() >= MAX_AUTO_RESTARTS) {
      Serial.println("[RECOVERY] Batas software restart tercapai; tetap reconnect. Relay radio tidak diaktifkan.");
    }
    scheduleReconnect(reason);
  }
  return false;
}
static bool connectAll() {
  bool manual = manualRestartRequested;
  manualRestartRequested = false;
  if (!probeAT()) {
    if (manual) Serial.println("[TEST] Restart manual dibatalkan: AT tidak merespons");
    return false;
  }
  if (manual) {
    restartModemSoftware(false);
    return false;
  }
  if (!modemInitialized) {
    Serial.println("[SIM800L] Inisialisasi tanpa restart paksa...");
    uint32_t initStarted = millis();
    modemInitialized = modem.init();
    Serial.printf("[TIMING] modem.init=%s durasi=%lu ms\n",
                  modemInitialized ? "OK" : "GAGAL", (unsigned long)(millis() - initStarted));
    if (!modemInitialized) {
      if (initFailures < 255) ++initFailures;
      Serial.printf("[RECOVERY] Inisialisasi modem gagal %u kali\n", (unsigned)initFailures);
      // AT masih responsif; jangan memutus daya hanya karena init gagal.
      return handleRadioFailure("Inisialisasi modem gagal");
    }
    initFailures = 0;
    Serial.print("[SIM800L] Modem: ");
    Serial.println(modem.getModemInfo());
  }
  if (!modem.isNetworkConnected()) {
    Serial.println("[SIM800L] Mencari jaringan GSM...");
    uint32_t gsmStarted = millis();
    bool gsmReady = modem.waitForNetwork(10000L);
    Serial.printf("[TIMING] GSM registrasi=%s durasi=%lu ms\n",
                  gsmReady ? "OK" : "GAGAL", (unsigned long)(millis() - gsmStarted));
    if (!gsmReady) {
      Serial.printf("[SIM800L] CSQ=%d (99=tidak diketahui)\n", (int)modem.getSignalQuality());
      return handleRadioFailure("GSM belum terdaftar");
    }
  }
  Serial.println("[SIM800L] GSM terdaftar");
  if (!modem.isGprsConnected()) {
    Serial.println("[GPRS] Menghubungkan...");
    uint32_t gprsStarted = millis();
    bool gprsReady = modem.gprsConnect(APN, APN_USER, APN_PASS);
    Serial.printf("[TIMING] GPRS connect=%s durasi=%lu ms\n",
                  gprsReady ? "OK" : "GAGAL", (unsigned long)(millis() - gprsStarted));
    if (!gprsReady) {
      return handleRadioFailure("GPRS gagal");
    }
  }
  recovery.radioHealthy(); // MQTT/backend saja gagal bukan alasan restart modem.
  // Kuota recovery baru di-reset setelah ACK aplikasi, bukan hanya GPRS sehat.
  Serial.println("[GPRS] Terhubung");
  if (!prepareTlsClock()) {
    scheduleReconnect("TLS menunggu waktu UTC GPS yang valid"); return false;
  }
  Serial.printf("[TLS] Menghubungkan ke AWS | heap=%lu | stack_free=%lu\n",
                (unsigned long)ESP.getFreeHeap(),
                (unsigned long)uxTaskGetStackHighWaterMark(nullptr));
  uint32_t mqttStarted = millis();
  bool mqttReady = mqttClient.connect(MQTT_HOST, MQTT_PORT);
  Serial.printf("[TIMING] MQTT connect=%s durasi=%lu ms (termasuk TCP/TLS)\n",
                mqttReady ? "OK" : "GAGAL", (unsigned long)(millis() - mqttStarted));
  if (!mqttReady) {
    Serial.printf("[MQTT] connectError=%d (-2=Client::connect gagal sebelum CONNACK)\n",
                  mqttClient.connectError());
    // Hindari pengambilan string error SSL setelah koneksi gagal.
    disconnectMqtt();
    scheduleReconnect("MQTT/TLS gagal");
    return false;
  }
  // ArduinoMqttClient subscribe() mengembalikan keberhasilan, bukan QoS.
  if (!mqttClient.subscribe(MQTT_ACK_TOPIC, 1) || mqttClient.subscribeQoS() != 1) {
    disconnectMqtt(); scheduleReconnect("Subscribe ACK QoS 1 gagal"); return false;
  }
  ackSubscribed = true;
  reconnectDelay = RECONNECT_MIN;
  lastNetCheck = millis();
  nextSend = lastNetCheck;
  attemptedThisSession = false;
  Serial.println("[MQTT] Terhubung | subscribe ACK QoS 1 OK");
  return true;
}
static bool checkLink() {
  if (pauseTest) return false;
  if (hardwareRecoveryPending) {
    if (!recovery.cooldownOK(millis())) return false;
    // Gangguan bisa pulih sendiri selama cooldown; jangan memutus daya tanpa
    // memastikan modem masih tidak merespons AT tepat sebelum power cycle.
    if (hardwareRecoveryRequiresNoAT && modem.testAT(AT_TIMEOUT_MS)) {
      recovery.atOK();
      hardwareRecoveryPending = false;
      hardwareRecoveryRequiresNoAT = false;
      hardwareRecoveryReason = nullptr;
      scheduleReconnect("AT pulih sebelum hardware recovery");
      return false;
    }
    const char *reason = hardwareRecoveryReason ? hardwareRecoveryReason : "gangguan modem";
    hardwareRecoveryPending = false;
    hardwareRecoveryRequiresNoAT = false;
    hardwareRecoveryReason = nullptr;
    if (restartModemHardware(true, reason)) return false;
    scheduleReconnect("Hardware recovery tertunda/ditolak");
    return false;
  }
  if (manualRestartRequested) {
    if (ackSubscribed) disconnectMqtt();
    return connectAll();
  }
  if (ackSubscribed && mqttClient.connected()) {
    uint32_t pollStarted = millis();
    mqttClient.poll();
    if (uint32_t(millis() - pollStarted) >= 1000UL)
      Serial.printf("[TIMING] MQTT poll lambat durasi=%lu ms\n",
                    (unsigned long)(millis() - pollStarted));
    if (!mqttClient.connected()) {
      disconnectMqtt(); scheduleReconnect("MQTT putus"); return false;
    }
    uint32_t now = millis();
    if (now - lastNetCheck >= NET_CHECK_MS) {
      lastNetCheck = now;
      if (!probeAT()) {
        if (ackSubscribed) disconnectMqtt();
        return false;
      }
      if (!modem.isNetworkConnected() || !modem.isGprsConnected()) {
        disconnectMqtt(); return handleRadioFailure("GSM/GPRS putus");
      }
    }
    return true;
  }
  if (ackSubscribed) {
    disconnectMqtt(); scheduleReconnect("MQTT putus"); return false;
  }
  // Probe AT offline tidak menunggu backoff GSM/GPRS/MQTT, seperti Optimized lama.
  uint32_t now = millis();
  if (!deadlineReached(now, nextConnect)) {
    if (deadlineReached(now, nextAtCheck)) probeAT(false);
    return false;
  }
  return connectAll();
}
static void sendHead() {
  if (!ackSubscribed || !deadlineReached(millis(), nextSend)) return;
  Telemetry item;
  if (!snapshotHead(item)) return;
  bool same = strcmp(item.id, lastAttemptId) == 0;
  uint32_t now = millis();
  if (same && attemptedThisSession && now - lastAttemptAt < retryDelay) return;
  // Head mungkin telah dibuang producer ketika buffer penuh. Jangan tandai head baru.
  xSemaphoreTake(queueMutex, portMAX_DELAY);
  bool marked = queue.markAttempt(item.id);
  xSemaphoreGive(queueMutex);
  if (!marked) return;
  if (item.attempted) {
    ++retries;
    Serial.printf("[RETRY] %s | total=%lu\n", item.id, (unsigned long)retries);
  }
  retryDelay = (same && attemptedThisSession) ? backoff(retryDelay) : ACK_TIMEOUT;
  memcpy(lastAttemptId, item.id, sizeof(lastAttemptId));
  attemptedThisSession = true;
  // Salinan lokal tetap utuh meskipun head di-drop saat publish blocking.
  uint32_t publishStarted = millis();
  bool ok = mqttClient.beginMessage(MQTT_TOPIC, (unsigned long)item.len, false, 1) != 0;
  if (ok) ok = mqttClient.write((const uint8_t *)item.payload, item.len) == item.len;
  if (ok) ok = mqttClient.endMessage() != 0;
  Serial.printf("[TIMING] MQTT publish=%s durasi=%lu ms\n",
                ok ? "OK" : "GAGAL", (unsigned long)(millis() - publishStarted));
  lastAttemptAt = millis();
  nextSend = lastAttemptAt + DRAIN_GAP;
  if (ok) Serial.printf("[MQTT] PUBACK %s (ACK aplikasi menentukan penghapusan)\n", item.id);
  else {
    Serial.printf("[MQTT] Publish gagal: %s\n", item.id);
    disconnectMqtt(); scheduleReconnect("Publish gagal");
  }
}
static void serialCommands() {
  while (Serial.available()) {
    int c = Serial.read();
    if (c == 'h' || c == 'H') {
      if (!RELAY_ENABLED) Serial.println("[HW] Relay belum diaktifkan di konfigurasi");
      else if (pauseTest) Serial.println("[HW] Ketik r dahulu untuk keluar dari pause");
      else if (!restartModemHardware(false, "perintah serial h")) Serial.println("[HW] Restart ditunda: cooldown");
      continue;
    }
    if ((c == 'b' || c == 'B') && !pauseTest) {
      pauseTest = true;
      manualRestartRequested = false;
      recovery.clearRadioTimer();
      if (ackSubscribed) disconnectMqtt();
      Serial.println("[TEST] MQTT dipause; GPS tetap masuk buffer. r = lanjut");
    } else if ((c == 'r' || c == 'R') && pauseTest) {
      pauseTest = false;
      nextConnect = millis(); reconnectDelay = RECONNECT_MIN;
      Serial.println("[TEST] MQTT dilanjutkan");
    } else if (c == 'm' || c == 'M') {
      if (pauseTest) Serial.println("[TEST] Ketik r dahulu; modem restart tidak dijalankan saat pause");
      else if (!recovery.cooldownOK(millis())) Serial.println("[TEST] Restart ditolak: cooldown 30 detik");
      else {
        manualRestartRequested = true;
        Serial.println("[TEST] Permintaan software restart SIM800L diterima");
      }
    }
  }
}
// Semua akses modem dan MQTT dilakukan oleh task jaringan ini.
static void networkTask(void *) {
  nextConnect = millis() + 1500;
  nextAtCheck = nextConnect;
  uint32_t lastHeartbeat = millis();
  for (;;) {
    serialCommands();
    if (checkLink()) sendHead();
    if (uint32_t(millis() - lastHeartbeat) >= 30000UL) {
      lastHeartbeat = millis();
      xSemaphoreTake(queueMutex, portMAX_DELAY);
      size_t queued = queue.size();
      xSemaphoreGive(queueMutex);
      Serial.printf("[NET-HEARTBEAT] up=%lu ms | mqtt=%u | fifo=%u/%u | heap=%lu | stack_free=%lu\n",
                    (unsigned long)millis(), (unsigned)ackSubscribed,
                    (unsigned)queued, (unsigned)CAPACITY,
                    (unsigned long)ESP.getFreeHeap(),
                    (unsigned long)uxTaskGetStackHighWaterMark(nullptr));
    }
    vTaskDelay(pdMS_TO_TICKS(20));
  }
}

static const char *resetReasonName(esp_reset_reason_t reason) {
  switch (reason) {
    case ESP_RST_POWERON: return "POWERON";
    case ESP_RST_EXT: return "EXTERNAL";
    case ESP_RST_SW: return "SOFTWARE";
    case ESP_RST_PANIC: return "PANIC";
    case ESP_RST_INT_WDT: return "INT_WDT";
    case ESP_RST_TASK_WDT: return "TASK_WDT";
    case ESP_RST_WDT: return "WDT";
    case ESP_RST_DEEPSLEEP: return "DEEPSLEEP";
    case ESP_RST_BROWNOUT: return "BROWNOUT";
    case ESP_RST_SDIO: return "SDIO";
    default: return "UNKNOWN";
  }
}

void setup() {
  Serial.begin(115200);
  if (RELAY_ENABLED) {
    setRelayActive(false);
  }
  Serial.printf("[HW] Relay GPIO%d %s | auto=%s | h = uji power cycle\n",
                RELAY_PIN, RELAY_ENABLED ? "AKTIF" : "NONAKTIF (verifikasi polaritas dan kelistrikan)",
                AUTO_HW_RECOVERY_ENABLED ? "AKTIF" : "NONAKTIF");
  sim800.begin(115200, SERIAL_8N1, SIM800_RX, SIM800_TX);
  gpsSerial.setRxBufferSize(2048); // sebelum begin()
  gpsSerial.begin(9600, SERIAL_8N1, GPS_RX, GPS_TX);
  uint64_t chipId = ESP.getEfuseMac();
  snprintf(bootId, sizeof(bootId), "B%08lX%08lX", (unsigned long)(chipId & 0xFFFFFFFFUL),
           (unsigned long)esp_random());
  esp_reset_reason_t reason = esp_reset_reason();
  Serial.printf("\nPM-TRAVEL | build=%s | compiled=%s %s | boot=%s | reset_reason=%d (%s)\n",
                FIRMWARE_BUILD_ID, __DATE__, __TIME__, bootId, (int)reason,
                resetReasonName(reason));
  Serial.println("[INFO] Broker privat AWS TLS; buffer RAM hilang saat reset.");
  Serial.printf("[RECOVERY] AT check=%lu ms, batas=%lu ms x %u, jeda=%lu ms | cooldown=%lu ms\n",
                (unsigned long)AT_CHECK_MS,
                (unsigned long)AT_TIMEOUT_MS, (unsigned)AT_FAILURE_LIMIT,
                (unsigned long)AT_RETRY_GAP_MS,
                (unsigned long)MODEM_RESTART_COOLDOWN);
  Serial.printf("[RECOVERY] GSM/GPRS dengan AT responsif: restart software setelah %lu ms | max=%u | relay radio=%s\n",
                (unsigned long)RADIO_FAILURE_MS, (unsigned)MAX_AUTO_RESTARTS,
                "NONAKTIF (pemicu baru tidak diimplementasikan)");
  Serial.printf("[RECOVERY] Link check=%lu ms | reconnect=%lu-%lu ms | relay off=%lu ms, boot=%lu ms\n",
                (unsigned long)NET_CHECK_MS, (unsigned long)RECONNECT_MIN,
                (unsigned long)RECONNECT_MAX, (unsigned long)RELAY_OFF_MS,
                (unsigned long)MODEM_BOOT_MS);
  Serial.println("[TEST] b = pause MQTT, r = lanjut, m = uji restart SIM800L (Serial Monitor)");
  queueMutex = xSemaphoreCreateMutexStatic(&mutexStorage);
  if (!queueMutex) { Serial.println("[FATAL] Mutex gagal"); return; }
  if (strcmp(MQTT_PASSWORD, "ISI_PASSWORD_PMT001") == 0 ||
      !strstr(MQTT_CA, "-----BEGIN CERTIFICATE-----")) {
    Serial.println("[FATAL] Isi password dan sertifikat publik AWS sebelum upload.");
    queueMutex = nullptr; return;
  }
  tlsClient.setClient(&gsmClient, true);
  tlsClient.setCACert(MQTT_CA);
  tlsClient.setBufferSizes(16384, 1024);
  tlsClient.setSSLVersion(BR_TLS12, BR_TLS12);
  tlsClient.setDebugLevel(1);
  mqttClient.setUsernamePassword(MQTT_USERNAME, MQTT_PASSWORD);
  mqttClient.setId(MQTT_CLIENT_ID);
  mqttClient.setCleanSession(true);
  mqttClient.setKeepAliveInterval(60000UL);
  mqttClient.setConnectionTimeout(30000UL);
  mqttClient.onMessage(onAck);
  if (xTaskCreate(gpsTask, "gps_capture", 6144, nullptr, 2, nullptr) != pdPASS) {
    queueMutex = nullptr;
    Serial.println("[FATAL] Task GPS gagal dibuat"); return;
  }
  if (xTaskCreatePinnedToCore(networkTask, "mqtt_tls", 24576, nullptr,
                              1, nullptr, 1) != pdPASS) {
    Serial.println("[FATAL] Task MQTT gagal dibuat; GPS tetap berjalan");
    return;
  }
  Serial.println("[INFO] Task MQTT TLS stack 24 KiB aktif");
}

void loop() {
  delay(1000);
}
