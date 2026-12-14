---
name: team-hub
description: A small local page listing the team's sessions with their status, a task board and a chat, where a session can queue a question for the owner. Use when a session asks the owner through the hub, adds a card note, or runs the hub's session hooks.
disable-model-invocation: true
---

# Team hub

`scripts/hub.py` (Python 3.9+, standard library only) serves a local page on 127.0.0.1, guarded by a random key that
changes on every start, with the team's sessions and their status, a task board and a chat. `ask` queues one question
for the owner from stdin, one open question per session (exit 0 queued, 1 not queued, 3 another of yours is still
open); on exit 1, for example when the hub is not running, ask the question in your own session instead. `note <n>`
adds one line from stdin to card n's updates, `wait` and `reply` are the session's hooks (wait for a message, send the
turn's answer back), and `selftest` prints "hub selftest ok". Only the session itself asks through the hub; a
sub-agent returns its question to the session that ran it. Never print or paste the hub key.
