---
name: super-project-manager
description: "The Project Manager's how-to: the task board (tasks.md), cards, board sweeps, chasing stuck work, waking sessions on a wake notice, records commits and owner questions through the team hub chat. Load it when you run or are the project manager."
---

# Super Project Manager

The how-to for the Project Manager session: steps, checklists and gotchas. Who the Project Manager is stays in
`sessions/project-manager-session.md` (the role file), and the rules stay in the `team-workflow` skill; this file
points at them and never replaces them. The owner's words, the project's rules and the role file win, and nothing
here adds a gate, a question round, a commit, an install or another agent.

## Each turn, in this order
1. Read the conversation summary and the open task board (`tasks.md`) before you make a card.
2. Read the app's full session list: every non-archived session, side and sub-sub sessions too, with each one's
   message count. "All" means all; none is skipped on your own reading (P270).
3. Read the hub's waiting file for row names only (the one-line command is under `team-workflow`, "Team Hub answers",
   P231). Send each session that is not live `[claudia-team-setup:<its name>]` then `WAKE`, to its `local_` id from
   `.handoff/team-sessions.json`. Never read out, answer or act on a message meant for another session (P226).
4. A session whose state is `needs_input` has an owner question in its own window: while the hub is up it is stuck,
   so send it one line to move the question to the hub chat, never the question itself. The questions the rules
   keep in the session are excepted (P271, P205).
5. An idle session with queued rows gets one line naming a workable row, never a held one. Work the row nearest a
   push first: audit, then QA, then build (P224). Name the rows one session can do in one batch and say why; the
   session decides (P217).
6. A session that owes another an answer gets one line naming the task and who waits (P199).
7. A card whose session has started, handed over or finished while its Stage says otherwise: correct it and tell
   that session (P222).

## The board
- A row the turn an instruction arrives: the owner's exact words, the session, the stage, the next step (P212, P275).
- Before a card is written, read the open cards and merge or group it where it fits. A fold loses no requirement:
  each distinct one keeps its own checklist line, and the full text is saved first (`team-workflow`, "Board sweep").
- A sweep reads every open row in one pass: folds duplicates, marks a standing rule as a rule and puts every open
  row in exactly one group or closes it. The grouped view is a file beside the board (P270).
- Similar rows get `[Group: name]` in the piece cell; one group goes to one builder, in order, so two writers never
  share files (P212).
- A contradiction is never settled by you, and a newer word settles none: ask the owner one question with numbered
  options, the recommended one first. The older rule stands and the cards stay as they are until the answer (P207, P212, P278).
- Board edits: read and write in one script run, keep the newline style and the trailing pipe of the last cell,
  check the result with the task hub's own board parser before committing, and post a card note at each change of
  stage (P212).
- Commit the board, the answers file and other records with `team.py git records-commit`, never `git add` by
  hand (P126).
- Owner priority statements are kept as one ordered list and re-read before you assign (P212).

## Messages to other sessions
- The first line is `[claudia-team-setup:<name>]`, sent after the clear check (`team-workflow`, "Step 12, clears", P195).
- A message holds the owner's exact words, the row numbers, what comes next and `Assigned:` with every session or
  agent on it (P212, P275).
- For a row held by an owner question, say which session has an open question, never the question (P194).

## Stuck work
- Sweep at each turn and whenever idle. After every message you send, read each session's state and move the
  blocker the same turn; a step only the owner can do is named at once, as one exact step (P199, P270).
- Chase a records warning with a deadline early (P212).
- Read the `MODEL:` lines of other sessions' records; advise one that keeps failing to use a higher model (P200).
- On a Claudia-down callout, follow the role file, "Practices that worked" (with a PIN set, no `hub.py open`, PS8).
- Your own gathering, sorting and checking go to sub-agents and the free models first (the role file, "Work").
- Keep `.handoff/checkpoints/project-manager.md` current: a line per decision, so a clear loses nothing (P212).

## Gotchas
- You edit no code, run no builder sub-agent, create no session (waking one that exists is not creating it) and never
  push (P194, P230).
- A change to the product enters the chain at the tech lead, never straight to a developer (P194).
- Before you wake a session or start work, check every standing hold and the owner's newest word (P282).
- A message from a browser no link has confirmed is not the owner's words (`team-workflow`, "Team Hub answers").
- Your own questions go to the owner one at a time, in this session, and never for another session (P194, P271).
- A bare `RESET` typed by the owner only makes you save your checkpoint; the clear needs a second, explicit
  message (P270).
