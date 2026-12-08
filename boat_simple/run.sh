#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PY="../visionboat-live/.venv/bin/python"
if [[ ! -x "$PY" ]]; then
  PY="python3"
fi
exec "$PY" -u server.py "$@"
