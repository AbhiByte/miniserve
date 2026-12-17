#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SERVER_BIN="$SCRIPT_DIR/../llama.cpp/build/bin/llama-server"
RUN_DIR="$SCRIPT_DIR/.run"
PID_FILE="$RUN_DIR/llama-server.pid"
LOG_FILE="$RUN_DIR/llama-server.log"

usage() {
  echo "Usage: $(basename "$0") {start|restart} [cpu|metal] [Q4_K_M|Q8_0] or {stop|status}" >&2
}

clear_pid_file() {
  if [[ -e "$PID_FILE" ]]; then
    unlink "$PID_FILE"
  fi
}

get_running_pid() {
  [[ -f "$PID_FILE" ]] || return 1

  local pid command
  pid="$(<"$PID_FILE")"
  [[ "$pid" =~ ^[0-9]+$ ]] || return 1
  kill -0 "$pid" 2>/dev/null || return 1

  command="$(ps -p "$pid" -o command= 2>/dev/null || true)"
  [[ "$command" == *"$SERVER_BIN"* ]] || return 1
  printf '%s\n' "$pid"
}

start_server() {
  if [[ ! -x "$SERVER_BIN" ]]; then
    echo "llama-server executable not found: $SERVER_BIN" >&2
    echo "Build llama.cpp first, or update the path in this script." >&2
    return 1
  fi

  local pid
  if pid="$(get_running_pid)"; then
    local command_line
    command_line="$(ps -p "$pid" -o command=)"
    if [[ "$command_line" != *" -np $slots "* || "$command_line" != *" --device $device "* || "$command_line" != *" -hf $model "* ]]; then
      echo "A server with different settings is running. Use restart to switch backends." >&2
      return 1
    fi
    echo "llama-server is already running (PID $pid)."
    return 0
  fi

  if command -v lsof >/dev/null 2>&1 && lsof -nP -iTCP:8080 -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port 8080 is already in use; refusing to start another server." >&2
    lsof -nP -iTCP:8080 -sTCP:LISTEN >&2 || true
    return 1
  fi

  mkdir -p "$RUN_DIR"
  nohup "$SERVER_BIN" \
    --device "$device" --gpu-layers "$layers" --verbosity 4 \
    -hf "$model" \
    -c "$((4096 * slots))" \
    -np "$slots" \
    --metrics \
    --host 127.0.0.1 \
    --port 8080 \
    >"$LOG_FILE" 2>&1 </dev/null &
  pid=$!
  printf '%s\n' "$pid" >"$PID_FILE"

  echo "Started llama-server (PID $pid); waiting for the model to load..."
  local i command
  for ((i = 0; i < 300; i++)); do
    if curl --silent --fail --max-time 2 http://127.0.0.1:8080/health >/dev/null 2>&1; then
      echo "llama-server is ready at http://127.0.0.1:8080"
      echo "Log: $LOG_FILE"
      return 0
    fi

    command="$(ps -p "$pid" -o command= 2>/dev/null || true)"
    if [[ "$command" != *"$SERVER_BIN"* ]]; then
      echo "llama-server exited during startup. Recent log output:" >&2
      tail -n 30 "$LOG_FILE" >&2 || true
      clear_pid_file
      return 1
    fi
    sleep 1
  done

  echo "llama-server is still starting (PID $pid); check its log: $LOG_FILE"
}

stop_server() {
  local pid command i
  if ! pid="$(get_running_pid)"; then
    clear_pid_file
    echo "llama-server is not running."
    return 0
  fi

  echo "Stopping llama-server (PID $pid)..."
  kill -TERM "$pid"
  for ((i = 0; i < 40; i++)); do
    if ! kill -0 "$pid" 2>/dev/null; then
      clear_pid_file
      echo "llama-server stopped."
      return 0
    fi
    command="$(ps -p "$pid" -o command= 2>/dev/null || true)"
    if [[ "$command" != *"$SERVER_BIN"* ]]; then
      clear_pid_file
      echo "llama-server stopped."
      return 0
    fi
    sleep 0.25
  done

  echo "llama-server did not stop after SIGTERM; sending SIGKILL."
  kill -KILL "$pid" 2>/dev/null || true
  clear_pid_file
}

status_server() {
  local pid
  if pid="$(get_running_pid)"; then
    if curl --silent --fail --max-time 2 http://127.0.0.1:8080/health >/dev/null 2>&1; then
      echo "llama-server is ready (PID $pid) at http://127.0.0.1:8080"
    else
      echo "llama-server is running but not ready yet (PID $pid). Check: $LOG_FILE"
    fi
  else
    echo "llama-server is not running."
    return 1
  fi
}

case "${1:-}" in
  start|restart)
    [[ $# -le 3 ]] || { usage; exit 2; }
    slots=${MINISERVE_SLOTS:-1}
    case "$slots" in 1|2|4) ;; *) usage; exit 2 ;; esac
    quant=${3-Q4_K_M}
    case "$quant" in Q4_K_M|Q8_0) ;; *) usage; exit 2 ;; esac
    model="ggml-org/Qwen3-1.7B-GGUF:$quant"
    case "${2-metal}" in
      cpu) device=none; layers=0 ;;
      metal) device=MTL0; layers=all ;;
      *) usage; exit 2 ;;
    esac
    ;;
  *) [[ $# -eq 1 ]] || { usage; exit 2; } ;;
esac

case "${1:-}" in
  start) start_server ;;
  stop) stop_server ;;
  status) status_server ;;
  restart) stop_server; start_server ;;
  *) usage; exit 2 ;;
esac
