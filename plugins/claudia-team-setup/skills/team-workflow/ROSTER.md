# Skill roster: which outside skills each agent may borrow

The team's agents carry their own rules and one merged skill each ("Roster"). On top of those, an agent may
borrow a named skill, from a companion below or one the project has installed, for ONE narrow question, as a sub-agent. This file says which agent may borrow
which skill, and how those skills rank against the team's rules.

The main session reads this file when it loads the team-workflow skill and puts an agent's roster
line into that agent's brief. An agent asks for a skill by returning a `SUBAGENT REQUESTS` block
(or, for the auditor's specialists, a `SPECIALIST REQUESTS` block); the main session runs it and
hands the answer back. See "Sub-agent requests" in parts/agent-rules.md.

A skill that is not installed is simply not available: the request comes back `SKILL NOT FOUND`
and the agent carries on with its own rules. Nothing here is required for the team to work.

Companions are on by default (owner): setup installs each one and leaves it enabled for the
project, so its skills are listed in every session.
A companion that is off keeps its files in the plugin cache (`~/.claude/plugins/cache/`), and
`skill-sub` and the designer read them from there by path. An already-enabled copy is left as it is. Turn one on or off with
`claude plugin enable <name>@<marketplace> --scope local` or `claude plugin disable ...`.

## Companion plugins

None of these ship with claudia-team-setup, and none of their content is copied here: the merged skills
("Roster") are condensed in our own words and name their sources. Each is its
author's own work under its own licence. The claudia-team-setup marketplace lists each one with a link to
its ORIGINAL repository, so installing or updating a companion fetches the author's latest version
straight from there (playwright is the exception: it is fetched through Anthropic's listing, not straight from its author's repository):

```bash
claude plugin install humanizer@claudia-team-setup --scope local
claude plugin update humanizer@claudia-team-setup --scope local
```

`/claudia-team-setup:companions` installs or updates the ones you choose. The links are not pinned to a
version: an update brings whatever the author has published since, so read a companion's changes
before updating if you depend on its behaviour, and check this roster still names its skills.

| Plugin | Original repository | What the team uses it for |
|---|---|---|
| `ui-ux-pro-max` | github.com/nextlevelbuilder/ui-ux-pro-max-skill | The designer's design-reference search and logo search |
| `humanizer` | github.com/blader/humanizer | Plain, human wording for owner-facing and customer-facing copy |
| `ponytail` | github.com/DietrichGebert/ponytail | A tie-breaker for how much code to write inside an approved piece |
| `modern-web-guidance` | github.com/googlechrome/modern-web-guidance | The designer's modern web platform guidance (owner, 2026-12-09, P127) |
| `playwright` | github.com/microsoft/playwright-mcp (listed in github.com/anthropics/claude-plugins-public) | Browser tools (MCP; opens a visible browser window by default) for QA checks and website crawling; any session may use its tools, it brings no skill; it may need a one-time browser install the first time it is used |

A companion already installed from its author's own marketplace works just as well: the roster goes
by the plugin's name, not by where it was installed from.

Optional tool (not a plugin): graphify (PyPI package `graphifyy`, github.com/Graphify-Labs/graphify)
builds the code graph the setup makes automatically; see `team-workflow`, "Code graph".

## Roster

Each role has one merged skill (owner, 2026-12-07), in this plugin at `skills/super-<role>/SKILL.md`, with the
conflicts between its sources, and with the team's rules, settled in it: `super-tech-lead`,
`super-architect`, `super-designer`, `super-developer` (the `executor`), `super-qa`, `super-auditor`,
`super-security`, `super-devops`. The role reads it itself, once per run (the auditor only when an
item needs settling). Each file names the skills it was condensed from. The plugins merged this way are
removed from the setup (owner, 2026-12-07): agent-skills, antislop, taste-skill, frontend-design, design,
impeccable, owasp-top10 and osint (P95). `super-project-manager`, `super-business-analyst`, `super-optimization`, `super-advisor`, `super-legal`, `super-gtm`, `super-researcher` and `super-community-manager` are the team's own how-to skills for those session roles, not merges. What is not merged stays with its companion:

| Who | What it may use | From |
|---|---|---|
| `designer` | the design-reference search, read-only, within its query limit | ui-ux-pro-max |
| `designer` | the logo search and brief of the `design` skill (its local `scripts/logo/search.py`: logo styles, colours and industries, and `--design-brief`), run read-only as advice and counted in the design-reference query limit; never its AI logo generation (`scripts/logo/generate.py`) or any outside image service | ui-ux-pro-max |
| `designer` | the `search` and `retrieve` commands of its skill, run read-only, within its own query limit of 3 searches; never `legacy-scan` (P127) | modern-web-guidance |
| main session | humanizer (owner-facing and customer-facing copy) | humanizer |

The Project Manager session (`sessions/project-manager-session.md`) has no merged skill and borrows none (P194).
The `marshall` agent (`agents/marshall.md`), which checks whether the team's rules were followed, has none either and borrows none (PS65).

### Auditor specialists

The setup brings no specialist agents since agent-skills was removed (P95). The auditor may ask for one the
project has installed; the main session runs it with the Agent tool, read-only, scoped to the instruction and
the turn's commits.

Which companions are switched on for a task is the `activator`'s job (`team.py loadout`; parts/clears-checkpoints.md,
"Loadout"): it reads this roster to name what a task needs, and switches on only a companion that
must be enabled to work (hooks, MCP tools, agents); a skill that is only read stays off.

## How a borrowed skill is run

- With `skill-sub` (read-only), brief = PARENT / SKILL / INSTRUCTION / SCOPE / QUESTION verbatim.
  The answer is saved as `subagent-S<n>.md` in the turn folder and the same parent is resumed.
- At most 2 per parent run; for the auditor, specialists and skills together. More needs the
  owner's 1.
- Scope is the owner's instruction plus the piece. "Overall project" scope only when the owner's
  own message says so; those findings are listed apart and never change a verdict.
- A sub-agent that cannot answer without assuming returns `UNCLEAR: <one question>`. The parent
  raises it and the owner answers it. It never picks a default.
- A skill's advice applies only when its parent assigns it. Nobody loads a companion plugin's
  whole skill by default; a role's own merged skill is the exception (P93).

## Precedence: the team's rules win

Order, highest first: the owner's words in this session, recorded owner answers, the plugin's
hooks (the gate, the project's operating rules), the project's CLAUDE.md, the project's notes and
decision records, the team's agent files, the project's own skills, then every companion plugin.

A companion skill is a checklist that fills gaps. It never adds a gate, a question, a repo file, a
commit, a push or a config change that the rules above do not already allow. In particular:

- **Workflow.** The team chain (turn folder, decision block, design approval for UI, plan for
  backend, executor, QA, audit) replaces any lifecycle a companion plugin brings. No spec, task,
  constraints, ideas or changelog files written into the repo on a skill's say.
- **Questions.** One at a time, with a recommendation, through the main session or the Business
  Analyst session. Never a batch, never a mandatory cross-model question, never a setup wizard.
- **Design.** Any UI change goes through the designer and the owner's 1 before a build. The
  project's tokens, mandated components and owner-approved copy and layout are never a finding.
- **Frontend and backend.** The project's own stack rules and preflight sheets beat any general
  engineering skill. A pattern from another stack is never imported.
- **Git and shipping.** One commit per piece by the executor; everything else is a `devops`
  proposal the owner approves. A companion plugin's own build, ship, spec or plan command is not
  used as-is; its read-only review commands are fine.
- **Tests.** The `feature-tests` and `test-gate` skills decide the layers and the runs. The run before
  a hand-off to QA aside (`team-workflow` skill, step 6, PS53), no whole suite per piece on a skill's advice.
- **Audit.** The auditor's PASS or FAIL is the only verdict. Another plugin's "gate", "audit" or
  "must not ship" is advice: its findings go to the owner as 1/0 proposals.
- **How much code.** A "write less" plugin is a tie-breaker inside an approved piece. It is never
  a reason to skip a question, a design approval, a required test, a guard, a VERIFY command, a
  notes update or a turn-folder record, and it does not shorten owner-facing replies or the
  mandatory sections of a result, audit or devops report.
- **Copy.** Copy skills apply to copy an agent proposes, before the owner's 1. Words the owner
  wrote or approved are raised to the owner, never cut.
- **Config.** No plugin hook, settings, statusline, MCP server, tool install or CLAUDE.md edit a
  companion plugin suggests is applied without the owner's 1. Install and update companion
  plugins only through `claude plugin`.

A project may narrow or widen this roster in its own CLAUDE.md, which wins over this file.
