#include <Arduino.h>
#include "driver/gpio.h"
#include <ctype.h>
#include <errno.h>
#include <stdlib.h>

constexpr uint8_t AIN1_PIN = 25;
constexpr uint8_t AIN2_PIN = 26;
constexpr uint8_t STBY_PIN = 33;
constexpr uint32_t PWM_HZ = 20000;
constexpr uint8_t PWM_BITS = 8;
constexpr uint32_t LOW_PERCENT = 30;
constexpr uint32_t HIGH_PERCENT = 60;
constexpr uint32_t MAX_DUTY = (1UL << PWM_BITS) - 1;
constexpr uint32_t LOW_DUTY = (MAX_DUTY * LOW_PERCENT + 50) / 100;
constexpr uint32_t HIGH_DUTY = (MAX_DUTY * HIGH_PERCENT + 50) / 100;
constexpr uint32_t RUN_MS = 1000;
constexpr uint32_t WAKE_MS = 2;
static_assert(LOW_PERCENT > 0 && LOW_PERCENT < HIGH_PERCENT && HIGH_PERCENT <= 100,
              "Use 0 < low < high <= 100");

enum Phase { IDLE, WAKING, LOW_SPEED, HIGH_SPEED, FULL_OUTPUT, STARTUP_FULL, CUSTOM_OUTPUT };
Phase phase = IDLE;
bool fullRun = false;
bool compareRun = false;
bool manualRun = false;
uint32_t manualPercent = 0;
uint32_t manualDurationMs = 1000;
uint32_t activePwmHz = PWM_HZ;
char manualLine[64];
size_t manualLength = 0;
bool receivingManual = false;
bool discardManual = false;
bool manualWasBusy = false;
uint32_t phaseStarted = 0;
bool ain1Attached = false;
bool halted = false;

bool stopMotor() {
  digitalWrite(STBY_PIN, LOW);
  bool ok = true;
  if (ain1Attached) ok = ledcWrite(AIN1_PIN, 0) && ok;
  digitalWrite(AIN2_PIN, LOW);
  phase = IDLE;
  return ok;
}

void fail(const char *message) {
  stopMotor();
  halted = true;
  Serial.printf("ERROR %s; STBY=0\n", message);
}

bool setForward(uint32_t duty) {
  // Forward-only test: AIN2 is a plain LOW output, not another PWM channel.
  digitalWrite(AIN2_PIN, LOW);
  if (!ledcWrite(AIN1_PIN, duty)) {
    fail("PWM write failed");
    return false;
  }
  return true;
}

bool checkPins(const char *stage, bool running) {
  // Wait at least one PWM period for a duty update to reach the pad.
  delayMicroseconds(1000000 / activePwmHz + 100);
  const int standby = gpio_get_level((gpio_num_t)STBY_PIN);
  const int input1 = gpio_get_level((gpio_num_t)AIN1_PIN);
  const int input2 = gpio_get_level((gpio_num_t)AIN2_PIN);
  Serial.printf("PINS %s GPIO33=%d GPIO25=%d GPIO26=%d\n", stage, standby, input1, input2);
  // This reads ESP32 pad logic levels, not driver-terminal voltage or motor motion.
  return standby == int(running) && input1 == int(running) && input2 == LOW;
}

void logPwm(uint32_t duty) {
  delayMicroseconds(100);
  uint32_t samples = 0;
  uint32_t highSamples = 0;
  const uint32_t started = micros();
  // At least one period, capped by the supported minimum frequency at 20 ms.
  // This is a logic-duty check, not driver voltage, current, or motor speed.
  const uint32_t windowUs = max(5000UL, 1000000UL / activePwmHz);
  while (uint32_t(micros() - started) < windowUs) {
    highSamples += gpio_get_level((gpio_num_t)AIN1_PIN);
    ++samples;
  }
  const uint32_t sampled = samples ? (100 * highSamples + samples / 2) / samples : 0;
  Serial.printf("PWM GPIO25 requested=%lu%% sampled=%lu%% samples=%lu\n",
                (unsigned long)((100 * duty + MAX_DUTY / 2) / MAX_DUTY),
                (unsigned long)sampled, (unsigned long)samples);
}

bool setFrequency(uint32_t hz) {
  if (hz == activePwmHz) return true;
  const uint32_t actualHz = ledcChangeFrequency(AIN1_PIN, hz, PWM_BITS);
  if (!actualHz || gpio_input_enable((gpio_num_t)AIN1_PIN) != ESP_OK) {
    fail("PWM frequency configuration failed");
    return false;
  }
  activePwmHz = actualHz;
  return true;
}

void acceptManual(bool blocked) {
  // m <duty percent> <duration milliseconds> <PWM Hz> followed by newline.
  // Parse integers strictly: no signs, overflow, missing fields, or trailing text.
  unsigned long values[3];
  char *cursor = manualLine;
  for (size_t i = 0; i < 3; ++i) {
    while (isspace((unsigned char)*cursor)) ++cursor;
    if (!isdigit((unsigned char)*cursor)) {
      Serial.println("ERROR COMMAND expected: m <0..100> <100..10000> <50..40000>");
      return;
    }
    errno = 0;
    char *end;
    values[i] = strtoul(cursor, &end, 10);
    if (errno == ERANGE || (*end && !isspace((unsigned char)*end))) {
      Serial.println("ERROR COMMAND invalid integer");
      return;
    }
    cursor = end;
  }
  while (isspace((unsigned char)*cursor)) ++cursor;
  if (*cursor || values[0] > 100 || values[1] < 100 || values[1] > 10000 ||
      values[2] < 50 || values[2] > 40000) {
    Serial.println("ERROR COMMAND duty=0..100 ms=100..10000 hz=50..40000");
    return;
  }
  if (values[0] == 0) {
    if (!stopMotor() || !checkPins("STOP", false)) {
      fail("manual stop failed");
      return;
    }
    Serial.printf("ACK MANUAL duty=0 ms=%lu hz=%lu actual_hz=%lu\n",
                  values[1], values[2], (unsigned long)activePwmHz);
    Serial.println("MOTOR STOP STBY=0");
    return;
  }
  if (blocked || phase != IDLE) {
    Serial.println("BUSY command ignored");
    return;
  }
  if (!setFrequency(values[2])) return;
  manualPercent = values[0];
  manualDurationMs = values[1];
  manualRun = true;
  fullRun = false;
  compareRun = false;
  Serial.printf("ACK MANUAL duty=%lu ms=%lu hz=%lu actual_hz=%lu\n",
                values[0], values[1], values[2], (unsigned long)activePwmHz);
  digitalWrite(STBY_PIN, HIGH);
  phase = WAKING;
  phaseStarted = millis();
  Serial.println("MOTOR START mode=MANUAL");
}

void setup() {
  digitalWrite(STBY_PIN, LOW);
  pinMode(STBY_PIN, OUTPUT);
  digitalWrite(AIN1_PIN, LOW);
  digitalWrite(AIN2_PIN, LOW);
  pinMode(AIN1_PIN, OUTPUT);
  pinMode(AIN2_PIN, OUTPUT);
  Serial.begin(115200);
  ain1Attached = ledcAttach(AIN1_PIN, PWM_HZ, PWM_BITS);
  // LEDC can disable input sensing; explicitly enable it without changing output routing.
  if (!ain1Attached || gpio_input_enable((gpio_num_t)AIN1_PIN) != ESP_OK ||
      gpio_input_enable((gpio_num_t)AIN2_PIN) != ESP_OK ||
      gpio_input_enable((gpio_num_t)STBY_PIN) != ESP_OK || !stopMotor()) {
    fail("PWM initialization failed");
    return;
  }
  if (!checkPins("BOOT", false)) {
    fail("boot pin levels differ from expected LOW state");
    return;
  }
  Serial.println("READY USB; m <percent> <ms> <hz> + newline; r/f/c tests; s=stop; STBY=0");
}

void loop() {
  if (halted) {
    delay(100);
    return;
  }
  // Snapshot the available bytes so continuous input cannot delay motor timing.
  const int available = Serial.available();
  bool stopped = false;
  for (int i = 0; i < available; ++i) {
    const int command = Serial.read();
    if (command == 's' || command == 'S') {
      // If stop interrupts a line, never interpret its trailing bytes as
      // legacy run commands. Resume parsing after the next newline.
      const bool interruptedLine = receivingManual || discardManual;
      receivingManual = false;
      discardManual = interruptedLine;
      manualLength = 0;
      if (!stopMotor()) {
        fail("motor stop failed");
        return;
      }
      if (!checkPins("STOP", false)) {
        fail("stop pin levels differ from expected LOW state");
        return;
      }
      stopped = true;
      Serial.println("MOTOR STOP STBY=0");
    } else if (receivingManual || discardManual) {
      if (command == '\n') {
        if (!discardManual) {
          manualLine[manualLength] = '\0';
          acceptManual(manualWasBusy || stopped);
          if (halted) return;
        }
        receivingManual = false;
        discardManual = false;
        manualLength = 0;
      } else if (command != '\r' && !discardManual) {
        if (manualLength < sizeof(manualLine) - 1) {
          manualLine[manualLength++] = char(command);
        } else {
          discardManual = true;
          Serial.println("ERROR COMMAND line too long");
        }
      }
    } else if (command == 'm' || command == 'M') {
      receivingManual = true;
      manualLength = 0;
      manualWasBusy = stopped || phase != IDLE;
    } else if (command == 'r' || command == 'R' || command == 'f' || command == 'F' ||
               command == 'c' || command == 'C') {
      if (stopped || phase != IDLE) {
        Serial.println("BUSY command ignored");
      } else {
        if (!setFrequency(PWM_HZ)) return;
        manualRun = false;
        fullRun = command == 'f' || command == 'F';
        compareRun = command == 'c' || command == 'C';
        digitalWrite(STBY_PIN, HIGH);
        phase = WAKING;
        phaseStarted = millis();
        Serial.printf("MOTOR START mode=%s\n", compareRun ? "COMPARE" : (fullRun ? "FULL" : "PWM"));
      }
    }
  }

  const uint32_t now = millis();
  if (phase == WAKING && now - phaseStarted >= WAKE_MS) {
    const bool startAtFull = manualRun ? manualPercent == 100 : fullRun || compareRun;
    const uint32_t duty = manualRun ? (MAX_DUTY * manualPercent + 50) / 100
                                   : (startAtFull ? MAX_DUTY : LOW_DUTY);
    if (!setForward(duty)) return;
    phase = manualRun ? CUSTOM_OUTPUT : (compareRun ? STARTUP_FULL : (fullRun ? FULL_OUTPUT : LOW_SPEED));
    phaseStarted = now;
    const char *stage = manualRun ? "CUSTOM" : (compareRun ? "PRIME" : (fullRun ? "FULL" : "LOW"));
    Serial.printf("MOTOR %s duty=%lu/%lu\n", stage,
                  (unsigned long)duty,
                  (unsigned long)MAX_DUTY);
    if (startAtFull && !checkPins(stage, true)) {
      fail("full-output pin levels differ from GPIO33=1 GPIO25=1 GPIO26=0");
      return;
    }
    if (!startAtFull) logPwm(duty);
  } else if (phase == STARTUP_FULL && now - phaseStarted >= RUN_MS) {
    if (!setForward(LOW_DUTY)) return;
    phase = LOW_SPEED;
    phaseStarted = now;
    Serial.printf("MOTOR LOW duty=%lu/%lu\n", (unsigned long)LOW_DUTY,
                  (unsigned long)MAX_DUTY);
    logPwm(LOW_DUTY);
  } else if (phase == LOW_SPEED && now - phaseStarted >= RUN_MS) {
    if (!setForward(HIGH_DUTY)) return;
    phase = HIGH_SPEED;
    phaseStarted = now;
    Serial.printf("MOTOR HIGH duty=%lu/%lu\n", (unsigned long)HIGH_DUTY,
                  (unsigned long)MAX_DUTY);
    logPwm(HIGH_DUTY);
  } else if ((phase == HIGH_SPEED || phase == FULL_OUTPUT || phase == CUSTOM_OUTPUT) &&
             now - phaseStarted >= (phase == CUSTOM_OUTPUT ? manualDurationMs : RUN_MS)) {
    if (!stopMotor()) {
      fail("motor stop failed");
      return;
    }
    if (!checkPins("STOP", false)) {
      fail("stop pin levels differ from expected LOW state");
      return;
    }
    Serial.println("MOTOR DONE STBY=0");
  }
  delay(2);
}
