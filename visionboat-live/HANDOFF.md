# VisionBoat Live 인수인계서 (2026-12-08)

이 문서는 다음 개발자 및 **AI 코딩 에이전트**가 `visionboat-live/` 시스템을 즉시 이해·운영·디버깅하고 남은 현장 과제를 이어갈 수 있도록 정리한 최신 기술 인수인계서입니다.

- 에이전트 시작 컨텍스트 복사본: [HANDOFF_CONTEXT.md](HANDOFF_CONTEXT.md)
- 에이전트 불변 규칙·안전 수칙: [AGENTS.md](AGENTS.md)
- 팀원 세팅 가이드: [README.md](README.md)
- 현장 실측 체크리스트: [docs/SITE_SETUP.md](docs/SITE_SETUP.md)
- OpenAPI 명세: [docs/gateway.openapi.yaml](docs/gateway.openapi.yaml) · [docs/boat-api.openapi.yaml](docs/boat-api.openapi.yaml)

---

## 1. 현재 구현 완료 상태 vs 미해결 하드웨어/현장 과제

### 구현 및 라이브 검증 완료 (2026-12-08 기준)

| 영역 | 구현 및 검증 상태 | 핵심 위치 |
|---|---|---|
| **ESP32 v0.3.0 펌웨어** | DRV8833 모터(최소 `70%`·소프트램프), MG996R 조향서보(`1150~1850µs`), MPU-9250 9축 IMU, mDNS(`esp32-boat.local`), `esp_http_server` HTTP/1.1 + Bearer 인증 + Watchdog 정지 | [visionboat_esp32.ino](firmware/visionboat_esp32/visionboat_esp32.ino), [secrets.h.example](firmware/visionboat_esp32/secrets.h.example) |
| **저지연 Python 브리지 & Vite 프록시** | `HTTP/1.1` + `TCP_NODELAY`, Vite `http.Agent({ keepAlive: true, maxSockets: 16 })`, `Esp32Boat` 0.32s 타임아웃 + keep-alive 재연결, 브라우저 폴러 통합(`liveFeedStore.ts`로 Chrome 6소켓 포화 해소) | [server/bridge.py](server/bridge.py), [vite.config.ts](vite.config.ts), [src/api/liveFeedStore.ts](src/api/liveFeedStore.ts) |
| **Raspberry Pi Pan-Tilt 제어** | SSH JSON-line 드라이버(`PANTILT_MODE=pi`), PCA9685 `0x40` stale-50Hz 상태 자동 복구, **팬 하한 `65°` (`pan [65.0, 135.0]`, `tilt [0.0, 180.0]`)** 전 계층 동기화 | [server/pantilt_driver.py](server/pantilt_driver.py), [server/pantilt_bridge.py](server/pantilt_bridge.py), [server/pantilt-limits.json](server/pantilt-limits.json) |
| **비전 스트림 (YOLO26n NCNN + AprilTag 25h9)** | 기본 캡처 `640×480` + **`--rotate 90`** (시계방향 90° 세로 수조 뷰 `480×640`), `rescue-yolo` (`512×288`, `conf=0.35`, NCNN), OpenCV 4.14 MJPG 손상 프레임 크래시 방어(`_safe_read_frame()`), 회전 역변환(`_unrotate_point()`)으로 원 센서 Pan-Tilt 축 보존, **4방향 순회 매핑(`--patrol`) 및 `GlobalWorldMap` 가속·속도 기반 연속 예측** | [vision/camera_stream.py](vision/camera_stream.py), [vision/world_map.py](vision/world_map.py), [vision/detect_yolo.py](vision/detect_yolo.py), [vision/boat_vision.py](vision/boat_vision.py), [vision/models/rescue_ncnn_model](vision/models/rescue_ncnn_model) |
| **3D 수조 시각화 & Full PID 타겟 유도** | 3D 수조 내 핫핑크(`#EC4899`) `'핑크 요구조자'` 마커 및 1.5초 깜빡임 유지, Full PID(`kp=0.85, ki=0.12, kd=0.14`, 안티와인드업), `P` / `Enter` 키 및 `PID 대상 찾아가기 (P)` 버튼, 키보드(WASD/방향키) + Xbox 패드 | [src/scene/buildModels.ts](src/scene/buildModels.ts), [src/components/TankScene3D.tsx](src/components/TankScene3D.tsx), [src/utils/boatGuidance.ts](src/utils/boatGuidance.ts), [src/components/ArrowDriveDashboard.tsx](src/components/ArrowDriveDashboard.tsx) |
| **세션 데이터 로깅 & 오프라인 가공** | 텔레메트리 CSV / 전이 CSV / 비전 raw PNG + detections JSON 세션 기록 | [server/telemetry.py](server/telemetry.py), [server/dataset_logger.py](server/dataset_logger.py), [vision/session_recorder.py](vision/session_recorder.py), [analysis/process_runs.py](analysis/process_runs.py) |

### 남은 하드웨어·현장 과제 (소프트웨어 버그 아님 — 현장 대응 필요)

1. **보트 배터리 전압 강하로 인한 ESP32 Brownout Reset (`stop_reason: "boot"`)**:
   - 실물 주행 중 `75%` 추진 출력 인가 시 배터리 전압이 순간 급강하해 ESP32가 리셋되는 현상이 관측됨.
   - 대책: 만충 배터리/고방전 전원 사용, ESP32 5V/3.3V 전원부 대용량 전해/세라믹 커패시터 보강, 필요 시 [visionboat_esp32.ino](firmware/visionboat_esp32/visionboat_esp32.ino#L49)의 `WATCHDOG_MS`(현재 `500ms`) 등 튜닝 후 USB 재플래싱.
2. **노트북 Wi-Fi 절전(`power_save on`) 지연**:
   - 일부 무선랜에서 절전 모드로 50~150ms 스파이크 발생 → 시연 전 `sudo iw dev <wlan-if> set power_save off` 권장.
3. **실수조 PID 게인·벽 회피 파라미터 미세조정**:
   - 현재 기본값 `kp=0.85, ki=0.12, kd=0.14, stopDistM=0.15, slowDistM=0.38, cruiseForwardPct=75, pulseMode=true`. 수조 물 저항·선체 조향각에 맞춰 UI에서 튜닝 후 기본값 확정.
4. **대용량 비전 세션 백업 위치 (Git 제외)**:
   - 기존 수집 세션 아카이브(`vision_sessions_20261208.zip`, 2.4 GB, raw PNG 5,922장)는 용량 제한으로 Git에 포함하지 않고 Google Drive에 보관됨 (`gdrive:visionboat_datasets/vision_sessions_20261208.zip`, File ID: `1bVQYx20uvvSFSDc8xCTYYhvVUFxsuJJ0`).

---

## 2. 아키텍처, 포트 및 주요 소스 맵

### 기본 포트 (실물 통합 `./run_esp32.sh`)
- **웹 대시보드 (Vite)**: `http://127.0.0.1:3013` (`npm run dev` 단독 실행 시 기본 `3000`)
- **Python 중계 API (`server.bridge`)**: `http://127.0.0.1:8796` (`npm run dev` 단독 실행 시 기본 `8780`)
- **비전 카메라 서버 (`vision/camera_stream.py`)**: `http://127.0.0.1:8795`

### 핵심 파일 안내
- `scripts/setup.sh`, `scripts/deploy_pi.sh`, `run_esp32.sh`: 원커맨드 환경 구축, Pi Pan-Tilt 배포, 통합 실행기
- `server/bridge.py`: REST API(`/api/health`, `/api/connection`, `/api/boat/*`, `/api/pantilt/*`, `/api/vision`, `/api/telemetry*`, `/api/transitions.csv`), `MockBoat` / `Esp32Boat` / `PanTilt`
- `server/fusion.py`: 카메라 AprilTag 포즈와 ESP32 `gyro-Z` 시간 동기 융합 및 단기 예측 (`VISIONBOAT_KINEMATIC_HOLD_MS=60000`, `VISIONBOAT_TARGET_HOLD_MS=60000`으로 순회 중 미관측 시에도 속도·가속도 연속 예측 유지)
- `server/pantilt_bridge.py` + `server/pantilt_driver.py` + `server/pantilt-limits.json`: Pi SSH JSON-line 통신 및 PCA9685 I²C 서보 제어 (`pan [65°, 135°]`, `tilt [0°, 180°]`)
- `vision/camera_stream.py` + `vision/world_map.py`: 웹캠 MJPG 캡처, 90° 회전, YOLO26n NCNN/Pink/AprilTag 추론, `_PanTiltTracker` 순회(`--patrol`)/추적 루프, `GlobalWorldMap` 동서남북 글로벌 좌표 유지 및 `p + v*dt + 0.5*a*dt^2` 예측 (`/camera/status.world_map`)
- `vision/detect_yolo.py`: `rescue_ncnn_model` (`ncnn` 2-thread CPU 추론, 시스템 Python 호환용 optional import guard 포함)
- `vision/boat_vision.py`: AprilTag `25h9` 자세 추정 (`recalibrate_interval_s=0.25`), `scale_calibration`의 가로/세로 축 스왑(`90°`/`270°` 회전 시), `tank_bounds_xy_m` (`[-0.68, 0.68]`)
- `src/utils/boatGuidance.ts`: Full PID 타겟 유도기 + 벽 경계 탈출 상태 머신(`IDLE` / `ALIGN_TURN` / `APPROACH` / `WALL_ESCAPE` / `LOST_HOLD` / `ARRIVED`)
- `src/api/liveFeedStore.ts` + `src/hooks/useBoatApi.ts` + `src/hooks/usePanTiltApi.ts`: 소켓 고갈 방지 공유 폴러 및 명령 루프
- `src/components/ArrowDriveDashboard.tsx` + `src/components/CameraYoloPanel.tsx` + `src/components/BoatApiPanel.tsx` + `src/components/TankScene3D.tsx`: UI 제어·상태 패널 및 3D 뷰
- `src/simulation/*`: **시뮬레이션 전용 보존 영역 (절대 수정 금지)**

---

## 3. AI 에이전트 치명적 함정(Gotchas) & 불변 규칙

다음 작업 에이전트는 아래 실수를 절대 반복하지 마세요.

1. **`curl` 루프백 프록시 차단**:
   - 로컬 테스트·헬스체크에서 `http://127.0.0.1:*` 호출 시 프록시 환경변수 때문에 실패하거나 502가 날 수 있습니다.
   - Shell에서는 **항상 `curl --noproxy '*' ...`**, Python에서는 **`urllib.request.build_opener(ProxyHandler({}))`**를 사용하세요.
2. **SSH 원격 `pkill -f "boat_pantilt_pi.py"` 금지**:
   - `ssh ... 'pkill -f "boat_pantilt_pi.py"'`를 실행하면 원격 `bash -c` 명령 문자열 자체가 프로세스명 매칭에 걸려 exit `255`로 자기 종료합니다.
   - Pi 드라이버 세션을 종료할 때는 반드시 브리지 API `curl --noproxy '*' -s -X POST http://127.0.0.1:8796/api/pantilt/release -H 'Content-Type: application/json' -d '{}'`를 호출하세요.
3. **외부 `release` 후 카메라 팬틸트 추적 자동 비활성화(HTTP 409)**:
   - `camera_stream.py`가 실행 중일 때 외부에서 `/api/pantilt/release`를 호출하면 `_PanTiltTracker`가 세션을 잃고 HTTP `409`를 받으며 `track_enabled=False`로 전환됩니다.
   - 재활성화하려면 반드시 아래를 호출하세요:
     ```bash
     curl --noproxy '*' -s -X POST http://127.0.0.1:8795/camera/config \
       -H 'Content-Type: application/json' -d '{"track_enabled": true, "track_tag": 0}'
     ```
4. **Pan 하한값 `65°` 다중 파일 동기화 필수**:
   - `pan_min_deg = 65.0`은 다음 6곳에 일관되게 유지되어야 합니다:
     1. [server/pantilt-limits.json](server/pantilt-limits.json) (`"pan_min_deg": 65`)
     2. [server/pantilt_driver.py](server/pantilt_driver.py) (`Limits.pan_min_deg = 65.0`)
     3. [server/bridge.py](server/bridge.py) (`PanTilt.__init__` fallback `65.0`)
     4. [vision/camera_stream.py](vision/camera_stream.py) (`_limits`·스텝 함수 fallback `65.0` 및 `_connect`/`hold_only` 클램프)
     5. [src/components/BoatApiPanel.tsx](src/components/BoatApiPanel.tsx) (슬라이더 fallback `65`)
     6. 라즈베리파이 원격 `~/boat-pantilt-live.json` 및 `~/boat_pantilt_pi.py` (`./scripts/deploy_pi.sh`로 동기화)
5. **카메라 해상도 및 회전 고정 (`640×480` + `--rotate 90`)**:
   - Full HD 전환 시 FPS 저하와 지연 누적이 발생하므로 사용자 지시에 따라 `640×480` + `--rotate 90`을 유지하세요.
   - OpenCV 4.14 MJPG 손상 프레임으로 `cv2.error: !buf.empty()` 예외가 발생해 워커가 죽던 버그를 [vision/camera_stream.py](vision/camera_stream.py)의 `_safe_read_frame()`이 방어하고 있으므로 제거하지 마세요.
6. **Python 버전 분리 (`.venv` 3.11 vs 시스템 Python)**:
   - `ncnn` 휠은 `.venv` (Python 3.11)에 설치됩니다. 시스템 `python3` (예: 3.14)에서도 `npm run test:vision`이 통과하도록 [vision/detect_yolo.py](vision/detect_yolo.py) 상단의 `try: import ncnn except ImportError: ncnn = None` 가드를 유지해야 합니다.
   - 실제 카메라/추론은 반드시 `.venv/bin/python`으로 실행하세요.
7. **`src/simulation/*` 수정 금지 & 민감정보 커밋 금지**:
   - `.env`, `firmware/visionboat_esp32/secrets.h`, `logs/`, `weights/`, `*.pt`는 절대 git에 추가하지 마세요.

---

## 4. 표준 검증 & 라이브 점검 명령

### 오프라인/CI 검증
```bash
./scripts/setup.sh --check
npm run typecheck
npm test
npm run test:server
npm run test:vision
.venv/bin/python -m unittest discover -s vision -p "test_*.py" -v
npm run build
```

### 라이브 데몬 상태 점검
```bash
curl --noproxy '*' -s http://127.0.0.1:8796/api/health
curl --noproxy '*' -s http://127.0.0.1:8796/api/connection
curl --noproxy '*' -s http://127.0.0.1:8796/api/boat/status
curl --noproxy '*' -s http://127.0.0.1:8796/api/pantilt/status
curl --noproxy '*' -s http://127.0.0.1:8795/camera/status
```

---

## 5. 글로벌 좌표 및 AprilTag 25h9 규약

- 제어·지도 좌표계: **수조 중심 XY=(0,0), m 단위, Z 위(+Z), yaw는 +X(동)부터 반시계 양수(°) / ±180° 정규화**. (Three.js `Y-up` 렌더링 좌표계와 혼동하지 말 것)
- 태그 (`DICT_APRILTAG_25h9`): 보트 `0` (`60mm` 또는 `50mm`), 동 `1`, 서 `2`, 남 `3`, 북 `4` (`80mm`), 선택 목표 `20` (`60mm`).
- 실물 보정·3점 오차 검증 절차는 [docs/SITE_SETUP.md](docs/SITE_SETUP.md)를 따릅니다.
