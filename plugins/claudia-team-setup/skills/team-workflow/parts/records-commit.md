# Team workflow part: the records commit and git scripts

- **Step 12, records commit.** The main session may save (commit) a task's records after each QA or audit result (owner, 2026-12-26, PS22). A save with no new result is still early (owner, 2026-12-26, PS22), and the close save stays (owner, 2026-12-26, PS22): it follows the checkpoint, the summary and
  `team.py conversations build`. QA and the executors only write their files and make no records commit of their own; the audit reads the working files.
  In records, write a commit id as 7 characters, never the full 40 (owner, 2026-12-26). The save guard reads a bare 40-character id as a secret, so shorten a full check's "all passed" line the same way when you quote it.
  Only where the project tracks `.handoff/` in git (`git ls-files -- .handoff` lists files): stage `.handoff/` alone (`git add -- .handoff`, never `-f`: the
  gateway maps stay git-ignored), run `team.py records check-commit`, and on `staged records ok` make ONE local commit `Team records: <task>`.
  The check stops the commit only on a leak (a staged name outside `.handoff/`, a gateway map, `.private`, `.env` or a local settings file, a secret shape
  in the staged diff; private words are checked by `team.py git commit-team` and the pushes) (PS22). A FIX commit with no `RE-TEST <commit>: PASS` in the record's `## QA` only warns (owner, 2026-12-27, card 917), and the push check still stops the fix itself (P197; a `SUPERSEDED <id>: <why>` line after a `RE-TEST <id>: FAIL` counts only with a later fix
  commit's own `RE-TEST <later id>: PASS`). The save also stops on the four board save stops ("Task board", PS59, M0899): for a board stop, fix the row it names and run again, with no need to ask the owner (PS59); pass its `tasks.md` again, because `records-commit` unstages what it staged itself (PS76). On any other stop commit nothing, unstage (`git restore --staged -- .handoff`) and tell the owner.
  Every other slip (a reason line, a title that leaves a piece out, MODEL, RED WITHOUT FIX, GATEWAY, FILES, a memory id or owner quote, a task-board row, a result with no
  commit id, an unpushed code commit that no result names) only prints a `warning:` line and the commit goes through (PS22). A records commit still carries only its own
  piece's lines, or its title names every piece whose lines it carries (owner, 2026-12-01).
  Scripts first (owner): `team.py git records-commit <files> -m "Team records: <task>"` does the stage, check and commit in one call, committing only the named files (card 886; during a merge, cherry-pick or revert it stops); only when its check finds a secret shape (PS76) it puts `<redacted-fixture>` in
  place of each secret shape in the named `.handoff/` records, and of any settings value or key format on the same line (P124), and prints the count, never the value.
  `team.py git push-team <sha> --repo
  <team repo> --words <private-words file> --project <dir>` pushes the team repo only after the
  owner's push word (fast-forward, private words, secret shapes in every outgoing commit (below), QA and audit ("Check, QA, audit", item 3), ls-remote, plugin update; it also stops a push that carries a Claudia page copy differing from the project's origin/main as fetched at that moment, unless its `sourceCommit` is on that main and every source hash matches that commit: then being behind is only a note (M0885); it stops when origin/main cannot be fetched). `team.py chain
  setup-change --text ... --evidence ...` does the memory entry, the exclude fix and the selftests; `records selftest` runs only when the plugin's
  scripts or hooks changed since its last pass, and always where the project has no git folder (P208).
  The session still decides when each runs and reads its one-line result.
  All other git work runs as scripts too (owner): `team.py git commit-team <files> --repo <repo>
  [--words <file>] -m <msg> [--bump]` (`--words` is needed where `page-dist/` is committed, below; one local commit in any repo, the team repo or the project: given files only, patch bump,
  private words and secret shapes checked. The secret check of both commit checks reads every file as text, one with a
  NUL byte or in UTF-16 too; a file type git has a converter for (`.pdf` and `.docx` with Git for Windows) is read only
  as the converter shows it, not as its own bytes. A lone carriage return ends a line for it; in a picture
  file a long hex run alone passes, as a screenshot's colour profile id is one (card 871). A commit in a project's own repo skips that project's own list,
  `.handoff/private-words.txt`, never in the team repo (owner, 2026-12-09, P121). The team repo is told by its
  marketplace file, so any repo holding one checks the list too). In both commit checks, this rule lets a 40-character commit id pass only when it is a middle part of a web
  link's path, and a token after `?`, `#` or `=` is still stopped (owner, 2026-12-12, P158); a real 40-character
  secret written as such a middle part would pass. It may stop links it does not read: it wants `http` or `https`,
  a plain host without a port or `user@`, plain characters in the path up to the id, at least one more part after
  the id, and no `?`, `#` or `=` earlier in the same unbroken word, so `href="` or `url=` written against a link
  stops it too. The host and path limits are checked on the link that ends just before the id, not on one around
  it, and only one id per unbroken word passes. Anywhere else a full id (exactly 40 lowercase hex)
  passes only when git proves it is a commit of the repo being checked, of the project, or of the `TEAM REPO CLONE:` its
  CLAUDE.md names (owner, 2026-12-26, M0793). No word on the line counts, and an id of a tree, blob or tag, or of a commit
  this machine does not hold, stops (card 871). Only the id is excused: a commit id written as the value of a password or token still stops (card 871). A records
  commit keeps a proven id and puts its placeholder on any other one; `commit-team` and the pushes only stop (card 871).
  Write short ids (7 to 12 characters) in records: they are no secret shape (card 871). Neither commit id rule holds in the built
  page's packed script (below): an id of 40 or more hex characters there stops, inside a link too (card 723). A value written as code is no secret shape (P120):
  one `${...}` of a name or one call that closes a template string (more `&x=` parameters may come first), or a
  dotted call chain closed on its line. Key shapes inside it are still caught. Nothing else typed is told apart
  there: not a value spelled like a name or method in the code, not up to 5 characters in an `&x=` parameter,
  and not text after the closing mark and a space or `.name(`. A plain type name after the colon, only in
  TypeScript files, is no secret shape either (owner, 2026-12-14): one of `string`, `number`, `boolean`, `unknown`
  or `CryptoKey`, with at most one `| null` or `| undefined`, then only `;`, `,`, `}`, `)` or the line end (P201). In the
  Team Hub page's `sync-manifest.json`, and in no other file, a line that is only a `source` or `clean` file hash (64
  lowercase hex) or a `sourceCommit` id (40), with or without its comma, is no secret shape (PS63). A `watched` line there
  (`"<app file>": "<hash>"`) passes too, but a file fingerprint passes only if it matches the real file, only in that
  one list file (owner, 2026-12-27, M0872): the check computes it from that app file at the manifest's `sourceCommit`,
  in the project the commit is made for (`--words`), and with no such proof the line stops.
  The built Team Hub page (`skills/team-hub/page-dist/`) has its own narrow exceptions in `commit-team` (card 723).
  In its `sha256.txt` the fingerprint that opens a line passes only when it is that of the staged file the line names;
  the rest of the line is checked as usual. In its `source.txt` a line that is only one 40-character id passes only
  when it is the staged `page/` tree id. In its packed script (`assets/*.js`, no deeper) a loose word and value match
  for password, passwd, secret or token passes only when its short hash is in the staged
  `skills/team-hub/page-reviewed.txt`, and any other one stops, printing the file and short hash, never the match.
  That needs the project the commit is made for: `--words <project>/.handoff/private-words.txt`; without it no loose
  match passes. API key guesses, the other secret shapes and the real key formats still stop there, and so does any
  value from the secret settings files, on any line of the script: the repo's values as read below, and from the
  project's files the values under secret-like names, web address passwords and unnamed values (card 723). A line
  that only reads a password from the environment is no secret shape, and a typed-in value is still
  stopped (owner, 2026-12-09). Such a line is just the name, the read and its closing comma or semicolon.
  A stopped line of program source passes only when QA and the auditor both marked its fingerprint in the project's committed `.handoff/checked-lines.txt`; a push reads that list only when the project is named to it, by `--words` or the project folder it is given (card 990). Neither commits it: the session that runs the piece saves the list with the records, and only after the audit (card 990).
  In test files and notes, made-up values pass, while real key formats and any value from the project's secret
  settings files still stop (owner, 2026-12-09, P124). Both commit checks do this (P124). "Still" means a line the check
  already stopped: a value on a line with no password-like word and no earlier key shape is not looked for there,
  as before (P124; the built page's packed script differs, above). Here a test file is `*.test.*` or
  `*.spec.*` (JavaScript, TypeScript), `test_*.py`, `*_test.py` or `*_test.go`; notes are the `.md` files in a task
  folder `.handoff/<date>-<time>-.../`, except `answers.md` and `record-*.md` (P197); the settings files are the untracked `.env`, `.env.*`,
  `settings.local.json` and `.private/` files. A value read from them stops in its URL-encoded and base64 forms too, also
  as part of a longer base64 text; not when it is encoded twice or cut over two lines (card 871). Read from them, at 6 or more characters: `name=value` and
  `name: value` lines, quoted strings, a URL's password, and a bare value (the file's only line, or a line with a
  digit and no space); anything else in them is not recognised. A database address, user or name is not read (owner, 2026-12-26, M0760): only an upper-case DB_ or DATABASE_ HOST, USER, USERNAME or NAME setting, with or without a prefix (APP_DB_HOST), alone on its line (a trailing comma or a spaced # comment is fine), with "=" or ": " and a plain value (no space, quote, backtick or @ ; , = #); every other line is read as before (M0760). The check cannot tell
  made-up from real: there, a typed value with no key format that is not one of the values read passes (P124).
  A guard or check that stops you: "Rules every agent and sub-agent follows" (P118).
  Every builder (a Developer session, an `executor`) commits only through the guarded commit command, never
  plain `git commit` (owner, 2026-12-09, P126). That is `team.py git commit-team` or, for a project's notes and
  records, `team.py git records-commit`, and never `git add` by hand; each brief names the exact command (P126).
  `team.py git push-project [sha] [--branch b] [--words
  <file>] [--dry-run]` (only after the owner's push word for that project; it checks QA and audit the same way (PS57), and both push commands
  run the secret check of `commit-team` on each outgoing commit, so a value taken out again by a later commit still stops, and
  "ship anyway" does not skip it (card 871); a merge commit is read only for lines none of its parents has, and the built
  page's exceptions are read from the commit itself and need the same `--words` or the push's project (card 871); a push of a project's own repo skips
  that project's own list too, never in the team repo (owner, 2026-12-09, P122)); `team.py git status
  [--repo]` (one line: branch, ahead/behind, changed); `team.py git sync [--repo]` (fast-forward
  only, never merge, rebase, stash or switch). A session runs git by hand only where no script fits,
  and says why in one line.
  Nothing outside `.handoff/` is ever in this commit; push only on the owner's command. It and the
  project setup commit ("Setup in git") are the only commits a main session makes itself. Where `.handoff/` is not tracked, `team.py` keeps it in
  `.git/info/exclude` and there is no records commit.
