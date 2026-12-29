# Team workflow part: setup, memory, learning and setup changes

## Skill files: each session keeps its own
The owner said (typed in AI Team Optimization, 2026-12-22): "I want each session to be able to update their skill file based on my instructions, each session/agent can make recommendations on how they can be more efficient." (owner, 2026-12-22, PS24)

The rest is plain rule text, not their words:
- An owner instruction that should last goes into the session's own skill file (the file for its role under `skills/`) in the same turn. The session edits it in the team repo clone (the folder the project's CLAUDE.md names as TEAM REPO CLONE) and commits only that file with `team.py git commit-team <file> --repo <clone> --words <private-words file> -m "<piece>: <what>" --bump`. Never plain `git commit`, never another session's file, never a push: pushes stay on the owner's push word, typed in a session.
- A session or agent with an idea to be more efficient sends one short recommendation (what, saving, risk) to the Optimization session. It puts it to the owner as a 1/0 proposal in the owner's chat and builds it only on a yes. A session never changes its skill file on its own idea alone.
- The clone folder must be an allowed working directory of the session. A session without it posts its own `NEEDS YOU` (see "Needs you" in step 3) naming the folder, and does not work around it.

The owner then said (via the owner's chat, 2026-12-22): "Each agent should be able to update their own skills." (owner, 2026-12-22, PS27) This extends the rules above from sessions to the plugin's agents (the files under `agents/`, each with its role skill under `skills/`). The rest is plain rule text, not their words:
- Only an agent whose own agent file allows both the edit and a commit (today the executor) applies an owner instruction that should last to its own skill file and, where the instruction changes how it works, its own agent file, the same turn, by the same guarded commit as a session: `commit-team`, its own files only, `--bump`, never plain `git commit`, never a push.
- Every other agent (the read-only ones such as auditor, tech-lead, skill-sub and marshal, and the ones whose agent file forbids writes or commits, such as qa, designer, architect, security and devops) never gets new tools for this. It returns the lasting instruction as a line `SKILL UPDATE: <file> <text>` in its report, and the session that ran it applies it to that file the same turn by the same guarded commit.
- An agent's efficiency idea goes in its report as `RECOMMEND: <what, saving, risk>`. The running session forwards it to the Optimization session, which brings it to the owner as a 1/0 proposal. An agent never changes its files on its own idea.
- This rule changes no agent's tool list or permission.

## Operations skills
Outside the build chain, the plugin has skills for running a product, read by path as said at the
top: `scan-errors` (cluster an error log into a triage report), `scan-tickets` (investigate support
tickets), `reply-tickets` (draft a ticket reply), `triage-log` (the ledger of triage outcomes),
`scrum-master` (notes into cards and epics; standup, review, retro), `start-epic` (build an epic's
cards one by one), `app-audit` (crawl every route as several roles: access grid, request cost),
`optimize-image` (shrink images), `repeated-judgment` (one cheap judgement over many items) and
`multi-model-supervisor` (supervise work on outside models). Each says near its top what the
project's CLAUDE.md must name for it to work. A fix that comes out of a scan or an audit is a new
task for the chain, starting at triage. Anything a skill sends, posts or deletes outside the local
working copy needs the owner's 1.

## Project setup files
The plugin works with none of these. Each makes it cheaper or sharper, and each is a fill-in
template in `templates/` beside this skill that a project copies into its own repository:

| Template | Copy to (or the path the project's CLAUDE.md names) | Read by |
|---|---|---|
| `routing-digest.md` | `.claude/routing-digest.md` | tech lead, in place of the whole CLAUDE.md |
| `audit-digest.md` | `.claude/audit-digest.md` | auditor, for the project's standing rules |
| `preflight-frontend.md` | `.claude/preflight-frontend.md` | executor, before a frontend piece |
| `preflight-backend.md` | `.claude/preflight-backend.md` | executor, before a backend piece |
| `operating-rules.md` | `.claude/operating-rules.md` | the rules and notes hooks, every prompt |

Without `.claude/operating-rules.md` the rules and notes reminders print nothing;
temporary orders and the helper warning still print.

## Shared memory
`team.py memory add | query | digest | done` keeps one append-only file per project at
`.handoff/memory/agent-memory.jsonl`. Kinds: `owner-answer`, `fact`, `open-item`, `pointer`,
`learned`, `setup-change` (see "Setup changes"). Everything except an owner answer needs `--evidence` (a path, a command or a turn id).
Pass the digest into every brief. Text that looks like a secret is refused: never store one.

After each piece, record how the model choice went so the tech lead picks better next time:
`team.py memory add --kind learned --for tech-lead --tags model-selection,<shape> --evidence
<turn>/record-<piece>.md --text "<shape> on <agent@model>: green first try | green after N fixes | FAIL"` (P197).

## Learning loop (how the team gets better across projects)
The team repository improves from what projects learn, and only generic rules ever travel there.

1. **Notice.** Day-to-day notes (`learned` memory entries, audit findings, model outcomes) stay in
   the project. At the close of every turn, ask the tech lead whether any failure or good outcome
   has now been seen at least twice. Those become `LEARN:` proposals.
2. **Propose.** `team.py learn propose --agent <agent | all> --source <who> --evidence <turn>
   --text "<the rule, in generic words>"`. The tool refuses the text if it holds a secret, an email,
   an IP or web address, a local path, the project's own name, or any word in the project's
   `.handoff/private-words.txt`. That file must exist before the first proposal: list the project's
   name, domains, hosts, brand terms and people in it, one per line.
3. **Decide.** Put the rule to the owner as a 1/0 proposal, in its final wording.
   `team.py learn decide <id> 1|0`.
4. **Apply.** `team.py learn apply <id> --repo <clone of the team repository>` checks the text
   again, adds the line to `LEARNED.md` and raises the plugin's patch version, so every project
   receives it on its next `claude plugin update`. Commit those two files on a branch `learn/<id>`
   with a generic message. The owner merges it. Never push it yourself unless the owner says so.
5. **Use.** When you load this skill, read `LEARNED.md` beside it and put the lines for an agent
   (and the `all` lines) into that agent's brief.

Only the rule's one line leaves the project. Its evidence, the turn folder, the memory file and the
proposal log stay in the project's `.handoff/`. Nothing about one project, its owner, its users, its
hosts or its secrets ever goes into the team repository, in a file or in a commit message.

## Code graph (graphify)
Setup gives every project a code graph with no question (owner, 2026-12-03): `graphify-out/graph.json`,
built by the graphify tool (a Python tool, not a plugin). Run it as `graphify`, or as
`python -m graphify` when the bare name is not on PATH (P89). When the graph exists:
- Ask it first, before grepping or reading whole files: `graphify query "<question>"`,
  `graphify path "<A>" "<B>"`, `graphify explain "<X>"` (exit 0 with an answer, 3 when a name is
  ambiguous, 4 when nothing matches). Name files from it; fall back to Grep/Glob when it has no
  answer.
- Rebuild it after a piece that changed code: `graphify update .` or
  `graphify extract . --code-only` (code only, offline, no model backend).
- The graph output is local: never committed, never deployed or served, never sent through the
  gateway unmasked. Code only, always; a docs or semantic pass needs the owner's 1.

## Setup changes (opt-in: straight to the team repo's main)
A setup change is an owner instruction about how the team itself is set up or works: session
names, which sessions start, how sessions talk to each other, rules every session follows. Product
work and project facts (the project's code, copy, design, hosting, data, owner answers about the
product) are never setup changes, and stay in the project.

It applies only when the project's CLAUDE.md has the line `Setup changes: automatic, straight to
main` and names the team repository clone with `TEAM REPO CLONE: <path>`. Every other project uses
the learning loop above, with the owner's 1/0 for each rule.

**Watched in one place** (owner, 2026-12-13, P170): AI Team Optimization monitors all changes in the workflow,
and everybody else tells it, so it can put each one in git. Where the project has that session, any other
session that changes the workflow, or hears the owner change it, sends it `WORKFLOW CHANGE:` with what changed
and the owner's words quoted exactly; elsewhere the main session does the watching (P170). A push still waits
for the owner's word (P170).

The owner: "All optimization will go to the skill file and will be regularly updated." (owner, 2026-12-22, PS13)
Optimization for a role (its rules, lessons and best practices) goes into that role's `skills/super-<role>/SKILL.md`
through the setup-change route (QA, audit, the owner's push word) and, between updates, into the living file
`.handoff/checkpoints/<role>-lessons.md`; each role skill is kept up to date that way.

Flow, per change:
1. **Record.** The Tech Lead (or AI Team Optimization, with `--source optimization`) records it: `team.py memory add --kind setup-change --source tech-lead
   --evidence <turn> --text "<owner's words> -> <the generic rule>"`.
   A `setup-change` text with nothing in double quotes is refused (card 902): quote the words or the answer inside it.
   Whichever session hears an owner's rule records it, without asking them again (owner, 2026-12-08).
   Then the session that recorded it sends every standing session in `.handoff/team-sessions.json`
   (except itself) a short notice with `SendMessage`: first line `[claudia-team-setup:<name>]`, second
   line `RULE: <the rule in one line>`, so running sessions follow it before the plugin update
   reaches them; a `RULE:` notice is not a task, but it starts the target's turn, so the check-and-clear runs
   before it like before a task (owner): idle targets are cleared first ("Step 12, clears"), then get the
   notice; `CLEAR: skipped` only with what is actually pending there, never "notice only" or "not known". A `RULE:` notice is never
   triaged and never a piece; the receiver follows the rule from then on and replies nothing.
   A change that replaces an owner rule updates every place that states the old rule: the plugin's
   briefs, agents, hooks and skill, plus the project's memory note and its `MEMORY.md` index line (owner).
2. **Build.** The Lead Developer builds it in the clone named by `TEAM REPO CLONE:`, in generic words
   only, as ONE commit on `main` that also raises the plugin's patch version. Independent changes are built at the same
   time, each in its own worktree of the clone, and joined on `main` ("Safe parallel work", PS74); one that ships in a release joins it only after step 3
   ("Check, QA, audit", item 22) (card 880). The build brief
   carries the line `MEMORY: M####` naming the step-1 setup-change record (more than one allowed,
   comma separated). In the rule text, the mark `(owner, <date>)` goes only on what the owner said
   or answered, and a detail the builder or an audit added (a format, a fallback, a check) carries
   no owner mark (owner, 2026-12-01); such a detail names its own source, such as `(audit-P67 T1)` (P69).
3. **QA, then audit.** The audit includes the privacy check: `git show <commit>` (diff and message)
   holds none of the words in the project's `.handoff/private-words.txt` (which must exist) and none
   of what `team.py learn propose` refuses in added lines: a secret, an email, an IP address, a
   local path, the project's name or its web addresses.
4. **Push.** DevOps runs `team.py git push-team <sha> --repo <clone> --words <private-words file> --project <project>` (the
   exact commit, never the moving tip), with no per-change 1 (the CLAUDE.md line is the owner's
   standing approval). Setup changes waiting at the same time go in one push, at most one a day (P190). Fast-forward only, never a force-push; check with `git ls-remote` after. Then
   it tells the owner in one line, with the commit link. When the project's CLAUDE.md has the line
   `Pushes: only on the owner's command`, this standing push is off: DevOps holds every push (any repo) until the owner's own push word, typed to DevOps or quoted verbatim by a main session (a
   quoted word is final: DevOps pushes on it and never asks the owner again). A push
   word the owner types in AI Team Optimization covers the team repository only, never the project.
5. **Rollback.** A bad change is undone with `git revert` on `main`, through the same flow.
A failed QA, audit or privacy check, or a pull that is not a fast-forward, stops the push and goes
to the owner.

**Setup in git.** Every setup customization goes to git. Generic ones (sessions, sub sessions,
agents, sub-agents, skills, commands, hooks, scripts, rules) are defined in the team repo, never
only on one machine. Project ones (CLAUDE.md lines, `.claude/settings.json`, `.htaccess`,
`.handoff/` records minus secrets) get a local commit in the project at every task close, beside the
records commit, holding only the files the task changed (staged by path). Secrets never.

## Setup repair
Applies only where the project's CLAUDE.md has the line `Setup repair: allowed` (the owner's
standing yes). A session that finds a piece of the team setup missing (a standing session the
registry names, a registry entry, a checkpoint, the `.handoff/team-setup-done` marker, the gateway
or team lines in the project's CLAUDE.md, the team plugin
install) recreates it from its last owner-approved version (git history, the `start-team` steps,
the records) and tells the owner in one line what it recreated. Never product code, copy or data;
never a key or secret, and never the contents of `.handoff/private-words.txt` (ask the owner); no
software or plugin the owner has not approved before. A session is still started only as
"Sessions" says (P155). Without the line: tell the owner what is missing and ask.

## What stays in the project
Brand and design rules, the stack, hosting and deploy steps, standing owner decisions and the
project's own agents live in the project's CLAUDE.md and folders. Where the project's rules and
this file disagree, the project wins.
