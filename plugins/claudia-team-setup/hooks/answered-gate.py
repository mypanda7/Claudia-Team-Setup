"""Answered gate: no redundant build / green-light question (owner, 2026-11-25).

The owner's answers to a proposal's or plan's questions are its green light. A question that asks
the owner to approve a build ("1 = yes, build", "Build it ...?", "green light") is denied unless it
is about something the owner has NOT answered yet (it starts with `New:`); a `Verify:` / `Clarify:`
question checks an answer and never asks for a build. In a session started from another session
(CLAUDE_CODE_CHILD_SESSION=1) AskUserQuestion is denied: the app shows that dialog in the parent;
the session asks with its `wrap_up` question instead (owner, 2026-11-25). No owner question passes between sessions
(owner, 2026-11-25, P41): a message to another session (SendMessage, send_message) that carries an owner
question for it to ask goes out with a reminder (owner, 2026-12-27, card 917); a dialog that asks one on another
session's behalf is denied.
Sessions may ask each other for information (owner, 2026-12-25): one `INFO: ...?` line may ask whether the owner was
asked or has an open question, and in an owner rule quoted right after its `(owner, <date>):` mark the closing words `before you ask the owner`
are not read (card 789).
One message also gets no reminder although it has the words of a relay: the report "<title> has an open question for the owner in this
session" (or "in its own session", or with no ending), listed titles only. Beside it only a role tag and one closed
`CLEAR: skipped card|row <numbers> is|are [still] open|pending|queued|in progress [with you]` line may stand, before it.
Every field sent must be that, or a cut copy of it ending in an ellipsis (PS89).
A Team Hub question (`hub.py ask`) gets the same checks (P202): only the session itself runs it, never a sub-agent
(the hook input carries `agent_id`), only from Bash, and only as one command of its own with the text in one quoted
heredoc the gate can read (P202); a sub-agent's `hub.py note` or `hub.py preview` is denied too (P202); `ask --card <digits>` is allowed (P231). A hub call is a Python program
running a hub.py path, read with line continuations joined, quotes removed and any case (P202). A command with no
Python program running hub.py (grep, git log) passes (P202). Not seen: a path held in a variable, another file name,
hub.py run directly, eval or a glob; a command that only quotes "python hub.py ask" is denied (P202).
The hook wrapper `hub-chat.sh` passes every subcommand to hub.py, so a call of it (the command's first word, or after
a shell program's name) is a hub call too: a sub-agent's ask or note through it is denied, and an ask through it is
denied for everyone, as it is not the one shape (P202). Not seen: the wrapper after any other word (env, timeout) (P202).
A call that is captured or follows an assignment is read the same (P202): `$(` or a backtick pair opens a command of
its own and `NAME=value` words before a command are skipped (P202), so `r=$(bash hub-chat.sh note 1)`, its backtick
form, `X=1 ./hub-chat.sh note 1` and `q=$(python hub.py ask ...)` are hub calls, the last not the one shape (P202).
May be missed: a backtick capture glued to a word when a stray backtick comes before it (P202). Not seen: the wrapper
as a command's first word after `X="a b"` or `X=$(date)`, a value holding a space or a capture (P202).
A listed team session's question dialog or `wrap_up` question is denied, whether Claudia is up or not (M0899): it goes
through `hub.py ask` (P274). A second question is marked on its card as `(question queued: <session>)` (M0899). Still in the session: a question starting `Claudia cannot:`, for one a Claudia
answer would not count for (P205), a button click that lets the session start sessions, a question the owner asked in his own words to be asked in the
session (PS12), or an ask that is refused, cannot be run or exits 1 for a reason other than "too many questions" (P274).
Exit 5 (no open card) and exit 7 (a waiting dry run no Ready to push card carries) are no such reason: name or make the card
with --card (PS59), or put the card in Ready to push or add a `No ready card: <reason>` line (card 887), and ask again.
PreToolUse on AskUserQuestion, the app's wrap_up question, the session messaging tools and the shell tools (P202).
CLAUDIA_TEAM_SETUP_ANSWERED_GATE_OFF=1 turns it off. Any error lets the call through, with one line that says so (M0899).
Python 3.9+, standard library only.
Exit 6 of an ask (its preview cannot be shown) is no such reason either: fix the preview and ask again (card 715).
"""
import importlib.util
import json
import os
import re
import sys
import time

BUILD = re.compile(r"(?i)(\b1\s*=\s*(yes,?\s*)?build\b|\bbuild (it|from it|this|as (shown|planned))\b"
                   r"|\b(give|your) green[ -]?light\b|\bgreen[ -]?light (for|to|on)\b"
                   r"|\bapprove (the |this )?(design|proposal|plan|build)\b|\b(design|proposal|plan) approved\b"
                   r"|\b(go ahead|proceed) with (the |this )?(build|plan|design|proposal)\b"
                   r"|\b(start|ready to|ok to|okay to) (build|implement)\w*\b|\bstart building\b)")
# Only `New:` (a part the owner has not answered) may ask for a build; Verify:/Clarify: check an answer.
NEW = re.compile(r"(?i)^\s*(\*\*)?new:")
# A question handed to another session to ask the owner, or asked here for another session (P41).
RELAY = re.compile(r"(?i)(\b(ask|put|pass|relay|forward|check)\w* (it |this |that |this question |the question |these )?(to |with )?(the )?owner\b"
                   r"|\b(owner|open) question (for|from) \w+\b|\bquestion for the owner\b|\bneeds? the owner'?s? (answer|1)\b"
                   r"|\bon behalf of\b|^\s*(request|question) from \w+|\b\w+ (asks|is asking|wants to know)\s*:)")
# PS89: the report the team's rules order. Whole message only and no free word, as a question fits in any free text.
WHO = (r"(?:(?:AI )?(?:Tech Lead|Project Manager|Team Optimization|Advisory Committee|Sales Manager)|Business Analyst|Designer"
       r"|(?:(?:Lead|Full Stack|Android|Apple) )?Developer|QA(?: Engineer)?|DevOps|Security|Legal(?: Team)?|GTM|Researcher"
       r"|The Council|Lead Gen Specialist|Lead Manager|Lead Nurturer|Account Manager|Community Manager|Ads Manager)")
SLUG = (r"(?:tech-lead|project-manager|optimization|advisor|sales-manager|business-analyst|designer|developer|fullstack"
        r"|android|apple|qa|devops|security|legal|gtm|researcher|council|lead-gen|lead-manager|lead-nurturer"
        r"|account-manager|community-manager|ads-manager)")
REPORT = re.compile(r"(?i)\s*(?:\[(?:claudia-team-setup|startup-team):(?:" + SLUG + "|" + WHO + r")\]\s*)?"
                    r"(?:CLEAR: skipped,? (?:card|row)s? [0-9]{1,5}(?:(?:, | and )[0-9]{1,5}){0,9} (?:is|are) (?:still )?"
                    r"(?:open|pending|queued|in progress)(?: with you)?\.?[ \t]*\r?\n\s*)?"
                    + WHO + r" has an open question for the owner(?: in (?:this|its own) session)?\.?\s*")
# card 789: sessions ask each other for information (owner, 2026-12-25). One `INFO:` line is a question to the reader, not
# one to hand to the owner; it lifts only the two status questions below, and only with no header colon (card 789).
INFO = re.compile(r"\s*(?:\[(?:claudia-team-setup|startup-team):(?:" + SLUG + "|" + WHO + r")\]\s*)?"
                  r"INFO: (?:(?![.!;]\s)[^\n?\uff1f]){1,300}\?\s*")
NOT_INFO = re.compile(r"(?i)\b(approv\w*|green[ -]?li\w*|go[- ]ahead|yes|please|(?:can|could|will|would) you)\b"
                      r"|\bowner(?:'|\u2019)?s? 1\b")
STATUS = re.compile(r"(?i)\b(?:(?:have|has) \w+ (?:already )?asked|did \w+ ask) the owner\b"
                    r"|\b(?:is there|do you have|have you) (?:an |any )?open question (?:for|from) (?:the )?\w+")
# card 789: a status question that also carries a choice or the question itself is not lifted.
CHOICE = re.compile(r"(?i),|\b(or|whether|which|if|should|shall|to \w+)\b|\d[ \t]*[=)]")
# card 789: text cannot tell a quoted rule from an order in quotes, so one phrase is lifted: `before [you] ask[ing] the
# owner` closing a quote that follows its mark, where nothing to ask can come after it (QA B1).
QUOTED = re.compile(r"(\(owner, \d{4}-\d\d-\d\d(?:, [A-Z]{1,2}\d{1,4})?\):? ?[\"\u201c]"
                    r"[^\"\u201c\u201d\n?\uff1f]{0,400}?\b[Bb]efore (?:you )?ask(?:ing)?) the owner(?=[.!]?[\"\u201d])")
SEND = ("SendMessage", "mcp__ccd_session_mgmt__send_message", "mcp__ccd_session__send_message")
SHELLS = ("Bash", "PowerShell", "Monitor")
PYTHON = re.compile(r"python[\d.]*w?(\.exe)?|py(\.exe)?")  # a Python program's file name, lower case (P202)
SHELL = re.compile(r"(ba|z|da|k|a)?sh(\.exe)?")  # a shell program's file name, lower case (P202)
ASSIGN = re.compile(r"[A-Za-z_]\w*=.*")  # a `NAME=value` word, which may stand before a command's first word (P202)
CAPTURE = "\0"  # put where `$(` or a backtick pair opens: a command of its own starts there (P202)
# One shell word: double-quoted with nothing expanded, single-quoted, or bare with no shell character (P202).
WORD = r"""(?:"(?:[^"\\$`\n]|\\[^"\\$`\n])*"|'[^'\n]*'|[^\s"'\\<>|&;(){}`$#*?\[\]]+)"""
# The one ask the gate allows: the whole first line is Python, hub.py, ask, its options and a quoted heredoc (P202).
ASK = re.compile(r"\s*(" + WORD + r")(?:[ \t]+-[A-Za-z0-9]+)*[ \t]+(" + WORD + r")[ \t]+ask"
                 r"(?:[ \t]+--(?:(?:project|state-dir)[ \t]+" + WORD + r"|card[ \t]+[0-9]+))*"
                 r"[ \t]+<<(-?)[ \t]*(['\"])([A-Za-z_][\w.-]*)\4[ \t]*\r?\n")
RELAY_DENY = ("Answered gate (owner, 2026-11-25): no owner question passes between sessions. This asks a question "
              "for another session; that session asks it in its own session. Send it back there.")
BUILD_DENY = ("Answered gate: \"do not ask me questions that have already been answered\"; the owner's answers "
              "to the proposal's or plan's questions are its green light: do not ask for a build 1/0 "
              "(owner, 2026-11-25). Mark it approved (`APPROVED <YYYY-MM-DD>: <the owner's answers>` / "
              "`GREEN LIGHT: APPROVED BY ANSWERS (<quotes>)`) and go on. Ask only about a part the owner "
              "has not answered, starting the question with `New:` and naming that part, or check an "
              "answer with `Verify:` / `Clarify:`.")
HUB_AGENT_DENY = ("Answered gate: Only the session itself asks the owner through Team Hub; return the question to "
                  "the session that ran you.")
HUB_SHELL_DENY = "Answered gate: run Team Hub's ask, note and preview with the Bash tool, so this gate can read them."
HUB_INLINE_DENY = ("Answered gate: Put the question inline, as a command of its own: python hub.py ask <<'EOF' ... EOF "
                   "(a quoted delimiter; no file, pipe, group, exec, other redirect or second command).")


# The one mark that keeps a team session's question in the session: the session says so itself, no word is guessed
# from the question (P274).
STAYS = re.compile(r"(?i)^\s*(\*\*)?claudia cannot:(\*\*)?\s*")
BOX_DENY = ("Answered gate (P274): a team session's question goes to Claudia, not in the box or dialog: ask it with "
            "hub.py ask and a quoted heredoc (P274). If Claudia is off, open her where the rules allow it and ask again, or use `Claudia cannot:` (M0899). A second "
            "one is refused: mark it on its card as `(question queued: <session>)` and ask it after the answer is read (card 772). On exit 3 or 'too many "
            "questions' mark it the same way and carry on (P274). Start the question with `Claudia cannot:` only when a Claudia answer would not count (a "
            "permission, settings, CLAUDE.md, trust, install, plugin, hook or protection question, P205), a click on a box "
            "button is what lets the session start sessions, the owner asked in his own words for it to be asked in the "
            "session (PS12), or hub.py ask is refused, cannot be run or exits 1 for another reason (P274). Exit 5 (no "
            "open card) and exit 7 (a waiting dry run no Ready to push card carries) are no such reason: name or make the card "
            "with --card (PS59), or put the card in Ready to push or add a line `No ready card: <reason>` to the question "
            "(card 887), and ask again.")

BOX_DENY += (" Exit 6 (the question's preview cannot be shown) is no such reason either: fix the preview as the refusal "
             "says and ask again (card 715).")


def team_session(payload: dict, env=None) -> bool:
    """True for a session on its project's list, whether Claudia is up or not: no side evidence can turn the gate off (M0899)."""
    env = os.environ if env is None else env
    host = env.get("CLAUDE_CODE_HOST_SESSION_ID")
    if not host:
        return False
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "skills", "team-hub", "scripts", "hub.py")
    spec = importlib.util.spec_from_file_location("hub", path)
    hub = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hub)
    project = os.path.abspath(env.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or os.getcwd())
    while not hub.has_team(project) and os.path.dirname(project) != project:
        project = os.path.dirname(project)
    if hub.has_team(project) and hub.load_registry(project) is None:
        raise ValueError("the session list cannot be read")  # else it reads as "not listed", a silent off (M0899)
    return hub.team_host(host, project)


def texts(tool: str, args: dict):
    """(question, [option labels and descriptions]) pairs the owner would see."""
    if tool == "AskUserQuestion":
        for q in args.get("questions") or []:
            opts = [str(o.get(k, "")) for o in q.get("options") or [] for k in ("label", "description")]
            yield str(q.get("question", "")), opts
    elif args.get("ask"):
        yield str(args.get("ask")), [str(a.get("label", "")) for a in args.get("actions") or []]


def nested(env=None) -> bool:
    """A session the app started from another session (its dialogs show in the parent)."""
    return (env if env is not None else os.environ).get("CLAUDE_CODE_CHILD_SESSION") == "1"


def question_reason(question: str, opts):
    """Deny text for a relayed question or a build question that is not `New:`, else None (P202)."""
    if RELAY.search(question):
        return RELAY_DENY
    if NEW.match(question):
        return None
    if BUILD.search(question) or any(BUILD.search(o) for o in opts):
        return BUILD_DENY
    return None


def name(word: str) -> str:
    """A path's file name, lower case, read both with and without its backslashes (P202)."""
    return "/".join((re.split(r"[/\\]", word)[-1], word.replace("\\", "").split("/")[-1])).lower()


def hub_calls(cmd: str):
    """The subcommand of each Python program running a hub.py path, continuations joined and quotes removed (P202)."""
    # A capture is cut off the word it is glued to: `r=$(bash ...)` reads `r=`, CAPTURE, `bash`, never `r=bash` (P202).
    # shortcut: backticks pair left to right, so a stray one before a capture misreads it; a tokenizer if that bites (P202).
    flat = re.sub(r"`([^`]*)`", r"$(\1)", re.sub(r"\\\r?\n", "", cmd)).replace("$(", " " + CAPTURE + " ")
    # Braces, parentheses, stray backticks and `$` are dropped, not split on: `${ROOT}/hub.py` (P202).
    flat = re.sub(r"[\"'${}()`]", "", flat)
    for seg in re.split(r"[;&|<>\n]", flat):
        words = seg.split()
        for j, w in enumerate(words):
            before = [n for v in words[:j] for n in name(v).split("/")]
            # A command's first word: only `NAME=value` words between it and the segment's or the capture's start (P202).
            first = all(ASSIGN.fullmatch(v) for v in " ".join(words[:j]).split(CAPTURE)[-1].split())
            # The hook wrapper hub-chat.sh, run directly or by a shell, is a hub call like Python running hub.py (P202).
            if ("hub.py" in name(w).split("/") and any(PYTHON.fullmatch(n) for n in before)
                    or "hub-chat.sh" in name(w).split("/") and (first or any(SHELL.fullmatch(n) for n in before))):
                yield next((v.replace("\\", "").lower() for v in words[j + 1:] if not v.startswith("-")), "")


def unquote(word: str) -> str:
    return word[1:-1] if word[:1] in "'\"" else word


def ask_body(cmd: str):
    """The question of the one allowed ask shape, or None for any other shape (P202)."""
    m = ASK.match(cmd)
    if not m or not PYTHON.fullmatch(name(unquote(m.group(1))).split("/")[0]) \
            or name(unquote(m.group(2))).split("/")[0] != "hub.py":
        return None
    lines = cmd[m.end():].split("\n")
    for k, line in enumerate(lines):
        if (line.rstrip("\r").lstrip("\t") if m.group(3) else line.rstrip("\r")) == m.group(5):
            # The closing line ends the command: nothing may follow it (P202).
            return "\n".join(lines[:k]) if not "\n".join(lines[k + 1:]).strip() else None
    return None


def hub_gate(payload: dict, tool: str):
    """Deny text for a Team Hub ask or note this gate cannot check or that fails its checks, else None (P202)."""
    args = payload.get("tool_input") or {}
    cmd = (str(args.get("command", "")) if tool == "Bash"
           else " ".join(v for v in args.values() if isinstance(v, str)))  # other tools' input keys unchecked (P202)
    subs = {s for s in hub_calls(cmd) if s in ("ask", "note", "preview")}
    if not subs:
        return None
    if payload.get("agent_id"):
        return HUB_AGENT_DENY
    if tool != "Bash":
        return HUB_SHELL_DENY
    if "ask" not in subs:
        return None
    body = ask_body(cmd)
    return HUB_INLINE_DENY if body is None else question_reason(body, [])


def report_only(args: dict) -> bool:
    """True when every field sent is the closed report, or a copy of it cut off with an ellipsis (PS89)."""
    parts = [str(args[k]) for k in ("message", "text", "content", "prompt", "summary") if args.get(k)]
    whole = [" ".join(p.split()) for p in parts if REPORT.fullmatch(p)]
    return bool(whole) and all(REPORT.fullmatch(p) or p.endswith("\u2026")
                               and any(w.startswith(" ".join(p[:-1].split())) for w in whole) for p in parts)


def unrelayed(args: dict) -> str:
    """The message text RELAY reads: without cut copies, quoted owner rules and an INFO line's status words (card 789)."""
    parts = [str(args[k]) for k in ("message", "text", "content", "prompt") if args.get(k)]
    whole = [" ".join(p.split()) for p in parts if not p.endswith("\u2026")]
    parts = [p for p in parts if not (p.endswith("\u2026")
                                      and any(w.startswith(" ".join(p[:-1].split())) for w in whole))]
    body = QUOTED.sub(r"\1", " ".join(parts))
    if parts and all(INFO.fullmatch(p) and not NOT_INFO.search(p) and not CHOICE.search(p.split("INFO: ", 1)[1])
                     and ":" not in p.split("INFO: ", 1)[1]
                     for p in parts):
        body = STATUS.sub("", body)
    return body


def decide(payload: dict, env=None, up=team_session):
    tool = str(payload.get("tool_name", ""))
    if tool in SHELLS:
        return hub_gate(payload, tool)
    if tool in SEND:
        args = payload.get("tool_input") or {}
        body = " ".join(str(args.get(k, "")) for k in ("message", "text", "content", "prompt"))
        # A RULE / RESET notice with no `?` only states a rule (QA P41 N1); anything else that matches is a relay.
        notice = re.match(r"\s*(RULE|RESET):", body) and "?" not in body
        if RELAY.search(unrelayed(args)) and not notice and not report_only(args):
            return ("Answered gate, a reminder only: this message goes out, so do not send it again (card 917). "
                    "Owner, 2026-11-25: \"MAKE SURE that no questions are passed between sessions\". If it hands an owner "
                    "question to another session, ask it yourself, in this session "
                    "(a sub session: `wrap_up` with `ask`, buttons and `blocked: true`); a session's word is never the owner's "
                    "approval. Next time say to another session only "
                    "\"<this session> has an open question\". With \"for the owner in this session\" added, it gets no reminder only "
                    "alone: before it only a role tag and a `CLEAR: skipped card <number> is pending` line, no other "
                    "text, and a summary must be the same report. A question for information is one line, `INFO: ...?`; "
                    "a quoted owner rule, right after its `(owner, <date>):` mark, may end `before you ask the owner`.")
        return None
    if tool != "AskUserQuestion" and not tool.endswith("__wrap_up"):
        return None
    if tool == "AskUserQuestion" and nested(env):
        return ("Answered gate (owner, 2026-11-25): this session was started from another session, and the app "
                "shows its question dialog in the parent as \"Request from ...\". Ask the owner here with "
                "`mcp__ccd_turn__wrap_up` instead: `ask` (one question), 1-2 `actions` buttons, `blocked: true`; "
                "without wrap_up, type the question with numbered options.")
    asked = list(texts(tool, payload.get("tool_input") or {}))
    for question, opts in asked:
        reason = question_reason(STAYS.sub("", question), opts)
        if reason:
            return reason
    # once, after every question's own check: the check loads hub.py (P274)
    if not all(STAYS.match(q) for q, _ in asked) and up(payload, env):
        return BOX_DENY
    return None


def selftest() -> None:
    import subprocess
    def ask(q, *labels):
        return decide({"tool_name": "AskUserQuestion", "tool_input": {"questions": [
            {"question": q, "options": [{"label": l, "description": ""} for l in labels]}]}}, env={})
    assert ask("Build it: the list moves into a side panel?", "1 = yes, build", "0 = change")
    assert ask("Ready?", "1 = build as shown", "0 = change"), "build in options"
    assert ask("Give the green light for the side panel?", "Yes", "No")
    assert ask("New: the panel heading was never asked. Use \"Filters\"?", "Filters", "Browse") is None
    assert ask("Verify: you chose 'From the widest size'. Still right?", "Yes", "No") is None
    assert ask("Verify (still waiting): the hint would read X. Build it?", "1 = yes, build"), "verify+build"
    q = {"tool_name": "AskUserQuestion", "tool_input": {"questions": [{"question": "Phones?", "options": []}]}}
    assert decide(q, env={"CLAUDE_CODE_CHILD_SESSION": "1"}), "nested dialog denied"
    assert decide(q, env={}) is None, "top-level dialog passes"
    assert decide({"tool_name": "mcp__ccd_turn__wrap_up", "tool_input": {"ask": "Phones?"}},
                  env={"CLAUDE_CODE_CHILD_SESSION": "1"}) is None, "nested wrap_up passes"
    assert ask("Phones: keep the strip or move it?", "Keep the strip (Recommended)", "Move it") is None
    assert ask("Finish the team setup now?", "Finish setup", "Not now") is None
    assert decide({"tool_name": "mcp__ccd_turn__wrap_up", "tool_input": {"ask": "Build from it?",
                   "actions": [{"label": "1 = yes, build"}]}}, env={})
    assert decide({"tool_name": "mcp__ccd_turn__wrap_up", "tool_input": {"ask": "Push claudia-team-setup to main?",
                   "actions": [{"label": "Yes, push"}]}}, env={}) is None
    for miss in ("Go ahead with the build?", "Shall I start building?", "Is the design approved?",
                 "Ready to build?", "Proceed with the plan?", "OK to implement?"):
        assert ask(miss, "Yes", "No"), miss
    assert ask("Should the green light indicator on the status badge be shown?", "Yes", "No") is None
    assert decide({"tool_name": "Bash", "tool_input": {"command": "echo build it"}}) is None
    for relay in ("Please ask the owner: keep the strip?", "Open question for Designer: which line?",
                  "Designer asks: which line?", "Pass this to the owner: 1 or 0?"):
        assert decide({"tool_name": "SendMessage", "tool_input": {"to": "x", "message": relay}}), relay
    assert decide({"tool_name": "SendMessage", "tool_input": {"to": "x", "message": "Designer has an open question"}}) is None
    assert decide({"tool_name": "SendMessage", "tool_input": {"message": "You have an open question: ask it in your session"}}) is None
    assert decide({"tool_name": "mcp__ccd_session_mgmt__send_message", "tool_input": {"message": "RULE: never re-ask"}}) is None
    for ok in ("RULE: never ask the owner a question that is already answered.",
               "RESET: before new task. Sub sessions ask the owner with wrap_up."):
        assert decide({"tool_name": "SendMessage", "tool_input": {"message": ok}}) is None, ok
    for miss in ("Ask owner: which?", "Check with the owner whether X?", "Put this question to the owner: A or B?",
                 "Please ask the owner whether to keep the strip.", "RULE: ask the owner: A or B?"):
        assert decide({"tool_name": "SendMessage", "tool_input": {"message": miss}}), miss
    def sent(text):
        return decide({"tool_name": "SendMessage", "tool_input": {"to": "x", "message": text}})

    # PS89: the one report the team's rules order passes, and only as the whole of every field
    say = "Designer has an open question for the owner in this session."
    tag, clear = "[claudia-team-setup:designer]", "CLEAR: skipped card 12 is still open"
    both = tag + "\n" + clear + "\n" + say

    def fields(**args):
        return decide({"tool_name": "SendMessage", "tool_input": dict({"to": "x"}, **args)})

    for ok in (say, "Lead Developer has an open question for the owner in its own session.",
               "GTM has an open question for the owner", tag + " " + say,
               "[startup-team:QA Engineer]\n" + say, clear + "\n" + say, both,
               "CLEAR: skipped, rows 3, 4 and 5 are pending with you.\r\n" + say):
        assert sent(ok) is None, "PS89 the report alone passes: " + ok
    for ok in ({"message": say, "content": say[:40] + "\u2026"}, {"message": both, "content": both[:50] + "\u2026"},
               {"message": say, "summary": say}, {"content": say}):
        assert fields(**ok) is None, "PS89 a cut copy or the same summary passes: " + str(ok)
    for stop in ("[claudia-team-setup:take it to him]\n" + say,
                 "CLEAR: skipped its work is pending\n" + say, say + "\nCLEAR: skipped its work is pending",
                 "Keep the strip or drop it has an open question for the owner", say + "\u200b"):
        assert sent(stop), "PS89 words beside the report: " + stop
    for stop in ({"message": say, "content": "Keep or drop the strip?"}, {"message": say, "content": "Keep or drop\u2026"},
                 {"message": "Ask the owner: keep or drop?", "content": say},
                 {"message": say, "summary": "Ask him: keep or drop"}):
        assert fields(**stop), "PS89 another field is read too: " + str(stop)
    # PS89: the program reads the hook's bytes as UTF-8, whatever the code page (the cp1252 one is forced here)
    def piped(tool="SendMessage", more=None, **args):
        env = dict(os.environ, PYTHONIOENCODING="cp1252", **(more or {}))
        env.pop("CLAUDIA_TEAM_SETUP_ANSWERED_GATE_OFF", None)
        env.pop("STARTUP_TEAM_ANSWERED_GATE_OFF", None)
        env.pop("CLAUDE_CODE_CHILD_SESSION", None)
        raw = json.dumps({"tool_name": tool, "tool_input": args}, ensure_ascii=False).encode("utf-8")
        return subprocess.run([sys.executable, "-B", os.path.abspath(__file__)], input=raw, env=env,
                              capture_output=True, check=True).stdout

    assert not piped(message=say, content=say[:40] + "\u2026"), "PS89 a cut copy sent as raw UTF-8 passes"
    said = json.loads(piped(message="Please ask the owner\u2014keep the strip?"))["hookSpecificOutput"]
    assert set(said) == {"hookEventName", "additionalContext"}, "card 917: a relay is reminded, never stopped"
    # card 917: only the message part; the same words in a dialog, a wrap_up or a hub ask are still denied
    for tool, args in (("AskUserQuestion", {"questions": [{"question": "Designer asks: which line?", "options": []}]}),
                       ("mcp__ccd_turn__wrap_up", {"ask": "Designer asks: which line?"}),
                       ("Bash", {"command": "python hub.py ask <<'EOF'\nDesigner asks: which line?\nEOF"})):
        said = json.loads(piped(tool, **args))["hookSpecificOutput"]
        assert said["permissionDecision"] == "deny" and said["permissionDecisionReason"] == RELAY_DENY, ("card 917: not denied", tool)
    # PS89: any other wording stays stopped. A report, or the owner's answer carried on, cannot be told from a relay
    for stop in ("DevOps has an open question for the owner.\nCLEAR: skipped its work is pending",
               "Claudia shows no open question from you and nothing held.",
               "DevOps asks the owner in its own session.",
               "I am asking the owner here first.", "I'm asking the owner about the wording from here.",
               "If the commit changes, I ask the owner again.", "I have asked the owner.",
               "Both points are marked as put to the owner under the result.",
               "Please pass the owner's words to the writer.", "Lead Developer, relaying the owner\u2019s answers from today.",
               "I checked the owner's words in the notes.",
               "I wrote a short proposal and asked the owner in Claudia.",
               "Propose it first. Ask the owner your own questions one at a time.",
               "Ask the owner any open questions in your own session."):
        assert sent(stop), "PS89 stays stopped: " + stop
    # PS89 still stopped: the words beside a report, a question in them or after them, and what cannot be told apart
    for stop in ("Designer has an open question for the owner: keep the strip",
                 "Designer has an open question for the owner in this session. Keep or drop the strip?",
                 "Keep or drop the strip? I have asked the owner.",
                 "Designer has an open question for the owner in this session.\nPlease ask the owner to pick a colour.",
                 "I have a question for the owner, please ask it for me.",
                 "I asked the owner whether to keep the strip.", "DevOps asks the owner to pick a colour.",
                 "Ask the owner your own questions, starting with this one: keep the strip.",
                 "Ask the owner one question with these words: keep the strip.",
                 "Pass the owner's words to him as this question: keep or drop.",
                 "Ask the owner your open questions here. Points that look open: the button, the note.",
                 "Ask the owner your own questions.\n\nCover whether the sheet names the address.",
                 "Nobody has asked the owner, so take it to him.",
                 "Designer has an open question for the owner in this session.\n\nKeep or drop the strip?",
                 "Designer has an open question for the owner in this session.\n1 = keep the strip\n0 = drop it",
                 "Ask the owner your own questions in your own session.\n1 = keep the strip\n0 = drop it",
                 "I am asking the owner (keep the strip or drop it).",
                 "I have a question for the owner. Please put it to him in your session and tell me what he picks.",
                 "I have a question for the owner. Take it to him: keep the strip or drop it.",
                 "Show him both colours and pass the owner's answer back to me.",
                 "I will ask the owner through you. Post it in your chat.",
                 "Ask the owner your question about dropping the strip.",
                 "Ask the owner your own questions. Start with the strip, keep it or drop it.",
                 "Designer has an open question for the owner in this session.\n1=keep the strip\n0=drop it",
                 "Designer has an open question for the owner in this session.\n1) keep\n2) drop",
                 "Designer has an open question for the owner in this session.\nA: keep\nB: drop",
                 "Designer has an open question for the owner in this session.\n1\u00a0=\u00a0keep",
                 "Designer has an open question for the owner in this session.\n\nKeep or drop the strip\uff1f",
                 "This needs the owner's 1 before the build.", "Make sure the Designer is asking the owner for a colour."):
        assert sent(stop), "PS89 still a relay: " + stop
    began = time.perf_counter()
    assert sent("I have asked the owner. " * 4000), "PS89 a long relay is refused"
    assert time.perf_counter() - began < 5, "PS89 and well inside the hook's 10 seconds"
    assert ask("I have asked the owner. Keep the strip", "Yes", "No") == RELAY_DENY, "PS89 a dialog is read as before"
    assert ask("Request from Designer: which line?", "A", "B"), "asked for another session"
    assert ask("The Designer asks: which line?", "A", "B"), "asked for another session"
    legal = "[claudia-team-setup:legal]\nLEGAL: Does the terms page need an age clause? Context: sign-up asks the age."
    assert decide({"tool_name": "SendMessage", "tool_input": {"to": "x", "message": legal}}) is None, "LEGAL task passes (P46)"

    def sh(cmd, tool="Bash", **extra):  # a shell call as its hook input, with made-up ids (P202)
        return decide(dict({"tool_name": tool, "tool_input": {"command": cmd}}, **extra), env={})

    hub = 'python "/x/skills/team-hub/scripts/hub.py" '
    q = hub + "ask <<'EOF'\nWhich colour for the badge?\n1 = blue\n2 = grey\nEOF"
    assert sh(q) is None, "session ask passes"
    assert sh(hub + "ask --state-dir /tmp/s <<\"Q\"\nWhich?\nQ\n") is None, "double-quoted delimiter passes"
    assert sh(hub + "ask <<'Q'\nWhich?\nQ\necho done") == HUB_INLINE_DENY, "a second command after the ask denied"
    assert sh(hub + "ask <<'EOF'\nfine \\\nBuild it?\nEOF") == BUILD_DENY, "a body line ending in a backslash is read as is"
    assert sh("python \"C:\\Users\\A B\\hub.py\" ask <<'EOF'\nBuild it?\nEOF") == BUILD_DENY, "a path with a space is read"
    assert sh(hub + "ask <<-'EOF'\nWhich?\n\tEOF") is None, "<<- with a tab before the closer passes"
    assert sh(q, agent_id="a1", agent_type="executor") == HUB_AGENT_DENY, "sub-agent ask denied"
    typed = hub + "ask --card 3 <<'EOF'\nPush it live?\n1. Yes\n0. Not yet\nTyped yes: needed\nEOF"
    assert sh(typed) is None and sh(typed, agent_id="a1") == HUB_AGENT_DENY, "card 915: the marked ask is the session's alone"
    assert sh(hub + "note 3 <<'EOF'\nmoved\nEOF", agent_id="a1") == HUB_AGENT_DENY, "sub-agent note denied"
    assert sh(hub + "note 3 <<'EOF'\nmoved\nEOF") is None, "session note passes"
    assert "Exit 5 (no open card) and exit 7 " in BOX_DENY and " are no such reason" in BOX_DENY, "card 887: exit 7 is no reason to ask here"
    cq = hub + "ask --card 3 --project X <<'EOF'\nWhich?\nEOF"
    assert sh(cq) is None and sh(hub + "ask --project X --card 3 <<'EOF'\nWhich?\nEOF") is None, "ask --card <n> passes for the session"
    assert sh(cq, agent_id="a1") == HUB_AGENT_DENY, "sub-agent ask --card denied"
    assert sh(hub + "ask --card x <<'EOF'\nWhich?\nEOF") == HUB_INLINE_DENY, "a non-digit card is not the one shape"
    assert sh(hub + "ask --card 3;id <<'EOF'\nWhich?\nEOF") == HUB_INLINE_DENY, "no second command after --card"
    assert sh(hub + "preview Demo http://localhost:5173/", agent_id="a1") == HUB_AGENT_DENY, "sub-agent preview denied"
    assert sh(hub + "preview Demo http://localhost:5173/") is None, "session preview passes"
    assert sh(hub + "preview Demo http://localhost:5173/", tool="PowerShell") == HUB_SHELL_DENY, "PowerShell preview denied"
    assert sh(q, tool="PowerShell") == HUB_SHELL_DENY, "PowerShell ask denied"
    assert sh(q, tool="Monitor") == HUB_SHELL_DENY, "Monitor ask denied"
    assert sh(hub + "note 3 <<'EOF'\nx\nEOF", tool="PowerShell") == HUB_SHELL_DENY, "PowerShell note denied"
    for bad in (hub + "ask <<EOF\nWhich $(whoami)?\nEOF", hub + "ask < q.txt", "cat q.txt | " + hub + "ask",
                "echo x | " + hub + "ask <<'EOF'\nWhich?\nEOF", hub + "ask <<< 'Which?'", hub + "ask <<'EOF'\nWhich?",
                hub + "ask < q.txt <<'EOF'\nWhich?\nEOF", hub + "ask", q + "\n" + hub + "ask < q.txt"):
        assert sh(bad) == HUB_INLINE_DENY, "not inline: " + bad
    assert sh(hub + "ask <<'EOF'\nBuild it: the list moves into a side panel?\nEOF") == BUILD_DENY, "build ask denied"
    assert sh(hub + "ask <<'EOF'\nNew: the heading was never asked. Build it with \"Filters\"?\nEOF") is None, "New: passes"
    assert sh(hub + "ask <<'EOF'\nDesigner asks: which line?\nEOF") == RELAY_DENY, "relayed ask denied"
    assert ask(say, "Yes", "No") == RELAY_DENY, "PS89 a dialog holding the report is read as before"
    assert sh(hub + "ask <<'EOF'\n" + say + "\nEOF") == RELAY_DENY, "PS89 and so is a hub ask"
    for huge in (" " * 200000 + say + " x", say + "\n" * 200000 + "x", "CLEAR: skipped card 1" + ", 2" * 70000 + say):
        began = time.perf_counter()
        assert sent(huge), "PS89 a long send with more text is refused"
        assert time.perf_counter() - began < 5, "PS89 and well inside the hook's 10 seconds"
    for ok in ("git log --oneline -3", "echo build it", "python other.py ask <<EOF\nx\nEOF"):
        assert sh(ok) is None and sh(ok, tool="PowerShell") is None, "untouched: " + ok
    relayed = "Designer asks: build it?\nEOF"
    for spelled in ('python hub.py "ask" <<\'EOF\'\n', "python hub.py \\\nask <<'EOF'\n", "python Hub.py ask <<'EOF'\n",
                    "python h\"u\"b.py a\\sk <<'EOF'\n"):
        assert sh(spelled + relayed, agent_id="a1") == HUB_AGENT_DENY, "B1 sub-agent ask spelled: " + spelled
        assert sh(spelled + relayed), "B1 relayed ask spelled: " + spelled
    for fed in ("{ python hub.py ask # <<'EOF'\n:\nEOF\n} < q.txt", "exec < q.txt\npython hub.py ask; cat <<'EOF'\n:\nEOF",
                "echo x | {\npython hub.py ask 3<<'EOF'\n:\nEOF\n}", "python hub.py ask 3<<'EOF'\n:\nEOF"):
        assert sh(fed) == HUB_INLINE_DENY, "B2 the ask reads something else: " + fed
    assert sh("python hub.py ask <<'EOF'x\nok\nEOF\nDesigner asks: build it?\nEOFx") == HUB_INLINE_DENY, "B3 delimiter suffix"
    for said in ('grep -n "hub.py ask" notes.txt', 'git log --grep="hub.py ask"', 'grep -rn "hub.py note" .'):
        assert sh(said) is None and sh(said, agent_id="a1") is None, "B4 a mention passes: " + said
    for wrapped in ('python "${ROOT}/x/hub.py" ask <<\'EOF\'\nWhich?\nEOF', "$(command -v python) hub.py ask <<'EOF'\nWhich?\nEOF",
                    "`which python` /x/hub.py ask <<'EOF'\nWhich?\nEOF"):
        assert sh(wrapped, agent_id="a1") == HUB_AGENT_DENY, "B1 sub-agent ask through braces or a substitution: " + wrapped
    for said in ('{ grep -n "hub.py ask" notes.txt; }', 'grep -c "hub.py ask" $(ls *.md)', 'echo `date` "hub.py note"',
                 'git log --format="%(subject)" --grep="hub.py ask"'):
        assert sh(said, agent_id="a1") is None, "B4 a mention with braces or backticks passes: " + said
    wrap = 'bash "${CLAUDE_PLUGIN_ROOT}/hooks/hub-chat.sh" '
    for through in (wrap + "note 412", "bash hooks/hub-chat.sh note 412 <<'EOF'\nmoved\nEOF", wrap + "ask <<'EOF'\nWhich?\nEOF",
                    "./hooks/hub-chat.sh note 412", "cd hooks && sh Hub-Chat.sh ask <<'EOF'\nWhich?\nEOF"):
        assert sh(through, agent_id="a1") == HUB_AGENT_DENY, "sub-agent ask or note through the wrapper denied: " + through
    assert sh(wrap + "ask <<'EOF'\nWhich?\nEOF") == HUB_INLINE_DENY, "an ask through the wrapper is not the one shape"
    assert sh(wrap + "note 412") is None, "session note through the wrapper passes"
    assert sh(wrap + "note 412", tool="PowerShell") == HUB_SHELL_DENY, "PowerShell note through the wrapper denied"
    for said in ('grep -n "hub-chat.sh note" hooks.json', 'git log --grep="hub-chat.sh ask"', "bash -n hooks/hub-chat.sh",
                 wrap + "wait --no-retry", wrap + "reply"):
        assert sh(said, agent_id="a1") is None, "a wrapper mention or another subcommand passes: " + said
    for caught in ("r=$(bash hooks/hub-chat.sh note 412)", "r=`bash hooks/hub-chat.sh note 412`",
                   "q=$(python x/hub.py ask <<'EOF'\nWhich?\nEOF\n)", 'echo "$(./hooks/hub-chat.sh note 412)"',
                   "X=1 ./hooks/hub-chat.sh note 412", 'echo "x$(python x/hub.py note 3)"'):
        assert sh(caught, agent_id="a1") == HUB_AGENT_DENY, "B7 a captured hub call gets the gate's rules: " + caught
    assert sh("q=$(python x/hub.py ask <<'EOF'\nBuild it?\nEOF\n)") == HUB_INLINE_DENY, "B7 a captured ask is not the one shape"
    assert sh("r=$(bash hooks/hub-chat.sh note 412)") is None, "B7 a session's captured note passes"
    for said in ('n=$(grep -c "hub-chat.sh note" hooks.json)', 'n=`grep -c "hub.py ask" notes.txt`', 'echo `date` "hub-chat.sh note"',
                 'f=hooks/hub-chat.sh; bash -n "$f"', 'X=1 grep -rn "hub-chat.sh ask" .', 'echo $(date) hooks/hub-chat.sh note'):
        assert sh(said, agent_id="a1") is None, "B7 a mention after an assignment or capture passes: " + said
    assert BUILD_DENY.split(" (owner, 2026-11-25)")[0].endswith("do not ask for a build 1/0"), "B6 owner mark on owner words only"
    def box(q, tool="mcp__ccd_turn__wrap_up", up=True):
        args = {"ask": q} if tool.endswith("wrap_up") else {"questions": [{"question": q, "options": []}]}
        return decide({"tool_name": tool, "tool_input": args}, env={}, up=lambda *_: up)

    more = "Do you want more information on the open tasks?"
    assert box(more) == BOX_DENY and box(more, "AskUserQuestion") == BOX_DENY, "a team session's box question"
    for text in (__doc__, BOX_DENY):
        assert "Exit 6 " in text and "is no such reason either" in text, "card 715: exit 6 is no reason to ask here"
    assert box(more, up=False) is None, "not a listed team session: the box stays"
    for text in (__doc__, BOX_DENY):
        assert "(question queued: <session>)" in text and "checkpoint" not in text, "M0899: a held question is marked on its card"
    assert "If Claudia is off" in BOX_DENY and "Claudia is up" not in BOX_DENY, "M0899: the refusal does not guess whether she is on"
    for own in ("Claudia cannot: install ImageMagick?", "**Claudia cannot:** switch this session to auto mode?",
                "Claudia cannot: New: add the mid-task hook?", "**Claudia cannot:** New: build it with a hook?"):
        assert box(own) is None, "marked, stays in the session: " + own
    for hub_q in ("Push the team repo to main?", "Should the Send button be disabled while offline?",
                  "Who has permission to delete a room?", "Install ImageMagick?", "Which way, as Claudia cannot: say?"):
        assert box(hub_q) == BOX_DENY, "unmarked, goes to Claudia: " + hub_q
    assert box("Claudia cannot: Build it?") == BUILD_DENY, "the mark does not lift the build check"
    seen = []
    four = {"tool_name": "AskUserQuestion", "tool_input": {"questions": [{"question": "Q%d?" % i, "options": []}
                                                                         for i in range(4)]}}
    assert decide(four, env={}, up=lambda *_: seen.append(1)) is None and len(seen) == 1, "the session is checked once"
    assert decide({"tool_name": "mcp__ccd_turn__wrap_up", "tool_input": {"recap": "done"}}, env={}, up=lambda *_: True) is None
    assert team_session({}, env={}) is False and team_session({}, env={"CLAUDE_CODE_HOST_SESSION_ID": "x"}) is False
    # M0899: the real function, on a made-up project with no hub running and no page folder
    import tempfile
    import uuid
    with tempfile.TemporaryDirectory() as tmp:
        mine, listed = "local_%s" % uuid.uuid4(), os.path.join(tmp, ".handoff", "team-sessions.json")
        os.makedirs(os.path.join(tmp, ".handoff"))
        with open(listed, "w", encoding="utf-8") as f:
            json.dump({"designer": {"id": mine, "title": "Designer"}}, f)
        here = lambda sid: {"CLAUDE_CODE_HOST_SESSION_ID": sid, "CLAUDE_PROJECT_DIR": tmp}
        box_q = {"questions": [{"question": more, "options": []}]}
        assert team_session({}, env=here(mine)) is True, "M0899: a listed session, no hub, no page folder: the guard is on"
        assert team_session({}, env=here("local_%s" % uuid.uuid4())) is False, "M0899: an unlisted session: the guard is off"
        said = json.loads(piped("AskUserQuestion", here(mine), **box_q))["hookSpecificOutput"]
        assert said["permissionDecision"] == "deny" and said["permissionDecisionReason"] == BOX_DENY, "M0899: refused as the hook runs"
        assert not piped("AskUserQuestion", here("local_%s" % uuid.uuid4()), **box_q), "M0899: an unlisted session asks as before"
        with open(listed, "w", encoding="utf-8") as f:
            f.write("{ half a li")
        said = json.loads(piped("AskUserQuestion", here(mine), **box_q) or b'{"hookSpecificOutput": {}}')["hookSpecificOutput"]
        assert set(said) == {"hookEventName", "additionalContext"} and "did not run (ValueError)" in said["additionalContext"] \
            and "\n" not in said["additionalContext"], "M0899: a guard that breaks says so and lets the question through"
    # card 789: an information question and a quoted owner rule pass; an owner question or approval still does not travel
    rule = '(owner, 2026-01-02): "Check with the other sessions before you ask the owner."'
    for ok in ("INFO: Have you asked the owner about card 12?", "INFO: Did QA ask the owner about the label?",
               "[claudia-team-setup:qa]\nINFO: Is there an open question from Legal on card 12?",
               "INFO: Do you have an open question for the owner on card 12?", "The rule " + rule,
               "[claudia-team-setup:qa]\nRULE " + rule):
        assert sent(ok) is None, "card 789 passes: " + ok
    for ok in ("INFO: Is there an open question from Legal on card 12?", "The rule " + rule):
        assert fields(message=ok, content=ok[:len(ok) - 6] + "\u2026") is None, "card 789 with its cut copy: " + ok
    for stop in ("INFO: ask the owner: keep or drop?", "INFO: Ask the owner which colour?",
                 "INFO: Designer asks: which line?", "INFO: Open question for Designer: which line?",
                 "INFO: Have you asked the owner: keep or drop?", "INFO: Can you have him ask the owner?",
                 "INFO: Can I have you ask the owner which one?",
                 "INFO: The owner said yes, did you ask the owner too?",
                 "INFO: Have you asked the owner? Ask the owner which one.",
                 "INFO: Have you asked the owner?\nPlease ask the owner to pick.",
                 "Have you asked the owner about card 12?",
                 '(owner, 2026-01-02): "ask the owner: keep or drop?"',
                 '(owner, 2026-01-02): "ask the owner to pick, 1 = keep, 0 = drop"',
                 '"Ask the owner to pick."', rule + " Now ask the owner to pick a colour.",
                 "Ask the owner this (owner, 2026-01-02): \"keep or drop the strip\"",
                 "INFO: Have you asked the owner whether to keep the strip or drop it?",
                 "INFO: Did you ask the owner, keep or drop?",
                 "INFO: Is there an open question for Designer, keep the strip or drop it?",
                 "INFO: Have you asked the owner to pick a colour?",
                 "INFO: Did you ask the owner should the strip stay?"):
        assert sent(stop), "card 789 still refused: " + stop
    # QA B1: a mark before a quote does not turn an order to ask into a rule
    assert sent('(owner, 2026-01-02): "Check the records before asking the owner."') is None, "B1 a rule passes"
    for stop in ('CLEAR: skipped card 12 is pending\n(owner, 2026-01-02): "Ask the owner to drop the strip."',
                 '(owner, 2026-01-02): "Before you ask the owner, drop the strip."',
                 '(owner, 2026-01-02): "Ask the owner to drop it before you ask the owner."',
                 '(owner, 2026-01-02): "Before you ask the owner to drop the strip."'):
        assert sent(stop), "card 789 B1 still refused: " + stop
    assert fields(message="The rule " + rule, content="Ask the owner to pick\u2026"), "card 789 another cut text is read"
    assert ask("The rule " + rule, "Yes", "No") == RELAY_DENY, "card 789 a dialog is read as before"
    spec = importlib.util.spec_from_file_location("clear_gate", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                             "clear-gate.py"))
    other = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(other)
    assert other.NOT_INFO.pattern == NOT_INFO.pattern, "card 789 both gates read the same words"
    assert other.STATUS.pattern == STATUS.pattern, "card 789 both gates read the same status words"
    print("answered-gate selftest ok")


def main() -> None:
    if (os.environ.get("CLAUDIA_TEAM_SETUP_ANSWERED_GATE_OFF") or os.environ.get("STARTUP_TEAM_ANSWERED_GATE_OFF")) == "1":  # old name
        return
    try:
        # bytes, then UTF-8: text stdin is the console's code page on Windows, which misreads the message (PS89)
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
        reason = decide(payload)
    except Exception as e:
        # additionalContext: the session reads it, where stderr with exit 0 is shown to nobody (M0899)
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext":
                          "Answered gate: the guard did not run (%s), so this call goes through unchecked. A question for "
                          "the owner still goes to Claudia with hub.py ask." % type(e).__name__}}))
        return
    if reason:
        # a message is only reminded: no permissionDecision, so it goes on as before (card 917)
        said = {"additionalContext": reason} if payload["tool_name"] in SEND else {"permissionDecision": "deny",
                                                                                   "permissionDecisionReason": reason}
        print(json.dumps({"hookSpecificOutput": dict({"hookEventName": "PreToolUse"}, **said)}))


if __name__ == "__main__":
    selftest() if sys.argv[1:2] == ["selftest"] else main()
