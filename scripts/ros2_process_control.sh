#!/usr/bin/env bash
# Source in an isolated CI shell. Each spawned process owns a session/process group.
# TERM requests graceful shutdown; KILL is a last resort and remains a failure.
# In containers, an unreaped zombie can keep kill -0 successful after all work ends.
# Never mistake zombie-only groups for live processes that can still write artifacts.
ros_group_has_live_members() {
  local pid="$1" snapshot
  if snapshot=$(ps -eo pgid=,stat= 2>/dev/null); then
    awk -v target="$pid" '$1 == target && $2 !~ /^[ZX]/ { live=1 } END { exit !live }' <<<"$snapshot"
  else
    # Without a trustworthy process snapshot, retain the conservative old check.
    kill -0 -- "-$pid" 2>/dev/null
  fi
}

stop_ros_group() {
  local pid="$1" limit="${2:-20}" deadline
  if [[ ! "$pid" =~ ^[1-9][0-9]*$ || ! "$limit" =~ ^[0-9]+$ ]]; then return 2; fi
  if ros_group_has_live_members "$pid"; then
    kill -TERM -- "-$pid" 2>/dev/null || true
    deadline=$((SECONDS + limit))
    while ros_group_has_live_members "$pid" && ((SECONDS < deadline)); do
      sleep .2
    done
    if ros_group_has_live_members "$pid"; then
      echo "Process group $pid did not stop gracefully; remaining members:" >&2
      ps -eo pid=,ppid=,pgid=,stat=,comm= 2>/dev/null | awk -v target="$pid" '$3 == target' >&2 || true
      kill -KILL -- "-$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
      return 124
    fi
  fi
  # Preserve the actual leader exit status (including abnormal exit).
  wait "$pid"
}
