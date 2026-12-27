#!/usr/bin/env bash
# PreToolUse hook: a whole-drive scan is refused (see scan-gate.py) (card 839),
# marshal's shell takes only reads (card 850), and a sub-agent's way to a secret is shut (card 911),
# and a package install through a linked package folder is refused (card 916).
# Finds a Python and hands over to scan-gate.py. Always exits 0; a missing Python lets the call through.
dir="$(cd "$(dirname "$0")" && pwd)"
for py in python python3 py; do
  if command -v "$py" >/dev/null 2>&1 && "$py" -c "import sys" >/dev/null 2>&1; then
    "$py" "$dir/scan-gate.py" || true
    exit 0
  fi
done
exit 0
