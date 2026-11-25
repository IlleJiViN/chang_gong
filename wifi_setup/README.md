# ESP32 Wi-Fi 설정

`wifi_setup/secrets.h`의 `WIFI_SSID`, `WIFI_PASSWORD`로 접속합니다.
비밀번호 파일은 Git에서 제외합니다. 보드는 `esp32:esp32:esp32`, 시리얼은 115200bps입니다.

프로젝트 루트 PowerShell에서 실행합니다.

```powershell
.\.tools\arduino-cli.exe compile --fqbn esp32:esp32:esp32 --build-path build/wifi_setup wifi_setup
.\.tools\arduino-cli.exe upload --fqbn esp32:esp32:esp32 -p COM6 --input-dir build/wifi_setup wifi_setup
.\monitor.ps1 -Reset -Seconds 20
```

COM6은 실제 연결 포트로 바꿉니다. 다른 시리얼 모니터를 닫고 업로드합니다.
이 스케치는 부팅 시 Wi-Fi에 접속하고 현재 IP와 신호 세기를 출력합니다.
연결이 끊어지면 재접속을 시도합니다.

PC와 ESP32를 같은 LAN에 연결하고 로그의 현재 IP로 ping을 보냅니다.

```powershell
ping -n 20 실제IP
```

라즈베리파이에서는 `ping -c 20 실제IP`를 사용합니다.
재부팅 후 DHCP 주소가 바뀔 수 있으므로 이전 IP를 고정값처럼 사용하지 않습니다.
응답이 없으면 공유기의 기기 간 통신 차단과 양쪽 네트워크 연결을 확인합니다.

설치된 ESP32 Arduino 코어 기준은 3.3.12입니다.
이 Wi-Fi 확인 스케치는 모터 제어용 스케치와 별도로 업로드합니다.
