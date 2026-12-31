# Team workflow part: the chain, steps 1, 2 and 4 to 12

## The chain

1. **Turn folder.** `python <this skill's folder>/scripts/team.py turn new <short-slug> [<piece>]` creates
   `.handoff/<stamp>-<slug>/` in the project and prints its path (P197). `<piece>` is the id the task board names the piece
   by: the record is named for it, so the board check sees it (P197). Every record of the task goes
   there. `.handoff/` is local and git-ignored.
2. **Triage.** If this session is the Tech Lead (its own id, from `get_session` with `self`, is the
   `tech-lead` entry of `.handoff/team-sessions.json`, or else its title ends with "Tech Lead";
   `/claudia-team-setup:start-team` starts it as "AI Tech Lead"), triage here yourself by
   `sessions/tech-lead-session.md`, and plan and audit here the same way (steps 5 and 10). Otherwise,
   if there is a Tech Lead session for this project (a session whose id `.handoff/team-sessions.json` names for the role and that `list_sessions` shows non-archived in the project's folder, whatever its title is now; failing that, a non-archived session whose `cwd` is the project's folder (compared ignoring case, slash direction and a trailing slash; a worktree or subfolder does not count) and whose title ends with "Tech Lead", ignoring case and spaces, found with `list_sessions` and messaged by its session id), send it the owner's
   request verbatim, the turn folder and `team.py memory digest --words <task words>` with
   SendMessage, and wait for its decision block. A session whose title starts with `[run]` is a role session and never counts as a standing session. Otherwise run the `tech-lead` agent with the
   same three things, in a role session where the host can start one (see Sessions). Save the block under `## Brief` of the record ("One record file per change", below; P197) and show it unchanged. Skip triage only for
   a one-line answer or a pure question.
   Then run `activator` START (a sub-agent, see "Loadout") with the decision block, and start
   only the missing sub sessions the pieces need ("Standing sessions", on demand).
3. Questions: see `questions.md`.
4. **Design.** Any UI change (in the Designer sub session when the project has one, see Sessions): `designer` PROPOSE, its questions to the owner, the proposal, the
   owner's 1, then `designer` BRIEF. Nothing is built before the 1.
   A new requirement: use plan mode and ask all the questions before the design starts, one at a time, all in one
   sitting (owner, 2026-12-24, PS53). How (PS53): the session that takes the requirement in (the Business Analyst where there
   is one) lists every open point first and asks them in its own session, each next one as soon as the last is
   answered; the Designer then raises only what the drawing itself brings up. Every session still asks only its own
   questions, and no owner question passes between sessions (step 3, PS53).
   Where the requirement will need a plan (step 5), the architect's first pass (its questions) runs before the design
   starts too, and its questions are asked the way step 5 says; the design starts once they are answered; a detail the
   drawing or the plan itself raises may still come later (PS53).
   The Designer session shows a layout or look change it can preview on the running page, and writes the proposal after the yes (`sessions/designer-session.md`, P157).
   When the designer finalizes a build brief for an approved design, the main session forwards that brief straight to the developer (the Lead Developer sub session, or an `executor` run) as the next build piece, with no proceed question and no second ask (owner, 2026-12-22, PS23); the owner's approval of the design is the 1, never assumed (P282); a piece that also needs a plan waits for the plan.
5. **Plan.** Any API, data model, auth or job piece: `architect` (the Tech Lead session when the
   project has one, see Sessions). Its questions go to the owner, for a new
   requirement before the design starts (step 4, PS53); its plan is the executor's brief.
6. **Build.** One piece per `executor` run, independent pieces at the same time ("Safe parallel work", PS74), with the model the decision block names. Every brief carries the `TESTS:` and
   `SCREENS:` lines ("Check, QA, audit", item 19, card 842). Every brief sent to the
   Lead Developer carries a `VERIFY WITH:` line (owner, 2026-12-13, P188). One local
   commit per piece. A BLOCKED piece waits for its answer, or for a small choice's go-ahead (step 3, P190); it is never built on an assumption.
   Once a piece is committed, restart the project's local app at once so the owner sees the change,
   without waiting for QA or asking (owner, 2026-12-03); git and production still wait for the owner.
   Every builder commits through the guarded commands below, never plain `git commit` (owner, 2026-12-09, P126);
   `commit-team` uses the previous commit's author. Never write git config.
   Add a compile and full-suite check before any hand-off to QA (owner, 2026-12-24, PS53). How (PS53, PS54): after the
   commit the builder runs the check command ("Check, QA, audit", item 1) on a clean copy of that exact commit (`heavy.py check --commit <id> <command>` makes it, PS53), with no
   hand-made backup copies for red checks (through the project's test queue where it has one), through
   `team.py records run`, which saves the output and writes the record's VERIFY line with the commit id (card 912). Before a whole test started with
   `heavy.py run` on the named commit it does a practice push (1 to 3 minutes more): a missing COMMIT line or another push stop shows then, not after the test (card 945). A join's record names its merges first ("Check, QA, audit", item 22, card 1013). A red is not handed to QA (PS53).
   One exception (card 1013): QA may test a single app card before its full check. `records handoff` decides which card that is, and then says
   `warning: ... full check owed on the release join` where it would stop: the record is no `record-REL-` one, has no `release` or `join` in its
   file name and no `RUN WITHDRAWN` line; its
   newest commit is in the project's own repository and changes nothing under `plugins/`; and of the commits between the live version
   (`origin/main`) and that one, at least one, none is a merge and each opens a `COMMIT:` line under the record's own `## Result`; and the newest
   commit holds every other one those lines name. In any doubt it stops. The brief's own checks are still run and shown. Joins, releases and team-tool cards keep the full check first. The full check
   still runs once, on the release join, before anything goes live: only the run before QA falls away, never the one before a push.
   The builder reports the commit id before its long tests (owner, 2026-12-25, PS88): right after the commit it writes
   the `COMMIT:` line under the record's `## Result` and, where the piece has a security check and it has a message tool,
   sends the id in one line to whoever briefed it (PS88). An `executor` run has no such tool, so a session that runs one
   in the background watches the record for the new `COMMIT:` line (a background `until` loop that greps for it) (PS88).
   Where the piece has a security check, the session starts it on that commit then, without waiting for the builder to
   finish; a later fix commit is reported and checked again, and QA still waits for the check command's clean run (PS88), the exception above aside (card 1013).
   Before a piece is handed on, the builder runs `team.py records handoff <record>` (owner, 2026-12-25, PS88): it
   names each missing proof line (COMMIT, VERIFY, RED WITHOUT FIX, the full-check line, the owner's words, SCREENS) and exits non-zero until none is missing (PS88, card 912).
   A VERIFY line counts only as `team.py records run` or `records full-line` wrote it, from the newest run of that command, passed on the newest commit; a typed one stops, in a
   record already open too (`agents/executor.md`, step 7; card 912). A CLEAN-UP gap (M0763) is a `warning:` that stops nothing (card 912).
   It also checks the brief's commands and the owner answers' ids (`agents/executor.md`, step 7; card 866).
   It also refuses a COMMIT line that does
   not start with a commit, and a record where no VERIFY line names the newest COMMIT line's commit, so the newest COMMIT
   line stays last (PS88). The one other COMMIT form that passes is `COMMIT: not applicable: <why>`, for a piece with no
   commit (PS88); `--qa` still wants its full check (card 912). Its ok is about what the lines say: it runs no check, and QA still reads the check command's own run
   (PS88).
7. **Check it yourself.** After a piece that changes a screen, look at it in a real browser at the
   project's breakpoints, check the console, and save `browser-pass.md` in the turn folder, with no screenshots report line
   ("Check, QA, audit", item 18, PS54).
8. **QA.** A hand-off with no saved check-command run on its commit is not ready for QA (step 6, PS53, PS54), unless it is step 6's single app card (card 1013).
   QA runs the same `records handoff` first, with `--qa` for a piece with no commit, and returns BLOCKED if it refuses (cards 842, 912).
   A temporary tool is held to the lean bar (this step's 1 positive and 2 negative tests, no extra hardening)
   unless the owner says full, or real users run it or it saves their data ("Check, QA, audit", item 11, PS53, PS54). A DEVIATION that differs from an owner answer or changes what users see goes to the owner
   before QA (owner, 2026-12-08). A builder's open points reach the owner before QA closes (owner, 2026-12-14, P190): the
   builder's session asks each one (a question, an UNCLEAR, a NOT DONE) in its own session and marks it in the
   `## Result` section under `OPEN LIMITS:` as put to the owner; QA runs its cases meanwhile and gives no PASS before that (P190, P197). They are
   marked `settled` (`put to the owner` or `asked the owner` count too) there once put to the owner, while the full check runs, not after it; the hand-off stops while
   one is not marked, before any PASS too (cards 842, 912). QA checks
   every screen width and mode the brief names (owner, 2026-12-14, P190), all six size-and-theme views only when the layout
   changed ("Check, QA, audit", item 17, PS54). QA, audit and security run while the
   next piece is built (owner, 2026-12-14, P190). They are the finished piece's, and it is done only when QA and
   the audit pass it (P190). `qa` (the QA Engineer sub session when the project has one), once per card, when its last
   piece is committed and the check is clean ("Check, QA, audit", item 20, card 842), with the request, the answers, the design brief or plan and the results. It writes
   the `## QA` section of the record (P197), and for every screen change `browser-pass.md` (owner); it commits none of them (PS22). The screenshots report line is
   dropped ("Check, QA, audit", item 18, PS54). QA tests very lean, only what was built: 1 positive and 2 negative tests per piece (owner, 2026-12-07), the ones the brief's `TESTS:` line lists, plus the checks the brief names; the lean bar never applies to code real users run or that saves their data ("Check,
   QA, audit", item 11, PS54). Until live there is no abuse case or security probe beyond item 8 (the "Lean until live" section); the negative ones come from the likelihood-and-harm ranking ("Check, QA, audit", item 19). Its record says what it covered
   and what it could not. BUGS go back to the tech lead as fix tasks; what the re-test covers is "Check, QA, audit", item 4 (card 842); a fix is not reported done
   until the `## QA` section (P197) has `RE-TEST <fix commit>: PASS` (owner; saving the record without it only warns, card 917, and the push check stops the fix), or, for a fix commit whose re-test really failed (`RE-TEST <id>: FAIL`) and which a later fix commit of the same record replaced, a `SUPERSEDED <id>: <why>` line with that later commit's own `RE-TEST <later id>: PASS`; an UNCLEAR is asked of the owner by the QA session
   itself (or by the session that ran the `qa` agent).
9. **Deviation sweep.** Every DEVIATION that touches an owner answer goes to the owner before the audit.
10. **Audit.** The audit request names the record files, not a commit, and the auditor reads the working files (PS22; when records are saved: Step 12). Then `auditor` (the Tech Lead session when the project
   has one, see Sessions), with the request, the decision block, the answers, the briefs, the results and the QA records.
   Have the auditor give one complete fix list per piece, with no new categories in later rounds unless something is
   broken (owner, 2026-12-24, PS53). How (PS53, PS54): the audit starts only after QA passed that same commit, the card's final one, before it joins a release; a later round checks
   that list and adds no new category unless something is broken (the build, a test, the behaviour or the owner's
   words); notes alone do not fail. Treat paperwork format as a note, not a failure (owner, 2026-12-24, PS53). FAIL
   items go back to the tech lead. The auditor fails only real product problems, and a paperwork slip is fixed on
   the spot (owner, 2026-12-14, P190): no FAIL for it, it is listed under `PAPERWORK` (P190). W items go to the
   owner as one list of 1/0 proposals. One audit per task: the
   auditor checks the task was completed as assigned (each brief's DONE WHEN, VERIFY WITH and DO NOT, the owner's
   words, the records, and that the stated commits and files exist). It re-runs, where no saved run on that commit exists ("Check, QA, audit", item 15, PS54), only the VERIFY commands the briefs
   name, never QA's tests, probes or browser passes; a coverage gap goes back to QA as "QA missed X". No separate
   same-hands audit beside it and no second independent auditor run on the same task. The auditor does the
   requirement check (does the output match what the brief assigned) itself, and nothing of an audit goes to the
   outside models (P133, owner, 2026-12-09; `agents/auditor.md` says the same) (PS36).
    Independent rows waiting for audit get one auditor per row or per group of similar cards (below), run in parallel, and the main session checks the combined output once (PS33, the Project Manager's recommendation).
    QA and the auditor check similar finished cards together (same screen, area or files), so one setup serves them; each
    card keeps its own tests and PASS or FAIL. One run takes up to 3 small cards; sign-in, privacy, deletion and database
    cards are checked alone (owner, 2026-12-26, PS94). Each card's verdict goes under `## QA` or `## Audit` of its own record,
    and such a group is one piece for the split rules (PS94).
11. **Ship.** Before a push and after a release, items 2, 3, 9 and 10 of "Check, QA, audit" apply (PS54). `devops` (the DevOps sub session when the project has one) PROPOSE for any push, merge, deploy or server change. The owner approves each. After each completed audit, the owner is asked whether to push to production, with a list of what will be included in the push (owner, 2026-12-13, P179). There is one push a day (owner, 2026-12-14, P190), so those asks are gathered into at most one a day, with the list (P190; replaces P179's ask after each audit). That is an audit that passed: send `devops` the commit ids; the rules are in `sessions/devops-session.md`, and a DevOps sub-agent returns the proposal for the main session to ask (P179). No release is shown to the owner for a push without a "passed but left out" list (owner, 2026-12-25, PS85): every piece that passed its checks and is not in this release, each with one line why, or "none". QA tells DevOps which features are ready (P171). Only put a card in Ready to Push when it is really ready to be pushed to production (owner, 2026-12-16, R85, P229: "I want you to make sure that we only put card in Ready to Push only and only if they are really ready to be pushed to production."). A row is Ready only when the whole row is built, QA passed, audited, its commits in git and no part open; a part-pass names its open part and the row stays in QA or Build; no row is Ready before its audit; DevOps lists only rows whose records show this (P229). No task goes to Ready to Push if it is not really ready to push, for example it has an existing dependency (owner, 2026-12-24, PS56). A dependency is anything still open: another row's commit or merge, a rebase, a pending OK or answer, an owner step, a failing dry run; the push word it waits for is not one (PS56). Claudia shows a card that would be in Ready to push in QA instead, pushed or not (the board file is not changed), when the current part of its Stage (before ` Was: `) holds it (`held`, `on hold`, `waiting` or `owner's call`) or names unfinished work (`Waiting for:`, `Open:`, `Left:`, `building`, `not started`, `not yet started`, `not built`, `not yet built`, `not run`, `not ready`, `pending`, `todo`, `fail`, `fails`, `failed`, `failing`, `failure`, `failures`, `half`, `halves`, `part`, `partly`, `partial`, `partially`, or `S` with a number), or when its Next cell has the word `waiting` anywhere, in a note after `Assigned:` too; in both cells a `waiting` that starts the wait for the owner's push word alone, described next, does not count, and the only other words of the Next cell that keep a card out are the dependency words that follow (P277, row 638; PS57). A card with an open dependency is not in Ready to push (owner, 2026-12-24, PS57). It is read in the current part of the Stage and in the Next cell, by these words (PS57): `depend on`, `depends on`, `depended on`, `depending on`, `dependent on`, `blocked`, `rebase`, `rebases`, `rebasing`, `pending`, a failing dry run (`fail`, `fails`, `failed` or `failing`, then `dry run`), or `dry run` followed within 40 characters, with no `.` or `;` between, by one of those four words, `stop`, `stops` or `stopped` (PS57). Write a new push wait as the push hold `Hold: owner (push word for <commit>; type it in <session>)` in the Stage ("Task board"), which keeps a ready card ready; the `waiting for` form that follows is how the page reads older cards (PS59). That wait is ready, not held or open, only when it is written as follows, with one space between the words: `waiting for` or `waiting only for`, with or without a `:` right after it; then optionally `the`; then optionally `owner` or `owner's`; then either `push` or `push word`, optionally followed by `: team repo`, or, in round brackets, `(push` or `(push word`, then optionally ` typed in a session` or ` typed in ` and a name of one to four words, each made of letters only (A to Z) and starting with a capital letter, then optionally `; team repo`, then `)`; then optionally `, then hub restart`; then optionally one `.`; and after that, white space aside, the text read ends or `Assigned:` follows (P277, row 638). The text read is the whole Next cell, or the current part of the Stage without the hub's own `card moved to …` marker when that is the Stage's last `;` part; the words are read in any case, but a name's capital letters and `Assigned:` only as written here (P277, row 638). A wait with anything else in it, or with anything but white space between it and the end of the text read or `Assigned:` (a second wait, `; QA still open`, `, after the QA fix`, a sentence about other work, a `…`), counts as any other `waiting`: the card is not in Ready to push (P277, row 638). An audit pass or `done local` named only in the history after ` Was: ` does not put a card in Ready to push; the other words of its Stage decide the column (P277, row 638). A card still in Ready to push leaves it by itself (Claudia shows it in Live / Done; the board file is not changed) when, and only when, all of this holds: the current part of its Stage has at least one whole word of 7 to 40 hex characters; git answers that every such word is in `origin/main`, as last fetched, of the project or the team repo clone; and the Stage does not end in `…` (as a cell cut for length does) without a ` Was: ` (P277, row 638). ` Was: ` and the Stage words above are read in any case (P277, row 638). An id of fewer than 7 characters, an 8-digit date, or one joined to a letter, digit or underscore, is not read (P277, PS61). A card that is not in Live / Done stays in Ready to push only on the proof of DevOps's passing dry run, described below; without it, and where its Stage is cut for length without a ` Was: `, it shows in QA (PS61).
    Ready to push means pushable now (PS45). The hub computes that column from DevOps's passing dry run; no session writes or drags a card into it (PS61). DevOps runs the dry run when an audit passes, never waiting for the card to be in Ready to push (PS61). A passing dry run to `main` without `--ship-anyway` writes a receipt in the repo's git folder (PS61). A card shows in Ready to push while its Stage names commit ids, each of them on `origin/main`, proven by a receipt made on the current `origin/main`, or a commit of `.handoff/` or `design/` alone, and at least one is proven by a receipt; otherwise it shows in QA, tagged partial (PS61). A STOP removes the receipt; write `not ready: <the STOP line>` in the card's Stage (PS45), and take that part out after a new passing dry run (PS61).
12. **Close.** "Make this part of our workflow." (owner, 2026-12-25, PS80) Clean-up is a step of closing a piece: once it
    is live, or dropped, remove what was made for it by "Remove what you made" ("Rules every agent and sub-agent
    follows") and bring the record's `CLEAN-UP:` line up to date (PS80).
    After the audit and before the task is called done, run `marshal` once for the task or the batch that closes
    together; it calls out missed rules and never holds the task ("Marshal", below, PS65). Record outcomes (below), mark open items done, collect the tech lead's LEARN
    proposals (learning loop, step 1), and when nothing is running and
    nothing approved is left unbuilt, tell the owner once, in one line. Run `team.py conversations
    build`, add one row to the summary's table and update its "Where things stand" ("Conversation
    summary"). Where the project tracks `.handoff/` in git, make the records commit ("Step 12,
    records commit") and, beside it, the project setup commit ("Setup in git"). Then run `activator`
    CLOSE. Replies to the owner stay short: the result first, no
    repeated background.
