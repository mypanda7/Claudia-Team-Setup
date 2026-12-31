# Team workflow part: checks before live and after

## Check, QA, audit
The owner typed (in AI Project Manager, 2026-12-24): "let's implement all and add it to skill files so that we remember." (owner, 2026-12-24, PS54)

The order is a rule (PS54): the check command, then QA, then the audit, all on one commit. One exception, for items 1, 4 and 20: a single app
card's full check comes later, once on the release join and always before a push (item 2; `parts/chain.md`, step 6, card 1013). The audit starts only
after QA passed that same commit (PS54). Where an older sentence in this skill or in an agent or session file
disagrees with this list, the list wins (PS54).

1. One check command on a clean copy of the exact commit (typecheck, server tests, app checks, build) before QA (owner, 2026-12-24, PS54).
   `heavy.py check --commit <id> <command>` makes that copy, runs the check in it and removes it (PS53). The copy has no
   `node_modules` or ignored files such as `.env`; a project with its own clean check keeps using it (PS53).
   The project names it in its CLAUDE.md; with none, the builder runs compile and the full suite, and a rule-text
   repo with no suite runs its selftests (PS54), a heavy one only where a file it loads or reads changed ("Safe parallel work", PS83). The builder runs it and saves the output where QA, the audit and
   DevOps read it (PS54).
   A check counts as passed only with its exit code, saved before any echo, being 0 and a final "all passed" line of
   its own (a selftest's closing "ok" line is one); no such line, or a crash, is never a pass (card 842). The record logs
   the ready, check start, check end, QA start and verdict times in a `TIMES:` line: the builder writes the first three
   under `## Result`, QA adds the last two in one under `## QA` (card 842).
   Before QA the builder also writes, under `## Result`, one `OWNER POINTS:` line per point of the owner's words and per
   DONE WHEN: where it is done (file:line) and what the owner sees. The auditor still makes its own checklist first; those
   lines are not evidence (owner, 2026-12-26, card 866).
2. The same full check before any push, zero failures; a known failing test is fixed (owner, 2026-12-24, PS54). The hotfix and
   release skills are narrowed by this (PS54). In a rule-text repo it is every selftest, heavy ones included, on the release
   commit (card 850).
3. The push script stops unless QA and audit passed that exact commit, or the owner says ship anyway (owner, 2026-12-24, PS54). `team.py git push-team`
   and `push-project` check it, `--dry-run` included (PS57). They read `.handoff/*/record-*.md`, `qa-*.md` and `audit*.md` of the
   project: the pushed repo's folder, and for the team repo the `--project` or `--records` folder (PS57); only `--project` updates the plugin after the push (QA B1). Saved chats in `.handoff/conversations/` are not read (card 990). Trailing commits that change only
   `.handoff/` or `design/` (in the team repo, `plugin.json` too) are skipped, and the newest commit left is the one judged (PS57). A
   verdict names it on its own line, as `QA: PASS <commit>`, `RE-TEST <commit>: PASS` or `VERDICT: PASS <commit>` (the first id of the
   first sentence), or, with none there, by a heading that names one commit (PS57). A `PASS` with no `QA:` opening the text under a QA
   heading counts for that heading's one commit, and a passing `RE-TEST` line under a `QA: FAIL` does not count (PS57). A record whose
   latest QA or audit verdict for the commit is `FAIL` counts for nothing, a `FAIL` that names no commit included (PS57). A `FAIL` that
   names the commit, on its line or its heading, stops the push whatever other records pass, and the STOP names that record, until a
   later `PASS` of its kind (QA or audit) for the commit in the same record; a `FAIL` that names no commit acts in its own record
   only (PS57). A `QA: FAIL` or `VERDICT: FAIL` line names the ids it opens with, or every id on it when other words open it,
   and its heading's ids; a `RE-TEST` line that failed names every id on its line and heading (card 914). A later
   `QA: FAIL` or `RE-TEST <commit>: FAIL` in QA text, or `VERDICT: FAIL` in audit text, with words before it on its line cancels every
   earlier `PASS` of its kind in that record, whatever commit it names (PS57). On a line read as a verdict, one after that verdict
   counts too and cancels that line's `PASS` as well, as in `QA: PASS <commit>, then QA: FAIL` (PS57). Only double quotes or
   backticks exempt such a mention; single quotes do not (PS57). The owner
   says ship anyway with `--ship-anyway "<the owner's words>"`, which prints the words and skips this check only (PS57).
   The push also stops, listing them, unless every other code commit it ships is named by one record whose latest QA and audit
   verdicts, on that commit or a later one that holds it and is itself in the push, are both `PASS` (PS61). A record names the ids that open a
   `COMMIT:` line of its `## Result` (`COMMIT: <commit>, <commit> and <commit>`; brackets are skipped, and any other word ends the list, so
   write no repo name before the id and give a commit with its title a line of its own), and the commit of a `PASS`; an id on a `FAIL` line names nothing (PS61). A `FAIL` that names such a
   commit, in any record, QA or audit file, stops the push too, and the STOP names the file, until the same file has a later `PASS` of
   its kind on a commit that holds it and is in the push (PS61). A rebased copy is named by its new id, and `--ship-anyway` skips this too (PS61). `records-commit` judges each dry-run receipt
   again and removes one that no longer passes (PS61).
4. QA and audit judge one fixed commit; if the code changes, merge conflicts included, they run again (owner, 2026-12-24, PS54).
    After a fix of QA findings the check command runs again in full, and QA re-tests only what failed and what the fix touched
    (the result's `FILES:` line lists every file the fix touched); a sign-in, consent, deletion, permission or database fix, or any
    doubt, gets every test again (card 842).
5. Privacy, consent, deletion and access faults always fail; fix-round code is checked too (owner, 2026-12-24, PS54).
6. A real fault found outside the task gets a note on the board (owner, 2026-12-24, PS54). QA and the auditor write it on a
   `BOARD NOTES:` line and the session that ran them adds it; it does not change their verdict (PS54).
7. A test fails if account deletion leaves personal data behind (owner, 2026-12-24, PS54). It applies to a project that has accounts
   and personal data (PS54).
8. Anything touching sign-in, permissions, consent or personal data gets a refused-access test (owner, 2026-12-24, PS54).
9. QA does a signed-in quick run on a local test copy of each release before the push (owner, 2026-12-24, PS54).
10. After each release the owner gets a two-minute tap list; a real phone for sign-in, push and mobile layout (owner, 2026-12-24, PS54).
    DevOps writes the list; "push" here is push notifications (PS54).
11. The lean bar never applies to code real users run or that saves their data (owner, 2026-12-24, PS54). There the 1 positive and 2
    negative tests are the least, not the limit (PS54).
12. Out-of-date comments still fail on permission checks and database changes (owner, 2026-12-24, PS54). An out-of-date comment in
    legal text does not fail the work: it is noted for Legal Team and fixed the next time the owner asks for a legal update
    (owner, 2026-12-24, PS54). That note is a `LEGAL:` line (PS54). Elsewhere an out-of-date comment is a note, not a failure (PS54).
13. A badly written proof line is only a note; a bug fix with no failing test still fails (owner, 2026-12-24, PS54).
14. No fix rounds for comments alone (except item 12) (owner, 2026-12-24, PS54).
15. Tests run once per commit and the result is shared (owner, 2026-12-24, PS54). A saved run on the exact commit is read, not run
    again; QA still walks its own cases (PS54). Apart from the combined check below, a saved result is reused only for the same commit, command and environment on a
    clean tree, when it ran and now (card 845). Nobody judges that by eye: run the check as `heavy.py check <command>` ("Safe
    parallel work") at the top of a git work tree checked out at the commit (a `git archive` copy has no commit to prove).
    It prints the saved output of a matching pass, else runs it; a failed or interrupted run is never reused (card 845).
    Except: a `check` that repeats one already queued or running is turned away with exit 2 (card 905).
    A check inside another job saves no pass (M0759). The script does not see a change made and undone during the run by
    something outside the queue, nor changes in ignored folders, databases and services: use `run` where one of these
    matters (M0759).
    Name files in the command by paths from the repo's top, so another copy matches (card 845).
    One full check may cover several finished cards: run it on the combined commit; its record names each card's commit it
    covers, with each step timed, and QA and the auditor accept it as that commit's saved run. QA still tests each card. If
    the combined check fails, check the cards one by one. Only the exact version that passed is released; any change means
    a new check (owner, 2026-12-26, PS94). A combined commit is never a way onto a release before item 22's passes
    (card 880). A covered commit is one the combined commit contains (`git merge-base
    --is-ancestor <card commit> <combined commit>` exits 0); any other is not covered, whatever the record says. Run it
    through `team.py records run` for the combined commit's record; `team.py records full-line <its log> <record>...` then writes
    the line into each card's record (PS94, card 912).
16. No re-audit when a merge changes no code (owner, 2026-12-24, PS54).
17. All six size-and-theme views only when the layout changed (owner, 2026-12-24, PS54). Otherwise check the views the change can affect
    and write the other cells "not run: layout unchanged" (PS54).
18. Drop the screenshots and free-models report lines; skip DevOps' second test build when the commit is unchanged
    (owner, 2026-12-24, PS54). The records check asks for neither line (PS57).
19. Before building, the brief lists three tests per piece (1 positive, 2 negative) and the screens to check, as the record lines
    `TESTS:` and `SCREENS: <list>` or `SCREENS: none: <why>`, written by whoever briefs, never by the builder; where a plan or
    design brief is the brief, whoever sends it adds them, and runs `team.py records handoff --brief <record>` before the build:
    it stops while the owner's words or SCREENS are missing (card 912). The builder runs the three tests before handing over (card 912). The briefer picks the negative ones by likelihood and harm. QA may
    swap a negative test that no longer fits the built change, saying why in one line (card 842). Items 8 and 11 still add tests (card 842).
20. One QA round per card, not per piece: it starts when the card's last piece is committed and the check command is
    clean on a commit that holds them all, and runs on that commit; QA never waits for it in a sleep loop. For the split
    rules that round is one piece (card 842). A card over about 4 pieces is split into smaller cards, each with its own
    round (card 842). Every piece still gets its own three
    tests and its own `QA: PASS | FAIL <commit>` line in its own record, and a missing line blocks the card's PASS. Sign-in, privacy,
    consent, deletion, permission and database pieces are still tested alone (card 842).
21. A one-page tester sheet: `python -B qa_sheet.py <record.md>`, in `skills/team-workflow/scripts`, makes it from the
    record. It links the full rules and never replaces them. It is tried on five low-risk cards before it becomes the
    normal brief (card 842).
22. Release boarding (card 880):
    - A card joins a release only after its own QA and audit pass (owner, 2026-12-26).
    - Cards changing the same function travel as one (owner, 2026-12-26).
    - The list closes at 6 cards or 3 hours; then nothing joins (owner, 2026-12-26).
    - A card that fails at the end is taken out, or fixed if the fault is in the join; either way the whole release is
      then tested again (owner, 2026-12-26). Taking it out means rebuilding the release branch without it, not a revert
      (card 880).
    - While the final test runs, no new heavy job starts, app builds included (owner, 2026-12-26).
    - A join's record names every merge it holds, before the long test (card 1013): each one that
      `git rev-list --merges origin/main..<tip>` lists gets `COMMIT: <id> <subject>` and
      `RED WITHOUT FIX: <id>: none: a merge` under `## Result`, above the tip's own COMMIT line, and any note on a clash
      settled in it is copied along. An older join's record gets no QA or audit any more, so its line does not count.
      The test's own command names the commit id: started through a script without the id, no practice push runs. With
      `join` or `release` in the record's file name, the practice push stops for a merge without passes that only another
      record names; a single card commit there is only shown as not due yet.
    - Every check stays (owner, 2026-12-26): the final version still gets its full run, QA and audit (card 880).
    - Before the release is handed to QA, whoever joins it replays the candidate's own `team.py records handoff`, read-only,
      over each record that names a commit on no remote and is open or holds a commit of this release, and reviews every
      refusal: a right one goes back to the record's author, a wrong one falls under item 23, and no record is edited just to
      pass (M0867). A card that has already passed is not sent back for typed VERIFY lines: that refusal is noted, and only an open one runs its checks again (card 912, M0885). It needs the runs' logs on this machine: `~/.claude/claudia-team-setup/runs` (card 912). It does not find a wrong pass, a pushed record or what the secret guard misses (M0867). From the project
      root, with `T` the candidate's `team.py` and `C` the team repo work copy (`.` when the project names none), checked out
      at the candidate when the release is the team's. A record is open unless its last `QA:` or `VERDICT:` line begins with
      `PASS`; a passed one is still replayed when the release holds its commit (M0867):
      ```
      held=$({ git rev-list HEAD --not --remotes; git -C "$C" rev-list HEAD --not --remotes; })
      for f in .handoff/*/record-*.md; do
        ids=$(grep -owE '[0-9a-f]{7,40}' "$f" | sort -u)
        if grep -E '^(QA|VERDICT):' "$f" | tail -1 | grep -qE '^(QA|VERDICT): *PASS'; then
          echo "$held" | grep -qE "^($(echo $ids | tr ' ' '|'))" || continue
        fi
        for id in $ids; do
          for repo in . "$C"; do
            if git -C "$repo" cat-file -e "$id^{commit}" 2>/dev/null && [ -z "$(git -C "$repo" branch -r --contains "$id^{commit}")" ]; then
              echo "== $f"; python -B "$T" records handoff "$f"; continue 3
            fi
          done
        done
      done
      ```
23. A wrong verdict of a guard or record check, whether it stops good work or passes bad work, is kept as a permanent
    selftest of that check (M0867). QA writes the case, with made-up values and the commit pushed or not pushed as it was
    where it happened; the builder adds it with the fix, and the fix is not done without it (M0867).
24. Two strikes: a safety check that was patched twice and still gets it wrong is not patched again; redesign that part or
    remove it (M0869). A check that blocks something still changes only with the owner's yes (M0869).

## Lean until live
The owner said (typed in AI Team Optimization, 2026-12-22): "There's a lot of overkill security measures for the build, consult fable, let's just implement what is really necessary." Then: "Unecessary security check is costing time and token, we'll have a review of the app security before we launch." Then: "We are running lean and we should operate lean, we can have all the security measure once we are live." (owner, 2026-12-22, PS21)

Until the owner says the project is live:
- No per-piece security work. The main session starts no `security` agent and asks the Security session for no check; the auditor lists no `SECURITY QUEUE:` point and fails nothing for security beyond item 5 of "Check, QA, audit" (PS54); no `SECURITY` row is queued on the board; the architect's plan skips the security walk; QA writes no abuse case or security probe beyond item 8's refused-access test (PS54) (its 1 positive and 2 negative tests stay, the negatives taken from the likelihood-and-harm ranking).
- One pre-launch app security review of the whole app, by the Security session, replaces them. It starts only when the owner asks for it or says the project is going live; its findings are queued as `SECURITY` rows. It is done before real people join, and anything serious is fixed before opening (card 842).
- Stays on always: the private-word and secret scans of commits, push only on the owner's word, refusal of destructive actions, never entering or printing credentials, and a secret found in a diff stops the commit.
Where an older rule below or in an agent or session file says to run a security check or an abuse case, it applies once the project is live.
Once live, only a sensitive change (sign-in, privacy, consent, deletion, permissions or the database) gets a security check, in the background, holding neither verdict nor work; a check the owner asks for still runs (card 842). QA's abuse cases are not a security check (P71).
"Check, QA, audit", items 5, 8 and 11, narrow this section and apply before launch too (PS54): privacy, consent, deletion
and access faults always fail, sign-in, permission, consent and personal-data changes get a refused-access test, and
the lean bar never applies to code real users run or that saves their data.
