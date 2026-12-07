import assert from 'node:assert/strict';
import test from 'node:test';
import {
  computeMarineGuidance,
  INITIAL_GUIDANCE_STATE,
  wrapAngleDeg,
} from './boatGuidance.ts';

test('wrapAngleDeg wraps angles cleanly into (-180, 180]', () => {
  assert.equal(wrapAngleDeg(0), 0);
  assert.equal(wrapAngleDeg(190), -170);
  assert.equal(wrapAngleDeg(-190), 170);
  assert.equal(wrapAngleDeg(-180), 180);
});

test('PD damping reduces steering angle when yaw rate already rotates toward target', () => {
  const calm = computeMarineGuidance(
    { boat: { x_m: 0, y_m: 0, yaw_deg: 0, yaw_rate_dps: 0 }, target: { x_m: 0.4, y_m: 0.15 }, nowMs: 100 },
    INITIAL_GUIDANCE_STATE,
  );
  const swingingFast = computeMarineGuidance(
    { boat: { x_m: 0, y_m: 0, yaw_deg: 0, yaw_rate_dps: 90 }, target: { x_m: 0.4, y_m: 0.15 }, nowMs: 100 },
    INITIAL_GUIDANCE_STATE,
  );
  assert.equal(calm.phase, 'APPROACH');
  assert.ok(calm.rudderDeg > swingingFast.rudderDeg);
  assert.ok(calm.throttlePct === 75 || calm.throttlePct >= 70);
});

test('pulse thrust mode emits only 0 or >= minForwardPct inside slowDistM', () => {
  const seen = new Set<number>();
  let state = INITIAL_GUIDANCE_STATE;
  for (let t = 0; t < 480; t += 40) {
    const out = computeMarineGuidance(
      { boat: { x_m: 0, y_m: 0, yaw_deg: 0, yaw_rate_dps: 0 }, target: { x_m: 0.25, y_m: 0.02 }, nowMs: t },
      state,
      { minForwardPct: 70, pulsePeriodMs: 480, pulseMode: true },
    );
    state = out.nextState;
    seen.add(out.throttlePct);
    assert.ok(out.throttlePct === 0 || out.throttlePct >= 70, `illegal throttle ${out.throttlePct}`);
  }
  assert.ok(seen.has(70) && seen.has(0), 'pulse crawl should alternate between burst and coast');
});

test('tank wall shield steers inward on warning radius and reverses on escape radius', () => {
  const warn = computeMarineGuidance(
    { boat: { x_m: 0.45, y_m: 0.0, yaw_deg: 0, yaw_rate_dps: 0 }, target: { x_m: 0.70, y_m: 0.0 }, nowMs: 1000 },
    INITIAL_GUIDANCE_STATE,
  );
  assert.notEqual(warn.rudderDeg, 0, 'should steer away instead of charging straight into tank wall');

  const escape = computeMarineGuidance(
    { boat: { x_m: 0.51, y_m: 0.0, yaw_deg: 5, yaw_rate_dps: 0 }, target: { x_m: 0.75, y_m: 0.0 }, nowMs: 1000 },
    INITIAL_GUIDANCE_STATE,
  );
  assert.equal(escape.phase, 'WALL_ESCAPE');
  assert.equal(escape.throttlePct, -70);
});

test('arrives cleanly at stopDistM and disengages after maxLossHoldMs when vision is lost', () => {
  const arrived = computeMarineGuidance(
    { boat: { x_m: 0.1, y_m: 0.1, yaw_deg: 0 }, target: { x_m: 0.18, y_m: 0.16 }, nowMs: 500 },
    INITIAL_GUIDANCE_STATE,
    { stopDistM: 0.15 },
  );
  assert.equal(arrived.phase, 'ARRIVED');
  assert.equal(arrived.throttlePct, 0);
  assert.equal(arrived.shouldDisengage, true);

  const lost0 = computeMarineGuidance({ boat: null, target: null, nowMs: 1000 }, INITIAL_GUIDANCE_STATE);
  assert.equal(lost0.phase, 'LOST_HOLD');
  assert.equal(lost0.shouldDisengage, false);

  const lostExpired = computeMarineGuidance({ boat: null, target: null, nowMs: 2600 }, lost0.nextState);
  assert.equal(lostExpired.phase, 'LOST_HOLD');
  assert.equal(lostExpired.shouldDisengage, true);
  assert.equal(lostExpired.throttlePct, 0);
  assert.equal(lostExpired.nextState.integralDegSec, 0);
});

test('PID integral accumulates over time to correct steady heading error', () => {
  // Heading error ~ 12 deg: target at (0.4, 0.085) -> atan2(0.085, 0.4) ~= 12.0 deg
  const target = { x_m: 0.4, y_m: 0.085 };
  const boat = { x_m: 0, y_m: 0, yaw_deg: 0, yaw_rate_dps: 0 };
  let state = INITIAL_GUIDANCE_STATE;
  const first = computeMarineGuidance({ boat, target, nowMs: 0 }, state, { ki: 0.25 });
  state = first.nextState;
  let last = first;
  for (let t = 100; t <= 1000; t += 100) {
    last = computeMarineGuidance({ boat, target, nowMs: t }, state, { ki: 0.25 });
    state = last.nextState;
  }
  assert.equal(first.pidTerms.i, 0);
  assert.ok(last.pidTerms.i > 0, `expected positive integral term, got ${last.pidTerms.i}`);
  assert.ok(last.rudderDeg > first.rudderDeg, `expected rudder ${last.rudderDeg} > ${first.rudderDeg}`);
});

test('PID anti-windup freezes integration above 45 deg and clamps integral output', () => {
  // Large error (> 45 deg): integral freezes at 0
  const largeTarget = { x_m: 0.0, y_m: 0.4 }; // +90 deg
  const boat = { x_m: 0, y_m: 0, yaw_deg: 0, yaw_rate_dps: 0 };
  const s0 = computeMarineGuidance({ boat, target: largeTarget, nowMs: 0 }, INITIAL_GUIDANCE_STATE);
  const s1 = computeMarineGuidance({ boat, target: largeTarget, nowMs: 200 }, s0.nextState);
  assert.equal(s1.nextState.integralDegSec, 0);
  assert.equal(s1.pidTerms.i, 0);

  // Repeated +30 deg error clamps iTerm at maxIntegralDeg
  const mediumTarget = { x_m: 0.4 * Math.cos(Math.PI / 6), y_m: 0.4 * Math.sin(Math.PI / 6) };
  let state = INITIAL_GUIDANCE_STATE;
  let out = computeMarineGuidance({ boat, target: mediumTarget, nowMs: 0 }, state, {
    ki: 0.5,
    maxIntegralDeg: 8.0,
  });
  state = out.nextState;
  for (let t = 200; t <= 4000; t += 200) {
    out = computeMarineGuidance({ boat, target: mediumTarget, nowMs: t }, state, {
      ki: 0.5,
      maxIntegralDeg: 8.0,
    });
    state = out.nextState;
  }
  assert.ok(out.pidTerms.i <= 8.0 && out.pidTerms.i >= 7.9, `expected clamped I term near 8.0, got ${out.pidTerms.i}`);
});

test('PID integral resets on LOST_HOLD, WALL_ESCAPE, and ARRIVED', () => {
  const boat = { x_m: 0, y_m: 0, yaw_deg: 0, yaw_rate_dps: 0 };
  const target = { x_m: 0.4, y_m: 0.15 };
  let state = INITIAL_GUIDANCE_STATE;
  state = computeMarineGuidance({ boat, target, nowMs: 0 }, state).nextState;
  state = computeMarineGuidance({ boat, target, nowMs: 200 }, state).nextState;
  assert.ok(state.integralDegSec > 0);

  const lost = computeMarineGuidance({ boat: null, target: null, nowMs: 400 }, state);
  assert.equal(lost.nextState.integralDegSec, 0);
  assert.deepEqual(lost.pidTerms, { p: 0, i: 0, d: 0 });

  const escape = computeMarineGuidance(
    { boat: { x_m: 0.52, y_m: 0, yaw_deg: 0, yaw_rate_dps: 0 }, target: { x_m: 0.75, y_m: 0 }, nowMs: 400 },
    state,
  );
  assert.equal(escape.phase, 'WALL_ESCAPE');
  assert.equal(escape.nextState.integralDegSec, 0);
  assert.deepEqual(escape.pidTerms, { p: 0, i: 0, d: 0 });

  const arrived = computeMarineGuidance(
    { boat: { x_m: 0.1, y_m: 0.1, yaw_deg: 0 }, target: { x_m: 0.15, y_m: 0.12 }, nowMs: 400 },
    state,
  );
  assert.equal(arrived.phase, 'ARRIVED');
  assert.equal(arrived.nextState.integralDegSec, 0);
  assert.deepEqual(arrived.pidTerms, { p: 0, i: 0, d: 0 });
});
