export type GuidancePhase = 'IDLE' | 'ALIGN_TURN' | 'APPROACH' | 'WALL_ESCAPE' | 'LOST_HOLD' | 'ARRIVED';

export interface GuidanceConfig {
  stopDistM: number;
  slowDistM: number;
  turnThresholdDeg: number;
  kp: number;
  ki: number;
  kd: number;
  maxIntegralDeg: number;
  deadbandDeg: number;
  maxRudderDeg: number;
  minForwardPct: number;
  cruiseForwardPct: number;
  minReversePct: number;
  reverseSupported: boolean;
  pulseMode: boolean;
  pulsePeriodMs: number;
  tankRadiusM: number;
  wallWarnRadiusM: number;
  wallEscapeRadiusM: number;
  maxLossHoldMs: number;
}

export const DEFAULT_GUIDANCE_CONFIG: GuidanceConfig = {
  stopDistM: 0.15,
  slowDistM: 0.38,
  turnThresholdDeg: 35,
  kp: 0.85,
  ki: 0.12,
  kd: 0.14,
  maxIntegralDeg: 12.0,
  deadbandDeg: 4.0,
  maxRudderDeg: 35,
  minForwardPct: 70,
  cruiseForwardPct: 75,
  minReversePct: 70,
  reverseSupported: true,
  pulseMode: true,
  pulsePeriodMs: 480,
  tankRadiusM: 0.60,
  wallWarnRadiusM: 0.43,
  wallEscapeRadiusM: 0.50,
  maxLossHoldMs: 1500,
};

export interface GuidanceBoatPose {
  x_m: number;
  y_m: number;
  yaw_deg: number;
  yaw_rate_dps?: number | null;
}

export interface GuidanceInput {
  boat: GuidanceBoatPose | null;
  target: { x_m: number; y_m: number } | null;
  nowMs: number;
}

export interface GuidanceState {
  phase: GuidancePhase;
  lostSinceMs: number | null;
  prevYawDeg: number | null;
  prevYawMs: number | null;
  integralDegSec: number;
  wallEscapeUntilMs: number | null;
  lastRudderDeg: number;
}

export const INITIAL_GUIDANCE_STATE: GuidanceState = {
  phase: 'IDLE',
  lostSinceMs: null,
  prevYawDeg: null,
  prevYawMs: null,
  integralDegSec: 0,
  wallEscapeUntilMs: null,
  lastRudderDeg: 0,
};

export interface GuidanceOutput {
  throttlePct: number;
  rudderDeg: number;
  phase: GuidancePhase;
  distanceM: number | null;
  headingErrDeg: number | null;
  desiredYawDeg: number | null;
  dutyRatio: number;
  pidTerms: { p: number; i: number; d: number };
  shouldDisengage: boolean;
  reason: string;
  nextState: GuidanceState;
}

const RAD2DEG = 180 / Math.PI;
const DEG2RAD = Math.PI / 180;

function clamp(v: number, lo: number, hi: number): number {
  return Math.min(hi, Math.max(lo, v));
}

export function wrapAngleDeg(deg: number): number {
  const wrapped = ((deg + 180) % 360 + 360) % 360 - 180;
  return wrapped === -180 ? 180 : wrapped;
}

function estimateYawRateDps(boat: GuidanceBoatPose, prevState: GuidanceState, nowMs: number): number {
  if (typeof boat.yaw_rate_dps === 'number' && Number.isFinite(boat.yaw_rate_dps)) {
    return clamp(boat.yaw_rate_dps, -180, 180);
  }
  if (prevState.prevYawDeg !== null && prevState.prevYawMs !== null) {
    const dtSec = (nowMs - prevState.prevYawMs) / 1000;
    if (dtSec >= 0.015 && dtSec <= 0.6) {
      const delta = wrapAngleDeg(boat.yaw_deg - prevState.prevYawDeg);
      return clamp(delta / dtSec, -180, 180);
    }
  }
  return 0;
}

/**
 * Marine PID + Duty-Cycled Pulse-Thrust + Tank-Wall-Shield guidance law
 * tailored for a single-propeller + single-rudder boat inside a 120cm circular tank.
 */
export function computeMarineGuidance(
  input: GuidanceInput,
  prevState: GuidanceState,
  overrides: Partial<GuidanceConfig> = {},
): GuidanceOutput {
  const cfg: GuidanceConfig = { ...DEFAULT_GUIDANCE_CONFIG, ...overrides };
  const { boat, target, nowMs } = input;

  if (!boat || !target || !Number.isFinite(boat.x_m) || !Number.isFinite(boat.y_m) || !Number.isFinite(boat.yaw_deg)) {
    const lostSinceMs = prevState.lostSinceMs ?? nowMs;
    const lostElapsed = Math.max(0, nowMs - lostSinceMs);
    const shouldDisengage = lostElapsed >= cfg.maxLossHoldMs;
    return {
      throttlePct: 0,
      rudderDeg: 0,
      phase: 'LOST_HOLD',
      distanceM: null,
      headingErrDeg: null,
      desiredYawDeg: null,
      dutyRatio: 0,
      pidTerms: { p: 0, i: 0, d: 0 },
      shouldDisengage,
      reason: shouldDisengage ? '보트/목표 관측 유실(1.5초 초과)로 정지' : '관측 대기 중 (중립 유지)',
      nextState: {
        ...prevState,
        phase: 'LOST_HOLD',
        lostSinceMs,
        integralDegSec: 0,
        wallEscapeUntilMs: null,
        lastRudderDeg: 0,
      },
    };
  }

  const dx = target.x_m - boat.x_m;
  const dy = target.y_m - boat.y_m;
  const dist = Math.hypot(dx, dy);

  if (dist <= cfg.stopDistM) {
    return {
      throttlePct: 0,
      rudderDeg: 0,
      phase: 'ARRIVED',
      distanceM: dist,
      headingErrDeg: 0,
      desiredYawDeg: boat.yaw_deg,
      dutyRatio: 0,
      pidTerms: { p: 0, i: 0, d: 0 },
      shouldDisengage: true,
      reason: `목표 반경(${cfg.stopDistM.toFixed(2)}m) 이내 도착 — 정지`,
      nextState: {
        phase: 'ARRIVED',
        lostSinceMs: null,
        prevYawDeg: boat.yaw_deg,
        prevYawMs: nowMs,
        integralDegSec: 0,
        wallEscapeUntilMs: null,
        lastRudderDeg: 0,
      },
    };
  }

  const yawRateDps = estimateYawRateDps(boat, prevState, nowMs);
  const desiredRad = Math.atan2(dy, dx);
  const desiredYawDeg = desiredRad * RAD2DEG;
  const headingErrDeg = wrapAngleDeg(desiredYawDeg - boat.yaw_deg);

  const r = Math.hypot(boat.x_m, boat.y_m);
  const yawRad = boat.yaw_deg * DEG2RAD;
  const outwardDot =
    r > 1e-6 ? Math.cos(yawRad) * (boat.x_m / r) + Math.sin(yawRad) * (boat.y_m / r) : 0;

  const continuingEscape = prevState.wallEscapeUntilMs !== null && nowMs < prevState.wallEscapeUntilMs;
  const triggerEscape = r >= cfg.wallEscapeRadiusM && outwardDot > 0.35;

  if (cfg.reverseSupported && (continuingEscape || triggerEscape)) {
    const escapeUntil = continuingEscape ? prevState.wallEscapeUntilMs! : nowMs + 950;
    const inwardYawDeg = r > 1e-6 ? Math.atan2(-boat.y_m, -boat.x_m) * RAD2DEG : wrapAngleDeg(boat.yaw_deg + 180);
    const inwardErr = wrapAngleDeg(inwardYawDeg - boat.yaw_deg);
    const reverseRudder = inwardErr === 0 ? cfg.maxRudderDeg : -Math.sign(inwardErr) * cfg.maxRudderDeg;
    const minRev = Math.round(clamp(cfg.minReversePct, 1, 100));
    return {
      throttlePct: -minRev,
      rudderDeg: reverseRudder,
      phase: 'WALL_ESCAPE',
      distanceM: dist,
      headingErrDeg,
      desiredYawDeg,
      dutyRatio: 1,
      pidTerms: { p: 0, i: 0, d: 0 },
      shouldDisengage: false,
      reason: `수조 벽(r=${r.toFixed(2)}m) 안전 후진 탈출 중`,
      nextState: {
        phase: 'WALL_ESCAPE',
        lostSinceMs: null,
        prevYawDeg: boat.yaw_deg,
        prevYawMs: nowMs,
        integralDegSec: 0,
        wallEscapeUntilMs: escapeUntil,
        lastRudderDeg: reverseRudder,
      },
    };
  }

  let effectiveHeadingErr = headingErrDeg;
  let wallSteeringActive = false;
  if (r >= cfg.wallWarnRadiusM && outwardDot > 0.25 && r > 1e-6) {
    wallSteeringActive = true;
    const ux = boat.x_m / r;
    const uy = boat.y_m / r;
    const t1x = -uy;
    const t1y = ux;
    const d1 = t1x * Math.cos(desiredRad) + t1y * Math.sin(desiredRad);
    const h1 = t1x * Math.cos(yawRad) + t1y * Math.sin(yawRad);
    const score1 = Math.abs(d1) > 0.05 ? d1 : h1;
    const sign = score1 >= 0 ? 1 : -1;
    const safeX = sign * t1x - 0.65 * ux;
    const safeY = sign * t1y - 0.65 * uy;
    const safeLen = Math.hypot(safeX, safeY) || 1;
    const blend = clamp(
      (r - cfg.wallWarnRadiusM) / Math.max(0.02, cfg.wallEscapeRadiusM - cfg.wallWarnRadiusM),
      0.25,
      1,
    );
    const bx = Math.cos(desiredRad) * (1 - blend) + (safeX / safeLen) * blend;
    const by = Math.sin(desiredRad) * (1 - blend) + (safeY / safeLen) * blend;
    const blendedYawDeg = Math.atan2(by, bx) * RAD2DEG;
    effectiveHeadingErr = wrapAngleDeg(blendedYawDeg - boat.yaw_deg);
  }

  const rawDtSec = prevState.prevYawMs !== null ? (nowMs - prevState.prevYawMs) / 1000 : 0;
  const dtSec = rawDtSec >= 0.01 && rawDtSec <= 0.6 ? rawDtSec : 0;

  // Conditional integration (anti-windup): accumulate only within ±45°, decay inside deadband.
  let nextIntegral = prevState.integralDegSec;
  if (cfg.ki <= 0 || cfg.maxIntegralDeg <= 0) {
    nextIntegral = 0;
  } else if (Math.abs(effectiveHeadingErr) <= cfg.deadbandDeg) {
    nextIntegral = prevState.integralDegSec * 0.92;
  } else if (Math.abs(effectiveHeadingErr) <= 45) {
    const maxInt = cfg.maxIntegralDeg / cfg.ki;
    nextIntegral = clamp(prevState.integralDegSec + effectiveHeadingErr * dtSec, -maxInt, maxInt);
  }

  const inDeadband = Math.abs(effectiveHeadingErr) <= cfg.deadbandDeg;
  const pTerm = inDeadband ? 0 : cfg.kp * effectiveHeadingErr;
  const iTerm = cfg.ki > 0 ? clamp(cfg.ki * nextIntegral, -cfg.maxIntegralDeg, cfg.maxIntegralDeg) : 0;
  const dTerm = -cfg.kd * yawRateDps;
  const rawRudder = pTerm + iTerm + dTerm;
  const rudderDeg =
    inDeadband && Math.abs(iTerm) < 0.5 && Math.abs(dTerm) < 0.5
      ? 0
      : Math.round(clamp(rawRudder, -cfg.maxRudderDeg, cfg.maxRudderDeg));

  const phase: GuidancePhase = Math.abs(effectiveHeadingErr) > cfg.turnThresholdDeg ? 'ALIGN_TURN' : 'APPROACH';

  let dutyRatio: number;
  if (phase === 'ALIGN_TURN') {
    dutyRatio = 0.5;
  } else if (dist >= cfg.slowDistM) {
    dutyRatio = 1.0;
  } else {
    const span = Math.max(0.02, cfg.slowDistM - cfg.stopDistM);
    const frac = clamp((dist - cfg.stopDistM) / span, 0, 1);
    dutyRatio = 0.42 + frac * 0.48;
  }

  const minFwd = Math.round(clamp(cfg.minForwardPct, 1, 100));
  const cruiseFwd = Math.round(clamp(cfg.cruiseForwardPct, minFwd, 100));
  let throttlePct: number;
  if (!cfg.pulseMode || dutyRatio >= 0.95) {
    throttlePct = phase === 'ALIGN_TURN' ? minFwd : cruiseFwd;
  } else {
    const period = Math.max(120, cfg.pulsePeriodMs);
    const phaseInCycle = (((nowMs % period) + period) % period) / period;
    throttlePct = phaseInCycle < dutyRatio ? minFwd : 0;
  }

  const reason = wallSteeringActive
    ? `수조 경계 내측 조향 유도 (r=${r.toFixed(2)}m)`
    : phase === 'ALIGN_TURN'
      ? `선수 정렬 펄스 선회 (오차 ${effectiveHeadingErr.toFixed(0)}°)`
      : `목표 접근 중 (${dist.toFixed(2)}m · 듀티 ${Math.round(dutyRatio * 100)}%)`;

  return {
    throttlePct,
    rudderDeg,
    phase,
    distanceM: dist,
    headingErrDeg,
    desiredYawDeg,
    dutyRatio,
    pidTerms: {
      p: Number(pTerm.toFixed(1)),
      i: Number(iTerm.toFixed(1)),
      d: Number(dTerm.toFixed(1)),
    },
    shouldDisengage: false,
    reason,
    nextState: {
      phase,
      lostSinceMs: null,
      prevYawDeg: boat.yaw_deg,
      prevYawMs: nowMs,
      integralDegSec: nextIntegral,
      wallEscapeUntilMs: null,
      lastRudderDeg: rudderDeg,
    },
  };
}
