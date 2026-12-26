# Team workflow part: step details

## Step details
These add to the numbered steps above.

- **Fast lane.** A request that starts with `quick:` skips triage. QA and the auditor still run.
- **One record file per change.** Every change, big ones too, has one record, `record-<piece>.md` in the turn
  folder, instead of seven files, with sections for the owner's words, the build, QA and the audit, and the
  automatic records check reads it (owner, 2026-12-14, P197). Its headings, each at the start of a line and all
  present from the start (`team.py turn new <slug> <piece>` writes them; more pieces in a turn get their own record, each
  `record-<piece>.md` under the id the task board uses; P197):
  `## Owner words` (the request and the answers, verbatim), `## Brief` (the decision block, the split and what the
  builder may change), `## Result` (the builder's result fields), `## QA` and `## Audit` (P197). Nothing but
  `#` titles stands above the first heading (P197). This replaces `answers.md`, `decision.md`, `brief-<piece>.md`,
  `result-<piece>.md`, `qa-<piece>.md`, `brief-audit-<piece>.md` and `audit.md`, and P190's combined
  `result-<piece>.md` (P197). Wherever a rule names one of those files, read the section that replaces it (P197).
  Turn folders written the old way stay valid and are checked as before (P197).
  Each role writes only its section (P197). A role that cannot write there (the read-only auditor, a role with no
  Write tool) returns its report, and the main session pastes it unchanged and says so in the section (P197).
  A brief sent to a builder is still sent as before; what is filed is the record's `## Brief` (P197). The audit
  brief goes under `## Audit` before it is sent, and the report follows it from its `VERDICT:` line (P197).
  Other records keep their own files: `tasks.md`, `choices-<piece>.md`, `plan-<piece>.md`, design papers,
  `board.md`, `security-*.md` and `devops-*.md` (P197). `browser-pass.md` stays a file of its own for a screen
  change: the records check finds it by its name (P197).
- **Small-change lane.** A change under about 30 lines, with no sign-in, payment or database work, gets one
  commit and one combined record (owner, 2026-12-14, P190). It is still tested and audited (P190). The one commit
  is the code commit; records are committed by the main session, after a QA or audit result or at close (P126, P190, PS22). The record is the one every change writes,
  `record-<piece>.md`, above (P197).
  Design approval, questions and the owner's 1 apply as for any change (P190).
- **Batching.** Setup changes go together, small pixel tweaks go together, and there is one push a day (owner,
  2026-12-14, P190). Changes of the same kind that wait at the same time are built and checked as one piece;
  nothing is held back to wait for more, so P150 holds (P190). Batching changes no permission to push, and
  a push the owner asks for is not held back (P190).
- **Step 2, triage.** The tech lead reads the project's routing digest instead of the whole
  CLAUDE.md when the project has one (see "Project setup files"). Save the decision block before
  any piece starts.
- **Step 2, delegated pieces.** If the block has DELEGATE pieces and the project's CLAUDE.md names
  a gateway to cheaper outside models, run `dispatcher` in DISPATCH mode with the block and save
  its report as `board.md` in the turn folder. Send each FOR TECH-LEAD entry to the tech lead. A
  retry past the first is a 1/0 for the owner. With no gateway, there are no DELEGATE pieces.
- **Step 3, questions.** Send a question marked `AFTER: Q<n>` only once Q<n> is answered, in its
  final wording. To reach the owner on a channel outside the app that the project's CLAUDE.md
  names, the `messenger` agent carries one question at a time; give it the ANSWERED-CHECK line.
- **Step 5, plan.** The architect works in two passes: questions first (to the owner, one at a
  time; for a new requirement this first pass runs before the design, step 4, PS53), then `plan-<piece>.md`, which ends in GREEN LIGHT NEEDED. Nothing is built before the
  owner's 1 on the plan. The executor's brief names the plan's path.
- **Step 6, build.** Pieces marked `PARALLEL: yes` start at the same time, those that write source too, one worktree each
  ("Safe parallel work", PS74); the block's order holds only where one piece needs another. The brief carries OWNER,
  FILES and CHANGE, the `TESTS:` and `SCREENS:` lines ("Check, QA, audit", item 19, card 842), READ FIRST, READ ONLY IF NEEDED, STATE YOU BUILD ON, RULES, VERIFY and COMMIT (for the Lead Developer also `VERIFY WITH:`),
  plus the path of the project's preflight sheet when it has one. Decide a piece's tests with the
  `feature-tests` skill. To prove a branch before its pull request, use `dev-feature-test`.
  A video piece goes to the `video` agent.
- **Step 8, QA.** QA follows the `testing-rules` skill; for QA of changes already merged, `e2e-qa`;
  for test accounts, the project's regular test accounts first (owner, 2026-12-10, P141), and `test-accounts`
  for a new one (P141). Step 8 is piece QA: only the
  feature built in this task and anything the change itself breaks; nothing beyond it is tested or
  reported (owner), except that a real fault seen outside the task gets a board note ("Check, QA, audit", item 6,
  PS54). What the change could affect is ranked by likelihood and harm (owner); whoever briefs does that ranking (card 842); the 1
  positive test covers what was asked and the 2 negative tests come from the top of that ranking ("Check, QA, audit", item 19, card 842). Full QA (the whole product, a regression run, a security sweep) is never
  folded into it: it is a separate task, triaged on its own, that starts with a written
  `test-plan.md` in its turn folder (scope, areas, cases, environments, what cannot be tested)
  before any test runs, reusing `e2e-qa`, `testing-rules` and `app-audit` where they fit. Its
  audit checks the run against that plan.
- **Step 10, audit.** Also pass `board.md` when anything was delegated (say "nothing delegated"
  otherwise), `browser-pass.md` when a screen changed, and after a devops run its
  `devops-<what>.md` and `devops-log.md`. On `PRE-AUDIT CHECK FAILED`, fix the records it names
  and run it again. Until live the audit lists no `SECURITY QUEUE:` line and no security check starts (the "Lean until live" section); once live, add each `SECURITY QUEUE:` line to the task board ("Task board") as a queued
  development task and start a background security check on it without asking the owner (owner,
  2026-12-01), in the Security session or a background agent (P73); neither holds the verdict or
  the work (owner). The check starts only for a sensitive change ("Lean until live", card 842).
- **Step 11, ship.** Use the skill that fits: `ship` (one finished branch), `wrap` (end of
  session), `hotfix`, `release-train`, `deploy` (manual deploy or automatic-deploy control).
  `test-gate` runs before any merge; `release-notes`, `announcement` and `ship-log` after. Each
  push, merge, tag and deploy is its own `devops` proposal; pass the owner's 1 on verbatim with the
  step ids it covers. A devops
  run that changed something is followed by the `auditor`.
- **Step 12, close.** Apply the tech lead's MEMORY lines: `team.py memory done <id>` for DONE,
  `memory add` for KEEP, and for STALE a new entry whose text names the id it replaces.
- **No early compression.** Setup neither asks about it nor writes `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE`
  or an `autoCompactWindow` (owner, 2026-12-14, P189), and leaves a value already set as it is (P189).
- **Step 14, advisor mode.** Advisor mode is set up across the project, and all sessions, sub
  sessions, agents and sub-agents use it (owner, 2026-12-07). The advisor `start-team` writes is
  Opus (owner, 2026-12-08), so a session or sub-agent on any of the team's models can consult it at key
  moments (P109). `start-team`, in its step "Advisor mode" (P189), writes `"advisorModel": "opus"`
  into the tracked `.claude/settings.json` with no question, created or merged, keeping all other
  keys; never `settings.local.json`; a key already set is left as it is, so a project keeps an
  older model until that key is changed. It applies at each session's next start. Advisor calls bill
  at the set model's rate. A session on a model stronger than
  the advisor skips it with a warning, while its sub-agents may still use it (P100, P101).
  At most two advisor checks per piece, and fewer plan updates (owner, 2026-12-14, P190): the task list is
  updated when a piece starts or ends, not at each step inside it (P190).
