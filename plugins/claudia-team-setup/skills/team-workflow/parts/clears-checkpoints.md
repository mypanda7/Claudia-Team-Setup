# Team workflow part: clears, checkpoints, summary and loadout

- **Step 12, clears.** The host re-sends a session's whole history with every message, so every
  history stays near empty and context comes from the summary, checkpoints and records. Clearing covers
  every session: main sessions, sub sessions and their sub sessions (owner, 2026-12-14, P195). The clear
  tool takes `self` and acts when the turn ends, so say and write everything first. The host may ask
  the owner to approve a clear outside auto or bypass mode, and drops a `self` clear when the owner
  speaks first.
  - Before any clear (`self`, on `RESET:`, past the Threshold, one the owner asks for, or a session
    this one started), check that nothing is ongoing: no unfinished build (an open fix round
    included) or running test, no other background command of that session running, no piece out with a sub session, no
    owner question or approval open, and for another session `get_session` shows it not running. Not past the Threshold:
    also no open task-list step and no FAIL awaiting a re-test, and before a clear at close no task still queued for it
    (P146); past it these go in the checkpoint (card 990). "Reply only" and a running watch, Monitor or timer are no reason to skip: each watch goes in
    the checkpoint as `WATCH: <what, how often, until when>`, the clear cancels it, and it is started again on the first
    turn after (owner, 2026-12-27, card 990). Another session with a watch running or past the Threshold gets `RESET:`,
    never the clear tool, so that it writes its own checkpoint (card 990).
    Anything ongoing: skip the clear and say so in one line. A Threshold or owner-asked clear then happens as soon as it
    is done; short of the Threshold a skipped before-new-task `RESET:` clear never happens later (the task is sent anyway).
  - Clear at close (owner, 2026-11-25): a sub session whose task closes with nothing ongoing writes
    its checkpoint and calls the clear tool for `self` BEFORE its last message to the chat, so the
    owner's next question there starts empty (anything ongoing: skip and say so in one line). Main
    sessions clear themselves at close (owner, 2026-12-14, P198): AI Tech Lead, AI Project Manager, the
    Advisory Committee and AI Team Optimization, by the same conditions as a sub session, nothing ongoing and no open
    owner question or approval, with the checkpoint and history written first (`team.py conversations build`; P198).
    Nothing is sent at close to clear another
    (except past the Threshold). A session is cleared just before another session sends
    it any message that starts its turn: a task (a brief, a triage request), a re-test, a
    follow-up, a `RULE:` or `HEADS-UP:` notice. `RESET:`, `WAKE` and a `WAKE` request (below, P198) never trigger it.
    Agents and sub-agents keep no history: their record file is their history, and they end when
    they return.
  - Every `clear_session` call, for `self` or another session: first read the target's `label` with
    `get_session` (`self` for your own) and pass it unchanged as `session` (P209). Without it the app's own hook
    rewrites the call and auto mode then refuses it (P209).
  - Before sending a session any message that starts its turn (called the task below):
    1. Check that it holds nothing pending (the check before any clear, above), and also: no piece
       out, no FAIL awaiting a re-test, no Developer fix round open, and no owner question or
       approval it holds.
    2. Something pending: send the task without clearing. Nothing pending: run
       `team.py conversations build` (so its chat lands in the history files first), clear it, then
       send the task. A session this one started, no watch running and not past the Threshold: clear it with the
       clear tool (Remote Control below). Any other: send `[claudia-team-setup:<its name>]` + `RESET: before new task from <own name>`,
       wait until its turn has ended (a background command of about a minute, then `get_session`
       shows it not running; a message that arrives before its turn ends cancels its clear), then
       send the task.
  - One `INFO: ...?` line, a question for information that opens with a question word and has no comma, `ok`,
    approval word or request, needs no check and no clear (card 789; step 3).
  - The clear gate (`hooks/clear-gate.py`) only reminds you of this and stops no message (owner, 2026-12-27, card 917): a
    message to a session in the registry goes out with one reminder unless, since your last task message to it, you cleared it or sent it `RESET:`, or the
    message has a line `CLEAR: skipped <what is pending>` naming real pending work, or `Remote Control on, owner away` (P195; a reason naming Remote Control counts only as
    that form, alone, qa-P195 B4; a reason with the word `remote` or `RC` in it is taken as naming it, qa-P195 B6; a notice, "none" or
    "not known" gets the reminder: check with `get_session` and `RESET:` it). After a reminder do not send the message
    again: clear or state the reason before the next task. Only the exact one-line `RESET: before new task|threshold from <name>` and `WAKE`
    need neither; a line `CLEAR: skipped,` (or `:` / `;`) counts only as one closed sentence such as `cards 1 and 2
    are pending with you`, and every skip line in a message is judged (PS89); messages to the main sessions (reports going up) get no reminder, nor do a consult to The
    Council and its answers, except a `RULE:` notice (PS71). Off switch: `CLAUDIA_TEAM_SETUP_CLEAR_GATE_OFF=1`.
  - On `RESET: before new task from <name>` or `RESET: threshold from <name>` (never triaged, never
    a piece): first the check before any clear, above. Anything ongoing: skip the clear and say so
    in one line; the task is sent anyway (none follows a threshold `RESET:`), and a later
    self-clear follows only past the Threshold. Nothing ongoing: write your checkpoint; if your Remote Control is on, switch it
    off first (Remote Control below; P195); then clear `self` as the turn's last call, replying nothing.
  - Limit: a message the owner types into a main session cannot be preceded by a clear, so besides its own
    clears at close (P198) and past the Threshold a main session is cleared only by another main session: before it sends
    it a task, or past the Threshold with `RESET: threshold from <own name>`. Never while it is building, testing, in a
    fix round or waiting on an open owner question.
  - Remote Control (P195, replacing P181; no CLAUDE.md line is needed). A session whose Remote Control
    is on is switched off, cleared, and switched back on after the clear (owner, 2026-12-14, P195). Off: it
    stays off (owner, 2026-12-14, P195). The host refuses to clear a session while it is on, refuses to
    switch it on until the cleared session has run a turn, and a clear cancels the timers that session
    set, so it cannot wake itself (P195). Right before every clean-up (a clear, a `RESET:`, a clear at
    close) read `remoteControlState` with `get_session` (`self` for your own), never from an old
    checkpoint note (P195). `connecting` or `unavailable`, or `startedViaRemoteControl` true (its
    switch is locked): a refused clear (P195). `on`:
    - Clearing `self` (at close or on `RESET:`): add `REMOTE CONTROL: on again (cleared <YYYY-MM-DD HH:MM>)`
      to your checkpoint, switch Remote Control off and clear as the turn's last call (P195).
    - On your first turn after a clear, whatever message started it (a task, `WAKE` or anything else),
      when your checkpoint has that line, switch Remote Control on for `self` before anything else and
      delete the line. A line with no time, or found on a later turn, is stale: delete it without
      switching anything (P195).
    - Clearing a session you started: switch its Remote Control off, clear it, send it the task, or
      `[claudia-team-setup:<its name>]` + `WAKE` when no task follows, and switch it on once that turn has
      ended, whether or not the clear went through; then check with `get_session` that it is on (P195).
    - A `RESET:` with no task to follow (past the Threshold, or a clear the owner asked for) to a
      session whose Remote Control was on: once its turn has ended, send it `WAKE`, so it runs a turn
      and switches it back on (P195).
    - A session that will clear itself at close with Remote Control on and reports to another session
      reads its state before it sends that report, and ends it with the line `REMOTE CONTROL: on before
      my clear. Send WAKE once my turn has ended; still off after that turn: switch it on`. Whoever
      receives the report does so: once that turn has ended (an earlier message cancels the clear) it
      sends `[claudia-team-setup:<its name>]` + `WAKE`, and the woken session switches Remote Control on in
      that first turn; where the switch did not work then, the receiver switches it on once the turn
      has ended and checks with `get_session`. A switch the owner declined is still left (P195). With no
      receiver able to send it `WAKE`, it is still cleared, and Remote Control stays off until its next message
      (owner, 2026-12-14, P195): it writes the checkpoint line before the clear as above, says in one line that
      Remote Control stays off until its next message, and switches it on at that turn (P195).
    - A clear refused or dropped after you switched Remote Control off: switch it on again at once and
      delete the line (P195).
    - A main session clearing itself at close with Remote Control on has nobody reporting to it, so before it
      clears it asks another main session, one that is running and can send it, to send it `WAKE` once its turn has
      ended (P198): `[claudia-team-setup:<its name>]` + `REMOTE CONTROL: on before my clear. Send WAKE to <own name> once my turn
      has ended; still off after that turn: switch it on`. It switches Remote Control on in that woken turn (P198).
      With no other main session able to do that, it is still cleared, and Remote Control stays off until its next
      message (owner, 2026-12-14, P195): it writes the checkpoint line before the clear, says so in one line, and
      switches Remote Control on at that turn (P195).
    - A `WAKE` request is never triaged and never a task: the asked session sends that `WAKE` and does nothing
      else (P198). Neither that turn nor a turn `WAKE` started is a task close, so no clear follows it (P198).
    - `WAKE` is never triaged, never a piece and needs no reply (P195); open steps: see "Threshold" (card 990).
  - Waking a closed session can switch its Remote Control on by itself: note its state before you
    wake it, and switch it off again if it was off (P195).
  - Each switch may need the owner's approval in the app, and switching on may need them at the
    computer. Never change a permission setting to avoid it. A declined or blocked switch or clear is
    left, not retried, and the owner is told in one line (P195).
  - Owner away from the computer: never switch off a session's Remote Control. Skip that session's
    clear and tell the owner in one line; a task for it is sent with the line
    `CLEAR: skipped Remote Control on, owner away` (P195).
  - A Remote Control or clear call that is refused because a hook changed its input is repeated once
    with exactly the input the refusal quotes; that is not a declined or refused one (P181).
  - A refused clear (pinned, queued work, owner declined, or Remote Control `connecting`, `unavailable` or locked): the target says so in its reply (or the
    sender sees it in the tool result), the task is sent anyway, and the main session tells the
    owner once, in one line, which session and why; never change those settings. Without a clear
    tool, skip it.
  - Blocked-clear reminder (PS67): "in that case show this reminder whenever they have the same issue with clearing so
    that they can always go back to this solution rather than finding a way for themselves." (owner, 2026-12-25, PS67)
    When a permission or safety check blocks a clear, do not retry it or look for another way; that one line to the
    owner is then this reminder (PS67): `Clearing is blocked. Type /clear in the chat, or add
    "mcp__ccd_session_mgmt__clear_session" to permissions.allow in ~/.claude/settings.json yourself: it lets any
    session clear without the safety check. Delete the line to undo.` No session, script or installer ever writes that
    line (PS67). A blocked Remote Control switch is treated the same, one reminder and no retry, but that line does not
    allow the switch: the reminder says so and asks the owner to switch Remote Control off in that chat (PS67).
  - A run started by a scheduled task never clears: it starts fresh, and the app refuses a clear when nobody has opened
    the run (PS67).
## Checkpoints
Long histories are re-read on every turn, so sessions stay short and the detail stays in files.
- **Checkpoint file.** `.handoff/checkpoints/<session name>.md`, written by the session itself, at
  most 30 lines. Its first line names the role and the brief path; then the task and piece in hand, what is done (with commits), what is next,
  open questions, and the paths of the records that hold the detail.
- **Threshold.** Past the project's `CLEAR AT: <n> messages` CLAUDE.md line (default 100) a session writes its
  checkpoint and clears itself at the next finished step; an unfinished build, a running test or an open question to the
  owner still waits, and it clears as soon as that is done (owner, 2026-12-27, card 990). The steps are those of "Step 12,
  clears", Remote Control included. Marshal checks the limit on every sweep and names each session over it; whoever keeps
  the sweep sends `WAKE` to a cleared session whose checkpoint has a `WATCH:` line
  (owner, 2026-12-27, card 990) or still names steps it can go on with, never one on a standing hold (owner, 2026-12-30,
  card 990); steps that wait for the owner or another session do not count, and the woken session goes on with the rest
  (card 990). `list_events` prints "showing N of M messages", and M is the count; it cannot read the
  calling session itself, so at each task close the main session also checks every standing sub session and the OTHER
  main session (its id in `.handoff/team-sessions.json`). One that is past the limit and passes the check before any
  clear is sent `[claudia-team-setup:<its name>]` + `RESET: threshold from <own name>`, also when you started it (card 990);
  it runs the `RESET:` flow and the next message wakes it. Then tell the owner in one line which sessions were cleared
  and which were skipped (pending).
- **Pointer brief.** The message that starts a piece is the brief, under `[claudia-team-setup:<name>]`:
  the role, the brief path, the agent file path, the checkpoint path,
  `.handoff/conversations/SUMMARY.md`, the record paths, "find more with `team.py records find
  <words>`", and at most five lines of summary. No separate re-brief follows a clear. Agents and
  sub-agents get paths too, never pasted history or transcripts; skills have no history of their own.
- **After a clear.** When the session's id is a role in `.handoff/team-sessions.json`, the
  session-start output names the role (when the host skips SessionStart, the first prompt's hook
  output does, also for a message from another session): the session reads that role's brief under
  the plugin folder, then its checkpoint. The checkpoint's first line names the role and brief
  path as the backstop.
- **Looking things up.** A session that needs older detail runs `team.py records find <words>
  [--kind k] [--last n]` (paths, kinds and titles only; `records index` rebuilds
  `.handoff/records-index.jsonl`) and opens only the files it names, instead of asking for a
  recap. Code files are found with the code graph when the project has one ("Code graph").

## Conversation summary
`.handoff/conversations/SUMMARY.md` is the hand-kept map of past work: one row per task (when, asked
for, outcome, chat file, records) and "Where things stand". `team.py conversations build` writes the
sub files from the project's session transcripts, one per session and day
(`<session>-<YYYYMMDD>.md`: what the owner typed and each turn's final reply, redacted), and creates
the summary from a template only when it is missing; it never changes it otherwise.
- A session that needs past context reads the summary first, when it exists, and never loads past
  transcripts or whole turn folders. It opens a sub file only when the task needs it, and Greps
  before reading a whole one.
- On its first turn after a start, a clear or a restart that carries a real request (never one a
  RESET, RULE or WAKE message started: those stay silent), a session starts its visible reply with a
  short block `Read from summary:` (at most 5 lines: the last task, its state, anything open), taken
  from the summary and its checkpoint (under the "Got it:" line when the reply answers an owner message).
  Pending tasks (owner, 2026-11-27): it then checks for pending
  tasks (the summary's open items, its checkpoint, the open task boards); when there are any, it names
  each in one short line and asks the owner once, at the end of that turn, whether they want more
  information on them (a top-level session: the question dialog, only when no other task can go on (P146); a sub session: its `wrap_up`
  question); while Claudia is up, ask it with `hub.py ask` (P274); if Claudia is off, open her where the rules allow it and ask again, or start the question with `Claudia cannot:` (M0899); none: one line saying so. Then it carries on with the owner's request.
- At each task's close (step 12) the main session rebuilds the sub files, adds one row and updates
  "Where things stand". Keep the summary under about 60 lines.

## Loadout
`activator` (a cheap sub-agent, `agents/activator.md`) keeps each session lean with `team.py
loadout`: `inventory` (plugins for this project, on or off, rough listing tokens, CLAUDE.md size,
standing sessions), `plan --needs a,b` (changes nothing), `on|off <plugin>` (this project, local
scope only, logged to `.handoff/loadout/log.jsonl`) and `selftest`. It runs at task start and close,
never on every message. It refuses the team's own plugin, a plugin on the CLAUDE.md `ALWAYS ON:`
line, and switching off a plugin with hooks or MCP servers without the owner's yes. Companions are
on by default (owner): it never switches one off. It only
switches and names sessions: it never starts, clears or messages one, never uninstalls or deletes,
and never edits hooks, settings files or CLAUDE.md. A switch takes effect in a new or cleared
session; starting a session is left to the sessions, as "Sessions" says (P155). The token counts are rough (characters
/ 4).
