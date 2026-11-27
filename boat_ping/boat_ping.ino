#include "config.h"
#include "../wifi_setup/secrets.h"
#include <WiFi.h>
#include <atomic>

#include "lwip/inet_chksum.h"
#include "lwip/ip.h"
#include "lwip/prot/icmp.h"
#include "lwip/raw.h"
#include "lwip/tcpip.h"

// W10..W13 in the original boat drawing. All power grounds are common.
constexpr uint8_t AIN1_PIN = 25;
constexpr uint8_t AIN2_PIN = 26;
constexpr uint8_t STBY_PIN = 33;
constexpr uint8_t SERVO_PIN = 27;
// Classic ESP32: channels 0 and 8 belong to separate timer groups.
constexpr uint8_t MOTOR_CHANNEL = 0;
constexpr uint8_t SERVO_CHANNEL = 8;
constexpr uint8_t MOTOR_PWM_BITS = 8;
constexpr uint8_t SERVO_PWM_BITS = 16;
constexpr uint32_t SERVO_PWM_HZ = 50;
constexpr uint32_t UPDATE_MS = 20;
constexpr uint32_t WAKE_MS = 2;
constexpr uint32_t SEQUENCE_MS =
    2 * (WAKE_MS + RAMP_UP_MS + RAMP_DOWN_MS) + DIRECTION_PAUSE_MS;

enum Phase { IDLE, WAKING, RAMPING_UP, RAMPING_DOWN, PAUSING };
enum Trigger { TRIGGER_DISABLED, TRIGGER_ARMED, TRIGGER_REQUESTED };
std::atomic<Trigger> trigger{TRIGGER_DISABLED};
Phase phase = IDLE;
bool reversing = false;
bool motorAttached = false;
bool servoAttached = false;
bool wasConnected = false;
bool halted = false;
uint8_t motorPin = AIN1_PIN;
uint32_t phaseStarted = 0;
uint32_t sequenceStarted = 0;
uint32_t lastUpdate = 0;
uint32_t lastAttempt = 0;
uint32_t runCount = 0;
raw_pcb *pingReceiver = nullptr;

const char *directionName() {
  return reversing ? "REVERSE" : "FORWARD";
}

bool writeServo(uint32_t pulseUs) {
  const uint32_t duty =
      (uint64_t(pulseUs) * SERVO_PWM_HZ * (1UL << SERVO_PWM_BITS) + 500000) /
      1000000;
  return servoAttached && ledcWrite(SERVO_PIN, duty);
}

bool stopMotor() {
  // Disable the bridge first; even a failed LEDC call cannot leave it enabled.
  digitalWrite(STBY_PIN, LOW);
  return !motorAttached || ledcWrite(motorPin, 0);
}

void fail(const char *message) {
  trigger.store(TRIGGER_DISABLED);
  const bool motorStopped = stopMotor();
  const bool centered = writeServo(SERVO_CENTER_US);
  phase = IDLE;
  halted = true;
  Serial.printf("ERROR %s; STBY=0 motor_pwm=%s servo_center=%s\n", message,
                motorStopped ? "OK" : "FAIL", centered ? "OK" : "FAIL");
}

bool writeMotion(uint32_t percent, uint32_t pulseUs) {
  if (percent != 0 &&
      (percent < MINIMUM_DUTY_PERCENT || percent > MAXIMUM_DUTY_PERCENT)) {
    Serial.printf("REJECT duty=%lu minimum=%lu maximum=%lu\n",
                  (unsigned long)percent, (unsigned long)MINIMUM_DUTY_PERCENT,
                  (unsigned long)MAXIMUM_DUTY_PERCENT);
    fail("duty outside configured range");
    return false;
  }
  const uint32_t duty = (((1UL << MOTOR_PWM_BITS) - 1) * percent + 50) / 100;
  if (!motorAttached || !ledcWrite(motorPin, duty) || !writeServo(pulseUs)) {
    fail("PWM write failed");
    return false;
  }
  return true;
}

bool beginDirection(bool reverse) {
  if (!stopMotor()) {
    fail("motor stop failed before direction change");
    return false;
  }
  const uint8_t nextPin = reverse ? AIN2_PIN : AIN1_PIN;
  if (motorAttached && motorPin != nextPin) {
    if (!ledcDetach(motorPin)) {
      fail("motor PWM detach failed");
      return false;
    }
    motorAttached = false;
    pinMode(motorPin, OUTPUT);
    digitalWrite(motorPin, LOW);
  }
  if (!motorAttached) {
    motorPin = nextPin;
    motorAttached =
        ledcAttachChannel(motorPin, MOTOR_PWM_HZ, MOTOR_PWM_BITS, MOTOR_CHANNEL);
  }
  if (!motorAttached || !writeMotion(0, SERVO_CENTER_US)) {
    if (!halted) fail("motor PWM attach failed");
    return false;
  }
  // Only the active direction pin uses LEDC. The other is an ordinary LOW GPIO.
  const uint8_t inactivePin = reverse ? AIN1_PIN : AIN2_PIN;
  pinMode(inactivePin, OUTPUT);
  digitalWrite(inactivePin, LOW);
  reversing = reverse;
  digitalWrite(STBY_PIN, HIGH);
  phaseStarted = millis();
  phase = WAKING;
  Serial.printf("BOAT %s WAKE\n", directionName());
  return true;
}

uint32_t interpolate(uint32_t from, uint32_t to, uint32_t elapsed,
                     uint32_t duration) {
  if (elapsed >= duration) return to;
  return int64_t(from) + (int64_t(to) - from) * elapsed / duration;
}

bool updateRamp(uint32_t elapsed, bool rising) {
  const uint32_t endpoint = reversing ? SERVO_REVERSE_US : SERVO_FORWARD_US;
  const uint32_t duration = rising ? RAMP_UP_MS : RAMP_DOWN_MS;
  return writeMotion(
      interpolate(rising ? MINIMUM_DUTY_PERCENT : MAXIMUM_DUTY_PERCENT,
                  rising ? MAXIMUM_DUTY_PERCENT : MINIMUM_DUTY_PERCENT,
                  elapsed, duration),
      interpolate(rising ? SERVO_CENTER_US : endpoint,
                  rising ? endpoint : SERVO_CENTER_US, elapsed, duration));
}

void logEndpoint(const char *label, uint32_t percent, uint32_t pulseUs) {
  Serial.printf("BOAT %s %s duty=%lu servo_us=%lu\n", directionName(), label,
                (unsigned long)percent, (unsigned long)pulseUs);
}

void abortSequence(const char *reason) {
  trigger.store(TRIGGER_DISABLED);
  if (!stopMotor() || !writeServo(SERVO_CENTER_US)) {
    fail("abort output reset failed");
    return;
  }
  phase = IDLE;
  Serial.printf("BOAT ABORT %s; STBY=0 servo_us=%lu\n", reason,
                (unsigned long)SERVO_CENTER_US);
}

void printStatus() {
  Serial.printf("BOAT CONFIG min=%lu max=%lu motor_hz=%lu up_ms=%lu down_ms=%lu pause_ms=%lu "
                "center_us=%lu forward_us=%lu reverse_us=%lu total_ms=%lu\n",
                (unsigned long)MINIMUM_DUTY_PERCENT,
                (unsigned long)MAXIMUM_DUTY_PERCENT, (unsigned long)MOTOR_PWM_HZ,
                (unsigned long)RAMP_UP_MS,
                (unsigned long)RAMP_DOWN_MS, (unsigned long)DIRECTION_PAUSE_MS,
                (unsigned long)SERVO_CENTER_US, (unsigned long)SERVO_FORWARD_US,
                (unsigned long)SERVO_REVERSE_US, (unsigned long)SEQUENCE_MS);
  Serial.printf("BOAT STATUS %s phase=%u wifi=%s STBY=%d\n",
                halted ? "HALTED" : phase == IDLE ? "IDLE" : "BUSY",
                unsigned(phase), WiFi.status() == WL_CONNECTED ? "UP" : "DOWN",
                digitalRead(STBY_PIN));
  if (!halted && wasConnected && WiFi.status() == WL_CONNECTED) {
    Serial.printf("READY IP=%s; ping -n 1 %s\n",
                  WiFi.localIP().toString().c_str(),
                  WiFi.localIP().toString().c_str());
  }
}

u8_t onPing(void *, raw_pcb *, pbuf *packet, const ip_addr_t *) {
  const uint16_t headerLength = ip_current_header_tot_len();
  icmp_echo_hdr echo;
  if (!ip4_addr_cmp(ip4_current_dest_addr(), netif_ip4_addr(ip_current_netif())) ||
      packet->tot_len < headerLength + sizeof(echo) ||
      pbuf_copy_partial(packet, &echo, sizeof(echo), headerLength) != sizeof(echo) ||
      echo.type != ICMP_ECHO || echo.code != 0) {
    return 0;
  }
  // Borrow the descriptor; modifying the original Wi-Fi PBUF_REF breaks lwIP.
  pbuf checksumView = *packet;
  if (pbuf_remove_header(&checksumView, headerLength) != 0) return 0;
  if (inet_chksum_pbuf(&checksumView) == 0) {
    Trigger expected = TRIGGER_ARMED;
    trigger.compare_exchange_strong(expected, TRIGGER_REQUESTED);
  }
  // lwIP retains ownership and sends the normal echo reply, including when busy.
  return 0;
}

void registerPingReceiver(void *) {
  pingReceiver = raw_new_ip_type(IPADDR_TYPE_V4, IP_PROTO_ICMP);
  if (pingReceiver) raw_recv(pingReceiver, onPing, nullptr);
}

void setup() {
  pinMode(STBY_PIN, OUTPUT);
  digitalWrite(STBY_PIN, LOW);
  pinMode(AIN1_PIN, OUTPUT);
  pinMode(AIN2_PIN, OUTPUT);
  digitalWrite(AIN1_PIN, LOW);
  digitalWrite(AIN2_PIN, LOW);
  Serial.begin(115200);
  delay(500);
  servoAttached =
      ledcAttachChannel(SERVO_PIN, SERVO_PWM_HZ, SERVO_PWM_BITS, SERVO_CHANNEL);
  if (!servoAttached || !writeServo(SERVO_CENTER_US)) {
    fail("servo PWM initialization failed");
    return;
  }
  delay(600);  // Settle at center before accepting any network-triggered test.
  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.setHostname("esp32-boat-ping");
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  lastAttempt = millis();
  if (tcpip_callback_wait(registerPingReceiver, nullptr) != ERR_OK ||
      !pingReceiver) {
    fail("ping receiver initialization failed");
    return;
  }
  printStatus();
  Serial.println("Connecting; serial '?' prints status, 's' stops the test");
}

void loop() {
  // Keep serial input bounded so it cannot starve automatic stop handling.
  for (uint8_t i = 0; i < 32 && Serial.available(); ++i) {
    const int command = Serial.read();
    if (command == '?') printStatus();
    if (command == 's' && !halted) {
      abortSequence("serial stop");
      if (!halted && wasConnected && WiFi.status() == WL_CONNECTED)
        trigger.store(TRIGGER_ARMED);
    }
  }
  if (halted) {
    delay(2);
    return;
  }
  const uint32_t now = millis();
  const bool connected = WiFi.status() == WL_CONNECTED;
  if (!connected) {
    trigger.store(TRIGGER_DISABLED);
    if (wasConnected || phase != IDLE) abortSequence("Wi-Fi disconnected");
    wasConnected = false;
    if (!halted && now - lastAttempt >= 5000) {
      Serial.println("Wi-Fi reconnecting; motor stopped");
      WiFi.reconnect();
      lastAttempt = now;
    }
    delay(2);
    return;
  }
  if (!wasConnected) {
    wasConnected = true;
    trigger.store(TRIGGER_ARMED);
    printStatus();
  }
  if (phase != IDLE && now - sequenceStarted > SEQUENCE_MS + 1000) {
    fail("sequence timeout");
    return;
  }
  if (phase == IDLE && trigger.load() == TRIGGER_REQUESTED) {
    sequenceStarted = now;
    Serial.printf("BOAT START #%lu\n", (unsigned long)++runCount);
    beginDirection(false);
  } else if (phase == WAKING && now - phaseStarted >= WAKE_MS) {
    if (!updateRamp(0, true)) return;
    logEndpoint("UP", MINIMUM_DUTY_PERCENT, SERVO_CENTER_US);
    phase = RAMPING_UP;
    phaseStarted = lastUpdate = now;
  } else if (phase == RAMPING_UP || phase == RAMPING_DOWN) {
    const bool rising = phase == RAMPING_UP;
    const uint32_t elapsed = now - phaseStarted;
    const uint32_t duration = rising ? RAMP_UP_MS : RAMP_DOWN_MS;
    if (elapsed >= duration) {
      if (!updateRamp(duration, rising)) return;
      if (rising) {
        logEndpoint("PEAK", MAXIMUM_DUTY_PERCENT,
                    reversing ? SERVO_REVERSE_US : SERVO_FORWARD_US);
        phase = RAMPING_DOWN;
        phaseStarted = lastUpdate = now;
      } else {
        logEndpoint("LOW", MINIMUM_DUTY_PERCENT, SERVO_CENTER_US);
        if (!stopMotor()) {
          fail("motor stop failed after ramp");
          return;
        }
        if (!reversing) {
          phase = PAUSING;
          phaseStarted = now;
          Serial.printf("BOAT PAUSE ms=%lu STBY=0\n",
                        (unsigned long)DIRECTION_PAUSE_MS);
        } else {
          phase = IDLE;
          Serial.printf("BOAT DONE #%lu STBY=0 servo_us=%lu\n",
                        (unsigned long)runCount, (unsigned long)SERVO_CENTER_US);
          trigger.store(TRIGGER_ARMED);
        }
      }
    } else if (now - lastUpdate >= UPDATE_MS) {
      if (!updateRamp(elapsed, rising)) return;
      lastUpdate = now;
    }
  } else if (phase == PAUSING && now - phaseStarted >= DIRECTION_PAUSE_MS) {
    beginDirection(true);
  }
  delay(2);
}
