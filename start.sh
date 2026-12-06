#!/usr/bin/env bash
# 启动 mini-swe-agent 供应商配置 UI
set -euo pipefail
cd "$(dirname "$0")"

PORT="${1:-8765}"

# 找可用的 python3
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo "需要 Python 3.10+ 才能运行" >&2
  exit 1
fi

echo "启动 mini-config-ui: http://127.0.0.1:${PORT}"
"$PY" server.py --port "$PORT" &
SERVER_PID=$!

sleep 1
if command -v open >/dev/null 2>&1; then
  open "http://127.0.0.1:${PORT}"
fi

trap 'kill $SERVER_PID 2>/dev/null || true' EXIT INT TERM
wait $SERVER_PID
