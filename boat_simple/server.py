#!/usr/bin/env python3
"""Minimal standalone camera + AprilTag ID 0 + YOLO victim + rule-based boat server."""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

import cv2
import numpy as np

BASE_DIR = Path(__file__).resolve().parent
VISION_DIR = BASE_DIR.parent / "visionboat-live" / "vision"
DEFAULT_ENV = BASE_DIR.parent / "visionboat-live" / ".env"
if str(VISION_DIR) not in sys.path:
    sys.path.insert(0, str(VISION_DIR))


def load_env_defaults() -> None:
    if not DEFAULT_ENV.is_file():
        return
    for raw in DEFAULT_ENV.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


class SimpleBoatClient:
    """Minimal HTTP v0.3 client for ESP32 boat (/v1/arm, /v1/control, /v1/stop)."""

    def __init__(self, url: str, key: str, timeout: float = 0.35) -> None:
        self.url = url.rstrip("/")
        self.key = key
        self.timeout = timeout
        self._opener = build_opener(ProxyHandler({}))
        self._lock = threading.Lock()
        self.session_id: str | None = None
        self.seq = 0
        self.ok = False
        self.msg = "미연결 (로컬 테스트 모드)"

    def _call(self, method: str, path: str, payload: dict | None) -> tuple[int, dict]:
        if not self.url or not self.key:
            raise RuntimeError("BOAT_API_URL/KEY 없음")
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = Request(f"{self.url}{path}", data=body, method=method)
        req.add_header("Authorization", f"Bearer {self.key}")
        if body is not None:
            req.add_header("Content-Type", "application/json")
        with self._opener.open(req, timeout=self.timeout) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw.decode("utf-8")) if raw else {})

    def arm(self) -> bool:
        with self._lock:
            try:
                _, data = self._call("POST", "/v1/arm", {})
                self.session_id = data.get("session_id")
                self.seq = 0
                self.ok = bool(self.session_id)
                self.msg = "연결됨 (ARMED)" if self.ok else "ARM 실패"
                return self.ok
            except (HTTPError, URLError, OSError, TimeoutError, ValueError, RuntimeError) as exc:
                self.session_id = None
                self.ok = False
                self.msg = f"ESP32 미연결 ({exc})"
                return False

    def control(self, steering: float, throttle_pct: int) -> bool:
        with self._lock:
            if not self.session_id:
                try:
                    _, data = self._call("POST", "/v1/arm", {})
                    self.session_id = data.get("session_id")
                    self.seq = 0
                except (HTTPError, URLError, OSError, TimeoutError, ValueError, RuntimeError) as exc:
                    self.ok = False
                    self.msg = f"ESP32 미연결 ({exc})"
                    return False
            self.seq += 1
            payload = {
                "session_id": self.session_id,
                "seq": self.seq,
                "steering": float(max(-1.0, min(1.0, steering))),
                "throttle_pct": int(throttle_pct),
            }
            try:
                self._call("POST", "/v1/control", payload)
                self.ok = True
                self.msg = f"연결됨 (steer={payload['steering']:+.1f}, thr={payload['throttle_pct']})"
                return True
            except (HTTPError, URLError, OSError, TimeoutError, ValueError, RuntimeError) as exc:
                self.session_id = None
                self.ok = False
                self.msg = f"제어 실패 ({exc})"
                return False

    def stop(self) -> None:
        with self._lock:
            self.session_id = None
            try:
                self._call("POST", "/v1/stop", {})
                self.ok = True
                self.msg = "정지됨 (STOP)"
            except (HTTPError, URLError, OSError, TimeoutError, ValueError, RuntimeError):
                self.ok = False
                self.msg = "정지 (ESP32 오프라인)"


def detect_boat_tag0(detector: cv2.aruco.ArucoDetector, gray: np.ndarray) -> tuple[tuple[float, float] | None, tuple[float, float] | None, np.ndarray | None]:
    """Detect ONLY AprilTag ID 0 (ignoring cardinal IDs 1, 2, 3, 4 and everything else)."""
    corners, ids, _ = detector.detectMarkers(gray)
    if ids is None:
        return None, None, None
    for marker_id, pts in zip(ids.flatten(), corners):
        if int(marker_id) != 0:
            continue
        quad = pts.reshape(4, 2).astype(np.float64)
        cx, cy = float(quad[:, 0].mean()), float(quad[:, 1].mean())
        # [TL, TR, BR, BL] -> printed right (+X) is boat forward heading
        fx_raw = 0.5 * ((quad[1, 0] - quad[0, 0]) + (quad[2, 0] - quad[3, 0]))
        fy_raw = 0.5 * ((quad[1, 1] - quad[0, 1]) + (quad[2, 1] - quad[3, 1]))
        mag = math.hypot(fx_raw, fy_raw)
        if mag < 1e-6:
            return None, None, None
        return (cx, cy), (fx_raw / mag, fy_raw / mag), quad
    return None, None, None


def detect_pink_fallback(frame: np.ndarray, boat_quad: np.ndarray | None) -> tuple[tuple[float, float] | None, tuple[int, int, int, int] | None]:
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask1 = cv2.inRange(hsv, np.array([145, 70, 60]), np.array([179, 255, 255]))
    mask2 = cv2.inRange(hsv, np.array([0, 90, 80]), np.array([8, 255, 255]))
    mask = cv2.bitwise_or(mask1, mask2)
    mask = cv2.medianBlur(mask, 5)
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best = None
    best_area = 120.0
    for c in cnts:
        area = cv2.contourArea(c)
        if area <= best_area:
            continue
        x, y, w, h = cv2.boundingRect(c)
        cx, cy = x + w / 2.0, y + h / 2.0
        if boat_quad is not None and cv2.pointPolygonTest(boat_quad.astype(np.float32), (float(cx), float(cy)), False) >= 0:
            continue
        best_area = area
        best = ((cx, cy), (x, y, x + w, y + h))
    return best if best is not None else (None, None)


def decide_action(
    boat: tuple[float, float] | None,
    boat_vec: tuple[float, float] | None,
    target: tuple[float, float] | None,
    *,
    arrive_px: float = 95.0,
    deadband_deg: float = 15.0,
    throttle_pct: int = 70,
) -> tuple[str, float, int, float | None, float | None, tuple[float, float] | None]:
    """Rule-based steering in image coordinates (+X right, +Y down; steering +1=left, -1=right)."""
    if boat is None or target is None:
        return "정지", 0.0, 0, None, None, None
    dx = float(target[0] - boat[0])
    dy = float(target[1] - boat[1])
    dist = math.hypot(dx, dy)
    if dist <= float(arrive_px):
        return "성공", 0.0, 0, round(dist, 1), 0.0, (round(dx, 1), round(dy, 1))
    if boat_vec is None or math.hypot(boat_vec[0], boat_vec[1]) < 1e-6:
        return "정지", 0.0, 0, round(dist, 1), None, (round(dx, 1), round(dy, 1))
    fx, fy = boat_vec
    cross = fx * dy - fy * dx
    dot = fx * dx + fy * dy
    angle_deg = math.degrees(math.atan2(cross, dot))
    if angle_deg < -float(deadband_deg):
        return "왼쪽으로 가기", 1.0, int(throttle_pct), round(dist, 1), round(angle_deg, 1), (round(dx, 1), round(dy, 1))
    if angle_deg > float(deadband_deg):
        return "오른쪽으로 가기", -1.0, int(throttle_pct), round(dist, 1), round(angle_deg, 1), (round(dx, 1), round(dy, 1))
    return "직진하기", 0.0, int(throttle_pct), round(dist, 1), round(angle_deg, 1), (round(dx, 1), round(dy, 1))


def compute_manual_command(steering: float, throttle_pct: int) -> tuple[str, float, int]:
    """Clamp manual steering/throttle to ESP32 contract and return Korean action label."""
    steer = max(-1.0, min(1.0, float(steering)))
    raw_thr = int(throttle_pct)
    if raw_thr > 0:
        thr = max(70, min(100, raw_thr))
    elif raw_thr < 0:
        thr = -max(70, min(100, abs(raw_thr)))
    else:
        thr = 0

    if thr > 0:
        if steer > 0.2:
            label = "수동: 전진+좌"
        elif steer < -0.2:
            label = "수동: 전진+우"
        else:
            label = "수동: 전진"
    elif thr < 0:
        if steer > 0.2:
            label = "수동: 후진+좌"
        elif steer < -0.2:
            label = "수동: 후진+우"
        else:
            label = "수동: 후진"
    else:
        if steer > 0.2:
            label = "수동: 좌회전"
        elif steer < -0.2:
            label = "수동: 우회전"
        else:
            label = "정지"
    return label, steer, thr


def rotate_frame(frame: np.ndarray, rotate_deg: int) -> np.ndarray:
    if rotate_deg == 90:
        return cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
    if rotate_deg == 180:
        return cv2.rotate(frame, cv2.ROTATE_180)
    if rotate_deg == 270:
        return cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return frame


def safe_read_frame(cap: cv2.VideoCapture) -> tuple[bool, np.ndarray | None]:
    try:
        ok, frame = cap.read()
        if not ok or frame is None or frame.size == 0:
            return False, None
        return True, frame
    except cv2.error:
        return False, None


class SimpleServerState:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.boat = SimpleBoatClient(
            os.environ.get("BOAT_API_URL", ""),
            os.environ.get("BOAT_API_KEY", ""),
        )
        self.running = False
        self.manual_active = False
        self.manual_steer = 0.0
        self.manual_thr = 0
        self.manual_action = "정지"
        self.manual_last_t = 0.0
        self.state = "구조 X"
        self.latest_jpeg: bytes | None = None
        self.status: dict[str, object] = {
            "state": "구조 X",
            "running": False,
            "manual": False,
            "alert": False,
            "action": "정지",
            "boat": None,
            "target": None,
            "boat_vec": None,
            "target_vec": None,
            "dist_px": None,
            "angle_deg": None,
            "esp32_ok": False,
            "esp32_msg": self.boat.msg,
        }

        self.yolo = None
        if not args.pink:
            try:
                from detect_yolo import YoloDetector

                self.yolo = YoloDetector(confidence=float(args.conf))
                print(f"[boat_simple] YOLO NCNN 로드 완료 (conf={args.conf})")
            except Exception as exc:
                print(f"[boat_simple] YOLO 사용 불가, 핑크 HSV 폴백 사용: {exc}")

    def start_boat(self) -> dict[str, object]:
        self.boat.arm()
        with self.lock:
            self.running = True
            self.manual_active = False
            self.manual_steer = 0.0
            self.manual_thr = 0
            self.manual_action = "정지"
            self.state = "구조 O"
            self.status["running"] = True
            self.status["manual"] = False
            self.status["state"] = "구조 O"
            self.status["esp32_ok"] = self.boat.ok
            self.status["esp32_msg"] = self.boat.msg
            return dict(self.status)

    def stop_boat(self) -> dict[str, object]:
        self.boat.stop()
        with self.lock:
            self.running = False
            self.manual_active = False
            self.manual_steer = 0.0
            self.manual_thr = 0
            self.manual_action = "정지"
            self.state = "구조 X"
            self.status["running"] = False
            self.status["manual"] = False
            self.status["state"] = "구조 X"
            self.status["action"] = "정지"
            self.status["esp32_ok"] = self.boat.ok
            self.status["esp32_msg"] = self.boat.msg
            return dict(self.status)

    def manual_control(self, steering: float, throttle_pct: int, active: bool) -> dict[str, object]:
        if active:
            label, steer_f, thr_i = compute_manual_command(steering, throttle_pct)
            with self.lock:
                self.running = False
                self.manual_active = True
                self.manual_steer = steer_f
                self.manual_thr = thr_i
                self.manual_action = label
                self.manual_last_t = time.monotonic()
                self.state = "수동 조작"
            self.boat.control(steer_f, thr_i)
            with self.lock:
                self.status["state"] = self.state
                self.status["running"] = self.running
                self.status["manual"] = self.manual_active
                self.status["action"] = self.manual_action if self.manual_active else "정지"
                self.status["esp32_ok"] = self.boat.ok
                self.status["esp32_msg"] = self.boat.msg
                return dict(self.status)

        with self.lock:
            self.manual_active = False
            self.manual_steer = 0.0
            self.manual_thr = 0
            self.manual_action = "정지"
            if self.state == "수동 조작":
                self.state = "구조 X"
        self.boat.control(0.0, 0)
        with self.lock:
            self.status["state"] = self.state
            self.status["running"] = self.running
            self.status["manual"] = self.manual_active
            self.status["action"] = "정지"
            self.status["esp32_ok"] = self.boat.ok
            self.status["esp32_msg"] = self.boat.msg
            return dict(self.status)

    def vision_loop(self) -> None:
        dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_25h9)
        params = cv2.aruco.DetectorParameters()
        params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
        detector = cv2.aruco.ArucoDetector(dictionary, params)

        cap = cv2.VideoCapture(int(self.args.camera), cv2.CAP_V4L2)
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, 30)
        if not cap.isOpened():
            cap = cv2.VideoCapture(int(self.args.camera))

        last_ctrl_t = 0.0
        cached_target: tuple[float, float] | None = None
        cached_box: tuple[int, int, int, int] | None = None
        frame_idx = 0

        try:
            while not self.stop_event.is_set():
                ok, raw = safe_read_frame(cap)
                if not ok or raw is None:
                    time.sleep(0.03)
                    continue
                frame = rotate_frame(raw, int(self.args.rotate))
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                boat_xy, boat_vec, boat_quad = detect_boat_tag0(detector, gray)

                if self.yolo is not None:
                    if frame_idx % 2 == 0:
                        det = self.yolo.predict(frame)
                        if det is not None:
                            x1, y1, x2, y2 = det.box
                            cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
                            inside_boat = (
                                boat_quad is not None
                                and cv2.pointPolygonTest(boat_quad.astype(np.float32), (float(cx), float(cy)), False) >= 0
                            )
                            if not inside_boat:
                                cached_target = (cx, cy)
                                cached_box = (x1, y1, x2, y2)
                            else:
                                cached_target, cached_box = None, None
                        else:
                            cached_target, cached_box = None, None
                    target_xy, target_box = cached_target, cached_box
                else:
                    target_xy, target_box = detect_pink_fallback(frame, boat_quad)

                frame_idx += 1
                action, steer, thr, dist_px, angle_deg, target_vec = decide_action(
                    boat_xy,
                    boat_vec,
                    target_xy,
                    arrive_px=float(self.args.arrive_px),
                    deadband_deg=float(self.args.angle_deadband),
                    throttle_pct=int(self.args.throttle),
                )
                alert = bool(boat_xy is not None and target_xy is not None)

                with self.lock:
                    is_running = self.running
                    is_manual = self.manual_active
                    m_steer = self.manual_steer
                    m_thr = self.manual_thr
                    m_last_t = self.manual_last_t

                now = time.monotonic()
                if is_manual:
                    if (now - m_last_t) > 0.45:
                        self.boat.stop()
                        with self.lock:
                            self.manual_active = False
                            self.manual_steer = 0.0
                            self.manual_thr = 0
                            self.manual_action = "정지"
                            if self.state == "수동 조작":
                                self.state = "구조 X"
                    elif (now - last_ctrl_t) >= 0.14:
                        last_ctrl_t = now
                        self.boat.control(m_steer, m_thr)
                elif is_running and (now - last_ctrl_t) >= 0.14:
                    last_ctrl_t = now
                    if action == "성공":
                        self.boat.stop()
                        with self.lock:
                            self.running = False
                            self.state = "구조 성공"
                    else:
                        self.boat.control(steer, thr)

                # Rough OpenCV overlay
                vis = frame.copy()
                if boat_quad is not None and boat_xy is not None and boat_vec is not None:
                    pts_i = boat_quad.astype(np.int32).reshape((-1, 1, 2))
                    cv2.polylines(vis, [pts_i], True, (0, 220, 0), 2)
                    tip = (int(round(boat_xy[0] + boat_vec[0] * 45)), int(round(boat_xy[1] + boat_vec[1] * 45)))
                    cv2.arrowedLine(vis, (int(round(boat_xy[0])), int(round(boat_xy[1]))), tip, (0, 255, 0), 2)
                    cv2.putText(vis, "BOAT(0)", (int(round(boat_xy[0])) + 8, int(round(boat_xy[1])) - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
                if target_box is not None and target_xy is not None:
                    cv2.rectangle(vis, (target_box[0], target_box[1]), (target_box[2], target_box[3]), (0, 0, 255), 2)
                    cv2.putText(vis, "VICTIM", (target_box[0], max(15, target_box[1] - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)
                if boat_xy is not None and target_xy is not None:
                    cv2.line(vis, (int(round(boat_xy[0])), int(round(boat_xy[1]))), (int(round(target_xy[0])), int(round(target_xy[1]))), (0, 255, 255), 2)
                if alert:
                    cv2.putText(vis, "ALERT", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
                if dist_px is not None:
                    cv2.putText(vis, f"dist={dist_px}px", (12, 54), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)

                ok_jpg, buf = cv2.imencode(".jpg", vis, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                with self.lock:
                    if ok_jpg:
                        self.latest_jpeg = buf.tobytes()
                    cur_state = self.state
                    cur_running = self.running
                    cur_manual = self.manual_active
                    cur_manual_action = self.manual_action
                    self.status = {
                        "state": cur_state,
                        "running": cur_running,
                        "manual": cur_manual,
                        "alert": alert,
                        "action": (
                            cur_manual_action
                            if cur_manual
                            else ("성공" if cur_state == "구조 성공" else (action if cur_running else "정지"))
                        ),
                        "boat": [round(boat_xy[0], 1), round(boat_xy[1], 1)] if boat_xy is not None else None,
                        "target": [round(target_xy[0], 1), round(target_xy[1], 1)] if target_xy is not None else None,
                        "boat_vec": [round(boat_vec[0], 2), round(boat_vec[1], 2)] if boat_vec is not None else None,
                        "target_vec": list(target_vec) if target_vec is not None else None,
                        "dist_px": dist_px,
                        "angle_deg": angle_deg,
                        "esp32_ok": self.boat.ok,
                        "esp32_msg": self.boat.msg,
                    }
                time.sleep(0.01)
        finally:
            cap.release()


def make_handler(app: SimpleServerState):
    html_bytes = (BASE_DIR / "index.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:
            pass

        def _send_json(self, code: int, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/":
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_bytes)))
                self.end_headers()
                self.wfile.write(html_bytes)
                return
            if self.path == "/status":
                with app.lock:
                    snap = dict(app.status)
                self._send_json(HTTPStatus.OK, snap)
                return
            if self.path == "/video":
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                try:
                    while not app.stop_event.is_set():
                        with app.lock:
                            jpg = app.latest_jpeg
                        if jpg is None:
                            time.sleep(0.05)
                            continue
                        header = (
                            b"--frame\r\n"
                            b"Content-Type: image/jpeg\r\n"
                            + f"Content-Length: {len(jpg)}\r\n\r\n".encode("ascii")
                        )
                        self.wfile.write(header + jpg + b"\r\n")
                        time.sleep(0.04)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    return
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length) if length > 0 else b""
            if self.path == "/start":
                self._send_json(HTTPStatus.OK, app.start_boat())
                return
            if self.path == "/stop":
                self._send_json(HTTPStatus.OK, app.stop_boat())
                return
            if self.path == "/manual":
                try:
                    data = json.loads(raw_body.decode("utf-8") or "{}")
                    if not isinstance(data, dict):
                        raise ValueError("expected JSON object")
                    steering = float(data.get("steering", 0.0))
                    if "throttle_dir" in data and data["throttle_dir"] is not None:
                        tdir = int(data["throttle_dir"])
                        base_thr = max(70, min(100, int(app.args.throttle)))
                        throttle_pct = base_thr * (1 if tdir > 0 else (-1 if tdir < 0 else 0))
                    else:
                        throttle_pct = int(data.get("throttle_pct", 0))
                    active = bool(data.get("active", steering != 0.0 or throttle_pct != 0))
                except (UnicodeDecodeError, ValueError, TypeError):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_json"})
                    return
                self._send_json(HTTPStatus.OK, app.manual_control(steering, throttle_pct, active))
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

    return Handler


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Rough pure-HTML boat control server (AprilTag ID 0 + victim)")
    p.add_argument("--camera", type=int, default=0)
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--rotate", type=int, choices=[0, 90, 180, 270], default=0)
    p.add_argument("--arrive-px", type=float, default=95.0)
    p.add_argument("--throttle", type=int, default=70)
    p.add_argument("--angle-deadband", type=float, default=15.0)
    p.add_argument("--conf", type=float, default=0.35)
    p.add_argument("--pink", action="store_true", help="Force simple pink HSV detector instead of YOLO")
    return p


def main() -> None:
    load_env_defaults()
    args = build_parser().parse_args()
    app = SimpleServerState(args)
    worker = threading.Thread(target=app.vision_loop, daemon=True)
    worker.start()
    srv = ThreadingHTTPServer(("127.0.0.1", int(args.port)), make_handler(app))
    print(f"[boat_simple] http://127.0.0.1:{args.port}/ (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.stop_event.set()
        app.boat.stop()
        srv.server_close()


if __name__ == "__main__":
    main()
