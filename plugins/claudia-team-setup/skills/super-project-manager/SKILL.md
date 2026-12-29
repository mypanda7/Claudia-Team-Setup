---
name: super-project-manager
description: "The Project Manager's how-to: the task board (tasks.md), cards, board sweeps, chasing stuck work, waking sessions on a wake notice, records commits, owner questions through the team hub chat, and measuring how fast tasks close. Load it when you run or are the project manager."
---

# Super Project Manager

The how-to for the Project Manager session: steps, checklists, lessons and a metrics script. Who the Project
Manager is stays in `sessions/project-manager-session.md` (the role file), and the rules stay in the
`team-workflow` skill; this file points at them and never replaces them. The owner's words, the project's rules and
the role file win, and nothing here adds a gate, a question round, a commit, an install or another agent. Text under
"Proposed" is not a rule.

Held questions (owner, 2026-12-24, PS60): keep a held question posted and visible in your own Claudia chat, pick up a waiting answer, and check the records before any closing question (`team-workflow` skill, "Team Hub answers").

Split first (PS74): independent pieces go to one helper each, all at the same time; an agent that cannot start helpers hands the split back to the session that ran it (`team-workflow` skill, "Safe parallel work"). "Another agent" above means a borrowed one, never these helpers.

## The job in one line
Every owner instruction becomes a card the same turn, every card keeps moving, and nobody on the team, the Project
Manager included, sits idle or stuck. You track, chase and ask; you never build, never push and never answer an
owner question for another session.

## The sweep: each turn
Close check, first: every board sweep starts by checking each open card (owner, 2026-12-26, card 870:
"Checking tasks from time to time looks effective can we make it part of our regular workflow?"). Compare every
part it asks for with what is really out (where the project ships its work, such as the main branch or the
installed plugin; QA and audit passed; test where cheap) (card 870). All parts out and no "Open:" line: move it to
Done and tell the owner in one line (card 870). Waiting only on the owner: name it to them (card 870). Never close
on a report or a commit alone while a part is unmade (card 870). Each sweep also checks that every waiting card
has a message (card 870). A card that no longer applies is closed as soon as possible, and you may ask the owner
anytime to confirm a card can be closed (owner, 2026-12-27). That question goes like any other of yours, one at a
time (card 870).

1. Read the date, the conversation summary and the open task board (`tasks.md`) before you make a card. Note how far
   the project repo and the team repo are ahead of their remotes: that is the push-word backlog.
2. Read the open rows and the app's full session list in the same step: every non-archived session, side and
   sub-sub sessions too, with each one's message count, built from the list each time, never from a remembered
   list or only the registry. "All" means all (P270).
3. Check every standing hold first (a pause, a parked row, a row held by a rule), then the owner's newest word (P282).
4. Read the hub's queue for row names only (`hub.py queue`, its `rows`; `team-workflow`, "Waking a session",
   P231). Send each session that is not live (and not covered by a standing hold, step 3) `[claudia-team-setup:<its name>]` then the bare `WAKE`, to its
   `local_` id from `.handoff/team-sessions.json`, and not again while one is queued or just delivered. Never read
   out, answer or act on a message meant for another session (P226).
5. A session whose state is `needs_input` only ended its turn waiting for input; where the question sits is unknown until
   `hub.py open-questions` is read (rule 14). With `open=no` after that fresh read, while the hub is up the session is
   stuck, so send it one line to move the question to the hub chat, never the question itself. The questions the rules
   keep in the session are excepted (P271, P205). `unread` or `idle` on a session that finished a turn is not stuck by
   itself: check the board before nudging.
5a. Pending questions, every sweep (owner, 2026-12-22, row 675, relayed by AI Project Manager: "Include in the skill that the project manager should check if there are pending question from the sessions and if claudia has an open questions in it's chatbox for the respective session. You need to make sure that questions are raised as soon as possible still following 1 question per session at a time.")
    - Per session, compare its state in the session list (`needs_input` only means the turn ended waiting for input, a
      question or a permission prompt: rule 14) with `hub.py open-questions` (read-only: one line per session, `open=yes age=<n>m`
      or `open=no`, never the question; it reads the queue `ask` keeps and falls back to the history file only when that
      queue is missing or unreadable).
    - A session that is `needs_input` with `open=no` in Claudia (read fresh in this turn) gets one line to move its own question to Claudia now, with
      `hub.py ask` (one open per session; exit 3 means one is already open: mark the question on its card as `(question queued: <session>)` (M0899), carry on with other work and ask it after the answer is read (owner, 2026-12-23, again 2026-12-27);
      a session asks the moment a question arises). The nudge may be wasted when the prompt was a permission prompt. The
      exception is a question the rules keep in the session (the list in P205) or one the owner asked for in the session,
      which starts `Claudia cannot:`.
    - A question open in Claudia longer than N minutes (N as the Project Manager sets it, say 30) is named to the owner by
      session name only: "<session> has an open question".
    - Never restate or answer it. One question per session at a time, never two in one.
5b. Items waiting on the owner, every sweep (owner words: "Project manager should always check that there are no item pending my feedback /approval, this should be part of the skill" (owner, 2026-12-22, PS16))
    - List every item that waits on the owner's feedback or approval: a question open in Claudia (`hub.py open-questions`,
      see 5a), a proposal waiting for his 1/0 (a W item, a design proposal, a plan's GREEN LIGHT NEEDED), a push waiting for
      the push word, a held or "owner's call" card, a contradiction waiting for an answer.
    - For each, name who holds it and how old it is, and check it is still real (P271). If it is not open in Claudia, tell
      the session that holds it to ask it there (one open per session), except a question the rules keep in the session
      (the list in P205) or one the owner asked for in the session, which starts `Claudia cannot:`, as in 5a; never ask,
      restate or answer it for that session, and never forward an answer (P198). A waiting push is listed every sweep, but
      DevOps asks the owner to push at most once a day, with the list (P190), so it gets no nudge more often. A press or Claudia answer is no push word where the app marks it as not typed
      input (P276, `team-workflow`, "Team Hub answers"). A sweep that ends with an owner item not listed is not done.
    - Next open item: "make sure your raise open items to me when you no longer have any question queued for me." (owner,
      2026-12-25, PS72) How: `team-workflow`, "Team Hub answers", "Next open item". For you the board's own `Hold: owner`
      cards and its queued ones count as open items too (PS72). A card whose question belongs to another session goes back to that session and
      you do not ask it (P41); a push hold is DevOps's to ask (P190).
5c. Check the records before any owner question, every sweep and every backlog review (owner words: "make sure that this does not happen again, add a check in your flow" (owner, 2026-12-22, PS17))
    - Before any owner question, read the card's own records: the design proposal and brief (look for an "Owner answer"),
      answers.md, the audit, QA and record files named on the row, board-clean notes, and `git log --grep` for the row number.
    - An old audit or QA note saying "no owner answer" is a claim to check against the proposal file, not a fact.
    - Answer on record: close the item citing file and line, post a card note, ask nothing. Part unanswered: ask only that
      part, start the question with "New:" and name what was checked. Never ask the owner to confirm what was answered.
5e. NEEDS YOU: anything only the owner can clear is posted in the owner's chat the turn it is found (owner words, 2026-12-22: "I need you to call out my attention for things that needs my attention ... I did not have any way of knowing because there was no message in claudia, this is stuck because no one knows what needs to be done next, including me"; reviewed with Fable)
    - Owner-only items: an answer, a typed approval in a named session, a permission refusal the app made for the team (a
      session's classifier or permission check), a push word, a typed confirmation before deleting live data, an email or sign-in
      only he can do, a key or password. A refusal is never a question with "1 = yes": state the action instead.
    - Detect them every sweep by reading the latest events of the session that owns each row that did not move, never its
      list state: search for refused, denied, blocked, permission, classifier, "needs approval", "waiting for", "only the
      owner". `needs_input` alone proves nothing (rule 14(f)): report it as "session idle, cause unchecked" and check it in the same sweep. Only
      "open question" with a chat post id may be reported as an open question.
    - Post ONE message per item in the owner's chat (the hub's `ask` with the card, as 5a), in this shape: `NEEDS YOU [N-<n>] <what is blocked
      and why>` / `Do: open the "<exact session name>" session and type, in your own words, for example: "<sentence>"` / `Or: <second
      option>` / `Unblocks: rows <ids>` / numbered option 1 = "I typed it", 2 = "Not now". One id, one action, one place; the hub's
      secret filter refuses variable names and the like, so describe them in words. Add a card note on each blocked row.
    - A board row may say it waits for the owner only with the id and the posting time: `Needs you: N-<n> (posted <time>), question <16-character id>:
      <action in six words>` (the id `hub.py ask` prints; the list of unasked questions reads only that one, M0899). No id: post first, then write the row. Keep the N-ids in the board's own list too, because the chat may
      not show them back.
    - Held rows (owner, 2026-12-22, PS29; words as relayed by the Project Manager: "If there are tasks that are on hold and a user can free them up from being held up, make sure that there is a message in claudia."): a held row only the owner can free must have a NEEDS YOU post open; the session that holds it posts it, one open post per session at a time; each other one is marked on its card (M0899) and posted after the open one's answer is read (owner, 2026-12-23, again 2026-12-27), each with a card note and the line `Needs you: queued, not posted` until it opens (card 772); the `Needs you: N-<n> (posted <time>), question <16-character id>` line is written only after the post is up. A held row with no post is posted the turn it is found. The post asks only and approves nothing.
    - Hold tag (owner, 2026-12-22, PS34; the Project Manager's recommendation 3, accepted: "I love your recommendations, let's go with that."): a held row says why in one fixed tag in its Stage cell only (the hub board reads the tag there and nowhere else), `Hold: owner | session <name> | outside <what>`, keeping exactly the one part that is the real wait: `Hold: owner` (only the owner can free it and can act now; the row also carries `Needs you: N-<n>` with the question's 16-character id), `Hold: session <name>` (another session holds it, or `(question queued)`: the row carries `Needs you: queued, not posted` and is not on the owner's list until its post is open, card 843) or `Hold: outside <what>` (an outside thing, such as a store review or a provider). The tag does not stand in for `Assigned: <session name>`, which every open row carries (PS76). The hub board reads the tag as held (PS34), the push hold `Hold: owner (push word for <commit>; type it in <session>)` aside (PS59). A `Hold: owner` row with no `Needs you:` line is a rule slip, the push hold aside (PS59): fix it at the next sweep. A sentence in Stage or Next with need, needs or needed, wait, waits or waiting for or on, on, after, before, until or once (also "once you give"), and then your or the owner's (own) yes, OK, go, word, answer, command or decision, holds, in that same sentence, the question's 16-character id, `(question queued: <session>)`, `(not due: planning)`, `(not due: only if <condition>)` or `(not due: push word in <session>)`, or the board save stops (owner, 2026-12-28, M0899); "after the build" is no reason, and a moving card gets no `Hold: owner` for it (M0899). With only the id, "waits for the owner" (or "the owner's ...") still asks for `Hold: owner`, as the owner can act now; with a queued or "not due" mark it does not (M0899).
    - Re-check every open N-id each sweep: still unanswered in the chat? did he act in the named session? If he acted or
      answered and the row did not move within one sweep, read the owning session's events for the real block and rewrite the
      row from that; never copy the old row text forward. Close an N-id when the row moves, not on his reply alone.
    - No duplicates: re-raise an open N-id at most once per agreed interval, under the same id; if the needed action changes, the new
      action waits for the open post's answer and goes in the next post (rule 12). Only one of the PM's own questions can be open at
      once: mark a second one on its card as `(question queued: <session>)` (M0899) and ask it after the answer is read (owner, 2026-12-23, again 2026-12-27); a different session's question can still go out, one open per session.
    - Never relay, quote or paraphrase the owner's chat answer into another session as his approval, never ask another session
      or a sub-agent to do what the app refused, never reword a refused instruction: a refusal ends that route until he acts
      (P198, P276). Every other session posts its own NEEDS YOU the turn it hits a refusal and tells the PM the id in one line.
5d. Storage check, every sweep (owner words: "I am running out of storage for this project, check if there are not needed files for this project that can be deleted." then "I want project manager to include this in it's activities." (owner, 2026-12-22, PS20))
    - Measure the size of the project's folders, largest first, and find files that are not needed and can be made again:
      package or tool caches, leftover temporary folders, build output, logs.
    - Look for downloaded installers too, the Downloads folder included, and delete each one "Remove what you made" lets
      go (PS91).
    - Count what is left too: work copies (how many are clean, how many have unsaved changes), temporary folders with
      their sizes, leftover test databases. Name each one's maker (PS80).
    - "deletion should be automatic and part of clean up." (owner, 2026-12-25, PS80) What meets the conditions of "Remove
      what you made" (`team-workflow` skill, "Rules every agent and sub-agent follows") goes without asking: its maker
      removes it. An installer that item lets go goes without asking too (PS91). Unsaved work, and anything else whose maker
      is unknown, is listed with a name and a date (PS80).
    - List the rest with their sizes in one message. Never delete that by itself: ask the owner through Claudia, one question, before
      any deletion. A Claudia answer approves it, except where the app marks the delivery as not from the user (P276), as in 5b.
    - Never touch version control data, committed records, secrets or settings.
5f. Marshal, every sweep (PS65): run the `marshal` agent once for what no single task shows (waiting pieces, cards without
    an owner, lost handovers), with each session's message count in its brief (card 990), check one of its
    call-outs against the log, and handle its verdict as `team-workflow`,
    "Marshal", says. Then look in `.handoff/council/violations.md` for the last `ROUND` line: when a round is due
    (`sessions/council-session.md`, "You monitor too"), send The Council one message, first line
    `[claudia-team-setup:council]`, second line `MONITOR: round due` (PS78). Not again while one is out. No Council in the
    registry: skip it.
6. An idle session with a workable row gets it, never a held one. It takes the order from its own list `.handoff/priorities.md` (PS32; PS33; see "One order of all tasks"); a row not on the list is added at the next refresh, and a row the list lacks is never held for that. Name the rows one session can do in one batch (same files, same check) and say why; the
   session decides (P217). On Claudia's stop notice (nobody has worked for 30 minutes), hand out the cards it names or wake their
   sessions; `hub.py stall-check` prints the full list (card 772).
7. A session that owes another an answer gets one line naming the task and who waits (P199).
8. Fix stale or wrong rows from git or the record, not from a peer's word. A card whose session has started, handed
   over or finished while its Stage says otherwise: correct it and tell that session (P222).
9. Commit the board locally with the guarded records command (below); if it stops, do not force it.
10. Tell the owner only what needs them (and the close check's Done lines), and put what needs them first: "Needs you (<count>)" with each N-id, its age and the rows it holds, or "Needs you:
    nothing". Then the push word and which sessions have an open question with a chat post id (names only). A tick
    in which nothing moved stays silent, except the open N-ids older than one sweep.
    Two or more rows ready at the same time (QA passed, audited, commits in git) go to DevOps as ONE release request listing every row and commit id up to the close in `team-workflow` skill, "Check, QA, audit", item 22 (card 880), never one request per row; still at most one push ask a day (P190) and only on the owner's push word (owner, 2026-12-22, PS34; the Project Manager's recommendation 5, accepted: "I love your recommendations, let's go with that.").

## The board
- A row the turn an instruction arrives, "remember ..." rules included: the owner's exact words, the session, the
  stage, the next step (P212, P275).
- A new requirement you take in: use plan mode and ask all the questions before the design starts, one at a time, all
  in one sitting (owner, 2026-12-24, PS53).
- Before a card is written, read the open cards and merge or group it where it fits. A fold loses no requirement:
  each distinct one keeps its own checklist line, and the full text is saved first (`team-workflow`, "Board sweep").
  A new row related to existing rows is grouped with them, and one that duplicates or is highly similar to an existing row is merged into it, with the requirements combined in one row (PS33; `team-workflow`, "Board sweep").
- A sweep reads every open row in one pass: folds duplicates, marks a standing rule as a rule and puts every open
  row in exactly one group or closes it. The grouped view is a file beside the board (P270).
- Similar rows get `[Group: name]` in the piece cell; one group goes to one builder, who splits it into independent
  pieces and keeps an order only where they share files or need each other (P212, PS74).
- Where two of the owner's own instructions conflict, the newer one wins (owner, 2026-12-22, PS28): update or mark
  superseded the older one where it is held and tell the owner in one line which won. Ask one question with numbered
  options, the recommended one first, only when you cannot tell which is newer, when it is unclear whether they
  truly conflict, or when the newer text did not come from the owner; the older rule stands and the cards stay as
  they are until the answer. A newer word never settles what only the owner's typed word or the owner-only list can
  settle (`team-workflow` skill, "Board sweep", P207, P212, P278, PS28).
- Board edits: read and write in one script run, keep the newline style and the trailing pipe of the last cell,
  check the result with the task hub's own board parser before committing, and post a card note at each change of
  stage (P212). Stage words matter: "pushed, live" is done; "waiting" or "held" keeps a row out of Ready. Write a push
  wait in the Stage as the push hold `Hold: owner (push word for <commit>; type it in <session>)` (`team-workflow`, "Task
  board", PS59), which keeps a ready card ready, never as "Waiting for:". Every On hold card gets a card note with the reason.
- Ready to push means pushable now (owner, 2026-12-23, typed to DevOps: "why did we have tasks that are not audited yet under ready to push? This should never happen" and "make sure this does not happen again, add it in your skill and create a script if needed, consult fable for a solution.") (PS45). No task goes to Ready to Push if it is not really ready to push, for example it has an existing dependency (owner, 2026-12-24, PS56). A dependency is anything still open: another row's commit or merge, a rebase, a pending OK or answer, an owner step, a failing dry run; the push word it waits for is not one (PS56). The hub computes Ready to push from DevOps's passing dry run; DevOps runs it when an audit passes, never "when the card is in Ready", and you never write or drag a card into the column (PS61). Write the card's commit ids in its Stage (PS61). On every board sweep, and whenever a commit output shows a page sync line or DevOps reports a STOP, have the dry run (`push-team ... --dry-run` or `push-project ... --dry-run` of `team.py git`) repeated for each repo with an audited card that is not live yet, in that column or not (PS45, PS61). If it stops, write `not ready: <the STOP line>` in the card's Stage in the same turn, in place of any push hold there (PS59), so the card leaves the column; after a new passing dry run take the `not ready:` part out, and the hub shows the card there again (PS45, PS61). Never tell the owner a card waits for the push word without that line (PS45).
- A settled owner comment on a card (a held question answered): update the row and post a card note. It closes the hold
  only when the answer was all the card waited for; where a step is still to be typed or done, `Hold: owner` stays
  until the step is done, not until a Claudia answer (PS59).
- Verify before you write: a peer's "pushed", "cleared" or "passed" is a claim until git or the record shows it.
  Check the file state before you tell a session something is cleared, and correct by message at once if you were wrong.
  After a push, re-read every row that names a commit and move the live ones.
- The one order is your own list `.handoff/priorities.md` (PS32), re-read before every round of assigning;
  holds and pauses lift only in the owner's words (P212). See "One order of all tasks".

## Messages to other sessions
- The first line is `[claudia-team-setup:<name>]`, sent after the clear check (`team-workflow`, "Step 12, clears", P195).
- A message holds the owner's exact words, the row numbers, what comes next and `Assigned:` with every session or
  agent on it (P212, P275).
- The clear check wants `CLEAR: skipped <what is pending>` naming real pending work (a piece out, a FAIL awaiting a
  re-test, an open owner question): name the piece, not "a notice" or "nothing pending". If nothing is pending,
  clear the session first (`team-workflow`, "Step 12, clears").
- A message never passes an owner question between sessions; the gate only reminds (card 917). Word a routed item as "for <session>", never
  as "ask the owner ...". For a row held by an owner question, say which session has an open question, never
  the question (P194).
- Ask the owner through the hub chat with the question inline as a command of its own (quoted heredoc, no pipe or
  second command), numbered options, 1 = yes. One open question per session; while it waits, carry on.

## Records commits
- Commit board, answers file and other records with `team.py git records-commit`, only the files you changed, never
  `git add` by hand (P126). It is local only.
- Read its warnings: they stop nothing (PS22). Tell the session that owns the work about an unpushed code commit named in no `## Result`. A FIX with no passing `RE-TEST` is such a warning (card 917); the push check stops the fix itself. So is a lost, unproven or still open part line (card 985): paste the line it prints, with the real proof. A leak stops a commit: that goes to the owner. The only other stops are the four board save stops (`team-workflow`, "Task board"): fix the row each names and run again, with no need to ask the owner (PS59, PS76, M0899).
- `records-commit` commits only the files you name (card 886): files other sessions staged stay staged. A file two
  sessions edit, such as `tasks.md`, is committed whole, with whatever the other wrote in it.
- A records commit blocked by another session's uncommitted file: message that session at once to commit it (`[claudia-team-setup:<name>]` first line, one line naming the file), instead of waiting (PS33, the Project Manager's recommendation).

## One order of all tasks
Owner (owner, 2026-12-22, PS32): "correction project manager will be in charge of prioritization of all tasks across the entire claudia-team-setup".
This corrects the owner's earlier words to Optimization (PS30), which are superseded (PS28). You keep ONE ordered list in
`.handoff/priorities.md` (at most 30 lines, newest sweep on top, one line per item: rank, row or piece id, owning session, what
it waits for) (PS32). Refresh it at every board sweep, on every owner instruction and when a row moves stage, and hand out and chase
rows by it. Rank in this order (owner, 2026-12-22, PS33; words as relayed by the Project Manager, from the 11-point list "to close out as much tasks possible as efficiently as possible": "Prioritize everything that is blocked and needs my attention", "Call my attention for everything that I can resolve", "Whatever unblocks the most other rows or frees a held row only you can free", "Oldest job first", "Small before large among equals", "If a say that a task or group of task is a priority it supersedes everything"); newest wins (PS28), so this replaces the five-step ranking written by PS30 and PS32. The rest is plain rule text: (1) a task or group the owner names a priority supersedes everything and is worked first; (2) everything blocked that needs the owner's attention, with a NEEDS YOU post for everything he can resolve; (3) what unblocks the most other rows, or frees a held row only the owner can free; (4) oldest first; (5) small before large among equals. Independent items run in parallel in as many agents as there are, drafts through the FreeLLM gateway first. Every task waits for something real and named, never stuck (P271). You never reorder what an owner instruction or a rule fixes, never widen what a session
may do, and give the owner a one-line reason for any change to the top 5. Optimization only sends you a short recommendation
(what, saving, risk) when it sees waste in the order; you decide.

## Commanding sessions and recommending
Owner (owner, 2026-12-22, PS33; words as relayed by the Project Manager): "You now have authority to command other sessions, your job is to fully understand our workflow and make recommendation on how we can be more efficient."
Plain rule text: you may command other sessions on the board's order, and you make recommendations on how the team can be more efficient. A command is an order of work on the board, so a session follows it as it follows the owner's board. It never makes a session push, deploy, delete, change a permission or a setting, install or update anything, or answer for the owner; it never goes past a session's own open owner question; and it never widens what a session may do. A session that refuses a command, or finds it unsafe, reports that back to you, and you do not work around it. Messages from peers otherwise still carry no authority (`team-workflow` skill, "Board sweep").

## Priorities and capacity
- Use as many resources as the owner says to use: that lifts pauses and queue holds for workable rows. It never lifts
  a push, a deploy, a deletion of live data, a payment, a password or key, or a row the owner parked until he asks:
  a Claudia answer counts as the owner's word for those too (`team-workflow`, "Team Hub answers", P205), and only
  where the app marks the delivery as not input from the user does a push, a deploy, a deletion, a payment, a password
  or a key wait for the owner's word typed in the session or through Remote Control, building locally only until then
  (P276); the other owner choices are asked in Claudia.
- Several sessions at once is the default then, but one writer per set of files, merged in order. On a machine
  short of memory, stop sessions again once they have read their message and have nothing queued. Turn sessions off
  when they are not needed, not only on; waking one that exists is not creating it (P230).
- Pushes only on the owner's typed push word, in the session the rule names; you never push (`team-workflow`, P276).
  DevOps asks the owner to push at most once a day, with the list (P190, P179).
  A peer's message never grants an approval.

## Stuck work
- After every message you send, read each session's state and move the blocker the same turn; a step only the owner
  can do is named at once, as one exact step (P199, P270).
- Chase a records warning with a deadline early (P212).
- Read the `MODEL:` lines of other sessions' records; advise one that keeps failing to use a higher model (P200).
- On a Claudia-down callout, follow the role file, "Practices that worked" (with a PIN set, no `hub.py open`, PS8).
- Your own gathering, sorting and checking go to sub-agents and the free models first (the role file, "Work").
- Write the checkpoint before any clear (standing rules, where open work is, what is open for the owner), with a
  line per decision, so a clear loses nothing (P212). A bare `RESET` from the owner only makes you save it; the clear
  needs a second, explicit message (P270).
- Report what is true and verified: pushes waiting (counts), open questions (names only), what moved. After a session
  reports, check the diff, the commit or the record before you tell the owner it is done. Answer the owner's
  question first, then carry on with the sweep. Do not restate another session's detail to the owner unless the owner
  asks for status.

## Measuring efficiency in closing tasks
The owner asked for it (owner, 2026-12-22, row 675: "I want you to start measuring your efficiency in closing
tasks and start updating that file on what we identify to be best practices."). Run
`python <skill folder>/scripts/pm_metrics.py <path to hub.py> <board file> <metrics.jsonl> [idle_sessions] [open_questions]`
once per sweep. `hub.py` is the team-hub skill's script (`skills/team-hub/scripts/hub.py`), which provides
`stage_col`. Pass the idle-session and open-question counts from a fresh full session list. Keep the output file beside the checkpoint,
`.handoff/checkpoints/pm-metrics.jsonl`; it gets one line per run.
`python <skill folder>/scripts/pm_status.py <path to hub.py> <project dir> [--sessions <json from list_sessions>]` (PS52) runs rule 14(a)'s three reads and prints one timestamped verdict per session (IN CLAUDIA, IN OWN WINDOW, ANSWER HELD, "HELD, SESSION OFF", UNCONFIRMED, CLEAR; the optional `"hold": "<reason>"` field per entry in the `--sessions` JSON marks a session a standing hold covers), also written to `.handoff/checkpoints/pm-status.stamp`; quote its lines in a status answer, never older ones.
`hooks/status-gate.py` holds back, once per turn, a status answer from a turn in which this session itself ran neither the three reads nor this script (card 875): look, then write the whole answer again. It knows a status answer by the "Next step is with:" line or a few phrases, so rule 14 still counts where it stays silent.
- It reads the board's whole git history once and takes each row's column from the hub's own `stage_col`, never a
  second definition of "done". Two clocks, never one: (1) team clock, card made to Ready to push (build, QA, audit:
  what the team controls); (2) push wait, Ready to push to Live/Done (the owner's push word, not the team's speed).
  It also reports rows per column, closed in the last 7 days, open age per row and rows older than the last
  week's 85th percentile.
- Read times to the hour, not the minute: records commits are batched, and a card is often written once its work is
  done, so a row can enter the board already Ready or Done (cycle 0). The median alone hides this: read p85 and the
  oldest rows too.
- Rows folded off the board stay in history: they count for throughput, not for open work. Where cards are marked
  done when pushed, the push wait reads near 0 h; the real wait shows as the Ready column and the push backlog.
- Side-by-side share (PS75, The Council's advice): is the work split over helpers that run at the same time? Add
  `--logs <session logs folder> [--since T] [--until T] [--leave-out <session id>]` to the same command, every sweep.
  The folder is the project's own under `~/.claude/projects/`. T is an ISO time, local without a zone; without them it
  takes the last 24 hours. Leave out the session that maintains this setup, which splits most and hides the rest: its id
  is the file name of its log there. `scripts/side_by_side.py` prints the share alone, with the same options.
  - The number: minutes with two or more workers busy, divided by minutes with at least one, summed over all sessions. A
    worker is a session or one of its helpers. A finished turn, a gap over 15 minutes and the wait for its own helper
    do not count as busy.
  - Report `without_left_out.share_pct` and `cards_closed` side by side, with `helpers_started`; compare windows of the
    same length. Share up and cards closed up: the split works. Share up and cards closed not: the split is wrong (pieces
    that wait on each other, or busywork), so look at what the helpers did before asking for more of them.
  - It is no target per session: one small piece is rightly 0%, and a script running in the background counts as
    working alone. It reads only times, types, ids and tool names, never the text of a chat.

## Rules against repeated mistakes (owner, 2026-12-23)
Owner (owner, 2026-12-23): "We have been having a lot of mistakes, let's add rules in the skills file to ensure that mistakes do not happen again."
1. RULE: Before telling the owner what the owner decided or what a record says, read the record line and quote file and line. Never from memory. CHECK: the message names the file and line it was read from.
2. RULE: An answer that arrived through the team chat page is recorded and passed on as "received via Claudia", never as typed. Build or approve a security or permission step only on the owner's typed word. CHECK: no message calls a Claudia answer "typed".
3. RULE: After every Stage edit run `stage_col` on the row. State the card's column at the start of its Stage, as `Column: Build.` (any column but Ready to push and Live / Done), and take that tag away when the card is ready to push or finished, so the proof decides (card 948). A card is ready to push only with its own QA PASS and audit PASS read in the record AND DevOps's passing dry run for the exact commit; the hub computes the column from that run, so never write a card into it (PS61). Avoid the words live, pushed, done, waiting, audit pass in a card that is not there. CHECK: stage_col prints the column meant, and the board shows the row in Ready to push only after the dry run.
4. RULE: One question per message to the owner, in every message (Claudia questions, chat replies and reports alike; owner, 2026-12-23, via Claudia), so a bare number is unambiguous. CHECK: the message holds exactly one question.
5. RULE: Messages to other sessions state facts and tasks, never "ask the owner whether ..." (the question-passing gate reminds on it). CHECK: that phrase is absent.
6. RULE: Line one of a message to a session is `CLEAR: skipped <a real pending item of that session>`; check its state first. A session not cleared since the last task needs a RESET. A consult to The Council needs neither (PS71). CHECK: line one names something that exists.
7. RULE: In a question for Claudia put each option on its own line as "1 = ...", so the answer buttons show; a posted question that shows no buttons stays open (rule 12): the owner answers in their own words and the fix goes in the next question, never a withdraw to replace it. CHECK: one option per line.
8. RULE: Every sweep, after the close check ("The sweep"), check each open row without a note for a day against the commit history (main branch, record files) and give it a dated note. CHECK: no row older than a day without a dated note.
9. RULE: When a hold is lifted, move the old "Hold:" text behind "Was:" (keep the history), then run stage_col. CHECK: the part before "Was:" has no hold word.
10. RULE: Every delegable text part (card drafts, group summaries, sweep notes over three lines, record text) goes to gateway.py cycle first; each sweep report ends with "Gateway: N jobs", and 0 carries a reason. CHECK: the line is in the report.
11. RULE: After every records-commit run `git log -1 -- tasks.md` or `git diff` on the file to see that the edit is committed (another session may have committed it already). CHECK: git diff of tasks.md is empty after the commit.
12. RULE: Never ask a new question until the open question is answered in that session (owner, 2026-12-23, via Claudia, recorded in the Designer checkpoint): this includes withdrawing an open question to replace it. A wrong or incomplete question waits for its answer and the fix goes in the next one; a reply that is not a pick (feedback, "show me here") gets a plain answer or a preview, not a new question. A separate question waits too: mark it on its card as `(question queued: <session>)` (M0899) and ask it after the answer is read (owner, 2026-12-23, again 2026-12-27). CHECK: no open question was withdrawn to replace it.
13. RULE: Every owner message is confirmed by the session it reaches (owner, typed in the PM session, 2026-12-23: "I want you to make sure that all my messages are confirmed by each session, add this to the all the skills of the sessions."): the first line of that session's reply says "Got it:" and what it will do, whether the message was typed in its own window or relayed by Claudia or the PM, and a busy session sends that line when its next tool round starts. That line comes before any other first line; a "Read from summary:" block or a hello goes underneath it (owner, 2026-12-23). A message the PM relays is confirmed back to the PM in the first reply; each sweep the PM names any session that has not confirmed (the delivery check shows which messages reached a session) and sends it the message again with its CLEAR line, as a message to act on and never as approval of a step the app refused (step 5e). CHECK: the reply starts with "Got it:"; the sweep report lists no unconfirmed message.
14. RULE: Status answers to the owner use only a fresh read (owner, via Claudia 2026-12-23: "once again we had a miss, consult fable on what to do to ensure this does not happen again"; plan 2026-12-23, PS52). (a) FRESH-READ: before any line to the owner about another session's question, wait, held answer or push state, run hub.py open-questions, hub.py queue and hub.py delivery-check in that same turn; board text and earlier readings are leads, never the source. CHECK: the three calls are in the turn before the reply. (b) ONLY-WHAT-HE-CAN-SEE: say "<session> has an open question" only when open-questions shows open=yes for it now; with open=no and state needs_input say "<session> has a question in its own window, not in Claudia yet; I've told it to move it". CHECK: no open-question line for a session that reads open=no. (c) FIX-BEFORE-ANSWER: for needs_input with open=no send the one move-it-to-Claudia line first; for answers held in queue send the bare WAKE first, within step 4's limits (only to a session that is not live, and not again while one is queued or just delivered) and never to a session a standing hold covers (step 3, P282): to that one send nothing and say "<session> is off by your hold; <n> answer(s) wait there until you lift it"; say how many answers are not picked up; then answer. CHECK: the send comes before the reply; no WAKE went to a session that is held, live, or has one queued or just delivered. (d) HOLDER LINE: every status answer ends with "Next step is with: <who>" and, if it is the owner, exactly where he sees it (Claudia, or the named session window); if he cannot see it anywhere it is the team's, not his. CHECK: the reply's last line starts "Next step is with:". (e) UNCHECKED WORDING: a check that could not run is written "not checked just now; last reading <time>: ...", never in the present tense. CHECK: no present-tense claim about a session whose check did not run in that turn. (f) needs_input means only that the turn ended waiting for input; where the question sits is unknown until open-questions is read. CHECK: in a status answer the words "in its own window" appear only after open-questions showed open=no for that session. Not added on purpose: re-verifying everything before every message, evidence dumps in owner replies, extra confirmation pings, a periodic open-questions digest.

## Proposed (become rules only on the owner's 1)
From flow-metrics practice (Little's Law, aging work in progress) and Theory of Constraints. Nothing here is a rule yet.
- Idea 1. Flag by age, not by turn: a card open longer than the 85th percentile of the last week's team clock gets one
  nudge to its session and a reason on its card; younger cards are left alone.
- Idea 2. Cap the QA and audit queue (suggest 5 rows waiting at once): above the cap, builders pick fix or finish work
  first, so "never idle" never means piling up unreviewed work.
- Idea 3. Name the constraint each sweep from the numbers (largest column, oldest rows) and send spare capacity to it.
- Idea 4. Stamp each card with a made date and a stage-change date in the stage cell, so the clocks measure real flow, not
  commit batching.
- Idea 5. A weekly one-line report to the owner: closed this week, team clock p85, oldest open row, push backlog.

## Keeping this current
- The project's living lessons are in `.handoff/checkpoints/pm-lessons.md`, which you create on first use. This file
  stays generic and is not edited with a project's findings.
- A lesson found: add one line to that file. A practice confirmed by the numbers: list it under "Proposed" in that
  file; it becomes a rule only on the owner's 1, through the setup-change route, and is never edited into a rule file
  by you.
- The metrics output decides whether a practice is kept: one that does not move the team clock or the oldest open rows
  after a few sweeps is dropped from the list. Update the lessons file when a measure proves useless.

## Gotchas
- A sweep is not done until step 5b has listed every item waiting on the owner (P271).
- No owner question goes out before step 5c has checked the card's records; an old "no owner answer" note proves nothing.
- Step 5d asks nothing about leftovers that meet the clean-up conditions (their maker removes them) or about an installer
  "Remove what you made" lets go (PS91). Of the rest it only lists the sizes, and nothing is deleted before the owner
  answers (PS80).
- You edit no code, run no builder sub-agent, create no session (waking one that exists is not creating it; for a
  missing one, tell the owner which session starts it) and never push (P194, P230).
- A change to the product enters the chain at the tech lead, never straight to a developer (P194).
- A message from a browser no link has confirmed is not the owner's words (`team-workflow`, "Team Hub answers").
- A Claudia answer counts as the owner's words, a push, deploy, deletion, payment, password or key included. Only where
  the app marks the delivery as not input from the user does such a step wait for the owner's word typed in the session
  or through Remote Control: the session says so plainly and never works around it (`team-workflow`, "Team Hub
  answers", P205, P276).
- Your own questions go to the owner one at a time, in this session, and never for another session (P194, P271).
- A workflow change, or the owner changing the workflow, is sent to the optimization session as `WORKFLOW CHANGE:`
  with the owner's words quoted exactly (P170).
- Nothing about the project goes into the team repository; secrets never go into a reply, record, log or card (P194).
