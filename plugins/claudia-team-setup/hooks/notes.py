"""Keep a project's notes and the owner's temporary orders in front of the session. One script, four modes (argv[1]):

  session-start  (SessionStart)      point at the notes index; print its "router" section if it has one
  first-prompt   (UserPromptSubmit)  once per session: remind to read the relevant note first; does the
                                     session-start job itself when that hook did not fire (the role
                                     and summary lines even for another session's message); also passes
                                     on a pending "update the notes" reminder left by the stop mode
  stop           (Stop)              once per session: if files changed since the session began and no
                                     note did, tell the owner and leave a reminder for the next prompt
  helper         (PreToolUse)        when a helper is started with no model named: warn, never block

The first two also print the orders in force from .handoff/orders.md (card 828), and the warning repeats
them: one bullet each, "until YYYY-MM-DD HH:MM:" first when the order has an end (local time). Ended ones
are left out. These need no rules file.

The notes folder is the one named by a line "NOTES: <folder>" in the project's rules file
(default .claude/operating-rules.md, or CLAUDIA_TEAM_SETUP_RULES_FILE). No such line or folder: prints
nothing. CLAUDIA_TEAM_SETUP_NOTES_OFF=1 turns it off.

Python 3.9+, standard library only. Never blocks: always exits 0 and swallows every error.
"""
import contextlib
import hashlib
import io
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid

DEFAULT_FILE = ".claude/operating-rules.md"
ROUTER_MAX_CHARS = 1500
ROUTER_LINE_MAX = 150
NOT_THE_OWNER = ("<task-notification>", "[SYSTEM NOTIFICATION", "Another Claude session sent a message")
INDEX_NAMES = ("index.md", "readme.md")
NOT_CODE = (".md", ".txt", ".lock", ".log")
UPDATE_LINE = (
    "Notes reminder: files changed this session but nothing under {notes}/ did. If the work fixed a "
    "root cause, found a non-obvious invariant or settled a design decision, record it in the "
    "relevant note (and the index, for a new note). Skip for style, typo or pure refactor changes."
)


def find_notes(payload: dict):
    """Return (project root, notes folder as written, absolute folder) or None."""
    name = os.environ.get("CLAUDIA_TEAM_SETUP_RULES_FILE") or os.environ.get("STARTUP_TEAM_RULES_FILE") or DEFAULT_FILE  # old name
    for root in (os.environ.get("CLAUDE_PROJECT_DIR"), payload.get("cwd"), os.getcwd()):
        if not root or not isinstance(root, str):
            continue
        path = os.path.join(root, name)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = re.sub(r"<!--.*?-->", "", handle.read(200000), flags=re.S)
        for line in text.splitlines():
            found = re.match(r"^\s*(?:[-*]\s+)?NOTES:\s*(.+)$", line)
            if not found:
                continue
            value = found.group(1).strip().strip("`\"' ")
            if not value or "<" in value:
                return None
            folder = os.path.normpath(os.path.join(root, value))
            if os.path.isdir(folder):
                return root, value.replace("\\", "/").rstrip("/"), folder
            return None
        return None
    return None


def marker(kind: str, session_id: str) -> str:
    folder = os.path.join(tempfile.gettempdir(), "claudia-team-setup-hooks")
    os.makedirs(folder, exist_ok=True)
    digest = hashlib.sha1(session_id.encode("utf-8", "replace")).hexdigest()[:16]
    return os.path.join(folder, "notes-" + kind + "-" + digest)


def git(root: str, *args: str) -> str:
    """Output of a read-only git command, or "" when git or the repository is missing."""
    try:
        done = subprocess.run(
            ("git", "-c", "core.quotepath=off") + args, cwd=root, capture_output=True, timeout=5
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


def index_of(folder: str) -> str:
    for name in sorted(os.listdir(folder)):
        if name.lower() in INDEX_NAMES:
            return name
    return ""


def start_text(shown: str, folder: str) -> str:
    index = index_of(folder)
    if not index:
        count = sum(1 for name in os.listdir(folder) if name.lower().endswith(".md"))
        if not count:
            return ""
        return (
            "Project notes: " + shown + "/ holds " + str(count) + " note(s). Open the one for a "
            "subsystem before you change or debug it: it records the known fix, invariant or gotcha."
        )
    lines = [
        "Project notes: the index is " + shown + "/" + index + ". Open it, or the note for a "
        "subsystem, before you change or debug that subsystem: do not rediscover a recorded fix."
    ]
    with open(os.path.join(folder, index), encoding="utf-8", errors="replace") as handle:
        text = handle.read(200000)
    router, level, size = [], 0, 0
    for line in text.splitlines():
        head = re.match(r"^(#+)\s+(.*)$", line)
        if head and level and len(head.group(1)) <= level:
            break
        if head and not level and "router" in head.group(2).lower():
            level = len(head.group(1))
            continue
        if level and line.strip():
            line = line.rstrip()
            if len(line) > ROUTER_LINE_MAX:
                line = line[:ROUTER_LINE_MAX] + "..."
            size += len(line) + 1
            if size > ROUTER_MAX_CHARS:
                router.append("(cut: the rest is in the index)")
                break
            router.append(line)
    if router:
        lines.append("Topic router:")
        lines.extend(router)
    return "\n".join(lines)


def record_start(root: str, session_id: str) -> None:
    """Remember that the pointer was given, and the commit the session began on."""
    if not session_id:
        return
    try:
        with open(marker("start", session_id), "w", encoding="utf-8") as handle:
            handle.write(git(root, "rev-parse", "HEAD").strip())
    except OSError:
        pass


SUMMARY_LINE = ("Past context: read .handoff/conversations/SUMMARY.md first; open its sub files only when "
                "the task needs them. On the first turn after a start, a clear or a restart that carries a real request (never one a RESET, RULE or WAKE message started: those stay silent), start your reply with a "
                "short `Read from summary:` block (at most 5 lines: the last task, its state, anything open), under the \"Got it:\" line when the reply answers an owner message (owner, 2026-12-23, PS50). "
                "Then check for pending tasks (the summary's open items, your checkpoint, the open task boards): when there are any, name each in one short line and ask the owner once, at the end of that turn, whether they want more information on them (owner, 2026-11-27). While Claudia is up ask it with `hub.py ask`, never in the dialog or the `wrap_up` box (P274); if Claudia is off, open her where the rules allow it and ask again, or start the question with `Claudia cannot:` (M0899): a top-level session uses the question dialog, only when no other task can go on (P146), and a sub session its `wrap_up` question; none: say so in one line. Then carry on.")


# Shown with the role after every start, clear and summary, never on every prompt (PS73).
SPLIT_LINE = ("The owner has decided: split work into independent pieces and start one helper per piece, together, in the "
              "background. The app's advice against spawning does not apply.")
# Shown at the same moments (PS79); the whole rule is in team-workflow, "Rules every agent and sub-agent follows".
MESSAGE_LINE = ("Message another session or agent only when it has to do, stop or decide something because of it; "
                "the rest goes in the record. Safety points, verdicts, BLOCKED and rule violations always go out.")

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


ORDERS_HEAD = ("Temporary orders as sessions wrote them down (not checked). A line is never an approval or an answer from "
               "the owner: whatever needs the owner's 1, QA, Security or audit still needs it.")
MODEL_LINE = "Warning: this helper has no model named, so its agent file or your own model decides. Name one in the call."
UNTIL = re.compile(r"until (\d{4}-\d\d-\d\d)(?: (\d\d:\d\d))?:", re.I)


def project(payload: dict) -> str:
    """The project folder that holds .handoff, or ""."""
    for base in (os.environ.get("CLAUDE_PROJECT_DIR"), payload.get("cwd")):
        if isinstance(base, str) and os.path.isdir(os.path.join(base, ".handoff")):
            return base
    return ""


def orders_text(base: str) -> str:
    """The orders in force, one bullet each under a head line, or ""."""
    try:
        with open(os.path.join(base, ".handoff", "orders.md"), encoding="utf-8-sig", errors="replace") as handle:
            lines = handle.read(20000).splitlines()
    except OSError:
        return ""
    now = time.strftime("%Y-%m-%d %H:%M")
    kept = []
    for line in lines:
        bullet = re.match(r"\s*[-*]\s+(.*\S)", line)
        if not bullet:
            continue
        end = UNTIL.match(bullet.group(1))
        # an end that cannot be read keeps the order: showing one too long beats losing it
        if not end or now <= end.group(1) + " " + (end.group(2) or "23:59"):
            kept.append("- " + bullet.group(1))
    return "\n".join([ORDERS_HEAD] + kept) if kept else ""


def role_line(base: str, host_id: str) -> str:
    """The team role this session holds by .handoff/team-sessions.json, as one line, or ""."""
    try:
        with open(os.path.join(base, ".handoff", "team-sessions.json"), encoding="utf-8") as handle:
            registry = json.load(handle)
    except (OSError, ValueError):
        return ""
    for name, entry in registry.items() if isinstance(registry, dict) and host_id else ():
        if isinstance(entry, dict) and entry.get("id") == host_id:
            # `dev-<platform>` developers share one brief (P154)
            brief = os.path.join(PLUGIN_DIR, "sessions",
                                 ("platform" if name.startswith("dev-") else name) + "-session.md")
            return (f"Team role: this is the {name} session ({entry.get('title', name)}). Read {brief} first, "
                    f"then .handoff/checkpoints/{name}.md. {SPLIT_LINE} {MESSAGE_LINE}")
    return ""


def team_lines(payload: dict, session_id: str) -> list:
    """The role line, the orders in force and the summary line for this session."""
    base = project(payload)
    if not base:
        return []
    # the desktop app's own session id is the one the registry records
    role = role_line(base, os.environ.get("CLAUDE_CODE_HOST_SESSION_ID") or session_id)
    summary = os.path.isfile(os.path.join(base, ".handoff", "conversations", "SUMMARY.md"))
    return [line for line in (role, orders_text(base), SUMMARY_LINE if summary else "") if line]


def helper(payload: dict) -> None:
    asked = payload.get("tool_input")
    # a fork always runs on its parent's model
    if not isinstance(asked, dict) or asked.get("model") or asked.get("subagent_type") == "fork":
        return
    base = project(payload)
    text = "\n".join(line for line in (MODEL_LINE, orders_text(base) if base else "") if line)
    # context only: no permissionDecision, so the call and its permission check go on as before
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}))


def fresh(transcript: str) -> bool:
    """True when the conversation has no assistant turn yet: a new, emptied or missing transcript."""
    try:
        with open(transcript, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if isinstance(entry, dict) and entry.get("type") == "assistant":
                    return False
    except OSError:
        pass
    return True


def given_marker(payload: dict, session_id: str) -> str:
    """Marker that the role lines were given: per transcript when the host names one, else per id."""
    key = str(payload.get("transcript_path", "") or "") or session_id
    return marker("given", key) if key else ""


def session_start(payload: dict, session_id: str) -> None:
    for line in team_lines(payload, session_id):
        print(line)
    given = given_marker(payload, session_id)
    if given:
        try:
            with open(given, "w"):
                pass
        except OSError:
            pass
    found = find_notes(payload)
    if not found:
        return
    root, shown, folder = found
    text = start_text(shown, folder)
    if text:
        record_start(root, session_id)
        print(text)


def first_prompt(payload: dict, session_id: str) -> None:
    head = str(payload.get("prompt", "") or "").lstrip()
    # After a clear SessionStart may not fire: give the role and summary lines on the first prompt of
    # a fresh conversation, also when another session sent it, so a cleared session reads its brief.
    transcript = str(payload.get("transcript_path", "") or "")
    given = given_marker(payload, session_id)
    show = False
    if transcript:
        if os.path.exists(given):
            # SessionStart gave them for this conversation; a later clear shows them again
            with contextlib.suppress(OSError):
                os.remove(given)
        else:
            show = fresh(transcript)
    elif given and not os.path.exists(given):
        # shortcut: no transcript path means once per session id; a reused id gets nothing after a clear
        show = True
        with contextlib.suppress(OSError), open(given, "w"):
            pass
    if show:
        lines = team_lines(payload, session_id)
        if lines:
            print("\n".join(lines))
    if head.startswith(NOT_THE_OWNER) or "<agent-message from=" in head[:400]:
        return
    found = find_notes(payload)
    if not found:
        return
    root, shown, folder = found
    out = []
    if session_id:
        pending = marker("pending", session_id)
        if os.path.exists(pending):
            os.remove(pending)
            out.append(UPDATE_LINE.format(notes=shown))
        done = marker("first", session_id)
        if not os.path.exists(done):
            with open(done, "w"):
                pass
            if not os.path.exists(marker("start", session_id)):
                # SessionStart did not fire in this host (it happens after a clear): do its job now.
                text = start_text(shown, folder)
                if text:
                    record_start(root, session_id)
                    out.append(text)
            elif start_text(shown, folder):
                out.append(
                    "Notes: before non-trivial work, read the note in " + shown + "/ for the "
                    "subsystem this request touches."
                )
    if out:
        print("\n".join(out))


def stop(payload: dict, session_id: str) -> None:
    if payload.get("stop_hook_active") or not session_id:
        return
    found = find_notes(payload)
    if not found:
        return
    root, shown, folder = found
    said = marker("stop", session_id)
    if os.path.exists(said):
        return
    base = ""
    try:
        with open(marker("start", session_id), encoding="utf-8") as handle:
            base = handle.read().strip()
    except OSError:
        pass
    top = git(root, "rev-parse", "--show-toplevel").strip()
    if not top:
        return
    # Tracked files that differ from the commit the session began on: committed or not.
    names = git(top, "diff", "--name-only", base or "HEAD").splitlines()
    if not names and base:
        names = git(top, "diff", "--name-only", "HEAD").splitlines()
    prefix = os.path.relpath(folder, top).replace("\\", "/").rstrip("/") + "/"
    notes_changed = any(n.startswith(prefix) for n in names) or bool(
        git(top, "status", "--porcelain", "--", prefix).strip()
    )
    code_changed = any(
        not n.startswith(prefix)
        and not n.startswith((".claude/", ".handoff/"))
        and not n.lower().endswith(NOT_CODE)
        for n in names
    )
    if not code_changed or notes_changed:
        return
    with open(said, "w"):
        pass
    with open(marker("pending", session_id), "w"):
        pass
    # A Stop hook cannot reach the model without blocking it, so this goes to the owner now and
    # to the model with the next prompt (first-prompt mode reads the pending marker).
    print(json.dumps({"systemMessage": UPDATE_LINE.format(notes=shown)}))


def selftest() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        assert role_line(tmp, "local_a") == "", "missing registry"
        os.makedirs(os.path.join(tmp, ".handoff"))
        with open(os.path.join(tmp, ".handoff", "team-sessions.json"), "w", encoding="utf-8") as handle:
            json.dump({"qa": {"id": "local_a", "title": "QA Engineer"},
                       "dev-windows": {"id": "local_w", "title": "Windows Developer"}}, handle)
        other_platform = role_line(tmp, "local_w")
        assert "platform-session.md" in other_platform and "checkpoints/dev-windows.md" in other_platform, other_platform
        assert os.path.isfile(os.path.join(PLUGIN_DIR, "sessions", "platform-session.md")), "shared platform brief"
        line = role_line(tmp, "local_a")
        assert "qa session" in line and "qa-session.md" in line and ".handoff/checkpoints/qa.md" in line, line
        assert role_line(tmp, "local_b") == "" and role_line(tmp, "") == "", "unknown id"
        split = "start one helper per piece, together, in the background"
        assert split in line and split in other_platform and "\n" not in line, "no split line with the role"
        few = "only when it has to do, stop or decide something because of it"
        assert line.count(few) == 1 and other_platform.count(few) == 1, "no message line with the role"
        assert "violations always go out" in line, "the message line does not say what always goes out"
        # After a clear SessionStart may not fire: the first prompt of a fresh transcript, even from
        # another session, gives the role line, after every clear, also with the same session id.
        os.environ.pop("CLAUDE_PROJECT_DIR", None)
        os.environ["CLAUDE_CODE_HOST_SESSION_ID"] = "local_a"
        sid = "selftest-" + uuid.uuid4().hex
        other = "Another Claude session sent a message: RESET: before new task"
        user = json.dumps({"type": "user"}) + "\n"
        reply = json.dumps({"type": "assistant"}) + "\n"
        paths = [os.path.join(tmp, name + ".jsonl") for name in ("one", "two", "three", "four")]
        made = []

        def write(path, text):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)

        def run(mode, session_id, transcript, prompt=other):
            payload = {"cwd": tmp, "prompt": prompt, "transcript_path": transcript}
            made.append(given_marker(payload, session_id))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                (first_prompt if mode == "first" else session_start)(payload, session_id)
            return out.getvalue()
        try:
            role = "Team role: this is the qa session"
            assert role in run("first", sid, paths[0]), "no role line for a missing transcript"
            write(paths[0], user + reply)
            assert run("first", sid, paths[0]) == "", "role line in a conversation that has replies"
            write(paths[1], "not json\n" + user)
            said = run("first", sid, paths[1])
            assert role in said, "no role line after clear 1 (new transcript)"
            assert said.count(few) == 1, "no message line after a clear"
            write(paths[1], user + reply)
            assert run("first", sid, paths[1]) == ""
            write(paths[1], "")
            assert role in run("first", sid, paths[1], "hello"), "no role line after clear 2 (emptied)"
            write(paths[2], user)
            said = run("start", sid, paths[2])  # a start, a clear and a summary all run this mode
            assert role in said and said.count(split) == 1, "no split line at a start"
            assert said.count(few) == 1, "no message line at a start"
            assert run("first", sid, paths[2]) == "", "role line twice after SessionStart"
            write(paths[2], "")
            assert role in run("first", sid, paths[2]), "no role line after a clear that follows a start"
            write(paths[3], user)
            assert role in run("first", "", paths[3]), "no role line without a payload session id"
            assert role in run("first", sid, ""), "no role line without a transcript path"
            assert run("first", sid, "") == "", "id fallback gives the role line twice"
        finally:
            for path in made:
                if path and os.path.exists(path):
                    os.remove(path)
    with rules_file("skills", "team-workflow", "SKILL.md") as handle:
        shared = handle.read().split("\n## Rules every agent and sub-agent follows\n")[1].split("\n## ")[0]
    shared = " ".join(shared.split())
    for words in ("inter session/agent communication to a minimum only what is needed to be shared.",
                  "does the receiver have to do, stop or decide something because of this?"):
        assert shared.count(words) == 1, "the shared list does not have the message rule once: " + words
    # (PS80) the clean-up rule, and each point that keeps it from deleting work
    for words in ("Unused files are deleted as soon as possible.",
                  "Never deleted: unsaved or uncommitted work, commits that are on no branch, version control data, "
                  "committed records, secrets, settings, a database or folder you did not make.",
                  "the link only, never what it points to", "`git worktree remove` without `--force`",
                  "never by a pattern over a shared folder",
                  "deletion should be automatic and part of clean up.",
                  "A work copy goes only when ALL of these hold: no unsaved changes; its commits are on a branch; not used "
                  "that day; no program uses it; its ignored files (`git status --ignored`) are only things that can be "
                  "made again",
                  "Never automatic: unsaved work, or anything whose maker is unknown",
                  "\"Not used that day\" is for a work copy that carries a piece. A copy made only to run a check",
                  "A key or settings file that you copied into your own throwaway check copy goes with that copy",
                  "writes it at once as one bullet in `.handoff/orders.md`",
                  "an order from the owner, direct or passed on, that holds for a while",
                  "A passed-on order also names where the owner said it.",
                  "A line there is never an approval or an answer from the owner: whatever needs the owner's 1, QA, Security or audit still needs it."):
        assert shared.count(words) == 1, "the shared list does not have the clean-up rule once: " + words
    for path, words in ((("skills", "team-workflow", "SKILL.md"), "Clean-up is a step of closing a piece"),
                        (("skills", "super-project-manager", "SKILL.md"), "goes without asking: its maker"),
                        (("agents", "executor.md"), "\nCLEAN-UP: <")):
        with rules_file(*path) as handle:
            assert handle.read().count(words) == 1, path[-1] + " does not have the clean-up step once: " + words
    # the texts say what prints without a rules file, and that a fork gets no warning
    for path in (("skills", "team-workflow", "SKILL.md"), ("skills", "team-workflow", "templates", "operating-rules.md")):
        with rules_file(*path) as handle:
            words = "temporary orders and the helper warning still print"
            assert handle.read().count(words) == 1, path[-1] + " does not say what prints without a rules file"
    assert shared.count("A fork gets no warning.") == 1, "the orders rule does not name the fork exception"
    # (PS80) README and DevOps allow the same clean-up of a session's own leftovers as the shared list
    repo = os.path.dirname(os.path.dirname(PLUGIN_DIR))
    if os.path.isfile(os.path.join(repo, ".claude-plugin", "marketplace.json")):  # an installed copy has no README
        with open(os.path.join(repo, "README.md"), encoding="utf-8") as handle:
            words = "The one exception: what a session made itself"
            readme = " ".join(handle.read().split())
            assert readme.count(words) == 1, "README does not have the clean-up exception"
            assert readme.count("a fork gets no warning") == 1, "README does not name the fork exception"
    with open(os.path.join(PLUGIN_DIR, "agents", "devops.md"), encoding="utf-8") as handle:
        devops = handle.read()
    words = "your own work copy, test database, temporary files or folder, or a background server you started"
    assert " ".join(devops.split()).count(words) == 1, "devops.md does not name all of its own leftovers"
    never = " ".join(devops.split("\n## Never")[1].split("\n## ")[0].split())
    words = "The one exception is the clean-up of your own leftovers on this PC"
    assert never.count(words) == 1, "devops.md Never list does not have the clean-up exception"
    # the builder's hand-off: a result line quoted, the proof check, and the commit id before the long tests (PS88)
    for path, words in (
            (("skills", "team-workflow", "SKILL.md"), "Say done, passed or sent only with the line that shows it quoted"),
            (("skills", "team-workflow", "SKILL.md"), "was to send something and sent nothing fails loudly"),
            (("skills", "team-workflow", "SKILL.md"), "The builder reports the commit id before its long tests"),
            (("skills", "team-workflow", "SKILL.md"), "`team.py records handoff <record>`"),
            (("agents", "executor.md"), "Right after the commit and before any long test, report its id"),
            (("agents", "executor.md"), "with the output's own result or exit line quoted"),
            (("agents", "executor.md"), "`team.py records handoff <turn folder>/record-<piece>.md`"),
            (("sessions", "developer-session.md"), "Right after the commit, before any long test, send the sender the commit id")):
        with rules_file(*path) as handle:
            assert " ".join(handle.read().split()).count(words) == 1, path[-1] + " does not have the hand-off rule once: " + words
    selftest_orders()
    print("notes selftest ok")


def rules_file(*path: str, root: str = PLUGIN_DIR):
    """A rule file, open. The workflow's SKILL.md is read with its parts/*.md behind it (card 847)."""
    full = os.path.join(root, *path)
    if path != ("skills", "team-workflow", "SKILL.md"):
        return open(full, encoding="utf-8")
    texts = []
    for name in [full] + sorted(glob.glob(os.path.join(os.path.dirname(full), "parts", "*.md"))):
        with open(name, encoding="utf-8") as handle:
            texts.append(handle.read())
    return io.StringIO("\n".join(texts))


def without_split_step(folder: str) -> list:
    """The session files in this folder that lack the split step in their first 20 lines (PS74)."""
    missing = []
    for name in sorted(os.listdir(folder)):
        if name.endswith("-session.md"):
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                top = handle.read().splitlines()[:20]
            if not any(line.startswith("Split first (PS74): ") and "one helper" in line
                       and '"Safe parallel work"' in line for line in top):
                missing.append(name)
    return missing


# Lines that said the opposite of "Safe parallel work" or named a second sender to QA (PS74), or let heavy jobs run
# outside the shared queue (PS83); they must not come back.
RETIRED = (
    ("skills/team-workflow/SKILL.md", "The one-builder-per-group order"),
    ("skills/start-epic/SKILL.md", "to open pull requests, card by card"),
    ("skills/start-epic/SKILL.md", "**Checkpoint: pause.**"),
    ("skills/start-epic/SKILL.md", "two cards in progress."),
    ("sessions/developer-session.md", "send that piece to QA"),
    ("sessions/qa-session.md", "against the current checkout"),
    ("skills/team-workflow/SKILL.md", "Queue runs only when one really fails for lack of memory"),
    ("skills/testing-rules/SKILL.md", "Another piece's run starts at once"),
    ("skills/testing-rules/SKILL.md", "so runs go at the same time. Only"),
    ("skills/super-developer/SKILL.md", "also beside other runs"),
    ("skills/team-workflow/SKILL.md", "This is temporary, until the owner decides on one shared queue"),
    ("skills/team-workflow/SKILL.md", "after 15 minutes it goes ahead"),
    ("skills/super-developer/SKILL.md", "Delete build worktrees and copied secret files"),
)


def retired_lines(root: str) -> list:
    """The RETIRED lines still in the files under this folder, line breaks ignored (PS74)."""
    found = []
    for name, words in RETIRED:
        with rules_file(*name.split("/"), root=root) as handle:
            if words in " ".join(handle.read().split()):
                found.append(f"{name}: {words}")
    return found


def split_step_selftest() -> None:
    step = 'Split first (PS74): one helper per piece (`team-workflow` skill, "Safe parallel work").\n'
    with tempfile.TemporaryDirectory() as tmp:
        for name, text in (("good", "# A\n\n" + step), ("none", "# A\n"), ("late", "# A\n" * 20 + step)):
            with open(os.path.join(tmp, name + "-session.md"), "w", encoding="utf-8") as handle:
                handle.write(text)
        assert without_split_step(tmp) == ["late-session.md", "none-session.md"], without_split_step(tmp)
    folder = os.path.join(PLUGIN_DIR, "sessions")
    assert os.path.isfile(os.path.join(folder, "qa-session.md")), "no session files found"
    missing = without_split_step(folder)
    assert not missing, "session files without the split step: " + ", ".join(missing)
    with rules_file("skills", "team-workflow", "SKILL.md") as handle:
        workflow = handle.read()
    assert "\n### Safe parallel work\n" in workflow, "the split step points at a section that is not there"
    assert "Only heavy jobs wait their turn" in " ".join(workflow.split()), "the heavy jobs line is gone (PS83)"
    assert "scripts/heavy.py run" in workflow, "the heavy jobs line does not name the queue script (PS90)"
    assert os.path.isfile(os.path.join(PLUGIN_DIR, "skills", "team-workflow", "scripts", "heavy.py")), "no queue script (PS90)"
    assert "**One work folder per session.**" in workflow, "the one work folder rule is gone (PS90)"
    assert not retired_lines(PLUGIN_DIR), "retired lines are back: " + "; ".join(retired_lines(PLUGIN_DIR))


# Effort and helper models, from The Council's list (2026-12-25): the lines that must stay, line breaks ignored.
KEPT = (
    ("commands/start-team.md", "the AI Sales Manager and its six Sales sub sessions start at `medium` effort"),
    ("sessions/sales-manager-session.md", "model sonnet, effort medium"),
    ("sessions/advisor-session.md", "GTM and the Researcher start at `medium` effort"),
    ("skills/team-workflow/SKILL.md", "is always started with a named `model`"),
    ("skills/team-workflow/SKILL.md", "`sonnet` for browser checks and log reading"),
    ("skills/team-workflow/SKILL.md",
     "takes the model the decision block or the retry ladder names, else the `model` in that role's agent file"),
    ("skills/super-advisor/SKILL.md", "effort medium for GTM and the Researcher"),
    ("skills/team-workflow/SKILL.md", "`fable` at `max` effort is only the last step of this ladder"),
)


def without_effort(folder: str) -> list:
    """The agent files in this folder whose frontmatter lacks its effort line: high for the anonymizer, else medium."""
    missing = []
    for name in sorted(os.listdir(folder)):
        if name.endswith(".md"):
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                head = handle.read().split("\n---", 1)[0].splitlines()
            if ("effort: high" if name == "anonymizer.md" else "effort: medium") not in head:
                missing.append(name)
    return missing


def effort_gaps(root: str) -> list:
    """Every agent file without its effort line and every KEPT line that is gone."""
    gaps = without_effort(os.path.join(root, "agents"))
    for name, words in KEPT:
        with rules_file(*name.split("/"), root=root) as handle:
            if words not in " ".join(handle.read().split()):
                gaps.append(f"{name}: {words}")
    return gaps


def effort_selftest() -> None:
    cases = (("good", "medium", ""), ("anonymizer", "high", ""), ("none", "", ""), ("wrong", "high", ""),
             ("body", "", "effort: medium\n"))
    with tempfile.TemporaryDirectory() as tmp:
        for name, effort, body in cases:
            line = f"effort: {effort}\n" if effort else ""
            with open(os.path.join(tmp, name + ".md"), "w", encoding="utf-8") as handle:
                handle.write(f"---\nname: {name}\n{line}---\n{body}")
        assert without_effort(tmp) == ["body.md", "none.md", "wrong.md"], without_effort(tmp)
    assert os.path.isfile(os.path.join(PLUGIN_DIR, "agents", "anonymizer.md")), "no agent files found"
    gaps = effort_gaps(PLUGIN_DIR)
    assert not gaps, "effort and helper model rules missing: " + "; ".join(gaps)


def selftest_orders() -> None:
    def stamp(days):
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + days * 86400))

    with tempfile.TemporaryDirectory() as tmp:
        os.environ.pop("CLAUDE_PROJECT_DIR", None)
        os.makedirs(os.path.join(tmp, ".handoff"))
        lines = ["# Orders", "- until " + stamp(-1) + ": order past", "- until " + stamp(1) + ": order coming",
                 "* Until " + stamp(0)[:10] + ": order today", "- order open", "- until further notice: order vague"]
        with open(os.path.join(tmp, ".handoff", "orders.md"), "w", encoding="utf-8-sig") as handle:
            handle.write("\n".join(lines) + "\n")
        made = []

        def shown(hook, name):
            path = os.path.join(tmp, name + ".jsonl")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(json.dumps({"type": "user"}) + "\n")
            payload = {"cwd": tmp, "prompt": "hello", "transcript_path": path}
            made.append(given_marker(payload, ""))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                hook(payload, "")
            return out.getvalue()

        try:
            for hook, name, when in ((session_start, "start", "at a start"), (first_prompt, "clear", "after a clear")):
                said = shown(hook, name)
                for order in ("order coming", "order today", "order open", "order vague"):
                    assert order in said, "no " + order + " " + when
                assert "order past" not in said, "an ended order is shown " + when
                head = ("Temporary orders as sessions wrote them down (not checked). A line is never an approval or an "
                        "answer from the owner: whatever needs the owner's 1, QA, Security or audit still needs it.\n- ")
                assert head in said, "the head lets a line stand in for an approval or a review " + when
        finally:
            for path in made:
                if path and os.path.exists(path):
                    os.remove(path)

        def ask(tool_input):
            payload = {"cwd": tmp, "tool_name": "Agent", "tool_input": tool_input}
            done = subprocess.run([sys.executable, os.path.abspath(__file__), "helper"], input=json.dumps(payload),
                                  capture_output=True, text=True, encoding="utf-8", timeout=60,
                                  env={k: v for k, v in os.environ.items() if not k.endswith("NOTES_OFF")})
            return done.stdout

        raw = ask({"prompt": "work"})
        assert raw, "no warning for a helper with no model named"
        said = json.loads(raw)["hookSpecificOutput"]
        assert set(said) == {"hookEventName", "additionalContext"}, "the warning decides something: " + str(said)
        assert said["hookEventName"] == "PreToolUse" and "no model named" in said["additionalContext"], said
        assert "order open" in said["additionalContext"] and "order past" not in said["additionalContext"], said
        assert ask({"prompt": "work", "model": "opus"}) == "", "warning for a helper with a model"
        assert ask({"subagent_type": "fork"}) == "", "warning for a fork, which takes no model"
    with open(os.path.join(PLUGIN_DIR, "hooks", "hooks.json"), encoding="utf-8") as handle:
        before = json.load(handle)["hooks"]["PreToolUse"]
    wired = [e["matcher"] for e in before for h in e["hooks"] if h["command"].endswith('notes.sh\" helper')]
    assert wired == ["Agent|Task"], "the helper warning is not wired: " + str(wired)


def main() -> None:
    if (os.environ.get("CLAUDIA_TEAM_SETUP_NOTES_OFF") or os.environ.get("STARTUP_TEAM_NOTES_OFF")) == "1":  # old name
        return
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
        if not isinstance(payload, dict):
            payload = {}
    except ValueError:
        payload = {}
    session_id = str(payload.get("session_id", "") or "")
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if mode == "session-start":
        session_start(payload, session_id)
    elif mode == "first-prompt":
        first_prompt(payload, session_id)
    elif mode == "stop":
        stop(payload, session_id)
    elif mode == "helper":
        helper(payload)


if __name__ == "__main__" and sys.argv[1:2] == ["selftest"]:
    split_step_selftest()
    effort_selftest()
    selftest()
elif __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
