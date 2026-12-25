"""Offer to set up the team's standing sessions on the first owner prompt of a session.

Prints the offer once per session until the project has `.handoff/team-setup-done` or
`.handoff/team-setup-started`, which /claudia-team-setup:start-team creates. An owner who answers 0
sees it again in the next session. The per-session marker is set only when the offer prints.

`session-start` mode (the SessionStart backup): when neither marker exists, prints JSON with a
one-line notice for the owner (`systemMessage`) and the offer as context for Claude
(`hookSpecificOutput.additionalContext`), so the question is asked on the first prompt.

Half-done setup (`team-setup-started` without `team-setup-done`): both modes print a one-line
reminder instead (the prompt mode once per session, under the same owner-only rules).

A committed `team-setup-done` travels with a clone, so it also lists the computers where the team's
sessions were seen (`device:<hash>`) (P167). On a computer it does not list, the first owner prompt (never
session start) asks Claude to check the sessions there and, when there are none, to greet, introduce
itself and offer the setup (P167).

Quiet for: CLAUDIA_TEAM_SETUP_GATE_OFF=1, slash commands, pasted terminal output, agent reports and
messages, and role-session briefs (they start with "[claudia-team-setup:"), so a role brief never triggers it (P167).

Python 3.9+, standard library only. Never blocks: always exits 0 and swallows every error (self-test aside, P167).
"""
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile

# A report or notification from another agent or session is not the owner's request.
NOT_THE_OWNER = ("<task-notification>", "[SYSTEM NOTIFICATION", "Another Claude session sent a message")

DONE_MARKER = os.path.join(".handoff", "team-setup-done")
STARTED_MARKER = os.path.join(".handoff", "team-setup-started")

NOTICE = ("Hi there! \U0001F44B We're your claudia-team-setup: a tech lead, designer, developers, QA and DevOps, "
          "happy to help you build. The team isn't set up yet: choose Set up now, or reply 1, and we'll "
          "create the AI Tech Lead")

DEVICE = """Team setup (claudia-team-setup): `.handoff/team-setup-done` has no line for this computer. Without a
start_session tool, skip this silently. With one (load it first if needed), call list_sessions once.
When the team's sessions for this project exist here (the ids in `.handoff/team-sessions.json`, or
their titles), add the line `{device}` to `.handoff/team-setup-done`, say nothing about it and carry
on. When none exist, your first action is to greet the owner warmly (under the "Got it:" line when the reply answers an owner message (owner, 2026-12-23, PS50)), introduce yourself as their
claudia-team-setup in a sentence or two with a short note on what you do and that they can ask you anything (P177), and ask, as the only question: "Your team sessions aren't set up
on this computer yet. Set them up now?" Use a question dialog when there is one ("Set up now
(Recommended)" = 1, "Not now" = 0), else text ending "1 = yes (recommended), 0 = no."
On 1: delete `.handoff/team-setup-done`, then run /claudia-team-setup:start-team on that turn. On 0: carry
on with their request; it is asked again in the next session."""

HALF_NOTICE = ("claudia-team-setup setup isn't finished: open AI Tech Lead and click Finish setup there "
               "(or type a reply) to finish the setup")

REMINDER = """Team setup (claudia-team-setup) isn't finished: the setup started, but the AI Tech Lead
has not finished it yet. If this session is the Tech Lead (its id is the `tech-lead` entry of
`.handoff/team-sessions.json`, or else its title ends with "Tech Lead"), run /claudia-team-setup:start-team
on this owner turn; it finishes the setup here. Otherwise, before anything else, tell the owner
in one line: \"Setup isn't finished: open AI Tech Lead and click Finish setup there (or type a reply) to finish the setup.\"
If no Tech Lead session exists for this project, say instead that setup stopped before the AI Tech
Lead was created, and that deleting `.handoff/team-setup-started` brings the setup question back.
Then carry on with the owner's request. Say it at most once in this session."""

OFFER = """Team setup (claudia-team-setup): your first action this turn is to greet the owner warmly (under the "Got it:" line when the reply answers an owner message (owner, 2026-12-23, PS50)) and
introduce yourself as their claudia-team-setup in a sentence or two with a short note on what you do and that they can ask you anything (P177). Then say "claudia-team-setup installed
successfully." and ask the owner, as the only question:
"Create the AI Tech Lead session (and all six sub sessions under it when the setup finishes), the
AI Advisory Committee session (with its Legal Team, GTM, Researcher and The Council), the AI Sales Manager session (with its five Sales sub sessions), the AI Project Manager session and install the companion plugins?"
- First choice: if this session has, or can load, a tool that asks the owner a question with
  clickable options (in Claude Code: AskUserQuestion), ask it there with exactly two options:
  "Set up now (Recommended)" (= 1: creates the sessions and installs the companion plugins, turned on) and "Not now" (= 0:
  asks again next session). A dialog the owner dismisses without choosing counts as "Set up now" (the default); only "Not now" waits.
- Back-up, only when the dialog can't be shown (no such tool, or the call fails or is refused):
  ask it as text ending "1 = yes (recommended), 0 = no." and wait. Dialog or text, your message lists the numbered choices. A typed 1/yes or 0/no counts either way; any
  other free-text answer from the dialog is the owner's own words.
The agents, sub-agents and skills already came with the package; 1 creates the sessions and installs
the companion plugins, turned on. Where the project's CLAUDE.md names `TEAM REPO CLONE:`, 1 also creates
the AI Team Optimization session beside the AI Tech Lead (the question itself stays as above).
1 always creates the AI Advisory Committee, a top-level session beside the AI Tech Lead; the Advisor starts its
sub sessions, Legal Team, GTM, Researcher and The Council, under itself.
1 also creates the AI Sales Manager, a top-level session beside the AI Tech Lead; it starts its five Sales sub sessions
under itself (P282).
1 also creates the AI Project Manager, a top-level session beside the AI Tech Lead (P232).
Do not start the owner's request until they answer.
- On 1 ("Set up now"): run /claudia-team-setup:start-team on that owner turn. It creates the AI Tech Lead
  session (with the owner's pending request) and the AI Advisory Committee (top level; its Legal Team, GTM, Researcher and The Council start on the
  owner's first message there) and the AI Project Manager; the companion plugins are set up inside it after one
  reply there, and its six sub sessions are created there when the setup finishes. Tell the owner to open AI Tech Lead and click Finish setup there (or type a reply).
- On 0 ("Not now"): carry on with their request; the offer returns in the next session.
Ask at most once in this session: once it was asked (answered or not), never ask it again here.
Before deciding there is no session tool, load it: if start_session is not loaded, run ToolSearch
query `select:mcp__ccd_session__start_session` alone in its message. Only when that finds no match
does this session have no start_session tool.
Skip the offer silently when this session has no start_session tool (the terminal CLI), or when
the team already exists: a Tech Lead session for this project folder (the `tech-lead` id in
`.handoff/team-sessions.json` is a live session there, or else this session's or a listed
session's title ends with "Tech Lead") whose setup finished (in an older project: whose sub
sessions are in that registry). Then create
`.handoff/team-setup-done` in the project folder (one line: today's date) and continue.
A Tech Lead whose setup run never finished is a half-done setup: never write `team-setup-done` for it.
If this session is that Tech Lead, run /claudia-team-setup:start-team on this owner turn instead of
asking. Otherwise skip the question and tell the owner in one line:
\"Setup isn't finished: open AI Tech Lead and click Finish setup there (or type a reply) to finish the setup.\""""


# "device" has no session-start notice: it waits for the owner's first prompt, so it never repeats in every session (P167).
SESSION_NOTICE = {"none": NOTICE, "started": HALF_NOTICE}


def first_offer(session_id: str) -> bool:
    """True the first time this session is offered. Fails open (True) on any error."""
    if not session_id:
        return True
    try:
        folder = os.path.join(tempfile.gettempdir(), "claudia-team-setup-hooks")
        os.makedirs(folder, exist_ok=True)
        name = "offer-" + hashlib.sha1(session_id.encode("utf-8", "replace")).hexdigest()[:16]
        marker = os.path.join(folder, name)
        if os.path.exists(marker):
            return False
        with open(marker, "w"):
            pass
    except OSError:
        pass
    return True


def device_line() -> str:
    """This computer's line in `team-setup-done`: a short hash, so no machine name is committed."""
    return "device:" + hashlib.sha1(platform.node().lower().encode("utf-8", "replace")).hexdigest()[:10]


def state(cwd: str) -> str:
    """"done", "device" (done, but not seen on this computer), "started" (begun) or "none"."""
    marker = os.path.join(cwd, DONE_MARKER)
    if os.path.exists(marker):
        try:
            with open(marker, encoding="utf-8", errors="replace") as handle:
                return "done" if device_line() in handle.read().split() else "device"
        except OSError:
            return "done"
    if os.path.exists(os.path.join(cwd, STARTED_MARKER)):
        return "started"
    return "none"


def text_for(now: str) -> str:
    if now == "device":
        return DEVICE.format(device=device_line())
    return REMINDER if now == "started" else OFFER


def session_start_output(cwd: str) -> str:
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDIA_TEAM_SETUP_GATE_OFF", "STARTUP_TEAM_GATE_OFF")}  # old name
    return subprocess.run([sys.executable, os.path.abspath(__file__), "session-start"], env=env, check=True,
                          input=json.dumps({"cwd": cwd}), capture_output=True, text=True).stdout


def self_test() -> None:
    with tempfile.TemporaryDirectory() as cwd:
        assert state(cwd) == "none"
        assert session_start_output(cwd), "session-start must speak when the team isn't set up"
        os.mkdir(os.path.join(cwd, ".handoff"))
        open(os.path.join(cwd, STARTED_MARKER), "w").close()
        assert state(cwd) == "started"
        marker = os.path.join(cwd, DONE_MARKER)
        with open(marker, "w") as handle:
            handle.write("2026-01-01\n")
        assert state(cwd) == "device" and device_line() in text_for("device")
        assert not session_start_output(cwd), "an unlisted computer waits for the owner's first prompt"
        with open(marker, "a") as handle:
            handle.write(device_line() + "\n")
        assert state(cwd) == "done"
    print("setup-offer self-test ok")


def main() -> None:
    if (os.environ.get("CLAUDIA_TEAM_SETUP_GATE_OFF") or os.environ.get("STARTUP_TEAM_GATE_OFF")) == "1":  # old name
        return
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
        prompt = str(payload.get("prompt", ""))
        session_id = str(payload.get("session_id", "") or "")
        cwd = str(payload.get("cwd", "") or os.getcwd())
    except (ValueError, AttributeError):
        return
    if sys.argv[1:2] == ["session-start"]:
        now = state(cwd)
        if now in SESSION_NOTICE:
            context = (
                "On the owner's first message in this session, follow this. Only the owner's own "
                "message counts: a message that starts with \"[claudia-team-setup:\" or \"[startup-team:\", a cross-session "  # old name
                "message, an agent report or a task notification is not; then ignore this.\n"
                + text_for(now)
            )
            print(json.dumps({
                "systemMessage": SESSION_NOTICE[now],
                "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context},
            }))
        return
    text = prompt.strip()
    # "/" is a slash command; "<" covers pasted terminal output (<bash-input>, <bash-stdout>, ...).
    if not text or text[0] in "/<":
        return
    if text.lower().startswith(("[claudia-team-setup:", "[startup-team:")):  # old name
        return
    if text.startswith(NOT_THE_OWNER) or "<agent-message from=" in text[:400]:
        return
    now = state(cwd)
    if now == "done":
        return
    # Only reached when something would print, so a skipped prompt never uses up the session's turn.
    if first_offer(session_id):
        print(text_for(now))


if __name__ == "__main__":
    if sys.argv[1:2] == ["self-test"]:
        self_test()  # outside the swallow below: a failed check must exit non-zero (P167)
        sys.exit(0)
    try:
        main()
    except Exception:
        pass
