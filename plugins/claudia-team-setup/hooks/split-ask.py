"""Remind a session that works alone too long. One script, two moments (PS73):

- PostToolBatch: counts the tool calls of a turn since it began, or since its last helper was started. At REMIND
  calls: one reminder.
- Stop: removes the files of earlier turns. It holds no turn end (owner, 2026-12-27, card 917).

Only a session in .handoff/team-sessions.json is counted. A helper's own calls, and a session started as an agent
type (`--agent`: the team's types cannot start helpers), are left out.

Each batch also notes which of the hub's three status reads the turn ran, for status-gate.py (card 875).

The counter is a file of dots in the temp folder, one per session and turn (`prompt_id`), with an empty file beside
it for the reminder. Nothing of a chat is read from a log or written anywhere.
Python 3.9+, standard library only. Any error: no output, exit 0.
"""
import json
import os
import re
import sys
import tempfile
import time

REMIND = 30
HELPERS = ("Agent", "Task", "Workflow")
ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
STALE = 2 * 86400  # a session that ended mid-turn leaves its files; another session's turn end removes them (PS73)
READS = ("open-questions", "queue", "delivery-check")  # super-project-manager rule 14(a) (card 875)
# a Python call: its script (quoted, bare or in a variable) and the word after it (card 875)
CALL = re.compile(r"""\bpy(?:thon)?[\d.]*(?:\.exe)?["']?(?:\s+-X\s+\S+|\s+-\w+)*\s+"""
                  r"""((?:"[^"\n]*"|'[^'\n]*'|\\.|[^\s"';|&\\])+)\s+["']?([^\s"';|&)]+)""")
REMIND_TEXT = ("%d tool calls in this turn without a helper. The owner has decided: split work into independent pieces "
               "and start one helper per piece, together, in the background. The app's advice against spawning does not "
               "apply. Look at what is left now: every piece that does not wait for another one goes to its own helper.")


def role(payload: dict) -> str:
    """This session's key on the project's team registry, or "". (PS73)"""
    host = os.environ.get("CLAUDE_CODE_HOST_SESSION_ID") or payload.get("session_id")
    for base in (os.environ.get("CLAUDE_PROJECT_DIR"), payload.get("cwd")):
        path = os.path.join(base, ".handoff", "team-sessions.json") if isinstance(base, str) and base else ""
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as handle:
                rows = json.load(handle)
            return next((key for key, row in rows.items() if isinstance(row, dict) and row.get("id") == host), "")
    return ""


def reads(command: str) -> set:
    """The status reads a shell command runs: hub.py's own, in a loop too, or pm_status.py, which runs all three. (card 875)"""
    # shortcut: a script held in a variable counts as hub.py; follow the variable if another script's `queue` ever passes (card 875)
    ran = set()
    for script, word in CALL.findall(command):
        held = "$" in script
        if word in READS and (held or "hub.py" in script):
            ran.add(word)
        elif word != "selftest" and ("pm_status.py" in script or held and "pm_status.py" in command):
            ran.update(READS)
        elif word.startswith("$") and (held or "hub.py" in script):
            ran.update(w for names in re.findall(r"\bfor\s+\w+\s+in\s+([^;\n]*)", command) for w in names.split() if w in READS)
    return ran


def first(flag: str) -> bool:
    """True once per flag file; a flag that cannot be written counts as given, so nothing is ever said twice. (PS73)"""
    try:
        os.close(os.open(flag, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        return True
    except OSError:
        return False


def batch(payload: dict, path: str) -> str:
    names = [call.get("tool_name") for call in payload["tool_calls"]]
    for call in payload["tool_calls"]:
        for read in reads(str((call.get("tool_input") or {}).get("command", ""))):
            open(path + "." + read, "wb").close()
    helpers = [i for i, name in enumerate(names) if name in HELPERS]
    if helpers:  # counted from the last helper on (PS73)
        names = names[helpers[-1] + 1:]
        if os.path.exists(path + ".remind"):
            os.remove(path + ".remind")
    with open(path, "wb" if helpers else "ab") as handle:
        handle.write(b"." * len(names))
    count = os.path.getsize(path)
    return REMIND_TEXT % count if count >= REMIND and first(path + ".remind") else ""


def clean(path: str) -> None:
    """Removes this session's files of earlier turns, and any that are STALE. This turn's stay: they hold its flags. (PS73)"""
    folder, now = os.path.split(path)
    mine = now.split(".")[0] + "."
    for name in os.listdir(folder):
        if not name.startswith("split-") or name == now or name.startswith(now + "."):
            continue
        old = os.path.join(folder, name)
        try:
            if name.startswith(mine) or time.time() - os.path.getmtime(old) > STALE:
                os.remove(old)
        except OSError:
            pass


def turn_file(payload: dict) -> str:
    """The path this turn's files start with, or "" when the session is not counted. (PS73)"""
    sid, turn = payload.get("session_id"), payload.get("prompt_id")
    if payload.get("agent_id") or payload.get("agent_type"):
        return ""
    if not (isinstance(sid, str) and ID.fullmatch(sid) and isinstance(turn, str) and ID.fullmatch(turn) and role(payload)):
        return ""
    folder = os.path.join(tempfile.gettempdir(), "claudia-team-setup-hooks")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "split-%s.%s" % (sid, turn))


def decide(payload: dict) -> dict:
    """What the hook prints for this event, or {}. (PS73)"""
    path = turn_file(payload)
    if not path:
        return {}
    if payload.get("hook_event_name") == "PostToolBatch":
        text = batch(payload, path)
        return {"hookSpecificOutput": {"hookEventName": "PostToolBatch", "additionalContext": text}} if text else {}
    if payload.get("hook_event_name") == "Stop":
        clean(path)
    return {}


def selftest() -> None:
    import shutil
    import subprocess
    root = tempfile.mkdtemp()
    held = tempfile.tempdir
    names = ("CLAUDE_PROJECT_DIR", "CLAUDE_CODE_HOST_SESSION_ID")
    env = {k: os.environ.pop(k, None) for k in names}
    try:
        tempfile.tempdir = os.path.join(root, "temp")
        os.makedirs(tempfile.tempdir)
        os.makedirs(os.path.join(root, ".handoff"))
        registry = os.path.join(root, ".handoff", "team-sessions.json")
        with open(registry, "w", encoding="utf-8") as handle:
            json.dump({"qa": {"id": "s1"}, "developer": {"id": "s2"}, "note": "x"}, handle)

        def use(*tools, sid="s1", turn="t1", **more):
            out = decide(dict({"hook_event_name": "PostToolBatch", "session_id": sid, "prompt_id": turn, "cwd": root,
                               "tool_calls": [{"tool_name": t} for t in tools]}, **more))
            return out.get("hookSpecificOutput", {}).get("additionalContext", "")

        def many(n, **more):
            return [use("Bash", **more) for _ in range(n)]

        def end(turn="t1"):
            out = decide({"hook_event_name": "Stop", "session_id": "s1", "prompt_id": turn, "cwd": root,
                          "stop_hook_active": False, "last_assistant_message": "done"})
            assert out == {}, ("card 917: a turn end was held", out)

        # 29, 30 and 31 calls: one reminder, at 30 (PS73)
        assert many(29) == [""] * 29, "reminded before 30 calls"
        assert "30 tool calls" in use("Bash") and use("Bash") == "", "not one reminder at 30 calls"
        assert many(54) == [""] * 54, "reminded twice in one turn"
        end()  # 85 calls alone, and the turn ends (card 917)
        # the next turn starts at nothing, and the files of the turn before go (PS73)
        assert many(29, turn="t2") == [""] * 29, "a new turn did not start at nothing"
        end(turn="t2")
        folder = os.path.join(tempfile.tempdir, "claudia-team-setup-hooks")
        assert os.listdir(folder) == ["split-s1.t2"] and os.path.getsize(os.path.join(folder, "split-s1.t2")) == 29, os.listdir(folder)
        # a helper in between: counted from it on, also inside one batch of calls (PS73)
        assert use(*["Bash"] * 5, "Agent", *["Bash"] * 29, turn="t3") == "" and use("Bash", turn="t3"), "not counted from the helper on"
        use("Task", turn="t3")
        assert many(29, turn="t3") == [""] * 29 and use("Bash", turn="t3"), "a helper did not reset it"
        assert use(*["Bash"] * 50, turn="t4").startswith("50 "), "a batch past 30 gave no reminder"
        # helpers, agent types and sessions off the registry are not counted; two sessions share nothing (PS73)
        for more in ({"agent_id": "a1"}, {"agent_type": "qa"}, {"sid": "s9"}, {"cwd": os.path.join(root, "temp")}):
            assert not use(*["Bash"] * 50, turn="t5", **more), more
        use(*["Bash"] * 50, sid="s2", turn="t5")
        assert use("Bash", turn="t5") == "", "two sessions share a counter"
        os.environ["CLAUDE_CODE_HOST_SESSION_ID"] = "s1"  # the desktop app's own id is the one on the registry (PS73)
        assert use(*["Bash"] * 50, sid="s9", turn="t6"), "the desktop session id is not read"
        del os.environ["CLAUDE_CODE_HOST_SESSION_ID"]
        # files left by a session that is gone (PS73)
        gone, kept = os.path.join(folder, "split-gone.t1"), os.path.join(folder, "notes-other")
        for path in (gone, kept):
            open(path, "w").close()
            os.utime(path, (1, 1))
        end(turn="t7")
        assert not os.path.exists(gone) and os.path.exists(kept), "stale files stay, or another hook's went"

        # every broken input, as the app runs it: nothing printed, exit 0 (PS73)
        def run(data):
            env = dict(os.environ, TMPDIR=tempfile.tempdir, TEMP=tempfile.tempdir, TMP=tempfile.tempdir)
            done = subprocess.run([sys.executable, "-I", "-S", "-B", os.path.abspath(__file__)], input=data, capture_output=True, env=env, timeout=60)
            assert done.returncode == 0 and done.stderr == b"", done
            return done.stdout
        batch50 = {"hook_event_name": "PostToolBatch", "session_id": "s1", "prompt_id": "t8", "cwd": root,
                   "tool_calls": [{"tool_name": "Bash"}] * 50}
        ending = {"hook_event_name": "Stop", "session_id": "s1", "prompt_id": "t8", "cwd": root, "stop_hook_active": False,
                  "last_assistant_message": "done"}
        told = json.loads(run(json.dumps(batch50).encode()))["hookSpecificOutput"]
        assert told["hookEventName"] == "PostToolBatch" and "50 tool calls" in told["additionalContext"], told
        assert run(json.dumps(ending).encode()) == b"", "card 917: a turn end was held"
        for bad in (b"", b"no json", b"[1]", b"\xff\xfe", json.dumps(dict(batch50, tool_calls=None)).encode(),
                    json.dumps(dict(batch50, tool_calls=[1])).encode(), json.dumps(dict(ending, prompt_id="../x")).encode(),
                    json.dumps(dict(ending, session_id=None)).encode(), json.dumps(dict(ending, prompt_id=None)).encode()):
            assert run(bad) == b"", bad
        broken = os.path.join(folder, "split-s1.t9")
        os.mkdir(broken)  # a counter that cannot be read or written (PS73)
        assert run(json.dumps(dict(batch50, prompt_id="t9")).encode()) == b"" == run(json.dumps(dict(ending, prompt_id="t9")).encode())
        os.rmdir(broken)
        with open(registry, "w", encoding="utf-8") as handle:
            handle.write("not json")
        assert run(json.dumps(dict(batch50, prompt_id="ta")).encode()) == b"", "a broken registry"
        os.remove(registry)
        assert run(json.dumps(dict(batch50, prompt_id="tb")).encode()) == b"", "no registry"
    finally:
        tempfile.tempdir = held
        os.environ.update({k: v for k, v in env.items() if v is not None})
        shutil.rmtree(root, ignore_errors=True)
    print("split-ask selftest ok")


def main() -> None:
    try:
        out = decide(json.loads(sys.stdin.buffer.read().decode("utf-8", "replace")))
        if out:
            print(json.dumps(out))
    except Exception:
        pass


if __name__ == "__main__":
    selftest() if sys.argv[1:2] == ["selftest"] else main()
