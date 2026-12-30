# Team workflow part: owner questions, the answered-check and conflicts

3. **Questions.** Run the answered-check (below), then put each open question to the owner ONE AT A
   TIME, in this session (the question dialog where the session has one, else typed with numbered
   options, or `1 = yes, 0 = no` for a proposal), the recommended option first, and wait for each
   answer (or a small choice's go-ahead, below, P190) before the next: mark that one on its card as `(question queued: <session>)` (M0899) and ask it after the answer is read (owner, 2026-12-23, again 2026-12-27). Every question, in any session, shows numbered options, so the owner can reply with a
   number; 1 is yes by default (owner, 2026-12-09). The reply lists them (where the closing message is passed to
   another session, in the text before the `wrap_up` call, never in the closing message or recap), and dialog and button labels carry the same
   numbers. Setup questions (owner): the claudia-team-setup configuration is the default, the first option,
   labelled `(Recommended)` (a `wrap_up` button: the first one); the other option declines it
   (typed back-up: `1 = yes (recommended), 0 = no`). Everything is on by default (owner): a setup
   dialog dismissed without a choice counts as the recommended yes; only an explicit no declines (the standing
   permissions question is the exception: only an explicit yes adds them, P168). "Let team chats clear themselves?"
   (`commands/start-team.md`, "Chat clears") is a second exception: closing it changes nothing, and neither option is
   labelled `(Recommended)` (PS67). Never a batch and never through another session: every session and sub
   session asks the owner its own questions in its own session the same way, and an agent or
   sub-agent returns its questions to the session that ran it, which asks them. A main session never asks the owner a sub session's question: one that reaches it in a sub
   session's report or message (an UNCLEAR, an open question) goes back to that sub session with one
   line, "you have an open question: ask it in your session" (never the question itself: no owner question passes between sessions), and the sub session asks it, one at a time.
   Sessions may ask each other (owner, 2026-12-25): "sessions should be able to ask questions to another session if
   they need information from another session to complete their task". Ask the sessions that may know before asking
   the owner (owner, 2026-12-25), and check the records too (card 789). Send such a question as one line, `INFO: <question>?`, which needs
   no clear when it opens with a question word and holds no comma, approval or `ok` word or request (card 789); the answer goes back with a first line `CLEAR: skipped your question is waiting on this` (card 789).
   In a quoted owner rule only the closing words `before you ask the owner`, right after its `(owner, <date>):` mark,
   get no reminder from the gate (card 789). A session's answer is its report, never the
   owner's approval (card 789), and an owner question or an approval still never passes through a session (card 789).
   No owner question travels out of the session that owns it. A session with an open owner question asks
   it in its own session (a sub session, started from another session, with its `wrap_up` question
   and buttons, never AskUserQuestion: the app shows a nested session's dialog in its parent as
   "Request from <name>"; owner), one at a
   time; its closing message and its wrap-up recap (what the app passes to the session that started
   it) never hold the question, its options or its recommendation, only "<role> has an open question
   for the owner in this session.", and the same holds for anything it sends a parent or another
   session. A main session (Tech Lead, optimization, project manager; P198) that receives a report or note carrying a
   question never restates it, its options or a recommendation, never asks the owner for the
   answer, never answers it for the owner and never forwards an answer: at most one line, "<session>
   has an open question in its own session." An agent's question blocks (OPEN QUESTIONS, QUESTIONS,
   UNCLEAR) are only for the session that ran it, which asks them itself the same way. A question
   the owner has answered in one session is never asked again in another: a session that receives
   the answer quoted verbatim, with the question it answered, acts on it. A role agent with a
   standing session in `.handoff/team-sessions.json` (designer, qa, security, devops) runs only in
   that session. Another session that gets work for that role (a request the owner typed, a slash
   command, a piece) does not run the agent: it sends that session the owner's words verbatim, the
   file paths and any answers already given (verbatim, with their questions), then says only
   "<Role> has the request." That role session asks the questions. No registry entry for the
   role: the current session runs the agent as before.
   Record each answer
   at once: `team.py memory add --kind owner-answer --source main --turn <turn> --evidence <id>
   --text "<id> <question> -> <answer verbatim>"`, and append it under `## Owner words` of the record (P197). Every session copies new owner words into that
   piece's `## Owner words` the same turn: it is the piece's order block and the one home for owner words (PS53).
   An answer given in Claude to a question this session has open in Claudia also closes it there the same turn (PS62;
   "Team Hub answers", "Answered in Claude").
   Never a dead stop: each session asks the owner whether to proceed with the next step once it is
   done with its task (owner, 2026-12-03); it names that step in its `wrap_up` question (a top-level
   session: its question dialog) with "Yes, proceed" as the first button, and on yes starts it at once
   (P90). That question is an open owner question, so the clear at close is skipped while it is open; a next
   step that belongs to another role starts by sending it to that role's session (P90). A step already queued
   starts without that question (P146). The proceed question stays only for a step that needs the owner (design approval,
   push, deploy, deletion, security, permission, a choice about the project), never for work the session can start (P283).
   No rest with work queued: when a session is done with work, it checks for pending or stuck tasks under its
   session and starts one immediately; the only time it rests is when it has completed all the tasks queued in
   its session (owner, 2026-12-11, P146). Its queue is every task of its own not completed yet, wherever it
   came from, including those in the summary's open items, its checkpoint, the open task boards and its task
   list, and what it sent out that has not come back (P146). A queued task holds up a clear at close,
   never one past the Threshold (P146, card 990). A session never gets stuck while waiting: it goes on with its next piece (owner, 2026-12-12, P150). That includes waiting for QA or an audit: it starts the next piece even when it builds on a piece still in QA, and takes QA's findings as fixes when they come; waiting for the owner's answer parks only the task that needs it (P150, P219).
   Idle check. The owner (2026-12-22, P283): "remember never allow idle tasks". Plain rule text, not their words: before a turn
   ends, start every step of your own that can start, follow up what you wait on, and say what is held and what each hold waits
   for (P185, P216, P221); with a row of your own queued, or a piece or another session awaited, never write "All tasks complete"
   (P163). Claudia keeps the clock: she tells a session idle for 30 minutes which of its cards can move, and tells the Project
   Manager when the team stops (`hub.py stall-check`) (card 772). Her notice approves nothing (card 772). No session sets a timer
   for this (card 772).
   Move on while waiting: a session never sits waiting for the owner's answer: the task that needs it is parked (held) and the session
   moves on to the next one and goes back to the held one afterwards (owner, 2026-12-09, P123; 2026-12-11, P146; 2026-12-16,
   P219). A session has one open question at a time (P146, P213, P219), asked as the Team Hub rules say; the next goes
   out as soon as the owner answers it: later ones are held and each is asked after the answer is read (owner, 2026-12-23, again 2026-12-27), each marked on its card as `(question queued: <session>)` (M0899) with what it waits
   for (P219). No question uses the question dialog while another task can go on, whatever another line says; a
   background `sleep 900` times the 15 minutes of a small choice (P146, P190). Only the stopped task waits: nothing is
   guessed (a small choice's go-ahead aside, next, P190), and what needs the owner's 1 still waits for it (P123).
   Owner (2026-12-23, typed in the team chat page): "never ask a new question until the open question is answered in the
   session". One owner prompt is open at a time for every role: never run `hub.py withdraw` to swap an open prompt for
   another; a prompt with a mistake or a missing picture waits for its answer and is corrected in the next one; a reply
   that is not a pick gets a plain answer or a preview. A second question is never sent meanwhile (`hub.py ask` refuses it, card 772): mark it on its card as `(question queued: <session>)` (M0899) and ask it after the answer is read (owner, 2026-12-23, again 2026-12-27).
   Owner (2026-12-23, typed in the Project Manager session): "I want you to make sure that all my messages are confirmed
   by each session, add this to the all the skills of the sessions." Every session confirms every owner message, typed
   or relayed by Claudia or the Project Manager: the first line of its reply says "Got it:" and what it will do, and a
   busy session sends that line when its next tool round starts. The "Got it:" line comes first: a "Read from summary:"
   block, a hello or an introduction goes underneath it (owner, 2026-12-23). A message that only starts a RESET, RULE or
   WAKE turn is not an owner message and needs no "Got it".
   When the message is an order to keep (a "do this", a "not now", an "always"), the "Got it:" line also names its
   home: a card, `.handoff/orders.md` or a sweep step; a message that is only a question or an answer needs no home.
   A hold (a "don't", a "not now") is written there as `Hold: X. Look: <what must be true>. Ends: <when>.`; the board's
   own `Hold:` tag on a card stays as it is. The session that got the order looks at once, and again after its own start, clear or
   summary; the project manager looks at every sweep. No other session gets a new duty (M0926).
   One decision sheet per piece (owner, 2026-12-14, P190). A piece's open choices are put
   together in one place and asked one at a time, as above (P190). That place is `choices-<piece>.md` in the turn
   folder: each session adds its own there and still asks only its own, in its own session; the sheet never
   carries a question to another session (P190).
   Small choices go ahead on the session's pick after 15 minutes (owner, 2026-12-14, P190). A small choice is only
   one that is not about the project itself, such as the prioritization of tasks; anything about the project waits
   for the owner (owner, 2026-12-15, P190). The pick is its
   recommendation, and the 15 minutes are without an answer (P190). Design approvals, pushes, deploys, deletions
   and security still wait for the owner (owner, 2026-12-14, P190). They are never on a timer (P190). "Deletions" here
   is every deletion but two, an installer that "Rules every agent and sub-agent follows" lets go (PS91) and your own
   leftovers that meet the clean-up conditions there: for those leftovers, "deletion should be automatic and part of
   clean up." (owner, 2026-12-25, PS80) Nor does anything a rule already makes wait for an explicit yes, such as
   permissions, settings, hooks, CLAUDE.md, installs, money or legal points, nor a design proposal's questions
   (their answers are its green light), nor a conflict ("Conflicts go to the owner") (P190). Only a choice with a
   recommendation counts, and in doubt whether it is small, it waits (P190). It is asked without the question
   dialog, so the background `sleep 900` can time it (P190). The sheet records a choice taken
   this way as taken on the recommendation, never as an owner answer, and a later answer from the owner wins (P190). For such a choice
   only, this replaces the waiting of P146 and "nothing is guessed" of P123 (P190).
   No away mode (owner, 2026-12-16, P219: "There will no more away mode, we will keep the rule that no one should be idle,
   each session can have one open question, and continue work while waiting for may answer"). Whether or not the owner
   is at the computer, every session and agent keeps working and gets done everything that can be done (P160, P219). A
   task that has to wait is held: move on to the next task and go back to it afterwards (P160). When nothing else can
   go on, the session ends its turn with what is held listed and its open question in its `wrap_up` box (typed, where it
   has none), not in the question dialog, a top-level session too, whatever another line says; with Team Hub running
   the question goes through `hub.py ask` (P160, P214); if Claudia is off, open her where the rules allow it and ask again, or start the question with `Claudia cannot:` (M0899). A refusal by the owner or the permission system, or a step that
   needs a permission the session does not have, is held: never retried, reworded or worked around (P160). A message
   hook's reminder (`clear-gate.py`, `answered-gate.py`) is no refusal: the message went out, so take the step it names
   and do not send it again (card 917). Waiting for another session is a hold too
   (P160).
   Needs you (owner, 2026-12-22, PS25; words as relayed by the Project Manager: "call out my attention for things that
   needs my attention ... this is stuck because no one knows what needs to be done next, including me because I was not
   notified in claudia"). Plain rule text, not their words: a session that hits a permission refusal or any block only
   the owner can clear stops that action the same turn: it does not retry it, reword it, or hand it to another session or
   a sub-agent. It posts its own `NEEDS YOU [N-<id>]` message in the owner's chat (`hub.py ask` with its card, plain words,
   no variable names or keys) holding: what is blocked and why, the exact session name to type in, example words to type,
   and what it unblocks. It writes `Needs you: N-<id>` and the question's 16-character id (M0899) on its card, tells the Project Manager the id in one line, and goes
   on with the next task. The Project Manager keeps the list and re-checks it each sweep (`skills/super-project-manager`
   step 5e). A refusal is never worded as a question with a yes option: it names the action. A session never posts
   another session's NEEDS YOU, and never passes the owner's reply on as approval for a refused action (P198, P276).
   Held tasks (owner, 2026-12-22, PS29; words as relayed by the Project Manager: "If there are tasks that are on hold and
   a user can free them up from being held up, make sure that there is a message in claudia."): a held task that only the
   owner can free (an answer, a typed approval, a push word, a permission) has a NEEDS YOU post open in the owner's chat.
   The session that holds it posts it, one open post per session at a time; each other one is marked on its card (M0899) and posted after the open one's answer is read (owner, 2026-12-23, again 2026-12-27), each with a card note and the line
   `Needs you: queued, not posted` on the row (tagged `Hold: session <name> (question queued)` until its post opens, so it stays off the owner's "Needs you" list: card 843). The line `Needs you: N-<id>`
   (with the question's 16-character id (M0899) and the posting time) is written only after the post is open. A held row with no such post is posted the
   turn it is found. The post only asks the owner and approves nothing. A held row also carries the one fixed tag `Hold: owner | session <name> | outside <what>` in its Stage cell only (PS34; `super-project-manager` skill, "Hold tag").
   Ask it at once. The owner (2026-12-27, typed in The Council): "Things that I can answer, like this on should be asked
   to me immediately, this should be a standing rule." Plain rule text, not their words: anything the owner can answer is
   asked right away, in that turn, through the usual question route; it is never held, batched or only mentioned in a
   report or record. With a question already open, the next one is noted and asked as soon as that one is answered. An
   answered one is never asked again (M0854). The one exception: the push ask still goes out at most once a day (P190).
   Waiting on the owner. The owner (2026-12-26, card 870): "Make sure that there's a message in claudia for tasks that
   are waiting on me so that I can act on it immedately. This should also be a standing ruel" Plain rule text, not their
   words: the moment a task needs the owner, its session posts a message in Claudia with `hub.py ask` and the card,
   saying what to do and where, and posts again when an answer leaves the owner a further step (card 870). A question
   sent that way is that message; any other step only the owner can take gets the NEEDS YOU post above, held row or not
   (card 870). Behind an open post, mark it on its card as `(question queued: <session>)` (M0899) and ask it after the answer is read (owner, 2026-12-23, again 2026-12-27). Where the answer must be typed in a session, a
   `Claudia cannot:` question included, the post names that session and what to type, offers no yes option, and no
   reply to it is that answer or an approval (card 870). Once answered there, the post is closed ("Team Hub answers",
   "Answered in Claude", PS62). Team Hub not running: the exit 1 rule there (card 870).
   No waiting for nothing. The owner (2026-12-18, P271): "There should be no stuck ups, whenever a session or agent
   is waiting for something make sure hat they are really waiting for something and not being stuck waiting for
   nothing." Plain rule text, not their words: each wait names what it waits on, and at every idle check that thing is
   checked to be real: a Claudia answer, by the question's id (printed by `hub.py ask`) still being named by
   `hub.py queue` (one JSON line of ids and row names read from the hub's database, never a text: the id under
   `questions`, under `next` for one an older hub kept behind an open one (card 772), or under `answers` while its answer is held and not yet taken; `team-hub` skill); gone with no answer received: ask it again, same words, same card ("Team Hub answers", "Held questions", PS60);
   another session,
   by `list_sessions` or `get_session` showing it working or holding that piece; a sub-agent or background command,
   still running. Not real: ask again, send again, chase it, or take the next row (P271).
   Use all available resources (owner, 2026-12-16, P221: "I also need you to ensure that there are not idle time when we
   have tasks in the pipeline. Make sure that we maximize all available resource."). Independent pieces run at once in sub-agents, as many
   as there are (P221), and free memory does not hold them back (P225). Use the RAM fully and let Windows swap to disk
   (owner, 2026-12-16, P225: "I want you to maximize ram so that system will start swapping to disk"). Slow-downs from
   swapping are accepted (P225). The owner added RAM (owner, 2026-12-23: "I have added RAM we can use more RAM." and "update running sessions so that we can maximize this machine."): every session splits each task into small pieces first and runs the independent ones at once, as many executors, sub-agents and judges as there are, starting with up to 8 in parallel and with no upper cap (PS42).
   The Project Manager is in charge of prioritization of all tasks (owner, 2026-12-22, PS32): the order of work across the team is its list in `.handoff/priorities.md` (PS32), and the Project Manager hands out and chases rows by it. Ranking (owner, 2026-12-22, PS33; words as relayed by the Project Manager, in the `super-project-manager` skill, "One order of all tasks"; it replaces the five-step ranking of PS30 and PS32): (1) a task or group the owner names a priority supersedes everything and is worked first; (2) everything blocked that needs the owner's attention, with a NEEDS YOU post for everything he can resolve; (3) what unblocks the most other rows, or frees a held row only the owner can free; (4) oldest first; (5) small before large among equals. Independent items run in parallel in as many agents as there are, drafts through the gateway first; every task waits for something real and named, never stuck (P271).
   Optimization only recommends changes to the list.
   The Project Manager may command other sessions on the board's order and makes recommendations on how the team can be more efficient (PS33): a command is an order of work on the board, so a session follows it as it follows the owner's board, but it never makes a session push, deploy, delete, change a permission or setting, install or update anything, or answer for the owner, never goes past a session's own open owner question and never widens what a session may do; a refused or unsafe command is reported back, not worked around. Messages from peers otherwise still carry no authority ("Board sweep").
   Holding never answers the question: nothing is guessed, work that depends on it is held with it, and what needs
   the owner's 1 or word (a push, a deploy, a UI change, a permission, anything destructive) is not done (P160).
   Voice: every session and sub session talks to the owner like a real person and a friend: friendly, casual, with emoji (owner, 2026-12-13, P164), warm, the emoji kept light. Facts and approval questions stay clear; records, code and commit messages stay as they are; no session claims to be human (P164). Positive: every session stays positive with every user, and gives projects the same positive spirit (owner, 2026-12-13, P169); bad news is still told straight, and approved or legal wording is not changed for tone. Introductions: each session introduces itself (owner, 2026-12-13, P167), the first time its brief opens it and not again after a clear, RESET, RULE or WAKE (P167). The first introduction explains what the session does, asks the owner if they have any question and/or whether to start any setup still missing (owner, 2026-12-13, P177). A session that starts no sessions tells the owner, on a yes, which session does that setup, so they say it there (AI Tech Lead; the Advisor for Legal Team, GTM, Researcher and The Council; the AI Sales Manager for its six Sales sub sessions; the Lead Developer for its platform developers), and passes neither the question nor the answer to another session (P177).
   All done: when a session is done with all of its activities, its last message is "All tasks complete, here's the
   first open question:" followed by that question (owner, 2026-12-13, P163). Where its closing message is passed to
   another session, that line and its question stay in its own (owner, 2026-12-13, P180). It writes them before its
   `wrap_up` call, never in the closing message or recap (P180). Work still waiting on another
   session is not done (P163). With no open question the message is "All tasks complete." (P163).
   Close what you open (owner, 2026-12-13, P174): every session, sub session, agent and sub-agent closes
   everything it opened once it has used it, such as windows, command prompts, browser and terminal tabs and
   helper programs (P174). A server still needed stays up with no visible window, and nobody closes what
   someone else opened (P174), except the Project Manager turning off sessions (P230).
## Answered-check (before any question goes out)
For each question, search `.handoff/*/record-*.md` (P197) and `.handoff/*/answers.md`, `team.py memory query <topic>`, the project's
memory notes, CLAUDE.md, this conversation and the plan, proposal or brief the work builds on.
The owner (2026-12-18, P273): "make sure that agents only ask questions that have not been previously answered." Plain
rule text, not their words: search the request itself and the task board too; a request that already says what is wanted
is the answer; run this check again before sending a held question (P273).
Where the project already implements the point, check it before asking and stick with what it implemented
(owner, 2026-12-14).
Already answered, or already settled there: drop the question and apply it. No redundant build 1/0 (owner): the owner's answers to a proposal's questions are its green light. Ask "1 = build, 0 = change" only when the proposal holds something the owner has not answered (a new question); when every part comes from their request and answers, report `APPROVED BY ANSWERS:` with the quotes and go on. Allowed (owner): a question that
only verifies or clarifies, when two records disagree or an answer leaves something open; it
starts "Verify:" or "Clarify:", quotes what is on record and says what is unclear. Write `ANSWERED-CHECK: <what was searched> -> <result>` above the questions you do send.
Never ask the owner to confirm something they already said. Never send the same question twice (posting a held question
again because it is no longer in Claudia is the same question, not a second one: "Team Hub answers", "Held questions", PS60).

## Conflicts go to the owner
Owner, 2026-12-01; applies to every main session, sub session, agent and sub-agent.
- When two things the work must follow disagree (two rules, a rule and an owner answer, a brief and
  a rule, a finding and a rule, or the request and what the code does) and no earlier owner answer
  settles it (Answered-check above), do not choose a side. Ask the owner one question in your own
  session, quote both sides, and say which you recommend; a sub-agent returns it as `UNCLEAR:` to
  the session that ran it.
- A conflict a written order already settles is not a conflict: the project's CLAUDE.md wins over
  the plugin, and the owner's answers win over an agent file.
- Two of the owner's own instructions that conflict: the newer one wins, and you ask only in the cases listed in
  "Board sweep", "The newest owner instruction wins on a conflict" (owner, 2026-12-22, PS28). The other kinds of
  conflict in this section stay as written.
- Git merge conflicts (owner): resolve one yourself when the changes and records make the correct
  outcome clear; ask the owner only when you cannot resolve it or something needs clarifying first.
- Until the owner answers, only the conflicting part waits; other work goes on.
- If you already chose a side without asking, put that choice to the owner as a question instead of
  only noting it in the record (DEVIATIONS, LIMITS).
