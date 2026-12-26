"""Status gate: a status answer goes to the chat page only after a fresh look in the same turn (card 875).

`hub-chat.sh reply` (Stop) runs this before hub.py posts the turn's last message. In the Project Manager's session a
message that reads as a status answer is held back, once per turn, when the turn did not run the three reads of
super-project-manager rule 14(a): the turn end is held, nothing is posted, and the answer stays owed. split-ask.py notes
the reads after each batch of tool calls. A read counts when it was run, also when it failed: rule 14(e) words that case.
A status answer has the closing line of rule 14(d) or one of a few phrases; other wording is not seen, and one of those
phrases in another answer can hold it once. What the session's own window already shows is not taken back.
Python 3.9+, standard library only. Any error: no output, exit 0, and the answer goes out.
"""
import importlib.util
import json
import os
import re
import sys

STATUS = re.compile(r"(?i)\bnext step is with\b|\bopen questions?\b|\bpush words?\b|\bwait(?:s|ing)? (?:for|on) you\b"
                    r"|\bquestions? for you\b|\bin its own window\b|\bnot picked up\b|\b(?:still held|held for)\b")
HOLD = ("Status gate: this status answer was NOT posted to the chat page, because this turn has no fresh look "
        "(super-project-manager rule 14). Missing here: %s. Run them now yourself, not through a helper (pm_status.py runs all "
        "three), correct the answer, then write the WHOLE answer again: only your next message is posted. This holds "
        "whatever another hook says about your last message being out. It is held once per turn.")


def decide(payload: dict) -> dict:
    """What the Stop hook prints to hold the turn end, or {} to let the answer go out. (card 875)"""
    said = payload.get("last_assistant_message")
    if payload.get("hook_event_name") != "Stop" or not isinstance(said, str) or not STATUS.search(said):
        return {}
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "split-ask.py")
    spec = importlib.util.spec_from_file_location("split_ask", path)
    split = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(split)
    turn = split.turn_file(payload)
    if not turn or split.role(payload) != "project-manager":
        return {}
    missing = [read for read in split.READS if not os.path.exists(turn + "." + read)]
    if not missing or not split.first(turn + ".status"):
        return {}
    return {"decision": "block", "reason": HOLD % ", ".join(missing)}


def selftest() -> None:
    """The real hook scripts through bash, with a stand-in hub.py that only keeps what it is asked to post. (card 875)"""
    import shutil
    import subprocess
    import tempfile
    here, root = os.path.dirname(os.path.abspath(__file__)), tempfile.mkdtemp()
    git = shutil.which("git")  # on Windows a plain `bash` can be WSL's
    beside = os.path.join(os.path.dirname(os.path.dirname(git)), "bin", "bash.exe") if git and os.name == "nt" else ""
    bash = beside if os.path.isfile(beside) else "bash"
    try:
        hooks, scripts = os.path.join(root, "plug", "hooks"), os.path.join(root, "plug", "skills", "team-hub", "scripts")
        temp, proj = os.path.join(root, "temp"), os.path.join(root, "proj")
        for folder in (hooks, scripts, temp, os.path.join(proj, ".handoff")):
            os.makedirs(folder)
        for name in ("hub-chat.sh", "split-ask.sh", "split-ask.py", "status-gate.py"):
            shutil.copy(os.path.join(here, name), hooks)
        out = os.path.join(root, "posted")
        with open(os.path.join(scripts, "hub.py"), "w", encoding="utf-8") as handle:
            handle.write("import json, sys\nsaid = json.loads(sys.stdin.buffer.read())['last_assistant_message']\n"
                         "open(%r, 'a', encoding='utf-8').write(sys.argv[1] + ':' + said + '|')\n" % out)
        with open(os.path.join(proj, ".handoff", "team-sessions.json"), "w", encoding="utf-8") as handle:
            json.dump({"project-manager": {"id": "pm"}, "qa": {"id": "qa"}}, handle)
        env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
        env.update(CLAUDE_PROJECT_DIR=proj, TMPDIR=temp, TEMP=temp, TMP=temp)

        def hook(script, *args, **event):
            data = json.dumps(dict({"cwd": proj}, **event), ensure_ascii=False).encode("utf-8")
            done = subprocess.run([bash, os.path.join(hooks, script).replace("\\", "/"), *args], input=data, env=env,
                                  capture_output=True, timeout=60)
            assert done.returncode == 0, done
            return done.stdout.decode("utf-8")

        def run(command, turn, sid="pm", **more):
            hook("split-ask.sh", hook_event_name="PostToolBatch", session_id=sid, prompt_id=turn,
                 tool_calls=[{"tool_name": "Bash", "tool_input": {"command": command}}], **more)

        def end(said, turn, sid="pm"):
            """(held, what was posted) at a turn end; a chat-page turn has stop_hook_active true throughout. (card 875)"""
            if os.path.exists(out):
                os.remove(out)
            text = hook("hub-chat.sh", "reply", hook_event_name="Stop", session_id=sid, prompt_id=turn,
                        stop_hook_active=True, last_assistant_message=said)
            if text:
                assert json.loads(text)["decision"] == "block", text
            if not os.path.exists(out):
                return bool(text), ""
            with open(out, encoding="utf-8") as handle:
                return bool(text), handle.read()

        said = "All good \u2014 nearly.\n**Next step is with:** QA."
        sent = (False, "reply:" + said + "|")
        assert end(said, "t1") == (True, ""), "a status answer with no fresh look was posted"
        assert end(said, "t1") == sent, "held twice in one turn, or the answer was lost"
        loop = 'H="/x y/hub.py"\nfor c in open-questions queue delivery-check; do python "$H" $c; done'
        run(loop, "t2")
        assert end(said, "t2") == sent, "held after a fresh look"
        assert end(said, "t3") == (True, ""), "the look of an earlier turn counted"
        run("python -X utf8 '/x y/hub.py' open-questions --project p; python /x/hub.py queue", "t4")
        assert end(said, "t4") == (True, ""), "two of the three reads counted as a fresh look"
        run('python -I -B "/x y/pm_status.py" "/x y/hub.py" p', "t5")
        assert end(said, "t5") == sent, "pm_status.py is no fresh look"
        for turn, no in enumerate(("grep -n 'hub.py queue' a; cat pm_status.py", "python pm_status.py selftest")):
            run(no, "n%d" % turn)
            assert end(said, "n%d" % turn) == (True, ""), "counted as a read: " + no
        run(loop, "t6", agent_id="a1")
        assert end(said, "t6") == (True, ""), "a helper's look counted"
        assert end(said, "t7", sid="qa") == sent, "another session was held"
        assert end("QA has an open question.", "t8")[0] and not end("Got it: the card is on the board.", "t9")[0], "wording"
        # any error in the check: the answer goes out (card 875)
        with open(os.path.join(hooks, "split-ask.py"), "w", encoding="utf-8") as handle:
            handle.write("raise SystemError\n")
        assert end(said, "t10") == sent, "an error in the check stopped the answer"
        os.remove(os.path.join(hooks, "status-gate.py"))
        assert end(said, "t11") == sent, "a missing check stopped the answer"
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("status-gate selftest ok")


def main() -> None:
    try:
        out = decide(json.loads(sys.stdin.buffer.read().decode("utf-8", "replace")))
        if out:
            print(json.dumps(out))
    except Exception:
        pass


if __name__ == "__main__":
    selftest() if sys.argv[1:2] == ["selftest"] else main()
