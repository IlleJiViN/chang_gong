# Repository Guidelines

## Project Structure & Module Organization

This repository contains independent Arduino sketches for an ESP32 Dev Module:

- `wifi_setup/`: Wi-Fi connection and IP reporting.
- `servo_ping/`: GPIO 27 servo tests triggered by ICMP ping.
- `motor_ping/`: network-triggered DRV8833 tests.
- `boat_ping/`: combined ping-triggered servo and forward/reverse DC ramps; firmware settings in `config.h`.
- `motor_serial/`: USB motor control, configuration, PowerShell checks, and `HARNESS.md` wiring reference.

Keep each sketch's primary `.ino` filename identical to its directory name. Preserve root SVG filenames for documentation links. `.tools/` contains the Arduino CLI; generated binaries, previews, and logs belong in ignored `build/`.

## Build, Test, and Development Commands

Run PowerShell commands from the repository root:

```powershell
.\.tools\arduino-cli.exe compile --fqbn esp32:esp32:esp32 --build-path build/motor_serial motor_serial
.\motor_serial\test_settings.ps1
.\motor_serial\check_wiring.ps1
.\motor_serial\run.ps1 80 2 -DryRun
.\boat_ping\test.ps1
```

These compile firmware and check configuration, wiring, and command previews without moving hardware. Upload a selected sketch with `arduino-cli.exe upload --fqbn esp32:esp32:esp32 -p COM6 --input-dir build/motor_serial motor_serial`. Actual ports may differ. Close other serial monitors first.

## Coding Style & Naming Conventions

Use two-space indentation in Arduino C++, four spaces in PowerShell, and UTF-8 text. Use `UPPER_SNAKE_CASE` for firmware constants and descriptive function names. Prefer Arduino/ESP32 APIs and PowerShell/.NET built-ins over new dependencies. No formatter or linter is configured. Keep command parsing bounded and preserve stop handling and automatic timeouts.

## Testing Guidelines

There is no testing framework or numerical coverage requirement. Name executable checks `test_*.ps1`; keep default checks free of motor motion. Compile changed sketches. `test_commands.ps1` needs a connected, matching USB firmware and checks zero-duty and invalid inputs. Motor-moving commands require a prepared physical setup. Record serial results separately from observed rotation: logs and GPIO readback do not prove physical motion.

## Commit & Pull Request Guidelines

Use brief, descriptive commit subjects; history has no required prefix. PRs should explain behavior changes, reference applicable issues, and list validation results. For wiring changes, include an SVG preview and identify changed terminals. Preserve unrelated working-tree edits.

## Hardware & Configuration

When a task depends on a component's exact model number or selected purchase option, first read its entry in [아틀란티스 구매명세서](아틀란티스_구매명세서.md). Use the model number and option as listed.

Edit `motor_serial/motor_config.json` for host-side calibration or `boat_ping/config.h` for combined wireless firmware (rebuild/upload required). Zero always means stop; positive output below the configured minimum is rejected. `boat_ping/test.ps1 -RunMotion` explicitly enables moving hardware checks. Keep external 5V motor power and common GND explicit. Never connect the standalone diagnostic's 5V control leads to ESP32 GPIOs. Wi-Fi credentials belong in ignored `wifi_setup/secrets.h`; keep credentials out of tracked files, including the existing `.env`.
