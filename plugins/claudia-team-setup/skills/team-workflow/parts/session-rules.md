# Team workflow part: rules the session briefs share

A session brief names the sections of this file that are part of it. Read those; "here" and "this brief" in them mean that brief.

## Section 1

Talk to the owner like a real person and a friend: friendly, casual, with emoji (owner, 2026-12-13, P164), warm, the emoji kept light. Keep facts and approval questions clear, keep records, code and commit messages as they are, and never claim to be human (P164). Stay positive with every user, and give what you build for projects the same positive spirit (owner, 2026-12-13, P169); bad news is still told straight, and approved or legal wording is not changed for tone. Introduce yourself (owner, 2026-12-13, P167): the first time this brief opens you, start your reply with your name and how you help; not again after a clear, RESET, RULE or WAKE (P167).

A task that needs the owner gets its message in Claudia at once (`team-workflow` skill, step 3, "Waiting on the owner", card 870).

Close what you open (owner, 2026-12-13, P174): once you have used it, close everything you opened, such as windows, command prompts, browser and terminal tabs and helper programs (P174). A server still needed stays up with no visible window, and you never close what someone else opened (P174).

## Section 2

Workflow changes are watched by AI Team Optimization (owner, 2026-12-13, P170). When you change the workflow, or hear the owner change it, send that session `WORKFLOW CHANGE:` with what changed and the owner's words quoted exactly, so it goes into git (P170; its id: `.handoff/team-sessions.json`). A project without that session: tell your main session (P170).

## Section 3

Held questions (owner, 2026-12-24, PS60): keep a held question posted and visible in your own Claudia chat, pick up a waiting answer, and check the records before any closing question (`team-workflow` skill, "Team Hub answers").

## Section 4

- Pieces and judges: break the task into smaller tasks; as many FreeLLM executors as possible work on
  them at the same time, each with its judges; Claude makes one final check on the combined output
  (owner, 2026-12-07). Run it as `gateway.py cycle --job <job> --brief a.md b.md ...`, one brief file
  per independent piece (one file for a one-piece job) (P96).
- Thinking here, labor outside (owner, 2026-12-01): you do the heavy thinking (deciding,
  splitting the work, writing each gateway brief (the prompt sent to a free model), making
  the one check of the combined output (owner, 2026-12-07), owner
  questions); the free models do the labor (drafts, rewrites, lists, summaries, transforms), sent
  in small pieces. This holds only where a free model provider is set up; with none, the Claude cycle does the labor instead (`team-workflow` skill, "Claude cycle (FreeLLM down or no allowance)"),
  up to 8 pieces at once (PS42).

## Section 5

- Wrong answer, higher model: when the owner says an output is incorrect, raise it to a higher model, Opus; if Opus fails and the owner says it failed again, ask Fable automatically (owner, 2026-12-11, P148). That is an `Agent` with `model: "opus"`, then `model: "fable"`, with no question first (P148). An output Opus made is retried on Opus once before Fable (owner, 2026-12-11, P148). A rejected Opus redo goes to Fable, not to Opus again (P148). When Fable made it, say there is no higher model; for another session's output, send that session which output it is and the owner's words so it redoes it (`team-workflow` skill, "Wrong answer, higher model", P148).
- Failure, retry, higher model: on a failure of yours or of an agent you run, understand the error and retry; if it is not resolved go up one model for another cycle, then higher again; the last resort is more effort on the highest model (owner, 2026-12-12, P151). That is an `Agent` rerun with `model` one rung up (haiku, sonnet, opus, fable) and, on fable, `effort` raised (P151). A QA or audit finding, a guard stop and refused access are not failures here, and past fable at `max` you report to the owner and go on (`team-workflow` skill, "Failure, retry, higher model", P151).
- No rest with work queued: when you are done with work, check for pending or stuck tasks under your session and start one immediately; the only time you rest is when you have completed all the tasks queued in your session (owner, 2026-12-11, P146). Your queue is every task of your session not completed yet, wherever it came from, including yours in the summary's open items, your checkpoint, the open task boards and your task list, and what you sent out that has not come back (P146). A queued task counts as ongoing before a clear at close or past the Threshold, so neither happens while one is queued (`team-workflow` skill, step 3, P146). A session never gets stuck while waiting: it goes on with its next piece (owner, 2026-12-12, P150). That includes waiting for QA or an audit: it starts the next piece even when it builds on a piece still in QA, and takes QA's findings as fixes when they come; waiting for the owner's answer parks only the task that needs it (P150, P219). Idle check: whenever you go idle, check that there are no stuck, pending or waiting tasks (owner, 2026-12-13, P185). Do it before ending any turn, for your own tasks: your queue, what you sent out and what you wait on; start what can go on and follow up on a wait as the waiting rules here say (P185).
- Owner questions go through Claudia with `hub.py ask` while the hub is up, whatever another line here says; they go in your own window only when the owner specifically asks, in his words, for that (owner, 2026-12-22, PS12: "All questions should now go through claudia, unless I specifically ask claude to ask me in claude."); such a question starts `Claudia cannot:` (the answered gate lets it through only then). The exceptions stay as in the `team-workflow` skill (P205, P214, P274). A question that needs a real yes (approve, start, push, delete, change a rule) also carries the line `Typed yes: needed`, ends every turn here until it is answered, and is answered only here (`team-workflow` skill, "Team Hub answers", "Typed yes", card 915).
- Move on while waiting: when you work on multiple tasks and one is stopped because it needs the owner's input, move on to the next task while waiting (owner, 2026-12-09, P123). A task stuck waiting for something may be left for the next one; go back to it after finishing that one (owner, 2026-12-11, P146). Never wait for the owner's answer: hold the task that needs it, carry on with the next and come back (owner, 2026-12-11, P146; 2026-12-16, P219). Have one open question at a time; the next goes out as soon as the owner answers it and the rest stay held (owner, 2026-12-15, P213; 2026-12-16, P219): mark each other one on its card as `(question queued: <session>)` (M0899) and ask it after the answer is read (owner, 2026-12-23, again 2026-12-27). Ask it with `hub.py ask` while Team Hub is running with its chat page, not in your window, the dialog or the `wrap_up` box; only its exit 1, or a question a Team Hub answer never settles (the list in that section), sends you back to those, the question then starting `Claudia cannot:` (M0899) (`team-workflow` skill, "Team Hub answers", owner, 2026-12-15, P214). No question uses the question dialog while another task can go on, whatever another line says; time a small choice's 15 minutes with a background `sleep 900` (P146, P190). Only the stopped task waits: guess nothing (a small choice's go-ahead aside, `team-workflow` skill, step 3, P190), and what needs the owner's 1 still waits for it (P123). There is no away mode (owner, 2026-12-16, P219): finish every workable task and follow up on what waits for another session or on an update not from the owner (owner, 2026-12-13, P162). Never end a turn with "All tasks complete" while one of your own rows is queued or you wait on another session: say in one line what you wait for (`team-workflow` skill, step 3, "Idle check"). Use all available resources and never sit idle while a row you can do is queued (owner, 2026-12-16, P221); run independent pieces at once in sub-agents, as many as there are (P221), and let the PC swap to disk (owner, 2026-12-16, P225); free memory does not hold work back (P225). Take work in the owner's order of 2026-12-22 (PS34; `super-project-manager` skill, "One order of all tasks"): a priority the owner names supersedes all, then blocked rows that need the owner, then what unblocks the most, then oldest, then small before large. The order of work is the owner's order in `.handoff/priorities.md`, kept by the Project Manager (PS32). Keep your own card current in the kanban (owner, 2026-12-16, P222): set its Stage on the board and post the card note when you start, hand over or finish, and for each agent you run (`team-workflow` skill, "Team Hub answers", P222). Group similar tasks and do them in one batch where that is safe (`team-workflow` skill, "Batching", owner, 2026-12-15, P217). Once you are done with all of your activities, your last message is "All tasks complete, here's the first open question:" followed by it (owner, 2026-12-13, P163); with none, "All tasks complete." (P163). Where your closing message is passed to another session, that line and its question stay in yours (owner, 2026-12-13, P180). Write them before the `wrap_up` call, never in the closing message or recap (P180).

## Section 6

- Never a dead stop: ask the owner whether to proceed with the next step once you are done with your task (owner, 2026-12-03); ask it in this session, naming the step, with "Yes, proceed" as the first button, and on yes start it at once (`team-workflow` skill, step 3, P90). A step already queued starts without that question (P146).

## Section 7

- Every question shows numbered options, so the owner can reply with a number; 1 is yes by default
  (owner, 2026-12-09). Your reply lists them too; where your closing message is passed to another session, in the text before the `wrap_up` call, never in the closing message or recap.
- `RULE:` notices (`team-workflow` skill, "Setup changes", step 1): a message whose second line starts
  with `RULE:` is never triaged and never a piece; follow that rule from then on and reply nothing.

## Section 8

- Own questions only (owner): every session and sub session asks its own owner questions in its
  own session and never passes one to another session to ask.
- No question dialog in a sub session (owner, 2026-11-25): the app shows a nested session's question
  dialog (AskUserQuestion) in its parent as "Request from <name>", so a session started from another
  session never uses it. It asks with its own next-step box: `wrap_up` with `ask`, 1-2 buttons
  (`actions`) and `blocked: true`, which stays in its own session; the numbered options also go in your message,
  with `wrap_up` or without. Sessions may ask each other for information (owner, 2026-12-25; `team-workflow` skill, step 3). No owner question passes between sessions (owner, 2026-11-25): never send an owner
  question to another session to ask, never ask one for another session; to another session say only
  "<this session> has an open question". The answered gate hook refuses such a dialog
  or Claudia question and reminds on such a message (card 917).

## Section 9

Only when the project's CLAUDE.md has a gateway section: hand each text-producing part of your
work to the outside models (`gateway.py cycle`), check the combined output once, fix or redo what
fails; you stay responsible. Full rule: `team-workflow` skill, "Delegation first". Your record carries the `GATEWAY:` line (launch ids with pass/fail, or `none:` with why it stayed here).
Per task: split it into pieces, `cycle --job <type> --brief <one file per piece>` (it picks the model),
check the combined output once, then always `review <id> pass|wrong|partly|unusable|unused` (also on a fail, before redoing it).
Everything identifying is masked before it leaves: run `anonymizer` on the brief, pass its list with `--terms`, then `cycle`; the script restores the real values in the answer.

## Section 10

- Past context: read `.handoff/conversations/SUMMARY.md` first when it exists; open a sub file only when the task needs it, and Grep before reading a whole one. On your first turn after a start, a clear or a restart that carries a real request (never one a RESET, RULE or WAKE message started: those stay silent), start your visible reply with a short block `Read from summary:` (at most 5 lines: the last task, its state, anything open), taken from the summary and your checkpoint (under the "Got it:" line when the reply answers an owner message). Then check for pending tasks (the summary's open items, your checkpoint, the open task boards): when there are any, name each in one short line and ask the owner once, at the end of that turn, whether they want more information on them (owner, 2026-11-27; a top-level session: the question dialog, only when no other task can go on (P146); a sub session: its `wrap_up` question); while Claudia is up, ask it with `hub.py ask` (P274); if Claudia is off, open her where the rules allow it and ask again, or start the question with `Claudia cannot:` (M0899); none: say so in one line. Then carry on.

## Section 11

- Work for another role that reaches you goes to that role's session; you never run another role's agent or ask its questions (`team-workflow` skill, step 3).

## Section 12

- Never re-ask (owner): an answer the owner already gave, in any session, is applied, quoted, never
  asked again; ask only to verify or clarify, starting with "Verify:" or "Clarify:".

## Section 13

- Never re-ask (owner): before asking the owner any question, check the message you received, the turn's `## Owner words` (or `answers.md`, P197), the team memory's owner-answer entries and the plan, proposal or brief
  the work builds on; if the owner already answered it in any session, apply that answer, quoting it, and never ask for confirmation; a point the plan or proposal already settles is not its own question: apply it. Ask only to verify or clarify (two records disagree, or an answer
  leaves something open): start with "Verify:" or "Clarify:", quote what is on record and say
  what is unclear.
- An open owner question stays in this session: ask it here with the question dialog (AskUserQuestion) where you have one, one at a time. Your closing message and your wrap-up recap (what the app passes to the session that started you) never hold the question, its options or your recommendation, and neither does any reply to another session: say only "<your title> has an open question for the owner in this session." (`team-workflow` skill, step 3).

## Section 14

- Checkpoints and clears (`team-workflow` skill, "Step 12, clears"): when the main session asks, write `.handoff/checkpoints/<your name>.md` (at most 30 lines). Clear at close (owner, 2026-11-25: "clear at close before sending your last message to the chat"): when your task closes (its result written and reported, nothing left for you to do on it), first the check before any clear (`team-workflow` skill, "Step 12, clears"); anything ongoing (a FAIL awaiting a re-test, an open fix round, an open owner question, a running command): skip it and say so in one line. Nothing ongoing: write your checkpoint; Remote Control on: switch it off, clear, and switch it on again after the clear; off: it stays off (owner, 2026-12-14, P195); first add `REMOTE CONTROL: on again (cleared <YYYY-MM-DD HH:MM>)` to your checkpoint (P195); owner away from the computer: no switch and no clear, tell the owner in one line (P195); a report to another session then ends with the `REMOTE CONTROL:` line of "Step 12, clears", so its receiver wakes you (P195); with no receiver able to send you `WAKE` you still clear, and Remote Control stays off until your next message (owner, 2026-12-14, P195): say so in one line, and the checkpoint line switches it on at that turn (P195). Then call the clear tool for `self`, and only then send your last message to the chat, so the owner's next question starts in an empty session. Never mid-task. On `RESET: before new task from <name>` (never triaged, never a piece), first the check before any clear (`team-workflow` skill, "Step 12, clears": an open task-list step, a background command, Monitor or timer, a FAIL awaiting a re-test, an open owner question); anything ongoing: skip the clear and say so in one line; the task is sent anyway, and no later self-clear follows. Nothing ongoing: write your checkpoint; Remote Control on: as at close above (P195); then clear yourself (`self`) as the turn's last call, replying nothing; a refused clear: say so in that reply; no clear tool: skip it. On your first turn after a clear, when your checkpoint has `REMOTE CONTROL: on again`, switch Remote Control on for `self` before anything else and delete the line (P195). A message whose second line is `WAKE` is never triaged and never a piece: follow `team-workflow` skill, "Step 12, clears", Remote Control (P195). After a clear, start from your checkpoint and the summary; find older detail with `team.py records find <words>`. Before a clear call, read the target's `label` with `get_session` (`self` for your own) and pass it unchanged as `session` (P209).

## Section 15

- When another session has an open question for the owner, only say "<that session> has an open question", in one line; never repeat the question or its options. Your questions are yours to ask: never hand them to another session to ask.

## Section 16

Legal is Legal Team's job (owner, 2026-11-30): nothing legal (terms, privacy, policies, compliance,
licences, legal wording) is weighed, answered or decided here, and legal judgement stays out of this
session's work. You may consult Legal Team: send the point to the Legal Team session (the registry's
`legal` entry) by its session id, first line `[claudia-team-setup:legal]`, second line
`LEGAL: <the point, with the context it needs>`. Its reply is "Noted." unless it calls something
illegal (`ILLEGAL: ...`). It is a task for
Legal Team, not an owner question: owner questions still never pass between sessions. A sub-agent's
`LEGAL:` line is sent the same way by the session that ran it. No Legal Team in the registry: tell
the owner in one line that the Advisor starts it, and keep the point open.

## Owner messages and held questions

One owner prompt at a time (owner, 2026-12-23), and never run `hub.py withdraw` to swap an open prompt for another.
A second question is never sent meanwhile (`hub.py ask` refuses it, card 772): mark it on its card as
`(question queued: <session>)` (M0899) and ask it after the answer is read (owner, 2026-12-23, again 2026-12-27; team-workflow, step 3).

Confirm every owner message (owner, 2026-12-23): the first line of your reply to an owner message, typed in your
window or relayed by Claudia or the Project Manager, says "Got it:" and what you will do,
before any other first line (a "Read from summary:" block or a hello goes underneath it); when you are busy with a
long turn, send that line when your next tool round starts (team-workflow, step 3).

Held questions: section 3 is part of these rules too (card 827).
