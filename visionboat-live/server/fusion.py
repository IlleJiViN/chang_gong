"""Fuse camera pose with a boat-aligned gyro Z on the Pi's monotonic clock.

XY uses only camera observations and a short, camera-derived velocity estimate.
Yaw uses a time-aligned gyro integral corrected by each accepted camera heading.
There is no accelerometer integration and no IMU-only initial position.
"""
from bisect import bisect_left
from collections import deque
from dataclasses import dataclass
import math
import threading


def _finite(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def _wrap(angle):
    return (angle + 180) % 360 - 180


def _point(value, *, heading=False):
    if value is None:
        return None
    keys = ('x_m', 'y_m', 'yaw_deg') if heading else ('x_m', 'y_m')
    if not isinstance(value, dict) or any(not _finite(value.get(key)) for key in keys):
        raise ValueError('camera coordinates must be finite')
    result = {key: float(value[key]) for key in keys}
    if abs(result['x_m']) > 1000 or abs(result['y_m']) > 1000:
        raise ValueError('camera coordinates exceed the API range')
    if heading:
        result['yaw_deg'] = _wrap(result['yaw_deg'])
    return result


@dataclass(frozen=True)
class _Pose:
    t_ms: float
    camera_x_m: float
    camera_y_m: float
    x_m: float
    y_m: float
    yaw_deg: float
    velocity: tuple[float, float] | None
    camera_yaw_deg: float
    camera_yaw_rate_dps: float | None
    gyro_corrected: bool


class PoseFusion:
    """Bounded fusion of calibrated metric poses and IMU (gyro Z + XY accel).

    Callers convert the camera capture/receive times and IMU sample times to
    Pi monotonic milliseconds before ingestion. The gyro must be mounted so Z
    is vertical to the boat; gyro_z_sign sets positive yaw to CCW in world XY.
    When imu_fallback_ms == 0 (default), camera loss clears the position immediately.
    When imu_fallback_ms > 0, missing/expired boat AprilTag poses smoothly fall
    back to IMU dead-reckoning for up to imu_fallback_ms.
    """

    max_pose_age_ms = 250
    max_target_age_ms = 1000
    max_imu_age_ms = 200
    imu_edge_ms = 120
    imu_gap_ms = 240
    prediction_label_after_ms = 100
    max_speed_mps = 1.5
    position_gain = 0.82
    heading_gain = 0.55
    fallback_max_imu_age_ms = 500
    fallback_vel_damping_hz = 1.6
    fallback_accel_deadband_mps2 = 0.15
    fallback_max_accel_mps2 = 2.5
    fallback_bound_radius_m = 0.65

    def __init__(self, gyro_z_sign=1, imu_fallback_ms=0):
        if not _finite(gyro_z_sign) or gyro_z_sign not in (-1, 1):
            raise ValueError('gyro_z_sign must be +1 or -1')
        if not _finite(imu_fallback_ms) or imu_fallback_ms < 0:
            raise ValueError('imu_fallback_ms must be non-negative')
        self._gyro_z_sign = gyro_z_sign
        self._imu_fallback_ms = float(imu_fallback_ms)
        self._lock = threading.RLock()
        self.reset()

    def reset(self):
        with self._lock:
            self._imu = deque(maxlen=128)
            self._imu_accel = deque(maxlen=128)
            self._last_capture_ms = None
            self._last_receive_ms = None
            self._raw_pose = None
            self._target = None
            self._pose = None
            self._fallback = None
            self._pos_error = None
            self._yaw_error = None

    def observe_imu(self, gyro_z_dps, sample_ms, accel_xy_mps2=None):
        if not _finite(sample_ms) or sample_ms < 0 or not _finite(gyro_z_dps) or abs(gyro_z_dps) > 720:
            return False
        accel = None
        if accel_xy_mps2 is not None:
            if (not isinstance(accel_xy_mps2, (tuple, list)) or len(accel_xy_mps2) != 2
                    or not all(_finite(v) for v in accel_xy_mps2)):
                return False
            accel = (float(accel_xy_mps2[0]), float(accel_xy_mps2[1]))
        with self._lock:
            if self._imu and sample_ms <= self._imu[-1][0]:
                return False
            signed_rate = self._gyro_z_sign * float(gyro_z_dps)
            self._imu.append((sample_ms, signed_rate))
            self._imu_accel.append((sample_ms, accel))
            if self._imu_fallback_ms > 0 and self._fallback is not None:
                self._advance_fallback_sample(sample_ms, signed_rate, accel)
        return True

    def _step_fallback(self, state, dt_ms, rate_dps, accel_xy):
        t_ms, x_m, y_m, yaw_deg, vx, vy, anchor_t_ms, _prev_rate = state
        if dt_ms <= 0 or dt_ms > self.fallback_max_imu_age_ms:
            return (t_ms + dt_ms, x_m, y_m, yaw_deg, vx, vy, anchor_t_ms, rate_dps)
        dt = dt_ms / 1000.0
        yaw_mid_deg = _wrap(yaw_deg + 0.5 * (_prev_rate + rate_dps) * dt * 0.5)
        next_yaw = _wrap(yaw_deg + 0.5 * (_prev_rate + rate_dps) * dt)
        ax_w, ay_w = 0.0, 0.0
        if accel_xy is not None:
            ax_b, ay_b = accel_xy
            if abs(ax_b) < self.fallback_accel_deadband_mps2:
                ax_b = 0.0
            if abs(ay_b) < self.fallback_accel_deadband_mps2:
                ay_b = 0.0
            ax_b = max(-self.fallback_max_accel_mps2, min(self.fallback_max_accel_mps2, ax_b))
            ay_b = max(-self.fallback_max_accel_mps2, min(self.fallback_max_accel_mps2, ay_b))
            rad = math.radians(yaw_mid_deg)
            cos_y, sin_y = math.cos(rad), math.sin(rad)
            ax_w = ax_b * cos_y - ay_b * sin_y
            ay_w = ax_b * sin_y + ay_b * cos_y
        decay = math.exp(-self.fallback_vel_damping_hz * dt)
        vx_next = vx * decay + ax_w * dt
        vy_next = vy * decay + ay_w * dt
        speed = math.hypot(vx_next, vy_next)
        if speed > self.max_speed_mps:
            scale = self.max_speed_mps / speed
            vx_next *= scale
            vy_next *= scale
        x_next = x_m + 0.5 * (vx + vx_next) * dt
        y_next = y_m + 0.5 * (vy + vy_next) * dt
        r = math.hypot(x_next, y_next)
        if r > self.fallback_bound_radius_m:
            s = self.fallback_bound_radius_m / r
            x_next *= s
            y_next *= s
        return (t_ms + dt_ms, x_next, y_next, next_yaw, vx_next, vy_next, anchor_t_ms, rate_dps)

    def _advance_fallback_sample(self, sample_ms, rate_dps, accel_xy):
        fb = self._fallback
        if fb is None or sample_ms <= fb[0]:
            return
        if sample_ms - fb[6] > self._imu_fallback_ms:
            return
        self._fallback = self._step_fallback(fb, sample_ms - fb[0], rate_dps, accel_xy)

    def _gyro_rate_at(self, t_ms, samples, times):
        index = bisect_left(times, t_ms)
        if index < len(times) and times[index] == t_ms:
            return samples[index][1]
        if index == 0:
            return samples[0][1] if times[0] - t_ms <= self.imu_edge_ms else None
        if index == len(times):
            return samples[-1][1] if t_ms - times[-1] <= self.imu_edge_ms else None
        left_t, left_rate = samples[index - 1]
        right_t, right_rate = samples[index]
        if right_t - left_t > self.imu_gap_ms:
            return None
        fraction = (t_ms - left_t) / (right_t - left_t)
        return left_rate + fraction * (right_rate - left_rate)

    def _gyro_integral(self, start_ms, end_ms, samples=None):
        samples = tuple(self._imu) if samples is None else samples
        if not samples or not 0 <= end_ms - start_ms <= self.max_pose_age_ms:
            return None
        times = tuple(t for t, _rate in samples)
        start_rate = self._gyro_rate_at(start_ms, samples, times)
        end_rate = self._gyro_rate_at(end_ms, samples, times)
        if start_rate is None or end_rate is None:
            return None
        inside = ((t, rate) for t, rate in samples if start_ms < t < end_ms)
        points = [(start_ms, start_rate), *inside, (end_ms, end_rate)]
        if any(right[0] - left[0] > self.imu_gap_ms for left, right in zip(points, points[1:])):
            return None
        return sum((right[0] - left[0]) * (left[1] + right[1]) / 2000
                   for left, right in zip(points, points[1:]))

    def observe_vision(self, boat, target, capture_ms, received_ms):
        if (not _finite(capture_ms) or not _finite(received_ms)
                or not 0 <= capture_ms <= received_ms):
            return False
        try:
            boat = _point(boat, heading=True)
            target = _point(target)
        except ValueError:
            return False
        with self._lock:
            if self._last_capture_ms is not None and (
                capture_ms <= self._last_capture_ms or received_ms < self._last_receive_ms
            ):
                return False
            self._last_capture_ms = capture_ms
            self._last_receive_ms = received_ms
            self._raw_pose = boat
            self._target = target
            if boat is None or received_ms - capture_ms >= self.max_pose_age_ms:
                self._pose = None
                self._pos_error = self._yaw_error = None
                return True
            self._update_pose(boat, capture_ms, received_ms)
        return True

    def _update_pose(self, boat, capture_ms, received_ms):
        raw_x, raw_y, raw_yaw = boat['x_m'], boat['y_m'], boat['yaw_deg']
        previous = self._pose
        if previous is None or capture_ms - previous.t_ms >= self.max_pose_age_ms:
            self._pose = _Pose(capture_ms, raw_x, raw_y, raw_x, raw_y, raw_yaw,
                               None, raw_yaw, None, False)
            self._fallback = (capture_ms, raw_x, raw_y, raw_yaw, 0.0, 0.0, capture_ms, 0.0)
            self._pos_error = self._yaw_error = None
            return

        elapsed_s = (capture_ms - previous.t_ms) / 1000
        vx, vy = previous.velocity or (0, 0)
        x_pred = previous.x_m + vx * elapsed_s
        y_pred = previous.y_m + vy * elapsed_s
        dx, dy = raw_x - x_pred, raw_y - y_pred
        self._pos_error = math.hypot(dx, dy)
        rotation = self._gyro_integral(previous.t_ms, capture_ms,
                                       [(t, rate) for t, rate in self._imu if t <= received_ms])
        yaw_pred = None if rotation is None else _wrap(previous.yaw_deg + rotation)
        self._yaw_error = None if yaw_pred is None else _wrap(raw_yaw - yaw_pred)
        # One implausible measurement cannot jump the estimate. If the camera
        # keeps disagreeing, the old estimate expires and the next fix anchors.
        if (self._pos_error > max(0.20, self.max_speed_mps * elapsed_s)
                or (self._yaw_error is not None and abs(self._yaw_error) > 55)):
            return

        velocity = previous.velocity
        yaw_rate = previous.camera_yaw_rate_dps
        if elapsed_s >= 0.04:
            measured = ((raw_x - previous.camera_x_m) / elapsed_s,
                        (raw_y - previous.camera_y_m) / elapsed_s)
            if math.hypot(*measured) <= self.max_speed_mps:
                velocity = measured if velocity is None else tuple(
                    0.65 * new + 0.35 * old for old, new in zip(velocity, measured))
            else:
                velocity = None
            yaw_rate = _wrap(raw_yaw - previous.camera_yaw_deg) / elapsed_s
            if abs(yaw_rate) > 720:
                yaw_rate = None
        yaw = raw_yaw if yaw_pred is None else _wrap(yaw_pred + self.heading_gain * self._yaw_error)
        self._pose = _Pose(capture_ms, raw_x, raw_y, x_pred + self.position_gain * dx,
                           y_pred + self.position_gain * dy, yaw, velocity, raw_yaw,
                           yaw_rate, yaw_pred is not None)
        vx_f, vy_f = self._pose.velocity or (0.0, 0.0)
        rate_f = self._pose.camera_yaw_rate_dps or 0.0
        self._fallback = (capture_ms, self._pose.x_m, self._pose.y_m, self._pose.yaw_deg,
                          vx_f, vy_f, capture_ms, rate_f)

    def snapshot(self, now_ms):
        """Read pose and ages without advancing filters or creating a sample."""
        with self._lock:
            return self._snapshot(now_ms)

    def _snapshot(self, now_ms):
        fix = self._pose
        last_frame = self._last_capture_ms
        frame_age = None if last_frame is None or last_frame > now_ms else now_ms - last_frame
        vision_age = frame_age if fix is None or fix.t_ms > now_ms else now_ms - fix.t_ms
        valid_target = frame_age is not None and frame_age < self.max_target_age_ms
        valid_raw = frame_age is not None and frame_age < self.max_pose_age_ms
        imu_samples = [(t, rate) for t, rate in self._imu if t <= now_ms]
        imu_age = None if not imu_samples else now_ms - imu_samples[-1][0]
        skew = None if last_frame is None or not imu_samples else min(
            abs(last_frame - t) for t, _rate in imu_samples)
        source = 'waiting' if last_frame is None else 'stale'
        pose = None
        if fix is not None and vision_age is not None and vision_age < self.max_pose_age_ms:
            x, y, yaw = fix.x_m, fix.y_m, fix.yaw_deg
            rate = fix.camera_yaw_rate_dps
            source = 'fused' if fix.gyro_corrected else 'camera'
            if imu_age is not None and imu_age <= self.max_imu_age_ms:
                rotation = self._gyro_integral(fix.t_ms, now_ms, imu_samples)
                if rotation is not None:
                    rate = imu_samples[-1][1]
                    yaw = _wrap(yaw + rotation)
                    if fix.velocity is not None:
                        x += fix.velocity[0] * vision_age / 1000
                        y += fix.velocity[1] * vision_age / 1000
                    source = 'predicted' if vision_age > self.prediction_label_after_ms else 'fused'
            pose = {'x_m': x, 'y_m': y, 'yaw_deg': yaw,
                    'speed_mps': None if fix.velocity is None else math.hypot(*fix.velocity),
                    'yaw_rate_dps': rate}
        elif (self._imu_fallback_ms > 0 and self._fallback is not None
                and imu_age is not None and imu_age <= self.fallback_max_imu_age_ms):
            fb = self._fallback
            if 0 <= now_ms - fb[6] <= self._imu_fallback_ms:
                dt_tail = now_ms - fb[0]
                if 0 <= dt_tail <= self.fallback_max_imu_age_ms:
                    fb = self._step_fallback(fb, dt_tail, fb[7], None)
                source = 'imu_fallback'
                pose = {
                    'x_m': fb[1],
                    'y_m': fb[2],
                    'yaw_deg': fb[3],
                    'speed_mps': math.hypot(fb[4], fb[5]),
                    'yaw_rate_dps': fb[7],
                }
        return {'source': source, 'pose': pose,
                'raw_pose': self._raw_pose.copy() if valid_raw and self._raw_pose is not None else None,
                'target': self._target.copy() if valid_target and self._target is not None else None,
                'vision_age_ms': vision_age, 'imu_age_ms': imu_age, 'skew_ms': skew,
                'position_residual_m': self._pos_error if valid_raw else None,
                'yaw_residual_deg': self._yaw_error if valid_raw else None}
