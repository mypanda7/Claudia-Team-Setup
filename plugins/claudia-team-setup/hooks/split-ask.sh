#!/usr/bin/env bash
# PostToolBatch and Stop hook: remind a session that works alone too long, then ask once (see split-ask.py).
# Always exits 0, so no tool call and no turn end depends on it; a missing Python 3 does nothing (PS73).
# No `python -c` try first and no `dirname`: each is one more process on every call. A Python that cannot run the
# script fails before it reads the input, so the next one still gets it (PS73).
for py in python python3 py; do
  command -v "$py" >/dev/null 2>&1 && "$py" -I -S -B "${0%/*}/split-ask.py" 2>/dev/null && exit 0
done
exit 0
