#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python}"

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "Python is not installed. Install it once with: pkg install python" >&2
  exit 1
fi

"$PYTHON_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else "NEXORA Test Lab requires Python 3.12 or newer.")'

cd "$ROOT"
exec "$PYTHON_BIN" scripts/run_test_lab.py --host 127.0.0.1 --port 8765
