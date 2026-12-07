#include <cassert>
#include "../control.h"

int main() {
  BoatMotion boat;
  uint32_t now = 1000;
  auto hold = [&](uint8_t keys, int ticks) {
    for (int i = 0; i < ticks; ++i) {
      now += CONTROL_MS;
      boat.advance(now, CONTROL_MS, keys);
      assert(!boat.percent() || boat.percent() >= MINIMUM_DUTY_PERCENT);
      assert(boat.percent() <= MAXIMUM_DUTY_PERCENT);
    }
  };

  hold(KEY_UP | KEY_RIGHT, 1);
  assert(boat.direction == 1 && boat.percent() == MINIMUM_DUTY_PERCENT);
  assert(boat.servoPulse() > SERVO_CENTER_US);
  hold(KEY_UP | KEY_RIGHT, 49);
  assert(boat.servoPulse() == 1750 && boat.steeringPercent() < 100);
  assert(boat.percent() > MINIMUM_DUTY_PERCENT && boat.percent() < MAXIMUM_DUTY_PERCENT);
  hold(KEY_UP | KEY_RIGHT, 20);
  assert(boat.steeringPercent() == 100 && boat.servoPulse() == STEER_RIGHT_US);
  hold(KEY_UP, 70);
  assert(boat.percent() == MAXIMUM_DUTY_PERCENT && boat.servoPulse() == SERVO_CENTER_US);
  hold(KEY_UP | KEY_DOWN, 1);
  assert(!boat.direction && !boat.percent());
  hold(KEY_DOWN | KEY_LEFT, 24);
  assert(!boat.direction && boat.waitingForReverse(now, -1));
  hold(KEY_DOWN | KEY_LEFT, 1);
  assert(boat.direction == -1 && boat.percent() == MINIMUM_DUTY_PERCENT);
  hold(KEY_DOWN | KEY_LEFT, 100);
  assert(boat.percent() == MAXIMUM_DUTY_PERCENT && boat.servoPulse() == STEER_LEFT_US);

  hold(KEY_UP, 50);
  assert(boat.direction == -1 && boat.percent() == 85 && boat.servoPulse() == 1400);
  hold(KEY_UP, 50);
  assert(!boat.direction && boat.waitingForReverse(now, 1) && boat.servoPulse() == SERVO_CENTER_US);
  hold(KEY_UP, 24);
  assert(!boat.percent());
  hold(KEY_UP, 1);
  assert(boat.direction == 1 && boat.percent() == MINIMUM_DUTY_PERCENT);
  hold(0, 1);
  assert(!boat.direction && !boat.percent());

  ControlSession session{123, 0xffffff00, KEY_UP};
  assert(!session.expire(0xf3));
  assert(session.expire(0xf4));
  assert(!session.token && !session.keys);
  assert(pwmDuty(0) == 0 && pwmDuty(70) == 179 && pwmDuty(100) == 255);
}
