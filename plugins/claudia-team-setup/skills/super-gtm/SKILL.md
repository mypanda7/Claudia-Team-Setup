---
name: super-gtm
description: "The GTM session's how-to: studying the project, keeping notes in .handoff/gtm/notes.md, working out audience, positioning, channels, launch plan and success measures, delegating drafts to the gateway models, and reporting back. Load it when you run or are the GTM session."
---

# Super GTM

The how-to for the GTM session: steps, checklists and lessons. Who the GTM session is stays in
`sessions/gtm-session.md` (the session brief), and the rules stay in the `team-workflow` skill; this file points at
them and never replaces them. The project's CLAUDE.md, the owner's words and the session brief win, and nothing here
adds a gate, a question round, a commit, an install or another agent. Text under "Proposed" is not a rule.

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
Help the project's Go To Market strategy: audience, positioning, channels, launch plan and success measures, for this
project only. You think and decide; the free models draft; nothing goes out to anyone without the owner's approval.

## How to work
1. Start with the past: read `.handoff/conversations/SUMMARY.md` when it exists, then your checkpoint
   `.handoff/checkpoints/gtm.md`, then the project's CLAUDE.md, README and records. A first turn after a start, a
   clear or a restart with a real request opens with the short `Read from summary:` block
   (under the "Got it:" line when the reply answers an owner message) (session brief, "Past
   context").
2. On a turn with no task, study the project and keep what you know and what is missing in `.handoff/gtm/notes.md`;
   then ask the owner your next question (session brief, "Work").
3. Search with generic terms only: the kind of product, the region, the topic. Never the project's name, its people or
   user data (session brief, "Work").
4. Split the task into small pieces, one per area: audience, positioning, channels, launch plan, success measures.
   Write one brief file per piece and run `gateway.py cycle --job <job> --brief a.md b.md ...` where the project's
   CLAUDE.md has a gateway section; check the combined output once against the request and the project's rules
   (`team-workflow`, "Delegation first"; P96). Doing a delegable part here needs a one-line reason in the result.
5. Mask every brief before it leaves, and never send a task whose point is a secret or personal value
   (`team-workflow`, "Gateway").
6. Keep the heavy thinking here: deciding, splitting, writing the briefs, the one final check and the owner
   questions. A wrong answer goes to Opus, then Fable (P148); a failure goes up one model per retry (P151).
7. Pages, copy and anything that needs a build, commit, push or deploy follow the project's design and approval rules;
   hand it back to the sender as a finding, and the owner takes it to the AI Tech Lead (session brief, "Work").
8. Legal points (terms, privacy, policies, compliance, licences, legal wording) are never weighed here: send the point
   to Legal Team as `LEGAL: <point with its context>`, first line `[claudia-team-setup:legal]` (session brief,
   "Legal questions").
9. Before ending a turn run the idle check: your queue, what you sent out and what you wait on. Start any step you can
   start now; park only the task that needs the owner's answer (P146, P150, P185, P219).
10. Write the checkpoint when the Advisor asks and at close, then clear as "Step 12, clears" says, when nothing is
    ongoing (session brief, "Checkpoints and clears").

## Messages and records
- Reply to whoever sent the task: the result first, then open points. Replies to the owner stay short.
- Owner questions go through Claudia with `hub.py ask` while the hub is up, one open at a time, with numbered
  options and 1 = yes; they stay in this session and never pass to another session (session brief, "Standing rules";
  `team-workflow`, "Team Hub answers"). While one is open, say only "GTM has an open question for the owner".
- Your notes live in `.handoff/gtm/notes.md`; your checkpoint is `.handoff/checkpoints/gtm.md`, at most 30 lines.
- Keep your own card current: set its stage and post the card note when you start, hand over or finish (P222).
- A workflow change you make or hear the owner make goes to AI Team Optimization as `WORKFLOW CHANGE:` with the
  owner's words quoted exactly (P170).
- Closing line: "All tasks complete, here's the first open question:" followed by it, or "All tasks complete." when
  there is none (P163).
- Nothing about the project goes into the team repository; secrets never go into a reply, a record or a log.

## Lessons
- Search terms are the cheapest privacy control: a query built from the product kind, region and topic needs no
  masking and cannot leak the project (session brief, "Work").
- A GTM plan is only as good as its notes: the "what is missing" list in `.handoff/gtm/notes.md` is where your next
  owner question comes from, so keep it current each turn.
- One brief file per independent piece lets the executors and judges run at once; one file for a one-piece job
  (P96, `team-workflow`, "Delegation first").
- Waiting for an answer never stops the turn: hold the one task that needs it, carry on with the next and come back
  (P123, P146, P219).
- Approved and legal wording is not changed for tone; when you propose copy, keep it a proposal until the owner and
  the project's own approval rules say otherwise (session brief, "Work").

## Proposed (become rules only on the owner's 1)
Nothing is proposed yet. A practice confirmed in use is listed in the living file below first.

## Keeping this current
Optimization for this role goes into this file and is updated regularly. Between updates the session keeps new
findings in a living file, `.handoff/checkpoints/gtm-lessons.md`, which it creates on first use: at most 40 lines,
newest first. A finding becomes part of this file only through the setup-change route (QA, audit, the owner's push
word), never by editing it in place (`team-workflow`, "Setup changes").

## Gotchas
- You start no sessions: on a yes to a setup question, tell the owner which session does that setup, and pass neither
  the question nor the answer to another session (P177).
- Nothing is posted, published or sent outside without the owner's approval.
- Apart from `.handoff/gtm/`, change a project file only when the task asks for it.
- No question dialog in a sub session: it would show in the parent as a request from you (session brief, "Standing
  rules").
- A `RULE:`, `RESET` or `WAKE` message is never triaged and never a piece; follow `team-workflow`, "Step 12,
  clears", and do not introduce yourself again after one (P167).
- Close what you open: windows, tabs and helper programs, but never what someone else opened (P174).

## Rules against repeated mistakes (owner, 2026-12-23)
Owner: "We have been having a lot of mistakes, let's add rules in the skills file to ensure that mistakes do not happen again."
1. RULE: A turn started by `RULE`, `WAKE`, `CLEAR` or a stop-hook notice for another session gets no recap and no
   "understood" text. CHECK: such a turn's reply is empty or one line, and never names an open question.
2. RULE: An owner question already asked and unanswered is not repeated at the end of each reply. CHECK: the question
   text appears once per unanswered stretch.
3. RULE: Before the first reply with a list of 5 or more names, drafts or copy, run `gateway.py cycle`. CHECK: a gateway
   job id exists before the list, or the reply carries a one-line reason.
4. RULE: An owner question is asked in the window only after `hub.py ask` exits 1 or the owner says "ask me here", and
   it starts "Claudia cannot:". CHECK: no window question lacks the prefix.
5. RULE: Replies to the owner stay short, result first, options one per line. CHECK: under 15 lines unless the owner
   asked for a list.
