# claudia-team-setup

A small expert team for Claude Code, packaged as a plugin. It gives any project the same way of
working: a tech lead triages every task, a designer gets the owner's approval before any UI is
built, an architect plans backend pieces, an executor builds each piece, independent pieces at the same time, QA tests it the way a user would, an auditor checks
the result against the owner's own words, and devops proposes anything that leaves the machine.
Where the host can start sessions (the Claude desktop app), each role runs in its own session.

The team is project-agnostic. Everything specific to a project (brand, stack, hosting, standing
decisions) stays in that project's `CLAUDE.md`, and the project's rules always win.

## Built for people building startups

You may be one founder or a tiny crew. This puts a whole team inside each project, without the hiring.

- **A team, not one chat.** Tech lead, designer, developers, QA, DevOps and more. In the desktop app the main roles have their own sessions you can open and steer.
- **Your screens change only with your OK.** The designer proposes, you approve, then it gets built.
- **Design live, like sitting next to a designer.** For layout and look changes the designer tries them on your running local page while you watch and comment (desktop app).
- **Work never sits idle.** Each session keeps one question open for you, carries on with other tasks while it waits, and asks the next as soon as you answer.
- **Checked before it counts as done.** QA tests what was built, and an auditor compares the result with your own words.
- **Less re-reading, fewer tokens.** Shared memory and short checkpoints let sessions pick up where they left off. Drafts can also go to cheaper outside models through your own gateway, and the answers are checked before use.
- **It works through failures.** After a failure it reads the error, retries, then moves up to a stronger model.
- **It learns from you.** A rule you approve can be added to the team itself (see [How the team learns](#how-the-team-learns); adding it needs a clone you can merge into).

## Install

Moving to another computer? See [docs/new-machine.md](docs/new-machine.md).

Easiest way: ask Claude "install claudia-team-setup from mypanda7/Claudia-Team-Setup and follow its After
installing steps". It runs the installer below, which ends with the setup question.

One-line installer, run from your project's folder. Read the script first:
[install.sh](https://raw.githubusercontent.com/mypanda7/Claudia-Team-Setup/main/install.sh) and
[install.ps1](https://raw.githubusercontent.com/mypanda7/Claudia-Team-Setup/main/install.ps1). They run
the two `claude plugin` commands below, plus the read-only `claude plugin marketplace list` to see
whether the marketplace is already added, and write nothing else.

macOS / Linux:

```bash
curl -fsSL https://raw.githubusercontent.com/mypanda7/Claudia-Team-Setup/main/install.sh | sh
```

Windows (PowerShell):

```powershell
irm https://raw.githubusercontent.com/mypanda7/Claudia-Team-Setup/main/install.ps1 | iex
```

Or run the two commands yourself. Then nothing is asked in that session: the question comes on
your first message in the next session.

```bash
claude plugin marketplace add mypanda7/Claudia-Team-Setup
```

```bash
claude plugin install claudia-team-setup@claudia-team-setup --scope local
```

### After installing (for Claude, when it ran the install)

Plugin commands and hooks load only when a session starts, so the setup question is asked here, in
the session that installed the plugin, with no restart:

1. First greet the owner and introduce yourself as their claudia-team-setup with a short note on what you do and that they can ask you anything (P177), then say "claudia-team-setup
   installed successfully." (owner, 2026-12-13, P167)
2. Ask the owner only this, and wait for the answer:
   "Create the AI Tech Lead session (and all six sub sessions under it when the setup finishes), the AI Advisory Committee session (with its Legal Team, GTM, Researcher and The Council), the AI Sales Manager session (with its six Sales sub sessions), the AI Project Manager session and install the companion plugins?"
   - First choice: if the session has, or can load, a tool that asks a question with clickable
     options (in Claude Code: AskUserQuestion), ask it there with exactly two options: "Set up
     now (Recommended)" (= 1: creates the sessions and installs the companion plugins, turned on) and "Not now" (= 0: asks
     again next session). A dialog dismissed without a choice counts as "Set up now" (the default).
   - Back-up, only when the dialog can't be shown (no such tool, or the call fails or is
     refused): ask it as text ending "1 = yes (recommended), 0 = no." and wait. Dialog or text, your message lists the numbered choices. A typed 1/yes or 0/no counts
     either way; any other free-text answer from the dialog is the owner's own words.
   - Either way it is asked once in this session; it returns in the next one.
3. On 1 ("Set up now"), on that same owner turn: find the installed plugin's folder with `claude plugin list`,
   read its `commands/start-team.md` and follow it step by step (the `/claudia-team-setup:start-team`
   command itself is not loaded until a new session). It creates the AI Tech Lead session; the
   owner opens it and replies there once, and the AI Tech Lead then finishes the setup and
   installs the companion plugins (turned on) and starts all six sub sessions under itself (the Lead Developer starts its own developers by itself (where the app refuses a direct start, as cards you click); where the project's `Developer platforms:` line is missing, open it and it first asks which platforms you'll build for); only
   the AI Tech Lead ever starts one of those six. The same run also starts the "AI Advisory Committee", a top-level
   session whose sub sessions, Legal Team, GTM, Researcher and The Council, it starts under itself. It also starts the top-level "AI Sales Manager", which starts its six Sales sub sessions under itself (P282), and the top-level "AI Project Manager" (P232). If `start_session` is not loaded, first run ToolSearch query
   `select:mcp__ccd_session__start_session`, alone in its message. Only if that finds no match, say
   in one line that this session offers no session-start tool (the terminal CLI, or a desktop app
   that is older or has session tools off; suggest updating the app) and that the team keeps using
   its sub-agents.
4. On 0 ("Not now"), do nothing more: the `setup-offer` hook asks again at the start of the next session.

Three steps follow in the AI Tech Lead's setup run: a code graph of the project (automatic);
the outside models: it asks once whether to set up FreeLLMAPI, then
checks the local router, the key variable and the private words, and proposes the CLAUDE.md section; and
clearing: it asks "Let team chats clear themselves?" (PS67).

To say yes to clearing, you add one line yourself to the `permissions.allow` list in `~/.claude/settings.json`:
`"mcp__ccd_session_mgmt__clear_session"`. Setup shows copy-ready examples and never writes it. The line lets any
session clear without the safety check; delete it to undo. Say no, or close the question, and nothing changes: you type
`/clear`. What Remote Control costs: a chat with it on cannot clear itself until it is switched off. The team switches it off,
clears and switches it on again, but the app may block that switch or ask you first, and until then the chat keeps growing and
uses more tokens (PS67).

On another computer with a project that already has a team, your first message there starts a check for
the team's sessions; when there are none, you get a greeting and an offer to set them up. The terminal CLI
has no session tools, so it skips this.

Weren't asked? Run `/claudia-team-setup:start-team` in a new session. Until the team is set up, the
question comes on your first message in every new session; a new session may also show a one-line
notice. If a setup stopped halfway, open AI
Tech Lead and click Finish setup there (or type a reply): it finishes the setup (new sessions remind you until then).
As a last resort, deleting `.handoff/team-setup-started` in the project brings the question back.

Update later with:

```bash
claude plugin update claudia-team-setup@claudia-team-setup
```

## What is in it

| Part | What it does |
|---|---|
| `agents/tech-lead` | First stop. Splits a task into pieces, lists the open questions, names the route and model per piece. |
| `agents/designer` | PROPOSE, BRIEF and REVIEW modes. No UI is built before the owner's 1. |
| `agents/architect` | Plans API, data model, auth and job pieces before the build. |
| `agents/executor` | Builds one piece from a brief. One local commit. Never pushes. |
| `agents/qa` | Runs the product and tests what was built, lean: 1 positive and 2 negative tests (the least, not the limit, for code real users run or that saves their data). PASS or FAIL with steps to reproduce. Never fixes. |
| `agents/auditor` | PASS or FAIL against the owner's request, with evidence: a saved run on that commit, or its own where none is saved. |
| `agents/devops` | Read-only analysis, and proposals for every push, deploy or server change. |
| `agents/security` | Security analysis of the owner's own project. Findings only, no fixes. |
| `agents/paralegal` | Reads the project's legal documents for conflicts and writes a review. Changes no legal document. |
| `agents/marshal` | Checks whether the team's rules were followed, and calls out who missed one, two rules that clash, or a rule nobody checks. Read-only; never holds a task. |
| `agents/activator` | A cheap sub-agent that switches this project's plugins on only when a task needs them and off after, with `team.py loadout`, and names the sub sessions a task needs. Never uninstalls or edits settings. |
| `agents/skill-sub` | A read-only helper that answers one narrow question for another agent, using one named skill. |
| `agents/dispatcher` | Launches and watches pieces delegated to cheaper outside models through a gateway. Does nothing without one. |
| `agents/messenger` | Carries one question to, or reads replies from, a channel outside the app that the project names. |
| `agents/video` | Builds and renders video in code from an approved brief. |
| `skills/team-workflow` | The chain for the main session, plus `scripts/team.py`, the skill roster (`ROSTER.md`) and the project templates. |
| `skills/` (the rest) | Shipping, testing and operations skills: see "Skills" below. |
| `commands/` | `/claudia-team-setup:triage`, `:design`, `:plan`, `:qa`, `:audit`, `:dispatch`, `:learn`, `:companions`, `:start-team` (starts the standing sessions). |
| `sessions/` | The standing briefs for the Tech Lead, Business Analyst, Designer, Lead Developer (and its platform developers: Full Stack, Android, Apple or any other), QA Engineer, DevOps and Security sessions. |
| `hooks/` | The team gate, plus the project's operating rules and notes reminders: see "Hooks" below. |

### Hooks

| Hook | Runs on | What it does |
|---|---|---|
| `setup-offer` | session start, first prompt of a session | Until the project has `.handoff/team-setup-done`, shows a one-line notice at session start and asks once per session whether to run `/claudia-team-setup:start-team` (1 = yes, 0 = ask again next session); while a setup is started but not done, it reminds you to finish it in AI Tech Lead. The AI Tech Lead writes `team-setup-done` just before it starts the sub sessions. |
| `tech-lead-gate` | every prompt | Reminds the session to triage first: the full text once per session, two lines after. |
| `operating-rules` | every prompt | Prints the project's own non-negotiable rules and points at the most relevant project note. |
| `notes` | session start, first prompt, stop, before a helper starts | Points at the project's notes index, and reminds the session to update notes when code changed and no note did. Shows the owner's temporary orders in `.handoff/orders.md` again after every start, clear and summary, and warns, without stopping it, when a helper is started with no model named; a fork gets no warning. |
| `split-ask` | after each batch of tool calls, stop | In a team session: at 30 tool calls in a turn without a helper, reminds it to split the work; from 40, holds that turn's end once and asks it to start helpers for what is left or to write `ALONE: <reason>`. A turn that a background hook woke, every turn a Team Hub message starts among them, is only reminded, never held. |
| `status-gate` | stop, before Team Hub posts the answer | In the Project Manager's session: a status answer from a turn that did not run the three hub reads (or `pm_status.py`) is held back once, so the session looks first and answers again. |

No hook ever blocks a prompt. They need Python on the PATH; without one they do nothing.

The gate stays quiet for slash commands, pasted terminal output, agent reports, short replies, a
single short question with no build verb, and the briefs the team sends to its role sessions and
standing sessions (they start with `[claudia-team-setup:`). A request that starts with `quick:` skips
triage; QA and the auditor still run.

The rules and notes reminders print nothing until the project has a `.claude/operating-rules.md`
(copy `skills/team-workflow/templates/operating-rules.md` and fill it in). The owner's temporary orders and the
helper warning need no such file.

Switches, set to `1` for a session: `CLAUDIA_TEAM_SETUP_GATE_OFF`, `CLAUDIA_TEAM_SETUP_GATE_FULL` (always the
full gate text), `CLAUDIA_TEAM_SETUP_RULES_OFF`, `CLAUDIA_TEAM_SETUP_NOTES_OFF`. `CLAUDIA_TEAM_SETUP_RULES_FILE`
names another rules file.

## How a task runs

1. A turn folder is created for the task in the project's git-ignored `.handoff/`.
2. The tech lead returns a decision block: pieces that are clear now, questions, blocked pieces.
3. Questions go to the owner one at a time, with options and a recommendation. An answer is final.
4. UI pieces get a design proposal and the owner's 1. Backend pieces get a plan.
5. The executor builds each piece and commits it locally.
6. QA runs the product and reports bugs with steps. Fixes go back to the tech lead.
7. The auditor checks the whole turn. Fixes go back to the tech lead.
8. Marshal checks the task against the team's rules and calls out a miss. It holds nothing back.
9. Devops proposes the push or deploy. The owner approves it.

## Sessions

In a host that can start sessions (the Claude desktop app), the team works in two kinds of session.

- **Standing sessions** are long-lived: one Tech Lead session per project and, under it, up to six
  sub sessions (Business Analyst, Designer, Lead Developer, QA Engineer, DevOps, Security), all created
  when the setup finishes and then used for every task.
- **Role sessions** are opened for one run of a role and end with it, so the owner can open, steer
  and stop each run on its own.

They fit together like this. When the project has a Tech Lead session, the tech lead, designer, executor
(as the Lead Developer and its developers), QA, devops and security work in the standing team, and no role session is
opened for them; otherwise they open a role session like the others. The architect's and auditor's
work goes to the Tech Lead session, and opens a role session only when there is none. `skill-sub` and `marshal` are always sub-agents, and the Business Analyst is only ever a sub session.

### Standing sessions

`/claudia-team-setup:start-team` (or "Set up now" in the setup offer) starts the "AI Tech Lead", a
session of its own, where you carry on. Click Finish setup there (or type a reply) and it finishes the setup. It then starts
all six sub sessions under it in the Claude desktop app's sidebar (only the AI Tech Lead ever
starts one; one missing later starts under it the first time a task needs it), each from its brief in `sessions/`, in the project's own folder (never a worktree). The
app nests a session under the one that started it, and only lets a turn the owner typed start one directly, so a sub session first needed on a turn another session started runs in a role
session or as a sub-agent until your next typed turn. Pass any of `business-analyst`, `designer`,
`developer`, `qa`, `devops` or `security` to start those now, or `all` for all six.

```
AI Tech Lead (you work here)   triages, plans, audits
    ├── Business Analyst analyses requirements, asks its own questions
    ├── Designer         proposes, briefs and reviews UI
    ├── Lead Developer   hands each build piece to its platform developer
    │     ├── Full Stack, Android, Apple or any other platform's Developer
    ├── QA Engineer      runs the product, PASS or FAIL
    ├── DevOps           proposes every push or deploy
    └── Security         analysis only

AI Advisory Committee          advice; leads its four sub sessions
    ├── Legal Team       researches the laws, notes every legal point, calls out what is illegal
    ├── GTM              Go To Market strategy
    ├── Researcher       research for the whole team
    └── The Council      two models debate to one recommendation

AI Sales Manager               runs sales; leads its six sub sessions
    ├── Lead Gen Specialist         finds potential leads and monitors messages
    ├── Lead Manager     closes vetted leads
    ├── Lead Nurturer    follows up with leads that are quiet or not ready
    ├── Account Manager  takes onboarded customers
    ├── Community Manager social posts, monitoring and replies
    └── Ads Manager      creates and manages ads, drafts only

AI Team Optimization           improves the team itself (only with TEAM REPO CLONE)
AI Project Manager             turns the owner's instructions into tasks (started at setup, P232)
```

You carry on in the AI Tech Lead: on your turns it is the main session, so it triages, plans and
audits there and messages each sub session directly. An existing Tech Lead session is reused, never
duplicated. `start-team` records every role's session id and title in `.handoff/team-sessions.json`,
and every "find a session" rule reads it first, so a renamed session is still found. The owner can
type to any of them directly. Every session asks the owner its own questions in its own session, one
at a time; while one has an open question, every other session only says "<that session> has an
open question", in one line. A project whose CLAUDE.md says
`Setup changes: automatic, straight to main` sends each generic setup change to the team repo's
`main` after QA and audit, with no per-change 1 (see `team-workflow`, "Setup changes").

| Session | What it does | Main session uses it for |
|---|---|---|
| AI Tech Lead (main session) | Triages, plans backend pieces by the `architect` method and audits each turn by the `auditor` method; starts and leads the sub sessions. Never builds, edits source, commits or pushes. | Each request (a decision block), each plan and each audit. |
| AI Team Optimization (main session for team work) | Only where the project's CLAUDE.md names `TEAM REPO CLONE:`; started beside the AI Tech Lead, never under it. Triages, plans and audits its own changes to the team (setup, sessions, agents, hooks, skills, token use, gateway, code graph), messages the sub sessions directly with no relay through the Tech Lead, and sends the Tech Lead a `HEADS-UP:` line before it uses the Developer or QA. Never does product work. | Every change to the team: built in the clone, tested, audited, pushed, installed. |
| AI Project Manager (top-level session; started at setup, P232) | Understands the requirements, turns every owner instruction into a task, assigns it to any session and follows up; does no development (P194). Works inside the standard chain (P194). | Keeping every instruction on the task board and moving (P194). |
| AI Advisory Committee (top-level session) | Started at setup beside the AI Tech Lead, never under it. Takes the owner's advisory tasks and leads four sub sessions, Legal Team, GTM, Researcher and The Council, which it starts under itself; no other session starts them. Never builds, commits or pushes. | Advice; legal work through Legal Team, Go To Market through GTM, research through the Researcher, a two-model debate through The Council. |
| Legal Team (the Advisory Committee's sub session) | Starts empty, studies the project and researches the laws for it and its regions; notes every legal point and replies "Noted." unless something is illegal, which it calls out. Every other session and agent may consult it and leaves legal thinking to it. Drafts legal texts when asked; drafts, not legal sign-off. Asks its own questions with its `wrap_up` box. | All legal work. |
| GTM (the Advisory Committee's sub session) | Works on the Go To Market strategy and keeps its notes in `.handoff/gtm/`. Nothing is posted or sent outside without the owner's approval. | Go To Market work. |
| Researcher (the Advisory Committee's sub session) | Does research for the team and keeps findings with their sources in `.handoff/research/`. Any session may send it a task. Research only. | Facts, options and comparisons. |
| The Council (the Advisory Committee's sub session) | Two members on the two most capable models each answer a question, then talk it out to one recommendation both agree on. Advice only. | The owner's hard question, or a block or risk that holds a feature back, from any session. |
| AI Sales Manager (top-level session) | Started at setup. Runs sales and leads six sub sessions, Lead Gen Specialist, Lead Manager, Lead Nurturer, Account Manager, Community Manager and Ads Manager, which it starts under itself. Drafts only: nothing is sent or posted without the owner's OK, and lead data stays in Claudia's database. | Sales work. |
| Business Analyst | Analyses requirements, acceptance points and business rules; asks the owner its own questions one at a time and sends each answer back verbatim. Never answers or decides, never asks for another session. | Requirements analysis. |
| Designer | Proposes, briefs and reviews UI by the `designer` agent's method. Never builds. | Every design step. |
| Lead Developer | Hands each build piece to the developer of its platform and checks it. Starts and leads the developers below. | Every build piece. |
| Full Stack, Android, Apple or any other platform's Developer | Each is started only when you build for its platform. Each builds for that platform from a brief by the `executor` agent's method, with one local commit per piece. Never pushes or deploys. | A build piece of its platform. |
| QA Engineer | Runs the product and reports PASS or FAIL with steps to reproduce. Never fixes. | Testing each finished card, once, while the next one is built. |
| DevOps | Read-only analysis, and proposals for every push or deploy. Runs nothing before the owner's 1; at most once a day it asks you about a production push, with the list. | Shipping and server checks. |
| Security | Analysis only, in the background: findings by severity, fixes as proposals queued for development. | Security checks. |

A session exists for a role when there is a session whose id `.handoff/team-sessions.json` names for the role and that `list_sessions` shows non-archived in the project's folder, whatever its title is now; failing that, a non-archived session whose `cwd` is the project's folder (compared ignoring case, slash direction and a trailing slash; a worktree or subfolder does not count) and whose title is the role's title, ignoring case and spaces (for the Tech Lead, a title that ends with "Tech Lead", so "AI Tech Lead" matches; a title that only contains the word does not), found with `list_sessions` and messaged by its session id. A session whose title starts with `[run]` is a role session and never counts as a standing session.
An existing session is used, whoever started it, and a second one is never started. If more than
one session matches a role, they are listed and the owner says which one to use. The command keeps
the title of the session it runs in: run elsewhere it starts only the AI Tech Lead, the AI Advisory Committee, the AI Sales Manager and the AI Project Manager (and AI Team
Optimization, where the project names `TEAM REPO CLONE:`), each at the top level; run in the AI
Tech Lead it starts the sub sessions you name (all six with no argument). Only the
Lead Developer and its developers write source.

### Role sessions

The main session briefs each role session, waits for it, and reads the file it leaves in the turn
folder. Follow-ups for the same piece go back to the session that already has the context. Each
role session asks the owner its own questions in its own session, one at a time, never as a batch
and never through another session. Approvals for the main session's steps come to the owner in the
main session.

Independent pieces run at the same time: one writer per worktree, as many worktrees as independent
pieces. Sessions that only read share the project's checkout.

### Without sessions

Without a session tool (the plain CLI), when a session cannot be started, or when the owner says
"here" or "no sessions", the same chain runs with sub-agents, and the main session asks the owner
its questions itself, one at a time. In the terminal CLI `/claudia-team-setup:start-team` says so and
does nothing.

## Skills

Every skill says near its top what the project's CLAUDE.md must name for it to work (branches,
environments, commands, where records live). Nothing in a skill weakens the chain: each push,
merge, tag, deploy, send or delete is proposed and waits for the owner's 1. The one exception: what a session made itself
(a work copy, a test database, temporary files, a background server) goes without asking when the conditions of
"Remove what you made" (`team-workflow` skill) hold, as does a downloaded installer that item lets go (PS91); everything
else waits as before (PS80).

Only `team-workflow` is listed in a session; the others cost nothing until a task needs one. Type
`/claudia-team-setup:<name>` to run one, and the main session reads `skills/<name>/SKILL.md` when a step
names it. Agent descriptions are one line each for the same reason.

| Skill | Use it to |
|---|---|
| `ship` | Take one finished, audited branch live. Runs only when asked. |
| `wrap` | Checkpoint a session: notes, commit, pull request to the integration branch. |
| `hotfix` | Get one production fix live ahead of the regular release. Runs only when asked. |
| `release-train` | Run the scheduled release, with rollback tiers. Runs only when asked. |
| `deploy` | Deploy merged code by hand, or check, pause and resume an automatic deploy. Runs only when asked. |
| `release-notes` | Write version notes and a plain-language "what's new". |
| `announcement` | Announce what shipped, for customers, the team or stakeholders. |
| `ship-log` | Record what shipped in the project's own trackers, from a high-water mark. |
| `test-gate` | Plan and run only the tests a diff needs, and give a GO or NO-GO. |
| `feature-tests` | Add the right tests for a finished feature, by risk tier. |
| `testing-rules` | Where tests run, what is expensive, what never runs on production. |
| `dev-feature-test` | Run a feature's tests on the local test environment in a fix loop. |
| `e2e-qa` | QA merged changes with end-to-end specs, from a high-water mark. |
| `test-accounts` | Create and delete throwaway accounts on a test environment. |
| `app-audit` | Crawl every route as several roles; build the access grid and the cost per route. |
| `scan-errors` | Cluster an error log over a time window into a triaged report. |
| `scan-tickets` | Investigate support tickets against notes, code and data. |
| `reply-tickets` | Draft a grounded reply to a ticket; sending needs the owner's 1. |
| `triage-log` | Keep the append-only ledger of triage outcomes. |
| `scrum-master` | Turn notes and ideas into cards and epics; run standup, review, retro. |
| `start-epic` | Build an epic's cards through the team chain, independent cards at the same time. |
| `super-<role>` | One merged checklist per role (`super-tech-lead`, `super-architect`, `super-designer`, `super-developer`, `super-qa`, `super-auditor`, `super-security`, `super-devops`), condensed from other authors' skills (named in each file), conflicts settled. `super-project-manager`, `super-business-analyst`, `super-optimization`, `super-advisor`, `super-legal`, `super-gtm`, `super-researcher` and `super-community-manager` are the team's own how-to skills for those session roles, not merges. |
| `optimize-image` | Shrink images: dry run, check by eye, apply on the owner's OK. |
| `repeated-judgment` | Make one judgement over many items cheaply and verify every hit. |
| `multi-model-supervisor` | Supervise a session that runs on several models through a gateway. |

### Skills the agents borrow

Each agent may also borrow a named skill from a companion plugin for one narrow question, through
`skill-sub`. Which agent may borrow which skill, the companion plugins and where to get them, and
the rule that the team's rules always win, are in
[ROSTER.md](plugins/claudia-team-setup/skills/team-workflow/ROSTER.md). Companion plugins are optional
and are their authors' own work; none ships with this plugin and none of their content is copied
here.

This repository's marketplace lists each companion with a link to its original repository, so an
install or update fetches the author's latest version from there (playwright is the exception: it is fetched through Anthropic's listing, not straight from its author's repository):

```bash
claude plugin install humanizer@claudia-team-setup --scope local
```

```bash
claude plugin update humanizer@claudia-team-setup --scope local
```

Companions are on by default (owner): setup installs each one and leaves it enabled for the
project, so its skills are listed in every session. Agents read a
turned-off companion's files from the plugin cache when a task needs one. Turn one on with `claude plugin enable <name>@<marketplace> --scope local` (`disable`
turns it off). `/claudia-team-setup:companions` installs or updates the ones you choose. The companions are
`ui-ux-pro-max`, `humanizer`, `ponytail`, `modern-web-guidance` and `playwright`. The plugins merged into the `super-<role>` skills are no longer
companions (owner, 2026-12-07); setup uninstalls the copies it had installed (P95).
Ponytail is on in every session of the project by default (owner): setup also installs it at project
scope and sets `PONYTAIL_DEFAULT_MODE` to `full` in the project's `.claude/settings.json`, so new
sessions, worktree sessions and fresh clones start with it.
The links are not pinned to a version, so an update brings whatever the author has published.

## Project setup files

The plugin works with none of these. Each is a fill-in template under
`skills/team-workflow/templates/` that a project copies into its own repository.

| Template | Copy to | Read by |
|---|---|---|
| `routing-digest.md` | `.claude/routing-digest.md` | The tech lead, in place of the whole CLAUDE.md |
| `audit-digest.md` | `.claude/audit-digest.md` | The auditor, for the project's standing rules |
| `preflight-frontend.md` | `.claude/preflight-frontend.md` | The executor, before a frontend piece |
| `preflight-backend.md` | `.claude/preflight-backend.md` | The executor, before a backend piece |
| `operating-rules.md` | `.claude/operating-rules.md` | The rules and notes hooks |

## Shared memory

`team.py records index | find <words>` keeps a small index of the record files in `.handoff/`
(path, kind, title and keywords, never their content), so a session opens only the files it needs;
sessions also keep a short checkpoint in `.handoff/checkpoints/` (`team-workflow`, "Checkpoints").
`team.py conversations build` writes one chat file per session and day under `.handoff/conversations/`,
and sessions read the hand-kept `SUMMARY.md` there first instead of past transcripts.
`team.py memory` keeps one append-only file per project (`.handoff/memory/agent-memory.jsonl`) with
owner answers, facts, open items, pointers and learned notes. Its digest goes into every brief.
Text that looks like a secret is refused.

## How the team learns

Day-to-day notes stay in each project. A rule worth sharing travels like this:

1. An agent or the main session proposes it in generic words (`team.py learn propose`).
2. The tool refuses it if it holds a secret, an email, an IP or web address, a local path, the
   project's own name, or any word in the project's `.handoff/private-words.txt`. No rule leaves a
   project before that list exists.
3. The owner answers 1 or 0.
4. `team.py learn apply` checks the text again, adds one line to
   [LEARNED.md](plugins/claudia-team-setup/skills/team-workflow/LEARNED.md) and raises the plugin version.
5. The change is committed on a branch that the owner merges. Every project picks it up on its
   next plugin update, and the main session passes the rules into each agent's brief.

Only that one line leaves the project. Evidence, turn folders, memory and the proposal log stay in
the project's git-ignored `.handoff/`.

## Keeping projects out of this repository

This repository is public and shared across projects. Nothing about a single project, its owner,
its users, its hosts or its secrets belongs here, in a file or in a commit message.

Maintainers: install the push guard in your clone, and list your projects' private words in a file
that never leaves your machine.

```bash
cp tools/pre-push .git/hooks/pre-push
```

Then write one word or phrase per line into `.git/private-words.txt`. The guard refuses any push
whose commits (files or messages) contain one of them.

## Code graph (automatic)

The AI Tech Lead's setup sets up graphify (PyPI package `graphifyy`) with no question, running it
as `python -m graphify` when it is not on PATH: it installs graphify's project skill, its CLAUDE.md section and three hooks, builds a
code-only graph offline and git-ignores `graphify-out/`. Every role then asks the graph before
grepping or reading whole files. The graph stays local and is never committed or served.

## Gateway to outside models (optional)

`skills/team-workflow/scripts/gateway.py` connects the team to outside models through an
OpenAI-compatible endpoint. It is off until a project's CLAUDE.md names the base URL, the name of
the key variable and the commands. Then every session, agent and sub-agent (except the Business
Analyst) hands the text parts of its work to the outside models, checks each answer, redoes what
fails and puts the parts together. Everything identifying is masked first: the project's private
words, emails, secret-shaped text and the terms the `anonymizer` agent lists become placeholders
like `⟦a7f3-1⟧`, and the script puts the real values back into the answer. The map stays on
the machine and is deleted after 7 days of not being used. The script refuses, before sending anything, a non-local host the project didn't
allow, a brief that still holds a private word, an email or a secret after masking, and a missing
key, and it never prints or stores the key. `pick --job <type>`, `review <id> pass|wrong|partly|unusable|unused` and
`scores` keep a per-job score of every model from the sessions' own verdicts, so each job goes to
the model with the best pass rate at the fewest tokens, with an occasional try of another model.

## Requirements

Claude Code, git, and Python 3.9 or newer for `team.py`.
