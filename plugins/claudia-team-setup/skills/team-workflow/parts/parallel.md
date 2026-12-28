# Team workflow part: safe parallel work and batching

### Safe parallel work
Every split follows this section; the other files only point here (PS74).
- **Split.** Independent pieces go to one helper (a sub-agent) each, all started at the same time, in the background. Pieces
  go in order only for a real dependency: one needs another's result, or both change the same files.
- **Every open task.** The owner (2026-12-26, card 861): "We still have a lot of resources, make sure you utilize all
  available resource, run as much task as possible in parallel to close as much task as possible. This should be part of
  our standing rules and should always be followed." Plain rule text, not their words: the split is not only inside one
  task. A session starts a helper for every open task of its own that does not wait on another one, all at once, within
  "Files" below (card 861). Reading work (review, test cases, audit prep) does not wait for a queued test run, while a
  verdict still waits for its run and QA still comes before the audit; the jobs "Machine load" calls heavy keep their
  turn in its queue (card 861).
- **Hand-off.** A message or brief that hands work over carries `PIECES: <n>, independent: yes | no` in its body, never on its
  first two lines, and everything that is ready goes together. On `no`, say which piece waits for which.
- **Files.** The brief lists each helper's files. Two pieces that share a file go one after the other. One writer per
  worktree and branch, as many worktrees as independent pieces.
- **Who does what in git.** The session makes each worktree and branch before it starts the helper. The helper makes its one
  commit there. The session joins the finished branches of a card locally (card 880), as each one is done, and gives out numbers that must not
  clash, such as migrations and versions. Only one session joins into a branch, one join at a time, into a clean checkout
  that nobody else is writing in (where the main checkout holds uncommitted records, a separate worktree). The joined
  commit gets its own check, QA and audit ("Check, QA, audit", item 4) (card 850); a card joins a release only after its own pass ("Check, QA, audit", item 22) (card 880). Pushes and release merges stay with DevOps and the owner's 1.
- **Worktrees.** Each has its own install; where packages are linked instead, remove the link itself before the clean-up. A
  worktree may not contain `.handoff/`, so the brief gives the turn folder's absolute path.
- **One work folder per session.** A session reuses one work folder (owner, 2026-12-25, PS90), with its install, for piece
  after piece: before the next one it checks that no job of its own is queued or running there, that nothing is unsaved and
  that the last commit is on a branch, then takes the new branch there (PS90). A `run` or `check` job reads the folder when
  its turn comes, so never switch it while one waits or runs (`check --commit` takes its copy before it waits) (card 850).
  "Nothing is unsaved" is read with `git status --ignored`: a plain `git status` misses ignored files such as `.env` and
  `node_modules`. The install stays; any other ignored file is checked for whether the next piece may run beside it, and
  unsaved work is never discarded: keep it and take another folder (card 850). Pieces that run side by side still get one worktree each (PS74), reused the same way (PS90). The full
  check before QA keeps its own fresh, clean copy, removed when it ends (PS90).
- **Test databases and ports.** The session gives each helper its own, and the helper removes them when it is done. A
  dev-server port in a check is given for that run or picked from the free ports, never fixed; the check itself stays on.
- **Browser.** Each helper starts its own browser process; two helpers never share a window. None of this plugin's agents has
  browser tools in its `tools:` line. A piece that needs them goes to a built-in type that gets every tool of the session,
  `claude` or `general-purpose`, with the role's agent file named in the brief. A scripted browser test needs only Bash, so
  `qa` can run it.
- **Helper models.** A helper with no agent file of its own (`general-purpose`, `Explore`, `claude` or any other built-in
  type) is always started with a named `model`, never left to copy its caller's (owner, 2026-12-25, PS86): one doing a
  role's job takes the model the decision block or the retry ladder names, else the `model` in that role's agent file;
  otherwise `sonnet` for browser checks and log reading (owner, 2026-12-25, PS86), and for other work the model the work needs.
- **Machine load.** Start with 8 helpers; there is no cap. Only heavy jobs wait their turn: a fresh dependency install (such
  as `npm install`), a full check or a plugin selftest, and an Android build (PS83). They wait in one queue shared by every
  session on the machine, and this is permanent (owner, 2026-12-25, PS90): start each, in the background, as `python <this
  plugin's folder>/skills/team-workflow/scripts/heavy.py run <command>` (PS90). A full check or selftest is started with
  `check` in place of `run`, so a saved pass is reused ("Check, QA, audit", item 15, card 845); installs and builds keep
  `run`, which always runs. Jobs start first come, first served, and a job
  that ends or dies gives up its turn (PS90). A test of a few seconds is started with `quick` in place of `run`: it goes
  ahead of the waiting jobs, but never starts beside a job that can still save its pass, so it can
  still wait out a long one (card 905). A `check` that
  repeats one already queued or running is turned away with exit 2: run it again when that one ends (card 905). As many run at once as there is room for, otherwise one after another (owner,
  2026-12-26, M0766), except beside a release's final test ("Check, QA, audit", item 22) (card 880): a job always starts when none runs, unless the team pause is on (PS90, M0759). There is room
  for one more only on Windows, with a spill folder set, when the processor, free memory and drive readings can be read and
  pass (PS90, M0759). Each one more is judged on its own readings, a minute after the newest job started, and at most one
  job beside others goes to the spill drive (M0766). A job that seems stuck (the waiting line names its process) is
  reported to AI Project Manager (PS90). Whoever stops it stops its whole process tree (on Windows `taskkill -PID <pid> -T
  -F`): stopping that one process alone leaves the job running beside the next one (PS90). None starts while the owner has paused the team: the session the owner tells runs
  `heavy.py pause`, and `heavy.py resume` only on the owner's word (PS90). Reading, building, reviewing and single test files
  go on side by side. Before QA, a heavy self-test runs once, on the card's own commit, only where a file it loads or reads changed: the
  script it tests, or a script, skill, agent or session file that one takes in (card 850). It is run before QA takes the piece, never later; cards that travel as one share that run, and no brief can waive it (PS54, PS83, PS94).
  Such runs may go as one run of the full-check script with their step numbers: its last line is `PART <commit>: ALL PASSED of <n>`, never `FULL`, and the record names it `own selftests`, which
  proves only the steps it ran (card 912). Before a push every selftest
  runs on the release commit ("Check, QA, audit", item 2) (card 850). After a red, find the cause, then queue only the part, step or
  test file that failed, until it passes; the whole test then runs once, on the last commit, after every waiting join
  (owner, 2026-12-28, M0889). Whoever started a waiting job that must run again anyway takes it out of the queue, only
  their own; such a re-run of only the failed part is never the proof for QA, the audit or a push (owner, 2026-12-28,
  M0889). One part of the records selftest runs with `env TEAM_SELFTEST_PART=<part>` before its command (M0889). A heavy selftest runs below normal priority
  (a new test's red run is separate). A test that times out is run again alone before it counts, and both results are
  reported (PS83). On Windows with `LOCALAPPDATA` set, `heavy.py` sets each job's TEMP and TMP itself: the machine's normal
  temp folder, or the folder on a second drive named on the one line of `~/.claude/claudia-team-setup/heavy-spill-dir`;
  elsewhere it leaves them as they are (PS90, M0759). Work folders, live repos and
  databases stay where they are (PS90).
- **Evidence.** A helper hands back the commit, the command, the output's path and any screenshots. The session opens them
  before it writes a verdict or says done.
- **What stays.** Never two helpers on the same files. No check is skipped, QA comes before the audit, every owner gate holds,
  and the owner gets one question at a time.

### Batching
Every session, sub session, agent and sub-agent groups similar tasks and decides whether they can be done in one batch,
to be more efficient (owner, 2026-12-15, P217). Before it starts a row or a piece, it looks for others of the same kind:
the same files, the same check, the same area or the same kind of step (a QA run, an audit run, a records commit, a
version bump, a build, a brief to the same session) (P217). It batches them when no piece needs another's result, one
piece failing would not hide another, and each piece still keeps its own tag, owner words, record lines and verdict (P217).
A piece that fails is taken out of the batch and handled on its own (P217). Otherwise it keeps them apart and says in one
line why (P217). Batching and splitting do not clash: split the work into small pieces that run side by side (P207), and
batch the steps they share, such as one QA request per card (the QA session gives each card's round one helper, and each sensitive piece its own, PS74; "Check, QA, audit", item 20, card 842), one audit request and shared records saves
for pieces of the same area (P217).
One group goes to one builder, who splits it into independent pieces and keeps an order only where they share files or
need each other (P212, PS74). Two writers never on the same files (P78) and any audit limit the project sets stay as they are (P217). A brief to an agent or sub-agent carries this paragraph's one-line meaning when it holds more than
one piece (P217).
