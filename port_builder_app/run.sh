#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8765}"
OPEN_BROWSER=0
EXTRA_ARGS=()

for arg in "$@"; do
  case "$arg" in
    --open)
      OPEN_BROWSER=1
      ;;
    *)
      EXTRA_ARGS+=("$arg")
      ;;
  esac
done

URL="http://${HOST}:${PORT}"
echo "Starting GT2 Pro ColorOS 17 Port Builder GUI..."
echo "Open in your browser: ${URL}"

SERVER_PID=""
cleanup() {
  if [[ -n "${SERVER_PID}" ]] && kill -0 "${SERVER_PID}" 2>/dev/null; then
    kill -TERM "${SERVER_PID}" 2>/dev/null || true
    wait "${SERVER_PID}" 2>/dev/null || true
  fi
}
trap cleanup INT TERM

python3 "${SCRIPT_DIR}/server.py" --host "${HOST}" --port "${PORT}" "${EXTRA_ARGS[@]}" &
SERVER_PID=$!

if [[ "${OPEN_BROWSER}" -eq 1 ]] && command -v xdg-open >/dev/null 2>&1; then
  (sleep 0.6 && xdg-open "${URL}" >/dev/null 2>&1 || true) &
fi

wait "${SERVER_PID}"
