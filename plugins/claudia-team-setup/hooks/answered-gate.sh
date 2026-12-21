#!/usr/bin/env bash
# PreToolUse/PostToolUse hook: no redundant build or green-light question (see answered-gate.py).
# Finds a Python and hands over to answered-gate.py. Always exits 0; a missing Python lets the call through.
# A shell command that names no hub.py and no hub-chat.sh ends here, so no Python starts on every shell call (P202).
# It is read as the gate reads it: continuations (JSON `\\\n`) joined, quotes and backslashes dropped, any case (P202).
# Only a Python 3 is used; an older `python` counts as none (P202).
in="$(cat)"
flat="$(printf '%s' "$in" | sed -e 's/\\\\\\r\\n//g' -e 's/\\\\\\n//g' | tr -d '\\"'"'" | tr '[:upper:]' '[:lower:]')"
if [[ "$flat" != *hub.py* && "$flat" != *hub-chat.sh* ]] && printf '%s' "$in" | grep -Eq '"tool_name"[[:space:]]*:[[:space:]]*"(Bash|PowerShell|Monitor)"'; then
  exit 0
fi
dir="$(cd "$(dirname "$0")" && pwd)"
for py in python python3 py; do
  if command -v "$py" >/dev/null 2>&1 && [ "$("$py" -c 'import sys; print(sys.version_info[0])' </dev/null 2>/dev/null)" = 3 ]; then
    printf '%s' "$in" | "$py" -I -B "$dir/answered-gate.py" || true
    exit 0
  fi
done
exit 0
