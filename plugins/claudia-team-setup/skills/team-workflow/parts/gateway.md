# Team workflow part: outside models

## Gateway (delegated pieces on outside models, where a project sets one up)
`scripts/gateway.py` beside this skill sends a delegated piece to an OpenAI-compatible endpoint
and keeps a ledger in `.handoff/gateway/ledger.jsonl`. A project switches it on by naming, in its
CLAUDE.md, the base URL, the NAME of the environment variable that holds the key (the key itself
never appears in the project, a brief, a record or a reply), and these commands:
- `gateway.py --base-url <url> --key-env <NAME> health`: `ok <n models>`, `down <reason>` or `auth`.
- `gateway.py ... cycle --job <type> --brief <one file per piece> [--terms <file>] [--model <name>]`:
  the delegation command: each piece runs executor and judges, all at once, into one combined file (P96).
- `gateway.py ... launch --brief <file> --out <file> [--job <type>] [--terms <file>] [--model <name>]`:
  masks, sends, restores, and prints a task id; the ledger row keeps the job type.
- `gateway.py ... review <id> pass|wrong|partly|unusable|unused [--note <text>]`, `scores [--job <type>] [--last n]` and
  `pick --job <type>`: record your verdict on an answer, show pass rate and median tokens per job
  and model (with `--last n`, over each job and model's last n reviews only), and print the model
  to use for a job (see "Delegation first"). They send nothing.
- `gateway.py ... mask --brief <file> --out <file> [--terms <file>]` and
  `gateway.py ... unmask --map <task id | file> --in <file> --out <file>`: check the masking locally;
  they send nothing.
- `gateway.py ... list [--last n]` and `gateway.py ... log <id>`: the ledger, never the key or the
  full brief. `gateway.py selftest` checks the guards without any network.
- `gateway.py ... usage`: jobs today and yesterday, the last job's age and the router state (up, down, or answered with an error); it sends
  nothing. Exit 1 with `UNUSED` means that on any day, 10:00 or later local time, the router is up or answered with an error
  and no gateway job ran today. (owner, 2026-12-23, PS46: "That should not happen you need to always ensure that our optimization rules are
  happening as they should.") Every session runs it at the start of a turn and when it ends a turn with delegable parts
  done by itself. On `UNUSED` it sends the delegable parts through `cycle` now, or logs a one-line reason.
- Options before or after the command: `--timeout <s>` (default 120); `launch --max-brief-kb n`
  (default 200).
Guards refuse before anything is sent (exit 2): a host that is not local unless the project's
CLAUDE.md names it (`--allow-host`); a key variable that is unset, empty or holds whitespace or
control characters; a `.handoff/private-words.txt` that is missing or lists no word, or a brief
holding one of its words or an email address; an empty, non-UTF-8 or oversized brief; an `--out`
that exists or whose folder does not. Redirects are never followed, no proxy is used, and the key
is scrubbed from error text and from the answer. Odd replies fail cleanly (exit 1, class worker).
The guard's limits: it can't see a word split, spaced out or disguised (look-alike letters,
invisible characters); it misses unusual email forms ("name at domain", full-width @); and
`--allow-host` is a convention, not enforced. The brief writer stays responsible for what is sent.
Masking, always on for `launch` (there is no way to send unmasked text): every line of
`.handoff/private-words.txt` (case-insensitive, also inside longer words and across line breaks),
every email address (Unicode letters included, e.g. an accented name or domain), every
secret-shaped string (a private-key header; any name holding secret, password, passwd, token or
key followed by `=` or `:` and a value, such as `SECRET_KEY=`, `apikey=`, `api-key:`; a `Bearer`
token; a URL with `user:password@`; the prefixes `sk-`, `ghp_`, `gho_`, `github_pat_`, `xoxb-`,
`xoxp-`, `AIza`, `AKIA`; a long token-like string) and every line of `--terms` is replaced by an
opaque placeholder such as `⟦a7f3-1⟧`: a random tag per task and a number, one per value. The
type is kept only in the map and the ledger counts, so a placeholder holds no word a list could
hold. The guards then run on the MASKED text, skipping placeholders, so a hit refuses with nothing
sent. The `--model` value is checked the same way (private words, emails, secret shapes) and is
never masked: a hit refuses. The map (placeholder -> real value) is kept only in
`.handoff/gateway/maps/<task id>.json`, never sent or printed. The answer gets the real values
back before `--out` is written; only an exact bracketed placeholder is restored, and a bare
look-alike, an unknown placeholder or a lone bracket is left as it is and listed in the ledger's
`unrestored`. Maps are deleted after 7 days of not being used: each `launch` and `unmask` updates
the last-used time of the map it uses, and each `launch` deletes the maps unused for longer (the
ledger records how many, never their contents); `launch --keep-maps-days N` changes the 7.

Setup: `/claudia-team-setup:start-team` (in the Tech Lead) asks once whether to set up the outside
models. On yes it looks for FreeLLMAPI, the default router, on 127.0.0.1:31415 then :3001, guides
the owner to install it and save the key variable themselves, collects the private words, and
writes the project's `# Gateway (outside models)` CLAUDE.md section on the owner's yes. Any other
OpenAI-compatible endpoint works by editing that section, such as OpenRouter's free models;
`gateway.py` itself names no router.

### Delegation first (only in a project whose CLAUDE.md has a gateway section)
- Maximum delegation (owner): every main session, sub session, agent and sub-agent sends every
  text-drafting part to the outside models first, and only what stays here is done here.
  - One command: `gateway.py cycle --job <job> --brief <one file per piece>` (or `--text "<brief>"`); each
    piece runs executor and judges (below; `gateway.py ask` is the single call inside it). It reads the base
    URL and key variable name from the project's CLAUDE.md, picks a model with a good record for the job
    (about one pick in five tries a newer one; skipping one whose last call failed on the model, a no-key reply
    aside), retries on another good one and then on the router (the auto route asked for, else `auto`) (P119),
    writes the brief and answers under `.handoff/gateway/` and prints where the answer, or the combined file, is.
  - The caller checks the combined output once against the requirement and records `gateway.py review <id>
    pass|wrong|partly|unusable|unused --note ...`, so the scores keep improving.
  - An outside model's review, code review or audit answer is a second opinion only; a check by an outside model
    gets a last look from Claude; and the record of verdicts keeps `wrong`, `partly` right and `unusable` apart
    (owner, 2026-12-25, PS87).
    Such an answer passes, fails and replaces no review, QA or audit of the team's own, and a judge's APPROVED is
    such a check: Claude looks before anything rests on it. The verdict says what was found: `pass`; `wrong` (it
    says something false or does the wrong thing); `partly` (partly right, needs fixing); `unusable` (nothing in it
    can be used); `unused` (nobody judged or used it, so it counts for no model, neither way). `wrong`, `partly`
    and `unusable` count as a fail. None of this changes what is sent to outside models (PS87).
  - A brief the judges check carries the owner's recorded answer, the record pattern and the whole changed
    file (owner, 2026-12-09, P135). The answer goes in word for word, the pattern is the one a record line
    must match, and the file goes in whole, not the diff alone (P135).
  - A brief the judges check also asks them whether any tagged clause limits an owner item
    (owner, 2026-12-09, P136).
  - When the judges check a new rule, their brief gives them real sample lines and edge cases
    (owner, 2026-12-11, P144). The sample lines are real ones the project holds, in its records, files or
    history, masked like any
    brief; the edge cases include at least one it should pass and one it should refuse, right at any limit
    the rule states (P144).
  - A free-model verdict with no reason counts as no answer, and it is asked again (owner, 2026-12-11, P145).
    `ask` and `launch` ask the same model once more, with a reminder, before any next try; a judge is asked
    once more, then swapped (P145).
  - Drafts around a run are delegable too: test lists before QA runs, write-ups after,
    summaries, briefs, copy and code drafts. An audit is not sent to them (owner, 2026-12-09, P133).
  - Free models do, Claude validates (owner, 2026-12-26): every Claude session and agent breaks its tasks into
    small pieces and assigns them to the free models, each under the executor-judge model; Claude's primary role is to
    validate their output. In practice each delegable piece goes through `gateway.py cycle` with its judges, build
    drafts included, and Claude checks each answer against the brief before applying it (card 882). A part done on Claude names
    its exception ("Skipping it" below) (card 882).
  - Skipping it is written `GATEWAY: none: <why it stayed here>`, naming what stays here (one list with "Not
    delegable" below): auth, permissions, payments, database, secrets, personal data, reading or
    writing files, running commands or tests, browsers, an owner question, an approval, a push or
    deploy, a legal document's text (PS55), or a re-run only. A skip names which exception applied: one of these, guard code, one
    on the project's own list, an audit verdict (the auditor's), a rule check (the marshal's; only
    summaries of masked records go out, card 882), or the fallback used:
    gateway down or no free provider (Claude cycle), a refused or failed launch, or an answer that failed the check
    twice (card 882). The tool warns only on a missing line (PS22).
  - Rule and brief text is a draft too (owner): it goes to the gateway before it is written, not after.
  - A part done here (drafted, written, made or kept here) names its gateway launch id or why it stayed here on the `GATEWAY:` line; "a slip" is not a reason (owner, 2026-12-01).
  - A part done here by mistake and already committed is recorded honestly as `slip: <what was done
    here and why it was not sent>`, and the audit lists every slip for the owner (owner, 2026-12-01).
- Delegate as much work as possible, as two tasks per job (owner, 2026-12-03, P78):
  - Every delegated job starts with one executor and judge 1, who reviews and gives feedback until judge 1
    is satisfied; judge 2 then checks the output and goes back to the executor as many cycles as needed;
    once judges 1 and 2 agree the cycle ends, and if they can't agree judge 3 is called in (owner,
    2026-12-03). Judge 1 rechecks an answer judge 2 changed; judge 3 cycles with the executor and has the
    final say; a judge with no verdict gives way to the next model (P86). Judges need 3 or more reviewed
    answers (owner, 2026-12-03, P85). They are the best-scoring ledger models other than the doer's, padded
    with `auto:smart`, `auto:fast` and `auto`, which may route to the doer's model; `--checker-model a,b`
    names the first judges; a failed executor launch, a refused launch, or the `--max-cycles` cap, stops it
    with no answer (P86).
  - Judges are picked by their judging record, from a wider pool of models (owner, 2026-12-07). The final
    check, `gateway.py review <id> pass|wrong|partly|unusable|unused`, records every judge that approved that answer `pass`, `wrong` (any kind of fail) or `unused`; a
    failed judge call or a reply with no verdict counts against the judge. Models with 3 or more reviewed
    verdicts and a good record judge first, counted under the model that answered; then the general scores.
    A model with a poor judging record is not picked. A judge with no verdict is asked once more before it
    gives way to the next model (P99).
  - The judges are tuned (owner, 2026-12-08). A judge call is asked of the named model only, with no retry
    on `auto` (a timeout still gets its one longer try on that model, P77); a judge whose call fails, or
    whose name the guard on `--model` refuses, gives way to the next judge at once, and with no judge left
    the cycle stops; a failed judge call counts against its model for 24 hours only (P106).
  - A rate-limited named model sits out until its reset instead of collecting failures (owner, 2026-12-08).
    The reset is the one the 429 names (`Retry-After` in seconds, or `retryAtMs` in its body). While the last call by
    that name got that answer, the gateway's own picks skip the model until the reset, and that call never
    counts against it; a 429 that names no reset counts as before. A model with no key leaves the judge pool
    while its last call by that name got that answer: briefly when it answered in the day before (owner,
    2026-12-09, P132), which is 1 hour (P132), else for 24 hours at most (P108). A model you name yourself is still called (P108).
  - A free model that fails 3 times in a row rests for an hour while the others keep working (owner, 2026-12-27).
    The gateway's own picks and judges skip it, a 502 or 503 included; a success resets the count; a launch that
    reached no model (guard, gateway down, sign-in refused) or a 429 naming its reset does not count; with no other
    model answering in that hour none is skipped; a model you name yourself is still called (card 904).
  - `gateway.py cycle --job <job> --text "<requirements>"` runs that loop for at most 3 doer rounds
    (owner, 2026-12-09, P131); when 3 is not enough, run it again with a higher `--max-cycles n` (owner,
    2026-12-09, P131); `0` means no cap (P131). It prints a progress line after every step (P86).
  - While FreeLLM works, do nothing on that job: keep listening to its updates, and step in only when
    keep-alives from the judge or executor keep going missing (owner, 2026-12-03). Each open launch
    prints `keep-alive: <name> working (<s> s)` every 30 s (`--keepalive`); run the cycle in the
    background and watch its output with the Monitor tool, waking only when it has not grown for 90 s
    or the run ends (P88).
  - Before work goes out, break the task into smaller tasks, so as many FreeLLM executors as possible
    work on them at the same time, each with its judges (owner, 2026-12-07). Make the smaller tasks
    independent, one brief file each, and run `gateway.py cycle --job <job> --brief a.md b.md c.md` (P96).
    Use as many models and sub-agents as needed to move fast (owner, 2026-12-03). Every brief is masked
    before it leaves.
  - Each task is broken down into smaller pieces and assigned to as many sub-agents, executors and judges as
    possible (owner, 2026-12-15, P207). Independent pieces run at once; two writers never share files (P78), QA
    and the audit still apply (P207), and free memory does not hold sub-agents back (P225).
    For the most efficiency, activate as many sub-agents as possible while using the free models as much as
    possible (owner, 2026-12-21).
  - The main session makes one final check on the combined output of the smaller tasks (owner,
    2026-12-07). The command writes that file; record `gateway.py review <id> pass|wrong|partly|unusable|unused` for each id it
    prints. A piece marked NOT APPROVED is split smaller or redone; only a result the judges settled on
    and that check passed is used (P96).
- Thinking here, labor outside (owner, 2026-12-01): the aim is to use the free models as much as
  possible and spend fewer Claude tokens.
  - Claude does the heavy thinking: understanding the request, deciding, splitting the work, writing
    each gateway brief (the prompt sent to a free model), the one check of the combined output (owner, 2026-12-07), and every owner question.
  - The free models do the labor: every draft, rewrite, list, summary and transform.
  - Small pieces: a part too big for one good answer is split first (one function, one section,
    one list per brief). A part whose answer fails for size or quality is split smaller and sent
    once more before it is done here; a refused, rate-limited or unreachable gateway is not retried.
  - Only with a free provider: this holds where the gateway reaches free models (FreeLLMAPI,
    OpenRouter's free models or another free tool). With none, the Claude cycle does the labor
    instead, see "Claude cycle (FreeLLM down or no allowance)" (PS42).
When the project's CLAUDE.md names the gateway's base URL, key variable and commands, this rule
applies to every main session, sub session, role session, agent, sub-agent, skill and command of
the team: each of them delegates (card 882), and each checks the combined output once against the requirement (the
brief, the owner's words, the project's rules) before using it. Questions to the owner and their
answers are never sent. Without that section nothing here changes.
- Your main task, in every main and sub session: DELEGATE and REVIEW. Hand each text-producing
  part of your work to the outside models: drafts of code, copy, plans, test lists, reviews,
  summaries, briefs. Then CHECK the combined output once against the request and the project's rules,
  and fix or redo yourself what fails. You stay responsible for the result.
- The loop, per task: split it, `gateway.py ... cycle --job <type> --brief <files>` (without `--model` it
  takes what `pick --job <type>` prints), then your check of the combined output, then ALWAYS
  `review <id> pass|wrong|partly|unusable|unused [--note <why>]`, also on a fail and before you redo it. Job types:
  `code`, `copy`, `plan`, `test-list`, `review`, `summary`, `brief`, `general`; free text
  only when none fits. `pick` takes a model with a good record: 2 or more passes and a rate
  (passed+1)/(reviewed+2) of 0.5 or more, on that job first, then over all jobs, never one with a poor record
  on that job (P119). It ranks by that rate (P77), giving low-review models a fair chance (owner,
  2026-12-03); ties go to the fewer tokens; about one pick in five tries a model with fewer than 3
  reviews on that job, never a poor one; with no good record and no such try it says `auto` (the router
  chooses, and the ledger records who answered). `ask`, `cycle` and `launch` take the pick too when you ask for
  an `auto` route, and send the route you asked for as the last try; judges are asked as named (P119).
- Write each brief self-contained, since the model sees nothing else: the task, the exact input,
  the rules that apply, the output format.
- Everything identifying is masked before it leaves. Run the `anonymizer` agent on the brief (as a
  sub-agent where the session can; otherwise list the terms yourself, one per line): it lists the
  names, ids, addresses, hosts and other identifying strings the fixed lists won't catch. Pass
  that list with `--terms` (split work: one file with every piece's terms (P98)), then `cycle`; the script masks it, the private words, emails and
  secrets, and restores the real values in the answer. Check any `unrestored` placeholder.
- Limits: a term nobody listed is sent as it is, and distinctive wording (a slogan, a rare
  feature) can still hint at the project. The lists and the anonymizer are a net, not a guarantee.
- Not delegable: reading or writing files, running commands or tests, browsers, pushes, deploys,
  approvals, questions to the owner, writing a legal document's text (PS55), and a task whose point is the secret or personal value itself
  (for example "is this password strong").
  The drafts around them (a test list before a run, the write-up after) are still delegable.
- A refused or failed launch, or an answer that fails your check twice: do that part yourself and
  say so in your result. The ledger records each launch; add the one-line `model-selection`
  memory entry as for any piece.
- Continuous improvement: at each task close, AI Team Optimization (or the Tech Lead where the
  registry has no `optimization` entry) runs `gateway.py ... scores`. When a job's best model
  changed, it adds ONE line: `team.py memory add --kind learned --for tech-lead --tags
  model-selection,<job> --evidence .handoff/gateway/ledger.jsonl --text "<job>: <model> now best
  (<pass rate>, median <n> tokens)"`. A job whose pass rate over its last 10 reviews
  (`gateway.py ... scores --last 10`) is below 60% is raised to the owner in one line.
- Record line. Every `## Result`, `## QA` and `## Audit` section (in older folders every result file, QA record and audit record; P197) carries, in its header, one line:
  `GATEWAY: <launch id> <job> pass|fail, ...` for each part sent, or `GATEWAY: none: <why it stayed here>`. A `none:` line names its exception
  ("Skipping it" above) (card 882); the tool (PS22) has no list of allowed reasons, no ledger or lateness rule and no count of slips; only a missing line warns. Size or speed is still not a reason to skip the gateway.
  `team.py records check-commit` stops a records commit only on a leak (a secret shape in the staged diff, a staged name outside
  `.handoff/`, a gateway map, `.private`, `.env` or a local settings file; private words are checked by `team.py git commit-team` and the pushes) and on the three board save stops ("Task board", PS59, PS76).
  Everything else only prints a `warning:` line, and the commit goes through (PS22): a FIX commit with no `RE-TEST <commit>: PASS` in the QA record (card 917; the push
  check still stops the fix itself), a result with no MODEL line (P187), a FILES line and COMMIT that disagree, a MEMORY id not in the
  staged memory, an OWNER quote missing from `## Owner words` (or `answers.md`), setup-change memory entries that do not between them quote each owner line on the
  OWNER ANSWERS line, a record missing a heading or with text above the first (P197), and a RED WITHOUT FIX line in the wrong form.
  A result carries a `RED WITHOUT FIX:` line (owner, 2026-12-12, P152). A bug fix (a FIX line) needs proof its test failed without the fix (owner, 2026-12-12, P149),
  and so does every commit that adds tests, fix or not (owner, 2026-12-13, P178). An added test is an assert, `expect(`, `it(`, `test(`, `describe(` or a test function line
  in a file that is not `.md` (P149), or any line added to a `*.check.*` or `*.test.*` JavaScript or TypeScript file (P183). The proof is one line per such commit of exactly
  `RED WITHOUT FIX: <commit>: "<what the failed run printed>"`, the quote opening with `AssertionError` (or another `<Name>Error` or `<Name>Exception`, with a colon, ` [` or the closing
  quote right after the name), `FAIL`, `--- FAIL`, `not ok`, `Traceback`, `thread '<name>' panicked`, `Test Case '<name>' failed` or `XCTAssert<Name> failed`. The commits are every id on
  every FIX and COMMIT line and every id written anywhere else in the result whose commit is on no remote (unless a `COMMIT:` line under another record's exact `## Result` heading claims it and no FIX or COMMIT line here names it, card 896, or it is one that a commit superseded, said plainly as `<new commit> supersedes <old commit>` in this result or under another record's exact `## Result` heading, by the text whose own `COMMIT:` line claims the new commit, when no FIX or COMMIT line of either names the old one and no branch or commit on those lines is built on it, card 914; a short id two commits share is refused on a FIX, COMMIT or RED WITHOUT FIX line, and elsewhere each of the two is checked, card 906), except a base named only as `on top of <commit>` (P178). A change with no
  test writes `not applicable: <why>` (P152), never for a commit that adds tests (P178); a test of something that already worked may write `RED WITHOUT FIX: <commit>: none: <why>`
  (owner, 2026-12-13, P182), which the auditor judges and which never covers a commit a FIX line names, nor any commit where a FIX line names no commit (P182).
  Here that means QA and the audit (PS53): a badly written proof line is a note, a bug fix with no failing test still
  fails (owner, 2026-12-24, PS53).
- The auditor lists a record with no `GATEWAY:` line, or an answered doer launch id (not a `check` job) with no `review` verdict (card 882), under `PAPERWORK` (PS22). A launch that failed with no answer (for example a 502 or a
  timeout) is recorded as `<launch id> failed <error class>` and needs no review verdict; the
  auditor accepts this form.
- Main sessions draft their briefs, rule wording and owner-facing summaries through the gateway
  (job `brief`, `copy` or `summary`), check and edit the combined output once, and use it only after `review`.
- Every existing gate stays: design approval, the plan's green light, QA, the audit, the owner's 1.
- A piece sent whole to the outside models (route DELEGATE) still goes through the `dispatcher`.

Sessions stay on Claude, and every result is reviewed here before it is used; one that fails
review is redone here. Code for auth, permissions, money or migrations is still written and
checked here: an outside draft of it is never used as it is.

### How to do free models first (card 882)
- Claude writes only the short part of a brief: the task, the rules that apply, the answer format and what done
  means; reuse one short template per job type (card 882).
- The gateway cannot attach files: join the needed files into the brief with a shell command, never by retyping
  them; list the identifying terms once for all pieces (`--terms`) (card 882).
- One function, section or list per piece; independent pieces go in one `cycle` run in the background; read the
  combined answer once, not each round (card 882).
- It costs more than it saves when the instructions are longer than the answer, Claude reads files only to describe
  them, or Claude rewrites the answer; then group tiny jobs of one kind in one run, or use `--text` (card 882).
- 200 KB is the ceiling: later rounds and judge prompts add the previous answer, so leave room (card 882).
- Six points (card 882):
  1. Label each job with its type (`--job`); it and the model options cover the whole run, so one run per type (card 882).
  2. Name a strong writer and judge for the type (`--model`, `--checker-model a,b`) from `scores`; judge calls are
     scored under job `check` (card 882).
  3. Keep pieces small, and give each the whole file or section and one example of a good answer (card 882).
  4. For code and test lists, a run check judges too: the gateway runs nothing, so Claude reads and runs it and puts
     the failing output in the next brief; a clean exit alone does not prove the answer right (card 882).
  5. Put a checklist for the judges in the brief (they get the brief plus the answer); it is not enough alone, and
     two approvals are not proof, so Claude's check stays (card 882).
  6. Against rate limits, send in batches: several smaller `cycle` runs one after another; more providers only on
     the owner's yes, with keys added by the owner (card 882).
- A failed answer: split it smaller and send it once more; if it fails again, Claude does it and says so, as under
  "Skipping it" above (card 882).
- Verdict: `review <id> pass|wrong|partly|unusable|unused` for every doer id the run prints, earlier rounds included,
  also on a fail; `unused` for one nobody judged or used (card 882).
- Measures (card 882): pass rate per job and model (`scores --last 10`; a round a judge sent back counts as a fail
  unless reviewed again); judge approvals Claude then failed (`scores --job check`, column `wrong`); results naming a gateway job against `none:`, and doer answers with no verdict; Claude tokens per
  finished task before and after on similar tasks (the gateway does not measure this); faults QA or the audit finds
  in free-model work, which must not rise (card 882).

### What to send first, and to whom (card 882)
- Send first: summaries, briefs and test lists, which pass Claude's check most often. Code goes only with a test or
  command behind it (card 882).
- Low trust, expect to rewrite: wording (except the strong writer below) and open-ended drafts such as advice and plan
  drafts; free reviews and checks are a second opinion only (card 882).
- Developer and executor drafts carry no sign-in, permissions, payments, database or guard code (card 882).
- A file appended to a brief goes through the mask and the `--terms` list; never append secret files, legal document
  text or details of an unfixed security hole (card 882).
- Capacity short (mostly rate limits, many sessions calling at once): summaries, test lists and code with tests go
  first, small notes and an extra second reader last; batch small write-ups (card 882).
- Writer or judge to name, as of 2026-12-26, from small samples; re-check with `scores --last 10` (card 882):

| Job | Model (card 882) |
|---|---|
| summary | gemini-3.5-flash-lite |
| brief | no name: let the gateway pick |
| test-list | no name: let the gateway pick |
| copy | gemini-3.6-flash |
| code | gemini-flash-lite-latest or gemini-3.6-flash |
| check (judge) | gemini-3.5-flash or openai/gpt-oss-120b |
| review | no name: let the gateway pick |

### Claude cycle (FreeLLM down or no allowance)
- The owner asked, typed in AI Project Manager: "If FreeLLM is unavailable do we still have the executor judge setup using claude?" and "Can we also create multiple executor and judges to replicate how it is done via freellm?" (owner, 2026-12-23). The rest of this section is the answer (PS41).
- Switch: run `gateway.py ... health` once per task, before the split. Only when it fails, answers `down`, or the
  allowance is spent, the work goes through this cycle. While FreeLLM answers, this cycle is never used (PS41).
- Never in the cycle, so it stays with the main Claude: auth, permissions, payments, database changes, secrets, personal
  data and everything on the "Not delegable" list above (PS41).
- Split: the same small briefed pieces as for `gateway.py cycle`, one brief file per piece, independent, masked as today
  (PS41).
- Executors: read-only text sub-agents, one per piece, run at once; each returns its answer as text and the main session
  writes the file. Never the `executor` agent, which commits (PS41). Model: Haiku 5.5 (`claude-haiku-5-5`) (PS41).
- Cap: 8 executors at once, the rest wait for the next batch. The owner added RAM: "I have added RAM we can use more RAM."
  (owner, typed in AI Project Manager, 2026-12-23). 8 is a starting value to raise or lower on what is seen, and it caps
  this cycle's batch only; the rule of no cap on helpers (P225) is unchanged (PS41).
- Judges: 2 per piece after the executor, both Haiku 5.5. Judge A checks the answer against the brief and the rules (DONE
  WHEN, DO NOT); judge B checks it against the real files or the diff. Each returns `VERDICT: pass|fail` and numbered
  problems (PS41).
- Verdict: both pass = approved. A split (one pass, one fail) goes to judge 3, Sonnet 5.6 (`claude-sonnet-5-6`), who has
  the final say, as in the gateway cycle (P86). A failed piece goes back to its executor with the problems, at most 3
  rounds; then the main Claude does the piece and records it (PS41).
- Output: one combined file per cycle with each piece's answer, verdicts and rounds. Its header carries the cost line:
  the model per role and the calls (pieces x (1 executor + 2 judges) x rounds; 4 pieces in 1 round = 12 Haiku calls, 8
  pieces = 24, no Sonnet unless a split). The main Claude checks the combined file once, as for the gateway cycle (PS41).
- Record line: `GATEWAY: none: FreeLLM down, Claude cycle <n> pieces, <j> judges, pass/fail` (PS41).
