"""Keep a running session on the installed claudia-team-setup version (owner: instructions stay aligned
across the setup, on every computer).

A session reads its brief and skills at its start. When the plugin is updated later (here or on
another computer, by `claude plugin update`), this hook tells the session, once per version, to
re-read them from the installed folder. SessionStart saves the version the session started on:
the app can hand a running session's hooks the new folder, so CLAUDE_PLUGIN_ROOT alone would
show no difference. A compacted or resumed conversation keeps its saved version. UserPromptSubmit
compares the installed version with the saved one (P154).

Python 3.9+, standard library only. Never blocks: always exits 0 and swallows every error.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

PLUGIN = "claudia-team-setup"


def loaded_version(root: str) -> str:
    """The version folder this session's plugin copy runs from (…/claudia-team-setup/<version>)."""
    name = os.path.basename(os.path.normpath(root))
    return name if re.fullmatch(r"\d+(\.\d+)*", name) else ""


def started_on(record: str, root: str) -> str:
    """The version saved at session start; without one, the folder the hook runs from (P154)."""
    try:
        with open(record, encoding="utf-8") as f:
            return f.read().strip() or loaded_version(root)
    except OSError:
        return loaded_version(root)


def installed(home: str, project: str):
    """(version, installPath) of the claudia-team-setup copy for this project: local scope first, then user."""
    try:
        with open(os.path.join(home, "plugins", "installed_plugins.json"), encoding="utf-8") as f:
            plugins = json.load(f).get("plugins", {})
    except (OSError, ValueError):
        return "", ""
    norm = lambda p: os.path.normcase(os.path.normpath(p or ""))
    for name in (PLUGIN, "startup-team"):  # old name
        best = None
        for key, entries in plugins.items():
            if key.split("@")[0] != name:
                continue
            for e in entries:
                if e.get("scope") in ("local", "project") and norm(e.get("projectPath")) == norm(project):
                    return e.get("version", ""), e.get("installPath", "")
                if e.get("scope") == "user" and best is None:
                    best = (e.get("version", ""), e.get("installPath", ""))
        if best:
            return best
    return "", ""


# `dev-<platform>` developers share one brief (P154)
def notice(old: str, new: str, path: str) -> str:
    p = path.replace("\\", "/")
    return (f"claudia-team-setup was updated to {new}; this session loaded {old}. Align now, before anything else:\n"
            f"- re-read {p}/sessions/<your role>-session.md and the sections it names of {p}/skills/team-workflow/parts/session-rules.md (your role: the `.handoff/team-sessions.json` entry\n"
            f"  with this session's id, else your title; a `dev-` role reads platform-session.md) and {p}/skills/team-workflow/SKILL.md (the index: read the parts it names for you), and follow them\n"
            f"  instead of the copy you loaded; read any agent, command or skill from {p} when you use it;\n"
            f"- tell the owner in one line: \"Aligned with claudia-team-setup {new}; a restart also loads its hooks.\"")


def decide(old: str, new: str, path: str, marker: str) -> str:
    """The notice to print, or "" (same version, unknown, or already shown for this version)."""
    if not old or not new or old == new or os.path.exists(marker):
        return ""
    return notice(old, new, path)


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except ValueError:
        data = {}
    root = os.environ.get("CLAUDE_PLUGIN_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    home = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    project = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
    sid = re.sub(r"[^A-Za-z0-9_-]", "", str(data.get("session_id", "")))[:64] or "nosession"
    record = os.path.join(tempfile.gettempdir(), f"claudia-team-setup-loaded-{sid}")
    before = os.path.join(tempfile.gettempdir(), f"startup-team-loaded-{sid}")  # old name
    if not os.path.exists(record) and os.path.exists(before):  # a session started before the rename (P281)
        record = before
    if data.get("hook_event_name") == "SessionStart":
        # a compacted or resumed conversation still holds what it loaded, so keep that version (P154)
        if data.get("source") not in ("compact", "resume") or not os.path.exists(record):
            with open(record, "w", encoding="utf-8") as f:
                f.write(loaded_version(root))
        return
    old = started_on(record, root)
    new, path = installed(home, project)
    marker = os.path.join(tempfile.gettempdir(), f"claudia-team-setup-sync-{sid}-{new}")
    text = decide(old, new, path, marker)
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}))
        open(marker, "w").close()


def selftest() -> None:
    with tempfile.TemporaryDirectory() as t:
        home, proj = os.path.join(t, "home"), os.path.join(t, "proj")
        os.makedirs(os.path.join(home, "plugins"))
        with open(os.path.join(home, "plugins", "installed_plugins.json"), "w", encoding="utf-8") as f:
            json.dump({"plugins": {"claudia-team-setup@claudia-team-setup": [
                {"scope": "local", "projectPath": proj, "version": "0.11.55", "installPath": "/c/0.11.55"},
                {"scope": "local", "projectPath": os.path.join(t, "other"), "version": "0.9.0", "installPath": "/c/0.9.0"}],
                "other@m": [{"scope": "local", "projectPath": proj, "version": "9.9.9", "installPath": "/x"}]}}, f)
        assert installed(home, proj) == ("0.11.55", "/c/0.11.55"), installed(home, proj)
        assert loaded_version("/cache/claudia-team-setup/claudia-team-setup/0.11.54") == "0.11.54"
        assert loaded_version("/repo/plugins/claudia-team-setup") == ""
        m = os.path.join(t, "marker")
        assert "updated to 0.11.55" in decide("0.11.54", "0.11.55", "/c/0.11.55", m)
        assert decide("0.11.55", "0.11.55", "/c/0.11.55", m) == "", "same version"
        assert decide("", "0.11.55", "/c/0.11.55", m) == "", "dev copy"
        open(m, "w").close()
        assert decide("0.11.54", "0.11.55", "/c/0.11.55", m) == "", "shown twice"

        def run(event: str, version: str, source: str = "startup") -> str:
            env = {**os.environ, "CLAUDE_CONFIG_DIR": home, "CLAUDE_PROJECT_DIR": proj, "TMP": t,
                   "TEMP": t, "TMPDIR": t, "CLAUDE_PLUGIN_ROOT": f"/c/claudia-team-setup/{version}"}
            return subprocess.run([sys.executable, os.path.abspath(__file__)], env=env, text=True, capture_output=True,
                                  input=json.dumps({"session_id": "s", "hook_event_name": event, "source": source})).stdout

        # updated while running: the hooks already run from the new folder (P154)
        assert run("SessionStart", "0.11.54") == ""
        for source in ("compact", "resume"):
            assert run("SessionStart", "0.11.55", source) == ""
        assert "loaded 0.11.54" in run("UserPromptSubmit", "0.11.55"), "update missed"
        assert run("SessionStart", "0.11.55") == "" and run("UserPromptSubmit", "0.11.55") == "", "restarted"
    print("version-sync selftest ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()  # outside the try: a failing test must fail (P154)
        sys.exit(0)
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
