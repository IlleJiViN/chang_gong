#include <Arduino.h>
#include <WiFi.h>
#include <ESPmDNS.h>
#include <esp_http_server.h>
#include <esp_random.h>

#include "../wifi_setup/secrets.h"
#include "control.h"
#include "page.h"

constexpr uint8_t AIN1_PIN = 25;
constexpr uint8_t AIN2_PIN = 26;
constexpr uint8_t STBY_PIN = 33;
constexpr uint8_t SERVO_PIN = 27;
constexpr uint8_t MOTOR_CHANNEL = 0;
constexpr uint8_t SERVO_CHANNEL = 8;
constexpr uint32_t SERVO_HZ = 50;
constexpr uint32_t SERVO_BITS = 16;
constexpr uint32_t WAKE_MS = 2;
constexpr uint32_t CENTER_SETTLE_MS = 600;
constexpr char HOSTNAME[] = "esp32-boat";

struct OutputState {
  bool fault = false;
  bool stby = false;
  bool reversing = false;
  int direction = 0;
  int percent = 0;
  int pwm = 0;
  int steering = 0;
  int pulse = 0;
};

portMUX_TYPE stateLock = portMUX_INITIALIZER_UNLOCKED;
ControlSession session;
OutputState reported;
const char *stopReason = "boot";
bool networkReady = false;

// The Arduino loop is the only code that writes motor or servo outputs.
BoatMotion motion;
OutputState output;
uint64_t owner = 0;
uint8_t motorPin = 0;
uint32_t wakeAt = 0;
uint32_t servoAt = 0;
uint32_t lastTick = 0;
bool servoReady = false;
bool mdnsReady = false;
bool wifiWasUp = false;

bool disableDrive() {
  digitalWrite(STBY_PIN, LOW);
  const bool ok = !output.stby || ledcWrite(motorPin, 0);
  output.stby = false;
  output.direction = output.percent = output.pwm = 0;
  return ok;
}

void latchFault(const char *detail) {
  disableDrive();
  if (servoReady) ledcDetach(SERVO_PIN);
  pinMode(SERVO_PIN, OUTPUT);
  digitalWrite(SERVO_PIN, LOW);
  servoReady = false;
  output.pulse = output.steering = 0;
  output.reversing = false;
  output.fault = true;
  portENTER_CRITICAL(&stateLock);
  session = {};
  stopReason = "pwm_fault";
  reported = output;
  portEXIT_CRITICAL(&stateLock);
  Serial.printf("PWM fault: %s\n", detail);
}

bool applyDrive(uint32_t now) {
  if (!motion.direction) return disableDrive();
  const uint8_t pin = motion.direction > 0 ? AIN1_PIN : AIN2_PIN;
  if (!output.stby || motorPin != pin) {
    if (!disableDrive()) return false;
    if (motorPin != pin) {
      if (motorPin && !ledcDetach(motorPin)) return false;
      const uint8_t inactive = pin == AIN1_PIN ? AIN2_PIN : AIN1_PIN;
      pinMode(inactive, OUTPUT);
      digitalWrite(inactive, LOW);
      motorPin = 0;
      if (!ledcAttachChannel(pin, MOTOR_PWM_HZ, 8, MOTOR_CHANNEL)) return false;
      motorPin = pin;
    }
    if (!ledcWrite(motorPin, 0)) return false;
    digitalWrite(STBY_PIN, HIGH);
    output.stby = true;
    wakeAt = millis();
    return true;
  }
  if (now - wakeAt < WAKE_MS) return true;
  const int percent = motion.percent();
  const int duty = pwmDuty(percent);
  if (output.pwm != duty && !ledcWrite(motorPin, duty)) return false;
  output.direction = motion.direction;
  output.percent = percent;
  output.pwm = duty;
  return true;
}

bool applySteering() {
  const uint16_t pulse = motion.servoPulse();
  const uint32_t duty = (uint64_t(pulse) * SERVO_HZ * (1UL << SERVO_BITS) + 500000) / 1000000;
  if (output.pulse != pulse && !ledcWrite(SERVO_PIN, duty)) return false;
  output.pulse = pulse;
  output.steering = motion.steeringPercent();
  return true;
}

void publishOutputs() {
  portENTER_CRITICAL(&stateLock);
  reported = output;
  portEXIT_CRITICAL(&stateLock);
}

esp_err_t sendError(httpd_req_t *request, const char *code, const char *message) {
  httpd_resp_set_status(request, code);
  httpd_resp_set_type(request, "text/plain; charset=utf-8");
  return httpd_resp_sendstr(request, message);
}

esp_err_t sendStatus(httpd_req_t *request) {
  OutputState state;
  bool armed;
  const char *reason;
  portENTER_CRITICAL(&stateLock);
  state = reported;
  armed = session.token != 0;
  reason = stopReason;
  portEXIT_CRITICAL(&stateLock);
  const String ip = WiFi.localIP().toString();
  char json[640];
  snprintf(json, sizeof(json),
           "{\"firmware\":\"boat_web\",\"ip\":\"%s\",\"rssi\":%ld,\"uptime_ms\":%lu,"
           "\"armed\":%s,\"fault\":%s,\"stop_reason\":\"%s\","
           "\"drive\":{\"direction\":%d,\"percent\":%d,\"pwm\":%d,\"stby\":%s,\"reversing\":%s},"
           "\"servo\":{\"position\":%d,\"pulse_us\":%d},"
           "\"limits\":{\"min_percent\":%lu,\"max_percent\":%lu,\"left_us\":%lu,"
           "\"center_us\":%lu,\"right_us\":%lu}}",
           ip.c_str(), (long)WiFi.RSSI(), (unsigned long)millis(),
           armed ? "true" : "false", state.fault ? "true" : "false", reason,
           state.direction, state.percent, state.pwm, state.stby ? "true" : "false",
           state.reversing ? "true" : "false", state.steering, state.pulse,
           (unsigned long)MINIMUM_DUTY_PERCENT, (unsigned long)MAXIMUM_DUTY_PERCENT,
           (unsigned long)STEER_LEFT_US, (unsigned long)SERVO_CENTER_US,
           (unsigned long)STEER_RIGHT_US);
  httpd_resp_set_type(request, "application/json");
  httpd_resp_set_hdr(request, "Cache-Control", "no-store");
  return httpd_resp_sendstr(request, json);
}

bool sameOrigin(httpd_req_t *request) {
  char host[40], origin[56], control[4];
  if (httpd_req_get_hdr_value_str(request, "Host", host, sizeof(host)) != ESP_OK ||
      httpd_req_get_hdr_value_str(request, "Origin", origin, sizeof(origin)) != ESP_OK ||
      httpd_req_get_hdr_value_str(request, "X-Boat-Control", control, sizeof(control)) != ESP_OK ||
      strcmp(control, "1") != 0) return false;
  const String ip = WiFi.localIP().toString();
  if (ip != host && strcmp(host, "esp32-boat.local") != 0 &&
      ip + ":80" != host && strcmp(host, "esp32-boat.local:80") != 0) return false;
  char expected[56];
  snprintf(expected, sizeof(expected), "http://%s", host);
  return strcmp(origin, expected) == 0;
}

int hexDigit(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  return -1;
}

uint64_t readToken(httpd_req_t *request) {
  char header[17];
  if (httpd_req_get_hdr_value_str(request, "X-Boat-Session", header, sizeof(header)) != ESP_OK ||
      strlen(header) != 16) return 0;
  uint64_t token = 0;
  for (char c : header) {
    if (!c) break;
    const int digit = hexDigit(c);
    if (digit < 0) return 0;
    token = (token << 4) | digit;
  }
  return token;
}

esp_err_t arm(httpd_req_t *request) {
  if (!sameOrigin(request)) return sendError(request, "403 Forbidden", "same origin required");
  if (request->content_len) return sendError(request, "400 Bad Request", "expected empty body");
  const uint32_t now = millis();
  const bool wifiUp = WiFi.status() == WL_CONNECTED;
  uint64_t token;
  do { token = (uint64_t(esp_random()) << 32) | esp_random(); } while (!token);
  portENTER_CRITICAL(&stateLock);
  if (session.expire(now)) stopReason = "timeout";
  const bool ready = wifiUp && networkReady && !reported.fault && !reported.stby;
  const bool busy = session.token != 0;
  if (ready && !busy) {
    session = {token, now, 0};
    stopReason = "none";
  }
  portEXIT_CRITICAL(&stateLock);
  if (!ready || busy) return sendError(request, "409 Conflict", "controller busy or unavailable");
  char json[48];
  snprintf(json, sizeof(json), "{\"token\":\"%016llx\"}", (unsigned long long)token);
  httpd_resp_set_type(request, "application/json");
  httpd_resp_set_hdr(request, "Cache-Control", "no-store");
  return httpd_resp_sendstr(request, json);
}

esp_err_t input(httpd_req_t *request) {
  if (!sameOrigin(request)) return sendError(request, "403 Forbidden", "same origin required");
  char body;
  if (request->content_len != 1 || httpd_req_recv(request, &body, 1) != 1 || hexDigit(body) < 0)
    return sendError(request, "400 Bad Request", "expected one hexadecimal key mask");
  const uint64_t token = readToken(request);
  const uint32_t now = millis();
  const bool wifiUp = WiFi.status() == WL_CONNECTED;
  portENTER_CRITICAL(&stateLock);
  if (session.expire(now)) stopReason = "timeout";
  const bool accepted = wifiUp && token && token == session.token && !reported.fault;
  if (accepted) {
    session.keys = hexDigit(body);
    session.lastInput = now;
  }
  portEXIT_CRITICAL(&stateLock);
  if (!accepted) return sendError(request, "409 Conflict", "control session expired or unavailable");
  return sendStatus(request);
}

esp_err_t stop(httpd_req_t *request) {
  if (!sameOrigin(request)) return sendError(request, "403 Forbidden", "same origin required");
  if (request->content_len) return sendError(request, "400 Bad Request", "expected empty body");
  const uint64_t token = readToken(request);
  portENTER_CRITICAL(&stateLock);
  if (token && token == session.token) {
    session = {};
    stopReason = "operator";
  }
  portEXIT_CRITICAL(&stateLock);
  httpd_resp_set_status(request, "204 No Content");
  return httpd_resp_send(request, nullptr, 0);
}

esp_err_t showPage(httpd_req_t *request) {
  httpd_resp_set_type(request, "text/html; charset=utf-8");
  httpd_resp_set_hdr(request, "Cache-Control", "no-store");
  httpd_resp_set_hdr(request, "X-Frame-Options", "DENY");
  return httpd_resp_send(request, BOAT_PAGE, sizeof(BOAT_PAGE) - 1);
}

bool startWeb() {
  httpd_config_t config = HTTPD_DEFAULT_CONFIG();
  config.recv_wait_timeout = 1;
  config.send_wait_timeout = 1;
  config.lru_purge_enable = true;
  httpd_handle_t server = nullptr;
  if (httpd_start(&server, &config) != ESP_OK) return false;
  const httpd_uri_t routes[] = {
      {"/", HTTP_GET, showPage, nullptr},
      {"/api/status", HTTP_GET, sendStatus, nullptr},
      {"/api/arm", HTTP_POST, arm, nullptr},
      {"/api/input", HTTP_POST, input, nullptr},
      {"/api/stop", HTTP_POST, stop, nullptr},
  };
  for (const auto &route : routes) {
    if (httpd_register_uri_handler(server, &route) != ESP_OK) {
      httpd_stop(server);
      return false;
    }
  }
  return true;
}

void setup() {
  for (uint8_t pin : {STBY_PIN, AIN1_PIN, AIN2_PIN, SERVO_PIN}) {
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
  }
  Serial.begin(115200);
  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.setAutoReconnect(true);
  WiFi.setHostname(HOSTNAME);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  if (!startWeb()) {
    latchFault("HTTP server initialization");
    return;
  }
  Serial.println("BOAT WEB: waiting for Wi-Fi; motor disabled");
}

void loop() {
  const bool wifiUp = WiFi.status() == WL_CONNECTED;
  ControlSession current;
  portENTER_CRITICAL(&stateLock);
  const uint32_t now = millis();
  if (!wifiUp) {
    networkReady = false;
    if (session.token) {
      session = {};
      stopReason = "wifi_lost";
    }
  }
  if (session.expire(now)) stopReason = "timeout";
  current = session;
  portEXIT_CRITICAL(&stateLock);

  if (!output.fault) {
    if (owner != current.token) {
      owner = current.token;
      motion.stopDrive(now);
      if (!disableDrive()) latchFault("stop");
    }
    if (!output.fault && owner && !servoReady) {
      servoReady = ledcAttachChannel(SERVO_PIN, SERVO_HZ, SERVO_BITS, SERVO_CHANNEL);
      if (!servoReady || !applySteering()) latchFault("servo initialization");
      servoAt = millis();
    }
    const uint8_t keys = !output.fault && owner && servoReady &&
                                 millis() - servoAt >= CENTER_SETTLE_MS ? current.keys : 0;
    if (bool(keys & KEY_UP) == bool(keys & KEY_DOWN)) motion.stopDrive(now);
    if (!output.fault && now - lastTick >= CONTROL_MS) {
      // A delayed loop only advances a single step and cannot jump to full power.
      motion.advance(now, CONTROL_MS, keys);
      lastTick = now;
      const int requested = bool(keys & KEY_UP) - bool(keys & KEY_DOWN);
      output.reversing = motion.waitingForReverse(now, requested) ||
                         (requested && motion.direction == -requested);
      if (servoReady && !applySteering()) latchFault("servo write");
    }
    if (!output.fault && !applyDrive(now)) latchFault("motor PWM write");
    publishOutputs();
  }
  if (wifiUp && !wifiWasUp) {
    if (!mdnsReady) mdnsReady = MDNS.begin(HOSTNAME);
    Serial.printf("READY http://%s/ %s\n", WiFi.localIP().toString().c_str(),
                  mdnsReady ? "http://esp32-boat.local/" : "");
    portENTER_CRITICAL(&stateLock);
    networkReady = true;
    portEXIT_CRITICAL(&stateLock);
  }
  wifiWasUp = wifiUp;
  delay(2);
}
