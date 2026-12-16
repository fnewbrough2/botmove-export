#!/usr/bin/env bash
# Botmove one-command exporter. See README.md, GUIDE-LINUX.md, BOT-STEP.md. Run with --help.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
umask 077
PY="${BMX_PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "error: $PY not found. Install Python 3.11 or newer (Debian/Ubuntu: sudo apt install python3), or set BMX_PYTHON." >&2
  exit 69
fi
if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
  echo "error: Python 3.11 or newer is needed ($("$PY" -V 2>&1) found). Set BMX_PYTHON to a newer python3." >&2
  exit 69
fi
export PYTHONDONTWRITEBYTECODE=1
PYTHONPATH="$HERE/src${PYTHONPATH:+:$PYTHONPATH}" exec "$PY" -m bmexport "$@"
