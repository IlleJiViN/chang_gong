#pragma once

#include <stdint.h>

// Firmware settings: rebuild and upload after changing this file.
constexpr uint32_t MINIMUM_DUTY_PERCENT = 70;
constexpr uint32_t MAXIMUM_DUTY_PERCENT = 100;
constexpr uint32_t MOTOR_PWM_HZ = 20000;
constexpr uint32_t RAMP_UP_MS = 2000;
constexpr uint32_t RAMP_DOWN_MS = 2000;
constexpr uint32_t DIRECTION_PAUSE_MS = 500;

// Pulse widths, not guaranteed angles; swap the two endpoints to reverse steering.
constexpr uint32_t SERVO_CENTER_US = 1500;
constexpr uint32_t SERVO_FORWARD_US = 1250;
constexpr uint32_t SERVO_REVERSE_US = 1750;

static_assert(0 < MINIMUM_DUTY_PERCENT &&
                  MINIMUM_DUTY_PERCENT <= MAXIMUM_DUTY_PERCENT &&
                  MAXIMUM_DUTY_PERCENT <= 100,
              "Duty must satisfy 0 < minimum <= maximum <= 100");
static_assert(MOTOR_PWM_HZ >= 50 && MOTOR_PWM_HZ <= 40000,
              "Motor PWM frequency must be 50..40000 Hz");
static_assert(RAMP_UP_MS > 0 && RAMP_UP_MS <= 10000 &&
                  RAMP_DOWN_MS > 0 && RAMP_DOWN_MS <= 10000 &&
                  DIRECTION_PAUSE_MS > 0 && DIRECTION_PAUSE_MS <= 10000,
              "Ramp and pause durations must be 1..10000 ms");
static_assert(SERVO_CENTER_US >= 1000 && SERVO_CENTER_US <= 2000 &&
                  SERVO_FORWARD_US >= 1000 && SERVO_FORWARD_US <= 2000 &&
                  SERVO_REVERSE_US >= 1000 && SERVO_REVERSE_US <= 2000,
              "Servo pulse widths must be 1000..2000 us");
