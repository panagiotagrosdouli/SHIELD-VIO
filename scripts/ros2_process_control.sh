#!/usr/bin/env bash
# Source in an isolated CI shell. Each spawned process owns a session/process group.
# TERM requests graceful shutdown; KILL is a last resort and remains a failure.
stop_ros_group() {
  local pid="$1" limit="${2:-20}" deadline
  if [[ ! "$pid" =~ ^[1-9][0-9]*$ ]]; then return 2; fi
  if kill -0 -- "-$pid" 2>/dev/null; then
    kill -TERM -- "-$pid" 2>/dev/null || true
    deadline=$((SECONDS + limit))
    while kill -0 -- "-$pid" 2>/dev/null && ((SECONDS < deadline)); do
      sleep .2
    done
    if kill -0 -- "-$pid" 2>/dev/null; then
      echo "Process group $pid did not stop gracefully" >&2
      kill -KILL -- "-$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
      return 124
    fi
  fi
  wait "$pid"
}
