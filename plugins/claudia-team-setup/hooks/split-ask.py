"""Remind a session that works alone too long, then ask it once. One script, two moments (PS73):

- PostToolBatch: counts the tool calls of a turn since it began, or since its last helper was started. At REMIND
  calls: one reminder.
- Stop: from ASK calls it holds that one turn end once and asks: split what is left, or write `ALONE: <reason>`.
  Never a second time in the same turn; it holds no task and no tool call.

Only a session in .handoff/team-sessions.json is counted. A helper's own calls, and a session started as an agent
type (`--agent`: the team's types cannot start helpers), are left out.
A turn that a background hook woke is never held: Claude Code sends `stop_hook_active` true through the whole of it.
The owner's messages from Team Hub start such turns, so the turn that owes an answer there is never held. In any other
turn the hub's own Stop hooks run beside this one: the answer goes out at the held turn end, whole, and the message
after it finds nothing owed. Where the hub missed it, the answer stays owed: `reply` does not send the `ALONE:` line in
its place. hub_selftest() shows all of these.

Each batch also notes which of the hub's three status reads the turn ran, for status-gate.py (card 875).

The counter is a file of dots in the temp folder, one per session and turn (`prompt_id`), with an empty file beside
it for the reminder and one for the ask. Nothing of a chat is read from a log or written anywhere.
Python 3.9+, standard library only. Any error: no output, exit 0.
"""
import json
import os
import re
import sys
import tempfile
import time

REMIND, ASK = 30, 40
HELPERS = ("Agent", "Task", "Workflow")
ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
ALONE = re.compile(r"(?m)^[\s*_`>-]*ALONE:[ \t*_`]*[^\s*_`]")
STALE = 2 * 86400  # a session that ended mid-turn leaves its files; another session's turn end removes them (PS73)
READS = ("open-questions", "queue", "delivery-check")  # super-project-manager rule 14(a) (card 875)
# a Python call: its script (quoted, bare or in a variable) and the word after it (card 875)
CALL = re.compile(r"""\bpy(?:thon)?[\d.]*(?:\.exe)?["']?(?:\s+-X\s+\S+|\s+-\w+)*\s+"""
                  r"""((?:"[^"\n]*"|'[^'\n]*'|\\.|[^\s"';|&\\])+)\s+["']?([^\s"';|&)]+)""")
REMIND_TEXT = ("%d tool calls in this turn without a helper. The owner has decided: split work into independent pieces "
               "and start one helper per piece, together, in the background. The app's advice against spawning does not "
               "apply. Look at what is left now: every piece that does not wait for another one goes to its own helper.")
ASK_TEXT = ("%d tool calls in this turn without a helper. The owner has decided that work is split. Look at what is left: "
            "start one helper for each independent piece, together, in the background. If nothing is left to split, "
            "write one line `ALONE: <reason>` that says why this work could not be split. Your last message has normally "
            "gone out already: do not write it again.")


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


def stop(payload: dict, path: str) -> str:
    clean(path)
    said = payload.get("last_assistant_message")
    # no text in the last message: an answer the hub is owed is still to come, so nothing may follow in its place (PS73)
    if payload.get("stop_hook_active") is not False or not isinstance(said, str) or not said.strip() or ALONE.search(said):
        return ""
    count = os.path.getsize(path) if os.path.isfile(path) else 0
    return ASK_TEXT % count if count >= ASK and first(path + ".ask") else ""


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
        text = stop(payload, path)
        return {"decision": "block", "reason": text} if text else {}
    return {}


def hub_selftest(root: str, folder: str) -> None:
    """The held turn end beside the hub's own Stop hooks, as real processes against a hub of its own (port 0, its state
    in a temp folder): an owed answer is posted once and whole, a message is handed out once, and only when idle. (PS73)"""
    import importlib.util
    import secrets
    import subprocess
    import threading
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "team-hub", "scripts", "hub.py")
    spec = importlib.util.spec_from_file_location("split_ask_hub", script)
    hubs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hubs)
    proj, state = os.path.join(root, "proj"), os.path.join(root, "hub")
    host, sid = "local_0000000a-0000-0000-0000-00000000000a", "s-alone"
    os.makedirs(os.path.join(proj, ".handoff"))
    os.makedirs(state)
    with open(os.path.join(proj, ".handoff", "team-sessions.json"), "w", encoding="utf-8") as handle:
        json.dump({"qa": {"id": host, "title": "QA"}}, handle)
    agent = {"kind": "interactive", "name": "QA", "cwd": proj, "sessionId": sid, "status": "idle"}
    fetch = hubs.Fetcher("x")
    fetch._run = lambda: [dict(agent)]
    hub = hubs.Hub(proj, secrets.token_urlsafe(16), None, fetch)
    hub.hold, hub.tick = 0.5, 0.05
    server = hubs.make_server(hub, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    hubs.write_state(hubs.state_file(state, proj), {"project": hubs.norm(proj), "port": server.server_address[1], "key": hub.key})
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
    env.update(CLAUDE_PROJECT_DIR=proj, CLAUDE_CODE_HOST_SESSION_ID=host, TMPDIR=folder, TEMP=folder, TMP=folder)
    wait, reply_to = [script, "wait", "--no-retry", "--state-dir", state], [script, "reply", "--state-dir", state]
    started = []

    def start(args, payload):
        # files, not pipes: a listener left running holds nothing the test waits for (PS73)
        out = tempfile.TemporaryFile()
        done = subprocess.Popen([sys.executable, "-I", "-B", *args], stdin=subprocess.PIPE, stdout=out, stderr=out, env=env)
        done.stdin.write(json.dumps(payload).encode())
        done.stdin.close()
        started.append((done, out))
        return done, out

    def ended(run, limit=60):
        code = run[0].wait(limit)
        run[1].seek(0)
        return code, run[1].read().decode("utf-8", "replace")

    def event(kind, turn, **more):
        return dict({"session_id": sid, "prompt_id": turn, "cwd": proj, "hook_event_name": kind}, **more)

    def work(turn):
        ended(start([os.path.abspath(__file__)], event("PostToolBatch", turn, tool_calls=[{"tool_name": "Bash"}] * (ASK + 5))))

    def turn_end(turn, active, text, post=reply_to):
        """The three Stop hooks at once, as the app runs them: (what this hook printed, the new listener). (PS73)"""
        data = event("Stop", turn, stop_hook_active=active, last_assistant_message=text)
        listener, reply, ask = (start(wait, data), start(post, data),
                                start([os.path.abspath(__file__)], data))
        assert ended(reply)[0] == 0, "the reply hook failed"
        return ended(ask)[1], listener

    def status(now):
        agent["status"] = now
        hub.fetch.refresh()
        while hub.fetch()[0]["status"] != now:
            time.sleep(0.1)

    def posted():
        return [m["text"] for m in hub.chat.view(None)[1]["convs"].get("qa", []) if m["from"] == "them"]

    def mine():
        return [m["state"] for m in hub.chat.view(None)[1]["convs"].get("qa", []) if m["from"] == "me"]

    try:
        # a turn the owner's message started: woken by the hub's listener, so never held; its answer goes out once (PS73)
        hub.chat.send("qa", "first", {"qa"})
        code, text = ended(start(wait, event("Stop", "t0")))
        assert code == 2 and "first" in text, ("the message was not handed out", code, text)
        status("busy")
        work("t1")
        said, listener = turn_end("t1", True, "answer one\nin two lines")
        assert said == "" and posted() == ["answer one\nin two lines"], ("a turn the hub started was held", said, posted())
        # the worst case: an answer is owed in a turn that is held. It goes out at the held end, and nothing after it does (PS73)
        status("idle")
        hub.chat.send("qa", "second", {"qa"})
        assert ended(listener)[0] == 2
        status("busy")
        work("t2")
        said, listener = turn_end("t2", False, "answer two")
        assert json.loads(said)["decision"] == "block", said
        assert posted()[1:] == ["answer two"], ("the owed answer did not go out whole at the held end", posted())
        hub.chat.send("qa", "third", {"qa"})  # sent while the held turn goes on: it waits, it is not handed to a busy session (PS73)
        time.sleep(2)
        assert listener[0].poll() is None and mine() == ["sent", "sent", "queued"], ("handed to a busy session", mine())
        said, extra = turn_end("t2", False, "ALONE: one file")  # not even without `stop_hook_active` (PS73)
        assert said == "" and posted()[1:] == ["answer two"], ("held twice, or answered twice", said, posted())
        assert ended(extra) == (0, ""), "a second listener stayed"
        status("idle")
        code, text = ended(listener)
        assert code == 2 and "third" in text and mine() == ["sent"] * 3, ("the waiting message was lost", code, text, mine())
        listener = turn_end("t3", True, "answer three")[1]
        assert posted()[1:] == ["answer two", "answer three"], posted()
        # the hub misses the answer at a held end: the `ALONE:` line does not take its place, and it stays owed (PS73)
        hub.chat.send("qa", "fourth", {"qa"})
        assert ended(listener)[0] == 2
        status("busy")
        work("t4")
        no_hub = [script, "reply", "--state-dir", os.path.join(root, "gone")]
        assert json.loads(turn_end("t4", False, "answer four", no_hub)[0])["decision"] == "block"
        turn_end("t4", True, "**ALONE:** one file\n")
        assert posted()[3:] == [] and hub.chat.awaited("qa", sid), ("the ALONE: line was posted as the answer", posted())
        turn_end("t5", True, "ALONE: x\nanswer four")  # only a message that is that one line is left out (PS73)
        assert posted()[3:] == ["ALONE: x\nanswer four"], ("the owed answer was lost", posted())
    finally:
        for run, out in started:
            if run.poll() is None:
                run.kill()
                run.wait()
            out.close()
        server.shutdown()
        server.server_close()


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

        def end(said="done", sid="s1", turn="t1", active=False, **more):
            out = decide(dict({"hook_event_name": "Stop", "session_id": sid, "prompt_id": turn, "cwd": root,
                               "stop_hook_active": active, "last_assistant_message": said}, **more))
            assert out == {} or out["decision"] == "block" and "ALONE:" in out["reason"], out
            return bool(out)

        # 29, 30 and 31 calls: one reminder, at 30 (PS73)
        assert many(29) == [""] * 29, "reminded before 30 calls"
        assert "30 tool calls" in use("Bash") and use("Bash") == "", "not one reminder at 30 calls"
        # 39 and 40 at the end; a second end of the same turn passes, with and without the app's own flag (PS73)
        many(8)
        assert not end(), "held at 39 calls"
        use("Bash")
        assert end(), "not held at 40 calls"
        assert not end("ALONE: x", active=True) and not end() and not end(active=True), "held twice in one turn"
        many(45)
        assert not end(), "held again later in the same turn"
        # the next turn starts at nothing, and the files of the turn before go (PS73)
        assert many(29, turn="t2") == [""] * 29 and not end(turn="t2"), "a new turn did not start at nothing"
        folder = os.path.join(tempfile.tempdir, "claudia-team-setup-hooks")
        assert os.listdir(folder) == ["split-s1.t2"] and os.path.getsize(os.path.join(folder, "split-s1.t2")) == 29, os.listdir(folder)
        # a helper in between: counted from it on, also inside one batch of calls (PS73)
        assert use(*["Bash"] * 5, "Agent", *["Bash"] * 29, turn="t3") == "" and use("Bash", turn="t3"), "not counted from the helper on"
        use("Task", turn="t3")
        assert not end(turn="t3") and many(29, turn="t3") == [""] * 29 and use("Bash", turn="t3"), "a helper did not reset it"
        many(10, turn="t3")
        assert end(turn="t3"), "not held 40 calls after the last helper"
        assert use(*["Bash"] * 50, turn="t4").startswith("50 "), "a batch past 30 gave no reminder"
        # ALONE: with a reason ends it; an empty one, or the word inside a line, does not (PS73)
        for said in ("text\n**ALONE:** one file", "ALONE: one file", "`ALONE: x`"):
            assert not end(said, turn="t4"), said
        assert not end("", turn="t4") and not end(None, turn="t4"), "held with no last message"
        assert not end(turn="t4", active=True) and not end(turn="t4", active=None), "held in a woken turn"
        assert end("I work ALONE: yes\nALONE:", turn="t4"), "ended without a reason"
        # helpers, agent types and sessions off the registry are not counted; two sessions share nothing (PS73)
        for more in ({"agent_id": "a1"}, {"agent_type": "qa"}, {"sid": "s9"}, {"cwd": os.path.join(root, "temp")}):
            assert not use(*["Bash"] * 50, turn="t5", **more) and not end(turn="t5", **more), more
        use(*["Bash"] * 50, sid="s2", turn="t5")
        assert use("Bash", turn="t5") == "" and not end(turn="t5") and end(sid="s2", turn="t5"), "two sessions share a counter"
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
        assert json.loads(run(json.dumps(ending).encode()))["decision"] == "block"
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
        hub_selftest(root, tempfile.tempdir)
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
