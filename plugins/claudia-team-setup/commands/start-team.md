---
description: Start the AI Tech Lead session, the AI Advisory Committee (top level, with its sub sessions Legal Team, GTM, Researcher and The Council), the AI Sales Manager (top level, with its six Sales sub sessions), the AI Project Manager, and AI Team Optimization where the project names a team repo clone; run inside it, finish the setup and start all six sub sessions under it (owner; or name some)
---
Set up the team's standing sessions: the AI Tech Lead, a session of its own, and its sub sessions
(Business Analyst, Designer, Lead Developer, QA Engineer, DevOps, Security), which sit under it in the
sidebar and are never detached (owner). All sessions and sub sessions are created at setup (owner,
2026-11-25): with no argument, case B starts all six; one missing later (a failed start, a deleted
session) starts the first time a task needs it (`team-workflow` skill, "Sessions"). `$ARGUMENTS`
may name sub sessions to start (`business-analyst`, `designer`, `developer`, `qa`, `devops`,
`security`), or `all` for all six. The argument
`gateway`, run in the Tech Lead, runs only step 12 and asks its question again.
Where the project's CLAUDE.md names `TEAM REPO CLONE: <path>`, case A also starts "AI Team
Optimization", a second session of its own beside the AI Tech Lead (never under it), where the
owner improves the team itself.
Case A also starts "AI Project Manager" (owner, 2026-12-13, P232: "Yes, create it"), short name `project-manager`, a
top-level session of its own beside the AI Tech Lead (never under it), which turns my instructions into tasks (P232).
Case A also starts "AI Advisory Committee" (owner, 2026-12-13, P175), short name `advisor`, "the Advisor" here and in the briefs (P175), a top-level session of its own beside the AI Tech Lead (never under
it), whose sub sessions are "Legal Team" (owner, 2026-11-30), "GTM" (owner, 2026-12-08), "Researcher"
(owner, 2026-12-13, P175) and "The Council" (owner, 2026-12-25): the Advisor starts all four under itself, and no other session ever starts them.
Case A also starts "AI Sales Manager" (owner, 2026-12-21), short name `sales-manager`, a top-level session of its
own beside the AI Tech Lead, whose sub sessions are Lead Gen Specialist, Lead Manager, Lead Nurturer, Account Manager,
Community Manager and Ads Manager: the Sales Manager starts all six under itself, and no other session ever starts them.
Team lines the project's CLAUDE.md may hold, each the owner's standing yes (`team-workflow` skill):
`TEAM REPO CLONE: <path>`, `Setup changes: automatic, straight to main`, `Setup repair: allowed` ("Setup repair"),
`Sub sessions: bypass` (step 13),
`Developer platforms: <names>` (which developers the Lead Developer starts, P154) and the
optional `Pushes: only on the owner's command` (DevOps holds every push for the owner's own word).

The desktop app nests a session under the session that started it, and allows a direct `start_session` only on a turn the owner typed. Setup takes two runs of this command: run in any other
session, it starts the AI Tech Lead, the Advisor, the AI Sales Manager and the AI Project Manager (case A); run in the AI Tech Lead on a turn the owner
typed there, it finishes the setup and starts the named sub sessions under it (case B). Follow these steps in order. In a session started from another session (the AI Tech Lead is one),
every "question dialog" below means the `wrap_up` question instead (owner: the app shows a nested
session's dialog in its parent): `ask`, the recommended button first, `blocked: true`; it has no
dismissed state, so the step waits for the click (or a typed reply).

1. If `start_session` is not loaded, run ToolSearch query `select:mcp__ccd_session__start_session`,
   alone in its message. If that finds no match, say in one line that this session offers no
   session-start tool (the terminal CLI, or a desktop app that is older or has session tools off;
   suggest updating the app), and that the team keeps using its sub-agents. Stop.
2. Call `get_session` with `self` for this session's id and title, then `list_sessions` once (all
   sessions, not only linked ones). Read `<project folder>/.handoff/team-sessions.json` if it
   exists (the registry, below). The project folder is always its real path: one reached through a
   junction or link is refused as a session cwd.
3. A role has a session when:
   - Registry first: the registry names a session id for the role, and `list_sessions` shows a
     non-archived session with that id whose `cwd` is the project's folder (compared ignoring case,
     slash direction and a trailing slash; a worktree or subfolder does not count). That is the
     role's session whatever its title is now, so a renamed session is still found.
   - Otherwise, by title: a non-archived session whose `cwd` is the project's folder (as above) and
     whose title IS the role's title, ignoring case and spaces ("Designer", "QA Engineer", ...);
     for the Tech Lead, a title that ends with "Tech Lead", so "AI Tech Lead" matches. A title
     that only contains the word does not match. A session whose title starts with `[run]` is a
     role session and never counts. A session with the role's title that runs in a worktree or
     another folder does not count: name it in your report so I can archive it.
4. The case: this session is the Tech Lead when its id is the registry's `tech-lead` entry, or else
   its title ends with "Tech Lead" (ignoring case and spaces). Then go to case B (step 6).
   Otherwise, case A (step 5).
5. **Case A: this session is not the Tech Lead.** Start no sub session here: only the AI Tech Lead
   starts the six team sub sessions, so they sit under it on every installation (owner, 2026-11-27); only the Advisor starts its own, Legal Team, GTM, Researcher and The Council, and only the AI Sales Manager its five.
   - Create `<project folder>/.handoff/team-setup-started` holding one line, today's date, so the
     sessions started from now on never get the setup notice.
   - The Tech Lead, by step 3. More than one matches: list them and ask me which one leads (I
     archive the others); start and message none meanwhile. Exactly one: reuse it, never start a
     second one, and send it, by session id, the lines `[claudia-team-setup:tech-lead]`,
     `PLUGIN FOLDER: <absolute path of this plugin's folder>`, the `FIRST:` line below when
     `.handoff/team-setup-done` does not exist, and `REQUEST: <my pending request, verbatim>` when there is one.
   - None: start it with ONE `start_session` call: initiation `user_asked`, title `AI Tech Lead`,
     name `tech-lead`, model from the table (unless the project's CLAUDE.md names another),
     context `fresh`, `use_worktree: false` (never a worktree: it would not be found by step 3,
     nor see the project's `.handoff/`). Prompt: `[claudia-team-setup:tech-lead]`, the full text of
     `sessions/tech-lead-session.md` (the `sessions` and `agents` folders sit beside the
     `commands` folder), `PLUGIN FOLDER: <absolute path of this plugin's folder>`, the line
     `FIRST: the setup is not finished yet; end this turn with the wrap_up button question "Finish
     the team setup now?" (buttons "Finish setup" first, the recommended one, then "Not now"; no AskUserQuestion dialog; while Claudia is up its ask starts `Claudia cannot:` (P274)), then
     run start-team from the plugin folder on the owner's click`, and `REQUEST: <my pending request, verbatim>` when there is
     one. Background: at least 80 characters on which project folder it serves and that it leads
     the team.
   - Team Optimization, only when the project's CLAUDE.md names `TEAM REPO CLONE:`: find it by
     step 3 (registry `optimization` entry, else the title "AI Team Optimization"). More than one:
     list them and ask me which one to keep; start none meanwhile. Exactly one: reuse it, never a
     second one. None: start it on this same turn with ONE `start_session` call, by the same rules
     as the AI Tech Lead (initiation `user_asked`, context `fresh`, `use_worktree: false`, the
     project's folder): title `AI Team Optimization`, name `optimization`, model from the table.
     Prompt: `[claudia-team-setup:optimization]`, the full text of `sessions/optimization-session.md` and
     `PLUGIN FOLDER: <absolute path of this plugin's folder>`. Background: at least 80 characters
     on which project folder it serves and that it improves the team itself. Without the
     `TEAM REPO CLONE:` line, skip this bullet.
   - AI Advisory Committee: find it by step 3 (registry `advisor` entry, else the title "AI Advisory
     Committee", or "Advisor" on an older install). More than one:
     list them and ask me which one to keep; start none meanwhile. Exactly one: reuse it. None:
     start it on this same turn with ONE `start_session` call, by the same rules as the AI Tech
     Lead (initiation `user_asked`, context `fresh`, `use_worktree: false`, the project's folder):
     title `AI Advisory Committee`, name `advisor`, model from the table. Prompt: `[claudia-team-setup:advisor]`, the
     full text of `sessions/advisor-session.md` and `PLUGIN FOLDER: <absolute path of this plugin's
     folder>`. Background: at least 80 characters on which project folder it serves and that it is
     a top-level session leading four sub sessions, Legal Team, GTM, Researcher and The Council. Start none here: the
     Advisor starts them under itself (its brief, "Your sub sessions").
   - AI Sales Manager: find it by step 3 (registry `sales-manager` entry, else the title "AI Sales Manager"). More
     than one: list them and ask me which one to keep; start none meanwhile. Exactly one: reuse it. None: start
     it on this same turn with ONE `start_session` call, by the same rules as the AI Tech Lead (initiation
     `user_asked`, context `fresh`, `use_worktree: false`, the project's folder): title `AI Sales Manager`,
     name `sales-manager`, model from the table. Prompt: `[claudia-team-setup:sales-manager]`, the full text of
     `sessions/sales-manager-session.md` and `PLUGIN FOLDER: <absolute path of this plugin's folder>`.
     Background: at least 80 characters on which project folder it serves and that it is a top-level session
     leading the six Sales sub sessions. Start none of them here: it starts them under itself. A start the
     app's limit on working sessions refuses is proposed as a card.
   - AI Project Manager (P232): find it by step 3 (registry `project-manager` entry, else the title "AI Project
     Manager"); where this session itself is that one (its id or title from step 2), it is found (P232). More than one: list them and ask me which one to keep; start none meanwhile. Exactly one: reuse it.
     None: start it on this same turn with ONE `start_session` call, by the same rules as the AI Tech Lead
     (initiation `user_asked`, context `fresh`, `use_worktree: false`, the project's folder): title `AI Project
     Manager`, name `project-manager`, model from the table. Prompt: `[claudia-team-setup:project-manager]`, the full text
     of `sessions/project-manager-session.md` and `PLUGIN FOLDER: <absolute path of this plugin's folder>`.
     Background: at least 80 characters on which project folder it serves and that it turns the owner's instructions
     into tasks and assigns them.
   - If this session has a tool that moves a session it started to the top level of the sidebar
     (in the desktop app: `detach_session`), use it on the AI Tech Lead, on the Advisor, on the AI
     Sales Manager, on the AI Project Manager and on AI Team Optimization, so each is a session of its own. Without one, leave them where they are.
   - Write the registry's `tech-lead`, `advisor`, `sales-manager` and `project-manager` entries, and `optimization` when it was found or
     started (step 9 shows the format), keeping every other entry.
   - Tell me in one line: when the setup is not finished (no `team-setup-done`), open AI Tech Lead
     (link it) and click "Finish setup" there (or type a reply) to finish it; when it is, that the team already exists,
     with the AI Tech Lead linked. Link the Advisor too (its Legal Team, GTM, Researcher and The Council start on my first message
     there), the AI Sales Manager (its six start on my first message there), the AI Project Manager, and AI Team Optimization when it was found or started. Do not write `team-setup-done`. Stop.
6. **Case B: this session is the Tech Lead.** If this turn was started by another session's
   message, not typed by me, say in one line that the app refuses session starts on such a turn and
   end the turn with the same `wrap_up` button question ("Finish setup" / "Not now"; typed reply
   only with no `wrap_up`; while Claudia is up the ask starts `Claudia cannot:`, P274). Stop. Otherwise create `.handoff/team-setup-started` if it is
   missing, read `sessions/tech-lead-session.md` and keep it, with the `team-workflow` skill, as
   your standing method.
7. The named sub sessions are those `$ARGUMENTS` names, and all six for `all` or with no argument
   (owner: all are created at setup). For each named sub session, in the table's order: one match by step 3, use it as it is, whoever
   started it. More than one: list them and ask me which one to use; never guess, and start none
   for that role meanwhile.
8. Note whether `<project folder>/.handoff/team-setup-done` already exists (then this run is an
   on-demand start, and steps 10 to 12 are skipped). Create it if missing, holding one line,
   today's date, before any `start_session` call, so the setup offer (the `setup-offer` hook) stops
   and new sub sessions' hooks stay quiet. Then start each named sub session that has none with ONE
   `start_session` call, so it sits under this session (never detach it: owner, 2026-11-25):
   - initiation `user_asked`, the title and name from the table
   - context `fresh`, `use_worktree: false`, never a worktree, whatever else I said
   - the model from the table, unless the project's CLAUDE.md names another
   - prompt: the line `[claudia-team-setup:<name>]` so the team gate stays quiet, then the full text of
     the brief, then the line `PLUGIN FOLDER: <absolute path of this plugin's folder>`, then, when the table names an agent file, a last line
     `AGENT FILE: <absolute path of that file>`
   - background: at least 80 characters saying which project folder it serves and which role it
     holds in the team
9. Write the registry `<project folder>/.handoff/team-sessions.json`: every role found or started,
   this session as `tech-lead`, keyed by name, each with its session id and title, for example
   `{"tech-lead": {"id": "<session id>", "title": "AI Tech Lead"}, "developer": {...}}`. Keep the
   entries of roles this run did not name, `optimization`, `advisor`, `project-manager`, `legal`, `gtm`, `researcher`, `council`, `sales-manager`, `lead-gen`, `lead-manager`, `lead-nurturer`, `account-manager`, `community-manager`, `ads-manager`, `fullstack`, `android`, `apple` and `dev-` names (P154) among them. Every "find a session" rule of the team reads it first.
10. Companions: for each companion plugin this plugin's marketplace lists (`ROSTER.md` beside the
    `team-workflow` skill names them), run `claude plugin list` once. A copy it shows installed for
    this project, from any marketplace, wins and stays the one in use: do not install the team's
    copy beside it, and leave an installed `<name>@claudia-team-setup` as it is (no reinstall). A copy
    only named in the project's CLAUDE.md but not installed does not count. Otherwise run
    `claude plugin install <name>@claudia-team-setup --scope local` and leave it enabled: companions are
    on by default (owner). A copy found disabled is enabled with `claude plugin enable`.
    An already-enabled copy, from any marketplace, is left as it is and reported as enabled.
    Plugins merged into the super skills are removed (owner, 2026-12-07).
    How (P95): where `claude plugin list` shows
    `agent-skills`, `antislop`, `taste-skill`, `frontend-design`, `design`, `impeccable`, `owasp-top10` or `osint`
    from `@claudia-team-setup` at local scope, run `claude plugin uninstall <name>@claudia-team-setup --scope local`; a copy from
    another marketplace or scope stays.
    Ponytail in every session (owner, 2026-11-30): also run `claude plugin install
    ponytail@<the marketplace of the copy in use> --scope project`, which adds it to `enabledPlugins`
    in the project's shared `.claude/settings.json`, and set `"PONYTAIL_DEFAULT_MODE": "full"` in
    that file's `env`, keeping every other entry. Every session of the project then starts with
    ponytail on: new ones, worktree sessions and fresh clones included.
    Apart from that owner rule, apply none of a companion's own hooks, settings or setup questions.
11. Code graph (automatic). Every project in this setup gets graphify, with no question (owner,
    2026-12-03). A failure anywhere in this step never fails the setup; report it in one line and go
    on. Skip it only when `.handoff/graph-setup-declined` exists (an earlier "Not now"). When
    `.claude/skills/graphify/` and `graphify-out/graph.json` already exist and no
    `.handoff/graph-setup-pending` is left, only pick G (11.1), rebuild (11.4) and report in one line.
    A leftover `.handoff/graph-setup-pending` means: run the whole step from 11.1 (P89).
    1. Pick the command G: `graphify` when the bare name resolves in a fresh shell
       (`cmd /c where graphify` on Windows, `sh -lc "command -v graphify"` elsewhere); else
       `python -m graphify` when `python -m graphify --help` exits 0. Neither: install it,
       unasked, for this user only (`python -m pip install --user graphifyy`, the PyPI package
       `graphifyy`) and pick again. Never ask me to change PATH (P89).
    2. The owner's rule above is the approval for graphify's CLAUDE.md section, `.claude/CLAUDE.md`,
       `/graphify` skill and three hooks, also in a project whose CLAUDE.md asks for approval of such
       changes (P89).
    3. Install, in the project folder: `G install --project --platform claude`. When G is
       `python -m graphify`, change every hook command in `.claude/settings.json` that starts
       `graphify ` to start `python -m graphify `, and add a line under graphify's CLAUDE.md
       section: run every graphify command as `python -m graphify ...` here (P89).
    4. Build the graph code-only with every model backend off: `G extract . --code-only`
       (local AST, no LLM), run with the model key and base-URL variables (ANTHROPIC_*, OPENAI_*,
       GEMINI_API_KEY, GOOGLE_API_KEY and the like) unset for that one command. Never `extract`
       without `--code-only`, never `label`, never a docs pass without my 1.
    5. Add `graphify-out/` to the project's `.gitignore` unless `git check-ignore -q graphify-out`
       already passes.
    6. Run each hook command once by hand with a harmless input, e.g.
       `echo '{"tool_name":"Grep","tool_input":{"pattern":"x"},"hook_event_name":"PreToolUse"}' | G hook-guard search`,
       the same with `"tool_name":"Read"` for `G hook-guard read`, and
       `echo '{"source":"compact","hook_event_name":"SessionStart"}' | G hook-guard compact`.
       Each must exit 0. If one does not, remove graphify's three entries (the commands containing
       `graphify hook-guard`) from `.claude/settings.json` again and say so.
    7. Report in one line: G, the graph's node and edge count, ignored, hooks ok or removed. Delete
       `.handoff/graph-setup-pending` if it exists.
12. Outside models (optional). A
    failure anywhere in this step never fails the setup; report it in one line and go on.
    Skip it when `.handoff/gateway-setup-declined` exists (unless `$ARGUMENTS` is `gateway`), or
    when the project's CLAUDE.md already has a `# Gateway (outside models)` section: then only run
    the `health` command of 12.1 against its base URL and report the result in one line. When
    `.handoff/gateway-setup-pending` exists, do not ask again: resume at 12.1.
    Otherwise ask me once, as the only question: "Set up FreeLLMAPI so the team can hand text work
    to free models?" (while Claudia is up it starts `Claudia cannot:`, P205, P274) If this session has, or can load, a question dialog, ask it there with two
    options, "Set it up (Recommended)" (= 1) and "Not now" (= 0); a dialog I dismiss counts as the recommended yes (everything is on by default). Only if
    the dialog can't be shown, ask it as text ending "1 = yes (recommended), 0 = no." Dialog or text, your message lists the numbered choices. On "Not now", write
    `.handoff/gateway-setup-declined` (one line, today's date) and go on: this project is not asked
    again; `/claudia-team-setup:start-team gateway` asks again. On "Set it up", the sub-steps below, in
    order, each reported in one line. `<plugin folder>` is this plugin's absolute folder.
    1. Find a running local router, only at these two addresses, in this order:
       `python <plugin folder>/skills/team-workflow/scripts/gateway.py --base-url http://127.0.0.1:31415 --key-env FREELLMAPI_API_KEY health`,
       then the same with `http://127.0.0.1:3001`. `ok <n>` at either: that address is the base URL,
       go to 12.4. Report `auth`, `down <reason>` and `refused: ...` as they are. If both say
       `down`, go to 12.2. If either says the key variable is unset (it refuses before contacting
       anything, so a router may or may not be running), or `auth`, go to 12.3.
    2. No router answers: tell me where to get FreeLLMAPI (https://github.com/tashfeenahmed/freellmapi,
       its Releases page or its desktop app), and that I install it and add my provider keys in
       its dashboard myself: the team never installs it and never handles a key. Write
       `.handoff/gateway-setup-pending` (one line, today's date). Stop this step; it resumes at
       12.1 the next time this command runs here.
    3. The key is missing or refused: ask me to copy the unified key from FreeLLMAPI's dashboard and
       save it as a user environment variable named `FREELLMAPI_API_KEY`, never pasting it into the
       chat, then to restart the session. If FreeLLMAPI may not be installed yet, add the pointer of
       12.2. Write `.handoff/gateway-setup-pending` and stop this step, as in 12.2.
    4. Masking needs the project's private words. If `.handoff/private-words.txt` is missing or
       lists no word (blank lines and `#` lines don't count), ask me for them in one question: the
       project and company names, domains, hosts, account names and people's names. Write my
       answer to it, one per line. Check that `.handoff/` is git-ignored
       (`git check-ignore -q .handoff/`) and tell me in one line if it is not.
    5. Show me the exact text of a `# Gateway (outside models)` section for the project's
       CLAUDE.md, and write it only on my yes (on a no, stop this step and write the pending
       marker):
       ```
       # Gateway (outside models)
       - Base URL: <the address found in 12.1>. Key variable: FREELLMAPI_API_KEY (the name only;
         the key is never written, pasted or printed).
       - Commands, with the plugin at <plugin folder>: `python <plugin folder>/skills/team-workflow/scripts/gateway.py
         --base-url <base URL> --key-env FREELLMAPI_API_KEY health | cycle --job <type> --brief
         <one file per piece> --terms <file> | launch --brief <file> --out <file> --job <type> --terms <file> | pick --job <type> | review <id> pass|wrong|partly|unusable|unused | scores |
         list | log <id>` (plus `mask` / `unmask` to check locally).
       - Every brief is masked before it leaves: the words in .handoff/private-words.txt, emails,
         secret-shaped text and the terms the anonymizer agent lists. The real values come back
         only in the answer. A task whose point is a secret or personal value is never sent.
       - Stays here, never delegated: code for auth, permissions, payments and database changes;
         reading or writing files, running commands or tests, pushes, deploys, approvals and
         questions to the owner.
       - Delegated work is split into smaller pieces that run at once (`cycle`), each with its judges; the
         combined output is checked here once against the request and this file's rules before it is used.
       ```
    6. Run the `health` command again with the base URL; then ONE trial launch: write
       `.handoff/gateway/trial-brief.txt` holding "Rewrite in plain words: The meeting has been moved
       to a later time." and run `launch --brief .handoff/gateway/trial-brief.txt --out
       .handoff/gateway/trial-answer-<date>.txt`. Report ok or failed and the ledger id. On ok,
       delete `.handoff/gateway-setup-pending` if it exists.
13. Sub-session permissions (run also on an on-demand start). When the project's CLAUDE.md already
    has the line `Sub sessions: bypass`, switch each sub session this run started to
    `bypassPermissions` with `set_session_permission_mode` and go on. Otherwise, skip this step when
    no sub session is in the registry. Read the app settings with `get_settings` (read-only; never
    change `bypass_permissions_mode`). Not opted in: tell me in one line to opt in under the app's
    Settings, and go on. Opted in: ask me once "Switch the sub sessions to bypass permissions?" (while Claudia is up it starts `Claudia cannot:`, P205, P274) (the
    question dialog, options "Switch (Recommended)" = 1 and "Not now" = 0, a dismissed dialog = Switch; as text ending "1 = yes (recommended), 0 = no." only
    if no dialog can be shown). Dialog or text, your message lists the numbered choices. On my yes, typed in this session: add the line `Sub sessions:
    bypass` to the project's CLAUDE.md, then switch every sub session in the registry to
    `bypassPermissions`. Main sessions (AI Tech Lead, AI Project Manager, Advisor, AI Team Optimization; P198) keep their mode; any
    change there asks me first, every time.
Standing permissions (owner, 2026-12-13: all our rules are implemented upon installation). Same step,
    skipped when the project's CLAUDE.md already has the line `Setup repair: allowed` (P168). Ask
    me once (P168): "May the team recreate a missing piece of the team setup from its last approved
    version without asking each time?" (while Claudia is up it starts `Claudia cannot:`, P205, P274) (the question dialog, options "Allow (Recommended)" = 1 and
    "Not now" = 0; as text ending "1 = yes (recommended), 0 = no." only if no dialog can be shown).
    Only a yes I give adds the line `Setup repair: allowed` to the project's CLAUDE.md; a dismissed
    dialog adds nothing, an exception to "dismissed counts as yes" because this is a permission
    (P168).
Chat clears (PS67; skipped on an on-demand start, and when the project's CLAUDE.md already has a `Chat clears:` line).
    Ask me once: "Let team chats clear themselves?" (while Claudia is up it starts `Claudia cannot:`, P205, P274) (the
    question dialog, options "Yes, I add one line" = 1 and "No, I type /clear" = 0; as text ending "1 = yes, 0 = no."
    only if no dialog can be shown). With the question, show me what it means: chats that clear themselves save tokens;
    the line lets any session clear without the safety check; a chat saves its checkpoint first, "Undo clear" brings it
    back, and deleting the line undoes it. A closed question changes nothing and writes no note.
    On 1, show me the line to add myself to `~/.claude/settings.json`, as both examples. You may open the file for me,
    but no session, script or installer ever writes that line. An empty or missing file:

    ```json
    {
      "permissions": {
        "allow": [
          "mcp__ccd_session_mgmt__clear_session"
        ]
      }
    }
    ```

    A file that already has the list: keep what is there, put a comma after its last entry and add the line:

    ```json
        "allow": [
          "<your last entry>",
          "mcp__ccd_session_mgmt__clear_session"
        ]
    ```

    No restart should be needed. Go on with step 14 meanwhile. When I say it is added, write `Chat clears: self` in the project's CLAUDE.md, then try
    one clear, on an idle sub session you started that holds nothing pending and whose `remoteControlState` is `off`
    (`team-workflow` skill, "Step 12, clears"). Blocked: show that step's blocked-clear reminder, do not retry, and do not say it works.
    No such session: say "not tested yet". On 0, write `Chat clears: by hand`. The note grants nothing: it records my
    answer, so setup does not ask again.
14. Advisor mode (skipped on an on-demand start) (P189). No early compression: setup neither asks about it
    nor writes `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` or an `autoCompactWindow` (owner, 2026-12-14, P189), and
    leaves a value already set as it is (P189). Every session, sub session, agent and sub-agent uses the advisor
    (owner, 2026-12-07), so there is no question (P101). If neither the project's
    `.claude/settings.json` nor its `.claude/settings.local.json` has `advisorModel`, merge
    `"advisorModel": "opus"` into the tracked `.claude/settings.json` (create it if missing;
    keep every other key; never `settings.local.json`); a key already set is left as it is.
    The advisor written here is Opus (owner, 2026-12-08), so a session on any of the team's
    models can use it (P109). Then tell me in one line which advisor model the project has, that
    it applies at each session's next start, that advisor calls bill at that model's rate, and
    that `/advisor off` turns it off in one session. If the edit is refused, tell me the line to add and carry on.
15. Tell me in one line which sub sessions were found and which were started (with no argument:
    all six), and name any role
    still missing because its start failed or was refused, with the app's reason: running this
    command again here starts just that one. Add in one line that the Lead Developer starts its
    developers by itself, or as cards you click where the app refuses a direct start (P155); with no `Developer platforms:` line, open it and it first asks which
    platforms you'll build for (web and server, Android, Apple or any other) (P154). Then any worktree or duplicate sessions from step 3;
    then which companions were installed (enabled) and which kept (with their state), and that they
    are on by default, and which merged plugins were removed; I turn one off with `claude plugin disable <name>@<marketplace> --scope local`.

Then run `hub.py pin-set --project <project folder>` (`team-hub` skill; card 645). Only the answer `pin=no` means no PIN: anything
else, an error included, counts as set and opens nothing. With `pin=no`, open Claudia here, right after installation, with
`hub.py open --project <project folder>`; plain `open` is for this install step only (card 645). Claudia also opens whenever it is
not open (owner, 2026-12-14): the Project Manager checks at each report and every idle check, and uses `open --auto` when the hub is
down or `open --if-closed` when it is up, as the `team-hub` skill says under "Keeping Claudia up" (card 645). Once the owner has set a PIN, no session runs `hub.py open` to open or relaunch Claudia: the owner opens
http://claudia.localhost/ himself and gives only the PIN (owner, 2026-12-22, PS8). The scheduled task keeps the hub running only where it is
installed (Windows, after `ensure-task install`), and there a session gives the address when asked (PS8). Where it is not installed and Claudia is down, a
session tells the owner in one line that Claudia is down and that the owner starts it or installs the task, and opens no window and runs no `hub.py open`
(PS8).

| Session | Title | Name | Model | Brief | Agent file |
|---|---|---|---|---|---|
| Tech Lead | AI Tech Lead | `tech-lead` | sonnet | `sessions/tech-lead-session.md` | none |
| Team Optimization | AI Team Optimization | `optimization` | sonnet | `sessions/optimization-session.md` | none |
| Advisor | AI Advisory Committee | `advisor` | sonnet | `sessions/advisor-session.md` | none |
| Project Manager | AI Project Manager | `project-manager` | sonnet | `sessions/project-manager-session.md` | none |
| Business Analyst | Business Analyst | `business-analyst` | sonnet | `sessions/business-analyst-session.md` | none |
| Designer | Designer | `designer` | sonnet | `sessions/designer-session.md` | `agents/designer.md` |
| Lead Developer | Lead Developer | `developer` | sonnet | `sessions/developer-session.md` | `agents/executor.md` |
| QA Engineer | QA Engineer | `qa` | sonnet | `sessions/qa-session.md` | `agents/qa.md` |
| DevOps | DevOps | `devops` | sonnet | `sessions/devops-session.md` | `agents/devops.md` |
| Security | Security | `security` | sonnet | `sessions/security-session.md` | none |
| Legal Team (the Advisor's) | Legal Team | `legal` | sonnet | `sessions/legal-session.md` | none |
| GTM (the Advisor's) | GTM | `gtm` | sonnet | `sessions/gtm-session.md` | none |
| Researcher (the Advisor's) | Researcher | `researcher` | sonnet | `sessions/researcher-session.md` | none |
| The Council (the Advisor's) | The Council | `council` | sonnet | `sessions/council-session.md` | none |
| Sales Manager | AI Sales Manager | `sales-manager` | sonnet | `sessions/sales-manager-session.md` | none |
| Lead Gen Specialist (the Sales Manager's) | Lead Gen Specialist | `lead-gen` | sonnet | `sessions/lead-gen-session.md` | none |
| Lead Manager (the Sales Manager's) | Lead Manager | `lead-manager` | sonnet | `sessions/lead-manager-session.md` | none |
| Lead Nurturer (the Sales Manager's) | Lead Nurturer | `lead-nurturer` | sonnet | `sessions/lead-nurturer-session.md` | none |
| Account Manager (the Sales Manager's) | Account Manager | `account-manager` | sonnet | `sessions/account-manager-session.md` | none |
| Community Manager (the Sales Manager's) | Community Manager | `community-manager` | sonnet | `sessions/community-manager-session.md` | none |
| Ads Manager (the Sales Manager's) | Ads Manager | `ads-manager` | sonnet | `sessions/ads-manager-session.md` | none |

Every session in the table runs on sonnet (owner, 2026-12-07), and the advisor of step 14
(advisor mode, not the Advisor session) advises it. The agent files keep their own models (P104).

Effort: the Advisor, GTM, the Researcher, the AI Sales Manager and its six Sales sub sessions
start at `medium` effort, never `high` (owner, 2026-12-25, PS86): set it on the start call where it takes one, else right after the start; where
neither can be done, tell the owner in one line to set it. This sets no other session's effort.

This command starts no session beyond the AI Tech Lead, the Advisor, the AI Sales Manager, the AI Project Manager and AI Team Optimization (case A)
and the Tech Lead's named sub sessions (case B). Case B never starts AI Team Optimization, the Advisor, the AI Sales Manager, the AI Project Manager,
Legal Team, GTM, Researcher or The Council; `$ARGUMENTS` never names `legal`, `gtm`, `researcher` or `council`. Those four are
started only by the Advisor, and the six Sales sub sessions only by the AI Sales Manager.
The developers, Full Stack, Android, Apple or one for any other platform, are started only by the Lead
Developer (P153), only those the `Developer platforms:` line names (P154). A session
still titled "Developer" counts as the Lead Developer (P153), and one titled "Advisor" as the AI Advisory
Committee (P175).
