#!/usr/bin/env bash
# Team Hub chat hooks (P202): `wait` (SessionStart), `wait --no-retry` (SessionStart after a clear, Stop), `reply` (Stop),
# `attention` (Notification, PermissionDenied, card 1024): a box waits for the owner. In the background, nothing back, so it decides nothing.
# Runs the plugin's own hub.py, found from this script's folder, never a copy the project supplies (P202).
# The hook never blocks: no hub.py or no Python 3 (an older `python` counts as none) -> exit 0 (P202).
# Before `reply` posts, status-gate.py may hold a status answer back; when it says nothing, or fails, the answer goes out (card 875).
# `wait` passes hub.py's exit code on: 2 wakes the session (P202).
# (card 884) `wait` starts through hub_wait.py, which imports hub.py (less memory, cached bytecode); without that file, the direct start.
root="$(cd "$(dirname "$0")/.." && pwd)"
hub="$root/skills/team-hub/scripts/hub.py"
load="$root/skills/team-hub/scripts/hub_wait.py"
[ -f "$hub" ] || exit 0
for py in python python3 py; do
  if command -v "$py" >/dev/null 2>&1 && [ "$("$py" -c 'import sys; print(sys.version_info[0])' </dev/null 2>/dev/null)" = 3 ]; then
    if [ "$1" = reply ]; then
      in="$(cat)"
      held="$(printf '%s' "$in" | "$py" -I -B "$root/hooks/status-gate.py" 2>/dev/null)" && [ -n "$held" ] && printf '%s\n' "$held" && exit 0
      printf '%s' "$in" | "$py" -I -B "$hub" "$@"
      exit
    fi
    if [ "${1:-}" = wait ] && [ -f "$load" ]; then exec "$py" -I "$load" "$hub" "$@"; fi  # no -B: the cache is wanted
    exec "$py" -I -B "$hub" "$@"
  fi
done
exit 0
