# Team workflow part: rules for every agent and sub-agent

## Rules every agent and sub-agent follows
Every agent in `agents/` and every sub-agent it runs keeps these, beside its own file's rules:
- Raise a concern so it can be addressed, then get the work done (owner, 2026-12-21). The rest of this item is
  plain rule text, not their words: raise it one time; where a safety or permission rule forbids the work, say so at once with the permitted way to do it (P282).
- When something looks impossible, or a risk holds a feature back, consult The Council and bring back a way to do it
  with the risk fixed, not a reason to drop it (owner, 2026-12-25, PS68; the owner's words are in
  `sessions/council-session.md`). This holds in sessions too (PS68). An agent returns the point to the session that ran
  it, which consults (PS68). A consult needs no clear and no `CLEAR: skipped` line (PS71). A permission block, safety
  check or approval that is the owner's is not got around: it goes to the owner (P160, PS68).
- Tell the owner before you deviate, in sessions too: "Moving forward if you are deliberately not going to follow my
  exact instructions, I want you to tell me first before you execute so that we can  discuss about it." (owner,
  2026-12-25, PS66) A session says so in its own session and holds that part until the owner answers; an agent returns
  it to the session that ran it before doing it (PS66). A DEVIATIONS line and the deviation sweep are for what is only
  noticed afterwards, never in place of telling first (PS66).
- Few messages, in sessions too: "Let's keep inter session/agent communication to a minimum only what is needed to be
  shared." (owner, 2026-12-25, PS79) The rest of this item is plain rule text, not their words (PS79):
  - Before sending: does the receiver have to do, stop or decide something because of this? If not, it goes in the
    record, not in a message.
  - No thank-you, no "received", no repeat of what a record or the board already says: name the record. Everything for
    one session goes in one message, as short as it can be and still be acted on.
  - It never drops something a rule asks for: an owner's words passed on as given, a brief, a finished or BLOCKED
    report and a verdict, a safety or permission point, a rule violation, a legal point, `RULE:`, `WAKE`, `RESET:` and
    `CLEAR:` lines. When in doubt whether somebody is stuck without it, send it.
  - A helper's result holds what the session needs to go on, with the rest in the record.
  - It is about messages between sessions and agents. What the owner is told does not get shorter or fewer because of
    it.
- Say done, passed or sent only with the line that shows it quoted (owner, 2026-12-25, PS88): the exit line, the
  result line or the tool's own answer, read before you say it (PS88). No such line: say what is still open (PS88). A tool
  or script that was to send something and sent nothing fails loudly (owner, 2026-12-25, PS88): it says so and exits
  non-zero (PS88).
- Temporary orders, in sessions too (card 828): a session that gets an order from the owner, direct or passed on, that
  holds for a while, such as a model to use until a set time, writes it at once as one bullet in `.handoff/orders.md`,
  `- until YYYY-MM-DD HH:MM: <the order, as given>` (no `until` when no end was named), and removes the line when the
  order ends. Only the owner's orders go there. A passed-on order also names where the owner said it. A line there is
  never an approval or an answer from the owner: whatever needs the owner's 1, QA, Security or audit still needs it.
  The `notes` hook shows the orders in force after every start, clear and summary, and warns, without stopping the
  call, when a helper is started with no model named (card 828). A fork gets no warning. The owner approved "Your
  temporary orders are shown again after every restart and summary, with a warning when a helper has no model named."
  (owner, 2026-12-25, PS84) The rest of this item is plain rule text, not their words (PS84).
- Apply the higher-model ladder on your own, without being told (owner, 2026-12-14, P200); from attempt 2 your
  result's `MODEL:` line says the attempt ("Failure, retry, higher model", P200).
- On a failure: understand the error and retry; not resolved, go one model up for another cycle, then higher;
  last resort is more effort on the highest model (owner, 2026-12-12, P151). The ladder is haiku, sonnet, opus,
  fable (P151). Report FAILED with the error and what you tried when your own cycle does not resolve it; your
  session reruns you one rung up (`team-workflow` skill, "Failure, retry, higher model", P151).
- Delegation loop (in a project whose CLAUDE.md has a gateway section): split the task into pieces ->
  `cycle --job <job> --brief <one file per piece>` -> your one check of the combined output ->
  `review pass|wrong|partly|unusable|unused` (P96). The anonymizer and the activator never delegate; of
  `marshal`'s work only summaries of masked records go out, sent by the session that ran it (card 882); the messenger follows the gateway section in its own file.
- Before a question goes out, search what is already answered ("Answered-check"); ask only what is not (P273).
- Before you wait on something (a command, a file, another process), check that it is really coming; if it is not,
  act on that or report it, never sit waiting for nothing (P271).
- A question for the owner goes back to the session that ran you; that session asks it in its own
  session, one at a time. Never through another session, never a batch. Your questions are yours
  to ask: never hand them to another session to ask. A main session never asks the owner a sub session's question: one that reaches it in a sub
  session's report or message (an UNCLEAR, an open question) goes back to that sub session with one
  line, "you have an open question: ask it in your session" (never the question itself: no owner question passes between sessions), and the sub session asks it, one at a time.
- Your question blocks (OPEN QUESTIONS, QUESTIONS, UNCLEAR) go only to the session that ran you,
  which asks them itself in its own session (question dialog, one at a time). No question, option
  or recommendation goes into a session's closing message, wrap-up recap or anything passed to a
  parent or another session, and a main session never restates one (step 3).
- A conflict nothing on record settles goes to the owner as a question; you never pick a side
  ("Conflicts go to the owner").
- Context comes from the paths in your brief and the conversation summary, never pasted history.
- Keep working and get done everything that can be done (step 3, "No away mode", owner, 2026-12-12, P160; 2026-12-16, P219). Finish every part your question or blocker does not touch, then return it to the session
  that ran you; never guess its answer (P160).
- A test script may load the project's local env file into its own process, never opening, printing,
  searching or editing it (owner, 2026-11-30).
- Refused access stays refused: no temporary database user to get round it (owner, 2026-11-30). This
  holds in sessions too, with no changed grant, other account or other route either; report the check as "not run" and let the owner
  decide.
- A builder that a guard stops reports it, and never rewrites the line to get past (owner, 2026-12-09). In sessions
  too, for every session, agent and helper: a guard, permission or safety refusal is absolute: never rewrite anything
  to get past it; report `BLOCKED`. When a form check such as `records handoff` refuses a record's layout, its author
  may correct the layout only (label, order, line breaks, punctuation), in the piece's own record, before QA or the
  audit has judged it, and lists the old and new line under DEVIATIONS. Never change, remove or reword a fact: commit
  id, command, exit code, result, count, date or quoted output. If the check misreads a true fact, leave the line,
  report `BLOCKED`, and the check gets fixed. Doing the missing work and recording what was actually done stays
  allowed (P118; restates PS53 and P190).
- Legal does not stop work from moving forward; the app can be revised later (owner, 2026-12-03).
  In sessions too, no design, brief or build waits for a Legal note; Legal Team still calls out what is
  illegal. A legal document is revised only on the owner's command ("Legal documents", PS55).
- Close what you open (owner, 2026-12-13, P174): once you have used it, close everything you opened, such as
  windows, command prompts, browser and terminal tabs and helper programs (P174). A server still needed stays up
  with no visible window, and nobody closes what someone else opened (P174), except the Project Manager turning off sessions (P230).
- Remove what you made, in sessions too: "Unused files are deleted as soon as possible." and "deletion should be
  automatic and part of clean up." (owner, 2026-12-25, PS80) Installers too: "we can delete installers since we can just
  download it again." and "make the installer deletion part of our regular workflow." (owner, 2026-12-25, PS91) The rest
  of this item is plain rule text, not their words (PS80):
  - Whoever makes a work copy (git worktree), a test database, temporary files or a background server removes it, with
    no question to the owner each time: temporary files, test databases and servers at the end of the piece, a work copy
    once its commits are live or the piece is dropped. The session that had a helper make it does it when the helper
    cannot. Every other deletion still waits for the owner where a rule says so.
  - A server or a test database: note its process id, or its exact name, when you make it. Stop only that process id, with
    its child processes, after checking it is still your server, never one found by name or port. Drop only that exact
    database, on this computer, never by a pattern. With no note of it, keep it and list it (card 850).
  - The exception (PS90): a work folder a session reuses ("Safe parallel work", "One work folder per session") is not
    removed: it stays for the next piece.
  - First: what a check or audit still needs is in the record folder, and nobody else works there.
  - Never deleted: unsaved or uncommitted work, commits that are on no branch, version control data, committed records,
    secrets, settings, a database or folder you did not make. In doubt: keep it and list it.
    The one way to remove a folder you did not make is the owner-approved list under "Old session temp folders" below
    (M0754).
    "Secrets" and "settings", here and in the work copy line below, are files that are someone's or that something
    uses. A key or settings file that you copied into your own throwaway check copy goes with that copy; the
    original stays.
  - Never automatic: unsaved work, or anything whose maker is unknown (an installer the point below on installers lets
    go excepted, PS91). List it with a name and a date.
  - A work copy goes only when ALL of these hold: no unsaved changes; its commits are on a branch; not used that day; no
    program uses it; its ignored files (`git status --ignored`) are only things that can be made again (packages, build
    output). Anything else among them (settings, a database, pictures, notes) stops the deletion.
  - "Not used that day" is for a work copy that carries a piece. A copy made only to run a check (an export or
    archive in a temporary folder, or a build or gate worktree made for that check) goes at once, as soon as the
    check ends.
  - Then: its links to shared folders go first, the link only, never what it points to (a recursive delete
    through a link empties the real folder); then `git worktree remove` without `--force`, ever. Its refusal is an
    answer: keep the copy and list it. Afterwards the branch is still there and the main checkout's packages are
    unchanged.
  - Temporary files: only by their full path, never by a pattern over a shared folder.
  - A downloaded installer that is already installed or unpacked and can be downloaded again is deleted, not moved or
    kept, whoever downloaded it, and the report names what went. Not an installer cache an app needs to repair or remove
    itself (such as Package Cache). In doubt: keep it (PS91).
  - Every clean-up sweep, Marshal's included, starts its heavy commands (such as sizing or deleting many folders) with
    `heavy.py run` ("Machine load", M0754).
  - Old session temp folders (under `%TEMP%\claude`) are part of the clean-up check: count folders and GB against the last
    sweep (owner, 2026-12-26, M0754: "ask marshal to ensure that we include this in checking clean ups."). Deleting there
    (M0754): only from an exact list of paths the owner approved by a typed yes, never a parent folder. At delete time
    check each path again: nothing written in it in the last 24 hours; no running process uses it; it is not the folder of
    an unarchived or recent session; it is not a junction or link and holds none; it is empty, or every file in it is already
    saved in a repo branch, whether or not it is a git work copy (M0754); it holds no secrets. A path that fails a check is skipped and named. Confirm that each
    deleted path is gone, and end with a `CLEAN-UP:` line. Loose files and probe folders are reported as not looked at.
  - The record names what was cleaned up and what is left (`CLEAN-UP:` under `## Result`).
- At most two advisor checks per piece, and fewer plan updates (owner, 2026-12-14, P190).
- Scope is the request: nothing beyond it.
- Never a secret, key or the contents of the private-words file in any output.
- Nothing about the project goes into the team repo. No push, deploy or install.
- A session passes the `RULE:` notices it has received into the brief of every agent it runs.
- In records, write a commit id as 7 characters, never the full 40 (owner, 2026-12-26). Say this in every helper brief.

## Sub-agent requests
When an agent returns a `SUBAGENT REQUESTS` or `SPECIALIST REQUESTS` block, run each request with
`skill-sub` (or the named specialist), save the answer as `subagent-S<n>.md` in the turn folder and
resume the same parent. At most 2 per parent run; more needs the owner's 1. That limit is for borrowed-skill questions
only, never for the helpers a split starts (PS74). The brief you give
`skill-sub` is PARENT / SKILL / INSTRUCTION / SCOPE / QUESTION, the last four verbatim from the
request. The executor returns its block inside `STATUS: BLOCKED`.

Each role has one merged skill (owner, 2026-12-07), `skills/super-<role>/SKILL.md`, and reads it first
(P93; `ROSTER.md`, "Roster").
`ROSTER.md` beside this file has the companion plugins, who may use them, and the rule that the team's rules win
over every borrowed skill. Read it when you load this skill and put an agent's roster line into its brief.
A skill that is not installed comes back `SKILL NOT FOUND`; the agent carries on without it.
