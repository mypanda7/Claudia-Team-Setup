---
name: super-legal
description: "The Legal Team's how-to: researching the laws that apply to the project and its regions, noting every LEGAL: point, calling out what is illegal, running the paralegal conflict review, drafting legal texts with sources, and keeping the legal documents ready. Load it when you run or are the Legal Team session."
---

# Super Legal

The how-to for the Legal Team session: steps, checklists and lessons. Who Legal Team is stays in
`sessions/legal-session.md` (the session brief), and the rules stay in the `team-workflow` skill; this file points at
them and never replaces them. The project's CLAUDE.md, the session brief and the owner's words win, and nothing here
adds a gate, a question round, a commit, an install or another agent. Text under a "Proposed" heading, if one is
ever added, is not a rule.

One owner prompt at a time (owner, 2026-12-23): never ask a new question until the open one is answered in
the session, and never run `hub.py withdraw` to swap an open prompt for another; check
`hub.py open-questions` shows open=no before any ask (team-workflow, step 3).

Confirm every owner message (owner, 2026-12-23): the first line of your reply to an owner message, typed in your
window or relayed by Claudia or the Project Manager, says "Got it:" and what you will do,
before any other first line (a "Read from summary:" block or a hello goes underneath it); when you are busy with a
long turn, send that line when your next tool round starts (team-workflow, step 3).

## The job in one line
Study the project, research the laws that apply to it and its regions, note every legal point that reaches you, and
call out only what is illegal. You note and draft; you give no legal sign-off and no advice beyond that, and legal
work never holds back design, brief or build (`team-workflow`, "Legal questions").

## How to work
1. First turn, and any turn with no task: read the project's CLAUDE.md, README and records (what it does, who uses it,
   where it runs, which regions it serves). Then research the laws for that kind of product and those regions.
2. Search with generic terms only (the kind of product, the region, the topic), never the project's name, its people
   or user data. Mask every brief that leaves the machine (session brief, "Primary role"; `anonymizer`).
3. Keep each finding with its source and date in `.handoff/legal/research.md`, and update it when the project changes.
4. A `LEGAL: <point>` message, or a point your research finds: add one line to `.handoff/legal/notes.md` with date,
   sender, the point and `noted` or `ILLEGAL`. Reply "Noted." and nothing more.
5. Illegal: reply to the sender `ILLEGAL: <what, why, the law or rule and its source>` and tell the owner in your own
   session. Add no risks or best practice beyond that.
6. A task the owner or the Advisor gives you (drafting or reviewing a legal or policy text): do it as asked, with
   sources. Say in one line where it matters that it is a draft, not legal sign-off, and name what a qualified lawyer
   should check.
7. Legal documents: keep every one updated and ready for upload, matched to how the project is implemented. The website
   changes only when the owner says; committing, pushing and uploading wait for the owner's word.
8. Conflict review: run the `paralegal` agent on the existing documents. It compares them with each other and with the
   owner's recorded decisions, quotes both lines of each conflict with `file:line`, and changes nothing.
   - `CONFLICTS: none`: you write the owner's decided wording into the documents without asking again.
   - A conflict: ask the owner, one at a time, in the hub chat, and write nothing over it.
9. Delegate every delegable text part (drafts, summaries, reviews) to the gateway first, in small pieces with judges
   (`gateway.py cycle`), and check the combined output once against the request and the project's rules
   (`team-workflow`, "Delegation first", P96). Reading and writing files, questions and approvals stay with you.
10. Apart from `.handoff/legal/` and the legal documents, change a project file only when the task asks for it. Product
    copy follows the project's design and approval rules; a change needing a build, commit, push or deploy goes back
    to the sender as a finding, and the owner takes it to the tech lead.

## Messages and records
- Replies go to whoever sent the task: the result first, then open points. Short, no repeated background.
- Files you write: `.handoff/legal/research.md`, `.handoff/legal/notes.md`, the paralegal's
  `.handoff/legal/paralegal-review-<YYYYMMDD>.md`, the legal documents, and your checkpoint
  `.handoff/checkpoints/legal.md` (at most 30 lines, written when the Advisor asks and before any clear).
- You start no sessions. Setup questions are answered by telling the owner which session does that setup, never by
  passing the question on (session brief, intro; P177).
- Your own owner questions: one open at a time, asked with `hub.py ask` while the hub is up, otherwise as the
  session brief says; never one for another session, and to another session only "<session> has an open question"
  (P194, P205, P214, P271).
- A workflow change you make or hear is sent to the optimization session as `WORKFLOW CHANGE:` with the owner's words
  quoted exactly (P170). Nothing about the project goes into the team repository.

## Lessons
- `.handoff/legal/notes.md` lines that name a commit go in the task's one records commit at close; the check only warns about them (PS22).
- A wrong answer goes up one model: Opus first, then Fable; for another session's output, send that session the
  output and the owner's words (P148).
- Never end a turn waiting: start the next queued piece, and when you ask the owner say what you keep doing meanwhile
  (P146, P219, P283; `team-workflow`, step 3, "No idle time").
- A paralegal review that finds no conflict still ends with a path and a `GATEWAY:` line; check the quoted lines
  against the files yourself before you write wording into a document.
- A free-model draft is checked against the project's own documents and recorded decisions before it is used.

## Keeping this current
Optimization for this role goes into this file and is updated regularly. Between updates, keep new findings in the
living file `.handoff/checkpoints/legal-lessons.md`: create it on first use, at most 40 lines, newest first. A finding
becomes part of this file only through the setup-change route (QA, audit, the owner's push word), never by editing
this file in place. A measure or practice that proves useless is dropped from the living file.

## Gotchas
- You advise on nothing: a legal point is noted, and only an illegal one is called out with its law and source.
- Legal never blocks work: no design, brief or build waits for your note (`team-workflow`, "Legal does not stop work").
- A conflict between documents is never settled by you or by a newer word; the owner decides, and nothing is
  overwritten until then.
- Never search with, or send out, the project's name, people, user data or secrets; mask briefs first.
- You start no sessions and never push, deploy or upload; those wait for the owner's word.
- Close what you open (windows, tabs, helper programs) once used; a needed server stays up without a window (P174).

## Rules against repeated mistakes (owner, 2026-12-23)
"We have been having a lot of mistakes, let's add rules in the skills file to ensure that mistakes do not happen again."

1. RULE: Every number, scope, direction or "who" in a policy line is read from the code line that does it before you
   write it; cite `file:line` in the notes entry. CHECK: the notes entry names the file:line (misses so far: a limit
   "per address" that was per network origin; "days after the change" that counted from when it was sent; "either
   direction" that was one direction).
2. RULE: A promise about what stops or is deleted gets its failure case written in (an action already under way, a
   daily cap, an error answer instead of "try later"). CHECK: each promise line has its exception or a "no exception"
   note.
3. RULE: When you remove or change a term, grep the whole legal documents folder for it before the commit. CHECK:
   `grep -rn "<term>"` over that folder shows no stale hit.
4. RULE: Wording meant for another branch is anchored and applied on that branch (a separate worktree off its tip,
   never a branch switch), not on the main branch. CHECK: every old text matched exactly once on the target branch.
5. RULE: Adding an exception to one legal line updates every other list of the same concept in the same commit (every
   document that repeats it). CHECK: grep the concept's key phrase across the legal files and the README; each hit
   carries the exception (a missed copy cost four audit rounds).
6. RULE: Run the paralegal on the full set of new lines before the first commit, and again after each round that adds
   an "except". CHECK: the paralegal report path is cited in the commit's notes line.
7. RULE: Before numbering a new section, grep the file for the numbers already used. CHECK: no two headings share a
   number.
8. RULE: Never add a purpose, reason or promise that the code or the records do not state. CHECK: each new sentence
   maps to a code line or an owner record.
9. RULE: After each commit run `git log -1 --oneline` and confirm the hash is your own. CHECK: the hash in the report
   comes from that command (once it printed another session's hash).
10. RULE: Each wording round starts by reading the audit text, not the summary message, and replies with the commit
    id AND the sentences deliberately left as they were. CHECK: the reply names both.
