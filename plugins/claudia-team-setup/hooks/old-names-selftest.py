"""What a setup made before the rename keeps: the message prefix, the environment variables, the plugin id, and the
clear-gate state and loaded-version temp files (P281).

Usage: python old-names-selftest.py
"""
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HOOKS = os.path.dirname(os.path.abspath(__file__))
NEW, OLD = "claudia-team-setup", "startup-team"  # old name
NEW_ENV, OLD_ENV = "CLAUDIA_TEAM_SETUP_", "STARTUP_TEAM_"  # old name


def load(rel):
    path = os.path.join(os.path.dirname(HOOKS), rel)
    spec = importlib.util.spec_from_file_location(os.path.basename(path)[:-3].replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def one_violations_log():
    """The rules name one log of missed rules; a second name would start a second log (PS78)."""
    wrong = "rule-" + "violations.md"
    named = [f.name for f in pathlib.Path(HOOKS).parent.rglob("*.md") if wrong in f.read_text(encoding="utf-8")]
    assert not named, ("a rule file names a second violations log", named)


def marshall_checks_clean_up():
    """Marshall's text has the four clean-up checks, in order (PS82)."""
    text = (pathlib.Path(HOOKS).parent / "agents" / "marshall.md").read_text(encoding="utf-8")
    part = " ".join(text.partition("\n## The clean-up")[2].partition("\n## ")[0].split())
    checks = ("1. The piece is live or dropped,", "2. The record does not say what was cleaned up",
              "3. Unsaved work was deleted, `--force` was used,", "4. The counts went up since the last sweep")
    at = [part.find(c) for c in checks]
    assert -1 not in at and at == sorted(at), ("Marshall's text misses a clean-up check", at)


def marshall_checks_never_live():
    """Marshall's list and step keep the lines below, the never-live run and the reminder among them (PS82, PS65, PS92)."""
    root = pathlib.Path(HOOKS).parent

    def part(rel, heading):
        text = (root / rel).read_text(encoding="utf-8")
        return " ".join(text.partition(heading)[2].partition("\n## ")[0].split())

    watch = part("agents/marshall.md", "\n## What you watch")
    runs = part("skills/team-workflow/parts/marshal.md", "\n## Marshall\n")
    limits = part("agents/marshall.md", "\n## Limits")
    when = watch.partition("**When you run**")[2].partition("**A. Helpers")[0]
    helpers = watch.partition("**A. Helpers")[2].partition("**B. Unsafe speed**")[0]
    misses = watch.partition("**C. Misses**")[2].partition("**D. Gaps")[0]
    council = part("sessions/council-session.md", "\n## You monitor too")
    found = part("sessions/council-session.md", "\n## Rule violations from Marshall")
    changes = part("sessions/optimization-session.md", "\n## Every change, in order")
    first = "the owner is asked first, 1 or 0, unless it only restates a recorded owner rule"
    reports = part("agents/marshall.md", "\n## Reports to The Council")
    findings = part("sessions/council-session.md", "\n## Rule violations from Marshall")
    wanted = ((watch, "5. Finished work that never went live."),
              (watch, "Before every release is shown for a push, and once a day"),
              (watch, "by content too"),
              (watch, "passed work older than 24 hours with no named release and no written reason with an owner"),
              (watch, 'a release without a "passed but left out" list'),
              (watch, "an app build holding code the live line lacks"),
              (watch, "a card closed while its commit is not live"),
              (watch, "6. Clean-up not done"),
              (watch, "7. A heavy job (fresh install, full check, a plugin selftest, app build) started while another one ran"),
              (runs, "Before every release is shown for a push, and once a day"),
              (when, "- Before every release is shown for a push, and once a day, for finished work that never went live"),
              (helpers, "1. Two or more independent pieces waited at the same time"),
              (misses, "1. An open card has no named owner."),
              (limits, "Read-only: you edit, commit, push and send nothing."),
              (runs, "at most 587 characters"),
              (runs, "NOT proven posted"),
              (watch, "Where the team has a script for counts or the side-by-side share"),
              (council, "where a team script gives it, the side-by-side share"),
              (helpers, "Heavy jobs run as many at once as there is room for, otherwise one after another, and one waiting for its turn"),
              (runs, first), (council, first), (changes, first),
              (watch, "any email address, person's name or user content"),
              (runs, "Log only a text that passed"),
              (runs, "they approve nothing"),
              (found, "they approve nothing"),
              (watch, "The one exception to sending is the reminder"),
              (helpers, "whatever the verdict: `REMIND: <session> |"),
              (reports, "sends the reminder of each `REMIND:` line"),
              (limits, "The reminder is the one exception"),
              (runs, 'the one exception to every "never send" line about Marshall'),
              (runs, "CLEAR: skipped <how many> pieces waiting"),
              (runs, "No new piece in its queue since that line: send nothing."),
              (runs, "It is no task and no owner question"),
              (findings, "a `REMINDED` line in that log is no miss"),
              (runs, "FOLLOWED needs nothing, except a `REMIND:` line"),
              (helpers, "and it has no helper running at all"),
              (helpers, "or of a running agent or sub-agent"),
              (runs, "that session passes it on to the agent"))
    missing = [words for text, words in wanted if words not in text]
    assert not missing, ("Marshall's text misses a line it must keep", missing)


def main():
    one_violations_log()
    marshall_checks_clean_up()
    marshall_checks_never_live()
    for key in list(os.environ):
        if key.upper().startswith((NEW_ENV, OLD_ENV, "CLAUDE")):
            del os.environ[key]
    with tempfile.TemporaryDirectory() as t:
        proj, home = os.path.join(t, "proj"), os.path.join(t, "home")
        write(os.path.join(proj, ".handoff", "team-sessions.json"), json.dumps({"designer": {"id": "local_abc"}}))
        write(os.path.join(proj, ".claude", "old.md"), "Old rule.\nNOTES: notes\n")
        write(os.path.join(proj, ".claude", "new.md"), "New rule.\n")
        os.mkdir(os.path.join(proj, "notes"))
        base = dict(os.environ, TMP=t, TEMP=t, TMPDIR=t, CLAUDE_PROJECT_DIR=proj, CLAUDE_CONFIG_DIR=home,
                    PYTHONIOENCODING="utf-8")

        def run(hook, payload, *args, env=None):
            return subprocess.run([sys.executable, os.path.join(HOOKS, hook), *args], env={**base, **(env or {})},
                                  input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8",
                                  check=True).stdout

        def old(name, value="1"):
            return {OLD_ENV + name: value}

        prompt = "please build the whole settings page with all of its forms today"
        for hook in ("tech-lead-gate.py", "setup-offer.py"):
            assert run(hook, {"prompt": prompt, "cwd": proj, "session_id": hook}), (hook, "quiet for the owner")
            for name in (NEW, OLD):
                brief = {"prompt": f"[{name}:qa] {prompt}", "cwd": proj, "session_id": hook + name}
                assert run(hook, brief) == "", (hook, "role brief not recognised", name)
            off = {"prompt": prompt, "cwd": proj, "session_id": hook + "off"}
            assert run(hook, off, env=old("GATE_OFF")) == "", (hook, "GATE_OFF not read")
            both = {NEW_ENV + "GATE_OFF": "0", **old("GATE_OFF")}
            assert run(hook, off, env=both), (hook, "the new variable is read first")
        said = run("setup-offer.py", {"cwd": proj}, "session-start")
        assert f"[{OLD}:" in said, "session-start text does not name the old prefix"
        gate = {"prompt": prompt, "session_id": "full"}
        full = run("tech-lead-gate.py", gate)
        assert run("tech-lead-gate.py", gate) != full, "no short reminder"
        assert run("tech-lead-gate.py", gate, env=old("GATE_FULL")) == full, "GATE_FULL not read"

        def send(text, sid, env=None):
            return run("clear-gate.py", {"tool_name": "SendMessage", "hook_event_name": "PreToolUse",
                                         "tool_input": {"to": "local_abc", "message": text}, "cwd": proj,
                                         "session_id": sid}, env=env)

        for name in (NEW, OLD):
            assert send(f"[{name}:designer] WAKE", name) == "", ("clear-gate prefix", name)
        assert send("task", "s1"), "uncleared task let through"
        assert send("task", "s2", old("CLEAR_GATE_OFF")) == "", "CLEAR_GATE_OFF not read"
        assert send(f"[{NEW}:designer] RESET: before new task from x", "s3") == ""
        os.rename(os.path.join(t, NEW + "-hooks"), os.path.join(t, OLD + "-hooks"))
        assert send("task", "s3") == "", "a clear recorded before the rename is forgotten"

        ask = {"tool_name": "SendMessage", "tool_input": {"message": "Ask owner: which?"}}
        assert run("answered-gate.py", ask), "relayed question let through"
        assert run("answered-gate.py", ask, env=old("ANSWERED_GATE_OFF")) == "", "ANSWERED_GATE_OFF not read"

        host = {"CLAUDE_CODE_HOST_SESSION_ID": "local_abc"}
        start = {"cwd": proj, "session_id": "n"}
        assert run("notes.py", start, "session-start", env=host), "no role line"
        assert run("notes.py", start, "session-start", env={**host, **old("NOTES_OFF")}) == "", "NOTES_OFF not read"

        rules = {"prompt": prompt, "cwd": proj}
        from_old = old("RULES_FILE", ".claude/old.md")
        assert "Old rule." in run("operating-rules.py", rules, env=from_old), "RULES_FILE not read"
        both = {NEW_ENV + "RULES_FILE": ".claude/new.md", **from_old}
        assert "New rule." in run("operating-rules.py", rules, env=both), "the new variable is read first"
        assert run("operating-rules.py", rules, env={**from_old, **old("RULES_OFF")}) == "", "RULES_OFF not read"
        os.environ.update(from_old)
        found = load("hooks/notes.py").find_notes({"cwd": proj})
        del os.environ[OLD_ENV + "RULES_FILE"]
        assert found and found[1] == "notes", "notes hook does not read RULES_FILE"

        def install(entries):
            write(os.path.join(home, "plugins", "installed_plugins.json"), json.dumps({"plugins": {
                f"{name}@{name}": [{"scope": scope, "projectPath": proj, "version": version, "installPath": "/c"}]
                for name, scope, version in entries}}))

        finders = [load("hooks/version-sync.py").installed, load("skills/team-hub/scripts/hub.py").installed]
        install([(OLD, "local", "0.11.1")])
        for find in finders:
            assert find(home, proj) == ("0.11.1", "/c"), ("old plugin id not found", find.__module__)
        team = load("skills/team-workflow/scripts/team.py")
        code, said = team.switch("off", OLD, pathlib.Path(proj), pathlib.Path(home), approved=True, run=lambda c: 0)
        assert code == 2 and "own plugin" in said, ("the old team plugin can be switched off", said)
        install([(OLD, "local", "0.11.1"), (NEW, "user", "0.11.2")])
        for find in finders:
            assert find(home, proj) == ("0.11.2", "/c"), ("the new plugin id does not win", find.__module__)

        # a session started before the rename, then resumed, still hears of the update (P281)
        install([(NEW, "local", "0.11.55")])
        root = {"CLAUDE_PLUGIN_ROOT": f"/c/{NEW}/0.11.55"}
        for sid, resume in (("v", False), ("w", True)):
            write(os.path.join(t, f"{OLD}-loaded-{sid}"), "0.11.54")
            if resume:
                run("version-sync.py", {"session_id": sid, "hook_event_name": "SessionStart", "source": "resume"},
                    env=root)
            said = run("version-sync.py", {"session_id": sid, "hook_event_name": "UserPromptSubmit"}, env=root)
            assert "loaded 0.11.54" in said, ("the version loaded before the rename is forgotten", sid)
    print("old-names selftest ok")


if __name__ == "__main__":
    main()
