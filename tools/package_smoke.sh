#!/usr/bin/env bash
# Phase 1c DoD: in a fresh environment, `pipx install` then `infraviz serve` works.
# Everything lives in a throwaway directory; nothing touches the user's pipx setup.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'kill "${SERVER_PID:-0}" 2>/dev/null || true; rm -rf "$WORK"' EXIT

python3 -m venv "$WORK/pipx-venv"
"$WORK/pipx-venv/bin/pip" install -q pipx
export PIPX_HOME="$WORK/pipx" PIPX_BIN_DIR="$WORK/bin" PIPX_MAN_DIR="$WORK/man"
WHEEL="$(ls "$ROOT"/dist/infraviz-*.whl)"
"$WORK/pipx-venv/bin/pipx" install -q "$WHEEL"

PORT=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
"$WORK/bin/infraviz" serve "$ROOT/examples/sample-snapshot.json" --no-browser --port "$PORT" \
  > "$WORK/serve.log" 2>&1 &
SERVER_PID=$!
for _ in $(seq 1 50); do
  curl -fsS "http://127.0.0.1:$PORT/" -o "$WORK/index.html" 2>/dev/null && break
  sleep 0.2
done
grep -q "<title>infraviz</title>" "$WORK/index.html"
curl -fsS "http://127.0.0.1:$PORT/snapshot.json" | python3 -c \
  'import json,sys; d=json.load(sys.stdin); assert d["schema_version"]=="2.0"; print("snapshot nodes:", len(d["nodes"]))'
ASSET=$(grep -o 'assets/index-[^"]*\.js' "$WORK/index.html" | head -1)
curl -fsS "http://127.0.0.1:$PORT/$ASSET" -o /dev/null
if curl -fsS "http://$(ipconfig getifaddr en0 2>/dev/null || hostname -I | awk '{print $1}'):$PORT/" -o /dev/null 2>/dev/null; then
  echo "serve is reachable on a non-loopback address" >&2; exit 1
fi
echo "package smoke OK: $(basename "$WHEEL") serves on 127.0.0.1:$PORT only"
