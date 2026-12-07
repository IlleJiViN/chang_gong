#pragma once

#include "../boat_ping/config.h"

constexpr uint8_t KEY_UP = 1;
constexpr uint8_t KEY_DOWN = 2;
constexpr uint8_t KEY_LEFT = 4;
constexpr uint8_t KEY_RIGHT = 8;
constexpr uint32_t CONTROL_MS = 20;
constexpr uint32_t LEASE_MS = 500;
constexpr uint32_t STEER_LEFT_US = 1150;
constexpr uint32_t STEER_RIGHT_US = 1850;
constexpr uint32_t STEER_TO_END_MS = 1400;

static_assert(STEER_LEFT_US >= 1000 && STEER_LEFT_US <= 2000 &&
                  STEER_RIGHT_US >= 1000 && STEER_RIGHT_US <= 2000 &&
                  ((STEER_LEFT_US < SERVO_CENTER_US && SERVO_CENTER_US < STEER_RIGHT_US) ||
                   (STEER_RIGHT_US < SERVO_CENTER_US && SERVO_CENTER_US < STEER_LEFT_US)),
              "Web steering pulses must bracket the center within 1000..2000 us");

struct ControlSession {
  uint64_t token = 0;
  uint32_t lastInput = 0;
  uint8_t keys = 0;

  bool expire(uint32_t now) {
    if (!token || now - lastInput < LEASE_MS) return false;
    *this = {};
    return true;
  }
};

constexpr uint8_t pwmDuty(uint8_t percent) {
  return (255u * percent + 50) / 100;
}

struct BoatMotion {
  int8_t direction = 0;
  int8_t lastDirection = 0;
  uint32_t stoppedAt = 0;
  float power = 0;
  float steering = 0;

  void stopDrive(uint32_t now) {
    if (direction) {
      lastDirection = direction;
      stoppedAt = now;
    }
    direction = 0;
    power = 0;
  }

  bool waitingForReverse(uint32_t now, int8_t requested) const {
    return !direction && requested && lastDirection == -requested &&
           now - stoppedAt < DIRECTION_PAUSE_MS;
  }

  void advance(uint32_t now, uint32_t elapsed, uint8_t keys) {
    const int8_t requested = bool(keys & KEY_UP) - bool(keys & KEY_DOWN);
    const int steer = bool(keys & KEY_RIGHT) - bool(keys & KEY_LEFT);
    const float amount = 100.0f * elapsed / STEER_TO_END_MS;
    if (steer) {
      steering += steer * amount;
      if (steering < -100) steering = -100;
      if (steering > 100) steering = 100;
    } else if (steering > 0) {
      steering = steering > amount ? steering - amount : 0;
    } else if (steering < 0) {
      steering = steering < -amount ? steering + amount : 0;
    }

    const float range = MAXIMUM_DUTY_PERCENT - MINIMUM_DUTY_PERCENT;
    if (!requested) {
      stopDrive(now);
    } else if (!direction) {
      if (!waitingForReverse(now, requested)) {
        direction = requested;
        power = MINIMUM_DUTY_PERCENT;
      }
    } else if (direction == requested) {
      power += range * elapsed / RAMP_UP_MS;
      if (power > MAXIMUM_DUTY_PERCENT) power = MAXIMUM_DUTY_PERCENT;
    } else {
      power -= range * elapsed / RAMP_DOWN_MS;
      if (power <= MINIMUM_DUTY_PERCENT + 0.001f) stopDrive(now);
    }
  }

  uint8_t percent() const { return uint8_t(power + 0.5f); }

  int steeringPercent() const {
    return int(steering + (steering < 0 ? -0.5f : 0.5f));
  }

  uint16_t servoPulse() const {
    const int end = steering < 0 ? STEER_LEFT_US : STEER_RIGHT_US;
    const float fraction = (steering < 0 ? -steering : steering) / 100.0f;
    return uint16_t(SERVO_CENTER_US + (end - int(SERVO_CENTER_US)) * fraction + 0.5f);
  }
};
