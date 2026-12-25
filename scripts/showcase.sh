#!/bin/bash
# Shows the live-client side of Sahay with a made-up hospital. Free, on this computer only. Stop it with Ctrl+C.
set -euo pipefail
cd "$(dirname "$0")/.."
API_PORT="${API_PORT:-8031}" WEB_PORT="${WEB_PORT:-3031}"
PY="$PWD/.venv/bin/python"
[ -x "$PY" ] || { echo "Python is not set up. Follow 'Run it locally' in README.md first."; exit 1; }
[ -d web/node_modules ] || { echo "Run 'npm ci' in web/ first."; exit 1; }
for port in "$API_PORT" "$WEB_PORT"; do
  if lsof -tiTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then echo "Port $port is in use. Stop that program, or set API_PORT / WEB_PORT."; exit 1; fi
done

TMPDIR="${TMPDIR:-/tmp}"
DATA="$(mktemp -d "${TMPDIR%/}/sahay-showcase.XXXXXX")"
key() { "$PY" -c 'import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())'; }
# Every address of a real service is forced empty, so backend/.env cannot connect the showcase to one.
export SAHAY_DATABASE_URL= SAHAY_REDIS_URL= GEMINI_API_KEY= ANTHROPIC_API_KEY= SAHAY_MCP_PUBLIC_URL= SAHAY_NEON_AUTH_URL= \
  SAHAY_ENV=dev SAHAY_DEV_LOGIN=true SAHAY_PLATFORM_LIVE=true SAHAY_LLM_PROVIDER=offline SAHAY_DATA_DIR="$DATA" SAHAY_REMINDER_INTERVAL_S=0 \
  SAHAY_RATE_LIMIT_PER_MIN=600 SAHAY_IP_RATE_LIMIT_PER_MIN=1200 SAHAY_EMAIL_API_KEY=stand-in SAHAY_EMAIL_FROM="Sahay <no-reply@sahay.test>"
SAHAY_AUTH_SECRET="$(key)" SAHAY_CONNECTION_KEYS="$(key)" SAHAY_OUTBOX_ENCRYPTION_KEY="$(key)"
export SAHAY_AUTH_SECRET SAHAY_CONNECTION_KEYS SAHAY_OUTBOX_ENCRYPTION_KEY
export SAHAY_WEB_PUBLIC_URL="http://127.0.0.1:$WEB_PORT" SHOWCASE_API_URL="http://127.0.0.1:$API_PORT"

PIDS=()
stop() { trap - EXIT INT TERM; for pid in "${PIDS[@]:-}"; do [ -n "$pid" ] && kill "$pid" 2>/dev/null || true; done; wait 2>/dev/null || true; echo "Showcase stopped. Its data folder: $DATA"; }
trap stop EXIT; trap 'exit 0' INT TERM

wait_for() { for _ in $(seq 1 90); do curl -fs -o /dev/null -m 30 "$1" && return 0; kill -0 "$2" 2>/dev/null || break; sleep 1; done; echo "It did not start. Read $DATA/$3"; return 1; }
echo "Starting the made-up hospital…"
(cd backend && exec "$PY" -m uvicorn loadtest.showcase_app:app --host 127.0.0.1 --port "$API_PORT") >"$DATA/api.log" 2>&1 & PIDS+=($!)
(cd web && BACKEND_URL="$SHOWCASE_API_URL" NEXT_PUBLIC_PLATFORM_LIVE=true NEXT_PUBLIC_DEMO_AUTH=true NEXT_PUBLIC_SHOWCASE=true SHOWCASE_SITE="$SHOWCASE_API_URL" \
  exec node node_modules/next/dist/bin/next dev -p "$WEB_PORT" --hostname 127.0.0.1) >"$DATA/web.log" 2>&1 & PIDS+=($!)
wait_for "$SHOWCASE_API_URL/healthz" "${PIDS[0]}" api.log
wait_for "$SAHAY_WEB_PUBLIC_URL/workspace" "${PIDS[1]}" web.log
for page in join connected report widget/wk_00000000000000000000; do curl -s -o /dev/null -m 60 "$SAHAY_WEB_PUBLIC_URL/$page" || true; done  # so the first click is quick
echo; echo "  Showcase:  $SHOWCASE_API_URL/showcase"; echo "  Stop it:   Ctrl+C"; echo
if [ "${OPEN:-yes}" = yes ] && command -v open >/dev/null; then
  open -a "Google Chrome" "$SHOWCASE_API_URL/showcase" 2>/dev/null || open "$SHOWCASE_API_URL/showcase"
fi
wait "${PIDS[@]}"
