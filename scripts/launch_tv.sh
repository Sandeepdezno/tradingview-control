#!/usr/bin/env bash
# Launch TradingView Desktop (macOS) with a CDP remote-debugging port.
# Phase 0 deliverable: port pre-check, launch, poll /json, report targets.
set -euo pipefail

PORT="${1:-9222}"
APP="TradingView"
BIN="/Applications/TradingView.app/Contents/MacOS/TradingView"

if [[ ! -x "$BIN" ]]; then
  echo "ERROR: TradingView not found at $BIN" >&2
  exit 1
fi

# 1. Port pre-check — refuse to launch a second instance onto a busy port.
if lsof -iTCP:"$PORT" -sTCP:LISTEN -n -P >/dev/null 2>&1; then
  PID=$(lsof -tiTCP:"$PORT" -sTCP:LISTEN -n -P | head -1)
  echo "WARNING: port $PORT already in use by PID $PID." >&2
  echo "TradingView may already be running with the debug port. Checking /json..." >&2
  if curl -sf "http://localhost:$PORT/json" >/dev/null 2>&1; then
    echo "Debug endpoint is live. Reusing existing instance." >&2
    curl -s "http://localhost:$PORT/json" | python3 -m json.tool
    exit 0
  fi
  echo "Port busy but not a TradingView debug endpoint. Aborting." >&2
  exit 2
fi

# 2. Launch a fresh, detached instance with the debug flag.
echo "Launching $APP with --remote-debugging-port=$PORT ..." >&2
open -na "$APP" --args --remote-debugging-port="$PORT"

# 3. Poll /json (up to ~15s) until a 'page' target appears.
echo -n "Waiting for CDP endpoint" >&2
for i in $(seq 1 30); do
  if curl -sf "http://localhost:$PORT/json" 2>/dev/null | grep -q '"type": "page"'; then
    echo " ok" >&2
    # 4. Report targets.
    curl -s "http://localhost:$PORT/json" | python3 -m json.tool
    exit 0
  fi
  echo -n "." >&2
  sleep 0.5
done

echo "" >&2
echo "ERROR: no CDP 'page' target after 15s." >&2
echo "If TradingView was already open WITHOUT the debug flag, fully quit it" >&2
echo "(Cmd+Q, verify it's gone from the Dock) and re-run this script." >&2
exit 3
