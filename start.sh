#!/usr/bin/env bash
# Start the complete local AI Is Thick application.
# Run from any directory with: /path/to/ai-is-thick-showcase/start.sh

set -Eeuo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_PORT=3046
FRONTEND_PORT=3045
backend_pid=""
frontend_pid=""

cleanup() {
  local exit_code=$?
  trap - EXIT INT TERM

  if [[ -n "$frontend_pid" ]] && kill -0 "$frontend_pid" 2>/dev/null; then
    kill "$frontend_pid" 2>/dev/null || true
  fi
  if [[ -n "$backend_pid" ]] && kill -0 "$backend_pid" 2>/dev/null; then
    kill "$backend_pid" 2>/dev/null || true
  fi
  wait "$frontend_pid" "$backend_pid" 2>/dev/null || true

  echo
  echo "AI Is Thick stopped."
  exit "$exit_code"
}

require_command() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Error: '$1' is required but was not found on your PATH." >&2
    exit 1
  fi
}

configure_backend_commands() {
  if command -v uv >/dev/null 2>&1; then
    backend_prepare() {
      uv sync --dev
      uv run alembic upgrade head
      uv run --directory backend python -m app.cli seed
    }
    backend_start() {
      uv run uvicorn app.main:app --app-dir backend --reload --port "$BACKEND_PORT"
    }
    return
  fi

  if [[ -x "$PROJECT_DIR/.venv/bin/python" && -x "$PROJECT_DIR/.venv/bin/alembic" && -x "$PROJECT_DIR/.venv/bin/uvicorn" ]]; then
    backend_prepare() {
      "$PROJECT_DIR/.venv/bin/alembic" upgrade head
      (
        cd "$PROJECT_DIR/backend"
        "$PROJECT_DIR/.venv/bin/python" -m app.cli seed
      )
    }
    backend_start() {
      "$PROJECT_DIR/.venv/bin/uvicorn" app.main:app --app-dir backend --reload --port "$BACKEND_PORT"
    }
    return
  fi

  echo "Error: install uv, or create the project virtual environment with 'uv sync --dev'." >&2
  exit 1
}

port_is_busy() {
  local port="$1"
  if command -v lsof >/dev/null 2>&1; then
    lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1
  else
    # Bash's /dev/tcp returns successfully only if something accepts a connection.
    (echo >"/dev/tcp/127.0.0.1/$port") >/dev/null 2>&1
  fi
}

wait_for_url() {
  local url="$1"
  local label="$2"
  local attempts=40

  while ((attempts > 0)); do
    if curl --fail --silent --show-error "$url" >/dev/null 2>&1; then
      echo "$label is ready."
      return 0
    fi
    sleep 0.25
    ((attempts--))
  done

  echo "Error: $label did not become ready. Check the logs above." >&2
  return 1
}

trap cleanup EXIT INT TERM

require_command npm
require_command curl
configure_backend_commands

if port_is_busy "$BACKEND_PORT"; then
  echo "Error: port $BACKEND_PORT is already in use. Stop the existing backend first." >&2
  exit 1
fi
if port_is_busy "$FRONTEND_PORT"; then
  echo "Error: port $FRONTEND_PORT is already in use. Stop the existing frontend first." >&2
  exit 1
fi

cd "$PROJECT_DIR"

echo "Preparing backend..."
backend_prepare

if [[ ! -d frontend/node_modules ]]; then
  echo "Installing frontend dependencies (first run only)..."
  npm --prefix frontend install
fi

echo "Starting backend on http://localhost:$BACKEND_PORT ..."
backend_start &
backend_pid=$!
wait_for_url "http://127.0.0.1:$BACKEND_PORT/api/v1/health" "Backend"

echo "Starting frontend on http://localhost:$FRONTEND_PORT ..."
npm --prefix frontend run dev &
frontend_pid=$!
wait_for_url "http://127.0.0.1:$FRONTEND_PORT" "Frontend"

echo
echo "AI Is Thick is running at http://localhost:$FRONTEND_PORT"
echo "Press Ctrl+C to stop both services."

# If either service exits, the launcher exits too and cleans up the other process.
wait -n "$backend_pid" "$frontend_pid"
