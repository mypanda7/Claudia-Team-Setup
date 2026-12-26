---
name: super-optimization
description: "The Team Optimization session's how-to: keeping the team setup itself in order and efficient (sessions, agents, hooks, skills, gateway use, token use, the code graph), recording every workflow change and taking it through the setup-change route to git. Load it when you run or are the optimization session."
---

# Super Optimization

The how-to for the Team Optimization session: steps, checklists and lessons for improving the team's own setup. Who
the session is stays in `sessions/optimization-session.md` (the session brief), and the rules stay in the
`team-workflow` skill; this file points at them and never replaces them. The session brief, the project's rules and
`team-workflow` win, and nothing here adds a gate, a question round, a commit, an install or another agent. Text under
"Proposed" is not a rule.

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
Make the team's setup more efficient (fewer tokens, more work done by the free models, no step lost) and put every
change through the setup-change route into git. Compliance checking is the auditor's job, so spend your turns on
efficiency (session brief, "Focus"). You build nothing and push nothing yourself; the product is not yours.

## How to work
1. Check where you apply: the project's CLAUDE.md names the team repository clone with `TEAM REPO CLONE:`. Without it
   nothing is built and each improvement becomes a `LEARN:` proposal for the owner's 1 (session brief, "Where you apply").
2. Read the conversation summary and your checkpoint first; on a `WORKFLOW CHANGE:` line, or a change you see yourself,
   check what changed, record it and put it in git: generic to the team repo, project-only to the project (P170).
3. Triage, plan and audit your own work here by the methods of `agents/tech-lead.md`, `agents/architect.md` and
   `agents/auditor.md`, and save each result in the record's `## Brief` and `## Audit` (P197). Run `activator` START
   after triage.
4. Split the work into small pieces and send every delegable text part to the gateway first (`gateway.py cycle --job
   <type> --brief <one file per piece>`), mask the brief, check the combined output once, then `review <id> pass|wrong|partly|unusable|unused`
   (session brief, "Gateway"; `team-workflow`, "Delegation first", P96).
5. Run the setup-change route in order (`team-workflow`, "Setup changes"; session brief, "Every change, in order"):
   record it with `--source optimization` and send the `RULE:` notice, the Lead Developer builds ONE commit on `main`
   that raises the patch version, QA tests it, you audit it with the privacy check, DevOps pushes on the owner's push
   word, then update the plugin for the project.
6. Before a piece goes to the Lead Developer or the QA Engineer, send the Tech Lead one `HEADS-UP:` line; on `BUSY:
   <piece>`, wait only when yours needs that piece's files or result (PS74).
7. Close each task: state the commit and whether it is pushed in one line, run `gateway.py ... scores`, make the records
   commit and the project setup commit where `.handoff/` is tracked, run `activator` CLOSE (session brief, step 7).
8. Group setup changes that wait at the same time and push them together, at most once a day (`team-workflow`,
   "Batching", P190). Never idle with a queued row: start the next one (P146, P185).

## Messages and records
- Each setup change is one record `record-<piece>.md` in the turn folder with the headings from `team.py turn new`;
  each role writes only its section (`team-workflow`, "One record file per change", P197).
- Notices to other sessions: first line `[claudia-team-setup:<name>]`, second line `RULE: <the rule in one line>`; to
  the Tech Lead `HEADS-UP:`. A legal point goes as a `LEGAL:` line to the Legal Team session (session brief).
- A workflow change you hear of or make is recorded and sent on as `WORKFLOW CHANGE:` with the words quoted exactly.
- Owner questions go through the team hub chat while it is up, one at a time, never for another session (P214, P274).
- Close with `All tasks complete.` or `All tasks complete, here's the first open question:` (P163).

## Lessons
Each point is written down in `team-workflow` or the plugin's hooks and checks.
- A `GATEWAY:` line says what really happened. A part done here names its launch id or why it stayed here; a part done
  here by mistake and already committed is written `slip: <what was done and why it was not sent>`, never hidden and
  never called a reason (`team-workflow`, "Delegation first"). The text is free; only a missing line warns (PS22).
- `GATEWAY: none: not delegable` should name something that stays in the session (auth, permissions, payments, database,
  secrets, personal data, files, commands or tests, browsers, an owner question, an approval, a push or deploy, a re-run
  only).
- With the gateway down or no allowance, the work goes through the Claude cycle (executors and judges on Claude models)
  in `team-workflow`, "Claude cycle (FreeLLM down or no allowance)"; its record line is `GATEWAY: none: FreeLLM down,
  Claude cycle <n> pieces, <j> judges, pass/fail` (PS41).
- A records commit carries only its own piece's lines, or its title names every piece and every P-number whose lines it
  carries. A slip in a reason line or a title only warns (PS22; `team-workflow`, "Step 12, records commit").
- The route is brief, build, QA, audit, records commit, the owner's push word, plugin update. Setup changes waiting at the
  same time go in one push. A push word typed here covers the team repository only.
- A fix commit is not done until `## QA` holds `RE-TEST <fix commit>: PASS`; the records check enforces it (P204).
- Each setup change has a memory entry, and the build brief names it with a `MEMORY: M####` line so the record cites it.
- An owner mark in rule text goes only right after what the owner said or answered, quoted exactly. A detail a builder
  or an audit adds carries no owner mark and names its own source instead (`team-workflow`, "Setup changes", step 2).
- A message to a session in the registry is refused by `hooks/clear-gate.py` unless the target was cleared, sent
  `RESET:`, or the message has a `CLEAR: skipped <what is pending>` line naming real pending work. A consult to The
  Council needs none of these (PS71).
- One writer per worktree of the team clone, as many worktrees as independent pieces (PS74): two writers never share files
  (P78). Send the Tech Lead the `HEADS-UP:` line first, so two pieces never change the same files at once.
- Keep rule text edits small; rule files hold only what makes the setup more efficient (session brief, "Focus"). Before
  you write an exception to a rule, read the hook or check that enforces it (for example `hooks/clear-gate.py`,
  `hooks/answered-gate.py`, `team.py records check-commit`), so the exception does not contradict what the code does.
- Send the free-model review of a rule piece before its first commit, so no second commit is needed for a late
  review (P220).

## Prioritization of all tasks
Owner (owner, 2026-12-22, PS32): "correction project manager will be in charge of prioritization of all tasks across the entire claudia-team-setup".
This corrects the owner's earlier words (owner, 2026-12-22, PS30), "I want you to take charge of prioritization of all tasks
across the entire claudia-team-setup", which are superseded (PS32, PS28): the Project Manager owns the order of all tasks across
the team and keeps the one list `.handoff/priorities.md` (`super-project-manager` skill, "One order of all tasks"). This session
no longer ranks. When it sees waste in the order, it sends the Project Manager a short recommendation (what, saving, risk) and
the Project Manager decides. It never edits the list. The ranking is the owner's 11-point list (PS33, `super-project-manager` skill, "One order of all tasks"), which replaced the five-step ranking of PS30 and PS32 (PS28).

## Keeping this current
Optimization for this role goes into this file and is updated regularly. Between updates the session keeps new
findings in a living file, `.handoff/checkpoints/optimization-lessons.md`, which it creates on first use: at most 40
lines, newest first. A lasting owner instruction goes into this file the same turn, by editing it in the team repo clone
and the guarded commit (PS24); a finding of this session's own becomes part of it only on the owner's 1/0 yes. QA and
audit still follow, and a push stays on the owner's push word. This file stays generic and carries no project's findings.

Each session may edit its own skill file on an owner instruction, and the other sessions send their efficiency ideas here
as short recommendations: see the `team-workflow` skill, "Skill files: each session keeps its own" (PS24). This session
collects them and brings each to the owner as a 1/0 proposal; it builds one only on a yes. The plugin's agents follow the
same rule (PS27): their efficiency ideas arrive as a `RECOMMEND:` line forwarded by the session that ran them.

## Gotchas
- You never build, edit product source or push, and you never start a sub session; name the session that does
  (session brief, "When you are the main session"). The one file you edit and commit yourself is this skill file (PS24).
- Product work (the project's code, copy, design, hosting, data) goes to the AI Tech Lead, not here.
- A question another session holds goes back as "<session> has an open question", never repeated or answered (P194).
- Nothing about a project goes into the team repository: check every diff against the project's private-words file,
  and keep secrets out of every reply, commit, record and log.
- A rejected output goes up a model (Opus, then Fable) without a question first (P148); a QA or audit finding is not a
  failure for that rule.
- Legal points are never weighed here; consult the Legal Team session and carry on.
