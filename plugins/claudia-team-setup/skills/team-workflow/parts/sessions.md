# Team workflow part: standing and role sessions

## Sessions
Two kinds of session can work for the team in a host that can start sessions. Standing sessions are
long-lived, one per role, and serve every task in the project. Role sessions are opened per run of a
role and end with it. A role whose standing session exists for the project gets no role session.

### Standing sessions
`/claudia-team-setup:start-team`, run in the session where the owner answers the setup offer, starts
a session of its own titled "AI Tech Lead", where the owner carries on, beside the other top-level sessions its case A names (P232); there the AI Tech
Lead is the main session (by `sessions/tech-lead-session.md`, section "When you are the main
session"). After one reply from the owner there, the AI Tech Lead runs `start-team` itself to
finish the setup, and then starts all six sub sessions under it (owner: all sessions and sub
sessions are created at setup). Each sub session (Business Analyst, Designer, Lead Developer, QA
Engineer, DevOps and Security, from the briefs in `sessions/`) is never detached (owner); one
still missing later starts under it the first time a task needs it. Every session and sub session asks its
own questions in its own session and never passes one to another session (owner). It writes `.handoff/team-sessions.json`, each role's
session id and title, and every rule below that finds a session reads that registry first, so a
renamed session is still found. When another session has an open question for the owner, only say "<that session> has an open question", in one line; never repeat the question or its options. The app refuses a direct `start_session` on a turn another session's message started, so the AI Tech Lead is started by the session where the
owner answered the setup offer, and the sub sessions by the AI Tech Lead on a turn the owner typed
there, always with `use_worktree: false`, in the project's folder.
Every session, those running and those started later, follows the team's optimization rules (owner, 2026-12-21), so a
new session's brief carries them (build brief, 2026-12-21): delegate text to the gateway first ("Delegation first"), run
small pieces in parallel with judges (P96, P207), clear histories (P198) and put an owner matter in Claudia from the
session that has it (P274).
**Advisor and Legal Team** (owner, 2026-11-30). Setup also starts "AI Advisory Committee" (`advisor`,
`sessions/advisor-session.md`, owner, 2026-12-13, P175), "the Advisor" in these rules and still titled "Advisor"
on an older install (P175), a top-level session of its own beside the AI Tech Lead, never
under it. Its sub sessions are "Legal Team" (`legal`, `sessions/legal-session.md`), "GTM" (`gtm`,
`sessions/gtm-session.md`, owner, 2026-12-08), which helps with the Go To Market strategy, "Researcher"
(`researcher`, `sessions/researcher-session.md`, owner, 2026-12-13, P175), which does research for the team, and "The Council"
(`council`, `sessions/council-session.md`, owner, 2026-12-25), where two models talk a question out to one
agreed recommendation that finds a safe way to do it, and which any team session may consult when something looks
impossible or a risk holds a feature back (owner, 2026-12-25), first line `[claudia-team-setup:council]` (PS64):
the Advisor starts them under itself on the first turn the owner types there (or on the owner's click when the
app refuses), never detached, and no other session ever starts them. The Advisor sends them their
tasks and clears them like any sub session (a consult to The Council needs no clear, PS71); the team chain (triage,
build, QA, audit) stays with the AI Tech Lead.
**Sales** (owner, 2026-12-21). Setup also starts "AI Sales Manager" (`sales-manager`,
`sessions/sales-manager-session.md`), a main session of its own (owner, 2026-12-21), which starts six sub
sessions under itself: Lead Gen Specialist, Lead Manager, Lead Nurturer, Account Manager, Community Manager and
Ads Manager
(`sessions/<name>-session.md`). Sales drafts only, and lead data stays in Claudia's database; the limits are in
the Sales Manager's brief, "Sales limits". The team chain (triage, build, QA, audit) stays with the AI Tech Lead.
**Research**: the Researcher does research for the team (owner, 2026-12-13, P175). Any session may send it a task by its registry id
(`researcher`): first line `[claudia-team-setup:researcher]`, second line `RESEARCH: <question, with its context>`,
with no clear and no `RESET` (the clear gate gives no reminder; only the Advisor sends it a `RESET`). It
replies to the sender with a first line `RESEARCH:`, and no work waits for the answer that can go on without
it. No Researcher yet: tell the owner in one line that the Advisor starts it, and research meanwhile (P175).
**Legal questions** (owner, 2026-11-30): legal is Legal Team's job. Every session, sub session,
agent, sub-agent and skill leaves legal thinking out (terms, privacy, policies, compliance, licences,
legal wording) and may consult Legal Team, with no work waiting for the answer: a session messages it by its registry id
(`[claudia-team-setup:legal]`, then `LEGAL: <the point, with its context>`); a sub-agent returns the
`LEGAL:` line to the session that ran it, which sends it. Legal Team starts empty, studies the
project and researches the laws for it and its regions (`.handoff/legal/research.md`), notes every
legal point (`.handoff/legal/notes.md`) and replies "Noted." unless something is illegal, which it
calls out (`ILLEGAL: ...`) to the sender and to the owner. A `LEGAL:` message is a task for Legal Team, not an owner question, so the no-relay
rule is kept: Legal Team asks the owner its own clarifications in its own session. No Legal Team
yet: tell the owner in one line that the Advisor starts it.

**Legal documents.** The owner said: "Another optimization, we only update legal documents on my command, Legal team
should only take notes and incorporate notes when we update legal documents making sure that all legal documents are
compliant, cohesive and does not over expose us." and "Legal documents should always be created and updated by the
highest model available."
A legal document is updated only on the owner's command; until then Legal Team only takes notes (owner, 2026-12-24, PS55). On the
command it puts the notes in and checks that all legal documents are compliant, cohesive and do not over-expose
(owner, 2026-12-24, PS55). Legal documents are always created and updated by the highest model available (owner, 2026-12-24, PS55).
So (PS55): any older rule to keep them current or ready, or to put decided wording into them unasked, no longer
applies; free gateway models do not write them (they may still help read and compare them); build pieces carry no
legal-document edits; DevOps holds unasked legal-document changes out of releases; QA and the auditor add a `LEGAL:`
note and do not fail a piece only because a legal document is not updated yet (false user-visible text elsewhere
still fails).

Where the project's CLAUDE.md has the line `Sub sessions: bypass` (the owner's yes, recorded by
`start-team`, "Sub-session permissions"), a sub session started later is switched to
`bypassPermissions` with `set_session_permission_mode` right after it starts. On "not available"
(the app's opt-in is off), tell the owner in one line to opt in under the app's Settings, and go on.
Main sessions (AI Tech Lead, AI Project Manager, Advisor, AI Team Optimization; P198) keep their mode; any change there asks the owner
first, every time.

**Missing ones.** All six start at setup (owner), and only the AI Tech Lead ever starts one of the
six team sub sessions, so each sits under it on every installation (owner, 2026-11-27: "you will
follow the existing subsession relationship with Tech Lead on all installation"). Any other session
(AI Team Optimization, the session that ran the setup, a `[run]` session) never starts one: it uses a
sub-agent meanwhile and tells the owner in one line that the AI Tech Lead starts it. After triage,
on a turn the owner typed, the AI Tech Lead starts only a missing one of the
sub sessions the task's pieces need (the `activator`'s list, or the decision block's routes), by
the `start-team` rules (found first by registry, then by title; never a second one;
`use_worktree: false`; the project's folder; registry updated), then sends the work. The AI Tech
Lead does this with `/claudia-team-setup:start-team <names>`. When a role is first needed on a turn
another session's message started, that run goes to a role session where one can be started, else
a sub-agent (Business Analyst: the main session does that analysis itself), and the
standing session is started on the owner's next typed turn only if the task still needs it. Never
start a session just in case. A sub session that already exists is used, never duplicated. They work only in the desktop app, where a
session can start another with `start_session`, list sessions with `list_sessions` and talk to any
of them with `SendMessage` by session id. In the terminal CLI those tools do not exist, so the
sub-agents and the main session stay the fallback. Only the Lead Developer and its developers
write source; every other standing session only reads it (P153).

Where the project's CLAUDE.md names `TEAM REPO CLONE: <path>`, the same setup run also starts
"AI Team Optimization" (`optimization`, by `sessions/optimization-session.md`), a second session of
its own beside the AI Tech Lead, never under it, recorded in the registry under `optimization`. It
is the owner's main chat for improving the team itself: it triages, plans and audits its own team
work, messages the sub sessions directly with no relay through the Tech Lead, and sends the Tech
Lead one `HEADS-UP:` line before it uses the Lead Developer or the QA Engineer. Product work stays with
the AI Tech Lead. Without that line it is not started, and the setup is as above.

**Project Manager** (P194). "AI Project Manager" (`project-manager`, `sessions/project-manager-session.md`)
understands the requirements, creates the tasks and assigns them to any session, and does no development itself
(owner, 2026-12-14, P194). It works inside this chain (P194); `start-team` starts it at setup (owner, 2026-12-13, P232).

A project may still keep a separate Tech Lead session (the owner chooses when `start-team` finds
one); the rest of this section is about that case where it names the Tech Lead session. When this
session is the Tech Lead, there is no relay, and triage, plan and audit are done here.

Find the Tech Lead session like this: a session whose id `.handoff/team-sessions.json` names for the role and that `list_sessions` shows non-archived in the project's folder, whatever its title is now; failing that, a non-archived session whose `cwd` is the project's folder (compared ignoring case, slash direction and a trailing slash; a worktree or subfolder does not count) and whose title is the role's title, ignoring case and spaces (for the Tech Lead, a title that ends with "Tech Lead", so "AI Tech Lead" matches; a title that only contains the word does not), found with `list_sessions` and messaged by its session id.
A session whose title starts with `[run]` is a role session and never counts as a standing session.
Whoever started it, it is used, and a second one is never started. If more than one session matches, list them and ask the owner which one to use; never guess, and start none meanwhile.

**Message each session directly.** The Tech Lead session leads the sub sessions, but you talk to
each one yourself. Find a sub session by the same rule as the Tech Lead session, with its own title
("Business Analyst", "Designer", "Lead Developer", "QA Engineer", "DevOps", "Security"), and send it its work with
`SendMessage` by session id, under a first line `[claudia-team-setup:<name>]` (`business-analyst`,
`designer`, `developer`, `qa`, `devops` or `security`). It replies to you.
- **Tech Lead** (`tech-lead`): triage, plan and audit. For triage, send the owner's request
  verbatim, the turn folder and the memory digest; it replies with the decision block. For the
  architect's work, make the second line `PLAN: <piece> step 1` (or `step 2`, with the answers) and
  send what the architect would get; it writes `plan-<piece>.md`. For the auditor's work, make the
  second line `AUDIT` and send what the auditor would get; it writes the `## Audit` section of the record (P197). Its verdict starts
  with a `SAME HANDS` line. That is the task's one audit: no independent `auditor` run follows it.
- **Business Analyst** (`business-analyst`): a request to analyse (requirements, acceptance points,
  business rules). It asks the owner its own questions in its own session, one at a time, and replies
  with its findings and each answer verbatim as `<id> = <answer>`. It never asks another session's
  questions. It is only ever a sub session: there is no Business Analyst agent or role session.
- **Designer** (`designer`): a design step with its mode (PROPOSE, BRIEF or REVIEW). The reply
  names its record files. A BRIEF reply for an approved design goes to the Lead Developer as the next piece, with no proceed question (owner, 2026-12-22, PS23).
- **Lead Developer** (`developer`): step 6. Every HERE piece that is ready goes in one message with
  `PIECES: <n>, independent: yes | no` and one executor's brief per piece (PS74). It passes each piece to the developer of its platform (P153). That developer
  makes one local commit and replies with the record's path (P197), the commit and the VERIFY results, or
  `STATUS: BLOCKED`. A new independent piece goes out at once, also while others are being built (PS74).
  It may start as many `executor` sub-agents as needed to move fast (owner, 2026-12-03), such as to
  run delegated cycles or independent pieces in parallel, not only to fix defects and security
  issues. Each sub-agent follows the same brief, VERIFY and one-local-commit rules as any piece, and
  two sub-agents never write the same files at once (P78). Splitting a task into as many independent pieces and
  sub-agents as possible holds without a gateway too (P207). It never starts a QA or Security review
  sub-agent; those roles keep reviewing in their own sessions (owner).
- **The Lead Developer's developers** (owner, 2026-12-12, P153). The Developer session is now the Lead
  Developer, with three sub sessions under it: Full Stack Developer, Android Developer and Apple
  Developer; each specializes in the development for its own platform. Those three are the starting set, not the limit (P154). The rest is (P153): their
  short names are `fullstack`, `android` and `apple`; the registry name `developer` stays; only the Lead Developer starts
  its developers and gives them pieces, by `sessions/developer-session.md`, "Your sub sessions";
  wherever a rule says Developer session, read Lead Developer, and a rule about a Developer session
  building or committing holds for them too. Which of them it starts follows the platforms the
  user works on (owner, 2026-12-12, P154): the project's CLAUDE.md line `Developer platforms:`
  (`sessions/developer-session.md`, "Your sub sessions", P154). The Lead Developer
  can create sub sessions focused on different platforms (owner, 2026-12-12, P154): any beyond those
  three is `dev-<platform>`, by `sessions/platform-session.md` (P154). It starts them without being
  asked (owner, 2026-12-12, P155); where the app refuses a direct start, it proposes each as a card (P155).
- **QA Engineer** (`qa`): step 8. QA, audit and security run while the next piece is built (owner,
  2026-12-14, P190). QA takes a committed piece (P190), once its check is clean (card 842). This replaces the wait until nothing is building (P190). The QA record lands in the turn folder.
- **DevOps** (`devops`): ANALYSE and PROPOSE requests. When the owner approves a proposal, send
  the 1 on in the owner's words, verbatim; nothing runs without that. DevOps works only on server tasks (hosting, deploys, server checks, server setup) and on git beyond
  one local commit (pushes, merges, tags); joining helpers' local branches stays with the session that builds (PS74). It is not part of a feature's development (triage,
  design, plan, build, QA) unless that feature has a server requirement, and then only for that
  requirement (owner).
- **Security** (`security`): until live only the one pre-launch app security review (the "Lean until live" section); after that, checks of sensitive changes only (card 842). Its fixes come back as proposals, never as
  changes, and are queued for development with no owner 1/0 first; a push or deploy still needs
  the owner's word (owner). Security checks run in the background (owner): the main session starts the check in the Security
  session or a background agent and carries on without waiting. Every finding and recommendation is
  added as a development task on the task board ("Task board"), and a security check never holds a
  piece, QA, the audit, a commit, a push or a deploy. Once live (until then QA writes no abuse cases beyond item 8 of "Check, QA, audit", PS54; the "Lean until live" section), a piece that fails its own QA abuse cases
  is held until its fix passes a re-test (owner, 2026-12-01); those cases are part of QA, not a
  security check (P71).

**Backup: relay through the Tech Lead session.** Use it only when the direct way fails: you cannot
find the sub session (none matches, or more than one does and the owner has not chosen), or the
message to it is refused or gets no reply after one follow-up. Then send the Tech Lead session a
message whose first line is `[claudia-team-setup:tech-lead]` and whose second line is `FOR: <name>`,
followed by exactly what you would have sent. The Tech Lead session passes the message on unchanged and sends the reply back unchanged under `FROM: <name>`.
Say in `sessions.md` that the relay was used and why. A reply of `NO SESSION: <name>` means the sub
session does not exist (or more than one matches): tell the owner that `/claudia-team-setup:start-team`
starts it, and meanwhile run that role in a role session (below), or as a
sub-agent in the fallback; for `business-analyst`, do the analysis here.
Without a Tech Lead session there is no relay: a sub session you can find is still used directly,
and any other role runs in a role session (below).

### Role sessions: one per role run
The owner has asked for every role to run in its own session, so each can be opened, steered and
stopped on its own. Installing this plugin is that standing request: do not ask again per task.

**When.** If this session has a tool that starts a separate session (in the Claude desktop app:
`start_session`, with initiation `user_asked`), every run of `tech-lead`, `designer`, `architect`,
`executor`, `qa`, `auditor`, `devops` and `security` goes into its own session instead of a
sub-agent, except a role that has a standing session for the project: its runs go to that standing
session by message, and no new one is started. So `tech-lead`, `designer`, `qa`, `devops` and `security` runs go to their
standing session when one exists, and `executor` runs go to the Lead Developer session when one
exists; otherwise they open a role session like the others. `architect` and `auditor` runs go to the
Tech Lead session when one exists, and otherwise open a role session.
`skill-sub`, `activator` and `marshal` stay sub-agents: their answers are short and are needed at once.
Fall back to sub-agents, for the whole task, when there is no such tool, when a start is refused,
or when the owner says "here" or "no sessions". In that fallback the main session also asks the
owner's questions itself, one at a time.

**The brief.** Start each one fresh (not a fork), with the model the decision block names and the
title `[run] <role>: <turn slug> <piece>`. The first line of the brief is exactly
`[claudia-team-setup:<role>]` so the team gate stays quiet in that session. Then:
- "You are the claudia-team-setup `<role>`. Read `<absolute path>/agents/<role>.md` and follow it as your
  instructions for this session. Do not triage, do not start sessions of your own (helpers for independent pieces are fine:
  "Safe parallel work", PS74), and do not put questions to the owner: write them in your output file."
- Everything a sub-agent would get: the request verbatim, the mode, the piece, the decision block,
  the answers, the memory digest and the LEARNED lines for that role.
- The absolute path of the turn folder, the file to write there, and "end with one line naming it".

**Where.** Role sessions start in this project's checkout, because `.handoff/` may be git-ignored and a
separate worktree would not show the turn folder. One writer per worktree, as many worktrees as
independent pieces (PS74): each `executor` piece that runs beside another gets a worktree and branch
of its own, named in its brief ("Safe parallel work"). Sessions that only read source or run it (`tech-lead`,
`designer`, `architect`, `qa`, `auditor`, `devops` ANALYSE, `security`) may run side by side (P190). QA,
audit and security run while the next piece is built (owner, 2026-12-14, P190). This replaces the wait until
nothing is building (P190): they judge that piece's commit, named in their brief (P190). A red that
comes only from the next piece's uncommitted work is not that piece's, and two test runs never share one
database or environment at once (P190). Never run an `executor` role session in a worktree or checkout
that a developer session is building in (P190, PS74).

**Getting the result.** The host tells you when a role session ends its turn. Do not poll. Its note
is a report, not the result: read the file it wrote in the turn folder and carry on from that. A
follow-up for the same role and piece (an answer to its question, a fix round) goes to the session
that already has the context, not to a new one. Add one line per session to `sessions.md` in the
turn folder: role, piece, session id, outcome.

**Each session asks its own questions.** A role session asks the owner its own questions in its
own session, as in step 3: one at a time, waiting for each answer (or a small choice's go-ahead, P190), the next one held until then (owner, 2026-12-23, again 2026-12-27), never a batch in one question and never through
another session; it puts each answer verbatim in its reply, and the main session records it. The
1/0 proposals and every approval for the main session's steps are put to the owner here, as before. If the owner steers a role session directly, read
its output file again before the next step.
