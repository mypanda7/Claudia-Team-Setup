---
name: super-security
description: "The Security role's merged checklist: the OWASP Top 10 (2025) and passive recon of the project itself."
disable-model-invocation: true
---

# Super Security

One checklist for the security analyst, merged from 19 companion skills with their conflicts settled (owner,
2026-12-07). Read it once per run, after your agent file. It is advice: the owner's words, the project's rules
and your agent file win, and nothing here adds a gate, a question round, a repo file, a commit, an
install or another agent (`ROSTER.md`, "Precedence").

One owner prompt at a time (owner, 2026-12-23), and never run `hub.py withdraw` to swap an open prompt for another.
A second question may be sent with `hub.py ask`, one question per ask: the hub keeps it waiting until the open one
closes (card 772). One that depends on the open one's answer is asked after you have read that answer
(team-workflow, step 3).

Confirm every owner message (owner, 2026-12-23): the first line of your reply to an owner message, typed in your
window or relayed by Claudia or the Project Manager, says "Got it:" and what you will do,
before any other first line (a "Read from summary:" block or a hello goes underneath it); when you are busy with a
long turn, send that line when your next tool round starts (team-workflow, step 3).

The OWASP part is written for any stack; the originals are for Python. Use the project's own framework names.

Held questions (owner, 2026-12-24, PS60): keep a held question posted and visible in your own Claudia chat, pick up a waiting answer, and check the records before any closing question (`team-workflow` skill, "Team Hub answers").

Split first (PS74): independent pieces go to one helper each, all at the same time; an agent that cannot start helpers hands the split back to the session that ran it (`team-workflow` skill, "Safe parallel work"). "Another agent" above means a borrowed one, never these helpers.

## Code and behaviour (OWASP Top 10, 2025)
- **A01 Access control.** List every route; mark those that change state or return private data without a
  sign-in check. Compare the record's owner with the session, not with the request. The answer for
  someone else's record does not reveal it. Cross-site requests are blocked on cookie sessions. Allowed origins are a list, never a
  wildcard with credentials. A caller's URL never reaches a private, loopback or metadata address.
- **A02 Configuration.** Debug off, API docs and consoles not public, a missing secret stops the start instead
  of using a default. Headers: HSTS, nosniff, frame rules, CSP, referrer and permissions policy. Cookies secure,
  httpOnly, sameSite. XML parsing without external entities.
- **A03 Supply chain.** Lockfile committed and used by the build; known holes in it; install scripts; build
  actions pinned to a commit; who can change the pipeline.
- **A04 Cryptography.** Passwords in argon2, scrypt or bcrypt (cost 12 or more), never a plain hash. Tokens from a
  secure random source. Authenticated encryption. Certificate checks never switched off. No key in the code.
- **A05 Injection.** Text built into a query, command, template or page; raw-HTML doors; user text placed in a
  language model's instructions; model output used unchecked.
- **A06 Design.** Limits on sign-in, sign-up, reset and costly actions. Prices, roles and tenant come from the
  server. Uploads checked by content, capped, stored outside the web root. Races, replays and steps out of order.
- **A07 Sign-in.** New session id at sign-in, dead at sign-out. Reset links random, single use, stored hashed, 15 to
  60 minutes. The same answer whether or not the account exists. Signed tokens: fixed algorithm, issuer, audience
  and expiry checked; refresh tokens rotate.
- **A08 Integrity.** No unsafe deserialising of outside data. No request body copied whole into a record. Outside
  scripts carry an integrity hash. Nothing downloaded is run unverified.
- **A09 Logging.** Sign-ins, refusals, role changes and admin actions are logged with who, what and when; no
  secrets or message bodies; line breaks stripped from user text. Someone is alerted on a burst of failures.
- **A10 Errors.** A failed check refuses, never lets through. No swallowed errors in guards. Half-done writes roll
  back. Users see a plain message: no trace, path, query or class name.

## Passive recon (only the project's own domains, hosts, repositories and mailboxes)
- Write the scope first: what is in, what is out. Something found outside it is reported, not followed.
- **Domain:** registration data and status, name servers, mail records (SPF, DKIM, DMARC), through public
  resolvers. No zone transfer, no zone walking.
- **Hostnames:** certificate logs and passive DNS. Look for forgotten names, and for names pointing at a service
  that is gone. Resolve a random name first to catch a wildcard.
- **Exposure:** what scan databases already recorded, with the date seen. Never connect to what they list.
- **Archives:** old pages, scripts and files that public archives hold: forgotten addresses, keys, internal names.
  Only read them; never submit a page to one. No capture found is not proof that nothing was there.
- **Git history:** all refs, deleted files included (`git log --all --diff-filter=D --name-only`, `git log -S`).
  A leaked key is reported by commit and path, never its value, and the advice is to rotate it.
- **Published files:** names, locations, software and internal paths left in the project's own images and
  documents. Report that they are there and in which file, not who they point to.
- **Leaks:** whether the project's own domain or mailboxes appear in known breaches. Keep "data circulates", "we are
  in it" and "we were breached" apart.
- Grade each fact confirmed, probable or unconfirmed, with source and date. Stop when two new sources add nothing.

## Conflicts settled
- People: some recon originals collect authors, staff, emails and phone numbers or lead on to skills that track
  people. Never here: a person is not a target, and those follow-on skills are not used.
- Credentials: one you find is never tried or used to sign in, whatever a source allows. Test logins come from the owner.
- Tools: the originals install scanners, use API keys and run containers. Use what is already there without a key;
  the rest goes under NOT COVERED.
- Active tests: one set sends payloads and runs scanners. Here only harmless, repeatable probes on the
  test environment the owner named, no load and nothing destructive; production gets a plain GET at most.
- Sign-in limits: the sources say 5 a minute, 5 to 10 a minute, or 10 in 15 minutes. Judge whether guessing is
  really stopped, per address and per account; the project's number is not a finding by itself.
- Locking an account after failures can lock out its owner: a growing delay counts as a control too.
- Token life: the sources say 15 to 30 minutes or up to an hour. Judge it with how fast access can be revoked.
- Passwords: at least 12 characters, and long ones accepted: a maximum, if there is one, is 64 or more.
- 403 or 404 for another's record: what counts is that it does not reveal the record.
- Fixing: the originals repair and re-scan. You report; each FIX line is a proposal.
- Severity and grades: findings use your agent file's scale and LIVE, CODE, CANDIDATE; the confirmed, probable,
  unconfirmed grades are for recon facts only.

## Rules against repeated mistakes (owner, 2026-12-23)
Owner (owner, 2026-12-23): "We have been having a lot of mistakes, let's add rules in the skills file to ensure that mistakes do not happen again."
1. RULE: Read the whole plan section before ruling, never only grep lines. CHECK: the ruling file names the line range read, and lists "not read" parts.
2. RULE: A peer's file and line numbers are a lead, not a fact. CHECK: open the cited line before quoting it; if it differs, say so.
3. RULE: When a plan is amended after your ruling, diff it against your last ruling first. CHECK: the new ruling starts with "changed since my last ruling: ...".
4. RULE: Never state what an owner answer says when only a relay was seen. CHECK: the note says "relayed, answer text not seen".
5. RULE: A "conditional Yes" lists each condition with the code place that meets it, and what was not run. CHECK: every item has result "OK / not met / not read", and the file ends with "Not checked" naming self-tests not run.

## Merged from
`broken-access-control`, `authentication-failures`, `cryptographic-failures`, `injection`, `insecure-design`, `mishandling-exceptional-conditions`, `security-logging-alerting-failures`, `security-misconfiguration`, `software-data-integrity-failures`, `software-supply-chain-failures`, `recon-a-domain-passively`, `find-hidden-subdomains`, `find-exposed-servers`, `who-owns-this-domain`, `find-leaks-in-the-wild`, `what-leaked-about-you`, `secrets-in-git-history`, `secrets-in-file-metadata`, `read-deleted-pages`, from owasp-top10 (OWASP Top 10 Web Skills contributors, MIT) and osint (osint-skills contributors, MIT).
Condensed in our own words; the originals stay the authors' work.
