#!/usr/bin/env bash
# PreToolUse/PostToolUse hook: no redundant build or green-light question (see answered-gate.py).
# Finds a Python and hands over to answered-gate.py. Always exits 0; a missing Python lets the call through.
# A shell command that names no hub.py ends here, so no Python starts on every shell call (P202).
in="$(cat)"
if [[ "$in" != *hub.py* ]] && printf '%s' "$in" | grep -Eq '"tool_name"[[:space:]]*:[[:space:]]*"(Bash|PowerShell|Monitor)"'; then
  exit 0
fi
dir="$(cd "$(dirname "$0")" && pwd)"
for py in python python3 py; do
  if command -v "$py" >/dev/null 2>&1 && "$py" -c "import sys" </dev/null >/dev/null 2>&1; then
    printf '%s' "$in" | "$py" -I -B "$dir/answered-gate.py" || true
    exit 0
  fi
done
exit 0
