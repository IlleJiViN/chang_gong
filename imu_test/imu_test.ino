#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WebServer.h>
#include <ESPmDNS.h>
#include <errno.h>
#include "lwip/sockets.h"
#include "../wifi_setup/secrets.h"
#include "imu_data.h"
#include "page.h"
#include "pose.h"

constexpr uint8_t SDA_PIN = 21;
constexpr uint8_t SCL_PIN = 22;
constexpr uint8_t IMU_ADDRESS = 0x68;  // AD0 -> GND in the boat drawing.
constexpr uint8_t MAG_ADDRESS = 0x0c;
constexpr uint32_t I2C_HZ = 100000;
constexpr uint32_t SAMPLE_MS = 10;
constexpr uint32_t MAX_AGE_MS = 300;
constexpr uint32_t RETRY_MS = 2000;
constexpr uint32_t STREAM_MS = 33;
constexpr char HOSTNAME[] = "esp32-imu";
constexpr uint8_t STBY_PIN = 33;
constexpr uint8_t AIN1_PIN = 25;
constexpr uint8_t AIN2_PIN = 26;
constexpr uint8_t SERVO_PIN = 27;

WebServer server(80);
// ponytail: bound streaming to three viewers; keep the REST endpoint available.
NetworkClient viewers[3];
SensorState motion;
SensorState compass;
int16_t accelRaw[3] = {};
int16_t gyroRaw[3] = {};
int16_t magRaw[3] = {};
uint8_t magAdjustment[3] = {};
bool wireReady = false;
bool wasConnected = false;
bool mdnsReady = false;
uint32_t lastProbe = 0;
uint32_t lastSample = 0;
uint32_t lastWifiAttempt = 0;
uint32_t lastStream = 0;

bool readRegisters(uint8_t address, uint8_t reg, uint8_t *data, size_t length) {
  Wire.beginTransmission(address);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(address, length, true) != length) {
    while (Wire.available()) Wire.read();
    return false;
  }
  for (size_t i = 0; i < length; ++i) data[i] = Wire.read();
  return true;
}

bool writeRegister(uint8_t address, uint8_t reg, uint8_t value) {
  Wire.beginTransmission(address);
  Wire.write(reg);
  Wire.write(value);
  return Wire.endTransmission(true) == 0;
}

bool initializeMotion() {
  motion.valid = motion.initialized = false;
  motion.identity = -1;
  motion.status = "i2c_begin_failed";
  if (wireReady) Wire.end();
  wireReady = Wire.begin(SDA_PIN, SCL_PIN, I2C_HZ);
  Wire.setTimeOut(50);
  if (!wireReady) return false;

  motion.status = "not_found";
  uint8_t identity;
  if (!readRegisters(IMU_ADDRESS, 0x75, &identity, 1)) return false;
  motion.identity = identity;
  motion.status = "wrong_identity";
  if (!motionIdentitySupported(identity)) return false;
  if (identity != 0x71)
    Serial.printf("MODEL WARNING expected MPU-9250/0x71, detected %s/0x%02X\n",
                  motionModel(identity), identity);

  motion.status = "init_failed";
  if (!writeRegister(IMU_ADDRESS, 0x6b, 0x80)) return false;  // Device reset.
  delay(100);
  if (!writeRegister(IMU_ADDRESS, 0x6b, 0x01)) return false;  // Wake, PLL clock.
  delay(10);
  const uint8_t settings[][2] = {
      {0x6c, 0x00},  // Enable all accelerometer/gyroscope axes.
      {0x1a, 0x03},  // Gyro low-pass filter, 41 Hz.
      {0x19, 0x09},  // Internal sample rate 100 Hz; host targets the same rate.
      {0x1b, 0x00},  // Gyroscope +/-250 degrees/second.
      {0x1c, 0x00},  // Accelerometer +/-2 g.
      {0x1d, 0x03},  // Enable accelerometer low-pass filtering.
      {0x6a, 0x00},  // Disable auxiliary I2C master.
      {0x37, 0x22},  // Bypass to AK8963; latch interrupt until INT_STATUS is read.
      {0x38, 0x01},  // Enable raw data-ready status; INT pin is not connected.
  };
  for (const auto &setting : settings) {
    if (!writeRegister(IMU_ADDRESS, setting[0], setting[1])) return false;
  }
  motion.initialized = true;
  motion.status = "waiting_data";
  return true;
}

bool initializeCompass() {
  compass.valid = compass.initialized = false;
  compass.identity = -1;
  compass.status = "not_found";
  uint8_t identity;
  if (!readRegisters(MAG_ADDRESS, 0x00, &identity, 1)) return false;
  compass.identity = identity;
  compass.status = "wrong_identity";
  if (identity != 0x48) return false;

  compass.status = "init_failed";
  if (!writeRegister(MAG_ADDRESS, 0x0b, 0x01)) return false;  // Soft reset.
  delay(1);
  if (!writeRegister(MAG_ADDRESS, 0x0a, 0x00)) return false;  // Power down.
  delay(1);
  if (!writeRegister(MAG_ADDRESS, 0x0a, 0x0f)) return false;  // Fuse ROM access.
  delay(1);
  const bool adjustmentRead = readRegisters(MAG_ADDRESS, 0x10, magAdjustment, 3);
  // Leave Fuse ROM mode even when its read failed.
  const bool poweredDown = writeRegister(MAG_ADDRESS, 0x0a, 0x00);
  delay(1);
  if (!adjustmentRead || !poweredDown) return false;
  if (!writeRegister(MAG_ADDRESS, 0x0a, 0x16)) return false;  // 16-bit, 100 Hz.
  delay(1);
  compass.initialized = true;
  compass.status = "waiting_data";
  return true;
}

void readMotion() {
  // INT_STATUS plus the 14 contiguous acceleration/temperature/gyro bytes.
  uint8_t data[15];
  if (!readRegisters(IMU_ADDRESS, 0x3a, data, sizeof(data))) {
    motion.valid = false;
    motion.initialized = false;
    motion.status = "read_error";
    compass.valid = compass.initialized = false;
    compass.status = "mpu_unavailable";
    return;
  }
  if (!(data[0] & 0x01)) {
    if (!motion.valid) motion.status = "waiting_data";
    return;
  }
  for (size_t axis = 0; axis < 3; ++axis) {
    accelRaw[axis] = bigEndian(data[1 + 2 * axis], data[2 + 2 * axis]);
    gyroRaw[axis] = bigEndian(data[9 + 2 * axis], data[10 + 2 * axis]);
  }
  motion.sampleMs = millis();
  ++motion.samples;
  motion.valid = true;
  motion.status = "ok";
}

void readCompass() {
  uint8_t status;
  if (!readRegisters(MAG_ADDRESS, 0x02, &status, 1)) {
    compass.valid = false;
    compass.initialized = false;
    compass.status = "read_error";
    return;
  }
  if (!(status & 0x01)) {
    if (!compass.valid) compass.status = "waiting_data";
    return;
  }
  // Include ST2: it releases the data latch, including after magnetic overflow.
  uint8_t data[7];
  if (!readRegisters(MAG_ADDRESS, 0x03, data, sizeof(data))) {
    compass.valid = false;
    compass.initialized = false;
    compass.status = "read_error";
    return;
  }
  if (data[6] & 0x08) {
    compass.valid = false;
    compass.status = "overflow";
    return;
  }
  // A missed intermediate sample is allowed; only the newest reading is shown.
  for (size_t axis = 0; axis < 3; ++axis)
    magRaw[axis] = littleEndian(data[2 * axis], data[1 + 2 * axis]);
  compass.sampleMs = millis();
  ++compass.samples;
  compass.valid = true;
  compass.status = "ok";
}

bool fresh(const SensorState &sensor, uint32_t now) {
  return sampleFresh(sensor.valid, sensor.samples, sensor.sampleMs, now, MAX_AGE_MS);
}

String sensorJson(const SensorState &sensor, uint8_t address, uint32_t now) {
  const bool valid = fresh(sensor, now);
  const char *status = sensor.valid && !valid ? "stale" : sensor.status;
  char prefix[96];
  snprintf(prefix, sizeof(prefix), "{\"address\":\"0x%02X\",\"who_am_i\":", address);
  String json(prefix);
  json += sensor.identity < 0 ? String("null") : String(sensor.identity);
  json += ",\"status\":\"";
  json += status;
  json += "\",\"valid\":";
  json += valid ? "true" : "false";
  json += ",\"sample_count\":" + String(sensor.samples);
  json += ",\"sample_ms\":";
  json += sensor.samples ? String(sensor.sampleMs) : String("null");
  json += ",\"age_ms\":";
  json += sensor.samples ? String(uint32_t(now - sensor.sampleMs)) : String("null");
  return json;  // Caller adds the sensor-specific vectors and closing brace.
}

String rawJson(const int16_t *values, bool valid) {
  if (!valid) return "null";
  char buffer[48];
  snprintf(buffer, sizeof(buffer), "[%d,%d,%d]", int(values[0]), int(values[1]),
           int(values[2]));
  return String(buffer);
}

String valuesJson(const float *values, bool valid) {
  if (!valid) return "null";
  char buffer[80];
  snprintf(buffer, sizeof(buffer), "[%.5f,%.5f,%.5f]", values[0], values[1], values[2]);
  return String(buffer);
}

String readingJson() {
  const uint32_t now = millis();
  const bool motionValid = fresh(motion, now);
  const bool magValid = fresh(compass, now);
  float accelG[3], gyroDps[3], magUt[3];
  for (size_t axis = 0; axis < 3; ++axis) {
    accelG[axis] = accelerationG(accelRaw[axis]);
    gyroDps[axis] = rotationDps(gyroRaw[axis]);
    magUt[axis] = magneticUt(magRaw[axis], magAdjustment[axis]);
  }
  String json;
  json.reserve(1200);
  json = "{\"firmware\":\"imu_test\",\"ip\":\"" + WiFi.localIP().toString() +
         "\",\"rssi_dbm\":" + String(WiFi.RSSI()) +
         ",\"uptime_ms\":" + String(now) + ",\"sample_period_ms\":" + String(SAMPLE_MS);
  json += ",\"imu\":" + sensorJson(motion, IMU_ADDRESS, now);
  json += ",\"model\":\"";
  json += motionModel(motion.identity);
  json += "\",\"expected_who_am_i\":113,\"model_matches_expected\":";
  json += motion.identity == 0x71 ? "true" : "false";
  json += ",\"accel_raw\":" + rawJson(accelRaw, motionValid);
  json += ",\"accel_g\":" + valuesJson(accelG, motionValid);
  json += ",\"gyro_raw\":" + rawJson(gyroRaw, motionValid);
  json += ",\"gyro_dps\":" + valuesJson(gyroDps, motionValid) + "}";
  json += ",\"mag\":" + sensorJson(compass, MAG_ADDRESS, now);
  json += ",\"raw\":" + rawJson(magRaw, magValid);
  json += ",\"ut\":" + valuesJson(magUt, magValid) + "}}";
  return json;
}

void sendImu() {
  server.sendHeader("Cache-Control", "no-store");
  server.send(200, "application/json; charset=utf-8", readingJson());
}

void startStream() {
  for (auto &viewer : viewers) {
    if (viewer.connected()) continue;
    viewer.stop();
    NetworkClient &client = server.client();
    client.setNoDelay(true);
    // Retain the shared socket ourselves. WebServer must release its request
    // slot after this handler so other viewers and REST requests can proceed.
    client.setSSE(false);
    client.print("HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n"
                 "Cache-Control: no-cache\r\nConnection: keep-alive\r\n\r\n"
                 "retry: 1000\n\n");
    viewer = client;
    return;
  }
  server.send(503, "text/plain", "Viewers busy; use /api/imu");
}

void streamReadings(uint32_t now) {
  if (now - lastStream < STREAM_MS) return;
  lastStream = now;
  bool active = false;
  for (auto &viewer : viewers) active = viewer.connected() || active;
  if (!active) return;
  const String event = "data: " + readingJson() + "\n\n";
  for (auto &viewer : viewers) {
    if (!viewer.connected()) continue;
    const int sent = ::send(viewer.fd(), event.c_str(), event.length(), MSG_DONTWAIT);
    // Skip a full socket without queuing old frames. A partial event cannot be
    // reused safely, so let EventSource reconnect instead of blocking sampling.
    if ((sent >= 0 && size_t(sent) != event.length()) ||
        (sent < 0 && errno != EAGAIN && errno != EWOULDBLOCK)) viewer.stop();
  }
}

void updateWifi(uint32_t now) {
  const bool connected = WiFi.status() == WL_CONNECTED;
  if (connected && !wasConnected) {
    mdnsReady = MDNS.begin(HOSTNAME);
    if (mdnsReady) MDNS.addService("http", "tcp", 80);
    Serial.printf("READY http://%s/ mdns=%s\n", WiFi.localIP().toString().c_str(),
                  mdnsReady ? "http://esp32-imu.local/" : "unavailable; use IP");
  }
  if (!connected && wasConnected) {
    for (auto &viewer : viewers) viewer.stop();
    if (mdnsReady) MDNS.end();
    mdnsReady = false;
    Serial.println("Wi-Fi disconnected; sensor sampling continues");
  }
  if (!connected && now - lastWifiAttempt >= 5000) {
    WiFi.reconnect();
    lastWifiAttempt = now;
  }
  wasConnected = connected;
}

void setup() {
  pinMode(STBY_PIN, OUTPUT);
  digitalWrite(STBY_PIN, LOW);
  for (uint8_t pin : {AIN1_PIN, AIN2_PIN, SERVO_PIN}) {
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
  }
  Serial.begin(115200);
  Serial.println("IMU TEST: motor disabled; servo signal LOW; '?' prints JSON");
  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);  // Avoid modem-sleep latency during interactive viewing.
  WiFi.setAutoReconnect(true);
  WiFi.setHostname(HOSTNAME);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  lastWifiAttempt = millis();
  // Start diagnostics even when the sensor is absent or has the wrong identity.
  server.on("/", HTTP_GET, []() {
    server.sendHeader("Cache-Control", "no-store");
    server.send_P(200, "text/html; charset=utf-8", IMU_PAGE);
  });
  server.on("/api/imu", HTTP_GET, sendImu);
  server.on("/events", HTTP_GET, startStream);
  server.on("/pose.js", HTTP_GET, []() {
    server.sendHeader("Cache-Control", "no-store");
    server.send_P(200, "application/javascript; charset=utf-8", IMU_POSE_JS);
  });
  server.onNotFound([]() { server.send(404, "text/plain", "Not found"); });
  server.begin();
  server.enableDelay(false);
  lastProbe = millis() - RETRY_MS;
}

void loop() {
  const uint32_t now = millis();
  updateWifi(now);
  server.handleClient();
  if (now - lastProbe >= RETRY_MS) {
    lastProbe = now;
    if (!motion.initialized) {
      compass.valid = compass.initialized = false;
      compass.status = "mpu_unavailable";
      initializeMotion();
      Serial.printf("MPU status=%s WHO_AM_I=%d (expected 113/0x71)\n",
                    motion.status, motion.identity);
    }
    if (motion.initialized && !compass.initialized) {
      initializeCompass();
      Serial.printf("AK8963 status=%s WIA=%d (expected 72/0x48)\n",
                    compass.status, compass.identity);
    }
  }
  if (now - lastSample >= SAMPLE_MS) {
    lastSample = now;
    if (motion.initialized) readMotion();
    if (motion.initialized && compass.initialized) readCompass();
  }
  if (Serial.available() && Serial.read() == '?') Serial.println(readingJson());
  streamReadings(millis());
  delay(1);
}
