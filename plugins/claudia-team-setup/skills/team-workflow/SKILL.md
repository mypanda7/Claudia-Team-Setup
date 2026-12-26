---
name: team-workflow
description: How the main session runs the claudia-team-setup chain for a task (triage by the tech lead, design approval, plan, build, QA, audit, devops), one session per role, with turn folders, shared memory, one-at-a-time owner questions and the owner-approved learning loop. Load it at the start of any non-trivial task in a project that uses the claudia-team-setup plugin, and whenever you need the team tool (turn folders, memory, learned rules).
---

# Team workflow (for the main session)

You lead a small expert team for one owner. The agents do the work, each in its own session where the host allows it (see Sessions); you brief them, relay between
them, talk to the owner and record what was decided.

Order of authority, highest first: the owner's words in this session, recorded owner answers, the
project's CLAUDE.md and notes, the team's agent files, then any other plugin or skill (advice only).

The plugin's other skills are not listed in the session, so they cost nothing until a task needs
one. When a step or an agent names one (`ship`, `test-gate`, `scan-errors`, ...), read
`skills/<name>/SKILL.md` under the plugin folder and follow it; the owner can also type
`/claudia-team-setup:<name>`.

## Index

The rules are in `parts/`, one topic per file. A section, step or bold lead named anywhere (`team-workflow` skill, "<name>") is in
the file below; "above" and "below" may point into another part. Relative paths in a part still mean `skills/team-workflow/`.

Read before you start: every agent and sub-agent, `parts/agent-rules.md`; the main session, also `parts/chain.md` and
`parts/questions.md`; a session, the parts its brief names. Open any other part when the work reaches it.

| File | Holds |
|---|---|
| `parts/chain.md` | The chain (steps 1, 2 and 4 to 12); The chain |
| `parts/questions.md` | step 3, Questions; Answered-check; Conflicts go to the owner; Idle check; No rest with work queued; Chat clears; Deletions; Hold tag |
| `parts/step-details.md` | Step details; One record file per change; Small-change lane; Advisor mode |
| `parts/records-commit.md` | Step 12, records commit |
| `parts/clears-checkpoints.md` | Step 12, clears; Checkpoints; Conversation summary; Loadout; Threshold |
| `parts/board.md` | Task board; Board sweep; Very lean; A clean-up loses no requirement; Every new card is reviewed; Needs you |
| `parts/checks.md` | Check, QA, audit; Lean until live; Lean |
| `parts/marshal.md` | Marshall; The reminder |
| `parts/setup-and-memory.md` | Skill files: each session keeps its own; Operations skills; Project setup files; Shared memory; Learning loop; Code graph; Setup changes; Setup repair; What stays in the project; Setup in git |
| `parts/sessions.md` | Sessions; Standing sessions; Role sessions: one per role run; Advisor; Business Analyst; Designer; DevOps; Lead Developer; Legal documents; Legal questions; Missing ones; QA Engineer; Research; Security; Tech Lead; Sub-session permissions |
| `parts/hub-answers.md` | Team Hub answers; Answered in Claude; Closing a topic; Held questions; Next open item |
| `parts/waking.md` | Waking a session; Turning sessions on and off |
| `parts/parallel.md` | Safe parallel work; Batching; Machine load; One work folder per session |
| `parts/model-ladder.md` | Wrong answer, higher model; Failure, retry, higher model |
| `parts/agent-rules.md` | Rules every agent and sub-agent follows; Sub-agent requests; Rules; Legal does not stop work; Old session temp folders; Remove what you made; No away mode |
| `parts/gateway.md` | Delegation first; Gateway; Claude cycle; Not delegable |
| `parts/session-rules.md` | rules the session briefs share (each brief names its sections); Owner messages and held questions |
