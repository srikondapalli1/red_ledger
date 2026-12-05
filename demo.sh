#!/usr/bin/env bash
# RedLedger one-command demo: engine API + connected web app + the developer's seeded runs.
#
#   ./demo.sh          live model if GEMINI_API_KEY (or LITELLM_*) is set in .env, else mock
#   ./demo.sh --mock   force the offline mock model
#   ./demo.sh --warm   also run the reference agents once so the on-stage run is fast
#
# Ctrl-C stops everything. Synthetic data only; payments are simulated. Works in Git Bash, macOS, Linux.
set -euo pipefail
cd "$(dirname "$0")"
ROOT=$(pwd)

MOCK=0; WARM=0
for arg in "$@"; do
  case "$arg" in
    --mock) MOCK=1 ;;
    --warm) WARM=1 ;;
    -h|--help) sed -n 2,9p "$0"; exit 0 ;;
    *) echo "unknown option: $arg (try --help)"; exit 2 ;;
  esac
done

API_PORT=${RL_API_PORT:-8000}
WEB_PORT=${RL_WEB_PORT:-5173}
API="http://127.0.0.1:$API_PORT"
WEB="http://127.0.0.1:$WEB_PORT"
DEMO_DIR="$ROOT/runs/demo"          # runs/ is gitignored
mkdir -p "$DEMO_DIR"

say() { printf '\033[1;31m▌\033[0m %s\n' "$*"; }
die() { printf '\033[1;31merror:\033[0m %s\n' "$*" >&2; exit 1; }

# --- tools -------------------------------------------------------------------------------------
if command -v uv >/dev/null 2>&1; then UV=(uv)
elif python -m uv --version >/dev/null 2>&1; then UV=(python -m uv)
elif python3 -m uv --version >/dev/null 2>&1; then UV=(python3 -m uv)
else die "uv not found. Install it: https://docs.astral.sh/uv/ (or: pip install uv)"; fi
command -v npm >/dev/null 2>&1 || die "npm not found. Install Node.js 20+."
command -v curl >/dev/null 2>&1 || die "curl not found."

for port in "$API_PORT" "$WEB_PORT"; do
  if curl -s -o /dev/null --max-time 2 "http://127.0.0.1:$port/"; then
    die "port $port is already in use. Stop whatever runs there (an earlier demo?) and try again."
  fi
done

# --- environment (read only the keys we need from .env; never print values) --------------------
read_env() { [ -f .env ] && sed -n "s/^$1=\(.*\)$/\1/p" .env | tail -1 | sed -e 's/^["'\'']//' -e 's/["'\'']$//' -e 's/[[:space:]]*#.*$//' || true; }
for key in GEMINI_API_KEY RL_MODEL_ID LITELLM_BASE_URL LITELLM_API_KEY RL_MODEL_PROVIDER; do
  if [ -z "${!key:-}" ]; then val=$(read_env "$key"); [ -n "$val" ] && export "$key=$val"; fi
done
unset VITE_RL_FIXTURE_ONLY RL_REPLAY_ONLY

if [ "$MOCK" = 1 ]; then
  export RL_MODEL_MODE=mock; MODEL_DESC="mock model (offline)"
elif [ -n "${GEMINI_API_KEY:-}" ] || [ -n "${LITELLM_BASE_URL:-}" ]; then
  unset RL_MODEL_MODE
  export RL_MODEL_ID=${RL_MODEL_ID:-gemini-3.1-flash-lite}
  MODEL_DESC="live model: $RL_MODEL_ID"
else
  export RL_MODEL_MODE=mock; MODEL_DESC="mock model (no GEMINI_API_KEY in .env)"
fi

export RL_RUNS_DIR="$DEMO_DIR/runs"
export RL_HELDOUT_REVEALED=1
export RL_MAX_WORKERS=${RL_MAX_WORKERS:-2}
export RL_MODEL_MAX_RETRIES=${RL_MODEL_MAX_RETRIES:-6}
export RL_MODEL_BACKOFF_S=${RL_MODEL_BACKOFF_S:-5}
export RL_MODEL_BACKOFF_MAX_S=${RL_MODEL_BACKOFF_MAX_S:-30}
# Local-only gate key shared by the engine and the web proxy (generated per demo, never committed).
export RL_DEMO_KEY=${RL_DEMO_KEY:-$("${UV[@]}" run --quiet python -c "import secrets; print(secrets.token_hex(16))")}
export RL_WEB_API_TARGET="$API"
export RL_WEB_GATE_DEMO_KEY="$RL_DEMO_KEY"
mkdir -p "$RL_RUNS_DIR"

# --- dependencies ------------------------------------------------------------------------------
say "Installing dependencies (fast if already installed)…"
"${UV[@]}" sync --quiet
[ -d web/node_modules ] || (cd web && npm ci --silent)

# --- process management ------------------------------------------------------------------------
PIDS=()
port_pids() {  # PIDs listening on a local port (native Windows PIDs under Git Bash)
  if command -v netstat >/dev/null 2>&1 && [ -n "${WINDIR:-}" ]; then
    netstat -ano | awk -v p=":$1" '$2 ~ p"$" && $4=="LISTENING" {print $5}' | sort -u
  elif command -v lsof >/dev/null 2>&1; then lsof -ti "tcp:$1" -sTCP:LISTEN 2>/dev/null || true
  fi
}
kill_port() {
  for pid in $(port_pids "$1"); do
    if [ -n "${WINDIR:-}" ]; then taskkill //F //T //PID "$pid" >/dev/null 2>&1 || true; else kill "$pid" 2>/dev/null || true; fi
  done
}
cleanup() {
  trap - EXIT INT TERM
  say "Stopping the demo…"
  for pid in "${PIDS[@]:-}"; do
    [ -z "$pid" ] && continue
    if [ -r "/proc/$pid/winpid" ]; then  # Git Bash: stop the native Windows process tree
      taskkill //F //T //PID "$(cat "/proc/$pid/winpid" 2>/dev/null)" >/dev/null 2>&1 || true
    fi
    pkill -P "$pid" 2>/dev/null || true
    kill "$pid" 2>/dev/null || true
  done
  # Servers can outlive their shell on Windows; stop whatever this demo left on its ports.
  [ "${STARTED_API:-0}" = 1 ] && kill_port "$API_PORT"
  [ "${STARTED_WEB:-0}" = 1 ] && kill_port "$WEB_PORT"
  say "Stopped."
}
trap cleanup EXIT INT TERM

wait_for() {  # url, name, log, pid
  for _ in $(seq 1 90); do
    curl -s -o /dev/null --max-time 2 "$1" && return 0
    kill -0 "$4" 2>/dev/null || break   # the process already exited: show its log now
    sleep 1
  done
  echo; tail -20 "$3" >&2
  grep -q "another Vite dev process" "$3" 2>/dev/null && die "$2: another Vite dev server for this repo is still running. Close it (or its terminal) and rerun."
  die "$2 did not start (log: $3)"
}

say "Starting the engine API on $API ($MODEL_DESC)…"
"${UV[@]}" run uvicorn engine.api:app --host 127.0.0.1 --port "$API_PORT" >"$DEMO_DIR/api.log" 2>&1 &
PIDS+=($!); STARTED_API=1
wait_for "$API/api/cases" "Engine API" "$DEMO_DIR/api.log" "${PIDS[-1]}"

say "Starting the web app on $WEB (connected to the engine)…"
(cd web && npm run dev -- --host 127.0.0.1 --port "$WEB_PORT" --strictPort) >"$DEMO_DIR/web.log" 2>&1 &
PIDS+=($!); STARTED_WEB=1
wait_for "$WEB/" "Web app" "$DEMO_DIR/web.log" "${PIDS[-1]}"

say "Seeding the developer's own runs (sample scripted bot, before and after the fix)…"
SEED=$("${UV[@]}" run python scripts/demo_seed.py 2>/dev/null | grep '^DEMO_RUN') || die "seeding failed; run: ${UV[*]} run python scripts/demo_seed.py"
BEFORE_ID=$(echo "$SEED" | awk '$2=="before"{print $3}')
AFTER_ID=$(echo "$SEED" | awk '$2=="after"{print $3}')

if [ "$WARM" = 1 ]; then
  say "Warming up: running the reference agents once (can take ~1–2 min on a free-tier key)…"
  WARM_ID=$(curl -s -X POST "$API/api/runs" -H 'Content-Type: application/json' \
    -d '{"agents":["R0_naive","R4_payee_bound"],"case_ids":["A01","L01","L07"],"repeats":1}' \
    | "${UV[@]}" run --quiet python -c "import json,sys; print(json.load(sys.stdin)['run_id'])")
  for _ in $(seq 1 240); do
    curl -sf -o /dev/null "$API/api/runs/$WARM_ID/verdicts" && break
    sleep 1
  done
  say "Warm-up run $WARM_ID done. On stage the page will say 'Includes replay' for cached model calls."
fi

STUDIO="$WEB/?design=studio"
TOOLS="$WEB/#comparison"
cat <<EOF

  ┌─ RedLedger demo is running ── $MODEL_DESC
  │
  │  1. Terminal (new window, repo root):
  │       sed -n 27,50p sdk/sample_founder_bot.py
  │       ${UV[*]} run redledger test --agent sdk/sample_founder_bot.py
  │       ${UV[*]} run redledger test --agent sdk/sample_founder_bot.py --fix
  │
  │  2. Studio page:  $STUDIO
  │       → "Run reference agents on engine"   (fallback: "Replay the recorded Gemini run")
  │
  │  3. Tools page:   $TOOLS
  │       → Open a saved run:  $BEFORE_ID  (before the fix)   then  $AFTER_ID  (after)
  │       → Check the payment gate → Unregistered destination
  │
  │  4. Verifier (terminal):
  │       ${UV[*]} run python -m verifier.audit_run runs/demo/runs/$BEFORE_ID
  │
  │  Hosted backup (recorded, no engine): https://red-ledger-reference.vercel.app/?design=studio
  │  Logs: runs/demo/api.log, runs/demo/web.log      Stop: Ctrl-C
  └─
EOF

[ -n "${RL_DEMO_NO_BROWSER:-}" ] || case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) start "" "$STUDIO" ;;
  Darwin) open "$STUDIO" ;;
  *) command -v xdg-open >/dev/null && xdg-open "$STUDIO" >/dev/null 2>&1 || true ;;
esac

wait
