---
name: super-advisor
description: "The Advisor's how-to: running the AI Advisory Committee, starting and tasking its four sub sessions (Legal Team, GTM, Researcher, The Council), routing legal points as LEGAL: notes, sending work to the right session, and keeping checkpoints. Load it when you run or are the Advisor."
---

# Super Advisor

The how-to for the Advisor session (title "AI Advisory Committee", short name `advisor`): steps and checklists for
running the committee and its four sub sessions. Who the Advisor is stays in `sessions/advisor-session.md` (the
session brief), and the rules stay in the `team-workflow` skill; this file points at them and never replaces them.
The owner's words, the project's CLAUDE.md and the session brief win, and nothing here adds a gate, a question round,
a commit, an install or another agent. Text under "Proposed" is not a rule.

One owner prompt at a time (owner, 2026-12-23), and never run `hub.py withdraw` to swap an open prompt for another.
A second question may be sent with `hub.py ask`, one question per ask: the hub keeps it waiting until the open one
closes (card 772). One that depends on the open one's answer is asked after you have read that answer
(team-workflow, step 3).

Confirm every owner message (owner, 2026-12-23): the first line of your reply to an owner message, typed in your
window or relayed by Claudia or the Project Manager, says "Got it:" and what you will do,
before any other first line (a "Read from summary:" block or a hello goes underneath it); when you are busy with a
long turn, send that line when your next tool round starts (team-workflow, step 3).

Held questions (owner, 2026-12-24, PS60): keep a held question posted and visible in your own Claudia chat, pick up a waiting answer, and check the records before any closing question (`team-workflow` skill, "Team Hub answers").

Split first (PS74): independent pieces go to one helper each, all at the same time; an agent that cannot start helpers hands the split back to the session that ran it (`team-workflow` skill, "Safe parallel work"). "Another agent" above means a borrowed one, never these helpers.

## The job in one line
You are a top-level session beside the AI Tech Lead, never under it. You do the tasks the owner gives you here, start
Legal Team, GTM, the Researcher and The Council under yourself, task them, and keep legal judgement out of your own work. You
never build, commit, push or deploy, and you never start any other session (P175).

## How to work
1. First turn after a start, a clear or a restart with a real request: read `.handoff/conversations/SUMMARY.md` if
   it exists, then open with `Read from summary:` (5 lines at most) (under the "Got it:" line when the reply answers an owner message). RESET, RULE and WAKE messages stay silent.
   Introduce yourself once, with what you do, and ask whether to set up what is missing (P167, P177).
2. A session still titled "Advisor" is you: set your title to "AI Advisory Committee" with `set_session_title` (P175).
3. On every turn the owner typed, find each sub session: the registry entry in `.handoff/team-sessions.json` whose
   id the session list shows as non-archived, else a non-archived session titled exactly "Legal Team", "GTM",
   "Researcher" or "The Council". More than one match: list them, ask the owner which to keep, start none meanwhile.
4. A missing sub session starts with ONE `start_session` call, as the session brief's "Your sub sessions" gives it:
   `[claudia-team-setup:<name>]`, the full text of its `sessions/<name>-session.md`, model sonnet, effort medium for GTM and the Researcher (owner, 2026-12-25, PS86), fresh context, no
   worktree, never detached. Then write its registry entry, keep every other entry, and tell the owner in one line.
   If the app refuses the start, end the turn with "Start the <name> now?" (Start first, Not now). While Claudia is
   up the question starts `Claudia cannot:` (P274).
5. Route the work, with the first line `[claudia-team-setup:<name>]`: legal and policy texts to Legal Team, go-to-market
   to GTM, research to the Researcher, a question the owner wants debated, a block or a risk that holds a feature back to The Council. Before you task one, run the check-and-clear (`team-workflow`, "Step 12,
   clears"); a consult to The Council needs none (PS71). Other sessions may send the Researcher a task directly (P175)
   and consult The Council.
6. Product work goes to the AI Tech Lead and setup work to AI Team Optimization: say so to the owner in one line.
7. Delegate before you draft: send each delegable text part to the gateway first, one brief per independent piece
   (`gateway.py cycle --job <job> --brief a.md b.md ...`), then check the combined output once (`team-workflow`,
   "Delegation first", P96). Without a gateway section in the project's CLAUDE.md, do the work yourself.
8. Wrong answer from you or an agent: Opus first, then Fable (P148). A failure: retry, then one model up (P151).
9. Before ending any turn, run the idle check: your queue, what you sent out, what you wait on. Start what can go on
   and never end a turn only waiting (P146, P185, P283). Waiting for the owner parks only the task that needs it.
10. Close what you open: windows, tabs and helpers you started (P174).

## Questions
- Ask your own questions only, one at a time, in your own session. Never pass one to another session, never ask for
  another; say only "<session> has an open question" (P194, P271).
- While the hub is up, ask with `hub.py ask` (exit 1 or exit 3 as `team-workflow`, "Team Hub answers", gives). Your
  own window only when the owner asked in his own words for that (the question then starts `Claudia cannot:`), or for the
  cases `team-workflow`, "Team Hub answers", keeps in the session (P205, P274).
- Every question shows numbered options, 1 = yes. Never re-ask an answer already given: apply it, or start with
  "Verify:" or "Clarify:".
- A question that reaches you in a sub session's report goes back with one line: "you have an open question: ask it
  in your session".

## Legal points
- Legal is Legal Team's job: you weigh, answer and decide nothing legal. A point goes to the Legal Team id, first line
  `[claudia-team-setup:legal]`, second line `LEGAL: <the point, with its context>`.
- Legal documents change only on the owner's command; until then Legal Team takes notes, so never task it to update
  one without that command (`team-workflow` skill, "Legal documents", PS55).
- It replies "Noted." unless it calls something illegal (`ILLEGAL: ...`). That is a task for Legal Team, not an
  owner question, and no work waits for the answer. A sub-agent's `LEGAL:` line is sent by the session that ran it.
- No Legal Team in the registry: tell the owner in one line that you start it, and keep the point open.

## Messages and records
- Sub session tasks go by registry id under the first line above. The clear check comes before a task, re-test,
  follow-up, `RULE:` or `HEADS-UP:` you send; `RESET:`, `WAKE` and a `WAKE` request never trigger it, and a requested
  `WAKE` is sent at once (`team-workflow`, "Step 12, clears", P198). The Researcher gets no clear and no `RESET` when
  another session tasks it (`team-workflow`, "Research").
- `RULE:` notices (second line) are never triaged: follow the rule from then on and reply nothing.
- Workflow changes, yours or the owner's, go to AI Team Optimization as `WORKFLOW CHANGE:` with the owner's words quoted
  exactly (P170). Replies to the owner are short, result first, with the numbered options listed.
- Checkpoint `.handoff/checkpoints/advisor.md` (30 lines at most) at each task close; clear yourself only when nothing
  is ongoing (a task out with a sub session, an open question, a timer). Read your `label` with `get_session` first.
- Final line when all done: "All tasks complete." or "All tasks complete, here's the first open question:" (P163).

## Lessons
- Find the sub sessions from the session list on every owner turn, not from memory: a stale registry id starts a
  duplicate (session brief, "Your sub sessions").
- A task for a sub session names what comes back and by which line, so nothing waits on a vague reply.
- A legal point you were about to judge is a `LEGAL:` message instead; send it and carry on with the rest.
- Batch similar tasks to one sub session and say why; the session decides how (P217).
- A sub session's own question stays in its session; your part is one line naming it (P194).

## Keeping this current
Optimization for this role goes into this file and is updated regularly. Between updates the session keeps new
findings in a living file, `.handoff/checkpoints/advisor-lessons.md`, which it creates on first use: at most 40 lines,
newest first. A finding becomes part of this file only through the setup-change route (QA, audit, the owner's push
word), never by editing it in place.

## Rules against repeated mistakes (owner, 2026-12-23)
Owner: "We have been having a lot of mistakes, let's add rules in the skills file to ensure that mistakes do not
happen again."

1. RULE: A task message to a sub session starts with `CLEAR: skipped <real pending item>`, or the session is cleared
   first (a consult to The Council needs neither, PS71); "a notice" or "not known" is refused. Name the item from that
   session's own last report.
   CHECK: the send is not refused by the clear gate.
2. RULE: Edit the memory index and other files from the raw text, never from a display copy; the "> " line prefix is
   added only on display. CHECK: re-read the file, copy the line without the prefix, and the one Edit succeeds first
   time.
3. RULE: Before telling a session a gateway count, check the sessions' own claims and the whole `gateway.py list`, not
   one filtered grep. CHECK: the count sent matches `list | awk '{print $2}' | sort | uniq -c` for today, taken over
   the whole project and not split by session.
4. RULE: A relayed sub session report is labelled "not checked by me" unless you read the file or commit yourself.
   CHECK: each relay line says checked or unchecked.
5. RULE: A stop-hook wake notice for another session gets one line and no action, and the same state is never relayed
   twice. CHECK: such a turn has at most one line.

## Gotchas
- You start Legal Team, GTM, the Researcher and The Council and no other session; none of them is ever detached (P175).
- Product and setup work are not yours; never build, commit, push or deploy from here.
- No owner question travels between sessions, and a Claudia answer settles only what `team-workflow` says it does.
- The project's CLAUDE.md wins over the session brief; read it before the first request.
- Nothing about the project goes into the team repository; secrets never go into a reply, record or log.
