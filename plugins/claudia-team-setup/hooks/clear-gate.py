"""Clear gate: reminds the sender when a task message goes to a team session that was not cleared. It stops no message
(owner, 2026-12-27, card 917).

PreToolUse on SendMessage / send_message / clear_session, PostToolUse on clear_session.
- A message to a session in .handoff/team-sessions.json gets no reminder when, since the sender's last
  task message to it, the sender cleared it (clear_session) or sent it `RESET:`; or when the
  message has a line `CLEAR: skipped <reason>` (something is pending there, or `Remote Control on, owner away`, P195; a reason naming Remote Control passes only
  as that form, alone, qa-P195 B4; one with the word `remote` or `RC` in it is taken as naming it, qa-P195 B6). Otherwise it
  goes out with one reminder of the steps to take before the next task (card 917).
- `CLEAR: skipped,` (or `:` / `;`) counts only as one closed sentence such as `cards 1 and 2 are pending with you`;
  every skip line in a message is judged, and an empty one names nothing (PS89).
- The exact one-line `RESET: before new task|threshold from <name>` and `WAKE` never get one. A `RULE:`
  notice is read like a task (owner: clear before every message that starts a turn).
- One `INFO: ...?` line, a question for information, needs no clear (card 789). It opens with a question word, has no
  comma, no `ok` or approval word, no `can you` or `please`, and names the owner only to ask whether he was asked or
  has an open question (card 789). The answer goes back with
  `CLEAR: skipped your question is waiting on this` (card 789).
- A skip reason that names nothing pending ("notice only", "not known", "none", "not a task")
  gets the reminder: check the target with get_session and RESET it instead (owner, 2026-11-25).
  Targets outside the registry, and the main sessions (tech-lead, project-manager, optimization, advisor; P198), always pass,
  and so does a developer sub session's message up to the Lead Developer (P153).
- A message to The Council passes from any session (owner, 2026-12-25, PS71), and so do The Council's own messages,
  its answers. A `RULE:` notice is reminded both ways: a line that starts with it anywhere in the message (PS71, PS73).
- One message runs the hook twice (SendMessage to a desktop session, then send_message): the same
  text to the same session within 60 s is that one message, reminded once.
- CLAUDIA_TEAM_SETUP_CLEAR_GATE_OFF=1 turns it off. Any error lets the call through.
Python 3.9+, standard library only.
"""
import hashlib
import json
import os
import re
import sys
import tempfile
import time

SEND_TOOLS = ("SendMessage", "mcp__ccd_session_mgmt__send_message")
CLEAR_TOOL = "mcp__ccd_session_mgmt__clear_session"
PREFIX = re.compile(r"^\s*\[(?:claudia-team-setup|startup-team):[^\]]*\]\s*")  # old name
SKIPPED = re.compile(r"(?m)^\s*CLEAR: skipped[ \t]*[,:;]?[ \t]+\S")
# Only the exact one-line forms are left out, so no task rides in on them.
RESET = re.compile(r"RESET: (before new task|threshold) from [^\n]{1,80}\s*$")
WAKE = re.compile(r"WAKE\s*$")
RULE = re.compile(r"(?m)^\s*RULE:")  # any line of the message (PS73)
# card 789: an information question needs no clear, as a RESEARCH: task does. It opens with a question word and has no
# comma, so no statement or order rides in front of the `?` (QA B2); NOT_INFO and STATUS are answered-gate.py's.
INFO = re.compile(r"INFO: (?=(?:Which|What|Where|When|Who|How(?! about)|Why(?! not| don)|Is|Are|Was|Were|Does|Did|Has"
                  r"|Have|Do (?:you|we))\b)(?:(?![.!;]\s)[^\n?,\uff1f]){1,300}\?\s*")
OWNER_OR_OK = re.compile(r"(?i)\b(owner|ok|okay\w*|ok'?d)\b")
STATUS = re.compile(r"(?i)\b(?:(?:have|has) \w+ (?:already )?asked|did \w+ ask) the owner\b"
                    r"|\b(?:is there|do you have|have you) (?:an |any )?open question (?:for|from) (?:the )?\w+")
NOT_INFO = re.compile(r"(?i)\b(approv\w*|green[ -]?li\w*|go[- ]ahead|yes|please|(?:can|could|will|would) you)\b"
                      r"|\bowner(?:'|\u2019)?s? 1\b")
# A skip must name what is pending; these name nothing (owner, 2026-11-25).
VAGUE = re.compile(r"(?i)\b(notice|not known|unknown|n/a|none|nothing|not a (new )?task|no task|unsure)\b")
CONCRETE = re.compile(r"(?i)\b(piece|P\d+|fail\w*|re-?test|fix round|question|approval|build\w*|running|open|out|waiting|review|deploy|push|audit)\b")
SKIP_LINE = re.compile(r"(?im)^\s*CLEAR: skipped\b([^\n]*)$")
# PS89: `skipped,` (or `:` / `;`) was refused whatever it named. Now one closed sentence passes after it, one that
# names the pending item and has no free words, so no vague reason fits. Anything else is written after a plain space.
PUNCT = re.compile(r"[ \t]*[,:;]")
CLOSED = re.compile(r"(?i)[ \t]*[,:;][ \t]+(?:(?:cards?|rows?) \d{1,5}(?:(?:, | and )\d{1,5}){0,9}"
                    r"|(?:your running|the) (?:piece|check)s?(?: you are working on)?)"
                    r" (?:is|are) (?:still )?(?:pending|queued|in progress)(?: with you)?\.?[ \t\r]*")


# Remote Control is a reason only with the owner away (P195): "Remote Control on" alone is the replaced habit (P181).
# Any spelling counts: the word `remote`, or `RC` (qa-P195 B6).
REMOTE = re.compile(r"(?i)remote|\br[\W_]*c\b")
# A reason naming Remote Control is that one form, whole, and nothing else (qa-P195 B4).
AWAY = re.compile(r"[ \t]*Remote Control on, owner away[ \t.\r]*")


def vague_skip(text: str) -> bool:
    """True when a `CLEAR: skipped` reason names nothing pending (a notice, \"not known\", \"none\", or Remote
    Control in any wording but `Remote Control on, owner away` alone, P195, qa-P195 B4)."""
    for m in SKIP_LINE.finditer(text):  # every skip line, so an empty one hides none (PS89)
        reason = m.group(1)
        if REMOTE.search(reason):
            if not AWAY.fullmatch(reason):
                return True
        elif PUNCT.match(reason):
            if not CLOSED.fullmatch(reason):
                return True
        elif not reason.strip() or (VAGUE.search(reason) and not CONCRETE.search(reason)):
            return True
    return False
# Reports go up to these; they clear themselves at close, or each other past the written Threshold (P198).
MAIN = ("tech-lead", "project-manager", "optimization", "advisor", "sales-manager")
# A sub session's reports to its parent pass (P153); `dev-<platform>` is a developer too (P154).
PARENT = {"fullstack": "developer", "android": "developer", "apple": "developer",
          **dict.fromkeys(("lead-gen", "lead-manager", "lead-nurturer", "account-manager", "community-manager", "ads-manager"), "sales-manager")}


def registry_base(payload: dict):
    for start in (os.environ.get("CLAUDE_PROJECT_DIR"), payload.get("cwd")):
        here = os.path.abspath(start) if isinstance(start, str) and start else ""
        while here:
            path = os.path.join(here, ".handoff", "team-sessions.json")
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as handle:
                    return here, json.load(handle)
            parent = os.path.dirname(here)
            here = "" if parent == here else parent
    return None, {}


def team_target(target: str, registry: dict):
    """(name, id) of the registry session the target names, or None."""
    want = (target or "").split(" [")[0].strip().lower()
    if not want:
        return None
    for name, entry in registry.items() if isinstance(registry, dict) else ():
        if not isinstance(entry, dict) or not entry.get("id") or name in MAIN:
            continue
        if want in (entry["id"].lower(), name.lower(), str(entry.get("title", "")).lower()):
            return name, entry["id"]
    return None


def state_path(base: str, sender: str) -> str:
    folder = os.path.join(tempfile.gettempdir(), "claudia-team-setup-hooks")
    os.makedirs(folder, exist_ok=True)
    key = hashlib.sha1((os.path.normcase(base) + "|" + sender).encode("utf-8", "replace")).hexdigest()[:16]
    return os.path.join(folder, "clear-gate-" + key + ".json")


def load(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(path: str, data: dict) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle)


SENT = "Clear gate, a reminder only: this message goes out, so do not send it again."  # (card 917)


def decide(payload: dict):
    """The reminder for this call, or None. Updates the state file."""
    tool = payload.get("tool_name", "")
    event = payload.get("hook_event_name", "PreToolUse")
    args = payload.get("tool_input") or {}
    base, registry = registry_base(payload)
    if not base:
        return None
    target = team_target(args.get("to") or args.get("session_id") or "", registry)
    if not target:
        return None
    name, sid = target
    host = os.environ.get("CLAUDE_CODE_HOST_SESSION_ID") or payload.get("session_id", "")
    if any((PARENT.get(n) or ("developer" if n.startswith("dev-") else "")) == name and isinstance(e, dict) and e.get("id") == host for n, e in registry.items()):
        return None
    path = state_path(base, payload.get("session_id", ""))
    # a state file written before the rename is read until the new one exists (P281)
    before = os.path.join(tempfile.gettempdir(), "startup-team-hooks", os.path.basename(path))  # old name
    state = load(path if os.path.exists(path) else before)
    if tool == CLEAR_TOOL:
        if event == "PostToolUse":
            # shortcut: a refused clear also counts; the sender's pending check still applies.
            state[sid] = "ready"
            save(path, state)
        return None
    if tool not in SEND_TOOLS:
        return None
    text = PREFIX.sub("", str(args.get("message") or ""))
    if RESET.match(text):
        state[sid] = "ready"
        save(path, state)
        return None
    if WAKE.match(text):
        return None
    if INFO.fullmatch(text) and not NOT_INFO.search(text) and not OWNER_OR_OK.search(STATUS.sub("", text)):
        return None
    # PS71: a consult to The Council and its answers need no clear; a RULE: notice stays gated, on any line and under
    # RESEARCH: too (PS73).
    council = registry.get("council")
    council_id = council.get("id") if isinstance(council, dict) else None
    consult = name == "council" or bool(council_id and host == council_id)
    notice = consult and bool(RULE.search(text))
    if consult and not notice:
        return None
    # P175: other sessions' RESEARCH: tasks to the Researcher, and its replies, need no clear; the Committee's
    # own messages to it follow the clear rule, and a RESET from any sender clears it (above).
    if text.startswith("RESEARCH:") and not notice:
        ids = {n: e.get("id") for n, e in registry.items() if isinstance(e, dict)}
        if (name == "researcher" and host != ids.get("advisor")) or host == ids.get("researcher"):
            return None
    # P68: SendMessage to a desktop session also runs send_message, so the hook sees one message twice;
    # the same text within 60 s is that one message, not a new task.
    digest = hashlib.sha1(text.strip().encode("utf-8", "replace")).hexdigest()[:16]
    used = str(state.get(sid, "")).split(":")
    if len(used) == 3 and used[0] == "used" and used[1] == digest and time.time() - float(used[2] or 0) < 60:
        return None
    ready = state.get(sid) == "ready"
    state[sid] = f"used:{digest}:{int(time.time())}"  # the message goes out, reminded or not (card 917)
    save(path, state)
    if not ready and vague_skip(text):
        return (f"{SENT} `CLEAR: skipped` must name what is pending in {name} (a piece out, a FAIL "
                f"awaiting a re-test, an open question). A notice, or not knowing, is no reason, and Remote "
                f"Control counts only as `Remote Control on, owner away`: check it "
                f"with get_session (after a comma or colon only a sentence like `cards 1 and 2 are pending with you` "
                f"counts, so write another reason after a plain space). Before the next task: idle -> send `[claudia-team-setup:{name}] RESET: before new task from "
                f"<your name>` (Remote Control on: it is switched off, cleared and on again, team-workflow "
                f"Step 12) and wait for its turn to end.")
    if ready or SKIPPED.search(text):
        return None
    return (f"{SENT} {name} was not cleared since your last task message to it. Before the next task, if nothing is "
            f"pending there, clear it first, Remote Control on or off (on: switch it off, clear, on again "
            f"after its next turn; team-workflow Step 12): clear_session for a session you started (read its `label` "
            f"with get_session and pass it as `session`, or the call is refused, P209), otherwise send "
            f"`[claudia-team-setup:{name}] RESET: before new task from <your name>` and wait until its turn "
            f"has ended. If something is pending there, the message starts with a line "
            f"`CLEAR: skipped <what is pending>`. A question for information needs no clear: one line "
            f"`INFO: ...?` that opens with a question word and has no comma, `ok`, approval word or request "
            f"(team-workflow step 3; card 789).")


def selftest() -> None:
    import shutil
    import subprocess
    root = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(root, ".handoff"))
        with open(os.path.join(root, ".handoff", "team-sessions.json"), "w", encoding="utf-8") as handle:
            json.dump({"designer": {"id": "local_abc", "title": "Designer"}, "tech-lead": {"id": "local_tl"},
                       "qa": {"id": "local_qa"}, "project-manager": {"id": "local_pm"}, "advisor": {"id": "local_adv"}, "legal": {"id": "local_legal"},
                       "developer": {"id": "local_dev"}, "android": {"id": "local_and"}, "researcher": {"id": "local_res"},
                       "dev-windows": {"id": "local_win"}, "council": {"id": "local_cou", "title": "The Council"}}, handle)
        sender = "selftest-" + os.urandom(6).hex()
        def call(tool, event="PreToolUse", **args):
            return decide({"tool_name": tool, "hook_event_name": event, "tool_input": args,
                           "cwd": os.path.join(root, ".handoff"), "session_id": sender})
        os.environ.pop("CLAUDE_PROJECT_DIR", None)
        os.environ.pop("CLAUDE_CODE_HOST_SESSION_ID", None)
        assert call("SendMessage", to="main", message="hi") is None, "non-team target passes"
        assert call("SendMessage", to="local_abc", message="[claudia-team-setup:designer] brief") is not None, "uncleared: reminded"
        assert call("SendMessage", to="Designer", message="task") is not None, "title matches too"
        assert call("SendMessage", to="local_abc", message="[claudia-team-setup:designer] WAKE") is None, "WAKE passes"
        assert call("SendMessage", to="local_abc", message="[claudia-team-setup:designer] RESET: before new task from x") is None
        assert call("SendMessage", to="local_abc", message="task after reset") is None, "after RESET passes"
        assert call("mcp__ccd_session_mgmt__send_message", session_id="local_abc",
                    message="[claudia-team-setup:designer] task after reset") is None, "same message, second hook run (P68)"
        assert call("SendMessage", to="local_abc", message="another task") is not None, "a new text is still read (P68)"
        assert call("mcp__ccd_session_mgmt__send_message", session_id="local_abc", message="another task") is None, "card 917: one message, one reminder"
        st = load(state_path(root, sender))
        st["local_abc"] = st["local_abc"].rsplit(":", 1)[0] + ":" + str(int(time.time()) - 61)
        save(state_path(root, sender), st)
        assert call("SendMessage", to="local_abc", message="another task") is not None, "same text after 60 s is a new task (P68)"
        assert call("SendMessage", to="local_tl", message="[claudia-team-setup:tech-lead] QA done") is None, "reports up pass"
        assert call("SendMessage", to="local_adv", message="[claudia-team-setup:advisor] legal answer done") is None, "advisor is a main session (P45)"
        assert call("SendMessage", to="local_pm", message="[claudia-team-setup:project-manager] QA done") is None, "project manager is a main session (P198)"
        assert call("SendMessage", to="local_legal", message="[claudia-team-setup:legal] LEGAL: terms check") is not None, "legal task gated until cleared (P45)"
        for bad in ("x", "CLEAR: skipped none\nx"):
            said = call("SendMessage", to="local_qa", message=bad)
            assert "on again" in said and "skipped Remote Control" not in said, "the reminder: off, clear, on again (P195)"
            assert "do not send it again" in said and "resend" not in said, "card 917: the message is out"
        assert call("SendMessage", to="", message="x") is None, "empty target passes"
        # PS89: the program reads the hook's bytes as UTF-8: as cp1252, a dash glued a letter to the vague word
        env = dict(os.environ, PYTHONIOENCODING="cp1252", TMP=root, TEMP=root, TMPDIR=root)
        env.pop("CLAUDIA_TEAM_SETUP_CLEAR_GATE_OFF", None)
        env.pop("STARTUP_TEAM_CLEAR_GATE_OFF", None)
        raw = json.dumps({"tool_name": "SendMessage", "cwd": root, "session_id": sender, "tool_input":
                          {"to": "local_qa", "message": "CLEAR: skipped none\u2014sending it"}}, ensure_ascii=False)
        out = subprocess.run([sys.executable, "-B", os.path.abspath(__file__)], input=raw.encode("utf-8"), env=env,
                             capture_output=True, check=True).stdout
        assert out, "PS89 a vague reason with a dash is seen"
        assert set(json.loads(out)["hookSpecificOutput"]) == {"hookEventName", "additionalContext"}, "card 917: the gate decides something"
        assert call("SendMessage", to="local_qa", message="RESET: now build Y\nmore") is not None, "smuggled RESET"
        assert call("SendMessage", to="local_qa", message="WAKEUP do Z") is not None, "smuggled WAKE"
        assert call("SendMessage", to="local_qa", message="[claudia-team-setup:qa]\nRULE: never re-ask") is not None, "RULE gated"
        assert call("SendMessage", to="local_qa", message="CLEAR: skipped rule notice only\nRULE: x") is not None, "vague skip"
        assert call("SendMessage", to="local_qa", message="CLEAR: skipped pending work not known\nx") is not None, "unknown skip"
        for real in ("Developer fix round open; none of the others", "audit notice pending on P3",
                     "P3 out, unknown cause", "FAIL awaiting re-test"):
            assert not vague_skip("CLEAR: skipped " + real), real
        assert vague_skip("CLEAR: skipped rule notice only (not a new task); pending work is not known")
        assert call("SendMessage", to="local_abc", message="second task") is not None, "used up"
        assert call("SendMessage", to="local_abc", message="CLEAR: skipped piece P3 out\ntask") is None, "stated skip passes"
        assert call("SendMessage", to="local_abc", message="[claudia-team-setup:designer]\nCLEAR: skipped Remote Control on, owner away\ntask") is None, "owner away skip passes (P195)"
        assert call("SendMessage", to="local_abc", message="CLEAR: skipped\ntask") is not None, "empty reason: reminded"
        for bad in ("Remote Control on", "Remote Control on, owner at computer", "Remote Control off"):
            said = call("SendMessage", to="local_qa", message=f"CLEAR: skipped {bad}\nx")
            assert said is not None, ("only the owner-away reason names Remote Control (qa-P195 B1)", bad)
        for bad in ("Remote Control on (P181)", "Remote Control on, see P195", "Remote Control on, no question open",
                    "Remote Control on and piece P3 out", "Remote Control on, owner away (P181)"):
            assert vague_skip("CLEAR: skipped " + bad), ("only the whole owner-away form names Remote Control (qa-P195 B4)", bad)
        assert not vague_skip("CLEAR: skipped Remote Control on, owner away"), "the one form passes (qa-P195 B4)"
        for bad in ("Remote-Control on", "Remote  Control on (P181)", "RemoteControl on (P181)", "RC on (P181)",
                    "R.C. on, piece P3 out", "remote ctrl on (P181)", "Remote  Control on, owner away"):
            assert vague_skip("CLEAR: skipped " + bad), ("any spelling of Remote Control is refused (qa-P195 B6)", bad)
        assert not vague_skip("CLEAR: skipped piece P3 out, source review open"), "rc inside a word is no Remote Control (qa-P195 B6)"
        # PS89: after a comma, colon or semicolon only a closed sentence that names the pending item passes
        for n, real in enumerate((", your running checks are pending with you", ": cards 1, 2 and 3 are pending with you",
                                  "; the piece you are working on is still pending", ", row 5 is queued with you.",
                                  ", the check you are working on is in progress with you")):
            assert call("SendMessage", to="local_qa", message=f"CLEAR: skipped{real}\ntask {n}") is None, ("PS89 pending named", real)
        for bad in (", nothing pending, the last build is done", ", not cleared this turn", ", I did not clear your session",
                    ", I do not know whether you have a piece out", ", I can't see what is pending in your session",
                    ", I don\u2019t know what is pending there", ", I don't know what is pending there",
                    ", no idea what is pending", ", unclear if anything is open", ", I can\u2019t see if anything is running",
                    ", never mind, sending this out", ", the honest answer is I do not know if anything is pending",
                    ", card 9 is not pending", ", cards 1 and 2 are pending with you, or so I guess",
                    ", a wrap-up only, no clear", ", no piece is out", ": notice only", ", reply only",
                    ", you are waiting on this reply", ": the card 9 full check is pending",
                    ", Remote Control on", ": Remote Control on, piece P3 out", ", Remote Control on, owner away"):
            said = call("SendMessage", to="local_qa", message=f"CLEAR: skipped{bad}\ntask")
            assert said and "must name what is pending" in said, ("PS89 names nothing pending", bad)
        assert "a plain space" in said, "PS89 the reminder says how to write another reason"
        for hidden in ("CLEAR: skipped\nCLEAR: skipped, nothing pending", "CLEAR: skipped\nCLEAR: skipped none",
                       "CLEAR: skipped piece P3 out\nCLEAR: skipped, no idea"):
            said = call("SendMessage", to="local_qa", message=hidden + "\ntask")
            assert said and "must name what is pending" in said, ("PS89 every skip line is judged", hidden)
        assert "as `session`" in call("SendMessage", to="local_qa", message="a new task"), "PS89 the clear needs its label (P209)"
        assert call(CLEAR_TOOL, session_id="local_abc") is None
        assert call("mcp__ccd_session_mgmt__send_message", session_id="local_abc", message="t") is not None, "Pre clear only"
        call(CLEAR_TOOL, event="PostToolUse", session_id="local_abc")
        assert call("mcp__ccd_session_mgmt__send_message", session_id="local_abc", message="t") is None, "after clear passes"
        assert call("SendMessage", to="local_dev", message="task") is not None, "task to the Lead Developer is gated"
        assert call("SendMessage", to="local_and", message="piece") is not None, "piece to its developer is gated"
        os.environ["CLAUDE_CODE_HOST_SESSION_ID"] = "local_and"
        assert call("SendMessage", to="local_dev", message="P3 done") is None, "a developer reports up (P153)"
        assert call("SendMessage", to="local_abc", message="task") is not None, "only up to its parent (P153)"
        os.environ["CLAUDE_CODE_HOST_SESSION_ID"] = "local_win"
        assert call("SendMessage", to="local_dev", message="P4 done") is None, "any platform reports up (P154)"
        assert call("SendMessage", to="local_and", message="task") is not None, "but not sideways (P154)"
        os.environ.pop("CLAUDE_CODE_HOST_SESSION_ID")
        ask = "[claudia-team-setup:researcher]\nRESEARCH: which"
        assert call("SendMessage", to="local_res", message=ask) is None, "any session asks the Researcher (P175)"
        assert call("SendMessage", to="local_res", message="build it") is not None, "other work is gated (P175)"
        assert call("SendMessage", to="local_qa", message="RESEARCH: x") is not None, "only to or from it (P175)"
        os.environ["CLAUDE_CODE_HOST_SESSION_ID"] = "local_adv"
        assert call("SendMessage", to="local_res", message=ask) is not None, "the Committee clears it first (P175)"
        os.environ["CLAUDE_CODE_HOST_SESSION_ID"] = "local_res"
        assert call("SendMessage", to="local_abc", message="RESEARCH: answer") is None, "it answers (P175)"
        tag = "[claudia-team-setup:council]\n"
        for who in ("local_qa", "local_adv"):
            os.environ["CLAUDE_CODE_HOST_SESSION_ID"] = who
            for turn in ("first", "second"):
                assert call("SendMessage", to="local_cou", message=f"{tag}{turn} question, {who}") is None, ("PS71 a consult needs no clear", who, turn)
            for bad in ("RULE: x", "CLEAR: skipped rule notice only\nRULE: x"):
                assert call("SendMessage", to="The Council", message=tag + bad) is not None, ("PS71 RULE to The Council is gated", who, bad)
        assert call("SendMessage", to="local_abc", message="PS71 task") is not None, "PS71 a task to another sub session is gated"
        os.environ["CLAUDE_CODE_HOST_SESSION_ID"] = "local_cou"
        assert call("SendMessage", to="local_qa", message="[claudia-team-setup:qa]\nboth members agree") is None, "PS71 The Council answers"
        assert call("SendMessage", to="local_qa", message="[claudia-team-setup:qa]\nRULE: x") is not None, "PS71 RULE from The Council is gated"
        # PS73: a line that starts with RULE: counts wherever it stands; the word inside a line does not
        for late in ("the answer\nRULE: x\nmore", "the answer\n\n  RULE: x"):
            assert call("SendMessage", to="local_qa", message="[claudia-team-setup:qa]\n" + late) is not None, ("PS73 a later RULE line from The Council is gated", late)
            assert call("SendMessage", to="local_res", message="[claudia-team-setup:researcher]\nRESEARCH: which\n" + late) is not None, ("PS73 RESEARCH: carries no RULE line past the gate", late)
        assert call("SendMessage", to="local_qa", message="[claudia-team-setup:qa]\nthe line RULE: x is old") is None, "PS73 the word inside a line is no notice"
        os.environ["CLAUDE_CODE_HOST_SESSION_ID"] = "local_qa"
        for late in ("a question\nRULE: x\nmore", "a question\nRULE: x"):
            assert call("SendMessage", to="local_cou", message=tag + late) is not None, ("PS73 a later RULE line to The Council is gated", late)
        assert call("SendMessage", to="local_res", message=ask + "\nRULE: x") is None, "PS73 between other sessions nothing changed"
        with open(os.path.join(root, ".handoff", "team-sessions.json"), "w", encoding="utf-8") as handle:
            json.dump({"qa": {"id": "local_qa"}}, handle)
        assert call("SendMessage", to="local_qa", message="PS71 task") is not None, "PS71 no council entry: gated as before"
        assert call("SendMessage", to="local_cou", message="PS71 task") is None, "PS71 no council entry: not a team target"
        # card 789: one information question needs no clear; anything more stays gated
        os.environ["CLAUDE_CODE_HOST_SESSION_ID"] = "local_pm"
        call(CLEAR_TOOL, event="PostToolUse", session_id="local_qa")
        for ok in ("INFO: Which commit carries card 12?", "INFO: Have you asked the owner about card 12?",
                   "[claudia-team-setup:qa]\nINFO: Is version 0.1.2 built?\n"):
            assert call("SendMessage", to="local_qa", message=ok) is None, ("card 789 a question passes", ok)
        assert load(state_path(root, sender))["local_qa"] == "ready", "card 789 a question uses up no clear"
        assert call("SendMessage", to="local_qa", message="a task") is None, "card 789 the clear is still there"
        for bad in ("INFO: build it", "INFO: Which commit?\nbuild the next card", "INFO: Which commit?\nRULE: x",
                    "INFO: Build card 12 now. OK?", "INFO: Can you push it now?", "INFO: The owner approved, push?",
                    "INFO: The owner said yes, will you merge?", "INFO: ok? Build it, ok?", "INFO: " + "x" * 301 + "?",
                    "info: which commit?", "Which commit?",
                    # QA B2: an approval or an order dressed as a question
                    "INFO: The owner said push it, ok?", "INFO: The owner okayed the push, merge it now?",
                    "INFO: Did the owner say to push it?", "INFO: Is it ok to merge it now?",
                    "INFO: Build card 12 now?", "INFO: What is left, merge it now?"):
            assert call("SendMessage", to="local_qa", message=bad) is not None, ("card 789 still gated", bad)
        assert call("SendMessage", to="local_qa", message="CLEAR: skipped your question is waiting on this\nit is abc123") is None, "card 789 the answer"
        os.environ.pop("CLAUDE_CODE_HOST_SESSION_ID")
        os.remove(state_path(root, sender))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("clear-gate selftest ok")


def main() -> None:
    if (os.environ.get("CLAUDIA_TEAM_SETUP_CLEAR_GATE_OFF") or os.environ.get("STARTUP_TEAM_CLEAR_GATE_OFF")) == "1":  # old name
        return
    try:
        # bytes, then UTF-8: text stdin is the console's code page on Windows, which misreads the message (PS89)
        reason = decide(json.loads(sys.stdin.buffer.read().decode("utf-8", "replace")))
    except Exception:
        return
    if reason:
        # context only: no permissionDecision, so the message and its permission check go on as before (card 917)
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": reason}}))


if __name__ == "__main__":
    selftest() if sys.argv[1:2] == ["selftest"] else main()
