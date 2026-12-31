#!/usr/bin/env python3
"""claudia-team-setup tool: turn folders, shared agent memory, the learning loop and the plugin loadout.

All data lives in the project's .handoff/ folder (git-ignored unless the project tracks it):
  .handoff/<stamp>-<slug>/            one folder per task (decision, answers, results, audit)
  .handoff/memory/agent-memory.jsonl  append-only shared memory
  .handoff/learned-proposals.jsonl    rules proposed for the shared team repository
  .handoff/private-words.txt          words that must never leave the project (one per line)

Usage:
  team.py turn new <slug> [<piece>]
  team.py memory add --kind K --text T [--source S] [--turn D] [--evidence E] [--for A] [--tags a,b]
  team.py memory query <words...>
  team.py memory digest [--for A] [--words w1 w2 ...]
  team.py memory done <id>
  team.py learn propose --text T --evidence E [--source S] [--agent A]
  team.py learn list
  team.py learn decide <id> 1|0
  team.py learn apply <id> --repo <clone of the team repository>
  team.py loadout inventory [--json] | plan --needs a,b | on|off <plugin> [--approved] [--by W] | selftest
  team.py records index | find <words...> [--kind K] [--last N] | check-commit [files...] | handoff [--brief] <files...> |
                  run --record <record> [--repo <work copy>] -- <program> <args...> | full-line <log> <records...> | selftest
  team.py conversations build | selftest
  team.py board archive [--repo R] [--write] | next [--repo R] | selftest
"""
import argparse
import base64
import collections
import datetime
import functools
import hashlib
import html
import importlib.util
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote, unquote

KINDS = ("owner-answer", "fact", "open-item", "pointer", "learned", "setup-change")
# The one list of real key formats (card 871). KEY_FORMAT is this list alone: these still stop where a made-up value
# may stand (P124). SHAPES adds the guesses: a secret word with a value, a bearer value, a password in a web address.
KEY_FORMATS = (
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\b(sk|pk|rk|ghp|gho|ghs|ghu|ghr|github_pat|xox[abprs])[-_][A-Za-z0-9_\-]{16,}"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\."
    r"|\b[A-Fa-f0-9]{40,}\b"
    r"|\bAIza[0-9A-Za-z_\-]{30,}"
    r"|\bGOCSPX-[A-Za-z0-9_\-]{16,}"
)
SHAPES = re.compile(
    rf"({KEY_FORMATS}"
    r"|(password|passwd|secret|token|api[_-]?key)\s*[:=]\s*\S{6,}"
    r"|(password|passwd|secret|token|api[_-]?key)[\"']\s*[:=]\s*[\"'](?![{<$%*]|x{4}|your_|string[\"'])\S{6,}"  # P223: a quoted key with a quoted value, not a placeholder
    r"|\bbearer\s+[A-Za-z0-9._~+/=\-]{16,}"
    r"|://[A-Za-z0-9._~%-]+:(?![{<$%]|password@|pass@|secret@)[^/\s@]{4,}@)",  # a password inside a web address
    re.I,
)
KEY_FORMAT = re.compile(KEY_FORMATS, re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


def root() -> Path:
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        if out.returncode == 0 and out.stdout.strip():
            return Path(out.stdout.strip())
    except OSError:
        pass
    return Path.cwd()


def handoff_tracked(r: Path) -> bool:
    """True when the project tracks .handoff/ in git (then records must not be hidden)."""
    try:
        out = subprocess.run(["git", "-C", str(r), "ls-files", "--", ".handoff"], capture_output=True, text=True)
    except OSError:
        return False
    return out.returncode == 0 and bool(out.stdout.strip())


def handoff(r: Path = None) -> Path:
    r = r or root()
    h = r / ".handoff"
    h.mkdir(exist_ok=True)
    exclude = r / ".git" / "info" / "exclude"
    if exclude.parent.is_dir() and not handoff_tracked(r):
        text = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
        if ".handoff/" not in text.split():
            with exclude.open("a", encoding="utf-8") as f:
                f.write(("" if text.endswith("\n") or not text else "\n") + ".handoff/\n")
    return h


def now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def read(path: Path) -> list:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return rows


def append(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def next_id(rows: list, prefix: str) -> str:
    return f"{prefix}{len(rows) + 1:04d}"


def refuse_secret(text: str) -> None:
    if SHAPES.search(text):
        sys.exit("refused: the text looks like it holds a secret. Never store one.")


def fmt(r: dict) -> str:
    extra = "".join(
        f" [{k}: {r[k]}]" for k in ("for", "tags", "turn", "evidence") if r.get(k)
    )
    return f"{r['id']} {r['date']} {r['kind']} ({r.get('source', '?')}): {r['text']}{extra}"


# ---- turn folders ----
def turn_new(a) -> None:
    slug = re.sub(r"[^a-z0-9]+", "-", a.slug.lower()).strip("-") or "task"
    d = handoff() / f"{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}-{slug}"
    d.mkdir()
    piece = re.sub(r"[^\w.-]+", "-", a.piece or "").strip("-")
    if piece:  # P197: named as the task board names it; with no piece id yet, no record to miss the board check
        (d / f"record-{piece}.md").write_text(f"# Record {piece}\n\n{RECORD_SKELETON}", encoding="utf-8")
    print(d.as_posix())


# ---- memory ----
def mem_path() -> Path:
    return handoff() / "memory" / "agent-memory.jsonl"


def mem_add(a) -> None:
    refuse_secret(a.text)
    if a.kind != "owner-answer" and not a.evidence:
        sys.exit("refused: --evidence (a path, a command or a turn id) is required for this kind.")
    if a.kind == "owner-answer" and a.source not in ("main", "tech-lead"):
        sys.exit("refused: only main or tech-lead may record an owner answer.")
    # card 902: it cannot tell whose words are quoted; any quote counts, as an answer can be "1"
    if a.kind == "setup-change" and not any(q.strip() for pair in re.findall(r'"([^"]*)"|\u201c([^\u201d]*)\u201d', a.text) for q in pair):
        sys.exit('refused: a setup-change note quotes the owner: put their words or their answer in double quotes.')
    rows = read(mem_path())
    row = {"id": next_id(rows, "M"), "date": now(), "kind": a.kind, "source": a.source, "text": a.text}
    for k, v in (("turn", a.turn), ("evidence", a.evidence), ("for", getattr(a, "for")), ("tags", a.tags)):
        if v:
            row[k] = v
    append(mem_path(), row)
    print(fmt(row))


def live(rows: list) -> list:
    closed = {r["closes"] for r in rows if r.get("closes")}
    return [r for r in rows if r["id"] not in closed and not r.get("closes")]


def mem_query(a) -> None:
    words = [w.lower() for w in a.words]
    hits = [r for r in live(read(mem_path())) if all(w in json.dumps(r, ensure_ascii=False).lower() for w in words)]
    for r in hits[-30:]:
        print(fmt(r))
    if not hits:
        print("no entries match.")


def mem_digest(a) -> None:
    rows = live(read(mem_path()))
    reader = getattr(a, "for")
    out = []

    def take(title, items, n):
        items = items[-n:] if n else items
        if items:
            out.append(f"## {title}")
            out.extend(fmt(r) for r in items)

    take("Open items", [r for r in rows if r["kind"] == "open-item"], 0)
    take("Latest owner answers", [r for r in rows if r["kind"] == "owner-answer"], 8)
    take("Facts", [r for r in rows if r["kind"] == "fact"], 8)
    take("Pointers", [r for r in rows if r["kind"] == "pointer"], 5)
    take(
        f"Learned (for {reader or 'all'})",
        [r for r in rows if r["kind"] == "learned" and r.get("for", "all") in ("all", reader)],
        10,
    )
    if a.words:
        seen = set(out)
        words = [w.lower() for w in a.words]
        hits = [r for r in rows if any(w in r["text"].lower() or w in r.get("tags", "").lower() for w in words)]
        hits = [r for r in hits if fmt(r) not in seen]
        take("Matches for this task", hits, 10)
    print("\n".join(out[:60]) if out else "shared memory is empty.")


def mem_done(a) -> None:
    rows = read(mem_path())
    if not any(r["id"] == a.id for r in rows):
        sys.exit(f"no entry {a.id}.")
    row = {"id": next_id(rows, "M"), "date": now(), "kind": "fact", "source": "main", "text": f"closed {a.id}", "closes": a.id}
    append(mem_path(), row)
    print(f"closed {a.id}")


# ---- learning loop ----
def learn_path() -> Path:
    return handoff() / "learned-proposals.jsonl"


def private_words() -> list:
    """Words that must never leave this project: the list the project keeps, plus its own names."""
    p = handoff() / "private-words.txt"
    if not p.exists():
        sys.exit(
            "refused: this project has no .handoff/private-words.txt yet. Create it first, one word "
            "or phrase per line: the project's name, its domains, hosts, brand terms and people. "
            "No rule leaves a project before that list exists."
        )
    words = [w.strip().lower() for w in p.read_text(encoding="utf-8").splitlines() if w.strip() and not w.startswith("#")]
    words.append(root().name.lower())
    try:
        out = subprocess.run(["git", "remote", "get-url", "origin"], capture_output=True, text=True)
        if out.returncode == 0 and out.stdout.strip():
            words.append(out.stdout.strip().rstrip("/").rsplit("/", 1)[-1].removesuffix(".git").lower())
    except OSError:
        pass
    return sorted({w for w in words if len(w) >= 3})


def scrub(text: str) -> None:
    """Refuse text that is not generic enough to be shared across projects."""
    refuse_secret(text)
    problems = []
    if EMAIL.search(text):
        problems.append("an email address")
    if IPV4.search(text):
        problems.append("an IP address")
    if re.search(r"https?://|\b[\w-]+\.(com|app|io|net|org|dev|ai|co|website)\b", text, re.I):
        problems.append("a web address")
    if re.search(r"[A-Za-z]:\\|/(home|Users)/", text):
        problems.append("a local file path")
    low = text.lower()
    problems += [f'the private word "{w}"' for w in private_words() if w in low]
    if problems:
        sys.exit("refused: a shared rule must be generic. It contains " + ", ".join(problems) + ".")


def learn_propose(a) -> None:
    scrub(a.text)
    rows = read(learn_path())
    row = {"id": next_id(rows, "L"), "date": now(), "source": a.source, "agent": a.agent, "evidence": a.evidence, "text": a.text, "status": "proposed"}
    append(learn_path(), row)
    print(f"{row['id']} proposed for [{a.agent}]. Put it to the owner as a 1/0 question.")


def learn_state(rows: list) -> dict:
    state = {}
    for r in rows:
        if r.get("decides"):
            state[r["decides"]]["status"] = r["status"]
        else:
            state[r["id"]] = dict(r)
    return state


def learn_list(_a) -> None:
    state = learn_state(read(learn_path()))
    for r in state.values():
        print(f"{r['id']} [{r['status']}] {r['date']} ({r['source']} -> {r.get('agent', 'all')}): {r['text']}  [evidence: {r['evidence']}]")
    if not state:
        print("no proposals.")


def learn_decide(a) -> None:
    rows = read(learn_path())
    state = learn_state(rows)
    if a.id not in state:
        sys.exit(f"no proposal {a.id}.")
    status = "approved" if a.answer == "1" else "declined"
    append(learn_path(), {"id": next_id(rows, "L"), "date": now(), "decides": a.id, "status": status})
    print(f"{a.id} {status}.")
    if status == "approved":
        print(f"Next: team.py learn apply {a.id} --repo <path to a clone of the claudia-team-setup repository>")


def learn_apply(a) -> None:
    """Write an approved rule into a clone of the team repository and bump the plugin version."""
    rows = read(learn_path())
    state = learn_state(rows)
    if a.id not in state:
        sys.exit(f"no proposal {a.id}.")
    rule = state[a.id]
    if rule["status"] != "approved":
        sys.exit(f"refused: {a.id} is {rule['status']}. Only a rule the owner approved (1) is applied.")
    scrub(rule["text"])  # checked again: the private-word list may have grown since the proposal
    repo = Path(a.repo)
    plugin = repo / "plugins" / "claudia-team-setup"
    learned = plugin / "skills" / "team-workflow" / "LEARNED.md"
    manifest = plugin / ".claude-plugin" / "plugin.json"
    if not learned.exists() or not manifest.exists():
        sys.exit(f"refused: {repo} is not a clone of the claudia-team-setup repository.")
    if repo.resolve() == root().resolve() or str(repo.resolve()).startswith(str(root().resolve()) + "\\"):
        sys.exit("refused: the team repository must be a separate clone, outside this project.")
    line = f"- {datetime.date.today().isoformat()} [{rule.get('agent', 'all')}]: {rule['text']}"
    text = learned.read_text(encoding="utf-8")
    if rule["text"] in text:
        sys.exit("already in LEARNED.md.")
    learned.write_text(text.rstrip("\n") + "\n" + line + "\n", encoding="utf-8")
    data = json.loads(manifest.read_text(encoding="utf-8"))
    major, minor, patch = (int(x) for x in data["version"].split("."))
    data["version"] = f"{major}.{minor}.{patch + 1}"
    manifest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    append(learn_path(), {"id": next_id(rows, "L"), "date": now(), "decides": a.id, "status": "applied"})
    print(f"{a.id} written to LEARNED.md; plugin version is now {data['version']}.")
    print(f"In {repo.as_posix()}: commit both files on a branch named learn/{a.id.lower()} (the message")
    print("must stay generic too). The owner merges it; the push guard checks it again.")


# ---- loadout: which plugins a session lists, and switching them for this project ----

TEAM_PLUGIN = ("claudia-team-setup@", "startup-team@")  # old name


def claude_home() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def same_path(a: str, b) -> bool:
    return os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(str(b)))


def listed_chars(path: Path) -> tuple:
    """(description characters, hidden) from a skill, command or agent file's frontmatter."""
    try:
        t = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    except OSError:
        return 0, False
    m = re.match(r"---\s*\n(.*?)\n---", t, re.S)
    if not m:
        return 0, False
    d = re.search(r"^description:\s*(.*?)(?=^\S+:|\Z)", m.group(1), re.S | re.M)
    hidden = bool(re.search(r"^disable-model-invocation:\s*true", m.group(1), re.M))
    return (len(d.group(1).strip()) if d else 0), hidden


def enabled_map(proj: Path, home: Path) -> dict:
    """Explicit enabledPlugins values; local settings win over project, project over user."""
    out = {}
    for f in (home / "settings.json", proj / ".claude" / "settings.json", proj / ".claude" / "settings.local.json"):
        try:
            out.update(json.loads(f.read_text(encoding="utf-8")).get("enabledPlugins") or {})
        except (OSError, ValueError, AttributeError):
            pass
    return out


def inventory(proj: Path, home: Path) -> dict:
    plugins = []
    try:
        inst = json.loads((home / "plugins" / "installed_plugins.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        inst = None
    if inst is None:  # fall back to the CLI's own listing (names only)
        try:
            out = subprocess.run(["claude", "plugin", "list"], capture_output=True, text=True, timeout=60).stdout
        except (OSError, subprocess.SubprocessError):
            out = ""
        inst = {"plugins": {n: [{"scope": "?"}] for n in re.findall(r"\b([\w.-]+@[\w.-]+)\b", out)}}
    enabled = enabled_map(proj, home)
    for name, entries in sorted(inst.get("plugins", {}).items()):
        for e in entries:
            if e.get("projectPath") and not same_path(e["projectPath"], proj):
                continue
            r = Path(e.get("installPath") or "/nonexistent")
            sk = [listed_chars(p) for p in r.rglob("SKILL.md")] if r.is_dir() else []
            cm = [listed_chars(p) for p in r.glob("commands/*.md")]
            ag = [listed_chars(p) for p in r.glob("agents/*.md")]
            meta = {}
            try:
                meta = json.loads((r / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
            chars = sum(c for c, h in sk + cm if not h) + sum(c for c, _ in ag)
            plugins.append({
                "name": name, "scope": e.get("scope", "?"), "enabled": enabled.get(name, True),
                "skills": len(sk), "commands": len(cm), "agents": len(ag),
                "hooks": bool(list(r.rglob("hooks.json")) if r.is_dir() else False) or "hooks" in meta,
                "mcp": (r / ".mcp.json").exists() or "mcpServers" in meta,
                "tokens": chars // 4,
            })
    md = proj / "CLAUDE.md"
    try:
        sessions = {k: {"id": v.get("id"), "title": v.get("title")}
                    for k, v in json.loads((proj / ".handoff" / "team-sessions.json").read_text(encoding="utf-8")).items()}
    except (OSError, ValueError, AttributeError):
        sessions = {}
    return {"date": now(), "plugins": plugins,
            "claude_md_tokens": len(md.read_text(encoding="utf-8")) // 4 if md.exists() else 0,
            "sessions": sessions}


# Companions (ROSTER.md) are on by default (owner): never switched off without the owner's yes.
COMPANIONS = {"ui-ux-pro-max", "humanizer", "ponytail", "modern-web-guidance", "playwright"}


def always_on(proj: Path) -> set:
    md = proj / "CLAUDE.md"
    text = md.read_text(encoding="utf-8") if md.exists() else ""
    return {w.strip().strip("`") for line in re.findall(r"^ALWAYS ON:(.*)$", text, re.M) for w in line.split(",") if w.strip()}


def find_plugin(inv: dict, name: str):
    for p in inv["plugins"]:
        if p["name"] == name or p["name"].split("@")[0] == name:
            return p
    return None


def switch(action: str, name: str, proj: Path, home: Path, scope: str = "local", approved: bool = False,
           by: str = "main", run=None) -> tuple:
    """Return (exit code, message). Refusals are exit 2 and change nothing."""
    if scope != "local":
        return 2, "refused: only --scope local (this project) is switched"
    inv = inventory(proj, home)
    p = find_plugin(inv, name)
    if not p:
        return 2, f"refused: {name} is not installed for this project"
    if p["name"].startswith(TEAM_PLUGIN):
        return 2, "refused: the team's own plugin is never switched"
    al = always_on(proj)
    if action == "off" and (p["name"] in al or p["name"].split("@")[0] in al):
        return 2, f"refused: {p['name']} is on the project's ALWAYS ON line"
    if action == "off" and p["name"].split("@")[0] in COMPANIONS and not approved:
        return 2, f"refused: {p['name']} is a companion, on by default; switching it off needs the owner's yes (--approved)"
    if action == "off" and (p["hooks"] or p["mcp"]) and not approved:
        return 2, f"refused: {p['name']} has hooks or MCP servers; switching it off needs the owner's yes (--approved)"
    cmd = ["claude", "plugin", "enable" if action == "on" else "disable", p["name"], "--scope", "local"]
    code = (run or (lambda c: subprocess.run(c, cwd=proj).returncode))(cmd)
    if code != 0:
        return 1, f"failed: {' '.join(cmd)} exited {code}"
    append(proj / ".handoff" / "loadout" / "log.jsonl",
           {"date": now(), "action": action, "plugin": p["name"], "tokens": p["tokens"], "by": by})
    return 0, f"{action} {p['name']} (~{p['tokens']} tok {'added' if action == 'on' else 'saved'}; takes effect in a new or cleared session)"


def lo_inventory(a) -> None:
    proj = root()
    inv = inventory(proj, claude_home())
    out = handoff() / "loadout" / "inventory.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(inv, indent=1), encoding="utf-8")
    if a.json:
        print(json.dumps(inv, indent=1))
        return
    print(f"{'plugin':34} {'scope':6} {'on':3} {'skills':>6} {'cmds':>4} {'agents':>6} hooks mcp {'~tok':>6}")
    for p in inv["plugins"]:
        print(f"{p['name']:34} {p['scope']:6} {'yes' if p['enabled'] else 'no':3} {p['skills']:6} {p['commands']:4} "
              f"{p['agents']:6} {'yes' if p['hooks'] else '-':5} {'yes' if p['mcp'] else '-':3} {p['tokens']:6}")
    print(f"listed by enabled plugins: ~{sum(p['tokens'] for p in inv['plugins'] if p['enabled'])} tok; "
          f"CLAUDE.md ~{inv['claude_md_tokens']} tok; standing sessions: "
          + (", ".join(f"{k} ({v['title']})" for k, v in inv["sessions"].items()) or "none"))
    print(f"written: {out.as_posix()} (rough: characters / 4)")


def plan(inv: dict, needs: list, al: set) -> list:
    rows = []
    for p in inv["plugins"]:
        short = p["name"].split("@")[0]
        need = p["name"] in needs or short in needs
        if p["name"].startswith(TEAM_PLUGIN) or p["name"] in al or short in al:
            continue
        if short in COMPANIONS and p["enabled"]:
            continue  # on by default (owner)
        if need and not p["enabled"]:
            rows.append(("on", p, ""))
        elif not need and p["enabled"]:
            rows.append(("off", p, " (needs the owner's yes: hooks or MCP)" if p["hooks"] or p["mcp"] else ""))
    return rows


def lo_plan(a) -> None:
    proj = root()
    inv = inventory(proj, claude_home())
    rows = plan(inv, [n.strip() for n in a.needs.split(",") if n.strip()], always_on(proj))
    for act, p, note in rows:
        print(f"{act:3} {p['name']} ~{p['tokens']} tok{note}")
    saved = sum(p["tokens"] for act, p, _ in rows if act == "off") - sum(p["tokens"] for act, p, _ in rows if act == "on")
    print(f"{'nothing to switch' if not rows else 'rough saving'}: ~{saved} tok per session (nothing changed)")


def lo_switch(a) -> None:
    code, msg = switch(a.cmd, a.plugin, root(), claude_home(), a.scope, a.approved, a.by)
    print(msg)
    sys.exit(code)


def chain_queue_selftest(tmp: Path) -> None:
    """Card 928: setup-change runs its slow selftests through heavy.py; every command, the note and the project are stand-ins."""
    import contextlib
    import io
    from unittest import mock
    calls, said = [], io.StringIO()

    def fake(cmd, **kw):
        if cmd[0] == sys.executable:  # anything else is git, whose empty answer means no stamp
            calls.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, int(cmd[-2:] == ["git", "selftest"]), "", "")

    a = argparse.Namespace(text="x", evidence="x", source="x")
    code = None
    with mock.patch.dict(globals(), root=lambda: tmp, mem_add=lambda _a: None), mock.patch.object(subprocess, "run", fake), \
            contextlib.redirect_stdout(said):
        try:
            chain_setup_change(a)
        except SystemExit as e:
            code = e.code
    me = Path(__file__).resolve()
    queued = [(c, kw) for c, kw in calls if c[2:3] == ["run"]]
    assert [c for c, _ in queued] == [[sys.executable, str(me.with_name("heavy.py")), "run", sys.executable, str(me), n, "selftest"]
                                      for n in ("records", "git")], "card 928: records and git selftests do not go through heavy.py run"
    assert all(kw.get("timeout") is None for _, kw in queued), "card 928: a time limit on a queued test"
    assert not any(kw.get("capture_output") or kw.get("stderr") for _, kw in queued), "card 928: the waiting line is hidden"
    assert [kw["timeout"] for c, kw in calls if c[1:] == [str(me), "loadout", "selftest"]] == [300], "card 928: a quick test is queued"
    assert "FAIL team.py git selftest" in said.getvalue() and code == 6, ("card 928: a failed queued test", code, said.getvalue())


def lo_selftest(_a) -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        home, proj = t / "home", t / "proj"

        def plug(name, skill_desc, hidden=False, hooks=False):
            r = t / "cache" / name
            (r / "skills" / "s").mkdir(parents=True)
            (r / "skills" / "s" / "SKILL.md").write_text(
                f"---\nname: s\ndescription: {skill_desc}\n" + ("disable-model-invocation: true\n" if hidden else "") + "---\nbody\n",
                encoding="utf-8")
            if hooks:
                (r / "hooks").mkdir()
                (r / "hooks" / "hooks.json").write_text("{}", encoding="utf-8")
            return {"scope": "local", "projectPath": str(proj), "installPath": str(r)}

        (home / "plugins").mkdir(parents=True)
        (proj / ".claude").mkdir(parents=True)
        (home / "plugins" / "installed_plugins.json").write_text(json.dumps({"plugins": {
            "claudia-team-setup@m": [plug("team", "x" * 40)],
            "light@m": [plug("light", "y" * 400)],
            "hidden@m": [plug("hidden", "z" * 400, hidden=True)],
            "hooked@m": [plug("hooked", "w" * 80, hooks=True)],
            "pinned@m": [plug("pinned", "v" * 80)],
            "ponytail@m": [plug("ponytail", "t" * 80)],
            "elsewhere@m": [dict(plug("elsewhere", "u" * 80), projectPath=str(t / "other"))],
        }}), encoding="utf-8")
        (proj / ".claude" / "settings.local.json").write_text(json.dumps({"enabledPlugins": {"hidden@m": False}}), encoding="utf-8")
        (proj / "CLAUDE.md").write_text("# x\nALWAYS ON: pinned\n", encoding="utf-8")
        inv = inventory(proj, home)
        by = {p["name"]: p for p in inv["plugins"]}
        assert "elsewhere@m" not in by, "another project's plugin listed"
        assert by["light@m"]["tokens"] == 100 and by["hidden@m"]["tokens"] == 0, "cost counting"
        assert by["hooked@m"]["hooks"] and not by["light@m"]["hooks"], "hook detection"
        assert by["light@m"]["enabled"] and not by["hidden@m"]["enabled"], "enabled state"
        ran = []
        run = lambda c: ran.append(c) or 0
        assert switch("off", "claudia-team-setup", proj, home, run=run)[0] == 2
        assert switch("off", "light", proj, home, scope="user", run=run)[0] == 2
        assert switch("off", "pinned", proj, home, run=run)[0] == 2
        assert switch("off", "hooked", proj, home, run=run)[0] == 2
        assert switch("off", "nothere", proj, home, run=run)[0] == 2
        assert switch("off", "ponytail", proj, home, run=run)[0] == 2, "a companion was switched off"
        assert not ran, "a refusal ran a command"
        assert switch("off", "light", proj, home, run=run)[0] == 0
        assert switch("off", "hooked", proj, home, approved=True, run=run)[0] == 0
        assert ran[0] == ["claude", "plugin", "disable", "light@m", "--scope", "local"], ran[0]
        assert switch("off", "ponytail", proj, home, approved=True, run=run)[0] == 0
        assert len(read(proj / ".handoff" / "loadout" / "log.jsonl")) == 3, "log lines"
        acts = {(act, p["name"]) for act, p, _ in plan(inv, ["hidden"], always_on(proj))}
        assert acts == {("on", "hidden@m"), ("off", "light@m"), ("off", "hooked@m")}, acts
        # P208: a script or hook change moves the hash that lets setup-change skip records selftest; bytecode does not
        hook = t / "p208" / "hooks" / "h.py"
        (hook.parent / "__pycache__").mkdir(parents=True)
        hook.write_text("a", encoding="utf-8")
        one = script_hash(t / "p208")
        (hook.parent / "__pycache__" / "h.pyc").write_bytes(b"x")
        assert script_hash(t / "p208") == one, "bytecode counted"
        hook.write_text("b", encoding="utf-8")
        assert script_hash(t / "p208") != one, "hook change not seen"
        chain_queue_selftest(t)
    print("loadout selftest ok")


# ---- records: a searchable index of the record files, so sessions open only what they need ----

RECORD_KINDS = ("record", "decision", "answers", "brief", "result", "qa", "audit", "plan", "devops")
SKIP_DIRS = {"memory", "gateway", "loadout"}
STOP = set("""this that with from have will what when where which there their them they then than
into only must also each been were your here more some such over just like does done none line
file files said says name names para make made after before under same other these those about
need needs used uses using owner piece pieces team session sessions""".split())


def record_kind(rel: Path) -> str:
    if rel.parts[0] == "checkpoints":
        return "checkpoint"
    stem = rel.stem.lower()
    return next((k for k in RECORD_KINDS if stem == k or stem.startswith(k + "-")), "other")


def record_row(h: Path, f: Path) -> dict:
    rel = f.relative_to(h)
    text = f.read_text(encoding="utf-8", errors="replace")
    title = next((l.strip().lstrip("#").strip() for l in text.splitlines() if l.strip()), "")[:100]
    if SHAPES.search(title) or EMAIL.search(title):
        title = "[title withheld]"
    # blank whole secret and email matches before splitting, so no part of a value becomes a keyword
    clean = SHAPES.sub(" ", EMAIL.sub(" ", text))
    words = [w for w in re.findall(r"[a-z][a-z0-9-]{3,}", clean.lower()) if w not in STOP]
    keys = [w for w, _ in sorted(((w, words.count(w)) for w in set(words)), key=lambda x: (-x[1], x[0]))[:12]]
    return {"path": rel.as_posix(), "turn": "" if rel.parts[0] == "checkpoints" else rel.parts[0],
            "kind": record_kind(rel), "title": title, "keywords": keys,
            "size": f.stat().st_size, "mtime": int(f.stat().st_mtime)}


def records_index(h: Path) -> list:
    """Rebuild .handoff/records-index.jsonl, re-reading only files whose modified time changed."""
    old = {r["path"]: r for r in read(h / "records-index.jsonl")}
    rows = []
    for f in sorted(h.rglob("*.md")):
        rel = f.relative_to(h)
        if len(rel.parts) < 2 or rel.parts[0] in SKIP_DIRS:
            continue
        r = old.get(rel.as_posix())
        rows.append(r if r and r.get("mtime") == int(f.stat().st_mtime) else record_row(h, f))
    (h / "records-index.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return rows


def records_find(h: Path, words: list, kind: str = None, last: int = None, limit: int = 5) -> list:
    rows = records_index(h)
    if kind:
        rows = [r for r in rows if r["kind"] == kind]
    if last:  # only the n newest turn folders (checkpoints always count)
        turns = sorted({r["turn"] for r in rows if r["turn"]})[-last:]
        rows = [r for r in rows if not r["turn"] or r["turn"] in turns]
    q = [w.lower() for w in words]
    scored = []
    for r in rows:
        hay = (r["path"] + " " + r["title"]).lower()
        s = sum(3 * (w in hay) + 2 * any(k.startswith(w) for k in r["keywords"]) for w in q)
        if s:
            scored.append((s, r["mtime"], r))
    return [r for _, _, r in sorted(scored, key=lambda x: (-x[0], -x[1]))[:limit]]


def rec_index(_a) -> None:
    rows = records_index(handoff())
    print(f"{len(rows)} record files indexed in .handoff/records-index.jsonl")


def rec_find(a) -> None:
    hits = records_find(handoff(), a.words, a.kind, a.last)
    try:  # a console that cannot show a character prints "?" instead of failing
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    for r in hits:
        print(f".handoff/{r['path']}  [{r['kind']}]  {r['title']}")
    if not hits:
        print("no record matches")
        sys.exit(4)


def memory_selftest() -> None:
    """Card 902: a setup-change note with no quoted words of the owner is refused and nothing is written."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        notes = Path(tmp) / ".handoff" / "memory" / "agent-memory.jsonl"

        def add(text: str, kind: str = "setup-change") -> tuple:
            p = subprocess.run([sys.executable, __file__, "memory", "add", "--kind", kind, "--evidence", "x", "--text", text],
                               cwd=tmp, capture_output=True, encoding="utf-8", errors="replace")  # root() goes by the current folder
            return p.returncode, p.stdout + p.stderr

        # saved notes first: they prove `notes` is the file written, so the refusals' count below can fail
        for n, text in enumerate(('The owner answered "1".', "The owner typed \u201ckeep it\u201d."), 1):
            code, said = add(text)
            assert (code, len(read(notes))) == (0, n), (text, code, said, "saved in the temporary folder", len(read(notes)))
        for text in ("The owner wants it.", "The owner's own rule.", 'An empty "" quote, a blank " " one.', "A `code` span."):
            code, said = add(text)
            assert code != 0 and "quotes" in said and len(read(notes)) == 2, (text, code, said, len(read(notes)))
        code, said = add("No quote here.", "fact")
        assert (code, len(read(notes))) == (0, 3), (code, said, len(read(notes)))


def rec_selftest(_a) -> None:
    import os as _os
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        h = Path(tmp)
        (h / "20260101-0900-alpha").mkdir()
        (h / "20260102-0900-beta").mkdir()
        (h / "checkpoints").mkdir()
        (h / "memory").mkdir()
        (h / "20260101-0900-alpha" / "decision.md").write_text("# Decision\nwidget widget widget gateway\n", encoding="utf-8")
        (h / "20260102-0900-beta" / "result-P1.md").write_text("PIECE: widget fix\nwidget sprocket\n", encoding="utf-8")
        (h / "20260102-0900-beta" / "qa-final.md").write_text("token = abcdef1234567890\nsprocket\n", encoding="utf-8")
        (h / "checkpoints" / "developer.md").write_text("Developer checkpoint\nnext: sprocket\n", encoding="utf-8")
        (h / "memory" / "notes.md").write_text("widget\n", encoding="utf-8")
        rows = {r["path"]: r for r in records_index(h)}
        assert "memory/notes.md" not in rows, "memory folder indexed"
        assert len(rows) == 4, rows.keys()
        assert rows["20260101-0900-alpha/decision.md"]["kind"] == "decision"
        assert rows["20260102-0900-beta/result-P1.md"]["kind"] == "result"
        assert rows["20260102-0900-beta/qa-final.md"]["kind"] == "qa"
        assert rows["checkpoints/developer.md"]["kind"] == "checkpoint" and rows["checkpoints/developer.md"]["turn"] == ""
        assert rows["20260102-0900-beta/qa-final.md"]["title"] == "[title withheld]", "secret in title"
        for shape in ('{"password": "hunter2hunter2"}', "'api_key': 'abcdef123456'", "Authorization: Bearer abcdEFGH1234567890xyz",
                      "ghu_" + "a" * 24, "ghr_" + "a" * 24, "db://admin:s3cretpass@host/x"):
            assert SHAPES.search(shape), ("P223", shape)
        for fine in ('{"secret": secret, "seq": 0}', "scheme://user:password@host", "db://u:{inurl}@h/d", "bearer of bad news",
                     '"password": "********"', '"token": "<redacted>"', '"token": "${TOKEN}"', '"api_key": "YOUR_API_KEY"', '"secret": "xxxxxxxx"'):
            assert not SHAPES.search(fine), ("P223", fine)
        assert rows["20260101-0900-alpha/decision.md"]["keywords"][0] == "widget"
        # secret shapes: no part of the value may reach the title or the keywords
        vals = ["zqvalpwdxyzz", "zqvalapikeyzz", "zqvalghptokenzz0123456789", "deadbeef" * 5]
        shapes = (f"password={vals[0]}\napi_key: {vals[1]}\nghp_{vals[2]}\n{vals[3]}\n" * 3 + "mail zq@example.com\n")
        for name, text in (("body", "harmless title\n" + shapes), ("title", f"password={vals[0]} ghp_{vals[2]}\n" + shapes)):
            f = h / "20260102-0900-beta" / f"other-{name}.md"
            f.write_text(text, encoding="utf-8")
            r = record_row(h, f)
            blob = (r["title"] + " " + " ".join(r["keywords"])).lower()
            for v in vals + ["example"]:
                assert not any(part in blob for part in (v.lower(), v.lower()[4:12])), (name, v, r)
            f.unlink()
        assert len(records_find(h, ["widget"])) == 2
        hits = records_find(h, ["gateway"])
        assert [r["path"] for r in hits] == ["20260101-0900-alpha/decision.md"], hits
        assert records_find(h, ["sprocket", "fix"])[0]["path"] == "20260102-0900-beta/result-P1.md", "title match ranks first"
        assert [r["path"] for r in records_find(h, ["widget"], kind="result")] == ["20260102-0900-beta/result-P1.md"]
        assert all(r["turn"] != "20260101-0900-alpha" for r in records_find(h, ["widget"], last=1))
        assert records_find(h, ["nothingmatches"]) == []
        f = h / "20260102-0900-beta" / "result-P1.md"
        f.write_text("PIECE: gear fix\n", encoding="utf-8")
        _os.utime(f, (f.stat().st_atime, f.stat().st_mtime + 5))
        assert {r["path"]: r for r in records_index(h)}["20260102-0900-beta/result-P1.md"]["title"] == "PIECE: gear fix"
    got = FILE_NAME_RE.findall("a/b.cjs, c.mjs, d/e.cts and f.mts")  # P68: module script extensions
    assert got == ["a/b.cjs", "c.mjs", "d/e.cts", "f.mts"], got
    got = FILE_NAME_RE.findall("app/icon.png, a.jpg, b.jpeg, f/x.woff2, y.woff, z.pdf and v.webm")  # P72: binary files
    assert got == ["app/icon.png", "a.jpg", "b.jpeg", "f/x.woff2", "y.woff", "z.pdf", "v.webm"], got
    got = FILE_NAME_RE.findall("mobile/android/app/build.gradle, src/Foo.java, a.kt, b.kts, c.xml, d.swift, e.plist, f.pbxproj, g.xcconfig, h.entitlements, i.properties, j.pro")  # P231: native mobile files
    assert got == ["mobile/android/app/build.gradle", "src/Foo.java", "a.kt", "b.kts", "c.xml", "d.swift", "e.plist", "f.pbxproj", "g.xcconfig", "h.entitlements", "i.properties", "j.pro"], got
    got = FILE_NAME_RE.findall("mobile/ios/App/App/notify.caf, a.wav, b.mp3, c.m4a, d.aac, e.ogg, f.aiff and g.flac")  # P269: audio files
    assert got == ["mobile/ios/App/App/notify.caf", "a.wav", "b.mp3", "c.m4a", "d.aac", "e.ogg", "f.aiff", "g.flac"], got
    got = FILE_NAME_RE.findall("app/public/manifest.webmanifest")  # P269: webmanifest
    assert got == ["app/public/manifest.webmanifest"], got
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:  # P231: a commit of native files is matched by FILES, and a missing name still fails
        g = ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(g + ["init", "-q"], check=True)
        for f in ("app/build.gradle", "src/Foo.java"):
            (Path(tmp) / f).parent.mkdir(parents=True, exist_ok=True)
            (Path(tmp) / f).write_text("x\n", encoding="utf-8")
        subprocess.run(g + ["add", "-A"], check=True)
        subprocess.run(g + ["commit", "-qm", "native"], check=True)
        sha = subprocess.run(g + ["rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        assert files_problems(Path(tmp), f"COMMIT: {sha}\nFILES: app/build.gradle, src/Foo.java.\n", "n") == []
        assert files_problems(Path(tmp), f"COMMIT: {sha}\nFILES: app/build.gradle.\n", "n") == [f"FILES misses src/Foo.java (in {sha}) in n"]
    parts = ("rec_git_selftest", "lean_selftest", "pieces_selftest", "unnamed_commit_selftest", "log_verdict_selftest",
             "handoff_selftest", "tool_lines_selftest", "onefile_selftest", "memory_selftest", "practice_selftest")
    only = os.environ.get("TEAM_SELFTEST_PART")  # a child run of the parent below (P227)
    if only:
        assert only in parts, only
        globals()[only]()
    else:
        # The parts share nothing, and each waits mostly on git: run them side by side (P227).
        kids = [(p, subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), "records", "selftest"],
                                     env={**os.environ, "TEAM_SELFTEST_PART": p}, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True)) for p in parts]
        bad = []
        for p, k in kids:
            out = k.communicate()[0]
            if k.returncode != 0 or "records selftest ok" not in out:
                bad.append(f"--- {p} (exit {k.returncode}) ---\n{out[-3000:]}")
        assert not bad, "\n".join(bad)
    print("records selftest ok")


BLOCKED_STAGED = re.compile(r"(^|/)(gateway/maps/|\.private(/|$)|\.env(\.|$)|settings\.local\.json$)")


UNNAMED_SINCE = "2026-12-13T10:15:00+08:00"  # P165: commits made before this are not asked for
WARNINGS = []  # P203: printed by the records check, never a stop


_ONCE = None  # P191: what one records check already asked git; None outside a check, where nothing is kept


def once(f):
    """P191: within one records check, ask git each question once."""
    @functools.wraps(f)
    def g(*a):
        if _ONCE is None:
            return f(*a)
        k = (f.__name__, *a)
        if k not in _ONCE:
            _ONCE[k] = f(*a)
        return _ONCE[k]
    return g


@once
def shown(repo, sha: str, *opts) -> str:
    return run_git(repo, "show", *opts, sha)


def unnamed_commit_problems(r: Path) -> list:
    """An unpushed code commit that no result file names (owner, 2026-12-13, P165): a warning, never a stop (PS22)."""
    named = set(re.findall(r"\b[0-9a-f]{7,40}\b", run_git(r, "grep", "--cached", "-h", "-I", "-E", "[0-9a-f]{7}", "--",
                                                           ":(glob).handoff/**/result-*.md", check=False)))
    section = {}  # P197: in a one-file record only ## Result names a commit
    later = {}  # and a later "## Result (...)" block
    for row in run_git(r, "grep", "--cached", "-z", "-I", "-E", "^##[[:space:]]|[0-9a-f]{7}", "--",
                       ":(glob).handoff/**/record-*.md", check=False).splitlines():
        path, _, line = row.partition("\0")
        head = SECTION_HEAD.match(line)
        block = LATER_HEAD.match(line)
        if line.startswith(("## ", "##\t")):
            later[path] = bool(block and block[1] == "Result")
        if head:
            section[path] = head.group(1)
        elif section.get(path) == "Result" or later.get(path):
            named.update(re.findall(r"\b[0-9a-f]{7,40}\b", line))
    out = []
    for repo in repos(r):
        if not run_git(repo, "for-each-ref", "refs/remotes", check=False).strip():
            continue  # never pushed anywhere: every commit would count (P165)
        log = run_git(repo, "log", "--no-merges", "--no-show-signature", f"--since={UNNAMED_SINCE}", "--format=%x01%H",
                      "--name-only", "HEAD", "--not", "--remotes", check=False)  # one call for every commit (P191)
        for top, *files in (block.splitlines() for block in log.split("\x01")[1:]):
            sha = top.strip()
            if all(f.startswith((".handoff/", "design/")) for f in files if f):
                continue  # records and design papers are not code (P165)
            if any(sha.startswith(n) for n in named):
                continue
            out.append(f"unpushed code commit {sha[:7]} is named in no result file: name it in the ## Result section of its record-*.md under .handoff/")
    return out


def onefile_selftest() -> None:
    """P197: every records check reads the sections of a one-file record."""
    import os
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        r = Path(tmp)
        git = ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@t"]
        env = dict(os.environ, GIT_COMMITTER_DATE="2030-01-01T00:00:00+00:00")

        def g(*a, **kw):
            subprocess.run(git + list(a), check=True, **kw)

        def commit(path: str, body: str = "a\n") -> str:
            (r / path).parent.mkdir(parents=True, exist_ok=True)
            (r / path).write_text(body, encoding="utf-8")
            g("add", "--", path)
            g("commit", "-qm", path, "-o", path, env=env)
            return run_git(r, "rev-parse", "--short", "HEAD").strip()

        g("init", "-q")
        first = commit("x/z.py")
        g("update-ref", "refs/remotes/origin/main", "HEAD")
        sha = commit("x/a.py")
        t = r / ".handoff" / "t1"
        t.mkdir(parents=True)
        rec, n = t / "record-P1.md", ".handoff/t1/record-P1.md"

        def write(result="", qa="", audit="", words="", brief="") -> list:
            rec.write_text(f"# P1\n\n## Owner words\n{words}\n## Brief\n{brief}\n## Result\n{result}\n## QA\n{qa}\n"
                           f"## Audit\n{audit}\n", encoding="utf-8")
            g("add", "-f", n)
            return found(r)

        def warns(probs: list, *want: str) -> None:  # PS22: said, and never a stop
            for w in want:
                assert any(w in x for x in probs), ("P197: not said", w, probs)
                assert all(x.startswith("warning: ") for x in probs if w in x), ("PS22: a stop", w, probs)

        na = "RED WITHOUT FIX: not applicable: rule text only\n"
        head = f"COMMIT: {sha}\nMODEL: x (Developer session)\nGATEWAY: none: not delegable (running tests)\n"
        good = head + "FILES: x/a.py.\n" + na
        warns(write(good.replace("MODEL: x (Developer session)\n", ""), qa="MODEL: y\n"), "has no MODEL line")
        warns(write(good.replace(f"COMMIT: {sha}\n", ""), qa=f"COMMIT: {sha}\n"), "no commit id in")
        warns(write(good.replace("x/a.py", "x/b.py")), "FILES misses x/a.py", "FILES names x/b.py")
        warns(write(good + "MEMORY: M0002\n"), "MEMORY M0002")
        warns(write(head + na.replace("not applicable: rule text only", "two tests failed.")), "quotes no failing test")
        warns(write(head), "no RED WITHOUT FIX line")
        fix = head + f'FIX: B1.\nRED WITHOUT FIX: {sha}: "AssertionError: 1 != 2"\n'
        warns(write(fix, brief=f"RE-TEST {sha}: PASS\n"), "has no RE-TEST")
        assert not write(fix, qa=f"RE-TEST {sha}: PASS\n"), ("P197: re-test in ## QA", found(r))
        # PS10: a FIX line is checked against the commit of its own entry (the nearest COMMIT: line above it), so a
        # first build that failed QA on purpose does not need a passing RE-TEST when a later fix entry passed
        fixb = "1a2b3c4"
        entry2 = f'\n### Fix entry\nCOMMIT: {fixb}\nMODEL: x (Developer session)\nFIX: B1.\nRED WITHOUT FIX: {fixb}: "AssertionError: 1 != 2"\n'
        assert not [x for x in write(good + entry2, qa=f"RE-TEST {fixb}: PASS\n") if "has no RE-TEST" in x], ("PS10: own commit passed", found(r))
        warns(write(good + entry2, qa=f"RE-TEST {sha}: PASS\n"), f"FIX in {n} but its ## QA section has no RE-TEST {fixb}: PASS")
        warns(write(fix + entry2, qa=f"RE-TEST {fixb}: PASS\n"), f"FIX in {n} but its ## QA section has no RE-TEST {sha[:7]}: PASS")
        warns(write(good + "FIX: B1.\n", qa=""), f"FIX in {n} but its ## QA section has no RE-TEST {sha[:7]}: PASS")
        for head in ("## QA fix", "## Audit fix T1"):  # a builder's own heading under ## Result stays part of it
            warns(write(f"{good}\n{head}\n\nFIX: B1.\n"), f"FIX in {n} but its ## QA section has no RE-TEST {sha[:7]}: PASS")
        # card 902: a FIX line with no COMMIT above it under its own heading is re-tested on the COMMIT below it
        under = f"{good}\n## Result (audit fix T1)\nFIX: T1\nDEVIATIONS: none\nCOMMIT: {fixb}\n"
        got = [x for x in write(under, qa=f"RE-TEST {fixb}: PASS\n") if "has no RE-TEST" in x]
        assert not got, ("card 902: the re-test names the fix commit", got)
        warns(write(under, qa=f"RE-TEST {sha}: PASS\n"), f"FIX in {n} but its ## QA section has no RE-TEST {fixb}: PASS")
        warns(write(under, qa=""), f"FIX in {n} but its ## QA section has no RE-TEST {fixb}: PASS")
        newer = under + "COMMIT: 5e6f7a8\n"  # of two below, the newest is last
        warns(write(newer, qa=f"RE-TEST {fixb}: PASS\n"), "has no RE-TEST 5e6f7a8: PASS")
        own = f"{good}\n### Fix\nCOMMIT: {fixb}\nFIX: B1.\nCOMMIT: 5e6f7a8\n"  # one above under the heading wins
        warns(write(own, qa="RE-TEST 5e6f7a8: PASS\n"), f"has no RE-TEST {fixb}: PASS")
        # PS19: a FAIL superseded by a later fix commit that passed counts as re-tested; nothing less does
        sup = f"QA: FAIL\nRE-TEST {sha}: FAIL\nSUPERSEDED {sha}: fixed by {fixb}\n"
        gone = f"FIX in {n} but its ## QA section has no RE-TEST {sha[:7]}: PASS"
        fixa = good + "FIX: B1.\n"
        assert not [x for x in write(fixa + entry2, qa=sup + f"RE-TEST {fixb}: PASS\n") if "has no RE-TEST" in x], ("PS19: superseded", found(r))
        warns(write(fixa + entry2, qa=f"QA: FAIL\nSUPERSEDED {sha}: x\nRE-TEST {fixb}: PASS\n"), gone)
        warns(write(fixa + entry2, qa=sup), gone)
        warns(write(fixa + entry2, qa=sup + f"RE-TEST {fixb}: FAIL\n"), gone)
        warns(write(fixa, qa=sup), gone)
        warns(write(entry2.lstrip() + fixa, qa=sup + f"RE-TEST {fixb}: PASS\n"), gone)  # the passing commit is the earlier one
        # card 888: a cited file that is neither in the record's folder nor tracked is named, and it stops nothing
        inside, kept = t / "shot.png", r / "x" / "a.py"
        lost = ["D:/nowhere/run.log", "D:/no where/shot one.png", "/tmp/x/dump.txt"]
        probs = write(good + f"VERIFY: check -> exit 0 ({lost[0]}), `{lost[1]}` and {lost[2]}\n")
        warns(probs, "cites a file outside its record folder", *lost)
        fine = f"VERIFY: `{inside.as_posix()}` `{inside}` `{kept.as_posix()}` https://a.example/b.png x/a.py `python tool.py`\n"
        assert not [x for x in write(good + fine) if "cites a file outside" in x], ("card 888", found(r))
        said = 'OWNER ANSWERS: "Use red now."\n'
        warns(write(good + said, brief=said), "owner answer not in")
        assert not write(good + said, words='- "Use red now."\n'), ("P197: ## Owner words", found(r))
        assert not write(good), ("P197: a good record passes", found(r))
        got = write()
        assert len(got) == 1 and "named in no result" in got[0], ("P197: empty sections are not judged", got)
        rule = commit("agents/qa.md", "rule\n")
        warns(write(qa=f"COMMIT: {sha}\n"), "named in no result")
        assert not any("named in no" in x for x in write(f"COMMIT: {sha}, {rule}\n")), "P197: named in ## Result"
        assert not any("named in no" in x for x in write(audit=f"## Result (follow-up)\n\nCOMMIT: {sha}, {rule}\n")), \
            "P197: named in a later ## Result block"
        # the layout: every heading, nothing above the first (P197)
        for body, want in ((RECORD_SKELETON.replace("## QA\n", ""), "no `## QA` heading"),
                           ("COMMIT: x\n" + RECORD_SKELETON, "above its first heading")):
            rec.write_text(body, encoding="utf-8")
            g("add", "-f", n)
            warns(found(r), want)
        rec.write_text(RECORD_SKELETON, encoding="utf-8")
        g("add", "-f", n)
        assert not [x for x in found(r) if n in x], ("P197: a new record", found(r))
        # a QA section that cites an uncommitted browser pass (P197)
        (t / "browser-pass.md").write_text("SCREENSHOTS: `a.png`\n", encoding="utf-8")
        warns(write(good, qa="See browser-pass.md.\n"), "which has uncommitted changes")
        (t / "browser-pass.md").unlink()
        # an audit brief under ## Audit: its own record and each record it names (P197)
        bare = f"COMMIT: {sha}, {rule}\nRED WITHOUT FIX: two tests failed.\n"
        got = write(bare, audit="Audit P1 and record-P9.md; record-P1/2/3 too.\n")
        warns(got, "record-P1.md has no GATEWAY line (audit brief",
              "record-P9.md, which is untracked or missing", "shortens a result file name (record-P1/2/3)")
        got = write(good.replace(sha, f"{sha}, {rule}").replace("x/a.py", "x/a.py, agents/qa.md"),
                    audit="VERDICT: PASS\nCHECKLIST: record-P9.md was read\n")
        assert not any("audit brief" in x for x in got), ("P197: the report is not a brief", got)
        # the task board: a section gaining its result or verdict (P197)
        write()
        g("commit", "-qm", "p1", "-o", n, env=env)
        board = t / "tasks.md"
        for row, kw, refused in (("| 1 | piece P1 | result open, QA open, audit open |", {}, False),
                                 ("| 1 | piece P1 | result open |", {"result": good}, True),
                                 ("| 1 | piece P1 | QA open |", {"result": good}, False),
                                 ("| 1 | piece P1 | QA open |", {"qa": "QA: PASS\n"}, True),
                                 ("| 1 | piece P1 | audit open |", {"audit": "Audit P1.\n"}, False),
                                 ("| 1 | piece P1 | audit open |", {"audit": "VERDICT: PASS\n"}, True),
                                 ("| 1 | audit-P1 open |", {"audit": "VERDICT: FAIL\n"}, True)):
            board.write_text(row + "\n", encoding="utf-8")
            g("add", "-f", ".handoff/t1/tasks.md")
            got = [x for x in write(**kw) if "still shows it open" in x]
            assert bool(got) == refused, ("P197: board", row, kw, got)
        # a second QA or audit verdict in a record already holding one (qa-P197 B1)
        write(qa="QA: FAIL\n", audit="VERDICT: FAIL\n")
        g("add", "-f", n)
        g("commit", "-qm", "p1 fail", "-o", n, env=env)
        for row, kw in (("| 1 | piece P1 | QA open |", {"qa": "QA: FAIL\nQA: PASS\n", "audit": "VERDICT: FAIL\n"}),
                        ("| 1 | piece P1 | QA open |", {"qa": f"QA: FAIL\nRE-TEST {sha}: PASS\n", "audit": "VERDICT: FAIL\n"}),
                        ("| 1 | piece P1 | audit open |", {"qa": "QA: FAIL\n", "audit": "VERDICT: FAIL\nVERDICT: PASS\n"}),
                        ("| 1 | audit-P1 open |", {"qa": "QA: FAIL\n", "audit": "VERDICT: FAIL\nVERDICT: PASS\n"}),
                        # a verdict changed in place, or the same one written again (qa-P197 B3)
                        ("| 1 | piece P1 | QA open |", {"qa": "QA: PASS\n", "audit": "VERDICT: FAIL\n"}),
                        ("| 1 | piece P1 | audit open |", {"qa": "QA: FAIL\n", "audit": "VERDICT: PASS\n"}),
                        ("| 1 | piece P1 | QA open |", {"qa": "QA: FAIL\nQA: FAIL\n", "audit": "VERDICT: FAIL\n"})):
            board.write_text(row + "\n", encoding="utf-8")
            g("add", "-f", ".handoff/t1/tasks.md")
            got = [x for x in write(**kw) if "still shows it open" in x]
            assert got, ("qa-P197 B1: a second verdict is refused while the board shows it open", row, kw)
        board.write_text("| 1 | piece P1 | QA open, audit open |\n", encoding="utf-8")
        g("add", "-f", ".handoff/t1/tasks.md")
        got = [x for x in write(qa="QA: FAIL\n", audit="VERDICT: FAIL\n") if "still shows it open" in x]
        assert not got, ("qa-P197 B1: no new verdict, nothing refused", got)
        g("rm", "-qf", "--cached", ".handoff/t1/tasks.md")
        # P70: a piece named in ## Owner words is one the records title names
        write(words="- P7: yes\n", result="P8 only in the result\n")
        got = piece_problems(r, "Team records: P1")
        assert len(got) == 1 and "carries P7 lines" in got[0], ("P197: owner words", got)
        assert not MADE_UP_OK.search(".handoff/20261214-000000-a/record-P1.md"), "P197: owner words, no made-up values"
        assert record_kind(Path("t1/record-P1.md")) == "record"
        # turn new names the record for the piece, so the task-board check sees it (P197)
        u = r / "u"
        u.mkdir()
        subprocess.run(["git", "-C", str(u), "init", "-q"], check=True)

        def turn(*a):
            return subprocess.run([sys.executable, __file__, "turn", "new", *a], cwd=u, capture_output=True, text=True)

        p = turn("demo task", "P7")
        assert p.returncode == 0, "P197: turn new takes the piece id"
        d = Path(p.stdout.strip())
        rec7 = d / "record-P7.md"
        rec7.write_text(rec7.read_text(encoding="utf-8").replace("## QA\n", "## QA\nQA: PASS\n"), encoding="utf-8")
        (d / "tasks.md").write_text("| 1 | P7 | QA open |\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(u), "add", "-f", ".handoff"], check=True)
        assert any("still shows it open" in x for x in found(u)), ("P197: the board sees it", found(u))
        d = Path(turn("no piece yet").stdout.strip())
        assert d.is_dir() and not list(d.iterdir()), "P197: no record under a name no board row has"
        # the four checks that read ## Result and ## Audit the same way as a result file (P197)
        tst = commit("x/b.py", "assert (1 == 1)\n")
        mid = f"COMMIT: {tst}\nMODEL: x (Developer session)\nGATEWAY: none: not delegable (running tests)\nFILES: x/b.py.\n"
        warns(write(mid + na), "no proof for the change")  # tests added, "not applicable" claimed (P149, P178, P197)
        warns(write(mid + 'RED WITHOUT FIX: "AssertionError: 1 != 2"\n'), "RED WITHOUT FIX names no commit")
        mem = r / ".handoff" / "memory" / "agent-memory.jsonl"  # a setup change's memory entry quotes the owner (P197)
        mem.parent.mkdir(parents=True, exist_ok=True)
        mem.write_text('{"id": "M0009", "kind": "setup-change", "text": "owner: \\"Keep it.\\""}\n', encoding="utf-8")
        g("add", "-f", ".handoff/memory/agent-memory.jsonl")
        said = 'OWNER ANSWERS: "Use red now."\n'
        warns(write(good + "MEMORY: M0009\n" + said, words='- "Use red now."\n'),
              "owner answer not quoted in a setup-change memory entry")
        (r / "design").mkdir(exist_ok=True)  # an untracked design brief the audited record names (P197)
        (r / "design" / "y-brief.md").write_text("x\n", encoding="utf-8")
        warns(write(good + "From design/y-brief.md.\n", audit="Audit record-P1.md.\n"), "git does not track")


def unnamed_commit_selftest() -> None:
    import os
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        r = Path(tmp)
        git = ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@t"]

        def commit(path: str) -> str:
            (r / path).parent.mkdir(parents=True, exist_ok=True)
            (r / path).write_text(path + "\n", encoding="utf-8")
            subprocess.run(git + ["add", path], check=True)
            env = dict(os.environ, GIT_COMMITTER_DATE="2030-01-01T00:00:00+00:00")
            subprocess.run(git + ["commit", "-qm", "x"], check=True, env=env)
            return run_git(r, "rev-parse", "HEAD").strip()

        subprocess.run(git + ["init", "-q"], check=True)
        commit("a.txt")
        assert unnamed_commit_problems(r) == [], "no remote: nothing asked"
        subprocess.run(git + ["update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
        commit("design/brief.md")
        assert unnamed_commit_problems(r) == [], "design only"
        sha = commit("b.txt")
        got = found(r)  # PS22: dated 2030 or a day old, it only warns
        assert len(got) == 1 and got[0].startswith("warning: ") and sha[:7] in got[0], got
        (r / ".handoff" / "t1").mkdir(parents=True)
        (r / ".handoff" / "t1" / "result-P1.md").write_text(f"COMMIT: {sha[:7]}\n", encoding="utf-8")
        subprocess.run(git + ["add", ".handoff"], check=True)
        assert unnamed_commit_problems(r) == [], "named in a staged result file"
        (r / "x.txt").write_text("x\n", encoding="utf-8")
        staged = run_git(r, "diff", "--cached", "--name-only")
        assert "outside .handoff/: x.txt" in scratch_problems(r, ["x.txt"]), "an unstaged file is checked (P191)"
        assert run_git(r, "diff", "--cached", "--name-only") == staged, "the real index is left alone"


def commit_problems(r: Path) -> list:
    global _ONCE
    _ONCE = {}
    WARNINGS.clear()  # P203: only this run's warnings are printed
    try:
        return staged_problems(r)
    finally:
        _ONCE = None


def found(r: Path) -> list:
    """The selftests' view of one check: the stops, then the `warning:` lines (PS22)."""
    return commit_problems(r) + WARNINGS


def owner_hint(r: Path, path: str) -> str:
    """PS34: whose file a stop is about, when it can be known: a checkpoint is its session's own, a turn folder is named
    by the checkpoints that mention it. Empty otherwise, so the stop line stays as it was."""
    p = Path(path).parts
    if len(p) < 3 or p[0] != ".handoff":
        return ""
    if p[1] == "checkpoints":
        return f" (session checkpoint: {Path(p[-1]).stem})"
    names = sorted(f.stem for f in (r / ".handoff" / "checkpoints").glob("*.md") if p[1] in f.read_text(encoding="utf-8", errors="replace"))
    return f" (named in checkpoint: {', '.join(names[:3])})" if names else ""


def open_card(r: Path, name: str) -> str:
    """PS22: the number of a record's card when a task board still has it open and none has it done, else "". The
    record's name starts with the number; every turn folder's board is read, as staged."""
    m = re.match(r"(?:release-|row|card)?(\d+)", RECORD_NAME.match(name)[2])
    if not m:
        return ""
    hub = hub_module()
    done = set()
    for board in r.glob(".handoff/*/tasks.md"):
        for head, cells in board_table_rows(hub, staged_text(r, board.relative_to(r).as_posix())):
            row = dict(zip(head, cells))
            if row.get("#") == m[1]:
                done.add(hub.stage_col(row.get("stage", ""))[0] == "done")
    return m[1] if done == {False} else ""


def results(text: str, name: str) -> collections.Counter:
    """PS22: a record's QA and audit results, counted: its verdicts and each RE-TEST <commit> line, as record_verdicts
    drops a passing one inside a failed run."""
    return collections.Counter(
        [(k, v, tuple(i or ())) for k, v, i in record_verdicts(text, name)]
        + [m[0] for m in map(VERDICT.match, text.splitlines()) if m and m[2] and COMMIT_ID.search(m[3])])


def recommit_problems(r: Path, names: list) -> list:
    """PS22: a save with no new result is still early (owner, 2026-12-26, PS22). Here it warns while the record's card
    is open. A verdict or RE-TEST line a record's HEAD copy does not hold is a new result, and one
    in any of a card's records in this save covers them all; a card not found on any board says nothing (PS22)."""
    idle, covered = [], set()
    for n in filter(RECORD_NAME.match, names):
        now, was = (results(t, Path(n).name)
                    for t in (staged_text(r, n), run_git(r, "show", f"HEAD:{n}", check=False)))
        if now - was:
            covered.add(open_card(r, n))
        else:
            idle.append(n)
    out = []
    for n in idle:
        if (card := open_card(r, n)) and card not in covered:
            out.append(f"{n} is saved with no new QA or audit result while its card {card} is still open: a record is "
                       "saved after a QA or audit result, or at close (PS22)")
    return out


# Card 888: a file a record cites by an absolute path, outside its own folder and not tracked, can vanish with the proof.
# shortcut: relative paths are not read, and an unquoted path with a space in it is missed.
ABS_START = r"(?:[A-Za-z]:[\\/]|/[a-z]/|/tmp/|~[\\/])"
CITED = re.compile(rf"(?<![\w/\\])(?:(?<=[`\"]){ABS_START}[^`\"\n*?<>|]*?\.\w{{1,8}}(?=[`\"])"
                   rf"|{ABS_START}[^\s`\"'<>|()*?,;]*\.\w{{1,8}}(?![\w\\/]))")


def outside_problems(r: Path, diff: str) -> list:
    """Each record whose added lines cite such a file, with the files named; a warning, never a stop (card 888)."""
    cited = {}
    for name, line in added_by_file(diff):
        if RECORD_NAME.match(name):
            cited.setdefault(name, []).extend(CITED.findall(line))

    def kept(cite: str, folder: Path) -> bool:
        if os.name == "nt":
            cite = re.sub(r"^/([a-z])/", r"\1:/", cite)
        path = Path(os.path.expanduser(cite)).resolve()
        if path.is_relative_to(folder):
            return True
        return any(path.is_relative_to(top) and tracked(top, str(path.relative_to(top)))
                   for top in (repo.resolve() for repo in repos(r)))

    out = []
    for name, paths in cited.items():
        folder = (r / name).parent.resolve()
        lost = [x for x in dict.fromkeys(paths) if not kept(x, folder)]
        if lost:
            more = f" and {len(lost) - 3} more" if len(lost) > 3 else ""
            out.append(f"{name} cites a file outside its record folder: {', '.join(lost[:3])}{more}; keep the proof "
                       "beside the record, or write what it showed (card 888)")
    return out


def staged_problems(r: Path) -> list:
    """What stops a records commit (PS22): names outside .handoff/, blocked names, secret shapes,
    and the board stops of board_hold_problems (two of them owner, 2026-12-24, PS59; the name, PS76; the question, M0899; a lost part, card 985).
    Every other rule goes to WARNINGS, which are printed and stop nothing."""
    git = ["git", "-C", str(r)]
    names = subprocess.run(git + ["diff", "--cached", "--name-only"], capture_output=True, text=True).stdout.splitlines()
    out = []
    for n in filter(None, names):
        if not n.startswith(".handoff/"):
            out.append(f"outside .handoff/: {n}")
        elif BLOCKED_STAGED.search(n):
            out.append(f"blocked name: {n}{owner_hint(r, n)}")
    diff = run_git(r, "diff", "--cached", "-U0", check=False)
    hints = []
    for fname, at in shaped_lines(r, 0, "-U0", hints=hints).items():
        out.append(f"secret shape in {fname}{owner_hint(r, fname)}: {at}")  # the value itself is never printed
    names = [n for n in names if n]
    stops, soft = [], record_problems(r, names)
    soft += layout_problems(r, names) + red_problems(r, names) + left_out_problems(r) + audit_brief_problems(r, names)
    soft += browser_check_problems(r, names) + board_open_problems(r, diff)
    soft += unnamed_commit_problems(r) + recommit_problems(r, names) + outside_problems(r, diff)
    for n in filter(BOARD_FILE.match, names):
        old, new = (run_git(r, "show", f"{at}:{n}", check=False) for at in ("HEAD", ""))
        if not old and run_git(r, "ls-tree", "HEAD", "--", n, check=False):
            soft.append(f"{n}: the saved board could not be read, so its part lines were not checked (card 985)")
        held, unchecked = board_hold_problems(r, old, new)
        stops, soft = stops + held, soft + unchecked
    WARNINGS.extend(f"warning: {x}" for x in sorted(set(soft)))
    WARNINGS.extend(hints)  # card 990: printed with the stop
    out += stops
    return sorted(set(out))


STATE = r"(?:open|pending|queued)\b"
GAP = r"[\s:\-]+(?:(?!(?:pass|fail|done)\b)\w+\s+){0,2}"  # up to two words between, none of them a result word (P139)
BOARD_OPEN = {"qa": re.compile(rf"\bQA{GAP}{STATE}|\bwaits? for QA\b", re.I),
              "result": re.compile(rf"\bresult{GAP}{STATE}|\bwaits? for (the )?result\b", re.I),
              "audit": re.compile(rf"\baudit(?:-[\w-]+)?{GAP}{STATE}|\bwaits? for audit\b", re.I)}


# P190: a small change's combined record holds its QA and audit verdicts as sections of result-<piece>.md
SECTION_QA = r"(?:#+[ \t]*QA\b|QA:[ \t]*(?:PASS|FAIL)\b)"
SECTION_AUDIT = r"(?:#+[ \t]*AUDIT\b|AUDIT:?[ \t]*$|VERDICT:[ \t]*(?:PASS|FAIL)\b)"


# P197: one record file per change; each section stands in for the separate file it replaces
SECTIONS = ("Owner words", "Brief", "Result", "QA", "Audit")
SECTION_HEAD = re.compile(rf"(?m)^##[ \t]+({'|'.join(SECTIONS)})[ \t\r]*$")
# a later round's block, such as "## Result (follow-up)" or "## QA (re-test)", also counts for that section
LATER_HEAD = re.compile(r"##[ \t]+(Result|QA)\b")
# a later round's instructions, such as "## Round 2 brief (QA's B1)"; not "## Result (round 2 brief)" or
# "## Deviations from the brief" (only tool_lines asks)
BRIEF_HEAD = re.compile(r"(?i)##[ \t]+(?:(?!\b(?:results?|qa|audit|owner|the|from|of|to|in|after|against|per|with)\b)[^(\[\n])*?"
                        r"\bbrief\b(?![^(\[\n]*\bresults?\b)")
BLOCK_START = re.compile(r"(?m)^(?=##[ \t])")
RECORD_SKELETON = "".join(f"## {name}\n\n" for name in SECTIONS)
RECORD_NAME = re.compile(r"(\.handoff/.+/)record-([^/]+)\.md$")
VERDICT_LINE = re.compile(r"(?m)^[ \t*#]*(?:AUDIT[ \t:*]*)?VERDICT\b")  # where an audit's report starts (P197)
# a QA round's verdict in ## QA: a QA heading or verdict line, or a RE-TEST verdict (qa-P197 B1)
QA_VERDICT = re.compile(rf"(?m)^[ \t*]*(?:{SECTION_QA}|RE-TEST\b[^\n]*?:[ \t]*(?:PASS|FAIL)\b)")


def sections(text: str) -> dict:
    """The sections of a one-file record, stripped; "" for one that is empty or missing (P197). Every "## " block stays
    in the section whose bare heading it stands under; a later Result or QA block is read in its own section as well."""
    out = dict.fromkeys(SECTIONS, "")
    host = None
    for block in BLOCK_START.split(text):
        exact = SECTION_HEAD.match(block)
        if exact:
            host, block = exact[1], "\n" + block[exact.end():]
        later = LATER_HEAD.match(block)
        if host:
            out[host] += block
        if later and later[1] != host:  # a blank line first, so no field value runs on
            out[later[1]] += "\n\n" + block
    return {name: body.strip() for name, body in out.items()}


def built_text(r: Path, n: str) -> str:
    """A result file's text, or the ## Result section of a one-file record (P197)."""
    text = staged_text(r, n)
    return sections(text)["Result"] if RECORD_NAME.match(n) else text


def layout_problems(r: Path, names: list) -> list:
    """P197: a one-file record holds every heading, and no text above the first one, which no check would read."""
    out = []
    for n in names:
        text = staged_text(r, n) if RECORD_NAME.match(n) else ""
        if not text:
            continue
        parts = SECTION_HEAD.split(text)
        out += [f"{n} has no `## {s}` heading: a record has " + ", ".join(f"## {x}" for x in SECTIONS)
                for s in SECTIONS if s not in parts[1::2]]
        if any(x.strip() and not x.startswith("#") for x in parts[0].splitlines()):
            out.append(f"{n} has text above its first heading, which no check reads: move it under a heading")
    return out


def board_open_problems(r: Path, diff: str) -> list:
    """P139: a records commit warns while a task-board row still shows an item open; it is checked when the
    commit adds a QA, result or audit file and the turn folder's tasks.md row naming that piece uses one of these
    phrases only (P139)."""
    out = []
    added = subprocess.run(["git", "-C", str(r), "diff", "--cached", "--name-only", "--diff-filter=A"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.splitlines()
    found = []  # (file, turn folder, kind, the name its board row uses)
    for n in added:
        m = re.match(r"(\.handoff/.+/)(qa|result|audit)-([^/]+)\.md$", n)
        if m:  # P139: an audit row names audit-<x>
            found.append((n, m.group(1), m.group(2), f"audit-{m.group(3)}" if m.group(2) == "audit" else m.group(3)))
    for f, line in added_by_file(diff):
        m = re.match(r"(\.handoff/.+/)result-([^/]+)\.md$", f)
        for kind, section in (("qa", SECTION_QA), ("audit", SECTION_AUDIT)):
            if m and re.match(section, line[1:]):
                found.append((f, m.group(1), kind, m.group(2)))
    for n in dict.fromkeys(f for f, _ in added_by_file(diff)):  # P197: a section gaining its result or verdict
        m = RECORD_NAME.match(n)
        if not m:
            continue
        folder, piece = m.groups()
        new, old = sections(staged_text(r, n)), sections(run_git(r, "show", f"HEAD:{n}", check=False))
        found += [(n, folder, "result", piece)] if new["Result"] and not old["Result"] else []
        # a second QA round or verdict counts as the first did, as a combined result file's would (qa-P197 B1)
        # a verdict line added or changed in place counts, not only one more of them (qa-P197 B3)
        def fresh(rx, name):
            lines = [collections.Counter(x.strip() for x in part[name].splitlines() if rx.match(x)) for part in (new, old)]
            return lines[0] - lines[1]
        if (new["QA"] and not old["QA"]) or fresh(QA_VERDICT, "QA"):
            found.append((n, folder, "qa", piece))
        if fresh(VERDICT_LINE, "Audit"):
            found += [(n, folder, "audit", piece), (n, folder, "audit", f"audit-{piece}")]
    for n, folder, kind, name in dict.fromkeys(found):
        piece = re.compile(rf"(?<![\w-]){re.escape(name)}(?![\w-])")
        for row in staged_text(r, folder + "tasks.md").splitlines():
            if row.startswith("|") and piece.search(row) and BOARD_OPEN[kind].search(row):
                out.append(f"{folder}tasks.md row for {name} still shows it open, but this commit adds {n}: "
                           "update the row in this commit")
    return out


@functools.lru_cache(maxsize=None)
def hub_module():
    """hub.py, for the board's own reading of a row (PS59)."""
    path = Path(__file__).resolve().parents[2] / "team-hub" / "scripts" / "hub.py"
    spec = importlib.util.spec_from_file_location("hub", path)
    hub = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hub)
    return hub


BOARD_FILE = re.compile(r"\.handoff/[^/]+/tasks\.md$")
NOT_QUOTED = r"(?<![`'\"\w])"  # a tag a card only quotes is no tag, as the page's hold.ts reads it (PS59)
# a value that says nobody is no assignment (PS59), nor is the `<session name>` of the line to add (PS76)
NOBODY = r"(?:none|nobody|no one|unassigned|tbd)(?![^\W_])"
# a name starts with a letter or digit, after any marks; a label that is quoted or has another tag right after it names no one (PS76)
ASSIGNED = re.compile(NOT_QUOTED + r"(?-i:Assigned:)(?![`'\"])(?:_|[^\w.;,(<])*(?!" + NOBODY
                      + r"|(?:Hold|Needs you|Waiting for|Assigned):)[^\W_]", re.I)
# a tag ends as the page's hold.ts ends it: a tag it cannot read puts the card on no list (PS59)
TAG_END = r"(?:\s*\([^)]*\))?(?=\s*(?:[.;|]|Needs you:|Assigned:|Waiting for:|$))"
OWNER_HOLD = re.compile(NOT_QUOTED + r"Hold:\s*owner" + TAG_END, re.I)
OWNER_BRACKET = re.compile(NOT_QUOTED + r"Hold:\s*owner\s*\(((?:[^()]|\([^()]*\))*)\)", re.I)
# a question still queued is no wait on the owner yet: its card carries the queued session hold (card 843)
QUEUED_HOLD = re.compile(NOT_QUOTED + r"Hold:\s*session\s+[^.(;|]+?\s*\(question queued\)"
                         r"(?=\s*(?:[.;|]|Needs you:|Assigned:|Waiting for:|$))", re.I)
QUEUED_LINE = re.compile(r"\bNeeds you:\s*queued, not posted", re.I)


def board_table_rows(hub, text: str):
    """(header, cells) for each row of a table whose header has #, Stage and Next; other tables are skipped (PS59)."""
    lines = [hub._cells(x) if x.lstrip().startswith("|") else None for x in text.split("\n")]
    rule = lambda c: bool(c) and all(re.fullmatch(r":?-+:?", x) for x in c)
    head = None
    for i, cells in enumerate(lines):
        if cells is None or rule(cells):
            continue
        if i + 1 < len(lines) and rule(lines[i + 1]):  # a header: the line above a |---| one (PS59)
            low = [x.casefold() for x in cells]
            head = low if {"#", "stage", "next"} <= set(low) else None
        elif head:
            yield head, cells

# the only Next cells that say nothing is left: "none" or "nothing left (to do)", with or without the names; an empty
# cell or a name alone says nothing, whatever the Stage waits on (card 847)
BOARD_NOTHING_LEFT = re.compile(r"(?i)\s*(?:none|nothing(?: is)? left(?: to do)?)\.?\s*(?:Assigned:[^.;:]*\.?)?\s*")


def board_done_keep(hub, row: dict, open_subs: set, counts: dict):
    """Why a row the board shows in Live / Done stays on it (card 847), or None when it may be archived. A false keep is fine."""
    stage = row["stage"]
    parts = hub.stage_parts(stage)
    now = parts[0]  # the history after "Was:" never proves a card finished
    moved = hub.stage_move(stage)[2]
    said = hub.UNAUDITED.sub(" ", now)  # a clause with not, once, until, before and the like proves nothing
    if not moved and (hub.stage_col(said)[0] != "done" or re.search(r"\b(?:queued|sent to|off hold)\b", now, re.I)
                      or stage.endswith("\u2026") and len(parts) == 1):
        return "its current stage does not say done"
    nxt = hub.stage_parts(row["next"] or "")[0]
    if ("held" in row["tags"] or row.get("waiting") or hub.READY_HELD.search(now)
            or re.search(r"\b(?:awaiting|store review|to follow|owed)\b", now, re.I)):  # whatever Next says (card 847)
        return "held or waiting"
    # P<n> names a part of a card; hub.PARTIAL knows only S<n>
    if hub.PARTIAL.search(now) or hub.DEPENDS.search(now) or not moved and re.search(r"\bP[0-9]+\b", now):
        return "names unfinished work"
    if not BOARD_NOTHING_LEFT.fullmatch(nxt):
        return "its Next does not say nothing is left"
    if row["n"] in open_subs:
        return "has an open subtask"
    if counts[row["n"]] > 1:
        return "its number is on more than one row"
    return None if row["move"] else "its row cannot be moved safely"


def board_numbers(data: bytes) -> set:
    """Card numbers in the first cell of any table line; no row limit, unlike the page's reading."""
    return {m.decode("ascii") for m in re.findall(rb"(?m)^[ \t]*\|[ \t]*([0-9]{1,6}[a-z]?)[ \t]*\|", data)}


def board_next(root: Path) -> int:
    """One above every card number on any board or archive of .handoff, so an archived number is never used again."""
    used = [0]
    for f in (root / ".handoff").glob("*/tasks*.md"):
        data = f.read_bytes()
        used += [int(re.match(r"[0-9]+", n)[0]) for n in board_numbers(data)]
        used += [int(n) for n in re.findall(rb"(?m)(?:^- \[[ x]\] #|\bwas #)([0-9]{1,6})", data)]
    return max(used) + 1


def board_plan(hub, raw: bytes, old: bytes) -> tuple:
    """(new board, new archive, moved numbers, kept) from the two files' bytes; dies unless every line is proven to be
    where it belongs."""
    text = raw.decode("utf-8")
    lines = raw.split(b"\n")
    rows = hub.parse_kanban(text)[1]
    counts = collections.Counter(r["n"] for r in rows)
    subs = [(i, m) for i, m in enumerate(map(hub.SUB_RE.fullmatch, text.split("\n"))) if m]
    open_subs = {m[2] for _, m in subs if m[1] == " "}
    cells = lambda i: [c.casefold() for c in hub._cells(lines[i].decode("utf-8"))]

    def header(i: int) -> int:
        while not {"piece", "stage"} <= set(cells(i)):
            i -= 1
        return i

    move, kept = [], []
    for r in rows:
        if r["col"] == "done" and r["n"]:
            why = board_done_keep(hub, r, open_subs, counts)
            head = cells(header(r["line"]))
            if not why and (len(cells(r["line"])) != len(head) or "next" not in head):  # else Next can read as empty
                why = "its cells do not match its table's header"
            if why:
                kept.append((r["n"], why))
            else:
                move.append(r)
    nums = [r["n"] for r in move]
    sub_lines = [i for i, m in subs if m[2] in nums]
    gone = {r["line"] for r in move} | set(sub_lines)
    have = collections.Counter(old.split(b"\n"))  # a line a stopped run already wrote is not written twice

    def fresh(i: int) -> bool:
        if have[lines[i]]:
            have[lines[i]] -= 1
            return False
        return True

    add, tables = [], {}
    for r in move:
        if fresh(r["line"]):
            tables.setdefault(header(r["line"]), []).append(lines[r["line"]])
    for h, block in tables.items():
        eol = b"\r" if lines[h].endswith(b"\r") else b""
        rule = [lines[h + 1]] if set(lines[h + 1].strip()) <= set(b"|-: ") else []
        add += [eol, lines[h], *rule, *block]
    moved_subs = [lines[i] for i in sub_lines if fresh(i)]
    if moved_subs:
        eol = b"\r" if moved_subs[0].endswith(b"\r") else b""
        add += [eol, b"## Subtasks" + eol, *moved_subs]
    new_arch = old + (b"\n" if add and old and not old.endswith(b"\n") else b"") + b"".join(x + b"\n" for x in add)
    new_board = b"\n".join(x for i, x in enumerate(lines) if i not in gone)
    taken = collections.Counter(lines[i] for i in gone)
    left = {r["n"] for r in hub.parse_kanban(new_board.decode("utf-8"))[1] if r["n"]}
    both = sorted(left & board_numbers(new_arch))
    if both:
        sys.exit("STOP: nothing written; card number(s) on the board and in the archive: " + ", ".join("#" + n for n in both)
                 + ". Keep one row of each (a reopened card leaves the archive), or give the newer card a new number.")
    if (collections.Counter(new_board.split(b"\n")) + taken != collections.Counter(lines)
            or taken - collections.Counter(new_arch.split(b"\n")) or not new_arch.startswith(old)
            or {r["n"] for r in rows if r["n"]} - left - board_numbers(new_arch)):
        sys.exit("STOP: nothing written; the check that every line is in exactly one of the two files failed")
    return new_board, new_arch, nums, kept


def board_archive(a) -> None:
    """Move finished cards from the board to tasks-archive.md beside it (card 847). A dry run unless --write."""
    root = Path(a.repo).resolve()
    hub = hub_module()
    found = hub.board_path(str(root))
    if not found:
        sys.exit("STOP: no board (the Tech Lead checkpoint names no turn folder with a tasks.md)")
    board = Path(found)
    arch = board.with_name("tasks-archive.md")
    if arch.is_symlink() or arch.exists() and not arch.is_file():
        sys.exit("STOP: the archive beside the board is not a plain file")
    read = lambda p: p.read_bytes() if p.exists() else b""
    raw, existed, old = board.read_bytes(), arch.exists(), read(arch)
    new_board, new_arch, nums, kept = board_plan(hub, raw, old)
    for n, why in kept:
        print(f"kept #{n}: {why}")
    print(f"{'move' if a.write else 'would move'} {len(nums)} card(s): {', '.join('#' + n for n in nums) or 'none'}")
    print(f"next free card number: {board_next(root)}")
    if not a.write:
        print("dry run: nothing written; add --write")
        return
    if not nums:
        return
    dirty = subprocess.run(["git", "-C", str(board.parent), "status", "--porcelain", "--", board.name],
                           capture_output=True, text=True)
    if dirty.returncode == 0 and dirty.stdout.strip():  # the board's git history keeps each card's dates
        sys.exit("STOP: nothing written; the board has uncommitted changes, run records-commit on it first")
    put = lambda p, data, was: hub.replace_file(str(p), data, f"{p}.{os.urandom(4).hex()}.tmp", like=str(board),
                                                still=lambda: read(p) == was)
    if not put(arch, new_arch, old):
        sys.exit("STOP: nothing written; the archive changed or could not be written")
    if not put(board, new_board, raw):  # the board stays as it is, so the archive goes back too
        if existed:
            put(arch, old, new_arch)
        else:
            arch.unlink()
        sys.exit("STOP: nothing moved; the board changed or could not be written, run again")
    if board.read_bytes() != new_board or arch.read_bytes() != new_arch:
        sys.exit("STOP: a file changed right after writing; compare both with git before going on")
    print(f"written and read back; commit both: team.py git records-commit {board.relative_to(root).as_posix()} "
          f"{arch.relative_to(root).as_posix()} -m \"Team records: finished cards archived\"")


def board_archive_selftest() -> None:
    """Invented boards only."""
    import contextlib
    import io
    import tempfile
    hub = hub_module()
    head = "| # | Piece | Stage | Next |\r\n|---|---|---|---|\r\n"
    row = lambda n, stage, nxt="Assigned: Builder": f"| {n} | piece {n} | {stage} | {nxt} |\r\n"
    done = "card moved to Live / Done in Claudia 2030-01-01"
    for stage, col, kept in (("reopened. Was: built; " + done, "qa", True), ("in review; %s Was: built" % done, "done", False),
                             ("live (was: built) " + "x " * 4000, "done", True)):  # (card 863) an old move, a new one, a cut cell
        got = hub.parse_kanban(head + row(1, stage, "None. Assigned: Builder"))[1][0]
        assert (got["col"], bool(board_done_keep(hub, got, set(), {"1": 1}))) == (col, kept), ("card 863", stage[:80], got["col"])
    waits = ("live, on hold", "live on web; iOS held by the store", "live; awaiting owner", "web live; iOS in store review",
             "live; Android to follow", "pushed; audit owed")  # (card 847) each stays although its Next says "None"
    finished = ("live", "done in abc1234", "live. Was: live, on hold; awaiting owner; in store review; Android to follow; audit owed")
    moves = [x for x in waits + finished if not board_done_keep(hub, hub.parse_kanban(head + row(1, x, "None"))[1][0], set(), {"1": 1})]
    assert moves == list(finished), ("card 847", moves)
    keep = [row(2, "building. Was: live"), row(3, "queued again. Was: done in abc1234, closed"), row(4, "P1 live, P2 not built"),
            row(5, "live. Hold: owner"), row(6, "live"), row(7, "live"), row(7, "live"),
            row(10, "P1 to P3 and P5 are live"), row(11, "queued again by your \"make it live\""),
            row(12, "in the next release, to check once it is pushed"), row(13, "live", "build P5. Assigned: Builder"),
            row(14, "pushed, blocked on the store"), row(15, "live", "still to do: the Android build. Assigned: Builder"),
            row(16, "live", "DevOps: checks it on the site. Assigned: Builder"),
            "| 17 | piece 17 | live |\r\n",  # a short row: its Next would read as empty
            row(18, "live, on hold"), row(19, "live on web; iOS held by the store"), row(20, "live; awaiting owner"),
            row(21, "web live; iOS in store review"), row(22, "live; Android to follow"), row(23, "pushed; audit owed")]
    text = ("# BOARD\r\n\r\n" + head + row(1, "live", "None. Assigned: Builder") + "".join(keep) + "\r\n## Second\r\n\r\n" + head
            + row(9, "in review; card moved to Live / Done in Claudia 2030-01-01", "Nothing left. Assigned: Builder") + "\r\n## Subtasks\r\n"
            + "- [x] #1 ticked (was #40)\r\n- [ ] #6 open\r\n").encode("utf-8")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        turn = root / ".handoff" / "20300101-000000-t"
        turn.mkdir(parents=True)
        (root / ".handoff" / "checkpoints").mkdir()
        (root / ".handoff" / "checkpoints" / "tech-lead.md").write_text(f"Turn folder: .handoff/{turn.name}/\n", encoding="utf-8")
        board, arch = turn / "tasks.md", turn / "tasks-archive.md"
        board.write_bytes(text)
        run = lambda write: board_archive(argparse.Namespace(repo=str(root), write=write))

        def stops(fn) -> str:
            try:
                fn()
            except SystemExit as e:
                return str(e.code)
            raise AssertionError("did not stop")

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            run(False)
        assert board.read_bytes() == text and not arch.exists(), "a dry run wrote"
        assert "would move 2 card(s): #1, #9\n" in out.getvalue(), out.getvalue()
        real = hub.replace_file
        hub.replace_file = lambda path, *a, **k: None if path == str(board) else real(path, *a, **k)
        try:
            with contextlib.redirect_stdout(out):
                assert "nothing moved" in stops(lambda: run(True))
        finally:
            hub.replace_file = real
        assert board.read_bytes() == text and not arch.exists(), "a failed board write left the archive"
        with contextlib.redirect_stdout(out):
            run(True)
        lines, left, gone = text.split(b"\n"), board.read_bytes().split(b"\n"), arch.read_bytes().split(b"\n")
        moved = [x for x in lines if x.startswith((b"| 1 |", b"| 9 |", b"- [x] #1 "))]
        assert left == [x for x in lines if x not in moved] and all(gone.count(x) == 1 for x in moved), "a line is lost or doubled"
        assert [r["n"] for r in hub.parse_kanban(arch.read_text(encoding="utf-8"))[1]] == ["1", "9"]
        first = arch.read_bytes()
        board.write_bytes(text)  # as a run stopped between the two writes leaves them
        with contextlib.redirect_stdout(out):
            run(True)
        assert arch.read_bytes() == first and board.read_bytes().split(b"\n") == left, "a rerun doubled a line"
        with contextlib.redirect_stdout(out):
            run(True)
        assert arch.read_bytes() == first
        board.write_bytes(board.read_bytes() + row(1, "queued").encode("utf-8"))
        assert "#1" in stops(lambda: run(True)) and arch.read_bytes() == first, "a reused number passed"
        older = root / ".handoff" / "20290101-000000-o"
        older.mkdir()
        assert board_next(root) == 41, board_next(root)  # the "(was #40)" that left the board with its card
        (older / "tasks-archive.md").write_bytes((head + row(90, "live")).encode("utf-8"))
        assert board_next(root) == 91, board_next(root)
    print("board selftest ok")


def board_hold_problems(r: Path, old: str, new: str) -> tuple:
    """(stops, warnings) for the open board rows `new` changes. A row that waits on the owner without `Hold: owner` stops,
    and so does a push hold that is not on top of the live version (owner, 2026-12-24, PS59). A row with no name
    in `Assigned:` stops too, and a hold tag does not stand in for the name (PS76). So does a
    sentence that needs the owner's yes, command or answer and shows no question, no queued mark and no reason it is not due (owner, 2026-12-28, M0899). Only the text before ` Was: ` is read.
    And so does a save that loses an open part line, of any card (card 985)."""
    hub = hub_module()
    newest = lambda t: hub.stage_parts(t)[0]

    def unmoved(head, cells):  # the row without Claudia's own move marker, so a move alone is no change (PS59)
        cells = list(cells)
        k = head.index("stage")
        if k < len(cells):
            cells[k] = " ".join(hub.stage_move(cells[k])[:2]).strip()
        return tuple(cells)

    before = {unmoved(h, c) for h, c in board_table_rows(hub, old)}
    stops, soft = [], []
    for head, cells in board_table_rows(hub, new):
        row = dict(zip(head, cells))
        if unmoved(head, cells) in before or hub.stage_col(row.get("stage", ""))[0] == "done":
            continue
        who = f"board row {row.get('#') or '(no number) ' + row.get('piece', '')[:40]}"
        stage, nxt = newest(row.get("stage", "")), newest(row.get("next", ""))
        assigned = any(ASSIGNED.search(newest(c)) for c in cells)
        said = (QUEUED_LINE.sub("", t) if QUEUED_HOLD.search(stage) else t for t in (stage, nxt))
        # the owner can't free it now: such a sentence asks for no `Hold: owner` (M0899)
        due = lambda t: " ".join(s for s in hub.sentences(t) if not (hub.QUEUED_MARK.search(s) or hub.LATER_MARK.search(s)))
        waits = any(hub.WAITS_OWNER.search(due(t)) for t in said) or re.match(r"\s*Owner:", nxt, re.I)
        if waits and not OWNER_HOLD.search(stage):
            stops.append(f"{who} says it waits on the owner but its Stage has no `Hold: owner` tag")
        if not assigned:
            stops.append(f"{who} has no name in `Assigned:`, and a hold tag is not one: add ` Assigned: <session name>` "
                         "at the end of its Next cell, before any ` Was: ` (on hold: the session that watches for the answer)")
        checked = len(stops)
        for bracket in OWNER_BRACKET.findall(stage):
            if not re.search(r"\bpush\b", bracket, re.I):
                continue
            shas = re.findall(r"\b[0-9a-f]{7,40}\b", bracket, re.I)  # any such hex word is read as a commit (PS59)
            if not shas:
                stops.append(f"{who} has a push hold that names no commit: write "
                             "`Hold: owner (push word for <commit>; type it in <session>)`")
            for sha in shas:
                team = hub.team_repo(str(r))
                repo = next((x for x in [r] + ([Path(team)] if team else []) if subprocess.run(
                    ["git", "-C", str(x), "cat-file", "-e", sha + "^{commit}"], capture_output=True).returncode == 0), None)
                if repo is None:
                    stops.append(f"{who}: push hold commit {sha} is unknown in the project and the team repo clone")
                    continue
                ok = lambda *args: subprocess.run(["git", "-C", str(repo), *args], capture_output=True).returncode == 0
                live = "refs/remotes/origin/main"
                if not ok("rev-parse", "--verify", "-q", live):
                    soft.append(f"{who}: no origin/main, so push hold commit {sha} is not checked against the live version")
                elif ok("merge-base", "--is-ancestor", sha, live):
                    stops.append(f"{who}: push hold commit {sha} is already live (in origin/main): take the hold out")
                elif not ok("merge-base", "--is-ancestor", live, sha):
                    stops.append(f"{who}: push hold commit {sha} is not on top of the live version (origin/main)")
        if len(stops) > checked or waits and not OWNER_HOLD.search(stage) or QUEUED_HOLD.search(stage):
            continue  # one stop for one wait (M0899)
        bare = next((words for words, s in hub.owner_waits(stage, nxt)
                     if not any(rx.search(s) for rx in (hub.QUESTION_ID, hub.QUEUED_MARK, hub.LATER_MARK))), None)
        if bare:
            stops.append(f'{who} says "{bare}" but shows no question for it: write in that same sentence the 16-character id of the question, '
                         "`(question queued: <session>)`, `(not due: planning)`, `(not due: only if <condition>)` or "
                         "`(not due: push word in <session>)`")
    try:
        lost, unproven = board_part_problems(hub, r, old, new)
        stops, soft = stops + lost, soft + unproven
    except Exception as e:  # printed only: a fault in this check never stops a save
        soft.append(f"the part lines could not be read ({type(e).__name__}), so they were not checked (card 985)")
    return stops, soft


# what a tick can show beside a commit or a card: a record, or words in quotes (card 985)
# shortcut: any new quoted words pass as the owner's and no commit is looked up; look closer before a tick may stop a save
PART_PROOF = re.compile(r"\brecord-[\w.-]+\.md\b|[\"\u201c][^\"\u201d]+[\"\u201d]")
# the cards a tick names in words, "card 8" or "cards 8, 9 and 10"; a list only after "cards", as "card 8, 9 tiles" names one (card 985)
PART_CARDS = re.compile(r"(?<!\bwas )\bcard(?:s\s+(?:{0}(?:\s*,\s*(?:and\s+)?|\s+and\s+|\s*&\s*))*|\s+){0}".format(r"#?[0-9]{1,6}[a-z]?\b(?!-\d)"), re.I)
# a line handed to another session, "<other session> (from <session>, <date>): <part>" (card 985)
PART_FROM = re.compile(r"^[^:()]+ \(from ([^(),;]+?)(?:[,;]? *\d{4}-[^()]*|[,;][^()]*)?\): ")
PART_COLUMN = re.compile(r"(\W*)Column:\s*Done\b", re.I)  # says "closed", as the page's Column tag for it is no word of the Stage
# a Stage closes its card only when its current part starts with the card's own state, after a date and its source at most, and names nothing
# unfinished; a mixed one closes nothing, as the open line still prints when the card leaves the board (card 985)
PART_SHUT = re.compile(r"\W*(?:\d{4}-\d\d-\d\d\b[^:()]*(?:\((?:[^()]|\([^()]*\))*\)\s*)?:)?\W*(?:done|live|pushed|closed)\b"
                       r"(?!\s+local)(?=\s*(?:$|[^\w\s]|\d{4}-|(?:and|as|at|by|for|in|live|on|since|to|with)\b))", re.I)
PART_UNDONE = re.compile(r"\b(?:still|open|wait(?:s|ing)?|awaiting|store review|to (?:do|follow)|owed|next(?!\s+builds?\b)|queued|sent to|remain(?:s|ing)?|rest|half|needs?|until|local(?:ly)?"
                         r"|in (?:build|work|design|plan|progress|audit|review|QA|test))\b", re.I)
PART_ASK = "(proof: a commit, a record, the new card or the owner's words)"


def board_part_problems(hub, r: Path, old: str, new: str) -> tuple:
    """Card 985, (stops, warnings). A stop: an approved part (a `- [ ] #<card> <part>` line) that this save loses. Printed only: one it
    ticks without proof or leaves open on a card it closes or takes off the board, and in one line the cards it closes, or takes off
    unclosed, that never had such a line. A card gone before this save is exempt."""
    if not old.strip():
        return [], []  # a new board
    if not hub.parse_kanban(old)[0]:
        return [], ["the saved board could not be read, so its part lines were not checked (card 985)"]

    def cards(text):
        out = {}
        for head, cells in board_table_rows(hub, text):
            row = dict(zip(head, cells))
            out.setdefault(row.get("#"), []).append((row.get("piece", ""), row.get("stage", "")))
        return out

    parts = lambda text: [m.groups() for m in map(hub.SUB_RE.fullmatch, text.split("\n")) if m]  # (tick, card, part)

    def shut(stage):
        stage = PART_COLUMN.sub(r"\1closed", stage, count=1) if PART_COLUMN.match(stage) else stage
        now, _, moved = hub.stage_move(stage)
        now = hub.stage_parts(now)[0]
        return (hub.stage_col(stage) == ("done", []) and bool(moved or PART_SHUT.match(now))
                and not any(rx.search(now) for rx in (hub.READY_HELD, hub.PARTIAL, hub.DEPENDS, hub.NEG, PART_UNDONE)))

    done = lambda rows: all(shut(stage) for _, stage in rows)
    was, now, before, after = cards(old), cards(new), parts(old), parts(new)
    closing = {n for n in was if n not in now or was[n] != now[n] and done(now[n]) and not done(was[n])}

    # each old line and the new line that carries it on; a reworded one keeps its words or its id. The part is what stands before " -> ",
    # its status what follows; one handed on names the session it comes from
    part = lambda name: name.partition(" -> ")[0]
    status = lambda name: name.partition(" -> ")[2]
    held = lambda name: re.sub(r"^([^:()]+) \(from [^()]*\): ", r"\1: ", part(name))
    core = lambda name: re.sub(r"(?:\s*\([^()]*\))+$", "", name) or name
    ids = lambda name: {*hub.QUESTION_ID.findall(part(name)), *re.findall(r"\(was #\w+\)", part(name))}
    sessions = {str(x["title"]).strip() for x in (hub.load_registry(str(r)) or {}).values() if isinstance(x, dict) and x.get("title")}

    def bare_words(name):  # the part without its brackets and without the known session it stands with
        text, n = part(name), 1
        while n:  # the inner brackets first
            text, n = re.subn(r"\s*\([^()]*\)", "", text)
        who, colon, rest = text.partition(":")
        return " ".join((rest if colon and who.strip() in sessions else text).split())

    def proof(name, card):
        named = " ".join([name, *("#" + n for x in PART_CARDS.findall(name) for n in re.findall(r"[0-9]+[a-z]?", x))])
        return {*(x for x in COMMIT_ID.findall(name) if not hub.QUESTION_ID.fullmatch(x)), *PART_PROOF.findall(name),
                *(n for n in re.findall(r"(?<!was )#([0-9]+[a-z]?)\b", named) if n in now and n != card)}

    # a ticked line looks first, and each for one with its own tick first, then its own proof: an open line never takes a ticked one's successor unseen
    pairs, lost, fresh = [], sorted(before, key=lambda a: a[0] != "x"), after[:]
    for same in (lambda a, b: a[1:] == b[1:], lambda a, b: a[2] == b[2], lambda a, b: a[1] == b[1] and part(a[2]) == part(b[2]),
                 lambda a, b: a[1] == b[1] and held(a[2]) == PART_FROM.sub(r"\1: ", part(b[2]), count=1),
                 lambda a, b: a[1] == b[1] and core(a[2]) in part(b[2]), lambda a, b: ids(a[2]) & ids(b[2]), lambda a, b: core(a[2]) in part(b[2]),
                 lambda a, b: a[1] == b[1] and bare_words(a[2]) and bare_words(a[2]) == bare_words(b[2])):
        lost, tried = [], lost
        for a in tried:
            b = min((b for b in fresh if same(a, b)), key=lambda b: (b[0] != a[0], not proof(a[2], a[1]) & proof(b[2], b[1])), default=None)
            if b:
                fresh.remove(b)
                pairs.append((a, b))
            else:
                lost.append(a)

    line = lambda tick, n, name: f"`- [{tick}] #{n} {name}`"
    # "board row", as the stop line and the save read it
    stops = [f'board row {n}: an open part of card {n} vanished; put its words back and write what is new behind the " -> ", or tick it '
             f"with its proof: {line(' ', n, name)} (card 985)" for tick, n, name in lost if tick == " " and n in was]
    out = []
    for (tick, _, had), (ticked, n, name) in pairs + [((" ", "", ""), b) for b in fresh]:
        twin = {x for t, c, text in before if t == "x" and c == n and part(text) == part(had) for x in proof(text, n)}  # shown before, for another line
        if tick == " " and ticked == "x" and (n in was or n in now) and not (  # a new status may name what the part named before
                proof(name, n) - proof(had, n) | proof(status(name), n) - proof(status(had), n)) - twin:
            out.append(f"card {n}: a part is ticked without proof; write {line('x', n, name + ' ' + PART_ASK)} (card 985)")
    out += [f"card {n} closes or leaves the board with a part still open; when it is built, moved or dropped write "
            f"{line('x', n, name + ' ' + PART_ASK)} (card 985)" for tick, n, name in after if tick == " " and n in closing]
    named = {n for _, n, _ in before + after} | {n for _, _, name in after for n in re.findall(r"#(\w+)\)", name)}
    bare = [n for n in was if n in closing and n not in named and not done(was[n])]
    if bare:
        out.append(f"cards that close or leave with no part line; compare what was approved with each and write one line a part, "
                   f"{line('x', '<card>', '<part> ' + PART_ASK)}: "
                   + "; ".join(f"#{n} {hub._cut(was[n][0][0], 80)}" for n in bare) + " (card 985)")
    return stops, out


def browser_check_problems(r: Path, names: list) -> list:
    """A records commit warns when a QA record in it cites the turn folder's browser-check file and that file
    has uncommitted changes the commit leaves out (owner, 2026-12-03); a cited file name containing "browser" is the
    browser-check file (P91)."""
    git, out = ["git", "-C", str(r)], []
    for n in names:
        m = re.match(r"(\.handoff/.+/)(qa|record)-[^/]+\.md$", n)
        if not m:
            continue
        text = staged_text(r, n)
        if m.group(2) == "record":
            text = sections(text)["QA"]
        for cited in sorted(set(re.findall(r"\b([\w.-]*browser[\w.-]*\.md)\b", text, re.I))):
            f = m.group(1) + cited
            if not (r / f).is_file():
                continue
            tracked = subprocess.run(git + ["ls-files", "--error-unmatch", "--", f], capture_output=True).returncode == 0
            unstaged = subprocess.run(git + ["diff", "--quiet", "--", f], capture_output=True).returncode != 0
            if not tracked or unstaged:
                out.append(f"{n} cites {f}, which has uncommitted changes left out of this commit; stage it too")
    return out


@once
def staged_text(r: Path, path: str) -> str:
    """The index copy of a file (the staged change, else HEAD), or the working file, or ""."""
    p = subprocess.run(["git", "-C", str(r), "show", f":{path}"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode == 0:
        return p.stdout
    try:
        return (r / path).read_text(encoding="utf-8")
    except OSError:
        return ""


def field(text: str, name: str) -> str:
    m = re.search(rf"(?m)^{name}:\s*(.*)$", text)
    return m.group(1) if m else ""


@once
def repos(r: Path) -> list:
    """The project, plus the `TEAM REPO CLONE:` named in its CLAUDE.md."""
    m = re.search(r"(?m)^\s*-?\s*TEAM REPO CLONE:\s*(.+?)\s*$", staged_text(r, "CLAUDE.md"))
    return [r] + ([Path(m.group(1))] if m else [])


@once
def commit_repo(r: Path, sha: str):
    """The repo that holds `sha`, of repos(r)."""
    for repo in repos(r):
        if subprocess.run(["git", "-C", str(repo), "cat-file", "-e", sha + "^{commit}"],
                          capture_output=True).returncode == 0:
            return repo
    return None


@once
def named_commits(r: Path, ids: tuple) -> dict:
    """{id: {full id: its repo}} of every commit in repos(r) that each of `ids` can mean: more than one when a short id is
    shared (card 906). One git call for each repo, and two more for a shared id. A repo git cannot open is passed over, as
    in commit_repo; any other failure stops."""
    out = {s: {} for s in ids}
    for repo in repos(r):
        try:
            said = run_git(repo, "cat-file", "--batch-check", stdin="".join(f"{s}\n" for s in out)).splitlines()
        except SystemExit:
            if run_git(repo, "rev-parse", "--git-dir", check=False):
                raise
            continue
        for (s, hits), line in zip(out.items(), said, strict=True):
            if not re.search(r" commit \d+$| missing$", line):  # shared by two objects, or a tag
                every = run_git(repo, "rev-parse", f"--disambiguate={s}").splitlines()
                line = run_git(repo, "cat-file", "--batch-check", stdin="".join(f"{x}^{{commit}}\n" for x in every))
            for full in re.findall(r"(?m)^([0-9a-f]{40,64}) commit \d+$", line):
                hits.setdefault(full, repo)
    return out


FILE_NAME_RE = re.compile(r"[\w.*/-]*[\w*]\.(?:py|md|json|jsonl|sh|ps1|txt|ya?ml|toml|js|cjs|mjs|ts|cts|mts|tsx|css|html|sql|svg|png|jpe?g|gif|webp|ico|avif|pdf|woff2?|ttf|otf|mp4|webm|caf|wav|mp3|m4a|aac|ogg|aiff|flac|webmanifest|zip|java|kts?|gradle|xml|swift|plist|pbxproj|xcconfig|entitlements|properties|pro)\b")  # cjs/mjs/cts/mts: P68; binary files: P72; native mobile files: P231; media files and webmanifest: P269


def unparen(s: str) -> str:
    while True:
        t = re.sub(r"\([^()]*\)", "", s)
        if t == s:
            return s
        s = t


def files_problems(r: Path, result: str, name: str) -> list:
    """FILES line vs `git show --stat` of all the COMMIT line's commits together, both ways (owner, 2026-11-27)."""
    import fnmatch
    files = field(result, "FILES")
    stat = {}  # path -> the first listed commit that touched it
    for sha in dict.fromkeys(re.findall(r"\b[0-9a-f]{7,40}\b", field(result, "COMMIT"))):
        repo = commit_repo(r, sha)
        if repo is None:
            continue  # shortcut: a commit not on this machine is not checked; upgrade if records move between machines
        for line in shown(repo, sha, "--name-only", "--format=").splitlines():
            if line:
                stat.setdefault(line, sha)
    if not stat or not files:
        return []
    shas = ", ".join(dict.fromkeys(stat.values()))
    tokens = set(FILE_NAME_RE.findall(unparen(files)))
    hit = lambda path, t: path.endswith(t) or fnmatch.fnmatch(path, "*" + t)
    out = [f"FILES misses {p} (in {c}) in {name}" for p, c in stat.items() if not any(hit(p, t) for t in tokens)]
    out += [f"FILES names {t}, not in {shas}, in {name}" for t in sorted(tokens) if not any(hit(p, t) for p in stat)]
    return out


# A stated reason must not start by negating: the `not applicable:` and `none:` exemptions (QA W4, W5).
REAL_REASON = r"(?!(?:none|no|not|nothing|without|never|nobody|nope|nil|n/?a)\b|-)\S"


def quote_norm(s: str) -> str:
    return " ".join(s.replace("“", '"').replace("”", '"').replace("’", "'").split()).lower()


def owner_quotes(owner: str) -> list:
    """Quoted owner lines of 8+ characters (owner, 2026-12-01: keep 8+); quotes pair up first, so the gap
    between a short quote and the next is never read as a quote."""
    return [q for q in re.findall(r"[\"“](.*?)[\"”]", owner) if len(q) >= 8]


def memory_quote_problems(memory_jsonl: str, mids: list, quotes: list, n: str, norm) -> list:
    """Owner, 2026-11-30 (audit-P49 W1): a setup-change result's memory entries quote every owner line."""
    setup_texts = []
    for line in memory_jsonl.splitlines():
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("id") in mids and obj.get("kind") == "setup-change":
            setup_texts.append(norm(str(obj.get("text") or "")))
    if not setup_texts:
        return []
    return [f"owner answer not quoted in a setup-change memory entry ({n}): {q[:50]}"
            for q in quotes if not any(norm(q) in t for t in setup_texts)]


# A RED line's value runs on over wrapped lines, up to a blank line, a heading or the next LABEL: line.
# "not applicable" and the like, after any commit ids, claim no red run.
NO_RED = (r"(?:[0-9a-f]{7,40}(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+)[0-9a-f]{7,40})*\s*:?\s*)?"
          r"(?:not applicable|not run|none)\s*(?:[:(.;,]|$)")
# Group 1 is the label's own text ("(on <commit>)"), group 2 the value. "RED WITHOUT FIX line ..." is prose.
RED_HEAD = re.compile(r"\s*(?:(?:[-*]|\d+[.)])\s+)?\**RED WITHOUT FIX(?!\s+lines?\b)\**([^:\n]*):\**(.*)")
# Where a value stops: a blank line, a heading, an upper-case field (bulleted or not), or "Name:" at the left
# margin ("...Error:" lines go on). A bulleted "- Commit:" under a RED line is one of its details.
RED_END = re.compile(r"\s*$|#|(?:\s*(?:[-*]|\d+[.)])\s+)?[A-Z]{2,}\b[^:\n]{0,40}:(?:\s|$)"
                     r"|(?![A-Za-z]*(?:Error|Exception)\b)[A-Z][A-Za-z-]*(?:[ ,]+[A-Za-z0-9()/'-]+){0,5}:(?:\s|$)")
RED_ITEM = re.compile(r"(?:[-*]|\d+[.)])\s")
# A line that starts with fix or commit(s), any case, bulleted or bold too; it runs on the way a RED line does (P178).
ID_HEAD = re.compile(r"\s*(?:(?:[-*]|\d+[.)])\s+)?\**((?i:fix|commits?)\b)(.*)")
# The id a record's COMMIT line starts with: that record claims the commit (card 896).
CLAIM = re.compile(r"(?m)^[ \t]*(?:[-*][ \t]+)?\**COMMIT:\**[ \t]*(?:(?:team|plugin)[ \t]+)?`?([0-9a-f]{7,40})\b")
# "on top of <commit>" or "on top of origin/main <commit>" names the commit the work started from (P178).
BASE = re.compile(r"\bon top of (?:[\w.-]+/[\w./-]+ )?([0-9a-f]{7,40})\b")


def claiming_text(text: str) -> str:
    """A record's Result blocks of every round, the only place it claims a commit (card 896). A fenced block is quoted
    text, and any other # or ## heading ends the block, so what is unclear claims nothing."""
    text = re.sub(r"(?ms)^[ \t]*(```|~~~).*?(?:^[ \t]*\1|\Z)", "", text)
    parts = re.split(r"(?m)^([ \t]*#{1,2}(?!#).*)$", text)
    return "\n\n".join(body for head, body in zip(parts[1::2], parts[2::2]) if re.match(r"##[ \t]+Result\b", head))


def claims(text: str) -> list:
    """The ids a record's Result blocks claim (card 896)."""
    return CLAIM.findall(claiming_text(text))


def red_values(text: str, head=RED_HEAD) -> list:
    """(label, value) of each RED WITHOUT FIX line, the value with the lines under it. When the line is itself a
    list item, the next item no deeper than it ends the value; otherwise bullets under it are its details."""
    lines, out = text.splitlines(), []
    for i, line in enumerate(lines):
        m = head.match(line)
        if not m:
            continue
        value, listed = [m.group(2)], RED_ITEM.match(line.lstrip())
        depth = len(line) - len(line.lstrip())
        for nxt in lines[i + 1:]:
            sibling = listed and RED_ITEM.match(nxt.lstrip()) and len(nxt) - len(nxt.lstrip()) <= depth
            if RED_END.match(nxt) or RED_HEAD.match(nxt) or sibling:
                break
            value.append(nxt)
        out.append((m.group(1), " ".join(" ".join(value).split())))
    return out


def red_problems(r: Path, names: list) -> list:
    """A RED WITHOUT FIX line that names no failing test (owner, 2026-12-08, audit-169 W1) or no commit id
    (owner, 2026-12-08, audit-170 W1) is warned about. A staged QA record checks its result file too: a result
    committed with the code is never staged here."""
    out = []
    pairs = {m.groups() for n in names for m in [re.match(r"(\.handoff/.+/)(?:result|qa)-([^/]+)\.md$", n)] if m}
    for folder, piece in sorted(pairs):
        n = f"{folder}result-{piece}.md"
        out += red_line_problems(r, n, staged_text(r, n))
    for n in filter(RECORD_NAME.match, names):
        out += red_line_problems(r, n, built_text(r, n))
    return out


def red_line_problems(r: Path, n: str, text: str) -> list:
    """The problems of each RED WITHOUT FIX line in one result file's text, for the records commit."""
    out = []
    fix = re.search(r"(?m)^FIX\b", text)
    if text and not fix and not red_values(text):  # owner, 2026-12-12 (P152): every result has one, fix or not
        out.append(f"no RED WITHOUT FIX line in {n}: every result has one; write {PROOF_FORM}, "
                   f"or, where no commit adds a test, RED WITHOUT FIX: not applicable: <why>")
    for label, v in red_values(text):
        excused = re.match(NO_RED, v, re.I)
        seen = f"{label} {v}"  # the quote or the commit may sit in the label
        if not excused and not QUOTED.search(seen):
            out.append(f"RED WITHOUT FIX quotes no failing test in {n}: {v[:50]}; write {PROOF_FORM}, "
                       f"or, where no commit adds a test, RED WITHOUT FIX: not applicable: <why>")
        if fix:  # after a fix only a reasoned "not applicable", or "none" for another commit, excuses (P182)
            m = not label.strip() and NONE_PROOF.match(v)
            excused = (re.match(r"not applicable\s*:\s*" + REAL_REASON, v, re.I)
                       or m and none_ok(r, text, m.group(1)))
        # a date is not a commit
        if not excused and not any(commit_repo(r, s) for s in re.findall(r"\b[0-9a-f]{7,40}\b", seen)):
            out.append(f"RED WITHOUT FIX names no commit in {n}: {v[:50]}; write {PROOF_FORM}, "
                       f"or, where no commit adds a test, RED WITHOUT FIX: not applicable: <why>")
    return out + fix_proof_problems(r, n, text, fix)


# An added line that is a test: assert, expect(, it( / test( / describe( or a test function (P149).
ADDED_TEST = re.compile(r"(?m)^\+(?!\+\+)(?:.*(?:\bexpect\(|\bassert[\w.]*!?\s*\()"
                        r"|\s*(?:assert\s|(?:it|test|describe)(?:\.\w+)*\(|def test_|func Test\w*\())")
# A self-check file asserts through its own helpers, so any line added to a *.check.* or *.test.* JavaScript or
# TypeScript file is a test too (P183). The hunks before the added line may only remove lines (P183). Further name
# parts (.check.spec.ts) and git's quotes around a non-English name still count (P183).
TEST_FILE = re.compile(r'(?m)^\+\+\+ .*\.(?:check|test)(?:\.[^./\n"]+)*\.[cm]?[jt]sx?"?\t?\n(?:@@.*\n(?:[-\\].*\n)*)+\+')


# Proof that a commit's test failed without it (P178): a RED WITHOUT FIX line whose whole value is the commit id,
# ": " and one quote that opens with what a failed run prints. It reads the line's form, not whether the run happened.
FAILED_RUN = (r"(?:(?:[A-Za-z_$][\w$]*\.)*\w*(?:Error|Exception)(?=[:\"`]| \[)|FAIL(?:ED)?\b|--- FAIL\b|not ok\b"
              r"|Traceback\b|thread '[^']*' panicked\b|Test Case '[^']*' failed\b|XCTAssert\w* failed\b)")
RED_PROOF = re.compile(rf"([0-9a-f]{{7,40}}): (?:\"{FAILED_RUN}[^\"]*\"|`{FAILED_RUN}[^`]*`)")
# A test of something that already worked has no red run: "<commit>: none: <why>" is accepted for it (owner,
# 2026-12-13, P182); the audit judges the why. Not for a commit a FIX line names, nor where a FIX line names no
# commit: a fix needs its red run (the builder's limit, keeping P149).
NONE_PROOF = re.compile(r"([0-9a-f]{7,40}): none: " + REAL_REASON)
PROOF_FORM = ('RED WITHOUT FIX: <commit>: "<what the failed run printed>" (nothing between FIX and the colon, double '
              "quotes or backticks, nothing after the quote: the line ends at a blank line or an upper-case FIELD: line, "
              "and text right under it is read as part of it), one line for each commit that adds tests, the quote opening "
              "with AssertionError (or another <Name>Error or <Name>Exception, with a colon, \" [\" or the closing quote "
              "right after the name), FAIL, --- FAIL, not ok, Traceback, "
              "thread '<name>' panicked, Test Case '<name>' failed or XCTAssert<Name> failed")


def none_ok(r: Path, text: str, sha: str) -> bool:
    """Whether a "none" line may cover this commit: every FIX line names a real commit, and none names this one
    (P182). A date or a hex-looking word is not a commit."""
    fixes, sha = [re.findall(r"\b[0-9a-f]{7,40}\b", v.lower()) for k, v in red_values(text, ID_HEAD) if k.lower() == "fix"], sha.lower()
    names = named_commits(r, tuple(dict.fromkeys([sha, *(s for f in fixes for s in f)])))
    return all(any(names[s] for s in f) for f in fixes) and not any(names[sha].keys() & names[s].keys() for f in fixes for s in f)


def proof_ids(r: Path, text: str) -> list:
    """The ids whose RED WITHOUT FIX line is a proof (P178), or a "none" that none_ok allows (P182)."""
    return [m[1] for label, v in red_values(text) if not label.strip()
            and ((m := RED_PROOF.fullmatch(v)) or (m := NONE_PROOF.match(v)) and none_ok(r, text, m[1]))]


def fix_proof_problems(r: Path, n: str, text: str, fix) -> list:
    """A bug fix needs proof its test failed without it (owner, 2026-12-12, P149). A result gets a warning (PS22) when a commit
    adds tests and there is no proof they failed without it (owner, 2026-12-13, P178). This holds fix or not, and the
    proof is a RED_PROOF line naming the commit (P178), or a NONE_PROOF line naming it (P182) where none_ok allows it.
    The commits are every id on every FIX and COMMIT line, wrapped lines included, and every id written anywhere
    in the file whose commit is on no remote (P178). One is left out only when a Result block of another record claims it and has its
    proof, and here no FIX line names it and no COMMIT line has it as its first commit, among the ids it opens with, after "on top
    of" or, when it opens with no id, anywhere (card 896; any other id there is a mention, as in a merge line). Ids are compared
    in full. One that names two commits is a problem on a FIX, COMMIT or RED WITHOUT FIX line; in prose each of the two is
    checked, and it is never a base or a proof (card 906). An id after "on top of" is a base and is not asked, only when,
    where its ids are read from (the whole file for a commit on no remote, the FIX and COMMIT lines for a pushed one),
    every mention of it is one and it is an ancestor of another commit named there. That hides no more than leaving the id out does
    (P178)."""
    reds = red_values(text)
    if not reds:  # with no FIX line the caller already reports the missing line (P178)
        return [f"no proof for the fix in {n}: it has a FIX line and no RED WITHOUT FIX line; write {PROOF_FORM}, "
                f"or, where no commit adds a test, RED WITHOUT FIX: not applicable: <why>"] if fix else []
    def ids_in(s: str) -> list:  # git reads an upper-case id too (P178)
        return re.findall(r"\b[0-9a-f]{7,40}\b", s.lower())

    def full(s: str) -> str:  # the one commit an id names, or "" (card 906)
        hits = names.get(s.lower(), {})
        return next(iter(hits)) if len(hits) == 1 else ""

    def mentions(s: str) -> list:  # (every commit an id in s can mean, bases)
        return [c for x in ids_in(s) if x not in unclear for c in names.get(x, {})], [c for x in BASE.findall(s.lower()) if (c := full(x))]

    here, id_lines = ids_in(text), " ".join(v for _, v in red_values(text, ID_HEAD))
    short = {x[:7] for x in here}
    claimed = []  # (an id another record claims, the ids that record has a proof for)
    for p in r.glob(".handoff/*/record-*.md"):
        body = claiming_text(p.read_text(encoding="utf-8", errors="replace")) if p.resolve() != (r / n).resolve() else ""
        if mine := [s for s in CLAIM.findall(body) if s[:7] in short]:
            proofs = proof_ids(r, body)
            claimed += [(s, proofs) for s in mine]
    names = named_commits(r, tuple(dict.fromkeys(here + [x for s, proofs in claimed for x in (s, *proofs)])))
    unclear = [s for s in dict.fromkeys(ids_in(" ".join([id_lines, *(x for red in reds for x in red)]))) if len(names.get(s, {})) > 1]
    home = {c: repo for hits in names.values() for c, repo in hits.items()}
    proven = {full(x) for x in proof_ids(r, text)}
    lined, every = mentions(id_lines), mentions(text)
    found = {c: home[c] for c in every[0]}
    sure = {full(x) for x in here}
    # The ids of a COMMIT line that are this record's own, read two ways: the ids it opens with (all when it opens with
    # none), and its first real commit. Either one keeps a commit asked; it takes both to let one excuse a base.
    def own(read) -> set:
        return set(mentions(" ".join(v if k.lower() == "fix" else " ".join([*read(v), *BASE.findall(v.lower())])
                                     for k, v in red_values(text, ID_HEAD)))[0])
    opens, first = own(lambda v: lead_ids(v) or ids_in(v)), own(lambda v: [x for x in ids_in(v) if names.get(x)][:1])
    theirs = {full(s) for s, _ in claimed} - (opens & first)  # proven or not, none of them excuses a base here
    covered = {full(s) for s, proofs in claimed if full(s) in map(full, proofs)} - (opens | first)
    out = [f"{s} names more than one commit in {n}: write more of its id" for s in unclear]
    for sha, repo in found.items():
        if sha in proven or sha in covered:
            continue
        pushed = run_git(repo, "branch", "-r", "--contains", sha, check=False).strip()
        if pushed and sha not in lined[0]:
            continue  # prose about an older commit (P178)
        ids, bases = lined if pushed else every
        if ids.count(sha) == bases.count(sha) and any(
                o in sure and o not in bases and o not in theirs and found[o] == repo and subprocess.run(
                    ["git", "-C", str(repo), "merge-base", "--is-ancestor", sha, o], capture_output=True).returncode == 0
                for o in ids):
            continue
        diff = subprocess.run(["git", "-C", str(repo), "show", "--format=", "-U0", sha, "--", ".",
                               ":(exclude)*.md"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
        if ADDED_TEST.search(diff) or TEST_FILE.search(diff):
            more = next((v[m.end():] for _, v in reds if (m := RED_PROOF.match(v)) and full(m.group(1)) == sha), "")
            sha = sha[:7] if len(named_commits(r, (sha[:7],))[sha[:7]]) == 1 else sha[:12]
            out.append(f"no proof for the change in {n}: commit {sha} adds tests that no RED WITHOUT FIX line "
                       f"covers; write {PROOF_FORM.replace('<commit>', sha)}"
                       + (f", or, for a test of something that already worked, RED WITHOUT FIX: {sha}: none: <why>"
                          if none_ok(r, text, sha) else "")
                       +(f"; its line goes on after the quote with '{more.strip()[:50]}': put a blank line or an "
                          f"upper-case FIELD: line after the quote" if more else ""))
    return out


def left_out_problems(r: Path) -> list:
    """Owner, 2026-12-08 (audit-166 W1), a warning since PS22, while the legal notes or a turn's browser-pass.md has uncommitted
    lines that name a commit already made."""
    out = []
    specs = (".handoff/legal/notes.md", ":(glob).handoff/*/browser-pass.md")
    known = set(run_git(r, "ls-files", "-z", "--", *specs).split("\0"))
    changed = set(run_git(r, "diff", "--name-only", "-z", "--", *specs).split("\0"))
    for p in [r / ".handoff" / "legal" / "notes.md", *sorted(r.glob(".handoff/*/browser-pass.md"))]:
        if not p.is_file():
            continue
        rel = p.relative_to(r).as_posix()
        if rel in known:
            if rel not in changed:
                continue  # only a changed or untracked file can hold uncommitted lines (P191)
            diff = subprocess.run(["git", "-C", str(r), "diff", "-U0", "--", rel], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace").stdout
            new = [x[1:] for x in diff.splitlines() if x.startswith("+") and not x.startswith("+++")]
        else:
            new = p.read_text(encoding="utf-8", errors="replace").splitlines()
        sha = next((s for s in re.findall(r"\b[0-9a-f]{7,40}\b", " ".join(new)) if commit_repo(r, s)), None)
        if sha:
            out.append(f"{rel} has uncommitted lines naming commit {sha}; stage it with this commit")
    return out


# P200: QA's verdict lines, "QA: FAIL" or "RE-TEST <commit>: PASS"
QA_ROUND = re.compile(r"(?m)^[ \t*#>-]*(?:QA|RE-TEST\b[^\n:]*):[ \t*]*(PASS|FAIL)\b")


def record_problems(r: Path, names: list) -> list:
    """Checks on staged result files (owner, 2026-11-27), all warnings (PS22): a FIX not re-tested by QA (owner,
    2026-12-27, card 917: the push check stops the fix itself), FILES vs the commit, MEMORY ids committed, owner answers on record."""
    out = []
    memory = staged_text(r, ".handoff/memory/agent-memory.jsonl")
    for n in names:
        m = re.match(r"(\.handoff/.+/)(result|record)-([^/]+)\.md$", n)
        if not m:
            continue
        folder, form, piece = m.groups()
        text, record = built_text(r, n), form == "record"
        if record and not text:
            continue  # P197: nothing built yet
        parts = sections(staged_text(r, n)) if record else {}
        # P137: a result file with no commit id is warned about; the id is on its COMMIT line or in its first 8 lines.
        # A date or a plain number is no id: it needs a letter and a digit, or to be a commit on this machine.
        head = field(text, "COMMIT") + " " + "\n".join(text.splitlines()[:8])
        # P138: `COMMIT: not applicable: <why>` passes for a piece that builds nothing; the reason needs at least 4 characters, no word count is checked
        na = re.match(r"not applicable:\s*\w[^\n]{3,}", field(text, "COMMIT"), re.I)
        if not na and not any(re.search(r"[a-f]", s) and re.search(r"\d", s) or commit_repo(r, s)
                              for s in re.findall(r"\b[0-9a-f]{7,40}\b", head)):
            out.append(f"no commit id in {n}: add a line COMMIT: <id>, or name the id in its first lines")
        # P187: a result file with no MODEL line (owner, 2026-12-13) warns (PS22).
        if not re.search(r"(?m)^MODEL:[ \t]*\S", text):
            out.append(f"{n} has no MODEL line: add MODEL: <the model that did the work> (<Name> session)")
        out += files_problems(r, text, n)
        for mid in re.findall(r"\bM\d{3,}\b", field(text, "MEMORY")):
            if f'"id": "{mid}"' not in memory:
                out.append(f"MEMORY {mid} not in the committed memory file ({n}); stage .handoff/memory/agent-memory.jsonl")
        # PS10: each FIX line is checked against the commit of its own entry: the nearest COMMIT: line above it (the first when
        # none), or the one below it under its own heading (card 902)
        commits = [(c.start(), re.search(r"\b[0-9a-f]{7,40}\b", c.group(1))) for c in re.finditer(r"(?m)^COMMIT:\s*(.*)$", text)]
        fixed = {}  # 7-char commit id -> True, one per commit a FIX line belongs to
        heads = [h.start() for h in re.finditer(r"(?m)^#{2,}[ \t]", text)]
        for f in re.finditer(r"(?m)^FIX\b", text):
            above = [s for p, s in commits if p < f.start()]
            own = above[-1] if above else (commits[0][1] if commits else None)
            # card 902: with no COMMIT above the FIX under its own heading, the newest one below it there is the fix
            start = max((h for h in heads if h < f.start()), default=0)
            end = min((h for h in heads if h > f.start()), default=len(text))
            below = [s for p, s in commits if f.start() < p < end and s]
            if below and not any(start <= p < f.start() for p, _ in commits):
                own = below[-1]
            if own:
                fixed[own.group(0)[:7]] = True
        qa = parts["QA"] if record else staged_text(r, f"{folder}qa-{piece}.md")
        for k, short in enumerate(fixed):
            passes = lambda s: re.search(rf"RE-TEST\s+{s}[0-9a-f]*:\s*PASS\b", qa)
            # PS19: a re-test that really failed is superseded by a later fix commit of this record that passed
            superseded = (re.search(rf"(?m)^[ \t*#>-]*SUPERSEDED\s+{short}[0-9a-f]*:", qa)
                          and re.search(rf"RE-TEST\s+{short}[0-9a-f]*:\s*FAIL\b", qa)
                          and any(passes(later) for later in list(fixed)[k + 1:]))
            if not passes(short) and not superseded:
                where = "its ## QA section" if record else f"qa-{piece}.md"
                out.append(f"FIX in {n} but {where} has no RE-TEST {short}: PASS{owner_hint(r, n)}")
        answers = quote_norm(staged_text(r, f"{folder}answers.md") + "\n" + parts.get("Owner words", ""))
        owner = field(text, "OWNER ANSWERS") or field(text, "OWNER")
        for q in owner_quotes(owner):
            if quote_norm(q) not in answers:
                where = "## Owner words or answers.md" if record else "answers.md"
                out.append(f"owner answer not in {where} ({n}): {q[:50]}")
        out += memory_quote_problems(memory, re.findall(r"\bM\d{3,}\b", field(text, "MEMORY")),
                                     owner_quotes(owner), n, quote_norm)
    return out


QUOTED = re.compile(r'"[^"\n]{3,}"|`[^`\n]{3,}`|\u201c[^\u201d\n]{3,}\u201d')


def audit_brief_problems(r: Path, names: list) -> list:
    """L0001 (owner, 2026-12-03): an audit brief's result files are tracked and have a GATEWAY line, else a warning."""
    out = []
    for n in names:
        m = re.match(r"(\.handoff/.+/)(?:brief-audit-([^/]+)|record-([^/]+))\.md$", n)
        if not m:
            continue
        folder, piece, record = m.groups()
        if piece:
            brief = staged_text(r, n)
            own = [f for f in (f"result-{piece}.md", f"record-{piece}.md") if (r / folder / f).exists()]
        else:  # P197: ## Audit holds the brief, then the report, which may name any record
            parts = sections(staged_text(r, n))
            if not parts["Audit"]:
                continue
            brief = VERDICT_LINE.split(parts["Audit"])[0]
            own = [f"record-{record}.md"] if parts["Result"] else []
        # P84: shortened file names in an audit brief (owner, 2026-12-03) warn (PS22); the two forms checked, a slash
        # list (result-ROW185/186/187) and a dash list (result-ROW185.md, -186), are builder detail (P84)
        short = re.findall(r"\b(?:result|record)-[\w.-]*\d[\w.-]*/[\w./-]*\w", brief)  # slash lists only; a bare result-P80 is fine (P197)
        short += [t.rstrip(".") for t in re.findall(r"(?:result|record)-[\w.-]+\.md(?:,\s*-[\w.]+)+", brief)]
        out += [f"audit brief {n} shortens a result file name ({t}); write each one in full" for t in short]
        covered = set(re.findall(r"(?:result|record)-[\w.-]+\.md", brief)) | set(own)
        for p in sorted(folder + c for c in covered):
            if subprocess.run(["git", "-C", str(r), "ls-files", "--error-unmatch", p], capture_output=True).returncode:
                out.append(f"audit brief {n} covers {p}, which is untracked or missing; stage it")
                continue
            text = built_text(r, p)
            if not re.search(r"(?m)^GATEWAY:", text):
                out.append(f"{p} has no GATEWAY line (audit brief {n})")
            out += [f"{p} names {d}, a design brief, proposal or plan git does not track; stage it (audit brief {n})"
                    for d in named_design_files(folder, text) if (r / d).is_file() and not tracked(r, d)]
    return out


DESIGN_FILE = re.compile(r"[\w./-]*\w(?:-brief|-proposal|-plan)\.md|[\w./-]*\bplan-[\w.-]*\w\.md")


def named_design_files(folder: str, text: str) -> list:
    """L0007 (owner, 2026-12-03): design briefs, proposals and plans a result names; only one on disk but untracked
    (owner, 2026-12-03, audit-L0007 T1) warns (PS22). A bare name is looked up in the brief's folder (builder's choice)."""
    names = {m.removeprefix("./") for m in DESIGN_FILE.findall(text)}
    return sorted(n if "/" in n else folder + n for n in names if not n.rsplit("/", 1)[-1].startswith("brief-audit-"))


@once
def tracked(r: Path, p: str) -> bool:
    return not subprocess.run(["git", "-C", str(r), "ls-files", "--error-unmatch", p], capture_output=True).returncode


# A full git commit id (40 lowercase hex) is not a secret when git proves it is a commit (owner, 2026-12-26, M0793): no
# word on its line counts, and a tree, blob or tag id is no commit.
GIT_SHA = re.compile(r"\b[0-9a-f]{40}\b")
# The text right before an id that is a secret's value: a secret word and its separator (a type may stand between), then
# nothing, an open quote or an open call; "bearer"; or the user part of a web address. Such an id is not excused (audit-871 T1).
# shortcut: read on one line only; a value split in another way (joined strings, a call with a call before the id) is excused.
ID_AS_VALUE = re.compile(
    r"(?:(?:password|passwd|secret|token|api[_-]?key)[\"'`\\\])?!\s]*(?::[^=;,'\"]*=|[:=]+)>?\s*(?:[\"'`][^\"'`]*|[\w$.]+\([^)]*|\S*)"
    r"|\bbearer\s+\S*|://[^\s/@]*:)$", re.I)
PROVEN_ID = ("gitsha" * 7)[:40]  # stands in for a proven id: as long, so a shape around it is still seen, at the same place


@functools.lru_cache(maxsize=None)
def is_commit(sha: str, repo: str, project: str) -> bool:
    """Git's own answer, from the repo that is checked, the project, or the team clone their CLAUDE.md names. The id goes
    in on stdin and is never looked up as a name; a replace ref cannot stand in for it and nothing is fetched to find it.
    Any error or other answer is no."""
    for where in dict.fromkeys(str(x) for base in (repo, project) if base for x in repos(Path(base))):
        out = subprocess.run(["git", "--no-replace-objects", "--no-lazy-fetch", "-C", where, "cat-file", "--batch-check"],
                             input=sha + "\n", capture_output=True, text=True, encoding="utf-8", errors="replace")
        if out.returncode == 0 and out.stdout.split()[:2] == [sha, "commit"]:
            return True
    return False


def hide_commits(line: str, repo, project=None) -> str:
    """The line with each proven commit id as PROVEN_ID, but not one that is a secret's value (ID_AS_VALUE);
    with no repo given none is proven. Both the check (shaped_secret) and the records placeholder (redact_fixtures) read the line this way, so they agree on an id."""
    if repo is None:
        return line
    return GIT_SHA.sub(lambda m: PROVEN_ID if is_commit(m[0], str(repo), str(project or ""))
                       and not ID_AS_VALUE.search(line[:m.start()]) else m[0], line)


# A line that is only a name, a password read from the environment and its "," or ";". Nothing else may stand on
# it, so no typed value rides along; the closing mark keeps a fallback typed on the next line from continuing it.
# Only the word and its separator are dropped, so the names stay on the line for the other shapes.
ENV_NAME = r"[A-Z][A-Z0-9_]*"
ENV_READ = re.compile(
    r"^(\+?\s*(?:export\s+)?(?:(?:const|let|var)\s+)?[\w$.]*?)(?i:password|passwd)\s*[:=]\s*(?="
    rf"(?:(?:process\.env|import\.meta\.env)(?:\.{ENV_NAME}|\[(['\"]){ENV_NAME}\2\])!?"
    rf"|os\.(?:environ\[(['\"]){ENV_NAME}\3\]|(?:environ\.get|getenv)\((['\"]){ENV_NAME}\4\)))"
    r"[,;]\s*$)")


# P120: a value written as code. Either one "${...}" (a name, or one call on a name) after "=", where the template
# string then closes with a backtick (more "&x=" parameters of interpolations or up to 5 characters may come first),
# or a dotted call chain closed on its line. Only the word and its separator are dropped, so the value stays on the
# line for the other shapes. Not told apart from code: a typed value spelled
# like a name or method in it, the short "&x=" parameters, and text after the closing mark and a space or ".name(".
CODE_NAME = r"[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*"
CODE_CALL = rf"\(\s*(?:{CODE_NAME}|\d{{1,5}})?\s*\)"
CODE_HOLE = rf"\$\{{{CODE_NAME}(?:{CODE_CALL})?\}}"
CODE_END = r"[,;)\]}]+(?:\s|$|\.[a-z]+\()"  # what may follow: closing marks, then a space, the line end or ".name("
CODE_VALUE = re.compile(
    r"(?i:password|passwd|secret|token|api[_-]?key)\s*(?:"
    rf"=\s*(?={CODE_HOLE}(?:&[\w-]+=(?:{CODE_HOLE}|[\w-]{{0,5}}))*`\s*(?:$|{CODE_END}))"
    rf"|[:=]\s*(?=[\w$]+\.)(?={CODE_NAME}{CODE_CALL}(?:\.[A-Za-z_$][\w$]*{CODE_CALL})*\s*{CODE_END}))")


# P124: where a made-up value may stand: test-named files, and the .md notes in a task's records folder but never
# answers.md or a one-file record, which hold the owner's own words (P197).
MADE_UP_OK = re.compile(
    r"\.(?:test|spec)\.[cm]?[jt]sx?$|(?:^|/)test_[^/]+\.py$|_test\.(?:py|go)$"
    r"|^\.handoff/\d{8}-\d{6}[^/]*/(?!(?:.*/)?(?:answers|record-[^/]*)\.md$)(?:[^/]+/)*[^/]+\.md$")
SETTINGS_FILES = (".env", ".env.*", "settings.local.json", ".private/**")

# P196: a secret word's value that is no secret (owner, 2026-12-14): a bare literal, or a function call with no quoted
# or backtick text, the call only in program source (SOURCE_FILE, P196). After a call nothing but closing marks or a
# comment may follow (P196). As ENV_READ, only the word and its separator are dropped, so key shapes and a second
# secret word on the line still stop (P196).
# shortcut: calls nest 3 deep and end on their line, deeper or longer ones still stop (P196).
# Only an assignment that starts its line counts: indentation, declaration words, "this." or "self.", the name, then
# "=" or ":". With a comment mark or anything else before the name the line stops as before (qa-P196 B4).
# shortcut: one line is read at a time, so a line of a multi-line string or comment block that opens this way still passes (P196).
ASSIGN_START = (r"^(\+?\s*(?:(?:export|const|let|var|public|private|readonly|static)\s+)*"
                r"(?:this\.#?|self\.)?[\w$]*?)")
KEY_SEP = r"(?i:password|passwd|secret|token|api[_-]?key)\s*[:=]\s*"
# In other files (env, yaml, shell) "//", "/*" and a "#" with no space before it are part of the value (P196).
# "#" opens a comment only in .py, "//" and "/* */" only in the other program languages: in .py "//" is a division
# and elsewhere "#x" is a name, and a value can follow either (audit-P196).
CODE_END_OF_VALUE = r"(?=(?:\s*[,;)\]}])*(?:(?:\s+|(?<=[,;)\]}]))(?://.*|/\*(?:[^*]|\*(?!/))*\*/))?\s*$)"
PY_END_OF_VALUE = r"(?=(?:\s*[,;)\]}])*(?:(?:\s+|(?<=[,;)\]}]))#.*)?\s*$)"
FILE_END_OF_VALUE = r"(?=(?:\s*[,;)\]}])*(?:\s+#.*)?\s*$)"
# In program source a literal ends at its closing mark, so more fields may follow it on the line (qa-P196 B4).
# After the literal and its closing marks only nothing, a comment or another "name:" / "name =" field may follow, so a
# value written after the comma or bracket still stops (qa-P196 B6). A "/*" comment is no such tail: it can close
# on the line with a value after it (qa-P196 B7).
LITERAL_END_IN_CODE = (r"(?=(?:\s*[,;)\]}])*(?:\s*$|(?:\s+|(?<=[,;)\]}]))//"
                       r"|(?<=[,;)\]}])\s*[\w$]+\s*[:=](?!=)))")
LITERAL = r"""(?=(?:true|false|True|False|null|None|undefined|''|""){})"""
LITERAL_IN_CODE = re.compile(ASSIGN_START + KEY_SEP + LITERAL.format(LITERAL_END_IN_CODE))
LITERAL_IN_PY = re.compile(ASSIGN_START + KEY_SEP + LITERAL.format(LITERAL_END_IN_CODE.replace("//", "#")))
LITERAL_IN_FILE = re.compile(ASSIGN_START + KEY_SEP + LITERAL.format(FILE_END_OF_VALUE))
CALL_NAME = r"[A-Za-z_$][\w$]*(?:\??\.[A-Za-z_$][\w$]*)*"
PLAIN = r"""[^()'"`]"""
CALL_ARGS = rf"\((?:{PLAIN}|\((?:{PLAIN}|\({PLAIN}*\))*\))*\)"
CALL = ASSIGN_START + KEY_SEP + rf"(?={CALL_NAME}{CALL_ARGS}(?:\??\.{CALL_NAME}{CALL_ARGS})*"
CALL_VALUE = re.compile(CALL + CODE_END_OF_VALUE + ")")
CALL_IN_PY = re.compile(CALL + PY_END_OF_VALUE + ")")
SOURCE_FILE = re.compile(r"\.(?:py|tsx?|js|mjs|cjs|kt|swift|java|go)$")
# A plain type name after the colon, only in TypeScript files, is no secret (owner, 2026-12-14). The type name is one
# from this fixed list, with at most one "| null" or "| undefined", then only ";", ",", "}", ")" or the line end
# (P201). Only the word and its colon are dropped, so another secret word on the line still stops (P201).
TYPE_ONLY = re.compile(r"(?i:password|passwd|secret|token|api[_-]?key)\s*:\s*(?=(?:string|number|boolean|unknown|"
                       r"CryptoKey)(?:\s*\|\s*(?:null|undefined))?\s*(?:[;,})]|$))")
# A file hash line of the page's sync manifest is no secret shape, in that one file only (PS63).
MANIFEST_HASH = re.compile(r'\+?\s*"(?:(?:source|clean)": "[0-9a-f]{64}|sourceCommit": "[0-9a-f]{40})",?\s*')
# A `watched` line of that manifest, `"<app file>": "<sha256>"`: a file fingerprint passes only if it matches the real
# file, only in that one list file (owner, 2026-12-27, M0872). The builder's limits: the manifest as staged (or of commit
# `at`) holds that very entry, and the app file at its sourceCommit, in the project the commit is made for, has that
# sha256. Anything that cannot be proven stays a secret shape.
WATCHED_HASH = re.compile(r'\+?\s*"([\w./-]+)": "([0-9a-f]{64})",?\s*')


def proven_watched(line: str, repo, project, at: str = "") -> bool:
    m = WATCHED_HASH.fullmatch(line)
    if not (m and repo is not None and project):
        return False
    try:
        manifest = json.loads(staged_bytes(repo, PAGE + "/sync-manifest.json", at))
        commit = manifest["sourceCommit"]
        if manifest["watched"].get(m[1]) != m[2] or not re.fullmatch(r"[0-9a-f]{40}", commit):
            return False
    except (ValueError, KeyError, TypeError, AttributeError):
        return False
    out = subprocess.run(["git", "--no-replace-objects", "--no-lazy-fetch", "-C", str(project), "cat-file", "blob",
                          f"{commit}:{m[1]}"], capture_output=True)
    return out.returncode == 0 and hashlib.sha256(out.stdout).hexdigest() == m[2]


# Card 723, the built page (PAGE + "-dist"), as the owner approved it (owner, 2026-12-26): the file fingerprint lines
# of its two list files (sha256.txt, source.txt) pass, each only when it matches its real file; its packed page code is
# not stopped just for the words password, secret or token, where only reviewed matches get through and any new one
# stops; real key formats and the passwords in the secret settings files still stop.
# The builder's limits, not the owner's (card 723): the fingerprint that opens a sha256.txt line must be that of the
# staged file the line names, the lone id in source.txt the staged page's tree. The packed code is assets/*.js. passwd
# goes with those three words. A reviewed match is a short hash in the staged PAGE + "-reviewed.txt" (32 hex a line,
# "#" comments). api key guesses and the other SHAPES shapes still stop it. The settings values are the repo's and
# those of the project the commit is made for. With no repo given, or no project known, no loose match passes.
BUILT_HASH = re.compile(r"(\+?)([0-9a-f]{64})  (\S+)\s*")
BUILT_ID = re.compile(r"\+?([0-9a-f]{40})\s*")
# every start of a loose match, so one that runs past a reviewed match is seen too
BUILT_LOOSE = re.compile(r"""(?=((?:password|passwd|secret|token)(?:\s*[:=]\s*\S{6,}|["']\s*[:=]\s*["'](?![{<$%*]|x{4}|your_|string["'])\S{6,})))""", re.I)
BUILT_GUESS = re.compile(SHAPES.pattern.replace("password|passwd|secret|token|api", "api"), re.I)


# Card 620: a database host, user or name alone on its line is no secret; a line with "@", ";" or a second field is read.
DB_PLACE = re.compile(
    r"""(?m)^[ \t]*(?:export[ \t]+|-[ \t]+)?["']?(?:\w*_)?(?:DB|DATABASE)_(?:HOST|USERNAME|USER|NAME)["']?"""
    r"""[ \t]*(?:=|:(?=[ \t]))[ \t]*(["']?)[^\s"'`@;,=#]+\1[ \t]*,?(?=(?:[ \t]+#.*)?[ \t\r]*$)""")


def setting_values(text: str) -> set:
    """The values of 6 or more characters in one settings file: NAME=value and NAME: value lines, quoted strings
    that are not keys, the password inside a URL, and a bare value: the file's only line, or a line with no space
    and a digit in it. A database host, user or name (DB_PLACE) is not read."""
    text = DB_PLACE.sub("", text)
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    out = [x for x in lines if len(lines) == 1 or (" " not in x and any(c.isdigit() for c in x))]
    for v in re.findall(r"""(?m)^[ \t]*(?:export[ \t]+|-[ \t]+)?["']?[A-Za-z_][\w.\-]*["']?[ \t]*(?:=|:(?=[ \t]))[ \t]*(.*)$""",
                        text):
        v = v.strip()
        out.append(v[1:-1] if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'" else re.split(r"\s+#", v)[0])
    for m in re.finditer(r"""(["'])((?:\\.|(?!\1)[^\\\n])*)\1""", text):
        if not re.match(r"\s*(?::|=>)", text[m.end():m.end() + 20]):
            out.append(m.group(2))
    out += [p for v in out for p in re.findall(r"://[^/\s:@]*:([^/\s@]+)@", v)]
    return {v for v in out if len(v) >= 6}


# Card 723: the names whose values are compared from the project's own settings files.
KEY_NAMES = re.compile(r"(?i)pass|pwd|(?<![a-z])pw(?![a-z])|secret|token|key|salt")


def project_values(text: str) -> set:
    """setting_values less what only a harmless name holds: values of KEY_NAMES names, passwords inside web
    addresses and values with no name stay."""
    # shortcut: a secret under a name KEY_NAMES does not list is not compared; add the name there (card 723).
    pairs = re.findall(r"""(?m)^[ \t]*(?:export[ \t]+|-[ \t]+)?["']?([A-Za-z_][\w.\-]*)["']?[ \t]*(?:=|:(?=[ \t]))[ \t]*(.*)$""", text)
    pairs += [(m[1], m[3]) for m in re.findall(r"""(["'])([\w.\-]+)\1\s*(?::|=>)\s*(["'])((?:\\.|(?!\3)[^\\\n])*)\3""", text)]
    named, other = set(), set()
    for name, v in pairs:
        v = v.strip()
        bare = re.split(r"\s+#", v)[0].rstrip(" \t,;")
        (named if KEY_NAMES.search(name) else other).update((v, bare, bare.strip("\"'")))
    named |= {p for v in other | named for p in re.findall(r"://[^/\s:@]*:([^/\s@]+)@", v)}
    return {v for v in (setting_values(text) - (other - named)) | named if len(v) >= 6}


def encoded_forms(value: str) -> set:
    """The value as it is, URL-encoded, and as base64 shows it wherever it stands in a longer text, such as "user:value"
    (card 871)."""
    # shortcut: encoded twice, as base64 of UTF-16, or cut over two lines, a value is not seen (card 871).
    raw, out = value.encode("utf-8", "replace"), {value}
    for plain in ("", "/", "!'()*", ";,/?:@&=+$!'()*#"):  # what Python's quote, encodeURIComponent and encodeURI leave
        url = quote(raw, safe=plain)
        for form in (url, re.sub("%..", lambda m: m[0].lower(), url)):
            out |= {form, form.replace("%20", "+")}
    for i in range(3):  # the three places a byte can take in base64; only the characters that hold nothing else
        text = base64.b64encode(b"\0" * i + raw).decode()[(i * 8 + 5) // 6:(i + len(raw)) * 8 // 6]
        out |= {text, text.replace("+", "-").replace("/", "_")}
    return out


@functools.lru_cache(maxsize=None)
def settings_values(repo: str, read=setting_values) -> frozenset:
    """The values in the repo's secret settings files: its untracked or ignored SETTINGS_FILES, in this checkout
    and in the main one behind a worktree, each file read by `read`, each value in its encoded_forms too. Only ever used to stop a line; never printed."""
    top = Path(run_git(repo, "rev-parse", "--show-toplevel").strip())
    common = Path(run_git(top, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    found = set()
    for base in {top, common.parent if common.name == ".git" else top}:
        names = run_git(base, "ls-files", "-o", "-z", "--", *(f":(glob)**/{p}" for p in SETTINGS_FILES),
                        ":(exclude,glob)**/node_modules/**")
        for n in filter(None, names.split("\0")):
            raw = (base / n).read_bytes()
            utf16 = raw[:2] in (b"\xff\xfe", b"\xfe\xff")
            found |= read(raw.decode("utf-16" if utf16 else "utf-8-sig", errors="replace"))
    return frozenset(form for v in found for form in encoded_forms(v))


def staged_bytes(repo, path: str, at: str = "") -> bytes:
    """A file as the index of `repo` holds it, or as the commit `at` does; empty when it holds none."""
    return subprocess.run(["git", "-C", str(repo), "cat-file", "blob", f"{at}:{path}"], capture_output=True).stdout


def unreviewed(code: str, repo, at: str = "") -> list:
    """Short hashes of the loose matches in one packed line that the staged list (the one of commit `at`) does not hold.
    A match wholly inside a reviewed one is covered by it."""
    listed = staged_bytes(repo, PAGE + "-reviewed.txt", at).decode("utf-8", errors="replace")
    seen = {row.split()[0] for row in listed.splitlines() if row.split()}
    new, end = [], 0
    for m in BUILT_LOOSE.finditer(code):
        if m.end(1) > end:
            end = m.end(1)
            short = hashlib.sha256(m[1].encode()).hexdigest()[:32]
            if short not in seen:
                new.append(short)
    return new


# Card 990: a line that stops for the loose word guess alone passes once QA and the auditor both read it: one row
# `<fingerprint> <path> QA AUDIT` ("#" starts a comment) in the list the project's main checkout has committed. Never
# listed away: ALWAYS_STOP, and any value of the repo's or the project's secret settings files.
# shortcut: a real password that both readers take for harmless passes; nothing here can tell it apart.
# shortcut: a local save in a work copy of someone's own clone can pass on that clone's list; its push stops, unless a false
# project is named to it, which gets past the private-word check too.
CHECKED_LIST = ".handoff/checked-lines.txt"
# shortcut: as SHAPES, a bearer value of under 16 characters is not told; shorten it there first.
ALWAYS_STOP = re.compile(rf"{KEY_FORMATS}|\bbearer\s+[A-Za-z0-9._~+/=\-]{{16,}}"
                         r"|://.*@", re.I)  # wider than SHAPES: any "@" after "://" may close a password
# a settings value can hide behind a backslash form, an HTML entity or Kotlin's quoted dollar. Only the pairs \b \s \S \d \n may
# stand in a listed line, never beside the word bearer: `readings` takes them out (card 1018)
SOURCE_ESCAPE = re.compile(r"\\(?![bsSdn])|(?i:\A(?=.*\\).*bearer)|&#?\w|\$\{\s*['\"]")
PAIR = re.compile(r"\\.(?:(?:[*+?]|\{[\d, ]*\})\??)?")  # a backslash pair with the pattern's repeat behind it


BACKSLASHED = re.compile(r"\\(?:u([0-9a-f]{4})|u\{([0-9a-f]{1,5})\}|U([0-9a-f]{8})|x([0-9a-f]{2})|([0-7]{1,3})|(.))", re.I)


def unslashed(m) -> str:
    number = next((int(x, 16) for x in m.groups()[:4] if x), int(m[5], 8) if m[5] else None)
    return (" " if m[6] in "abefnrtv" else m[6]) if number is None else chr(min(number, 0x10FFFF))


def decoded(text: str) -> set:
    """The text as written and with its percent, HTML and backslash forms undone, up to three deep."""
    out = {text}
    for _ in range(3):
        out |= {f(x) for x in out for f in (unquote, lambda x: unquote(x, "latin-1"), html.unescape, lambda x: BACKSLASHED.sub(unslashed, x))}
    return out


def readings(text: str) -> set:
    """The line and its strings joined, in every decoded form, each also with a space or nothing for every PAIR and then decoded
    again: a pair can stand beside a coded letter, or be coded itself (card 1018)."""
    joined = "".join(m[2] for m in re.finditer(r"""(["'`])(.*?)\1""", text))
    forms = {y for x in (text, joined) for d in decoded(x) for y in (d, PAIR.sub(" ", d), PAIR.sub("", d))}
    return {v for y in forms for v in decoded(y)}


def spelled_values(text: str) -> set:
    """The values both readers find in one settings file, decoded, and an address password that holds an "@"."""
    found = {d for v in setting_values(text) | project_values(text) for d in decoded(v)}
    found |= {d for v in found for p in re.findall(r"://[^:\s]*:(\S+)@", v) for d in decoded(p)}
    return {v for v in found if len(v) >= 4}


def letters(text: str) -> str:
    """Only the letters and digits, without case or accents."""
    return "".join(x for x in unicodedata.normalize("NFKD", text) if x.isalnum()).casefold()


def holds_setting(seen: set, repos_read) -> bool:
    """A value of the secret settings files stands in the line, in any spelling: letters and digits are compared, of each of its
    `readings`; a value that keeps under 4 of them, or is itself only letters and under 8, is compared as written and decoded."""
    # shortcut: a value in hex, character numbers or twice base64, turned round, with another string between its parts, or cut over
    # two lines is not seen, nor a plain word (under 8 letters and nothing else) in another case or with marks between.
    # Nor is one broken up by other pattern text (a group, a bracket, a class for its digits), with or without a backslash (card 1018).
    bare = {letters(x) for x in seen}
    for value in {v for x in repos_read for v in settings_values(str(x), spelled_values)}:
        core, word = letters(value), re.fullmatch(r"""(["']?)(\w{1,7})\1,?""", value)  # a settings line is read with its quotes and comma
        plain = word and word[2].isalpha()
        if any(value in x for x in seen) or len(core) >= 4 and not plain and any(core in x for x in bare):
            return True
    return False


def line_mark(text: str, path: str, repo, project, at: str = "") -> tuple:
    """(fingerprint, listed) of one exact line of program source, without the diff's "+", that the loose guess stopped;
    ("", False) where no list can excuse it. With no project named, a local save takes own_project's and a push (`at`) none."""
    listable = SOURCE_FILE.search(path) or path.endswith((".mts", ".cts"))  # here only: the check's other exceptions stay as narrow
    if text is None or repo is None or not listable or "\ufffd" in text or SOURCE_ESCAPE.search(text):  # \ufffd: no exact text
        return "", False
    project = project or (None if at else own_project(repo))
    if not project:
        return "", False
    common = Path(run_git(project, "rev-parse", "--path-format=absolute", "--git-common-dir", check=False).strip() or ".")
    if common.name != ".git":  # no git folder, or no main checkout: no project known
        return "", False
    seen = readings(text) | readings(text.replace("\0", ""))
    values = [settings_values(str(x), read) for x in (repo, project) for read in (setting_values, project_values)]
    if any(ALWAYS_STOP.search(x) or any(v in x for found in values for v in found) for x in seen) or holds_setting(seen, (repo, project)):
        return "", False
    mark = hashlib.sha256(f"{path}\0{text}".encode()).hexdigest()[:32]
    rows = subprocess.run(["git", "--no-replace-objects", "-C", str(common.parent), "cat-file", "blob", f"HEAD:{CHECKED_LIST}"],
                          capture_output=True).stdout.decode("utf-8", errors="replace").splitlines()
    return mark, any(row.split("#")[0].strip() == f"{mark} {path} QA AUDIT" for row in rows)


def unlisted(path: str, number, mark: str) -> str:
    """What a stop says of a line only the loose guess stopped (card 990): never the line itself."""
    return (f"checked list: {path}, line {number}, fingerprint {mark}: QA reads the line in the file and lists it in the "
            f"project's {CHECKED_LIST}, the auditor marks it; nobody rewrites the line")


def added_by_file(diff: str):
    """(file, added line) pairs of a git diff, as numbered_added."""
    return ((name, line) for name, _, line in numbered_added(diff))


def numbered_added(diff: str):
    """(file, line number, added line) of a git diff. A "+++" line names a file only before that file's first hunk, so an
    added line cannot pass itself off as another file."""
    name, header, number = "", True, 0
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            name, header = "", True
        elif line.startswith("@@"):
            header = False
            at = re.search(r"\+(\d+)", line)
            number = int(at[1]) if at else 0
        elif header and line.startswith("+++ "):
            name = (line[6:] if line.startswith("+++ b/") else line[4:]).rstrip("\t\r")
        elif not header and line.startswith(("+", " ")):
            if line.startswith("+"):
                yield name, number, line
            number += 1


LONG_HEX = re.compile(r"\b[A-Fa-f0-9]{40,}\b")


def numbered_pieces(repo, *args, at: str = ""):
    """numbered_added of `git diff <args>` for the secret check (card 871): every file is read as text, one with a NUL
    byte too (as its text where git has a converter for the file type, not as its own bytes), and a lone carriage return ends a line. A piece with NUL bytes comes a second time without them, as a
    UTF-16 file has one in each character. `at` is the commit the diff ends in, or the index.
    A browser screenshot carries a long hex id of its colour profile, so in a picture, told by its header and only where
    git takes it for binary (which showed no line of it before), a long hex run alone is dropped; the rest is read."""
    out = subprocess.run([*PLAIN_GIT, "-C", str(repo), "diff", "--text", "--no-ext-diff", *args], capture_output=True)
    if out.returncode:
        raise SystemExit(f"STOP: git diff failed, so nothing was checked: {out.stderr.decode('utf-8', 'replace').strip()[:200]}")
    for name, number, line in numbered_added(out.stdout.decode("utf-8", errors="replace")):
        for piece in line[1:].split("\r"):
            if LONG_HEX.search(piece) and is_picture(raw := staged_bytes(repo, name, at)) and b"\0" in raw[:8000]:
                piece = LONG_HEX.sub(" ", piece)
            yield name, number, "+" + piece
            if "\0" in piece:
                yield name, number, "+" + piece.replace("\0", "")


def added_pieces(repo, *args, at: str = ""):
    """(file, added piece) pairs, as numbered_pieces: a merge's parents number the same line differently."""
    return ((name, piece) for name, _, piece in numbered_pieces(repo, *args, at=at))


def shaped_secret(line: str, path: str = "", repo=None, project=None, notes: list = None, at: str = "", text: str = None,
                  marks: list = None) -> bool:
    """A secret shape in one added line, as both commit guards read it: a full id, in a link too, is not one when git proves it is a commit (hide_commits),
    nor is a line that only reads a password from the environment (owner, 2026-12-09), nor a value written as
    code (P120, limits above CODE_VALUE). Where a made-up value may stand, such a line is one only if it holds
    a real key format or a value from the repo's secret settings files (owner, 2026-12-09, P124). Those places
    are the MADE_UP_OK paths, and only with the repo given (P124). Nor is a bare literal or a quote-free call one (P196, above LITERAL). The built page has
    its own narrow exceptions (card 723, above BUILT_HASH), read from the index or from the commit `at` (card 871).
    `text` is the file's exact line, for the checked list (card 990, line_mark); `marks` gets the fingerprint of one not listed."""
    if path == PAGE + "/sync-manifest.json" and (MANIFEST_HASH.fullmatch(line) or proven_watched(line, repo, project, at)):
        return False
    packed = False
    if repo is not None and path.startswith(PAGE + "-dist/"):
        name = path[len(PAGE + "-dist/"):]
        if name == "source.txt":
            m = BUILT_ID.fullmatch(line)
            if m and m[1] == run_git(repo, *(("rev-parse", f"{at}:{PAGE}") if at else ("write-tree", f"--prefix={PAGE}/")), check=False).strip():
                return False
        if name == "sha256.txt":
            m = BUILT_HASH.fullmatch(line)
            if m and not {".", ".."} & set(m[3].split("/")) \
                    and m[2] == hashlib.sha256(staged_bytes(repo, f"{PAGE}-dist/{m[3]}", at)).hexdigest():
                line = f"{m[1]}  {m[3]}"
        packed = re.fullmatch(r"assets/[^/]+\.js", name)
    raw = line
    line = hide_commits(line, repo, project)
    source = SOURCE_FILE.search(path)
    py = path.endswith(".py")
    code = (LITERAL_IN_PY if py else LITERAL_IN_CODE if source else LITERAL_IN_FILE).sub(r"\1 ", ENV_READ.sub(r"\1", line))
    if source:
        code = (CALL_IN_PY if py else CALL_VALUE).sub(r"\1 ", code)
    if path.endswith((".ts", ".tsx")):
        code = TYPE_ONLY.sub(" ", code)
    code = CODE_VALUE.sub(" ", code)
    if packed:  # raw: a commit id is not excused in the packed code
        values = settings_values(str(repo))
        if project is not None:
            values |= settings_values(str(project), project_values)
        guess = BUILT_GUESS if project is not None else SHAPES
        if guess.search(code) or KEY_FORMAT.search(raw) or any(v in raw for v in values):
            return True
        new = unreviewed(code, repo, at) if project is not None else []
        if notes is not None:  # a short hash and the file, never the match: what a reviewer adds to the list
            notes += [f"{path} {short}" for short in new]
        return bool(new)
    if not SHAPES.search(code):
        return False
    if repo is None or not MADE_UP_OK.search(path):
        mark, listed = line_mark(text, path, repo, project, at)
        if mark and not listed and marks is not None:
            marks.append(mark)
        return not listed
    return bool(KEY_FORMAT.search(line)) or any(v in line for v in settings_values(str(repo)))


def shaped_lines(repo, cut: int, *args, project=None, notes=None, hints=None) -> dict:
    """{file: "line 2, 4"} of the refused lines of the staged diff, every line read, for the notes. `cut` is what the caller's
    check drops from a diff line (0: nothing, 1: the "+"). `hints` gets an `unlisted` line for each one the checked list could hold."""
    found, hints = {}, [] if hints is None else hints
    for name, number, line in numbered_pieces(repo, "--cached", *args):
        marks = []
        if shaped_secret(line[cut:], name, repo, project, notes, text=line[1:], marks=marks):
            found.setdefault(name, {})[str(number)] = True  # a line can come in several pieces
            hints += [x for x in (unlisted(name, number, m) for m in marks) if x not in hints]
    return {n: "line " + ", ".join(x) for n, x in found.items()}


def stop_line(probs: list) -> str:
    """Only a leak goes to the owner; a board row is fixed by its writer (PS59)."""
    if all(p.startswith("board row ") for p in probs):
        return "STOP: do not commit yet; fix each board row named above and run again with its tasks.md among the files (no need to ask the owner)"
    return "STOP: do not commit; tell the owner"


def scratch_problems(r: Path, files: list) -> list:
    """The check on `files` as they stand now, staged in a throwaway copy of the index; the real one is left alone
    (P191)."""
    import os
    import shutil
    import tempfile
    old = os.environ.get("GIT_INDEX_FILE")
    with tempfile.TemporaryDirectory() as tmp:
        index, copy = r / run_git(r, "rev-parse", "--git-path", "index").strip(), Path(tmp) / "index"
        if index.exists():
            shutil.copy2(index, copy)
        os.environ["GIT_INDEX_FILE"] = str(copy)
        try:
            run_git(r, "add", "--", *files)
            return commit_problems(r)
        finally:
            if old is None:
                del os.environ["GIT_INDEX_FILE"]
            else:
                os.environ["GIT_INDEX_FILE"] = old


def rec_check_commit(a) -> None:
    files = getattr(a, "files", None)
    probs = scratch_problems(root(), files) if files else commit_problems(root())
    for x in WARNINGS + probs:  # P203
        print(x)
    if probs:
        print(stop_line(probs))
        sys.exit(5)
    print("staged records ok")


VERIFY_HEAD = re.compile(r"\s*(?:(?:[-*]|\d+[.)])\s+)?\**VERIFY\b\**([^:\n]*):\**(.*)")


# The CLEAN-UP line and the lines under it, to a blank line, heading or upper-case FIELD: (a wrapped "Left: ..." stays).
CLEAN_UP = re.compile(r"(?m)^[ \t]*(?:(?:[-*]|\d+[.)])[ \t]+)?\**CLEAN-UP\b\**[^:\n]*:\**"
                      r"(.*(?:\n(?![ \t]*$|#|[ \t]*(?:[-*][ \t]+)?\**[A-Z]{2,}\b[^:\n]{0,40}:).*)*)")
# A work copy is named where those words stand right before a path (drive or scratchpad). A bare name or a path told
# some other way is not read, so prose raises no false alarm.
WORK_COPY = re.compile(r"(?i)\b(?:work[ -]?cop(?:y|ies)|work[ -]?trees?)\b[\s:`\"']*"
                       r"((?:[a-z]:|<?scratchpad>?)[ \\/]+(?:[\w.~-]+(?: [\w.~-]+)?[\\/])*[\w.~-]+)")


def cleanup_problems(n: str, text: str) -> list:
    """PS80: the result has a CLEAN-UP line, and it names every work copy the result names."""
    clean = " ".join(" ".join(CLEAN_UP.findall(text)).split())
    out = [] if clean else [f"no CLEAN-UP line in {n}: write what was removed and what is left, or nothing was made"]
    copies = sorted({re.split(r"[ \\/]+", x.rstrip("."))[-1] for x in WORK_COPY.findall(text)})
    if len(copies) == 1 and re.search(r"(?i)\b(?:the|this) work[ -]?(?:copy|tree)\b", clean):
        return out
    return out + [f"no CLEAN-UP line names work copy {c} in {n}: say it is removed, or left and who removes it"
                  for c in copies if not re.search(rf"(?i)(?<![\w-]){re.escape(c)}(?![\w-])", clean)]


def no_commit(result: str) -> bool:
    """The piece's only COMMIT line is `COMMIT: not applicable: <why>`: its runs are held to no commit (card 912)."""
    commits = [v for _, v in red_values(result, re.compile(r"()COMMIT:(.*)"))]
    return len(commits) == 1 and bool(re.match(r"not applicable:\s*\w", commits[0], re.I))


def handoff_problems(r: Path, n: str, text: str) -> tuple:
    """(stops, notes): the proof lines a builder's result still misses or gets wrong before it is handed on: COMMIT (the
    newest line last), VERIFY and RED WITHOUT FIX. Only a CLEAN-UP gap is a note (card 912). The text comes
    from tool_lines, which has judged the VERIFY lines. It runs no check (PS88)."""
    def full(s: str) -> str:
        repo = commit_repo(r, s)
        return run_git(repo, "rev-parse", s + "^{commit}").strip() if repo else ""

    out, built = [], []
    commits = [v for _, v in red_values(text, re.compile(r"()COMMIT:(.*)"))]
    if not commits:
        out.append(f"no COMMIT line in {n}: write COMMIT: <id> <subject>")
    for v in commits:
        if re.match(r"not applicable:\s*\w", v, re.I):
            continue
        m = re.match(r"`?([0-9a-f]{7,40})\b", v)
        built.append(full(m.group(1)) if m else "")
        if not built[-1]:
            out.append(f"COMMIT line does not start with a commit here in {n}: {v[:50]}")
    values = [f"{label} {v}".strip() for label, v in red_values(text, VERIFY_HEAD)]
    if not values:
        out.append(f"no VERIFY line in {n}: {RUN_IT}")
    last = built[-1] if built else ""
    newest = [v for v in values if last and any(full(x) == last for x in re.findall(r"\b[0-9a-f]{7,40}\b", v))]
    if values and last and not newest:
        out.append(f"no VERIFY line names the last COMMIT in {n}: {RUN_IT}")
    return out + red_line_problems(r, n, text), cleanup_problems(n, text)


# card 855: the NOT DONE / NOT RUN block, read as CLEAN_UP's is
NOT_DONE = re.compile(r"(?m)^[ \t]*(?:(?:[-*]|\d+[.)])[ \t]+)?\**NOT (?:DONE|RUN)\b[^:\n]*:\**"
                      r"(.*(?:\n(?![ \t]*$|#|[ \t]*(?:[-*][ \t]+)?\**[A-Z]{2,}\b[^:\n]{0,40}:).*)*)")
FULL_SELFTEST = re.compile(r"(?i)\b(?:full|every)\b(?:(?!\. )[^;\n]){0,60}?\bself-?tests?\b")


# card 842: a list of words leaked, so a full-run line is read by its structure: the whole VERIFY line is this and nothing else.
# "own selftests" is a run of some of the steps (its log ends PART, never FULL) and proves only those (card 912).
# card 829: <redacted-fixture> is what the records save writes over the quote's commit id
FULL_RUN_LINE = re.compile(
    r"(?:full check|own selftests|full selftest(?: of the (?:release [0-9]+ )?tip)?|(every selftest that reads a changed file),?)"
    r" on ([0-9a-f]{7,40}) -> exit 0, "
    r'"(?:(?:FULL (?:([0-9a-f]{7,40})|<redacted-fixture>): )?ALL PASSED of [1-9][0-9]*|all passed ([0-9a-f]{7,40})|(?(1)selftest ok|(?!)))"'
    r"(?: \((?:[A-Za-z]:)?[\w.~*-]*(?:[\\/][\w.~*-]+)+\.(?:log|txt)\))?")
FULL_RUN_FORM = 'its line with `team.py records full-line <log> <record>`, from the log `team.py records run` saved (card 912)'


def is_release(n: str) -> bool:
    """A release's record owes the full check itself, not only its own selftests (card 912)."""
    return Path(n).name.startswith("record-REL-")


def full_check_problems(r: Path, n: str, result: str, text: str) -> list:
    """PS83: a team-tool record (its newest commit changes a plugin file) that shows only focused checks is named: the
    full run comes before QA, and no brief waives it (violation 54)."""
    built = re.findall(r"(?m)^COMMIT:[ \t]*`?([0-9a-f]{7,40})\b", result)
    repo = commit_repo(r, built[-1]) if built else None
    if not repo or full_run_on(text, repo, built[-1], part=not is_release(n)):
        return []
    names = run_git(repo, "diff", "--name-only", built[-1] + "^1", built[-1], check=False).splitlines()
    if not any(x.startswith("plugins/") for x in names):
        return []
    run = "a release owes the full check itself: run it" if is_release(n) else "run every selftest that reads a changed file"
    return [f"no full-check line in {n} for {built[-1][:9]}: {run} before QA, then write {FULL_RUN_FORM}"]


def full_run_on(text: str, repo: Path, sha: str, part: bool = True) -> bool:
    """A VERIFY line that is a FULL_RUN_LINE and nothing else, its run on `sha` or a later commit that holds it (PS94). A
    commit in the quote is the line's own (card 842). `part`: a run of the card's own selftests will do (card 912)."""
    for label, v in red_values(text, VERIFY_HEAD):
        m = None if label.strip() or v.startswith("own ") and not part else FULL_RUN_LINE.fullmatch(v)
        if not m:
            continue
        ran, quoted = m[2], m[3] or m[4] or m[2]
        if (ran.startswith(quoted) or quoted.startswith(ran)) and subprocess.run(
                ["git", "-C", str(repo), "merge-base", "--is-ancestor", sha, ran], capture_output=True).returncode == 0:
            return True
    return False


# card 842: the SCREENS line and the lines under it, read as CLEAN_UP's is
SCREENS = re.compile(CLEAN_UP.pattern.replace("CLEAN-UP", "SCREENS"))


def brief_problems(n: str, parts: dict) -> list:
    """The part of qa_start_problems a brief can answer before the build: owner words and screens (card 912)."""
    out = []
    if not parts["Owner words"]:
        out.append(f"QA cannot start: ## Owner words is empty in {n}")
    screens = " ".join(" ".join(SCREENS.findall(parts["Brief"] + "\n" + parts["Result"])).split())
    if re.fullmatch(r"(?i)\W*(?:(?:none|nothing|not applicable|n/a)\W*)?", screens):
        out.append(f"QA cannot start: no screen list in {n}: write SCREENS: <the screens to check> or SCREENS: none: <why>")
    return out


def owed_on_release(r: Path, n: str, result: str) -> bool:
    """card 1013: a single app card, whose full check runs once on the release join: plain commits on top of the live version,
    each on a COMMIT line of this Result. In any doubt False, so the stop stays."""
    built = re.findall(r"(?m)^COMMIT:[ \t]*`?([0-9a-f]{7,40})\b", result)
    if re.search(r"(?i)release|join", Path(n).name):  # made with cherry-pick, no merge commit shows it
        return False
    if is_release(n) or not built or re.search(r"(?m)^RUN WITHDRAWN\b", result):  # the withdrawn run can be a red full check
        return False
    try:
        if repo_top(r)[1]:
            return False
        ids = [run_git(r, "rev-parse", "--verify", x + "^{commit}").strip() for x in built]
        last = ids[-1]
        if any(commit_repo(x, last) for x in repos(r)[1:]):
            return False
        said = COMMIT_ID.findall(" ".join(re.findall(r"(?m)^COMMIT:.*", result)))
        if run_git(r, "rev-list", "--max-count=1", *said, "^" + last):  # one the newest does not hold: QA would test only a part
            return False
        between = [x.split() for x in run_git(r, "rev-list", "--parents", f"refs/remotes/origin/main..{last}").splitlines()]
        return bool(between) and all(len(x) == 2 and x[0] in ids for x in between) and not run_git(
            r, "diff", "--name-only", "--no-renames", last + "^1", last, "--", "plugins/")
    except SystemExit:  # no live version, or git cannot read a commit
        return False


def qa_start_problems(r: Path, n: str, text: str, qa: bool) -> tuple:
    """(stops, notes). card 842 step 3: testing starts only with a clean full check on the newest commit, the owner's words
    and the screens to check on record. rec_handoff judges the proof lines. It reads the record and looks up no saved run.
    A piece with no commit owes the full check only with `--qa` (card 912); a single app card's is a note (card 1013)."""
    parts = sections(text)
    built = re.findall(r"(?m)^COMMIT:[ \t]*`?([0-9a-f]{7,40})\b", parts["Result"])
    repo = commit_repo(r, built[-1]) if built else None
    out, notes = [], []
    if (qa or not no_commit(parts["Result"])) and not (repo and full_run_on(parts["Result"], repo, built[-1], part=not is_release(n))):
        if owed_on_release(r, n, parts["Result"]):
            notes.append(f"no full check on {built[-1][:9]} in {n}: full check owed on the release join")
        else:
            out.append(f"QA cannot start: no clean full check on the newest commit in {n}: run it, then write {FULL_RUN_FORM}")
    return out + brief_problems(n, parts), notes


def owed_problems(r: Path, parts: dict, text: str) -> list:
    """card 855: QA's latest verdict is a PASS while ## Result still owes a full selftest run, and no VERIFY line of the
    record shows one, exit 0, on the newest commit or a later one that holds it (PS94)."""
    result, verdicts = parts["Result"], QA_ROUND.findall(parts["QA"])
    owes = any(not re.match(r"\s*(?:none|nothing)\b", block, re.I) and FULL_SELFTEST.search(" ".join(block.split()))
               for block in NOT_DONE.findall(result))
    owes = owes or any(FULL_SELFTEST.search(x) and re.search(r"\bOWED\b", x) for x in result.splitlines())
    built = re.findall(r"(?m)^COMMIT:[ \t]*`?([0-9a-f]{7,40})\b", result)
    repo = commit_repo(r, built[-1]) if built else None
    if not (owes and verdicts and verdicts[-1] == "PASS" and repo):
        return []
    if full_run_on(text, repo, built[-1], part=False):
        return []
    return [f"QA says PASS but a full selftest run is still owed on {built[-1][:9]}: run it, then add {FULL_RUN_FORM}"]


# card 842: a builder's open point, under these labels, and the mark that it was put to the owner or settled
OPEN_POINT = re.compile(NOT_DONE.pattern.replace(r"NOT (?:DONE|RUN)\b", r"(?:OPEN LIMITS|NEW LIMITS|ASK PENDING|PENDING)\b")
                        .replace(r"(?:[-*][ \t]+)?", ""))  # a bullet under the label is part of the point
PUT_TO_OWNER = re.compile(r"(?i)(?<!not )(?<!yet )(?<!to )(?<!be )(?<!never )(?<!neither )(?<!not marked )(?<!not marked as )"
                          r"\b(?:settled|put to (?:the )?owner|asked (?:of )?the owner)\b")


def unsettled_problems(n: str, parts: dict) -> list:
    """card 842: an open point in ## Result is not marked, looked at before any PASS too (card 912). An answer is not
    required. A marked label line covers its block; else each bullet under it is judged, and the label's own text too
    unless it ends with a colon."""
    bullet = r"(?:[-*]|\d+[.)]) "
    result = re.sub(rf"\n(?:[ \t]*\n)+(?=[ \t]*{bullet})", "\n", parts["Result"])  # a blank line ends no list
    for m in OPEN_POINT.finditer(result):
        label = m.group(0).split("\n")[0]
        if PUT_TO_OWNER.search(label):
            continue
        head, _, rest = m.group(1).partition("\n")
        items, first = [m.group(1)], re.search(rf"(?m)^([ \t]*){bullet}", rest)
        if first:
            lead, *items = re.split(rf"(?m)^(?={first[1]}{bullet})", rest)
            head = f"{head}\n{lead}".strip()
            if re.match(rf"[ \t]*{bullet}", label):  # the label is a list item: its sibling fields are no points
                items = [x for x in items if OPEN_POINT.match(x) or not re.match(rf"\s*{bullet}\**[A-Z-]{{2,}}[^:\n]*:", x)]
            if head and not head.endswith(":"):
                items.insert(0, head)
        for item in [x for x in items if x.strip()] or [""]:
            if not (re.match(r"\W*(?:none|nothing)\b", item, re.I) or PUT_TO_OWNER.search(" ".join(item.split()))):
                return [f"an open point is not marked in {n}: {' '.join(m.group(0).split())[:60]}; "
                        "put it to the owner and mark it `settled` under ## Result"]
    return []


# card 866: a command is a program or script with at least one argument, in backticks on a brief's VERIFY line
RUNNER = re.compile(r"(?i)^(?:python3?|py|node|npm|npx|pnpm|yarn|git|grep|rg|pytest|cargo|go|make|bash|sh|gh|dotnet|flutter|gradlew|mvn|swift|tsc)$|\.(?:py|mjs|cjs|js|sh|ps1)$")
NOT_SHOWN = re.compile(NOT_DONE.pattern.replace("(?:DONE|RUN)", "(?:DONE|RUN|PROVEN)"))


def command_words(text: str) -> list:
    """The words two writings of one command share: no interpreter, its flags, settings, placeholders or folders."""
    # card 939: NAME="a value" is a setting, value and all; not inside another quoted word or in code after -c
    text = re.sub(r"""(\w+=(?:"[^"\n]*"|'[^'\n]*'))(?!\S)|-c\s[\s\S]*|(?:"[^"]*"|'[^']*'|\S)+""",
                  lambda m: " " if m[1] else m[0], text)
    words = (w.rstrip(",.;:()").replace("\\", "/").rsplit("/", 1)[-1]
             for w in re.sub(r"<[^<>]*>|\.\.\.|[\"'`]", " ", text).split()
             if w not in ("-B", "-I", "-u") and not re.match(r"[A-Z_]+=|(?:python3?|py)(?:\.exe)?$", w, re.I))
    return [w for w in words if w]


def selftest_part(command: str) -> set:
    """The part a records selftest is narrowed to: such a run is never the whole one (card 930)."""
    return set(re.findall(r"""(?i)\bTEAM_SELFTEST_PART=["']?(\w+)""", command))


def brief_commands(brief: str) -> list:
    return [part for _, value in red_values(brief, VERIFY_HEAD) for quoted in re.findall(r"`([^`\n]+)`", value) for part in quoted.split(" && ")]


def is_check(command: str) -> bool:
    # `env` with its -i and -u NAME, and settings, in front say nothing: the command behind them decides (cards 937, 939)
    command = re.sub(r"""^\s*(?:(?:\S*[\\/])?(?i:env(?:\.exe)?)(?!\S)(?:\s+(?:-i|-u\s+\S+)(?!\S))*)?"""
                     r"""(?:\s*(?=["']?\w+=)(?:"[^"]*"|'[^']*'|<[^<>]*>|\S)+)*""", "", command)
    raw, words = command.split(), command_words(command)
    return not (len(raw) < 2 or not RUNNER.search(raw[0].replace("\\", "/").rsplit("/", 1)[-1])
                or "commit-team" in words or words[:2] == ["git", "archive"])


def brief_command_problems(n: str, brief: str, result: str) -> list:
    """card 866: each such command is in a VERIFY line of the result, or under NOT DONE / NOT RUN / NOT PROVEN.
    shortcut: the words are matched in any order, and prose without backticks is not read."""
    # the command `records run` wrote is taken whole; a full or part run's line names none, so it shows none (card 912)
    heads = [m[1] for m in (RUN_LINE.fullmatch(v) for _, v in red_values(result, VERIFY_HEAD)) if m]
    shown = [(set(command_words(x)), selftest_part(x)) for x in heads] + [(set(command_words(x)), set()) for x in NOT_SHOWN.findall(result)]
    out = []
    for command in brief_commands(brief):
        if is_check(command) and not any(
                set(command_words(command)) <= have and part <= selftest_part(command) for have, part in shown):
            out.append(f"the brief's VERIFY command `{command}` is not in {n}: run it and have its VERIFY line, "
                       f"or list it under NOT DONE, NOT RUN or NOT PROVEN")
    return out


# as NOT_DONE's block, and it stops at an upper-case word at the left margin too (a long "DEVIATIONS (...):" heading)
OWNER_BLOCK = re.compile(NOT_DONE.pattern.replace("NOT (?:DONE|RUN)", "OWNER ANSWERS").replace("|#|", "|#|[A-Z]{3,}\\b|"))
# a question id, a memory id, a numbered rule or requirement, or a record file
ANSWER_ID = re.compile(r"\b(?:[0-9a-f]{16}|M\d{4,}|(?:R|P|PS)\d+)\b|[\w-]\.md\b")


def answer_id_problems(n: str, result: str) -> list:
    """card 866: an OWNER ANSWERS entry (each bullet, else the whole value) that declares a change points to its
    answer. "none" and "not applicable" declare none, unless they quote an answer (a quote beside "owner" or "answer")."""
    out = []
    for block in OWNER_BLOCK.findall(result):
        entries, depth = [], None
        for line in block.splitlines():
            item = RED_ITEM.match(line.lstrip())
            indent = len(line) - len(line.lstrip())
            if item and (depth is None or indent <= depth):
                depth = indent
                entries.append(line.lstrip()[item.end():])
            elif entries:
                entries[-1] += " " + line.strip()
        for entry in entries or [" ".join(block.split())]:
            none = re.match(r"[\s*`_]*(?:none|nothing|not applicable|n/a)\b", entry, re.I)
            if entry.strip() and not (none and not (owner_quotes(entry) and re.search(r"(?i)\b(?:owner|answer)", entry))) and not ANSWER_ID.search(entry):
                out.append(f"OWNER ANSWERS names no answer in {n}: {entry.strip()[:60]}; add its question id, M####, "
                           f"rule number or record .md file")
    return out


# card 912: a check's result is written by the command that ran it, never typed, in every record.
RUNS_DIR = "TEAM_RUNS_DIR"  # another folder for the logs and receipts, for a selftest
RUN_IT = "run it with `team.py records run --record <record> -- <command>`, which writes the line"
RUN_LINE = re.compile(r"`([^`]+)` on [0-9a-f]{7} -> exit 0 \(runs/\w+\.log\)")
WITHDRAWN = re.compile(r"RUN WITHDRAWN: runs/(\w+)(?:\.log)?: +(?=.*\w)(.+)")


def runs_dir() -> Path:
    return Path(os.environ.get(RUNS_DIR) or Path.home() / ".claude" / "claudia-team-setup" / "runs")


def record_place(p: Path) -> tuple:
    """(work tree, path in it, the repo's first commit) of a record: the same from every drive and work copy (card 912)."""
    p = Path(os.path.realpath(p))
    top = run_git(p.parent, "rev-parse", "--show-toplevel", check=False).strip()
    if not top:
        return p.parent, p.name, ""
    first = run_git(top, "rev-list", "--max-parents=0", "HEAD", check=False).split()
    return Path(top), p.relative_to(os.path.realpath(top)).as_posix(), first[-1] if first else ""


def receipt_tag(place: tuple) -> str:
    return hashlib.sha256(f"{place[2]}\n{place[1]}".encode()).hexdigest()[:16]


def save_receipt(name: str, receipt: dict) -> None:
    part = runs_dir() / f"{name}.tmp"
    part.write_text(json.dumps(receipt), encoding="utf-8")
    os.replace(part, runs_dir() / f"{name}.json")  # never half a file


def run_receipts(names: str) -> list:
    return [json.loads(f.read_text(encoding="utf-8")) for f in runs_dir().glob(names)]


# the version folder of the installed plugin, in an argument that is a path into it
PLUGIN_VERSION = re.compile(r"^((?:[A-Za-z]:)?[\\/](?:[^\\/:]+[\\/])*?plugins[\\/]cache[\\/]claudia-team-setup[\\/]claudia-team-setup[\\/])"
                            r"[0-9]+\.[0-9]+\.[0-9]+(?=[\\/])")


def run_key(x: dict) -> tuple:
    """What makes two runs the same check: the command, with the commit it ran on and the installed plugin's version left open (card 990)."""
    return tuple(PLUGIN_VERSION.sub(r"\1<version>", COMMIT_ID.sub(lambda m: "<commit>" if x["commit"].startswith(m[0]) else m[0], arg))
                 for arg in x["argv"])


def own_command(args) -> set:
    """The words of the command itself, of a run or in the brief: without the interpreter, settings, `env` and heavy.py in
    front of it. shortcut: a placeholder other than the commit that the run filled in, such as <out>, makes it another command."""
    args = list(args)
    while args:
        first = args[0].strip("\"'")
        name = re.sub(r".*[\\/]", "", first)
        if re.match(r"\w+=", first) or re.fullmatch(r"(?i)(?:env|python3?|py)(?:\.exe)?|-[BIu]", name):
            args = args[1:]
        elif name == "heavy.py" and args[1:2] in (["run"], ["check"]):
            args = args[4 if args[2:3] == ["--commit"] else 2:]
        else:
            break
    return set(command_words(" ".join(re.sub(r".*[\\/]", "", x) for x in args)))  # no folders: a name can hold a space


# what a VERIFY line says of a run that was made
OUTCOME = re.compile(r"(?i)->|\bexit(?: code)?:? *\d|\b(?:un)?(?:pass(?:ed|es)?|fail(?:ed|s|ure)?|ok|green|success\w*)\b|\b\d+ of \d+\b")


def only_instructs(text: str) -> bool:
    """Whether the paragraph `text` opens with, a VERIFY line and all to the next blank line or heading, tells what to run and
    claims no run: no outcome word, no commit id, no number outside backticks but a round's, and no OUTPUT field, whatever it says.
    shortcut: an outcome in other words, such as "all fine", is not seen."""
    said = re.split(r"\n[ \t]*(?:\n|#)", text)[0]
    if re.search(r"(?im)^[ \t]*(?:(?:[-*]|\d+[.)])[ \t]+)?\**OUTPUT\b[^:\n]*:", said):
        return False
    return not (OUTCOME.search(said) or COMMIT_ID.search(said.lower()) or re.search(r"\d", re.sub(r"`[^`\n]*`|(?i:\bround\s+\d+\b)", "", said)))


def tool_lines(r: Path, n: str, text: str) -> tuple:
    """card 912: (stops, the text with only the VERIFY lines that count, notes). A line counts when it equals its receipt's,
    is the newest run of its command for this record, passed on the newest commit (a full run also on a later one that holds
    it, PS94) and its log is unchanged. No text near it is read."""
    place = record_place(r / n)
    try:
        runs = run_receipts(receipt_tag(place) + "-*.json")
        newest = {}
        for x in runs:
            newest[run_key(x)] = max(newest.get(run_key(x), 0), x["order"])
        by_line = {x["line"]: x for x in runs}
        full_logs = {x["log"] for x in runs if x["full"]}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        return [f"a run receipt cannot be read for {n}: {e!r}"], text, []
    whole = Path(n).name.startswith("record-")
    result = sections(text)["Result"] if whole else text
    built = re.findall(r"(?m)^COMMIT:[ \t]*`?([0-9a-f]{7,40})\b", result)
    repo = commit_repo(r, built[-1]) if built else None
    last = run_git(repo, "rev-parse", built[-1] + "^{commit}").strip() if repo else ""

    def why_not(x: dict) -> str:
        if x["order"] < cut["order"]:
            return f"does not count, runs/{cut['log']} was withdrawn after this pass: run it again"
        holds = no_commit(result) or x["commit"] == last or x["log"] in full_logs and repo and subprocess.run(
            ["git", "-C", str(repo), "merge-base", "--is-ancestor", last, x["commit"]], capture_output=True).returncode == 0
        if not holds:
            return f"ran on {x['commit'][:9]}, not on the newest commit {last[:9] or '(none)'}: run it again there (one record per repository)"
        log = runs_dir() / (x["log"] + ".log")
        if not log.is_file() or hashlib.sha256(log.read_bytes()).hexdigest() != x["sha256"]:
            return f"has no log as it was saved, runs/{x['log']}.log: run it again"
        return ""

    stops, notes, gone, out, host, later, brief, cut = [], [], set(), [], None, None, None, {"order": 0}
    asked = {x: re.findall(r"""(?:"[^"]*"|'[^']*'|\S)+""", re.sub(r"<[^<>]*>", "<>", x))
             for x in brief_commands(sections(text)["Brief"])} if whole else {}
    same = lambda x, args: own_command(run_key(x)) == own_command(run_key({**x, "argv": args}))
    for line in re.findall(r"(?m)^RUN WITHDRAWN\b.*", result):
        m = WITHDRAWN.fullmatch(line.rstrip())
        x = m and next((x for x in runs if x["log"] == m[1] and not x["ok"]), None)
        said = subprocess.list2cmdline(x["argv"]) if x else ""
        if not x:
            stops.append(f"a RUN WITHDRAWN line in {n} needs a failed or stopped run of this record and a reason, as "
                         f"`RUN WITHDRAWN: runs/<log>: <reason>`: {line.strip()[:60]}")
        elif any(same(x, args) for args in asked.values()):
            stops.append(f"a RUN WITHDRAWN line in {n} is for a command the brief names, `{said[:60]}`: take the RUN WITHDRAWN line out, "
                         "fix the check and run it again")
        else:  # no pass from before it counts, whatever the command
            gone.add(m[1])
            cut = max(cut, x, key=lambda run: run["order"])
            notes.append(f"in {n} the run of `{said[:60]}`, runs/{m[1]} is withdrawn: {m[2]}")
    # any other form that holds all words of the brief's command: that command itself passes after it, NOT RUN does not do
    for x in [x for x in runs if x["log"] in gone]:
        for command, args in asked.items():
            if is_check(command) and set(command_words(command)) <= set(command_words(" ".join(x["argv"]))) and not any(
                    p["ok"] and p["order"] == newest[run_key(p)] and same(p, args)
                    and selftest_part(" ".join(p["argv"])) <= selftest_part(command) and not why_not(p) for p in runs):
                stops.append(f"the RUN WITHDRAWN line for runs/{x['log']} in {n} needs a pass of the brief's `{command}` after it, "
                             "on the newest commit: run it, a NOT RUN, NOT DONE or NOT PROVEN entry does not stand in for it")
    for x in runs:
        if x["order"] == newest[run_key(x)] and not x["ok"] and x["log"] not in gone:  # also when its line was taken out
            stops.append(f"the newest run of `{subprocess.list2cmdline(x['argv'])[:60]}` in {n} "
                         + ("did not pass" if x["line"] else "has not ended, or was stopped") + f", runs/{x['log']}: fix it and run it again")
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if BLOCK_START.match(line):
            exact, later, brief = SECTION_HEAD.match(line), LATER_HEAD.match(line), whole and BRIEF_HEAD.match(line)
            host = exact[1] if exact else host
        if not VERIFY_HEAD.match(line) or host in ("Owner words", "Brief") and not later:
            out.append(line)
            continue
        x, judged = by_line.get(line), not whole or host == "Result" or later and later[1] == "Result"
        judged = judged and not (brief and only_instructs("\n".join(lines[i:])))
        why = ""
        if not x:
            why = f"a VERIFY line in {n} is not one the tool wrote for it: {line.strip()[:60]}; {RUN_IT}"
        elif x["ok"] and x["order"] == newest[run_key(x)] and (why := why_not(x)):
            why = f"a VERIFY line in {n} {why}"
        if why and judged:
            stops.append(why)
        counts = x and x["ok"] and x["order"] == newest[run_key(x)] and not why
        out += [line if counts else "", ""]
    return stops, "\n".join(out), notes


def rec_handoff(a) -> None:
    """Read from disk, so it sees an unstaged record and one in a git-ignored .handoff/ (PS88)."""
    r, probs, notes = root(), [], []
    for n in a.files:
        p = r / n
        text = p.read_text(encoding="utf-8-sig", errors="replace") if p.is_file() else ""
        if a.brief:
            probs += brief_problems(n, sections(text)) if text.strip() else [f"nothing to check in {n}: no file or an empty one"]
            continue
        stops, text, soft = tool_lines(r, n, text) if text.strip() else ([], text, [])
        notes += soft
        probs += stops
        record = p.name.startswith("record-") and text
        if a.qa or record:  # card 912: one check, so the builder sees what QA would, save the full check of a piece with no commit
            stops, soft = qa_start_problems(r, n, text, a.qa)
            probs += stops
            notes += soft
        if record:
            parts = sections(text)
            owed = owed_problems(r, parts, text)
            probs += owed or full_check_problems(r, n, parts["Result"], text)
            probs += unsettled_problems(n, parts)
            probs += brief_command_problems(n, parts["Brief"], parts["Result"]) + answer_id_problems(n, parts["Result"])
            text = parts["Result"]
        stops, soft = handoff_problems(r, n, text) if text.strip() else ([f"nothing to check in {n}: no file or an empty ## Result"], [])
        probs += stops
        notes += soft
    for x in [f"warning: {x}" for x in notes] + probs:
        print(x)
    if probs:
        print(f"NOT ready to {'build' if a.brief else 'hand on'}: add what is named above and run again")
        sys.exit(5)
    if a.brief:
        print(f"brief ok: {len(a.files)} record(s) with owner words and a SCREENS line; nothing else was checked")
        return
    print(f"hand-off ok: {len(a.files)} record(s), proof lines present and no failure written in them (it runs no check)")


# card 912: the runner's own last line, whole, with the commit it ran on
LOG_PASS = re.compile(r"(?:FULL|PART) ([0-9a-f]{7,40}): (ALL PASSED of [1-9][0-9]*)|all passed ([0-9a-f]{7,40})")


def log_verdict(raw: bytes) -> tuple:
    """(commit, quote, label) of the one full or part run a saved log says passed; every line that names one must have passed. The
    checks' own output is not read: passed_run() proves the log by its receipt (card 912)."""
    text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", errors="replace")
    said = [x.rstrip() for x in text.splitlines() if re.match(r"FULL\b|\s*(?:FULL|PART) [0-9a-f]{7,40}:|all passed [0-9a-f]{7}", x)]
    runs = [LOG_PASS.fullmatch(x) for x in said]
    if not said:
        raise ValueError('no line "FULL <commit>: ALL PASSED of <n>", "PART <commit>: ALL PASSED of <n>" or "all passed <commit>"')
    if not all(runs):
        raise ValueError(f"a full run did not pass: {said[runs.index(None)].strip()[:60]}")
    if len({m[1] or m[3] for m in runs}) > 1:
        raise ValueError("it holds full runs of more than one commit")
    m, label = runs[-1], "own selftests" if any(x.startswith("PART") for x in said) else "full check"
    return (m[1], m[2], label) if m[1] else (m[3], f"all passed {m[3][:7]}", label)


def put_line(raw: bytes, line: str, old=()) -> bytes:
    """The record's bytes with `line` at the end of the bare ## Result, and the `old` lines taken out of it (card 912)."""
    text = raw.decode("utf-8")  # a record in another encoding is refused, not rewritten
    eol = "\r\n" if "\r\n" in text else "\n"
    at = next((m.end() for m in SECTION_HEAD.finditer(text) if m[1] == "Result"), None)
    if at is None:
        raise ValueError("no bare ## Result heading")
    end = BLOCK_START.search(text, at)
    head, tail = text[at:end.start() if end else len(text)], text[end.start():] if end else ""
    head = text[:at] + "".join(x for x in head.splitlines(True) if x.rstrip("\r\n") not in old)
    return (head.rstrip() + eol * 2 + line + eol + (eol + tail if tail else "")).encode("utf-8")


def with_full_line(r: Path, n: str, raw: bytes, log: str, sha: str, quote: str, label: str) -> tuple:
    """(the record's bytes with its full-check line, that line), or (the same bytes, "") when it has one (card 912)."""
    text = raw.decode("utf-8").lstrip("\ufeff")
    result = sections(tool_lines(r, n, text)[1])["Result"]
    built = re.findall(r"(?m)^COMMIT:[ \t]*`?([0-9a-f]{7,40})\b", result)
    repo = commit_repo(r, built[-1]) if built else None
    if not repo:
        raise ValueError("no COMMIT line that starts with a commit here under ## Result")
    if full_run_on(result, repo, built[-1], part=label == "own selftests"):
        return raw, ""
    # the full id is judged, the short one written: the save guard reads a 40-character id as a secret
    if not full_run_on(f'VERIFY: full check on {sha} -> exit 0, "ALL PASSED of 1"', repo, built[-1]):
        raise ValueError(f"the log's run is on {sha[:9]}, which is not the newest commit {built[-1][:9]} or a later one that holds it")
    line = f'VERIFY: {label} on {sha[:7]} -> exit 0, "{quote}" (runs/{log}.log)'
    new = put_line(raw, line)
    if not full_run_on(sections(new.decode("utf-8").lstrip("\ufeff"))["Result"], repo, built[-1]):
        raise ValueError("its layout does not take the line")
    return new, line


def passed_run(log: Path, raw: bytes, sha: str) -> dict:
    """The receipt of the run that saved this log, passed on `sha` with no newer failure of it there (card 912)."""
    for f in runs_dir().glob(f"*-{log.stem}.json") if re.fullmatch(r"\w+", log.stem) else ():
        x = json.loads(f.read_text(encoding="utf-8"))
        if x["ok"] and x["sha256"] == hashlib.sha256(raw).hexdigest() and x["commit"].startswith(sha):
            if any(y["order"] > x["order"] and not y["ok"] and (y["commit"], run_key(y)) == (x["commit"], run_key(x))
                   for y in run_receipts(f.name.split("-")[0] + "-*.json")):
                raise ValueError("a newer run of the same check on that commit did not pass")
            return x
    raise ValueError(f"{log} is not the log of a passing `team.py records run` on {sha[:9]}")


def rec_full_line(a) -> None:
    """card 912: write the full-check line from a full run's saved log into each record, or into none and say why."""
    r, bad, new = root(), [], {}
    try:
        saved = Path(a.log).read_bytes()
        sha, quote, label = log_verdict(saved)
    except (OSError, ValueError) as e:
        print(f"not proven by {a.log}: {e}\nnothing written")
        sys.exit(5)
    for n in a.files:
        try:
            if not Path(n).name.startswith("record-"):
                raise ValueError("not a record-<piece>.md file")
            raw = (r / n).read_bytes()
            new[n] = (raw, *with_full_line(r, n, raw, Path(a.log).stem, sha, quote, label))
        except (OSError, ValueError) as e:
            bad.append(f"{n}: {e}")
    try:
        ran = passed_run(Path(a.log), saved, sha)
    except (OSError, ValueError, KeyError) as e:
        bad.append(f"not proven: {e}")
    if bad:
        print("\n".join(bad + ["nothing written"]))
        sys.exit(5)
    for n, (raw, text, line) in new.items():
        if line:  # the run's own order and command stay, so a newer run of it still wins
            save_receipt(f"{receipt_tag(record_place(r / n))}-{ran['log']}-full", {**ran, "line": line, "full": True, "record": record_place(r / n)[1]})
            (r / n).write_bytes(text)
        print(f"{n}: " + (f"{label} line written for {sha[:7]}" if line else f"has a {label} line already, not changed"))


def inline_shell(argv: list) -> str:
    """The shell in argv that is given its commands as text, behind heavy.py or env too, or "". Its exit code can be
    another program's than the one the line names (card 912)."""
    for i, arg in enumerate(argv):
        name, rest = re.sub(r"\.(?:exe|cmd|bat)$", "", re.split(r"[\\/]", arg.lower())[-1]), argv[i + 1:]
        if name == "cmd" and any(re.match(r"(?i)/{1,2}[ckr]", x) for x in rest):
            return name
        if name in ("powershell", "pwsh") and rest:
            flags = [x[1:].lower() for x in rest if re.match(r"[-/]\w", x)]
            first = next((x for x in flags if x in ("ec", "cwa") or any(w.startswith(x) for w in ("file", "encodedcommand", "commandwithargs"))), "")
            if not first.startswith("f"):
                return name
        if name in ("bash", "sh", "dash", "zsh", "ksh", "fish", "ash"):
            for before, x in zip(["", *rest], rest):
                if re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*|--command(?:=.*)?", x):
                    return name
                if not x.startswith(("-", "+")) and not re.fullmatch(r"[-+]\w*[oO]|--rcfile|--init-file", before):
                    break  # a script file: what follows is its own
    return ""


def changed_files(top: str, untracked: str) -> list:
    """What differs from HEAD in a work copy, .handoff/ aside, with the files git is told not to look at (card 912)."""
    mine = ("--", ":/", ":(top,exclude).handoff")
    return run_git(top, "status", "--porcelain", f"--untracked-files={untracked}", "--ignore-submodules=none", *mine).splitlines() + [
        x for x in run_git(top, "ls-files", "-v", *mine).splitlines() if x[0] == "S" or x[0].islower()]


def whole_test(argv: list, head: str) -> bool:
    """A whole test (card 945): it goes through `heavy.py run` and names the commit, with no step numbers after it."""
    for i, (tool, verb) in enumerate(zip(argv, argv[1:])):
        if re.split(r"[\\/]", tool)[-1] == "heavy.py" and verb == "run":
            at = next((n for n, x in enumerate(argv) if n > i and COMMIT_ID.fullmatch(x) and head.startswith(x)), None)
            return at is not None and not any(x.isdigit() for x in argv[at + 1:])
    return False


def practice_push(top: str, sha: str, record: Path) -> list:
    """Card 945: what a push of `sha` would stop for and the long test cannot change, one line each with what to do. It asks the
    push's own checks, pushes nothing and writes no ready receipt; what is not due yet is printed only, save a merge a
    join's record leaves out (card 1013). A fault here never keeps a test from starting. It judges from the main
    checkout: a work copy has no approval list and only the committed records."""
    def main_of(at) -> Path:
        common = Path(run_git(at, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
        return common.parent if common.name == ".git" else Path(at)

    def said(gate, *args) -> str:
        """Why a push check stops, or ""; any other failure is a fault, not a stop."""
        try:
            gate(*args)
        except SystemExit as e:
            if not str(e).startswith("STOP: "):
                raise
            return str(e)[6:].split("; nothing pushed")[0]
        return ""

    from unittest import mock
    print(f"practice push of {sha[:7]} (1 to 3 minutes)", flush=True)
    try:
        repo = main_of(top)
        team = repo_top(repo)[1]
        project = main_of(record_place(record)[0])
        folder = project if team else repo
        origin = repo / re.sub(r"^file://(?:/(?=\w:))?", "", run_git(repo, "remote", "get-url", "origin").strip())
        unfit = ("its origin is a copy on this computer, whose main can be old" if origin.is_dir() and run_git(origin, "remote").strip() else
                 "" if team or os.path.samefile(project, repo) else "the record is in another checkout")
        if unfit:  # not the repository the push will judge
            print(f"nothing here stops the test: {unfit}; a git worktree gets the full check")
        for at in {repo, folder}:  # no pipes and a time limit, so a dead network cannot hold the test
            subprocess.run(["git", "-C", str(at), "fetch", "-q", "origin", "main"], check=True, timeout=60, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = run_git(repo, "rev-parse", "--verify", "origin/main^{commit}").strip()
        if subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", base, sha]).returncode:
            print(f"not on top of the live version {base[:7]}, so a push would stop; not looked at further")
            return []
        records = {f: f.read_text(encoding="utf-8", errors="replace") for f in record_files(folder)}
        if not records:
            raise ValueError(f"no records in {folder.as_posix()}/.handoff")
        records[record] = record.read_text(encoding="utf-8", errors="replace")
        named = {}  # id -> the records that name it, as cover_gate reads them
        for f, text in records.items():
            ids = [i for label, v in red_values(sections(text)["Result"], ID_HEAD) if label.lower().startswith("commit") for i in lead_ids(v)]
            ids += [x[0] for _, verdict, x in record_verdicts(text, f.name) if verdict == "PASS" and len(set(x)) == 1]
            for i in ids:
                named.setdefault(i, set()).add((f.relative_to(folder) if f.is_relative_to(folder) else f).as_posix())
        judged = judged_commits(repo, base, sha, team)
        todo = [c for c in run_git(repo, "rev-list", "--reverse", "--topo-order", f"{base}..{sha}").split()
                if c not in judged and not records_only(repo, c, team)]
        homes = {c: sorted(set().union(*(files for i, files in named.items() if c.startswith(i)))) for c in todo + judged[-1:]}

        later = [said(review_gate, repo, base, sha, folder, None), *said(cover_gate, repo, base, sha, folder).split("; ")]
        later += [f"verdicts for {c[:7]} go into {', '.join(homes[c]) or 'the record that names it, none does yet'}"
                  for c in homes if any(c[:7] in x for x in later)]
        page = said(page_gate, repo, sha, None)
        print("not looked at: the private words; the real push checks them")
        for x in filter(None, later + [page if "not audited" in page else ""]):
            print(f"{'a FAIL stands' if 'that stands' in x else 'not due yet'}: {x}")

        stops = []
        bare = [c[:7] for c in todo if not homes[c]]
        if bare:
            stops.append(f"{', '.join(bare)} on no COMMIT line: put `COMMIT: <id> <subject>` for each under ## Result of its record")
        # card 1013: an older join's record gets no verdicts any more, so this join's record has to name its merges
        me = (record.relative_to(folder) if record.is_relative_to(folder) else record).as_posix()
        owed = next((x for x in later if "no record that names it" in x), "")
        merges = run_git(repo, "rev-list", "--merges", f"{base}..{sha}").split() if re.search(r"(?i)release|join", record.name) else ()
        lost = [c[:7] for c in todo if c in merges and homes[c] and me not in homes[c] and c[:7] in owed]
        if lost:
            stops.append(f"{', '.join(lost)} named only in another record: put `COMMIT: <id> <subject>` and `RED WITHOUT FIX: <id>: none: "
                         f"a merge` for each under ## Result of {me}, above the tip's own COMMIT line")
        # page_gate names the page's missing approval first, so what comes after it there is asked here
        with mock.patch.dict(os.environ, GIT_HTTP_LOW_SPEED_LIMIT="1", GIT_HTTP_LOW_SPEED_TIME="60"):  # it fetches by itself
            stale, source = page_stale(sha, repo, folder if folder != repo else None)
        if stale and not source and run_git(repo, "diff", "--name-only", base, sha, "--", PAGE, f":(exclude){PAGE}/sync.mjs",
                                            f":(exclude){PAGE}/.gitattributes"):
            stops.append(f"the Claudia page copy is stale for {len(stale)} file(s) (first: {stale[0]}): run the page sync (sync.mjs) and commit it")
        has = lambda path: run_git(repo, "ls-tree", "--name-only", sha, "--", path).strip()
        if has(f"{PAGE}/overlay/build.mjs") and not (has(f"{PAGE}-dist/hub.html") and has(f"{PAGE}-dist/sha256.txt") and
                run_git(repo, "show", f"{sha}:{PAGE}-dist/source.txt", check=False).strip() == run_git(repo, "rev-parse", f"{sha}:{PAGE}").strip()):
            stops.append("the shipped Claudia page is not built from this page: run build.mjs --ship and commit page-dist")
        names = [n for n in run_git(repo, "diff", "--name-only", base, sha).splitlines() if BLOCKED_STAGED.search(n)]
        if names:
            stops.append(f"blocked file name(s) {', '.join(names[:5])}: take it out of the commits")
        hints = []
        shaped = outgoing_secrets(repo, base, sha, folder, hints)
        if shaped:
            stops.append(f"secret shape in {', '.join(shaped[:5])}: take it out of that commit itself, a later commit does not help"
                         + "".join(f"\n{x}" for x in hints))
        if unfit:
            print("".join(f"seen: {x}\n" for x in stops), end="")
            return []
        return stops
    except (Exception, SystemExit) as e:
        print(f"practice push not done ({type(e).__name__}: {' '.join(str(e).split())[:200]}); the test starts")
        return []


def rec_run(a) -> None:
    """card 912: run one check without a shell and write its VERIFY line, so no result is typed. The log and the receipt go
    to runs_dir(). The receipt is there from the start: a run that is stopped halfway leaves no older pass standing.
    shortcut: two runs ending in the same moment can write over each other's line; add a lock if that is seen."""
    def refuse(why: str):
        print(f"refused: {why}\nnothing written")
        sys.exit(5)

    argv, record = a.argv, Path(os.path.realpath(root() / a.record))
    if not argv:
        refuse("no command: team.py records run --record <record> [--repo <work copy>] -- <program> <args...>")
    said = subprocess.list2cmdline(argv)
    if "`" in said or not said.isprintable():
        refuse("a backtick, new line or control character in the command: put it in a script file")
    if SHAPES.search(said):
        refuse("the command holds something shaped like a secret, or a whole 40-character commit id: use the short id, never a secret")
    if inline_shell(argv):
        refuse(f"{inline_shell(argv)} with its commands as text can hide an exit code: name the program itself, or a script file")
    try:
        if not record.name.startswith("record-"):
            raise ValueError("not a record-<piece>.md file")
        put_line(record.read_bytes(), "")
    except (OSError, ValueError) as e:
        refuse(f"{a.record}: {e}")
    top = run_git(a.repo or ".", "rev-parse", "--show-toplevel", check=False).strip()
    head = run_git(top, "rev-parse", "--verify", "HEAD", check=False).strip() if top else ""
    if not head:
        refuse(f"{a.repo or 'this folder'} is not a git work copy with a commit")
    dirty = changed_files(top, "normal")
    if dirty:
        refuse(f"{len(dirty)} change(s) in {top} that are not in {head[:7]}, such as {dirty[0].strip()}: commit first, or use a clean work copy")
    named = [x for flag, x in zip(argv, argv[1:]) if flag == "--commit"] + [x[9:] for x in argv if x.startswith("--commit=")]
    others = [x for x in named if run_git(top, "rev-parse", "--verify", "-q", x + "^{commit}", check=False).strip() not in ("", head)]
    if others:
        refuse(f"the command checks {others[0]}, but {top} is on {head[:7]}: use a work copy on the commit to check")
    others = [x for x in argv if COMMIT_ID.fullmatch(x) and not head.startswith(x)
              and run_git(top, "rev-parse", "--verify", "-q", x + "^{commit}", check=False).strip()]
    if others and not re.search(r"(?i)(?:^|[\\/])git(?:\.exe)?$", argv[0]):
        refuse(f"the command names {others[0]}, but {top} is on {head[:7]}: use a work copy on the commit to check")
    os.chdir(top)
    program = shutil.which(argv[0])  # npm is npm.cmd on Windows
    if not program:
        refuse(f"no program {argv[0]}")
    if os.name == "nt" and program.rstrip(". ").lower().endswith((".cmd", ".bat")):
        spec = importlib.util.spec_from_file_location("heavy", Path(__file__).with_name("heavy.py"))
        heavy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(heavy)
        if any(heavy.CMD_UNSAFE & set(x) for x in argv[1:]):
            refuse('cmd.exe would change & | < > ^ % " in an argument of a .cmd or .bat file, and can run a second command: leave them out')
    stops = practice_push(top, head, record) if whole_test(argv, head) else []
    if stops:
        refuse("a push would stop on this commit, so the long test does not start\nSTOP: " + "\nSTOP: ".join(stops))
    place, folder = record_place(record), runs_dir()
    folder.mkdir(parents=True, exist_ok=True)
    log = f"run_{time.strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(4)}"
    name, part, code = f"{receipt_tag(place)}-{log}", folder / f"{log}.part", None
    receipt = {"record": place[1], "root": place[2], "argv": argv, "commit": head, "order": time.time_ns(), "log": log,
               "exit": None, "ok": False, "sha256": "", "line": "", "full": False}
    save_receipt(name, receipt)
    print(f"running on {head[:7]} in {top}; output: {part}", flush=True)
    os.environ.pop("TEAM_SELFTEST_PART", None)  # a check is never narrowed from outside its own line (card 930)
    try:
        with open(part, "wb") as out:
            code = subprocess.call([program, *argv[1:]], stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT)
    except OSError as e:
        (folder / f"{name}.json").unlink()
        part.unlink(missing_ok=True)
        refuse(f"{argv[0]} did not start: {e}")
    raw = part.read_bytes()  # a copy, as a program left running in the background can still write to the other
    (folder / f"{log}.log").write_bytes(raw)
    try:
        part.unlink()
    except OSError:
        pass
    changed = run_git(top, "rev-parse", "HEAD").strip() != head or bool(changed_files(top, "no"))
    ok = code == 0 and not changed
    result = f"exit 0 (runs/{log}.log)" if ok else f"FAILED, exit {code}{', and the work copy changed while it ran' if changed else ''} (runs/{log})"
    line = f"VERIFY: `{said}` on {head[:7]} -> {result}"
    save_receipt(name, {**receipt, "exit": code, "ok": ok, "sha256": hashlib.sha256(raw).hexdigest(), "line": line})
    print(f"{line}\nlog: {folder / (log + '.log')}")
    try:
        # a pass takes out the tool's own failed lines of this command, each as its receipt has it
        old = {x["line"] for x in run_receipts(receipt_tag(place) + "-*.json")
               if x["line"] and not x["ok"] and x["order"] < receipt["order"] and run_key(x) == run_key(receipt)} if ok else ()
        record.write_bytes(put_line(record.read_bytes(), line, old))  # read again: a run can take 40 minutes
    except (OSError, ValueError, KeyError) as e:
        print(f"not written into {a.record}: {e}; put the VERIFY line above under ## Result as it is")
        sys.exit(5)
    sys.exit(0 if ok else 1)


def practice_selftest() -> None:
    """Card 945: `records run` does a practice push before a whole test, in made-up repositories: what the push would stop for stops
    the test, what is only due later does not, and neither does a fault of its own."""
    import tempfile
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        home, bad = Path(tmp), []
        team, app, runs, copy, mine = (home / x for x in ("team", "app", "runs", "copy", "mine"))
        env = dict(os.environ, HOME=tmp, USERPROFILE=tmp, **{RUNS_DIR: str(runs)})

        def git(at, *args) -> str:
            return subprocess.run(["git", "-C", str(at), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True,
                                  text=True).stdout.strip()

        def short(at, rev: str = "HEAD") -> str:
            return git(at, "rev-parse", rev)[:7]

        def commit(at, files: dict) -> str:
            for name, text in files.items():
                (at / name).parent.mkdir(parents=True, exist_ok=True)
                (at / name).write_text(text, encoding="utf-8", newline="\n")
            git(at, "add", "-f", "--", *files)
            git(at, "commit", "-qm", "c")
            return short(at)

        def record(*ids, qa: str = "", name: str = "record-a.md") -> None:
            (app / ".handoff" / "t").mkdir(parents=True, exist_ok=True)
            (app / ".handoff" / "t" / name).write_text(
                "## Result\n" + "".join(f"COMMIT: {i} c\n" for i in ids) + f"\n## QA\n{qa}\n\n## Audit\n", encoding="utf-8")

        def run(at, *steps, whole: bool = True, name: str = "record-a.md") -> tuple:
            """(exit code, output, new receipts) of `records run` in the work copy `at`, on the commit it holds."""
            had = len(list(runs.glob("*.json")))
            argv = [sys.executable, *([str(home / "heavy.py"), "run"] if whole else ["-c", "print(1)"]), short(at), *steps]
            p = subprocess.run([sys.executable, "-I", os.path.abspath(__file__), "records", "run", "--record", f".handoff/t/{name}",
                                "--repo", str(at), "--", *argv], cwd=app, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
            return p.returncode, p.stdout + p.stderr, len(list(runs.glob("*.json"))) - had

        def starts(case: str, got: tuple, *wants, never: str = "\nSTOP: ") -> None:
            if got[0] or got[2] != 1 or never in got[1] or not all(w in got[1] for w in wants):
                bad.append((case, got))

        def stopped(case: str, got: tuple, *wants) -> None:
            if got[0] != 5 or got[2] or got[1].count("\nSTOP: ") != 1 or not all(w in got[1] for w in wants):
                bad.append((case, got))

        def page(source: str) -> None:
            """A commit with the page as a copy of s.ts, and one with page-dist built from exactly that page."""
            files = {"s.ts": {"source": hashlib.sha256(b"1\n").hexdigest()}}
            commit(copy, {f"{PAGE}/app/s.ts": "1\n", f"{PAGE}/overlay/build.mjs": "\n", f"{PAGE}/FILES.txt": "app/s.ts\n",
                          f"{PAGE}/sync-manifest.json": json.dumps({"files": files, "sourceCommit": source}, indent=1) + "\n"})
            commit(copy, {f"{PAGE}-dist/hub.html": "1\n", f"{PAGE}-dist/sha256.txt": "1\n",
                          f"{PAGE}-dist/source.txt": git(copy, "rev-parse", f"HEAD:{PAGE}")})

        (home / "heavy.py").write_text("print(1)\n", encoding="utf-8")  # stands for the queue
        for at, files in ((team, {".claude-plugin/marketplace.json": "{}\n"}), (app, {"s.ts": "1\n", ".gitignore": ".handoff/\n"})):
            git(home, "init", "-q", "--bare", str(at) + ".git")
            git(home, "init", "-q", str(at))
            git(at, "checkout", "-q", "-b", "main")
            git(at, "remote", "add", "origin", str(at) + ".git")
            commit(at, files)
            git(at, "push", "-q", "origin", "main")
        for at, beside in ((team, copy), (app, mine)):
            git(at, "worktree", "add", "-q", "--detach", str(beside))
        page(git(app, "rev-parse", "HEAD"))
        built, tip = short(copy, "HEAD~1"), short(copy)

        # the verdicts, the page's approval and the tip's own record are not due yet
        record(built)
        starts("not due yet", run(copy), f"practice push of {tip}", f"no QA PASS and no audit VERDICT: PASS naming {tip}",
               f"verdicts for {built} go into .handoff/t/record-a.md", f"verdicts for {tip} go into the record that names it, none does yet",
               "1 Claudia page file(s) not audited", "not looked at: the private words")
        (team / ".handoff").mkdir()
        (team / ".handoff" / "page-approved.txt").write_text(git(team, "rev-parse", f"{tip}:{PAGE}/app/s.ts") + " app/s.ts\n", encoding="utf-8")
        starts("the page approved in the main checkout", run(copy), "practice push of ", never="not audited")
        record(built, qa=f"QA: FAIL {built}")
        starts("a FAIL that stands", run(copy), f"\na FAIL stands: 1 commit(s) with a FAIL that stands: {built} (in .handoff/t/record-a.md)")
        if (team / ".git" / "claudia-ready").exists():
            bad.append(("no ready receipt", ()))

        record()
        stopped("a commit on no COMMIT line", run(copy), f"STOP: {built} on no COMMIT line", "`COMMIT: <id> <subject>`")
        starts("a part run", run(copy, "out", "3"), never="practice push")
        starts("a quick check", run(copy, whole=False), never="practice push")

        for case, files, *wants in (("a page that is not built", {f"{PAGE}/app/s.ts": "2\n"}, "not built from this page", "build.mjs --ship"),
                                    ("a blocked name", {"x/.env.sample": "x\n"}, "x/.env.sample", "take it out"),
                                    ("a secret", {"k.txt": "gh" + "p_" + "a1B2" * 6 + "\n"}, " k.txt", "take it out")):
            bare = commit(copy, files)
            commit(copy, {"b.txt": "1\n"})
            record(built, tip, bare)
            stopped(case, run(copy), *wants)
            git(copy, "checkout", "-q", "--detach", tip)

        # the live app moves on: a proven copy of an older commit of it is no stop, another copy is
        record(built)
        commit(app, {"s.ts": "2\n"})
        git(app, "push", "-q", "origin", "main")
        starts("a proven copy of an older commit", run(copy), "practice push of ")
        git(copy, "checkout", "-q", "--detach", "origin/main")
        page("")
        record(short(copy, "HEAD~1"))
        stopped("a stale page copy", run(copy), "stale for 1 file(s) (first: s.ts)", "sync.mjs")

        # a project's own repository: the records are on disk in its main checkout only
        git(mine, "checkout", "-q", "--detach", "origin/main")
        one = commit(mine, {"a.txt": "1\n"})
        commit(mine, {"a.txt": "2\n"})
        record(one)
        starts("a project's records in its main checkout", run(mine), "practice push of ")
        record()
        stopped("a project's commit on no COMMIT line", run(mine), one)

        # card 1013: a join's record names each merge it holds; a card commit without passes is still only not due yet
        git(mine, "checkout", "-q", "--detach", "origin/main")
        card = commit(mine, {"card.txt": "1\n"})
        git(mine, "checkout", "-q", "--detach", "origin/main")
        git(mine, "merge", "-q", "--no-ff", "-m", "m", card)
        merge, top = short(mine), commit(mine, {"top.txt": "1\n"})
        due = f"\nnot due yet: 2 commit(s) with no record that names it and passes QA and audit: {card}, {merge}"
        record(card, merge)
        for name in ("record-b.md", "record-join-b.md"):
            record(f"{top} on {merge}", name=name)  # a mention names nothing
        starts("a record that is no join", run(mine, name="record-b.md"), due)
        stopped("a join that leaves out a merge", run(mine, name="record-join-b.md"), due, f"\nSTOP: {merge} named only in another record",
                "`COMMIT: <id> <subject>`", "`RED WITHOUT FIX: <id>: none: a merge`", "/record-join-b.md")
        record(merge, top, name="record-join-b.md")
        starts("a join that names its merge", run(mine, name="record-join-b.md"), due)

        # shown only: a commit behind the live version, and a fault of the practice push itself
        git(mine, "checkout", "-q", "--detach", "origin/main~1")
        commit(mine, {"c.txt": "1\n"})
        commit(mine, {"c.txt": "2\n"})
        starts("behind the live version", run(mine), "not on top of the live version")
        # and a plain clone, which is not what a push would judge: of a local checkout with an old main, then of a project
        git(copy, "checkout", "-q", "--detach", tip)
        git(copy, "push", "-q", "origin", "HEAD:main")
        for case, source, live, why in (("a clone of a local checkout", team, str(team) + ".git", "its origin is a copy on this computer"),
                                        ("a project's clone", str(app) + ".git", str(app) + ".git", "the record is in another checkout")):
            clone = home / case.replace(" ", "-")
            git(home, "clone", "-q", str(source), str(clone))
            git(clone, "fetch", "-q", live, "main")
            git(clone, "checkout", "-q", "--detach", "FETCH_HEAD")
            commit(clone, {".handoff/t/record-old.md": "## Result\n"})
            one = commit(clone, {"d.txt": "1\n"})
            commit(clone, {"d.txt": "2\n"})
            starts(case, run(clone), f"nothing here stops the test: {why}", "a git worktree gets the full check", "\nseen: ", one)
        one = commit(app, {"e.txt": "1\n"})
        commit(app, {"e.txt": "2\n"})
        stopped("a main checkout", run(app), f"STOP: {one} on no COMMIT line")
        git(app, "remote", "set-url", "origin", str(home / "gone.git"))
        git(mine, "checkout", "-q", "--detach", "origin/main")
        starts("a fault of its own", run(mine), "practice push not done (", "the test starts")
        assert not bad, "the practice push: " + "; ".join(f"{case}: {' | '.join(str(x) for x in got)}" for case, got in bad)


def lean_selftest() -> None:
    """PS22, through the real command: a paperwork slip or an untested fix is printed and committed; a leak is not (card 917)."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        r = Path(tmp)
        git = ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(git + ["init", "-q"], check=True)
        t = r / ".handoff" / "t1"
        t.mkdir(parents=True)
        (t / "answers.md").write_text("- (x, P7): yes\n", encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        subprocess.run(git + ["commit", "-qm", "start"], check=True)

        def commit(*names: str) -> tuple:
            head = run_git(r, "rev-parse", "HEAD")
            p = subprocess.run([sys.executable, __file__, "git", "records-commit", *names, "-m", "Team records: P1"], cwd=r,
                               capture_output=True, text=True)
            made = run_git(r, "rev-parse", "HEAD") != head
            subprocess.run(git + ["reset", "-q"], check=True)
            return p.returncode, made, p.stdout + p.stderr

        # no MODEL, GATEWAY, FILES or RED line, and a title that leaves out P8
        (t / "answers.md").write_text("- (x, P7): yes\n- (x, P8): yes\n", encoding="utf-8")
        (t / "result-P1.md").write_text("COMMIT: not applicable: nothing built.\n", encoding="utf-8")
        (t / "brief-audit-P1.md").write_text("Audit P1.\n", encoding="utf-8")
        code, made, said = commit(".handoff/t1")
        assert (code, made) == (0, True), f"a paperwork slip stopped the commit: exit {code}, {said.splitlines()[-1]}"
        for want in ("has no MODEL line", "has no GATEWAY line", "no RED WITHOUT FIX line", "carries P8 lines"):
            assert any(x.startswith("warning: ") and want in x for x in said.splitlines()), (want, said)
        (r / "out.txt").write_text("x\n", encoding="utf-8")
        code, made, said = commit("out.txt")
        assert (code, made) == (5, False) and "tell the owner" in said, said
        (t / "result-P1.md").write_text("COMMIT: 1a2b3c4\nFIX: B1.\n", encoding="utf-8")
        code, made, said = commit(".handoff/t1/result-P1.md")
        assert (code, made) == (0, True), f"card 917: a FIX not re-tested stopped the save: exit {code}, {said}"
        assert any(x.startswith("warning: ") and "has no RE-TEST 1a2b3c4: PASS" in x for x in said.splitlines()), said


def log_verdict_selftest() -> None:
    """card 912: a saved log is a pass only when every full-run line in it passed, all on one commit."""
    end = "wall 9s\nFULL 1234abc: ALL PASSED of 18\n"
    steps = "step15 exit 0    823s hub.py selftest\nstep01 exit 0      1s version-sync.py --selftest\n"
    top = ("heavy: waiting, 3 ahead, running: process 1 since 21:54:43 in C:\\x (to stop it: taskkill -PID 1 -T -F)\nheavy: start 22:24:53\n"
           "D:\\x\\full.py:48: DeprecationWarning: Python 3.14 will filter archives.\n  tarfile.open(fileobj=io.BytesIO(data)).extractall(tree)\n"
           "temp C:\\Users\\A B\\Temp\\sq6\n")
    app = "verify 1234abc\nok   unpack\nok   app check copy.check.ts\n\nall passed 1234abc\nlog: C:\\x.log\n\nheavy: exit 0\n"
    for log, quote in ((top + steps + end, "ALL PASSED of 18"), ("Traceback\n  expect(1)\n2 failed, retried\n" + end, "ALL PASSED of 18"), (steps + end + "exit 0\n", "ALL PASSED of 18"), (app, "all passed 1234abc")):
        assert log_verdict(log.encode("utf-8")) == ("1234abc", quote, "full check"), log
    for log in (steps + "PART 1234abc: ALL PASSED of 2\n", steps + end + "PART 1234abc: ALL PASSED of 2\n", "PART 1234abc: ALL PASSED of 2\n" + end):
        assert log_verdict(log.encode("utf-8"))[2] == "own selftests", log
    slipped = []
    for line in ("FULL 1234abc: FAILED 1 of 18", "  FULL 1234abc: FAILED 1 of 18", "FULL 1234abd: ALL PASSED of 18", "all passed 1234abd",
                 "PART 1234abc: FAILED 1 of 2", "  PART 1234abc: FAILED 1 of 2", "PART 1234abd: ALL PASSED of 2", "PART 1234abc: ALL PASSED of 0",
                 "x.py:4: UserWarning: old\n  FULL 1234abc: FAILED 1 of 18"):
        for log in (f"{top}{line}\n{steps}{end}", f"{top}{steps}{line}\n{end}", f"{top}{steps}{end}{line}\n"):
            try:
                log_verdict(log.encode("utf-8"))
            except ValueError:
                continue
            if line not in slipped:
                slipped.append(line)
    assert not slipped, "read as a pass, with this line in the log: " + "; ".join(" ".join(x.split()) for x in slipped)


def handoff_selftest() -> None:
    """Through the real command: each missing proof line is named and the run fails; a whole result passes (PS88)."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        r = Path(tmp)
        git = ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(git + ["init", "-q"], check=True)
        (r / ".gitignore").write_text(".handoff/\n", encoding="utf-8")
        os.environ[RUNS_DIR] = str(r / ".handoff" / "runs")
        (r / ".handoff" / "t1").mkdir(parents=True)
        (r / ".handoff" / "runs").mkdir()

        def commit(name: str, text: str) -> str:
            (r / name).write_text(text, encoding="utf-8")
            subprocess.run(git + ["add", "."], check=True)
            subprocess.run(git + ["commit", "-qm", name], check=True)
            return run_git(r, "rev-parse", "HEAD").strip()[:9]

        sha, later = commit("a.test.ts", "expect(1)\n"), commit("b.txt", "a fix\n")

        def handoff_of(result: str, qa: str = "", brief: str = "", name: str = "P1", more: tuple = ()) -> tuple:
            (r / ".handoff" / "t1" / f"record-{name}.md").write_text(
                "# Record P1\n\n## Owner words\nMake it red.\n\n## Brief\nSCREENS: none: a script\nCOMMIT: 1234abc\n" + brief + "\n## Result\n" + result + "\n## QA\n" + qa, encoding="utf-8")
            p = subprocess.run([sys.executable, __file__, "records", "handoff", f".handoff/t1/record-{name}.md", *more], cwd=r,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", env=dict(os.environ, CLAUDE_PROJECT_DIR=tmp))
            return p.returncode, p.stdout + p.stderr

        def ran(on: str, what: str = "check", name: str = "P1", ok: bool = True, at: Path = r) -> str:
            """A VERIFY line with its log and receipt, as `records run` or, for a label with a space, `records full-line` leaves them."""
            log, place = f"run_{secrets.token_hex(4)}", record_place(r / ".handoff" / "t1" / f"record-{name}.md")
            full = what in ("full check", "own selftests")
            line = f"VERIFY: {what if full else f'`{what}`'} on {on[:7]} -> exit 0" + ', "ALL PASSED of 15"' * full + f" (runs/{log}.log)"
            (runs_dir() / f"{log}.log").write_bytes(b"x")
            save_receipt(f"{receipt_tag(place)}-{log}", {
                "record": place[1], "root": place[2], "argv": [log] if full else what.split(), "commit": run_git(at, "rev-parse", on).strip(), "order": time.time_ns(),
                "log": log, "exit": 0, "ok": ok, "sha256": hashlib.sha256(b"x").hexdigest(), "line": line, "full": full})
            return line + "\n"

        one = f"COMMIT: {sha} a test\n"
        two = one + f"COMMIT: {later} a fix\n"
        verify, after = ran(sha), ran(later, "check again")
        red = f'RED WITHOUT FIX: {sha}: "AssertionError: 1 != 2"\n'
        full, own = ran(later, "full check"), ran(later, "own selftests")
        wrote = "is not one the tool wrote"
        stops_of = lambda result: tool_lines(r, ".handoff/t1/record-P1.md", "## Result\n" + result)[0]
        for result in (one + verify + red, two + after + red):
            code, said = handoff_of(result + full + "CLEAN-UP: none\n")
            assert code == 0 and "hand-off ok" in said and "it runs no check" in said, (result, code, said)
        ready = one + verify + full + red
        copy = "FILES: a.py, work copy D:/made up/copies/wt-one.\n"
        code, said = handoff_of(ready + copy)
        assert code == 0 and "warning: no CLEAN-UP line in" in said and "warning: no CLEAN-UP line names work copy wt-one" in said, (code, said)
        for result in (ready + "CLEAN-UP: none\n",
                       ready + copy + "CLEAN-UP (step 2): temporary files removed.\nLeft: wt-one, for the session that made it.\n"):
            code, said = handoff_of(result)
            assert code == 0 and "warning:" not in said, (result, code, said)
        # card 912: a typed VERIFY line with no result stops, whatever is said on the line or under it (QA FAIL a873b74)
        cmd, slipped = f"VERIFY: `npm test` on {sha}", []
        for name, extra in {
                "next line FAILED": "\nFAILED: 2 tests", "next line Exit code": "\nExit code: 1", "next line Result": "\nResult: 2 failed",
                "fence after a blank line": "\n\n```\nTests: 2 failed, 3 passed\n```", "text after a blank line": "\n\nexit 1",
                "OUTPUT field": "\nOUTPUT: 2 failed", "14 of 15 passed": " 14 of 15 passed", "AssertionError": " AssertionError",
                "Traceback": " Traceback", "not-run": " not-run", "unsuccessful": " unsuccessful", "cross mark": " \u274c",
                "blew up": " blew up", "runner comment": "\n\n# fail 2", "bullet under it": "\n- 2 failed", "NOT RUN field": "\nNOT RUN: machine busy",
                "NOTE field": "\n\nNOTE: it went red", "same line twice": f"\n\n{cmd}\n\n2 failed", "second command": " `2 of 3`",
                "result in the backticks": "\nVERIFY: `npm test -> 14 of 15 passed`", "mark in the backticks": "\nVERIFY: `npm test \u2717`",
                "word in the backticks": "\nVERIFY: `npm test crashed`", "label": "\nVERIFY (unsuccessful): `npm test`",
                "no backticks": "\nVERIFY: npm run lint", "no backticks, commit": f"\nVERIFY: lint on {sha}", "empty": "\nVERIFY:"}.items():
            for end in ("", "\n\nLIMITS: none"):
                stops = stops_of(ready + cmd + extra + end + "\n")
                if not stops and name not in slipped:
                    slipped.append(name)
        assert not slipped, "a failed or unclear check is only a note: " + "; ".join(slipped)
        for end in ("", "\n\n", "\nLIMITS: none\n", "\n\n- **LIMITS (what it misses):** none\n", "\n\n### Part b\n", "\n" + verify):
            stops = stops_of(ready + cmd + end)
            assert len(stops) == 1 and wrote in stops[0], (end, stops)
        for line in ("`npm run lint`", f"`npm run lint` on {sha}", f"`npm run lint` on `{sha}`"):
            code, said = handoff_of(ready + f"VERIFY: {line}\n")
            assert code == 5 and wrote in said, (line, code, said)
        for line in ("lint {}", "lint -> {}", "lint, {}", "lint ({})", "`npm run lint` {}", "LINT {}.", "npm run lint\n  {}"):
            for word in ("crashed", "skipped", "OWED", "postponed", "was cancelled", "never ran", "didn't run", "broke halfway",
                         "exit 1", "not run", "rc 1", "to come"):
                stops = stops_of(ready + f"VERIFY: {line.format(word)}\n")
                assert len(stops) == 1, (line, word, stops)
        for line in ('lint -> "3 passed"', "lint -> pass", 'lint "2 warnings"', "lint; then it blew up", "npm run lint", ""):  # no exit 0
            code, said = handoff_of(ready + f"VERIFY: {line}\n")
            assert code == 5 and wrote in said, (line, code, said)
        # card 855: a QA PASS is refused while the record still owes a full selftest run on its last commit
        passed, owed = f"QA: PASS {sha}\n", "NOT DONE: the full hub selftest on the newest commit: the caller's run covers it.\n"
        early = ran(sha, "full check")
        base, bare = ready + "CLEAN-UP: none\n", one + verify + red + "CLEAN-UP: none\n"
        for result, qa, due in (
                (bare + owed, "", False),
                (bare + owed, f"QA: FAIL {sha}\n", False),
                (bare + "NOT DONE: nothing; the full selftest ran.\n", passed, False),
                (bare + "NOT DONE: `team.py git selftest` (no git command changed)\n", passed, False),
                (bare + owed + full, passed, False),  # one combined run on a later commit that holds this one (PS94)
                (bare + owed, passed + early, False),
                (bare + owed, passed, True),
                (bare + owed, f"QA: FAIL {sha}\nRE-TEST {sha}: PASS\n", True),
                (bare + "NOT RUN:\n- full team.py, gateway.py and hub selftests\n", passed, True),
                (bare + "FULL SELFTEST: OWED on the joined tip\n", passed, True),
                (bare + owed + f"VERIFY: push_selftest alone on {sha} -> exit 0\n", passed, True),
                (bare + owed + f'VERIFY: full check of the changed script (its selftest) on {sha} -> exit 0, "ALL PASSED of 15"\n', passed, True),
                (bare + owed + f'VERIFY: not the full selftest, x only, on {sha} -> exit 0, "ALL PASSED of 15"\n', passed, True),
                (bare + owed + f'VERIFY: full selftest skipped, x alone -> exit 0 on {sha}, "ALL PASSED of 15"\n', passed, True),
                (bare + owed + own, passed, True),  # a part run proves only the steps it ran
                (two + after + red + "CLEAN-UP: none\n" + owed + early, passed, True)):  # run on an older commit
            code, said = handoff_of(result, qa)
            assert ("full selftest run is still owed" in said) == due, (result, qa, code, said)
            assert code == (0 if full in result else 5), (result, qa, code, said)  # no full check, no QA
        # card 829: an indented acceptance line "<case>, exit 1 -> <selftest>" is no result: no text near a tool line is read
        for case in ("  missing parts named, exit 1 -> qa_sheet selftest\n", "  missing parts named, exit 1 -> x_selftest\n"):
            code, said = handoff_of(one + verify + case + full + red + "CLEAN-UP: none\n")
            assert code == 0, (case, code, said)
        # card 866: a command in backticks on a brief's VERIFY line is shown as run, or listed as not run
        asks = "VERIFY: `python x/team.py records selftest` on a `git archive` copy, then `team.py git commit-team`.\n"
        built, narrowed = ran(sha, "npm run build"), "python heavy.py run env TEAM_SELFTEST_PART=lean_selftest "
        part_run = ran(sha, narrowed + "python -B team.py records selftest")
        for brief, extra, named in (
                (asks, "", True),
                (asks, ran(sha, "team.py git selftest"), True),
                (asks, ran(sha, "python -B C:/made/team.py records selftest"), False),
                (asks, ran(sha, "python -B hub.py selftest"), True),
                (asks, own, True),  # a part run names no command, so the brief's own is still to be shown
                (asks, own + "NOT RUN: every selftest\n", True),
                # card 930: a run of one part shows only a brief's command that names the same part
                (asks.replace("python", narrowed + "python"), part_run, False),
                (asks, part_run, True),
                ("VERIFY: `npm run build && npm test`.\n", built + ran(sha, "npm test"), False),
                ("VERIFY: `npm run build && npm test`.\n", built, True),
                (asks, "NOT RUN:\n- team.py records selftest: the caller runs it\n", False),
                (asks, "NOT PROVEN HERE: `team.py records selftest`\n", False),
                ("VERIFY: team.py records selftest and the `hub ok` line in `team.py`.\n", "", False)):
            code, said = handoff_of(base + extra, brief=brief)
            assert (code, "brief's VERIFY command" in said) == ((5, True) if named else (0, False)), (brief, extra, code, said)
        # card 937: with `env` and its settings in front, the command behind them decides
        behind = "env A=1 HERE=<a throwaway folder> python x/team.py records selftest"
        for brief, extra, code_due, words in (
                (f"VERIFY: `{behind}`.\n", ran(sha, "env A=1 HERE=C:/made/up python -B team.py records selftest"), 0, "hand-off ok"),
                ("VERIFY: `env A=1 git archive HEAD`, `env A=1 team.py git commit-team x`, `env A=1 npm`.\n", "", 0, "hand-off ok"),
                (f"VERIFY: `{behind}`.\n", "", 5, f"the brief's VERIFY command `{behind}` is not in")):
            code, said = handoff_of(base + extra, brief=brief)
            assert code == code_due and words in said, (brief, extra, code, said)
        # card 939: a bare setting, `env -i` or `env -u NAME` in front too; a setting's value can stand in quotes
        tail = "python x/team.py records selftest"
        bare, clean, unset = f"A=1 {tail}", f"env -i {tail} --a", f"env -u HERE A=1 {tail} --b"
        for brief, extra, code_due, words in (
                (f"VERIFY: `{bare}`, `{clean}` and `{unset}`.\n", "", 5,
                 [f"the brief's VERIFY command `{x}` is not in" for x in (bare, clean, unset)]),
                ("VERIFY: `A=1 git archive HEAD`, `env -i team.py git commit-team x`, `env -u HERE npm`, `env -i A=1 npm`, `A=1 npm`.\n", "", 0, ["hand-off ok"]),
                (f"""VERIFY: `env A="1" {tail}`, `A='1' {tail}` and `env A="b c" {tail} --a`.\n""",
                 ran(sha, f"env A=1 {tail}") + ran(sha, f'env "A=b c" {tail} --a'), 0, ["hand-off ok"])):
            code, said = handoff_of(base + extra, brief=brief)
            assert code == code_due and all(x in said for x in words), (brief, extra, code, said)
        # card 866: a declared change from an owner answer points to the answer or its record
        hub_id = "0123456789" + "abcdef"
        for answers, named in (
                ('"Use red now."', True),
                ("the button is now red, as the owner asked", True),
                (f'"Use red now." ({hub_id})', False),
                ('"Use red now." (M0001)', False),
                ('"Use red now.": R195', False),
                ('"Use red now.": PS3', False),
                ('"Use red now.": design/red-proposal.md', False),
                ("none: no copy or control change", False),
                ('none: the owner answered "1"', False),
                ('none: the owner said "keep it red"', True),
                ('none: the chat line "Address confirmed." is the proposal\'s', False),
                ('none: no copy change\nDEVIATIONS (details the brief did not give, none an owner answer):\n- ten a minute', False),
                ("not applicable: no screen", False),
                ('\n- "Use red now." (M0001)\n- "Hide the old link."', True),
                ('\n- "Use red now." (M0001)\n- "Hide the old link."\n  answers.md', False)):
            code, said = handoff_of(base + f"OWNER ANSWERS: {answers}\n")
            assert (code, "names no answer" in said) == ((5, True) if named else (0, False)), (answers, code, said)
        old = "names the last COMMIT"
        for result, want in (
                ("", "nothing to check"),
                (verify + red, "no COMMIT line"),
                ("COMMIT: 1234abc\n" + verify + red, "does not start with a commit"),
                (f"COMMIT: 1234abc on top of {sha}\n" + verify + red, "does not start with a commit"),
                (one + red, "no VERIFY line"),
                (one + "VERIFY:\n\n" + red, wrote),
                (one + f'VERIFY: check -> "3 passed" on {sha}\n' + red, wrote),
                (one + f"VERIFY: check -> exit 1 on {sha}\n" + red, wrote),
                (one + f"VERIFY: check -> exited with code 2 on {sha}, the first run exit 0\n" + red, wrote),
                (one + f'VERIFY: check -> exit 0 on {sha}: "2 failed, 1 passed"\n' + red, wrote),
                (one + f"VERIFY: check -> exit 0 on {sha}, failures: 1\n" + red, wrote),
                (one + f'VERIFY: check -> exit 0 on {sha}: "FAIL team.py"\n' + red, wrote),
                (one + verify + f"VERIFY: lint -> exit 1 on {sha}\n" + red, wrote),
                (one + verify + f"VERIFY: selftest -> not run yet, queued; lint exit 0 on {sha}\n" + red, wrote),
                (one + verify + "  VERIFY: lint, exit 1 -> qa_sheet selftest\n" + red, wrote),
                (two + verify + red, "not on the newest commit"),
                (one + full + red, old),
                (one + own + red, old),
                (one + verify, "no RED WITHOUT FIX line"),
                (one + verify + "RED WITHOUT FIX: not applicable: none written\n", "adds tests")):
            code, said = handoff_of(result)
            assert any(want in x for x in said.splitlines() if not x.startswith("warning: ")), (want, result, said)  # a stop (card 912)
            assert code == 5 and "NOT ready" in said, (want, result, code, said)
        # PS83, violation 54: a team-tool record with only focused checks is named; a full run on a commit that holds it passes
        (r / "plugins").mkdir()
        tool, holds = commit("plugins/x.py", "x = 1\n"), commit("c.txt", "more\n")
        only = (f"COMMIT: {tool} a tool\n" + ran(tool, "x selftest") +
                f'RED WITHOUT FIX: {tool}: "AssertionError"\nCLEAN-UP: none\n')
        whole = run_git(r, "rev-parse", holds).strip()  # the runner prints the long id
        # T1: a true exit 0 and a true quote beside words that take them back, a part run, or another commit's run
        taken_back = ("the run failed", "it was cancelled", "aborted", "incomplete", "stopped halfway", "half of it ran",
                      "nothing ran", "one selftest was dropped", "the hub selftest was rescheduled", "ok")
        for line in (
                *(form.replace("<w>", w) for w in taken_back for form in (
                    'full check on <c> -> exit 0, "ALL PASSED of 15", <w>',
                    'full check on <c> -> exit 0, "ALL PASSED of 15" (<w>)',
                    'full check on <c> -> exit 0, "ALL PASSED of 15" (D:/x/a.log, <w>)',
                    'full check on <c> -> exit 0, "ALL PASSED of 15" (D:/x/<w> twice.log)',
                    'full check on <c> -> exit 0, "ALL PASSED of 15"\n  <w>',
                    'full check on <c> -> exit 0, "ALL PASSED of 15, <w>"',
                    'full check on <c> -> exit 0, <w>, "ALL PASSED of 15"',
                    'full check on <c>, <w> -> exit 0, "ALL PASSED of 15"',
                    'full check, <w>, on <c> -> exit 0, "ALL PASSED of 15"',
                    '<w>: full check on <c> -> exit 0, "ALL PASSED of 15"')),
                'full selftest of the cancelled tip on <c> -> exit 0, "ALL PASSED of 15"',
                'full check of one selftest, qa_sheet, on <c> -> exit 0, "ALL PASSED of 15"',
                'full check of one selftest on <c> -> exit 0, "ALL PASSED of 15"',
                'heavy.py check python -B qa_sheet.py selftest on <c> -> exit 0, "ALL PASSED of 15"',
                'heavy.py check --commit <c> python -B qa_sheet.py selftest -> exit 0, "all passed <c>"',
                f'full check on <c> -> exit 0, "FULL {tool}: ALL PASSED of 15"',
                f'full check on <c> -> exit 0, "all passed {tool}"',
                f'full check on {later} -> exit 0, "ALL PASSED of 15"',
                f'full check on {later} -> exit 0, "all passed <c>"',
                f'full check on {later}, now <c> -> exit 0, "ALL PASSED of 15"',
                f'full check on {later} -> exit 0, "ALL PASSED of 15" (stands for <c>)',
                'full check on 1234abc -> exit 0, "all passed 1234abc"',
                'full check on <c> -> exit 0, "selftest ok"',
                # card 829: only the placeholder the records save writes, in that one spot
                'full check on <c> -> exit 0, "FULL <redacted>: ALL PASSED of 15"',
                'full check on <c> -> exit 0, "FULL <redacted-fixture> not: ALL PASSED of 15"',
                'full check on <c> -> exit 0, "FULL <redacted-fixture>: ALL PASSED of 15, ran half"',
                'full check on <c> -> exit 0, "all passed <redacted-fixture>"',
                f'full check on {later} -> exit 0, "FULL <redacted-fixture>: ALL PASSED of 15"',
                'every selftest that reads a changed file, on <c> -> exit 0, "dropped selftest ok"'):
            line = line.replace("<c>", holds)
            assert not full_run_on(f"VERIFY: {line}\n", r, tool), line
        for extra, named in (("", True),
                             (f'VERIFY: full check on {holds} -> exit 0, "ALL PASSED of 15", the run was cancelled\n', True),
                             (f'VERIFY (cancelled): full check on {holds} -> exit 0, "ALL PASSED of 15"\n', True),
                             ("NOT PROVEN HERE: no full selftest was run (brief).\n", True),
                             (f'VERIFY: x alone -> exit 0 on {holds}, "ALL PASSED of 15". No full selftest (one joined run covers it).\n', True),
                             (f'VERIFY: x selftest only, not the full check, on {holds} -> exit 0, "ALL PASSED of 15"\n', True),
                             (f'VERIFY: x selftest alone, not a full check, on {holds} -> exit 0, "ALL PASSED of 15"\n', True),
                             (f'VERIFY: not the full selftest, x only, on {holds} -> exit 0, "ALL PASSED of 15"\n', True),
                             # card 842: what ran is named before "->", with no skip word there
                             (f'VERIFY: full selftest skipped, x alone -> exit 0 on {holds}, "ALL PASSED of 15"\n', True),
                             (f'VERIFY: x alone -> exit 0 on {holds}, the full selftest comes later, "ALL PASSED of 15"\n', True),
                             (f'VERIFY: x selftest, not the full selftest -> exit 0 on {holds}, "ALL PASSED of 15"\n', True),
                             (f'VERIFY: full check left to the caller: x alone -> exit 0 on {holds}, "ALL PASSED of 15"\n', True),
                             (f'VERIFY: full check on {holds} -> skipped, lint -> exit 0, "ALL PASSED of 15"\n', True),
                             (f'VERIFY: on {holds}:\n- full check -> skipped\n- lint -> exit 0, "ALL PASSED of 15"\n', True),
                             (f'VERIFY: on {holds}:\n- lint -> exit 0\n- full check -> exit 0, "ALL PASSED of 15"\n', True),
                             (f'VERIFY: full check on {holds} -> exit 0, "ALL PASSED of 15" (one case skipped by the OS, not a failure)\n', True),
                             (f'VERIFY: full check of {holds} exit 0, "all passed"\n', True),
                             (f'VERIFY: every selftest that reads a changed file, on {holds} -> exit 0, "records selftest ok"\n', True),
                             (f'VERIFY: every selftest that reads a changed file, on {holds} -> exit 0, "ALL PASSED of 15"\n'
                              "  missing parts named, exit 1 -> qa_sheet selftest\n", True),
                             # card 842: the whole line is what ran, its commit, exit 0, the runner's final line and a log path
                             *((f"VERIFY: {line.replace('<c>', holds)}\n", False) for line in (
                                 'full check on <c> -> exit 0, "ALL PASSED of 15"',
                                 'full selftest on <c> -> exit 0, "ALL PASSED of 15"',
                                 'full selftest of the tip on <c> -> exit 0, "all passed <c>"',
                                 'full selftest of the release 6 tip on <c> -> exit 0, "ALL PASSED of 18" (D:/x/full-run.log)',
                                 'full check on <c> -> exit 0, "FULL <c>: ALL PASSED of 15" (checks/a.log)',
                                 f'full check on <c> -> exit 0, "FULL {whole}: ALL PASSED of 18"',
                                 'full check on <c> -> exit 0, "FULL <redacted-fixture>: ALL PASSED of 15" (checks/a.log)',
                                 f'full check on {whole} -> exit 0, "all passed <c>"',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15"\nNOTE: lint was skipped',
                                 'every selftest that reads a changed file on <c> -> exit 0, "ALL PASSED of 15"',
                                 'every selftest that reads a changed file, on <c> -> exit 0, "selftest ok"')),
                             *((f"VERIFY: {line.replace('<c>', holds)}\n", True) for line in (
                                 'full selftest of the tip on <c> -> exit 0 on all 15 steps, "ALL PASSED of 15" (D:/x/x.log)',
                                 'full check on <c> -> exit 0 (run alone), "FULL <c>: ALL PASSED of 15" (D:/x/x.log)',
                                 'full check -> exit 0, "all passed <c>", "3 skipped", "it never ran", "postponed", `skip crash`',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15"; saved "skipped; it never ran", `- crashed`',
                                 'every selftest that reads a changed file (x.py) on <c> -> exit 0, "selftest ok"',
                                 'full selftest postponed -> exit 0 on <c>',
                                 'full selftest postponed -> exit 0 on <c>, "records selftest ok"',
                                 'full selftest postponed -> exit 0 on <c>, "ALL PASSED of 15"',
                                 'every selftest that reads a changed file postponed -> exit 0 on <c>, "records selftest ok"',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15", the hub part postponed',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15"; full test postponed',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15". Full test postponed.',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15". The full run was skipped.',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15" - full test postponed',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15"; then it crashed',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15". It never ran.',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15"\n  and half of it was skipped',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15"\n- the hub part postponed',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15", it never actually ran',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15", it was never actually run',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15", it never started',
                                 'lint skipped; full check on <c> -> exit 0, "ALL PASSED of 15"',
                                 'every selftest on <c> -> exit 0, "records selftest ok"',
                                 'full check on <c> -> exit 0, all passed',
                                 'full check on <c> -> exit 0, "not all passed"',
                                 'full check on <c> -> exit 0, "ALL PASSED of 0"',
                                 'full check on <c> ("ALL PASSED of 15" last week) -> exit 0',
                                 'full check on <c> -> exit 0, but half of it was skipped',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15", but half of it was skipped',
                                 'full check on <c> -> exit 0 for lint only, "ALL PASSED of 15"',
                                 'full check on <c> -> "exit 0", "ALL PASSED of 15", but half of it was skipped',
                                 'every selftest that reads a changed file, on <c> -> exit 0, "x selftest ok", the rest not started',
                                 'full check on <c> crashed -> exit 0, "ALL PASSED of 15"',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15", then crashed',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15" (it crashes at the end)',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15", one crash',
                                 'full check on <c> never ran -> exit 0, "ALL PASSED of 15"',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15", but it never ran',
                                 "full check on <c> wasn't run -> exit 0, \"ALL PASSED of 15\"",
                                 "full check on <c> -> exit 0, \"ALL PASSED of 15\", it wasn't run",
                                 'full check on <c> wasn\u2019t run -> exit 0, "ALL PASSED of 15"',
                                 'full check on <c> -> exit 0, "ALL PASSED of 15", it wasn\u2019t run'))):
            assert full_run_on(only + extra, r, tool) != named, extra
        for extra, named in (("", True), (f'VERIFY: full check on {holds} -> exit 0, "ALL PASSED of 15"\n', True),
                             (ran(holds, "full check"), False), (ran(holds, "own selftests"), False)):
            code, said = handoff_of(only + extra)
            assert (code, "no full-check line" in said) == ((5, True) if named else (0, False)), (extra, code, said)
        for name, due in (("P6", False), ("REL-1", True)):  # card 912: a release owes the full check itself
            code, said = handoff_of(f"COMMIT: {tool} a tool\n" + ran(tool, "x selftest", name) + ran(holds, "own selftests", name)
                                    + f'RED WITHOUT FIX: {tool}: "AssertionError"\nCLEAN-UP: none\n', name=name)
            assert (code, "no clean full check" in said, "no full-check line" in said) == ((5, True, True) if due else (0, False, False)), (
                f"own selftests on record-{name}", code, said)
        # card 842: testing starts only with all of it on record; `sha` and `later` change no plugin file, and no ## QA yet
        complete = dict(words="Make it red.", screens="SCREENS:\n- sign-in\n- home\n", check=ran(later, "full check", "P2"), proof=red)
        shown = ran(sha, name="P2")

        def gate(qa: bool = True, brief: bool = False, **change) -> tuple:
            x = dict(complete, **change)
            (r / ".handoff" / "t1" / "record-P2.md").write_text(
                f"## Owner words\n{x['words']}\n\n## Brief\n{x['screens']}\n## Result\n{one}{shown}{x['check']}"
                f"{x['proof']}CLEAN-UP: none\n", encoding="utf-8")
            p = subprocess.run([sys.executable, __file__, "records", "handoff", ".handoff/t1/record-P2.md"] + ["--qa"] * qa + ["--brief"] * brief,
                               cwd=r, capture_output=True, text=True, encoding="utf-8", errors="replace", env=dict(os.environ, CLAUDE_PROJECT_DIR=tmp))
            return p.returncode, p.stdout + p.stderr

        for change in ({}, {"screens": "SCREENS: none: a script, no screen\n"},
                       {"check": ran(later, "own selftests", "P2")}):
            code, said = gate(**change)
            assert code == 0, (change, code, said)
        for change in ({}, {"words": "", "screens": "", "check": ""}, {"proof": ""}):  # card 912: with or without --qa, one check
            assert gate(qa=False, **change) == gate(**change), change
        assert gate(qa=False, words="", screens="", check="")[0] == 5, "a record QA would refuse was handed on"
        unchecked, unlisted = "no clean full check", "no screen list"
        for change, want in (
                ({"check": ""}, unchecked),
                ({"check": f'VERIFY: heavy.py check --commit {later} npm test -> exit 0, "ALL PASSED of 15"\n'}, unchecked),
                ({"check": f'VERIFY: full check OWED, lint exit 0 on {later}, "ALL PASSED of 15"\n'}, unchecked),
                ({"check": f'VERIFY: full check on {later} -> crashed, "ALL PASSED of 15"\n'}, unchecked),
                ({"check": f'VERIFY: full check on {later} -> exit 1, "ALL PASSED of 15"\n'}, unchecked),
                ({"check": f'VERIFY: x selftest only, not the full check, on {later} -> exit 0, "ALL PASSED of 15"\n'}, unchecked),
                ({"check": f'VERIFY: x selftest alone, not a full check, on {later} -> exit 0, "ALL PASSED of 15"\n'}, unchecked),
                ({"check": f'VERIFY: not the full selftest, x only, on {later} -> exit 0, "ALL PASSED of 15"\n'}, unchecked),
                ({"proof": ""}, "no RED WITHOUT FIX line"),
                ({"words": ""}, "## Owner words is empty"),
                ({"screens": ""}, unlisted),
                ({"screens": "SCREENS: none\n"}, unlisted),
                ({"screens": "SCREENSHOTS: `a.png`\n"}, unlisted)):
            code, said = gate(**change)
            assert code == 5 and want in said, (change, want, code, said)
            # card 912: before the build only the owner words and the screens are asked, in the same words
            code, said = gate(qa=False, brief=True, **change)
            assert (code, want in said, "brief ok" in said) == ((0, False, True) if {"check", "proof"} & set(change) else (5, True, False)), (change, code, said)
        (r / ".handoff" / "t1" / "record-P5.md").write_text("\n", encoding="utf-8")
        for name in ("record-P5.md", "record-gone.md"):
            p = subprocess.run([sys.executable, __file__, "records", "handoff", "--brief", ".handoff/t1/" + name], cwd=r,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", env=dict(os.environ, CLAUDE_PROJECT_DIR=tmp))
            assert p.returncode == 5 and "nothing to check" in p.stdout and "ok" not in p.stdout, (name, p.stdout, p.stderr)

        # card 842: refused while an open point of the builder is not marked settled or put to the owner, PASS or not (card 912)
        audit = "\n## Audit\nVERDICT: PASS\n"
        for point, qa, due in (
                ("OPEN LIMITS (P190):\n- ASK PENDING: one question, later.\n", passed, True),
                ("NEW LIMITS: a long name is cut.\n", f"QA: FAIL\nRE-TEST {sha}: PASS\n", True),
                ("PENDING: owner 1/0 on the copy, not yet put to the owner.\n", audit, True),
                ("OPEN LIMITS:\n- one: SETTLED, \"1\".\n- two is open.\n", passed, True),
                ("NEW LIMITS: a long name is cut.\n", f"QA: FAIL {sha}\n", True),
                ("NEW LIMITS: a long name is cut.\n", "", True),
                ("NEW LIMITS: a long name is cut; settled.\n", "", False),
                ("PENDING: none (nothing to ship).\n", passed, False),
                ("NEW LIMITS: PUT TO THE OWNER in Claudia, answer not in yet.\n", passed, False),
                ("OPEN LIMITS (P190): all SETTLED by the owner:\n- one.\n- two.\n", audit, False),
                ("OPEN LIMITS:\n- one: SETTLED.\n- two: asked the owner.\n", passed, False),
                ("OPEN LIMITS (P190):\n- SETTLED: \"1\".\n", passed, False),
                ("OPEN LIMITS:\n- ASK PENDING: settled, \"1\".\n", passed, False),
                ("OPEN LIMITS (settled):\n- one.\n", passed, False),
                ("PENDING: to put to the owner and mark here.\n", passed, True),
                ("PENDING: neither put to the owner.\n", passed, True),
                ("OPEN LIMITS:\n\n- one is open.\n", passed, True),
                ("NEW LIMITS: none from step 1.\n- two is open.\n", passed, True),
                ("OPEN LIMITS: two points:\n- a: SETTLED\n- b: SETTLED\n", passed, False),
                ("OPEN LIMITS:\n  - a: SETTLED\n\n  - b is open.\n", passed, True),
                ("- PENDING: none.\n- DEVIATIONS: one.\n", passed, False)):
            code, said = handoff_of(base + point, qa)
            assert (code, "open point is not marked" in said) == ((5, True) if due else (0, False)), (point, qa, code, said)

        # card 912: the full-check line is written from a saved log of a passed run on the newest commit or a later one
        rec, src, at = r / ".handoff" / "t1" / "record-P3.md", r / ".handoff" / "said.log", r / ".handoff" / "copy"
        subprocess.run(git + ["worktree", "add", "-q", "--detach", str(at)], check=True)
        (r / ".handoff" / "t1" / "record-P9.md").write_text("## Result\n", encoding="utf-8")  # the runs write here
        verify, after, full = ran(sha, name="P3"), ran(later, "check again", "P3"), ran(later, "full check", "P3")
        ready, whole, newer = one + verify + full + red, run_git(r, "rev-parse", later).strip(), two + after + red

        def fill(said, record, *more) -> tuple:
            """(exit code, output, the record before, after) of the real command on the log of a passing run that prints `said`."""
            before = record if isinstance(record, bytes) else (
                "## Owner words\nMake it red.\n\n## Brief\nSCREENS: none: a script\n\n## Result\n" + record + "\n## QA\n").encode("utf-8")
            rec.write_bytes(before)
            src.write_bytes(said if isinstance(said, bytes) else (said or "").encode("utf-8"))
            on = next((x for x in (sha, later) if x in str(said)), later)
            subprocess.run(["git", "-C", str(at), "checkout", "-q", "--detach", on], check=True)
            p = subprocess.run([sys.executable, __file__, "records", "run", "--record", ".handoff/t1/record-P9.md", "--repo", str(at), "--",
                                sys.executable, "-c", "import sys; sys.stdout.buffer.write(open(sys.argv[1], 'rb').read())", str(src)],
                               cwd=r, capture_output=True, text=True, encoding="utf-8", errors="replace", env=dict(os.environ, CLAUDE_PROJECT_DIR=tmp))
            assert p.returncode == 0, p.stdout + p.stderr
            log = Path(p.stdout.split("log: ")[1].strip())
            if said is None:
                log.unlink()
            p = subprocess.run([sys.executable, __file__, "records", "full-line", log.as_posix(), ".handoff/t1/record-P3.md", *more],
                               cwd=r, capture_output=True, text=True, encoding="utf-8", errors="replace", env=dict(os.environ, CLAUDE_PROJECT_DIR=tmp))
            return p.returncode, p.stdout + p.stderr, before, rec.read_bytes()

        good = f"step1 exit 0  5s x selftest\nwall 9s\nFULL {later}: ALL PASSED of 18\n"
        part = f"step1 exit 0  5s x selftest\nPART {later}: ALL PASSED of 1\n"
        wrapped = f"COMMIT: {sha} a test\n  with a long subject\n" + verify + red + "CLEAN-UP: none\n  and a wrapped line"
        crlf = f"\ufeff## Owner words\nMake it red.\n\n## Brief\nSCREENS: none: x\n\n## Result\n{ready}".replace(full, "").replace("\n", "\r\n").encode("utf-8")
        for said, record in ((good, one + verify + red), (good.replace("\n", "\r\n"), wrapped), (good.encode("utf-16"), wrapped),
                             (f"FULL {whole}: ALL PASSED of 18\nexit 0\n", one + verify + red),
                             (f"all passed {whole}\n", one + verify + red),
                             (f"FULL {sha}: ALL PASSED of 18\n", one + verify + red),
                             (good.replace("step1 exit 0", "step1 exit 3") + "exit 1\n", one + verify + red),  # the run's receipt is the proof, not these
                             (part, one + verify + red), (part + good, one + verify + red),
                             (good, one + verify + ran(later, "own selftests", "P3") + red),  # a full run is still written beside a part run
                             (good, crlf)):
            code, out, before, after = fill(said, record)
            assert code == 0 and "written" in out, (said, code, out)
            label = b"VERIFY: own selftests on " if part in str(said) else b"VERIFY: full check on "
            added = [x for x in after.splitlines() if x and x not in before.splitlines()]
            assert len(added) == 1 and added[0].startswith(label), (label, added)
            assert [x for x in after.splitlines() if x and x != added[0]] == [x for x in before.splitlines() if x], (before, after)
            assert after.count(b"\r\n") == (after.count(b"\n") if b"\r\n" in before else 0), after
            assert whole.encode() not in after, "a 40-character id reads as a secret when the record is saved"
            p = subprocess.run([sys.executable, __file__, "records", "handoff", ".handoff/t1/record-P3.md"], cwd=r,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", env=dict(os.environ, CLAUDE_PROJECT_DIR=tmp))
            assert p.returncode == 0, (after, p.stdout + p.stderr)
        for said in (good, part):
            code, out, before, after = fill(said, ready)
            assert code == 0 and "already" in out and before == after, (said, code, out)
        other = r / ".handoff" / "t1" / "record-P4.md"
        other.write_text("## Result\n" + newer, encoding="utf-8")
        for said, record, more, want in (
                (None, one, (), "not proven"),
                (b"", one, (), "no line"),
                ("step1 exit 0\nstep2 exit 1\n", one, (), "no line"),
                (f"FULL {later}: FAILED 1 of 18\n", one, (), "did not pass"),
                (f"PART {later}: FAILED 1 of 2\n", one, (), "did not pass"),
                (f"FULL {later}: ALL PASSED of 18, 2 skipped\n", one, (), "did not pass"),
                (f"FULL {later}: ALL PASSED of 0\n", one, (), "did not pass"),
                (good + f"FULL {later}: FAILED 1 of 18\n", one, (), "did not pass"),
                (good + f"all passed {sha}\n", one, (), "more than one commit"),
                (f"note: FULL {later}: ALL PASSED of 18\n", one, (), "no line"),
                ("all passed\nALL PASSED of 18\n", one, (), "no line"),
                (f"FULL {sha}: ALL PASSED of 18\n", newer, (), "not the newest commit"),
                ("FULL 1234abc: ALL PASSED of 18\n", one, (), "not the newest commit"),
                (good, verify, (), "no COMMIT line"),
                (good, "COMMIT: not applicable: nothing built\n", (), "no COMMIT line"),
                (good, "## Result\nCOMMIT: \u00e9\n".encode("latin-1"), (), "utf-8"),
                (f"FULL {sha}: ALL PASSED of 18\n", one, (".handoff/t1/record-P4.md",), "record-P4.md: the log's run"),  # one refused, none written
                (good, one, (".handoff/t1/record-gone.md",), "record-gone.md"),
                (good, one, (".handoff/t1/answers.md",), "not a record")):
            code, out, before, now = fill(said, record, *more)
            assert code == 5 and want in out and "nothing written" in out and before == now, (said, record, want, code, out)

        # card 1013: a single app card owes the full check to the release: a warning, and a stop in any doubt
        live = "refs/remotes/origin/main"
        base = run_git(r, "rev-parse", "HEAD").strip()
        run_git(r, "update-ref", live, base)
        first, second = commit("c.txt", "one\n"), commit("d.txt", "two\n")

        def card(*ids, name: str = "P7", at: Path = r, extra: str = "", more: tuple = ()) -> tuple:
            return handoff_of("".join(f"COMMIT: {x} a part\n" for x in ids) + extra + ran(ids[-1], name=name, at=at)
                              + "RED WITHOUT FIX: not applicable: no test in it\nCLEAN-UP: none\n", name=name, more=more)

        def stopped(case: str, *ids, want: str = "no clean full check", **how) -> None:
            code, said = card(*ids, **how)
            assert code == 5 and want in said and "Traceback" not in said, (case, code, said)

        for more in ((), ("--qa",)):
            code, said = card(first, second, more=more)
            assert code == 0 and "hand-off ok" in said and re.search(rf"(?m)^warning: .*{second}.*full check owed on the release join", said), (more, code, said)
        stopped("a commit in between that no COMMIT line names", second)
        stopped("one named only as its base", second, extra=f"FILES: d.txt (on top of {first})\n")
        stopped("the newest commit is not the last one", second, first)
        stopped("a release", first, second, name="REL-2")
        for name in ("release-x3", "x-Join"):  # made with cherry-pick, so no merge commit shows it
            stopped(name, first, second, name=name)
        red_run = ran(second, "npm test", "P7", ok=False)
        log = re.search(r"runs/(\w+)", red_run)[1]
        stopped("a red run", first, second, want="did not pass")
        stopped("a red run that was withdrawn", first, second, extra=f"RUN WITHDRAWN: runs/{log}: it was red\n")
        run_git(r, "update-ref", live, second)
        stopped("already live", first, second, name="P8")
        run_git(r, "update-ref", "-d", live)
        stopped("no live version", first, second, name="P8")
        run_git(r, "update-ref", live, base)
        (r / ".claude-plugin").mkdir()
        (r / ".claude-plugin" / "marketplace.json").write_text("{}", encoding="utf-8")
        stopped("the project is the team repo", first, second, name="P8")
        shutil.rmtree(r / ".claude-plugin")
        subprocess.run(git + ["checkout", "-q", "-b", "side", base], check=True)
        side = commit("e.txt", "side\n")
        for ids in ((first, second, side), (side, first, second), (f"{first}, {side}", second)):  # QA would test only a part
            stopped("a named commit the newest one does not hold", *ids, name="P8")
        subprocess.run(git + ["checkout", "-q", "-"], check=True)
        subprocess.run(git + ["merge", "-q", "--no-ff", "-m", "a join", "side"], check=True)
        join = run_git(r, "rev-parse", "HEAD").strip()[:9]
        stopped("a join", first, second, side, join, name="P8")
        stopped("a join below the newest commit", first, second, side, join, commit("f.txt", "three\n"), name="P8")
        subprocess.run(git + ["checkout", "-q", "--detach", second], check=True)
        (r / "plugins").mkdir(exist_ok=True)
        stopped("a plugin file", first, second, commit("plugins/g.txt", "x\n"), name="P8")
        team = r / ".handoff" / "team"
        subprocess.run(["git", "clone", "-q", tmp, str(team)], check=True)
        run_git(team, "update-ref", live, second)
        run_git(team, "checkout", "-q", "--detach", second)
        run_git(team, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "a text")
        (r / "CLAUDE.md").write_text(f"- TEAM REPO CLONE: {team.as_posix()}\n", encoding="utf-8")
        stopped("a team repo commit", run_git(team, "rev-parse", "HEAD").strip()[:9], name="P8", at=team)
        stopped("a commit both repos hold", first, second, name="P8")


def tool_lines_selftest() -> None:
    """card 912: in every record only a line `records run` wrote is proof. QA's cases A1-A23, B1-B12 and C1-C4, by the real commands."""
    import tempfile
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        r, runs, copy, bad = Path(tmp) / "a b", Path(tmp) / "runs é", Path(tmp) / "copy", []
        r.mkdir()
        env = dict(os.environ, HOME=tmp, USERPROFILE=tmp, CLAUDE_PROJECT_DIR=str(r), **{RUNS_DIR: str(runs)})
        for key in [x for x in env if x.startswith("CLAUDIA_HEAVY_")]:
            del env[key]  # a job of its own queue, not of the one that runs this
        here = r / ".handoff" / "t1"
        here.mkdir(parents=True)

        def git(*args, at=r, when=None) -> str:
            return subprocess.run(["git", "-C", str(at), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True,
                                  text=True, env=dict(env, GIT_COMMITTER_DATE=when) if when else env).stdout.strip()

        def commit(name: str, text: str) -> str:
            (r / name).parent.mkdir(exist_ok=True)
            (r / name).write_text(text, encoding="utf-8")
            git("add", "--", name)
            git("commit", "-qm", name)
            return git("rev-parse", "HEAD")[:9]

        def tool(*args, cwd=r, **more) -> tuple:
            p = subprocess.run([sys.executable, "-I", os.path.abspath(__file__), "records", *args], cwd=cwd, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", env=env, **more)
            return p.returncode, p.stdout + p.stderr

        def expect(case: str, ok, *seen) -> None:
            if not ok:
                bad.append(f"{case}: {' | '.join(' '.join(str(x).split())[:300] for x in seen)}")

        plain, both = ((),), ((), ("--qa",))

        def handoff(name: str, code: int, want: str = "", case: str = "", modes: tuple = both) -> None:
            kids = [subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), "records", "handoff", f".handoff/t1/{name}", *more], cwd=r, env=env,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace") for more in modes]
            for kid in kids:
                said, got = kid.communicate()[0], kid.returncode
                expect(case or name, got == code and want in said, got, said)

        def write(name: str, result: str, brief: str = "", extra: str = "") -> Path:
            text = f"## Owner words\nMake it red.\n\n## Brief\nSCREENS: none: a script\n{brief}\n## Result\n{result}\n\n## QA\n{extra}\n\n## Audit\n"
            (here / name).write_text(text, encoding="utf-8", newline="\n")
            return here / name

        def result_of(name: str) -> str:
            return sections((here / name).read_text(encoding="utf-8"))["Result"]

        def lines(name: str) -> list:
            return [x for x in result_of(name).splitlines() if x.startswith("VERIFY:")]

        git("init", "-q", ".")
        (r / ".gitattributes").write_text("* -text\n", encoding="utf-8")
        git("add", ".gitattributes")
        git("commit", "-qm", "start")
        # check.py <text or @file> [exit]: prints it, then ends the way it is told; full.py prints a full run's last line
        old = commit("check.py", "import os, sys\ntext = sys.argv[1]\n"
                     "sys.stdout.buffer.write(open(text[1:], 'rb').read() if text[0] == '@' else text.encode())\nend = sys.argv[2:] or ['0']\n"
                     "if end[0] == 'kill':\n    os.kill(os.getpid(), 9)\nif end[0] == 'state':\n"
                     "    sys.exit(int(open(end[1]).read()))\nif end[0] == 'edit':\n    open('check.py', 'a').write('# x\\n')\n    sys.exit(0)\n"
                     "sys.exit(int(end[0]))\n")
        commit("full.py", "import subprocess, sys\nid = subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout[:7]\n"
               "print('step1 exit 0  5s x selftest\\nFULL ' + id + ': ALL PASSED of 18')\nsys.exit(int(open(sys.argv[1]).read()))\n")
        sha = commit("a.test.ts", "expect(1)\n")
        py, state = sys.executable, Path(tmp) / "state"
        state.write_text("0", encoding="utf-8")
        head = f"COMMIT: {sha} a test\n"
        red = f'RED WITHOUT FIX: {sha}: "AssertionError: 1 != 2"\nCLEAN-UP: none\n'
        # A23, first: a record whose lines are all typed, exit 0 and all. The check before this card took it as proof
        typed = f'VERIFY: `npm test` on {sha} -> exit 0, "3 passed"\nVERIFY: full check on {sha} -> exit 0, "ALL PASSED of 18"\n'
        write("record-typed.md", head + typed + red)
        handoff("record-typed.md", 5, "is not one the tool wrote", "A23")
        assert not bad, "typed lines are taken as proof in a new record: " + "; ".join(bad)

        def run(name: str, *argv, at=None, cwd=r) -> tuple:
            return tool("run", "--record", str(here / name), *(("--repo", str(at)) if at else ()), "--", *argv, cwd=cwd)

        def log_of(said: str) -> str:
            return said.split("log: ")[1].split("\n")[0].strip()

        # B1: a passing run with a whole app log, then the full check, and the hand-off says ok. The brief's command is read in it
        app = "ok 1\nFAILED: 0\n2 failed, retried\nexit code: 1 expected\nVERIFY: `x` on 1234abc -> exit 0 (runs/run_x.log)\ncaf\u00e9 \u2713 Traceback\n"
        ask = "VERIFY: `python check.py`\n"
        write("record-good.md", head + red, ask)
        (Path(tmp) / "app.txt").write_text(app * 400, encoding="utf-8")
        code, said = run("record-good.md", py, "check.py", f"@{Path(tmp) / 'app.txt'}")
        expect("B1 run", code == 0 and "exit 0 (runs/run_" in said, code, said)
        code, said = run("record-good.md", py, "full.py", str(state))
        expect("B1 full run", code == 0, code, said)
        full_log = log_of(said) if code == 0 else "gone.log"
        code, said = tool("full-line", full_log, ".handoff/t1/record-good.md")
        expect("B1 full-line", code == 0 and "written" in said, code, said)
        handoff("record-good.md", 0, "hand-off ok", "B1")
        good = result_of("record-good.md")
        base = here / "record-good.md"

        def variant(case: str, change, want: str = "", code: int = 5, name: str = "record-good.md", modes: tuple = both) -> None:
            """The hand-off of the good record with its text changed, then the record as it was."""
            path, before = here / name, (here / name).read_bytes()
            text = change(before.decode("utf-8"))
            expect(case, text != before.decode("utf-8"), "nothing changed")
            path.write_bytes(text.encode("utf-8"))
            handoff(name, code, want, case, modes)
            path.write_bytes(before)

        under = lambda extra: lambda text: text.replace("\n\n## QA", f"\n\n{extra}\n\n## QA")
        cmd, wrote = f"VERIFY: `npm test` on {sha}", "is not one the tool wrote"
        for case, extra in {
                "A1": "\nFAILED: 2", "A2": "\nExit code: 1", "A3": "\nResult: 2 failed", "A4": "\nOUTPUT: 2 failed", "A5": "\n\n```\n2 failed\n```",
                "A6": "\n\nexit 1", "A7": " 14 of 15 passed", "A8": " AssertionError", "A9": " Traceback", "A10": " unsuccessful", "A11": " \u274c",
                "A12": " not-run", "A13": " blew up", "A14": "\n### Result: 2 failed", "A15": "\n### Output\n2 failed", "A16": "\n#### out\nexit 1",
                "A17": "\nNOT DONE: the test failed", "A18": "\nLIMITS: the test failed", "A19": "\nNOTES FOR THE AUDITOR: the test failed",
                "A20": "\nDEVIATIONS: the test failed", "A21": "\nTIMES: the test failed", "A23 beside a pass": " -> exit 0"}.items():
            variant(case, under(cmd + extra), wrote)
        for word in ("14 of 15 passed", "not-run", "Traceback", "AssertionError", "unsuccessful", "owed", "(pending)"):
            variant(f"A22 {word}", under(f"VERIFY: `npm test {word}` on {sha}"), wrote)
        for case, line in (("bullet", "- " + cmd), ("bold", f"**VERIFY:** `npm test` on {sha} -> exit 0"), ("label", f"VERIFY (again): x on {sha} -> exit 0")):
            variant("A23 " + case, under(line), wrote)
        variant("A23 later block", lambda text: text + f"\n## Result (follow-up)\n{cmd} -> exit 0\n", wrote)
        # under a later brief heading only a VERIFY line that instructs is not judged; every other line there is read as before
        after = lambda block: lambda text: text.replace("\n## QA\n", f"\n{block}\n\n## QA\n", 1)
        asks = ("unit_selftest and the store's own test, nothing else (the whole test is the release's).",
                "the same four selftests on the new commit, each as its own run.",
                "the checks that read a changed file, and the build\n  with STATE_DIR on a throwaway folder, each through `tool run 2`.",
                "the same two commands as in round 1 (git part, records part), on the new commit, through `tool run`.")
        for ask_line in asks:
            variant(f"instruction: {ask_line}", after(f"## Round 2 brief (QA's B1 and B2)\nVERIFY: {ask_line}"), "hand-off ok", 0)
        told = "VERIFY: " + asks[0]
        variant("an OUTPUT after a blank line", after(f"## Round 2 brief\n{told}\n\nOUTPUT: as in round 1"), "hand-off ok", 0)
        for head_line in ("## Brief, round 3 (the results of round 2)", "## round 2 BRIEF"):
            variant(f"brief block {head_line}", after(f"{head_line}\n{told}"), "hand-off ok", 0)
            variant(f"after {head_line}", after(f"{head_line}\n{told}\n\n## Result, round 2\n{told}"), wrote)
            variant(f"neutral block after {head_line}", after(f"{head_line}\n{told}\n\n## Joins\n{told}"), wrote)
        for head_line in ("## Result (round 2 brief)", "## Result of the round 2 brief", "## Round 2 result (after the brief)", "## Deviations from the brief",
                          "## Joins (brief by the lead)"):
            variant(f"not a brief: {head_line}", after(f"{head_line}\n{told}"), wrote)
        built = f"COMMIT: {sha} a test\nVERIFY: `python check.py` on {sha} -> exit 0\nTests: 2 failed"
        for head_line in ("## Round 2 brief and what was built", "## Round 2, brief and outcome", "## Brief summary of round 2", "## Brief report",
                          "## Round 2 brief, done", "## Round 2 brief\n### Result, round 2"):
            variant(f"results under {head_line}", after(f"{head_line}\n{built}"), wrote)
        for line in ("npm test, 14 done, all fine", "npm test, 2 broken", "npm test, all passed", "`npm test, passed`", "npm test\n  14 done", f"npm test on {sha}",
                     "`npm test`\nOUTPUT: 3 passed", "`npm test`\nOUTPUT: 2 failed, exit 1", "`npm test`\nWHERE: here\n- **Output** (short): all fine",
                     "`npm test`\nWHERE: here\n- **Output** (short): 3 rows", "`npm test`\nOUTPUT: all fine",
                     "`npm test`\nResult: 3 passed", "`npm test`\nTests: 2 broken", "`npm test`\n- 3 passed", f"`npm test`\nON: {sha}", "`npm test\n14 done\n`x`",
                     "the commands of round 1, 3 broken"):
            variant(f"a result there: {line}", after(f"## Round 2 brief and what was built\nVERIFY: {line}"), wrote)
        side = commit("b.test.ts", "expect(2)\n")
        git("reset", "-q", "--hard", "HEAD~1")
        for line in (f"Built in {side}: the switch is repaired, its test is in.", f"- Built: {side}\n- Tests: 2 failed", f"| COMMIT | {side} |"):
            variant(f"a commit there: {line}", after(f"## Round 2 brief and what was built\n{line}"), "adds tests that no RED WITHOUT FIX line")
        write("record-words.md", f"COMMIT: not applicable: words only\nRED WITHOUT FIX: not applicable: words only\nCLEAN-UP: none\n\n## Round 2 brief\n{told}")
        handoff("record-words.md", 5, "no VERIFY line in", "an instruction is no VERIFY line of the result")

        # B6: one character of each part of a tool line; B7: a line of another record; B8: the log
        first = next((x for x in good.splitlines() if x.startswith("VERIFY: `")), cmd)
        for case, a, b in (("exit code", "-> exit 0", "-> exit 1"), ("result", "-> exit 0", "-> exit 0."), ("commit", f"on {sha[:7]}", f"on {old[:7]}"),
                           ("command", "check.py", "chick.py"), ("log", "runs/run_2", "runs/run_3"), ("space", "VERIFY: ", "VERIFY:  "), ("end", ".log)", ".log) ")):
            changed_line = b.join(first.rsplit(a, 1))
            variant(f"B6 {case}", lambda text: text.replace(first, changed_line), wrote)
        variant("B6 full line", lambda text: text.replace("ALL PASSED of 18", "ALL PASSED of 19"), wrote)
        variant("B6 word added under it", lambda text: text.replace(first, first + "\n  1 failed"), "hand-off ok", 0)  # no text near it is read
        write("record-copied.md", good)
        handoff("record-copied.md", 5, wrote, "B7 another record")
        other = Path(tmp) / "other"
        (other / ".handoff" / "t1").mkdir(parents=True)
        git("init", "-q", ".", at=other)
        git("commit", "-qm", "another start", "--allow-empty", at=other)
        git("fetch", "-q", str(r), "HEAD", at=other)  # it even holds the commit
        shutil.copy(base, other / ".handoff" / "t1")
        code, said = tool("handoff", ".handoff/t1/record-good.md", cwd=other)
        expect("B7 another repository", code == 5 and wrote in said, code, said)
        git("worktree", "add", "-q", "--detach", str(copy))
        (copy / ".handoff" / "t1").mkdir(parents=True)
        shutil.copy(base, copy / ".handoff" / "t1")
        code, said = tool("handoff", ".handoff/t1/record-good.md", cwd=copy)
        expect("B7 the same project in another folder", code == 0, code, said)
        ran = runs / (re.search(r"run_\w+", first) or ["none"])[0]
        ran = ran.with_suffix(".log")
        held = ran.read_bytes() if ran.is_file() else b""
        for case, now_holds in (("missing", None), ("emptied", b""), ("cut short", held[:-1]), ("changed", held.replace(b"ok 1", b"ok 2"))):
            ran.unlink(missing_ok=True) if now_holds is None else ran.write_bytes(now_holds)
            handoff("record-good.md", 5, "no log as it was saved", f"B8 {case}")
        ran.write_bytes(held)
        handoff("record-good.md", 0, case="B8 put back")

        # B2, B3, B9, B10: a run that did not pass
        def fresh(name: str) -> None:
            """A new record that passes: its own run and the full check."""
            write(name, head + red)
            for got in (run(name, py, "check.py", "fine", "state", str(state)), tool("full-line", full_log, f".handoff/t1/{name}")):
                expect(f"{name} start", got[0] == 0, *got)
        fresh("record-state.md")
        handoff("record-state.md", 0, case="one full run serves several records")
        state.write_text("1", encoding="utf-8")
        code, said = run("record-state.md", py, "check.py", "exit 0", "state", str(state))
        expect("B2", code == 1 and "-> FAILED, exit 1" in said and len(lines("record-state.md")) == 3, code, said)
        handoff("record-state.md", 5, "did not pass", "B2 and B3, pass then fail")
        variant("B3 the failed line taken out", lambda text: "\n".join(x for x in text.split("\n") if "-> FAILED" not in x), "did not pass", name="record-state.md")
        variant("B3 the failed line moved up", lambda text: text.replace(lines("record-state.md")[-1], "").replace(head, head + lines("record-state.md")[-1] + "\n\n"),
                "did not pass", name="record-state.md")
        state.write_text("0", encoding="utf-8")
        run("record-state.md", py, "check.py", "exit 0", "state", str(state))
        run("record-state.md", py, "check.py", "fine", "state", str(state))
        handoff("record-state.md", 0, case="B3, fail then pass")
        # N5: a pass takes out the tool's own failed line of that command, no other line; each run keeps its log and receipt
        write("record-again.md", head + red)
        state.write_text("1", encoding="utf-8")
        run("record-again.md", py, "check.py", "one", "state", str(state))
        run("record-again.md", py, "check.py", "two", "state", str(state))
        failed, kept = lines("record-again.md"), len(list(runs.iterdir()))
        mine = failed[0][:-1] + ", typed)" if failed else "-"
        path = here / "record-again.md"
        path.write_bytes((under(mine)(path.read_text(encoding="utf-8")).replace("## Audit\n", f"## Audit\n{failed[0]}\n")).encode("utf-8"))
        state.write_text("0", encoding="utf-8")
        run("record-again.md", py, "check.py", "one", "state", str(state))
        now = lines("record-again.md")
        expect("N5", len(now) == 3 and now[:2] == [failed[1], mine] and "-> exit 0" in now[2] and path.read_text(encoding="utf-8").endswith(failed[0] + "\n")
               and len(list(runs.iterdir())) == kept + 2, now, failed)
        # card 990: a script of the installed plugin is the same check after an update of the plugin; nothing else about it is left open
        shelf = Path(tmp) / "some one" / "plugins" / "cache" / "claudia-team-setup" / "claudia-team-setup"
        other_shelf = Path(tmp) / "some one" / "tools"
        for folder in (shelf / "1.2.3", shelf / "1.2.4", other_shelf / "1.2.3", other_shelf / "1.2.4"):
            (folder / "scripts").mkdir(parents=True)
            for name in ("probe.py", "other.py"):
                shutil.copy(r / "check.py", folder / "scripts" / name)
        probe = lambda version, name="probe.py", at=shelf: str(at / version / "scripts" / name)

        def updated(name: str, before: list, after: list) -> None:
            """A new record with `before` failed, then `after` passed."""
            fresh(name)
            for end, argv in (("1", before), ("0", after)):
                state.write_text(end, encoding="utf-8")
                code, said = run(name, py, *argv, "state", str(state))
                expect(f"990 {name}, exit {end}", code == int(end), code, said)
        updated("record-update.md", [probe("1.2.3"), "x"], [probe("1.2.4"), "x"])
        handoff("record-update.md", 0, "hand-off ok", "990 a fail, then a pass under a later version")
        expect("990 the failed line is taken out", "-> FAILED" not in result_of("record-update.md"), lines("record-update.md"))
        for name, before, after in (("record-update-script.md", [probe("1.2.3"), "x"], [probe("1.2.4", "other.py"), "x"]),
                                    ("record-update-words.md", [probe("1.2.3"), "x"], [probe("1.2.4"), "y"]),
                                    ("record-update-folder.md", [probe("1.2.3", at=other_shelf), "x"], [probe("1.2.4", at=other_shelf), "x"])):
            updated(name, before, after)
            handoff(name, 5, "did not pass", f"990 another check, {name}")
            expect(f"990 {name} keeps its failed line", "-> FAILED" in result_of(name), lines(name))
        fresh("record-update-red.md")
        state.write_text("1", encoding="utf-8")
        run("record-update-red.md", py, probe("1.2.3"), "x", "state", str(state))
        handoff("record-update-red.md", 5, "did not pass", "990 a fail nothing replaces")
        run("record-update.md", py, probe("1.2.3"), "x", "state", str(state))
        handoff("record-update.md", 5, "did not pass", "990 a newer fail under another version replaces the pass")
        state.write_text("0", encoding="utf-8")
        in_cache = "C:/some one/plugins/cache/claudia-team-setup/claudia-team-setup/"
        for case, a, b, same_check in (
                ("forward slashes", in_cache + "1.2.3/scripts/a.py", in_cache + "10.20.30/scripts/a.py", True),
                ("backslashes", (in_cache + "1.2.3/scripts/a.py").replace("/", "\\"), (in_cache + "1.2.4/scripts/a.py").replace("/", "\\"), True),
                ("a home folder", "/home/x/.claude" + in_cache[11:] + "1.2.3/a.py", "/home/x/.claude" + in_cache[11:] + "1.2.4/a.py", True),
                ("a version folder further down", in_cache + "1.2.3/lib/2.0.0/a.py", in_cache + "1.2.3/lib/2.0.1/a.py", False),
                ("two numbers", in_cache + "1.2/a.py", in_cache + "1.3/a.py", False),
                ("four numbers", in_cache + "1.2.3.4/a.py", in_cache + "1.2.3.5/a.py", False),
                ("a word after the numbers", in_cache + "1.2.3-old/a.py", in_cache + "1.2.4-old/a.py", False),
                ("no path behind it", in_cache + "1.2.3", in_cache + "1.2.4", False),
                ("another plugin", in_cache[:-19] + "other/1.2.3/a.py", in_cache[:-19] + "other/1.2.4/a.py", False),
                ("another source", in_cache.replace("cache/claudia-team-setup", "cache/other") + "1.2.3/a.py",
                 in_cache.replace("cache/claudia-team-setup", "cache/other") + "1.2.4/a.py", False),
                ("a longer folder name", in_cache.replace("/plugins", "/my-plugins") + "1.2.3/a.py", in_cache.replace("/plugins", "/my-plugins") + "1.2.4/a.py", False),
                ("a path inside code", f"open('{in_cache}1.2.3/a.py')", f"open('{in_cache}1.2.4/a.py')", False),
                ("a path behind a flag", f"--file={in_cache}1.2.3/a.py", f"--file={in_cache}1.2.4/a.py", False)):
            keys = [run_key({"argv": ["python", x], "commit": "0" * 40}) for x in (a, b)]
            expect(f"990 key, {case}", (keys[0] == keys[1]) == same_check, *keys)
        # a kill of the check, and of the tool itself with an older pass on record
        fresh("record-kill.md")
        code, said = run("record-kill.md", py, "check.py", "exit 0", "kill")
        expect("B9 killed", code == 1 and "-> FAILED" in said, code, said)
        handoff("record-kill.md", 5, "did not pass", "B9 killed")
        code, said = run("record-kill.md", py, "-c", "import subprocess, sys; subprocess.run([sys.executable, '-c', 'import time; time.sleep(30)'], timeout=1)")
        expect("B9 timed out", code == 1 and "-> FAILED" in said, code, said)
        fresh("record-stop.md")
        slow, go = Path(tmp) / "slow.py", Path(tmp) / "go"
        slow.write_text("import os, sys, time\nopen(sys.argv[1] + '.on', 'w').close()\nend = time.time() + 60\n"
                        "while not os.path.exists(sys.argv[1]) and time.time() < end:\n    time.sleep(.05)\n", encoding="utf-8")
        go.write_text("", encoding="utf-8")
        code, said = run("record-stop.md", py, str(slow), str(go))
        expect("B9 slow, passed", code == 0, code, said)
        go.unlink()
        Path(f"{go}.on").unlink()
        kid = subprocess.Popen([py, "-I", os.path.abspath(__file__), "records", "run", "--record", str(here / "record-stop.md"), "--", py, str(slow), str(go)],
                               cwd=r, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        until = time.time() + 30
        while not Path(f"{go}.on").exists() and time.time() < until:
            time.sleep(.05)
        handoff("record-stop.md", 5, "has not ended", "B9 still running")
        kid.kill()
        kid.wait()
        go.write_text("", encoding="utf-8")
        handoff("record-stop.md", 5, "or was stopped", "B9 the tool was stopped")
        # N1: a failed or stopped run is withdrawn in words, as a note; only passes after it count, and no brief command goes that way
        name_of = lambda text: (re.findall(r"runs/(run_\w+)", text) or ["none"])[-1]
        stuck = name_of(tool("handoff", ".handoff/t1/record-stop.md")[1])
        away = lambda log, why="a mistyped command": under(f"RUN WITHDRAWN: runs/{log}{why and ': ' + why}")
        variant("N1 a stopped run", away(stuck), f"runs/{stuck} is withdrawn: a mistyped command", name="record-stop.md")
        variant("N1 a stopped run, the pass before it", away(stuck), f"runs/{stuck} was withdrawn after this pass: run it again", name="record-stop.md")
        fresh("record-wrong.md")
        code, said = run("record-wrong.md", py, "chekc.py", "x")
        wrong = name_of(said)
        handoff("record-wrong.md", 5, f"runs/{wrong}", "N1 the stop names the run")
        variant("N1 a failed run, its line taken out", lambda text: away(wrong + ".log")("\n".join(x for x in text.split("\n") if "-> FAILED" not in x)),
                "was withdrawn after this pass", name="record-wrong.md")
        for case, change in (("no reason", away(wrong, "")), ("an empty reason", away(wrong, " -")), ("another record's run", away(stuck)),
                             ("a run that passed", away(name_of(lines("record-wrong.md")[0]))), ("no such run", away("run_x"))):
            variant(f"N1 {case}", change, "RUN WITHDRAWN line", name="record-wrong.md")
            variant(f"N1 {case}, the run", change, "did not pass", name="record-wrong.md")
        variant("N1 a brief command", lambda text: away(wrong)(text).replace("SCREENS: none: a script\n", "SCREENS: none: a script\nVERIFY: `python chekc.py x`\n"),
                "the brief names", name="record-wrong.md")
        state.write_text("1", encoding="utf-8")
        failed = name_of(run("record-wrong.md", py, "full.py", str(state))[1])
        variant("N1 a full check, its older pass stays out", lambda text: away(failed)(away(wrong)(text)), "no clean full check", name="record-wrong.md")
        state.write_text("0", encoding="utf-8")
        heavy = str(Path(__file__).with_name("heavy.py"))
        # the brief's command passes, fails with one more argument, is withdrawn: that run can go, and both checks are run again
        write("record-more.md", head + red, "VERIFY: `python check.py more state`\n")

        def both() -> None:
            run("record-more.md", py, "check.py", "more", "state", str(state))
            tool("full-line", log_of(run("record-more.md", py, "full.py", str(state))[1]), ".handoff/t1/record-more.md")
        both()
        handoff("record-more.md", 0, case="N1 before one more argument")
        state.write_text("1", encoding="utf-8")
        more = name_of(run("record-more.md", py, "check.py", "more", "state", str(state), "--wrong")[1])
        queued = name_of(run("record-more.md", py, heavy, "run", py, "check.py", "more", "state", str(state), "--wrong")[1])
        state.write_text("0", encoding="utf-8")
        path = here / "record-more.md"
        path.write_bytes(away(queued)(away(more)(path.read_text(encoding="utf-8"))).encode("utf-8"))
        handoff("record-more.md", 5, f"runs/{queued} was withdrawn after this pass: run it again", "N1 one more argument")
        both()
        handoff("record-more.md", 0, f"runs/{more} is withdrawn: a mistyped command", "N1 one more argument, both run again")
        handoff("record-more.md", 0, f"runs/{queued} is withdrawn: a mistyped command", "N1 one more argument through heavy.py, both run again")
        state.write_text("1", encoding="utf-8")
        more = name_of(run("record-more.md", py, "check.py", "more", "state", str(state))[1])
        state.write_text("0", encoding="utf-8")
        variant("N1 the brief's command itself", away(more), "the brief names", name="record-more.md")
        variant("N1 the refusal says what to do with the line", away(more), "take the RUN WITHDRAWN line out", name="record-more.md")
        # the same command in its other forms: queued for real, the others written into that run's receipt
        state.write_text("1", encoding="utf-8")
        queued = name_of(run("record-more.md", py, heavy, "run", py, "check.py", "more", "state", str(state))[1])
        state.write_text("0", encoding="utf-8")
        variant("N1 the brief's command through heavy.py", away(queued), "the brief names", name="record-more.md")
        kept_as = next(runs.glob(f"*{queued}.json"))
        seen = json.loads(kept_as.read_text(encoding="utf-8"))
        plain_form, on = [py, "check.py", "more", "state", str(state)], seen["commit"][:7]
        named = lambda text: text.replace("check.py more state`", "check.py more <commit> state`")
        for case, argv, brief in (("through env", ["env", "PYTHONUTF8=1", "HERE=C:/a b/c", *plain_form], str),
                                  ("through heavy.py check", [py, heavy, "check", "--commit", on, *plain_form], str),
                                  ("with <commit> filled in", [py, "check.py", "more", on, "state"], named),
                                  ("with <commit> filled in, through both", [py, heavy, "run", "env", "A1=x", py, "check.py", "more", on, "state"], named)):
            kept_as.write_text(json.dumps({**seen, "argv": argv}), encoding="utf-8")
            variant(f"N1 the brief's command {case}", lambda text: brief(away(queued)(text)), "the brief names", name="record-more.md")
        # any other run that holds the brief's words: only that command's own pass after it lets it go, never a NOT RUN entry
        write("record-ask.md", head + red, "VERIFY: `python check.py more state`\n")
        run("record-ask.md", py, "check.py", "more", "state", str(state))
        state.write_text("1", encoding="utf-8")
        other = name_of(run("record-ask.md", py, "-X", "utf8", "check.py", "more", "state", str(state))[1])
        state.write_text("0", encoding="utf-8")
        tool("full-line", log_of(run("record-ask.md", py, "full.py", str(state))[1]), ".handoff/t1/record-ask.md")
        path, kept_as = here / "record-ask.md", next(runs.glob(f"*{other}.json"))
        seen = json.loads(kept_as.read_text(encoding="utf-8"))
        gone_line = lambda text: "\n".join(x for x in text.split("\n") if not ("check.py more state" in x and "-> exit 0" in x))
        not_run = lambda text: under("NOT RUN: `python check.py more state`, settled")(gone_line(away(other)(text)))
        for case, argv in (("-X utf8", seen["argv"]), ("timeout", ["timeout", "900", *plain_form]), ("one more argument", [*plain_form, "--wrong"])):
            kept_as.write_text(json.dumps({**seen, "argv": argv}), encoding="utf-8")
            variant(f"N1 {case}, the brief's command as NOT RUN", not_run, "needs a pass of the brief's", name="record-ask.md")
            variant(f"N1 {case}, only the pass before it", away(other), "needs a pass of the brief's", name="record-ask.md")
        # card 930: nor does a pass of one part stand in for it
        run("record-ask.md", py, "check.py", "more", "state", str(state), "TEAM_SELFTEST_PART=a")
        variant("a part run after the withdrawn run", not_run, "needs a pass of the brief's", name="record-ask.md")
        run("record-ask.md", py, "check.py", "more", "state", str(state))
        variant("N1 one more argument, then the brief's command passes", away(other), f"runs/{other} is withdrawn", 0, "record-ask.md")
        fresh("record-refused.md")
        before, had = (here / "record-refused.md").read_bytes(), len(list(runs.iterdir()))
        whole = git("rev-parse", "HEAD")
        git("branch", "older", old)
        git("tag", "older-tag", old)
        for case, argv in {
                "B9 never started": ["no-such-program"], "no command": [], "B10 bash": ["bash", "-c", f"{py} check.py x 1 | tail"],
                "N1 the brief's command in bash -c": ["bash", "-c", f"cd . && {py} check.py more state"],
                "N1 bash -c behind timeout": ["timeout", "900", "bash", "-c", f"{py} check.py more state"],
                "B10 bash, joined flags": ["bash", "-lc", "false; true"], "B10 bash, an option first": ["bash", "-o", "pipefail", "-c", "false || true"],
                "B10 sh behind heavy.py": [py, "heavy.py", "run", "sh", "-c", "false || true"], "B10 cmd": ["cmd", "/c", "exit 1 || exit 0"],
                "B10 cmd, capitals": ["CMD.EXE", "/S", "/C", "x"], "B10 powershell": ["powershell", "-Command", "x; exit 0"],
                "B10 powershell, bare": ["powershell", "-NoProfile", "x; exit 0"], "B10 pwsh": ["pwsh", "-c", "x"],
                "B10 pwsh, encoded": ["pwsh", "-EncodedCommand", "eAA="], "B10 pwsh, short": ["pwsh", "-e", "eAA="],
                "backtick": [py, "-c", "'`'"], "new line": [py, "-c", "1\n2"], "a secret": [py, "x.py", "--token=" + "a1b2c3d4e5"],
                "a whole id": [py, "x.py", whole], "B4 another commit's check": [py, "heavy.py", "check", "--commit", old, "npm", "test"],
                "B4 HEAD~1": [py, "check.py", "--commit", "HEAD~1"], "B4 a branch": [py, "check.py", "x", "0", "--commit", "older"],
                "B4 a tag": [py, "check.py", "--commit=older-tag"], "B4 a short id": [py, "check.py", "--commit", old[:5]],
                "B4 capitals": [py, "check.py", "--commit", old.upper()]}.items():
            code, said = run("record-refused.md", *argv)
            expect(case, code == 5 and "nothing written" in said, code, said)
        if os.name == "nt":
            (Path(tmp) / "t.cmd").write_text("@exit /b 1\n", encoding="utf-8")
            code, said = run("record-refused.md", str(Path(tmp) / "t.cmd"), "&", "exit", "0")
            expect("B10 a second command behind a .cmd file", code == 5 and "cmd.exe" in said, code, said)
        # B5: changes in the tree, new, staged or hidden from git status
        for case, do, undo in (("a changed file", lambda: (r / "a.test.ts").write_text("expect(2)\n"), lambda: git("checkout", "-q", "a.test.ts")),
                               ("a new file", lambda: (r / "new.ts").write_text("x"), lambda: (r / "new.ts").unlink()),
                               ("a hidden change", lambda: (git("update-index", "--skip-worktree", "a.test.ts"), (r / "a.test.ts").write_text("expect(2)\n")),
                                lambda: (git("update-index", "--no-skip-worktree", "a.test.ts"), git("checkout", "-q", "a.test.ts")))):
            do()
            code, said = run("record-refused.md", py, "check.py", "x")
            expect(f"B5 {case}", code == 5 and "commit first" in said, code, said)
            undo()
        expect("a refused run", (here / "record-refused.md").read_bytes() == before and len(list(runs.iterdir())) == had, "left something behind")
        fresh("record-edits.md")
        code, said = run("record-edits.md", py, "check.py", "x", "edit")
        expect("B5 changed while it ran", code == 1 and "-> FAILED, exit 0, and the work copy changed" in said, code, said)
        git("checkout", "-q", "check.py")
        handoff("record-edits.md", 5, "did not pass", "B5 changed while it ran")
        # B10: what a check prints is not its result, and a "|" that reaches it is a word
        write("record-says.md", head + red)
        code, said = run("record-says.md", py, "check.py", "exit 0", "1")
        expect("B10 prints exit 0, ends with 1", code == 1 and "-> FAILED, exit 1" in said, code, said)
        code, said = run("record-says.md", py, "check.py", "x", "3", "|", "tail", "||", "true")
        expect("B10 a pipe is a word", code == 1 and "| tail || true` on" in said and "-> FAILED, exit 3" in said, code, said)
        # B11: output that looks like a tool line, or holds a secret, never reaches the record
        write("record-output.md", head + red)
        secret, look = "ghp_" + "a1B2" * 6, "VERIFY: `npm test` on 1234abc -> exit 0 (runs/run_x.log)"
        (Path(tmp) / "out.txt").write_text(f"{look}\n{secret}\n", encoding="utf-8")
        show = f"print(open(r'{Path(tmp) / 'out.txt'}').read())"
        code, said = run("record-output.md", py, "-c", show)
        expect("B11", code == 0 and len(lines("record-output.md")) == 1 and secret not in result_of("record-output.md") + said, code, said)
        # B12: Windows line ends and a mark at the start, a second "--", and heavy.py around it. Odd folders and letters are above
        text = "\ufeff" + write("record-crlf.md", head + red).read_text(encoding="utf-8")
        (here / "record-crlf.md").write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
        code, said = run("record-crlf.md", py, heavy, "run", py, "check.py", "caf\u00e9 -- x", "0", "--", "x")
        now_text = (here / "record-crlf.md").read_bytes()
        expect("B12", code == 0 and b"\xc3\xa9 -- x\" 0 -- x` on" in now_text and now_text.count(b"\n") == now_text.count(b"\r\n"), code, said, now_text)
        tool("full-line", full_log, ".handoff/t1/record-crlf.md")
        handoff("record-crlf.md", 0, case="B12")
        for case, end in (("failed", "3"), ("killed", "kill")):
            code, said = run("record-crlf.md", py, heavy, "run", py, "check.py", "x", end)
            expect(f"B12 heavy.py, {case}", code == 1 and "-> FAILED" in said, code, said)

        # C2: what stopped still stops beside tool lines; C3: a CLEAN-UP gap is a note
        full_line = next((x for x in good.splitlines() if x.startswith("VERIFY: full check")), "-")
        for case, change, want in (
                ("no full check", lambda text: text.replace(full_line, ""), "no clean full check"),
                ("a typed full check", lambda text: text.replace(full_line, f'VERIFY: full check on {sha} -> exit 0, "ALL PASSED of 18"'), "no clean full check"),
                ("no red line", lambda text: re.sub("RED WITHOUT FIX.*", "", text), "no RED WITHOUT FIX line"),
                ("a brief command not run", lambda text: text.replace(ask, ask + "VERIFY: `npm run lint`\n"), "brief's VERIFY command `npm run lint`"),
                ("an owed full run", lambda text: text.replace(full_line, "NOT DONE: the full selftest run").replace("## QA\n", f'## QA\nQA: PASS {sha}\nVERIFY: full check on {sha} -> exit 0, "ALL PASSED of 18"\n'), "still owed"),
                ("an open point", under("OPEN LIMITS: a long name is cut."), "open point is not marked")):
            variant(f"C2 {case}", change, want)
        variant("C3", lambda text: text.replace("CLEAN-UP: none\n", ""), "warning: no CLEAN-UP line", 0)
        variant("a check not run, said so", lambda text: text.replace(ask, ask + "VERIFY: `npm run lint`\n").replace("\n\n## QA", "\n\nNOT RUN: npm run lint\n\n## QA"), "", 0)
        # C4: a full-run line that failed, or another commit's, refuses a log; and so does a log no run saved. What else the
        # checks print is not read (N2): the receipt says the run passed. Each written line is taken out again
        for case, line, want in (("indented", f"  FULL {sha[:7]}: FAILED 1 of 18", "did not pass"), ("failed", f"FULL {sha[:7]}: FAILED 1 of 18", "did not pass"),
                                 ("two commits", f"all passed {old[:7]}", "more than one commit"),
                                 ("N2 the checks' own output", "exit code: 1\nstep05 exit timeout\nTraceback (most recent call last):", "written")):
            (Path(tmp) / "out.txt").write_text(f"step1 exit 0  5s x selftest\n{line}\nFULL {sha[:7]}: ALL PASSED of 18\n", encoding="utf-8")
            code, said = run("record-says.md", py, "-c", show)
            expect(f"C4 {case}, the run", code == 0, code, said)
            held = (here / "record-says.md").read_bytes()
            code, said = tool("full-line", log_of(said), ".handoff/t1/record-says.md")
            expect(f"C4 {case}", code == (0 if want == "written" else 5) and want in said and ("nothing written" in said) == (code == 5), code, said)
            (here / "record-says.md").write_bytes(held)
        clean = f"step1 exit 0  5s x selftest\nFULL {sha[:7]}: ALL PASSED of 18\n"
        (Path(tmp) / "made.log").write_text(clean, encoding="utf-8")
        Path(full_log).with_name("run_made.log").write_text(clean, encoding="utf-8")
        for made in (Path(tmp) / "made.log", Path(full_log).with_name("run_made.log")):
            code, said = tool("full-line", str(made), ".handoff/t1/record-says.md")
            expect("a handmade log", code == 5 and "is not the log of a passing" in said, code, said)
        state.write_text("1", encoding="utf-8")
        code, said = run("record-good.md", py, "full.py", str(state))
        expect("a full run that failed", code == 1, code, said)
        for name in (log_of(said), full_log):  # the failed one's own log says ALL PASSED; and the older pass no longer stands
            code, said = tool("full-line", name, ".handoff/t1/record-says.md")
            expect("a full run that failed", code == 5 and "nothing written" in said, code, said)
        handoff("record-good.md", 5, "did not pass", "a full run that failed")
        state.write_text("0", encoding="utf-8")
        code, said = run("record-good.md", py, "full.py", str(state))
        tool("full-line", log_of(said), ".handoff/t1/record-good.md")

        # C1: the same in a record git has held for years: no date, name or text brings typed lines back
        write("record-open.md", head + typed + red)
        git("add", "-f", ".handoff/t1/record-open.md")
        git("commit", "-qm", "an open record", when="1700000000 +0000")
        handoff("record-open.md", 5, wrote, "C1 open")
        # a part run is written as one, passes the hand-off, and leaves the brief's own command to be shown
        write("record-part.md", head + red, "VERIFY: `python team.py records selftest`\n")
        run("record-part.md", py, "check.py", "x", at=copy)
        code, said = run("record-part.md", py, "check.py", f"PART {sha[:7]}: ALL PASSED of 2", at=copy)
        code, said = tool("full-line", log_of(said), ".handoff/t1/record-part.md")
        expect("a part run", code == 0 and f'VERIFY: own selftests on {sha[:7]} -> exit 0, "ALL PASSED of 2" (runs/' in result_of("record-part.md"), code, said)
        handoff("record-part.md", 5, "brief's VERIFY command `python team.py records selftest`", "a part run is not the brief's command")
        variant("a part run, the brief's command named as not run", under("NOT RUN: team.py records selftest"), "hand-off ok", 0, "record-part.md")

        # card 930: a part set in the shell is on no line, so the command does not get it
        write("record-shell.md", head + red)
        env["TEAM_SELFTEST_PART"] = "a"
        code, said = run("record-shell.md", py, "-c", "import os, sys; sys.exit('TEAM_SELFTEST_PART' in os.environ)", at=copy)
        expect("a part set in the shell reached the command", code == 0, code, said)

        # B4: after a new commit every line is one of an older commit; a side commit; a full run on a later one that holds it
        newer = commit("b.txt", "a fix\n")
        fix = lambda text: text.replace(head, head + f"COMMIT: {newer} a fix\n")
        handoff("record-good.md", 0, case="B4 before the fix is named")
        variant("B4 an older commit", fix, "not on the newest commit")
        variant("B4 no commit", lambda text: text.replace(head, "COMMIT: not applicable: nothing built\n"), "hand-off ok", 0, modes=plain)
        # a piece with no commit owes every other line and a passing run, held to no commit; only --qa asks it for the full check
        none = "COMMIT: not applicable: a study, nothing built\n"
        write("record-none.md", none + "RED WITHOUT FIX: not applicable: nothing built\nCLEAN-UP: none\n")
        handoff("record-none.md", 5, "no VERIFY line", "no commit at all")
        for case, change, want in (("a commit beside it", lambda text: text.replace(none, none + head), "no clean full check"),
                                   ("no red line", lambda text: re.sub("RED WITHOUT FIX.*", "", text), "no RED WITHOUT FIX line"),
                                   ("no owner words", lambda text: text.replace("Make it red.", ""), "record-none.md"),
                                   ("a typed VERIFY line", under(cmd + " -> exit 0"), wrote)):
            variant(f"no commit, {case}", change, want, name="record-none.md")
        code, said = run("record-none.md", py, "check.py", "none", "state", str(state))
        handoff("record-none.md", 0, "hand-off ok", "no commit, a run that passed", plain)
        handoff("record-none.md", 5, "no clean full check", "no commit, a run that passed, --qa", (("--qa",),))
        variant("no commit, its line edited", lambda text: text.replace("-> exit 0", "-> exit 0."), wrote, name="record-none.md")
        held = Path(log_of(said)).read_bytes()
        Path(log_of(said)).write_bytes(held + b"x")
        handoff("record-none.md", 5, "no log as it was saved", "no commit, its log changed")
        Path(log_of(said)).write_bytes(held)
        state.write_text("1", encoding="utf-8")
        run("record-none.md", py, "check.py", "none", "state", str(state))
        handoff("record-none.md", 5, "did not pass", "no commit, a run that failed")
        state.write_text("0", encoding="utf-8")
        write("record-side.md", head + red)
        git("checkout", "-q", "--detach", old, at=copy)
        (copy / "side.txt").write_text("x", encoding="utf-8")
        git("add", "side.txt", at=copy)
        git("commit", "-qm", "side", at=copy)
        code, said = run("record-side.md", py, "check.py", "x", at=copy)
        expect("B4 side run", code == 0, code, said)
        handoff("record-side.md", 5, "not on the newest commit", "B4 a side commit")
        write("record-joined.md", head + red)
        run("record-joined.md", py, "check.py", "x")
        handoff("record-joined.md", 5, "not on the newest commit", "B4 a later commit, not a full run")
        git("checkout", "-q", "--detach", sha, at=copy)
        run("record-joined.md", py, "check.py", "x", at=copy)
        code, said = run("record-joined.md", py, "full.py", str(state))
        code, said = tool("full-line", log_of(said), ".handoff/t1/record-joined.md")
        expect("a full run on a later commit", code == 0, code, said)
        handoff("record-joined.md", 0, case="a full run on a later commit that holds it")
        # after a fix the same command, its commit named in it, is run again: the older line stops nothing
        write("record-fix.md", head + red)
        run("record-fix.md", py, "check.py", f"--commit={sha}", at=copy)
        text = (here / "record-fix.md").read_text(encoding="utf-8")
        (here / "record-fix.md").write_text(fix(text), encoding="utf-8", newline="\n")
        run("record-fix.md", py, "check.py", f"--commit={newer}")
        code, said = run("record-fix.md", py, "full.py", str(state))
        tool("full-line", log_of(said), ".handoff/t1/record-fix.md")
        handoff("record-fix.md", 0, case="run again after a fix")
        broken = runs / f"{receipt_tag(record_place(here / 'record-fix.md'))}-x.json"
        broken.write_text("{", encoding="utf-8")
        handoff("record-fix.md", 5, "cannot be read", "a broken receipt")
        assert not bad, f"{len(bad)} case(s):\n" + "\n".join(bad)


def board_part_selftest() -> None:
    """Card 985: an approved part that vanishes stops the save; one ticked without proof or open on a closing card is printed
    once, and the save goes through. Invented cards only, through the real command."""
    import tempfile
    qid, sha, proof = os.urandom(8).hex(), os.urandom(4).hex()[:6] + "a", "a commit, a record, the new card or the owner's words"
    with tempfile.TemporaryDirectory() as tmp:
        r = Path(tmp)
        g = lambda *a: run_git(r, "-c", "user.name=t", "-c", "user.email=t@t", *a).strip()
        g("init", "-q")
        name = ".handoff/t1/tasks.md"
        (r / name).parent.mkdir(parents=True)

        def board(cards: dict, *lines: str) -> str:
            return ("| # | Piece | Stage | Next |\n|---|---|---|---|\n"
                    + "".join(f"| {n} | [Kitchen] thing {n} | {stage} | work. Assigned: Builder |\n" for n, stage in cards.items())
                    + "\n## Subtasks\n\n" + "".join(f"- {x}\n" for x in lines))

        def printed(old: str, new: str) -> list:
            stops, soft = board_hold_problems(r, old, new)
            assert all("vanished" in x for x in stops) and not any("vanished" in x for x in soft), ("only a lost part stops", stops, soft)
            return stops + soft

        def saves(old: str, new: str, how=(__file__,), answers="") -> list:
            """The same through the real command, which always goes through; its output starts as cp1252, as a pipe on Windows does."""
            (r / name).write_text(old, encoding="utf-8")
            g("add", "-f", name)
            g("commit", "-qm", "old")
            was = g("rev-parse", "HEAD")
            (r / name).write_text(new, encoding="utf-8")
            if answers:  # another warning of the same save
                (r / ".handoff/t1/answers.md").write_text(answers, encoding="utf-8")
                g("add", "-f", ".handoff/t1/answers.md")
            p = subprocess.run([sys.executable, *how, "git", "records-commit", name, "-m", "Team records"], cwd=r,
                               capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252"})
            assert p.returncode == 0 and g("rev-parse", "HEAD") != was, ("the save did not go through", new, p.stdout, p.stderr)
            assert not p.stdout or p.stdout.splitlines()[-1].startswith("committed "), p.stdout
            lines = p.stdout.splitlines()[:-1]
            got = [x for x in lines if x.startswith("warning: ") and "(card 985)" in x]
            assert ("does not name P8" in p.stdout) == bool(answers) and lines[len(lines) - len(got):] == got, ("the part lines come last, right before `committed`", p.stdout)
            return got

        def one(old: str, new: str, *want: str) -> None:
            got = printed(old, new)
            assert len(got) == 1 and "(card 985)" in got[0] and all(x in got[0] for x in want), ("one finding wanted", want, got)

        def none(old: str, new: str) -> None:
            got = printed(old, new)
            assert got == [], ("nothing should print", new, got)

        two = {"7": "building", "8": "building"}
        shut = {"7": "live", "8": "building"}
        tile, bell = f"[ ] #7 blue tile ({qid})", f"[ ] #7 red bell ({qid})"
        ticked = lambda more="": f"[x] #7 blue tile ({qid})" + more
        bare = f"`- [x] #7 blue tile ({qid}) (proof: {proof})`"
        one(board(two, tile, bell), board(two, bell), "card 7", "vanished", f"`- {tile}`")  # its sibling has the same question id
        one(board(two, tile), board(two, ticked()), "card 7", "ticked without proof", bare)
        one(board(two, tile), board(two, ticked(f" (proof: {proof})")), "ticked without proof")  # the printed line, pasted as it is
        one(board(two, tile), board(two, ticked(" done (#7) (was #8)")), "ticked without proof")
        one(board(two, tile), board(shut, tile), "card 7", "still open", bare)
        one(board(two, tile), board({"8": "building"}, tile), "card 7", "still open", bare)  # it leaves the board
        one(board(two, tile), board({"8": "building"}), "card 7", "vanished", f"`- {tile}`")
        one(board(two), board(shut), "no part line", "#7 [Kitchen] thing 7", f"`- [x] #<card> <part> (proof: {proof})`")
        one(board(two), board({"7": "live", "8": "closed on the owner's word"}), "#7 [Kitchen] thing 7; #8 [Kitchen] thing 8")
        one(board({"7": "building", "8": "live"}), board({}), "#7 [Kitchen] thing 7")  # 8 was already saved as closed
        for stage in (f"live in {sha}", "2030-01-02 (PM, checked): pushed and live, QA passed", f"Closed 2030-01-02: out in {sha}",
                      "live. Was: building, waits for QA", "built, QA passed; card moved to Live / Done in Claudia 2030-01-02"):
            one(board(two, tile), board({**two, "7": stage}, tile), "card 7", "still open", bare)
        # a Stage that states the column closes its card too, and the phone app's next builds are nothing unfinished
        column = f"Column: Done. 2030-01-02 (PM): live in {sha}; the phone app with its next builds."
        for stage in (column, "Column: Done.", "Column: Done. 2030-01-02 (PM, 10:00): installed. Was: waits for QA", f"live in {sha}; next build"):
            one(board(two, tile), board({**two, "7": stage}, tile), "card 7", "still open", bare)
            one(board(two), board({**two, "7": stage}), "no part line", "#7 [Kitchen] thing 7")
        none(board({**two, "7": column}, tile), board({**two, "7": column + " Seen."}, tile))  # it was closed before
        # a Stage that only mentions the word, holds the card or names something unfinished closes nothing
        for stage in (f"building on the live version {sha}", "two parts are live, the third is in work", f"live {sha} is joined in; QA reads it",
                      "sent to Builder: the first half is pushed", "plan written; the old door is closed", "live, on hold", "live. Hold: outside (a reply)",
                      "pushed; still to do: the Android build", "live on the web; the phone app waits for the store", "live. Open: the bell",
                      "live; one question is open", "pushed, audit next", "closed for now, in build again", "live in part", "done local, not pushed", f"done in {sha}, local",
                      "live; the rest is queued", "pushed, not live yet", "live; next: the bell", "Column: Done. Live; the bell waits for the shop",
                      "Column: Done. Hold: owner", "Column: Done. Next, the bell", "Column: Build. The old door is done",
                      "Column: Done; card moved to QA in Claudia 2030-01-02"):
            none(board(two, tile), board({**two, "7": stage}, tile))
            none(board(two), board({**two, "7": stage}))
        one("not a board\n", board(two, tile), "could not be read")

        for more in (f" in {sha}", " in record-7-tile.md", " moved to #8", ' dropped: "leave the tile out"'):
            none(board(two, tile), board(two, ticked(more)))
            none(board(two, tile), board(shut, ticked(more)))
        none(board({"8": "building"}, tile), board({"8": "building, more"}))  # a card long gone
        none(board({"8": "building"}, tile), board({"8": "building"}, ticked()))
        none(board(shut, tile), board(shut, tile, "[ ] #8 a new part"))  # an old line this save does not change
        none(board(two, tile), board({"8": "building"}, tile.replace("#7", "#8")))  # moved with its card
        none(board(two, "[ ] #7 blue tile (after the bell)"), board(two, "[ ] #7 later: blue tile, wide"))  # reworded
        none(board(two), board({"8": "building"}, "[ ] #8 the thing (was #7)"))  # the card itself became a line
        # what follows " -> " is the line's status, and a line handed on says from whom: the same part, whatever its status
        other = os.urandom(8).hex()
        for was, now in ((f"Builder: tile (7a) -> asked: {qid}", f"Builder: tile (7a) -> asked: {other}"), ("tile -> not due", "tile"), ("tile", "tile -> asked"),
                         ("Builder: late: tile", "Painter (from Builder, 2030-01-02 10:00): late: tile"), ("Builder: tile -> asked", "Painter (from Builder): tile -> not due"),
                         ("Painter (from Builder): tile", "Cook (from Painter, 2030-01-02): tile")):
            none(board(two, f"[ ] #7 {was}"), board(two, f"[ ] #7 {now}"))
        for was, now in ((f"tile -> asked: {qid}", f"bell -> asked: {qid}"), ("tile -> asked", "bell -> after the tile -> asked"), ("Builder: tile", "Painter: tile"),
                         ("tile", "bell -> after the tile"), ("Builder: tile", "Painter (from Cook): tile"), ("Builder: tile", "Painter (from Builder Two): tile"),
                         ("Builder: tile", "Painter (from Builder): bell"), ("web: tile -> asked", "phone: tile -> asked")):
            one(board(two, f"[ ] #7 {was}"), board(two, f"[ ] #7 {now}"), "vanished", f"`- [ ] #7 {was}`")
        one(board(two, "[ ] #7 tile -> asked", "[ ] #7 tile -> not due"), board(two, "[ ] #7 tile -> live"), "vanished")  # two lines never become one
        # nor an open one and a ticked one, whichever stands first: the ticked line keeps its own successor
        twins = ["[ ] #7 tile -> web", f"[x] #7 tile -> phone, {sha}"]
        later = [f"[x] #7 tile -> phone, live in {sha}", f"[x] #7 Painter (from Builder): tile -> live in {sha}"]
        for lines in (twins, twins[::-1]):
            one(board(two, *lines), board(two, later[0]), "vanished", "`- [ ] #7 tile -> web`")
            one(board(two, *(x.replace("tile", "Builder: tile") for x in lines)), board(two, later[1]), "vanished", "`- [ ] #7 Builder: tile -> web`")
            for kept in (["[ ] #7 tile -> asked", "[x] #7 tile -> phone, seen"], ["[x] #7 tile -> phone, seen", "[ ] #7 tile -> asked"]):
                none(board(two, *lines), board(two, *kept))
            # the open one is ticked in the same save: the twin's old proof is not its own, a new one is
            for more, prints in ((", done", True), (f", {sha}", True), (f", {other[:6]}b", False), (" in record-7-web.md", False)):
                ticks = [f"[x] #7 tile -> web{more}", later[0]]
                for new in (ticks, ticks[::-1]):
                    (lambda *b: one(*b, "ticked without proof") if prints else none(*b))(board(two, *lines), board(two, *new))
        one(board(two, "[ ] #7 tile -> asked"), board(two, "[x] #7 tile -> done"), "ticked without proof")
        # a tick may name the card it went to in words, also one the part named before
        for more in (" moved to card 8", " -> cards 9 and 8", " -> Cards #9, 8"):
            none(board(two, tile), board(two, ticked(more)))
        none(board(two, tile + " (card 8)"), board(two, ticked(" (card 8) -> closed: under card 8")))
        for more in (" moved to card 9", " -> card 7", " -> cards 9 and 10", " -> was card 8", " -> card 7, 8 tiles", " -> discard 8", " -> card 8-9"):
            one(board(two, tile), board(two, ticked(more)), "ticked without proof")
        one(board(two, tile + " (card 8) -> see card 8"), board(two, ticked(" (card 8) -> see card 8, done")), "ticked without proof")
        none(board(two, tile), board({**two, "9": "live"}, tile))  # a card written as done
        # every case in one save each, through the real command
        old = board({"1": "building", "2": "building", "3": "building", "4": "building"}, "[ ] #1 lost", "[ ] #2 bare", "[ ] #3 open")
        got = saves(old, board({"1": "building", "2": "building", "3": "live", "4": "live"}, "[ ] #1 lost", "[x] #2 bare", "[ ] #3 open"))
        assert len(got) == 3 and all(sum(x in y for y in got) == 1 for x in ("#2 bare", "#3 open", "#4 [Kitchen]")), got
        got = saves(old, board({"1": "live", "2": "live", "3": "live", "4": "building"}, f"[x] #1 lost in {sha}", "[x] #2 bare record-2-b.md",
                               "[x] #3 open moved to #4"))
        assert got == [], got
        old = board({"1": "live", "2": "building", "3": "building"}, "[ ] #2 part", "[ ] #3 part")
        got = saves(old, board({"2": "plan; the old one is live", "3": "live, waits for QA"}, "[ ] #2 part", "[ ] #3 part"))
        assert got == [], got
        assert len(saves(board(two, tile), board(shut, tile), answers="P8 yes\n")) == 1
        # an arrow and an emoji in the line and in the card's name are printed as they are, and a print that has nowhere to go stops nothing
        odd = "[ ] #7 list \u2192 tile \U0001f43c"
        named = lambda cards, *lines: board(cards, *lines).replace("thing", "\u2192 \U0001f43c thing")
        got = saves(named(two, odd), named({"7": "live", "8": "live"}, odd))
        assert len(got) == 2 and "#7 list \u2192 tile \U0001f43c (proof" in got[0] and "#8 [Kitchen] \u2192 \U0001f43c thing 8" in got[1], got
        mute = "import runpy, sys; sys.stdout = None; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
        assert saves(named(two, odd), named(shut, odd), ("-c", mute, __file__)) == []
        # a reader that is gone after the first line of a long print stops nothing: the save is made before it is printed
        many = [f"[ ] #7 {'wide ' * 150}{n}" for n in range(100)]
        for new, code in ((board(shut, *many), None), (board(shut, tile).replace("work. Assigned: Builder", "work"), 5)):
            (r / name).write_text(board(two, *(many if code is None else [tile])), encoding="utf-8")
            g("commit", "-qam", "old")
            was = g("rev-parse", "HEAD")
            (r / name).write_text(new, encoding="utf-8")
            p = subprocess.Popen([sys.executable, __file__, "git", "records-commit", name, "-m", "Team records"], cwd=r, text=True,
                                 encoding="utf-8", stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            said = [p.stdout.readline()] + (p.stdout.readlines() if code else [])
            p.stdout.close()
            assert p.wait() == code or code is None, (p.returncode, said)
            assert said[0].startswith("warning: " if code is None else "board row") and (g("rev-parse", "HEAD") != was) == (code is None), ("the save and its reader", code, said[-1])
            assert g("diff", "--cached", "--name-only") == "", "nothing stays staged"
            assert not code or [x[:9] for x in said] == [*["board row"] * (len(said) - 2), "warning: ", "STOP: do "], said  # last before the STOP line too
        got = saves("not a board\n", board(two, tile))
        assert len(got) == 1 and "could not be read" in got[0], got
        hub, real = hub_module(), hub_module().SUB_RE
        try:
            hub.SUB_RE = None
            stops, soft = board_hold_problems(r, board(two, tile), board(two))
        finally:
            hub.SUB_RE = real
        assert stops == [] and len(soft) == 1 and "could not be read" in soft[0], ("a fault in the check stops nothing", stops, soft)

        # the same part under another known session's name or with other brackets saves; other words, or a name no session has, do not
        (r / ".handoff/team-sessions.json").write_text('{"a": {"title": "Builder"}, "b": {"title": "Head Cook"}, "c": "odd"}', encoding="utf-8")
        for was, now in (("Head Cook: the tile, as it is (Builder, card 8) -> asked", "Builder: the tile, as it is (Builder, card 8) -> yes"),
                         ("Head Cook: the tile (card 8, wide); look then -> later", "Head Cook: the tile (cards 8 and 9, wide (or not)); look then -> later"),
                         ("Builder: a tile (card 8, local) -> later", "Builder: a tile (card 8) -> done"),
                         ("Builder: a tile (card 8, a.md) (queued: Builder)", "Head Cook: a tile (#8, a.md) (a yes)")):
            assert saves(board(two, f"[ ] #7 {was}"), board(two, f"[ ] #7 {now}")) == []
        for was, now in (("a light at today's speed (Builder)", "a light at the faster speed (Builder)"), ("web: tile", "phone: tile"),
                         ("(one)", "(two)")):
            one(board(two, f"[ ] #7 {was}"), board(two, f"[ ] #7 {now}"), "vanished", f"`- [ ] #7 {was}`")
        one(board(two, "[ ] #7 tile (a) wide"), board(two, "[ ] #8 tile (b) wide"), "vanished")  # on another card

        # a lost part stops the save, and the index is as it was, also for a file that was staged before with other text
        tool = lambda *a: subprocess.run([sys.executable, __file__, *a], cwd=r, capture_output=True, text=True, encoding="utf-8")
        index = lambda: g("ls-files", "-s")
        note, theirs = ".handoff/t1/note.md", ".handoff/t1/theirs.md"
        (r / name).write_text(board(two, tile, bell), encoding="utf-8")
        g("commit", "-qam", "old")
        (r / name).write_text(board(two, tile, bell, "[ ] #8 staged before"), encoding="utf-8")
        (r / theirs).write_text("another session's\n", encoding="utf-8")
        g("add", "-f", name, theirs)
        for start in ("a file staged before", "nothing of ours staged"):
            (r / name).write_text(board(two, bell), encoding="utf-8")
            (r / note).write_text("mine\n", encoding="utf-8")
            head, was = g("rev-parse", "HEAD"), index()
            for how in (("records", "check-commit", name, note), ("git", "records-commit", name, note, "-m", "Team records")):
                p = tool(*how)
                assert p.returncode == 5 and g("rev-parse", "HEAD") == head, (start, how, p.stdout, p.stderr)
                lost = [x for x in p.stdout.splitlines() if "vanished" in x]
                assert len(lost) == 1 and lost[0].startswith("board row 7: ") and f"`- {tile}`" in lost[0] and '" -> "' in lost[0], p.stdout
                assert "fix each board row named above" in p.stdout.splitlines()[-1], p.stdout
                assert index() == was, ("the index is as it was", start, how, was, index())
            g("reset", "-q", "--", name)
        p = tool("git", "records-commit", theirs, "-m", "Team records")
        assert p.returncode == 0 and g("show", "--name-only", "--format=", "HEAD") == theirs, ("another session's save goes through", p.stdout, p.stderr)
        # so it is at any other stop, and when the reader of a long print is gone
        (r / "out.txt").write_text("x\n", encoding="utf-8")
        g("add", "-f", "out.txt")
        was = index()
        p = tool("git", "records-commit", note, "-m", "Team records")
        assert p.returncode == 5 and "outside .handoff/: out.txt" in p.stdout and index() == was, ("any stop unstages", p.stdout, p.stderr)
        g("reset", "-q", "--", "out.txt")
        (r / name).write_text(board(two, *many), encoding="utf-8")
        g("commit", "-qam", "old")
        (r / name).write_text(board(two), encoding="utf-8")
        p = subprocess.Popen([sys.executable, __file__, "git", "records-commit", name, "-m", "Team records"], cwd=r,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        p.stdout.readline()
        p.stdout.close()
        assert p.wait() != 0 and g("diff", "--cached", "--name-only") == "", "a reader that is gone leaves nothing staged"


def board_hold_selftest() -> None:
    """PS59: an open row says who moves it next, and a push hold names a commit on top of the live version."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        r, team = Path(tmp) / "project", Path(tmp) / "team"
        for x in (r, team):
            x.mkdir()
            subprocess.run(["git", "-C", str(x), "init", "-q"], check=True)
        g = lambda repo, *a: run_git(repo, "-c", "user.name=t", "-c", "user.email=t@t", *a).strip()
        commit = lambda repo, msg: (g(repo, "commit", "-q", "--allow-empty", "-m", msg), g(repo, "rev-parse", "HEAD"))[1]
        first, live, ahead = commit(r, "first"), commit(r, "live"), commit(r, "ahead")
        side = g(r, "commit-tree", "HEAD^{tree}", "-p", first, "-m", "side")
        theirs_live, theirs = commit(team, "live"), commit(team, "ahead")
        (r / "CLAUDE.md").write_text(f"- TEAM REPO CLONE: {team}\n", encoding="utf-8")

        head = "| # | Piece | Stage | Where / commit | Next |\n|---|---|---|---|---|\n"
        row = lambda stage, nxt="work", n="7": f"| {n} | a thing | {stage} | x | {nxt} |\n"
        said = lambda stage, nxt="work. Assigned: Builder", old="": board_hold_problems(r, old, head + row(stage, nxt))
        stops = lambda *a: said(*a)[0]
        nobody, waits = "has no name in `Assigned:`", "says it waits on the owner"

        def one(want: str, stage: str, nxt: str = "work. Assigned: Builder") -> None:
            got = stops(stage, nxt)
            assert len(got) == 1 and "board row 7" in got[0] and want in got[0], (stage, nxt, got)

        def unowned(stage: str, nxt: str = "work") -> None:  # no name is a stop, with the line to add (PS76)
            got, soft = said(stage, nxt)
            assert soft == [] and len(got) == 1 and "board row 7" in got[0] and nobody in got[0], (stage, nxt, got, soft)
            assert "add ` Assigned: <session name>` at the end of its Next cell" in got[0], got

        for stage in ("building", "Hold: outside", "Hold: outside (a reply)", "Hold: session Builder", "Hold: session Builder (plan)",
                      "Hold: owner"):  # a hold tag does not stand in for the name (PS76)
            unowned(stage)
            assert said(stage, "work. Assigned: Builder") == ([], []), (stage, said(stage))

        unowned("building", "Assigned: none")
        unowned("building", "work. Assigned: <session name>")  # the line to add, pasted as it is (PS76)
        unowned("building. Was: Hold: owner", "work")
        unowned("building", "Unassigned: waiting for triage")
        unowned("building", "work. Was: Assigned: Builder")
        for stage in ("building. Hold: session (cause not known)", "queued. Hold: your decision", "the `Hold: owner` tag"):
            unowned(stage)
        for value in ("none. waiting on the build", "none yet", "nobody yet", "none (queued, after row 5)", "no one",
                      "unassigned", "TBD", "-", "\u2014. later", "(none)", ""):
            unowned("building", "work. Assigned: " + value)
        # a label only quoted, left empty in bold or followed by another tag names no one (PS76)
        for nxt in ("no card may lack `Assigned:`", "rows without `Assigned:` are refused", 'the "Assigned:" part is missing',
                    "the word `now Assigned:` is missing", "`Assigned: Builder` is the form", "**Assigned:**", "**Assigned:** ",
                    "**Assigned:** none", "Assigned: _none_", "Assigned: ?", "wait. Assigned: Hold: outside",
                    "**Assigned:** Hold: session Builder", "Assigned: Waiting for: Builder - a yes"):
            unowned("building", nxt)
        assert nobody in stops("Hold: owner", "Assigned: Needs you: a yes")[0]
        for nxt in ("Assigned: Builder", "**Assigned:** Builder", "**Assigned: Builder**", "Assigned:Builder", "Assigned: `Builder`",
                    "Assigned: - Builder", "Assigned: Holder", "rows need `Assigned:`. Assigned: Builder",
                    "Assigned: Hold: outside. Assigned: Builder"):
            assert said("building", nxt) == ([], []), (nxt, said("building", nxt))
        for stage in ("Hold: session nobody", "Hold: session  none", "Hold: session -", "Hold: outside nothing",
                      "Hold: outside none", "Hold: outside nobody (yet)"):
            unowned(stage)
        for stage, nxt in (("live and pushed", "work"),
                           ("building. Was: waits for the owner", "Assigned: Builder"),
                           ("building (was: waits for the owner)", "Assigned: Builder"),
                           ("Hold: owner (type your yes in Builder)", "Owner: type it. Assigned: Builder")):
            assert said(stage, nxt) == ([], []), (stage, nxt, said(stage, nxt))
        for stage in ("waiting for the owner", "it waits only for your push word", "waits for the owner's answer",
                      "waiting for push", "the owner's call", "Needs you: an answer", "Waiting for: Builder, Owner - a yes",
                      "waits on the owner", "waiting on the owner's answer", "waiting on your push word", "your call",
                      "not built, waits for the owner"):
            one(waits, stage, "work. Assigned: Builder")
            one(waits, "built", stage + ". Assigned: Builder")
        one(waits, "built", "Owner: decide. Assigned: Builder")
        queued, line = "Hold: session Builder (question queued)", "Needs you: queued, not posted. Assigned: Builder"
        for stage, nxt in ((queued, line), ("built. " + queued + ". Needs you: queued, not posted", "Assigned: Builder")):
            assert said(stage, nxt) == ([], []), (stage, nxt, said(stage, nxt))  # card 843
        one(waits, "Hold: session Builder (plan)", line)
        one(waits, queued, "waits for the owner. Assigned: Builder")
        for text in ("nothing waits on the owner", "not waiting for the owner", "no longer waits for the owner",
                     "nothing is waiting on the owner", "not your call", "not the owner's call"):
            assert said("building", text + ". Assigned: Builder") == ([], []), (text, said("building", text + ". Assigned: Builder"))
            assert said("built, " + text, "work. Assigned: Builder") == ([], []), (text, said("built, " + text))
        # a tag the page cannot read puts the card on no list, so it counts as no tag (PS59)
        for stage in ("Hold: owner's decision", "Hold: owner to decide in Builder", "Hold: owner (a yes) then more"):
            one(waits, stage, "Owner: decide. Assigned: Builder")
            unowned(stage)

        other = head + row("building", "Assigned: Builder") + "\n| Name | Note |\n|---|---|\n| a | waiting for the owner |\n"
        assert board_hold_problems(r, "", other) == ([], []), "a table that is not the board is skipped"
        old = head + row("building")
        assert said("building", "work", old) == ([], []), "an unchanged row is not checked"
        moved = "building; card moved to QA in Claudia 2026-01-01"
        assert said(moved, "work", old) == ([], []), "a row moved in Claudia only is not checked"
        assert said("building", "work", head + row(moved)) == ([], []), "a row whose marker went is not checked"
        assert len(said("built", "work", old)[0]) == 1, "a changed row is checked"
        page = hub_module().move_stage(old, 2, "card moved to QA in Claudia 2026-01-01")
        assert page != old and board_hold_problems(r, old, page) == ([], []), "the page's own move is not refused (PS76)"
        assert len(board_hold_problems(r, old, page.replace("| work |", "| more work |"))[0]) == 1, "an edit beside the move is (PS76)"
        for tail in ("", "; card moved to Live / Done in Claudia 2025-01-01"):  # (card 863) the move goes before the history
            was = head + row("built. Was: queued" + tail)
            page = hub_module().move_stage(was, 2, "card moved to QA in Claudia 2026-01-01")
            assert page != was and board_hold_problems(r, was, page) == ([], []), ("a move on a row with history", page)
        both = stops("waits for the owner", "work")
        assert len(both) == 2 and waits in both[0] and nobody in both[1], ("both said at once (PS76)", both)

        push = "Hold: owner (push word for {}; type it in DevOps)".format
        one("names no commit", "Hold: owner (the push word; type it in DevOps)")
        one("is unknown", push("1234567abc"))
        assert said(push(ahead[:7])) == ([], [f"board row 7: no origin/main, so push hold commit {ahead[:7]} "
                                             "is not checked against the live version"]), said(push(ahead[:7]))
        g(r, "update-ref", "refs/remotes/origin/main", live)
        g(team, "update-ref", "refs/remotes/origin/main", theirs_live)
        one("already live", push(live[:7]))
        one("already live", push(first[:12]))
        one("not on top of the live version", push(side[:7]))
        one("already live", push(theirs_live[:7]))
        for sha in (ahead, theirs):
            assert said(push(sha[:7])) == ([], []), (sha, said(push(sha[:7])))

        # M0899: a sentence that says it needs the owner's yes, command or answer shows its question, its queue or why it is not due
        no_q, qid, need = "shows no question for it", os.urandom(8).hex(), "The text needs your own command{}. Assigned: Builder"
        for mark in (f" ({qid})", " (question queued: Builder)", " (not due: planning)", " (not due: only if a fault is found)",
                     " (not due: push word in DevOps)"):
            assert said("building", need.format(mark)) == ([], []), (mark, said("building", need.format(mark)))
            assert said("building, on your yes" + mark) == ([], []), (mark, said("building, on your yes" + mark))
        for mark in ("", " (not due: after the build)", " (after the build)", " (question queued)", " (question queued: <session>)",
                     " (not due: only if <condition>)", " (not due)", " (abc1234)"):
            one(no_q, "building", need.format(mark))
        for text in ("waits for your yes", "waits on your answer", "only on your command", "on your go", "needs the owner's OK",
                     "needs owner's decision", "waits for your own word", "they need your yes", "needed your OK", "the pages wait for your word",
                     "waiting for your answer", "waiting on your yes", "after your OK", "nothing built before your yes", "until your decision",
                     "once you give your go", "until you give the owner's answer", "waits for the owner\u2019s yes. Hold: owner"):
            one(no_q, "building, " + text)
        for text in ("no longer waits for your yes", "not waiting for your answer", "not waiting on your yes", "nothing waits on your word",
                     "nothing needs your yes", "does not need your OK", "nothing is waiting on your answer", "not on your word"):  # no wait
            assert said("building, " + text) == ([], []), (text, said("building, " + text))
        one(no_q, "building, not waiting on your yes; the text needs your command")
        # round 3: a wait whose question is queued or that is not due yet asks for no `Hold: owner`; an id alone, or a mark elsewhere, does not lift it
        wait = "It waits for the owner's yes{}. Assigned: Builder"
        for mark in (" (question queued: Builder)", " (not due: planning)", " (not due: only if a fault is found)", " (not due: push word in DevOps)"):
            assert said("building", wait.format(mark)) == ([], []), (mark, said("building", wait.format(mark)))
            assert said("building. " + wait.format(mark)) == ([], []), (mark, said("building. " + wait.format(mark)))
            one(waits, "building", wait.format(". Later" + mark))
            one(waits, "building" + mark, wait.format(""))
            one(waits, "building", "Owner: decide" + mark + ". Assigned: Builder")
            one(waits, "building", wait.format(mark) + ". It is the owner's call")
        for mark in ("", f" ({qid})", " (not due: after the build)"):
            one(waits, "building", wait.format(mark))
        one(no_q, f"building by your 1 ({qid}). Hold: owner (question {qid})", need.format(""))  # a mark stands in its own sentence
        for stage in ("building. Was: it needs your yes", "building (was: it needs your yes)", "live. It needs your yes",
                      queued + ". It waits for your yes"):
            assert said(stage) == ([], []), (stage, said(stage))
        assert said("building", need.format(""), head + row("building", need.format(""))) == ([], []), "an unchanged row is not read"
        assert said(push(ahead[:7]) + ". It goes out on your word") == ([], []), "a good push hold is its own mark"
        one(no_q, push(ahead[:7]), need.format(""))
        for stage in (push(side[:7]), "Hold: owner (the push word; type it in DevOps)", "waits for the owner"):  # stopped once, not twice
            got = stops(stage + ". It goes out on your yes")
            assert len(got) == 1 and no_q not in got[0], (stage, got)

        # through the real command (PS59)
        t = r / ".handoff" / "t1"
        t.mkdir(parents=True)
        (t / "tasks.md").write_text(head + row("building"), encoding="utf-8")
        g(r, "add", "-f", "CLAUDE.md", ".handoff/t1/tasks.md")
        g(r, "commit", "-qm", "start")

        # PS22: a save with no new QA or audit result while its card is open warns; after a result, or at close, not
        (r / ".handoff" / "t2").mkdir()
        rec = t / "record-7-a.md"
        body = {"Brief": "", "QA": "", "Audit": ""}

        def saved(part: str = "", line: str = "", stage: str = "building", f: Path = rec) -> bool:
            if part:
                body[part] += line + "\n"
            text = RECORD_SKELETON
            for k, v in body.items():
                text = text.replace(f"## {k}\n\n", f"## {k}\n\n{v}\n")
            f.write_text(text, encoding="utf-8")
            (t / "tasks.md").write_text(head + row(stage, "work. Assigned: Builder"), encoding="utf-8")
            name = f.relative_to(r).as_posix()
            g(r, "add", "-f", name, ".handoff/t1/tasks.md")
            warned = bool(recommit_problems(r, [name]))
            g(r, "commit", "-qm", "save")
            return warned

        assert saved(), "PS22: a first save with no result, card open"
        assert not saved("QA", "QA: PASS aaa1111"), "PS22: a new QA result"
        assert saved("Brief", "a note"), "PS22: no new result since the last save"
        assert not saved("QA", "### Re-test at bbb2222\nQA: PASS bbb2222\nRE-TEST bbb2222: PASS"), "PS22: a re-test"
        assert not saved("Audit", "VERDICT: FAIL"), "PS22: a new audit FAIL"
        assert not saved("Audit", "VERDICT: FAIL"), "PS22: the same line again is a new round"
        assert not saved("Audit", "VERDICT: PASS"), "PS22: a new audit PASS"
        assert saved("Brief", "another note"), "PS22: an audit PASS saved earlier is no new result"
        assert not saved("Brief", "closed", stage="live"), "PS22: the close save"
        (r / ".handoff" / "t2" / "tasks.md").write_text(head + row("live"), encoding="utf-8")
        g(r, "add", "-f", ".handoff/t2/tasks.md")
        assert not saved("Brief", "done elsewhere"), "PS22: the card is done on another board"
        g(r, "rm", "-qf", ".handoff/t2/tasks.md")
        g(r, "commit", "-qm", "second board gone")
        body.update(Brief="", QA="", Audit="")
        assert not saved(f=t / "record-W.md"), "PS22: no card, first save"
        assert not saved("Brief", "again", f=t / "record-W.md"), "PS22: no card, so not shown to be early"
        two = [f".handoff/t1/record-7-{x}.md" for x in "xy"]
        for name, qa in zip(two, ("QA: PASS aaa1111", "")):
            (r / name).write_text(RECORD_SKELETON.replace("## QA\n\n", f"## QA\n\n{qa}\n"), encoding="utf-8")
        g(r, "add", "-f", *two)
        assert not recommit_problems(r, two), "PS22: one new result covers every record of its card"
        g(r, "commit", "-qm", "two records")
        body.update(Brief="", QA="", Audit="")
        retest = t / "record-7-z.md"
        assert not saved("QA", "QA: FAIL aaa1111", f=retest), "PS22: a failed QA run"
        assert not saved("QA", "RE-TEST ccc3333: PASS", f=retest), "PS22: a passing re-test line with no heading"
        assert not saved("QA", "RE-TEST ddd4444: FAIL", f=retest), "PS22: a failing re-test line with no heading"
        assert saved("Brief", "a note", f=retest), "PS22: re-test lines saved earlier are no new result"
        (t / "record-7-c.md").write_text(RECORD_SKELETON, encoding="utf-8")
        (t / "tasks.md").write_text(head + row("building", "work. Assigned: Builder"), encoding="utf-8")
        g(r, "add", "-f", ".handoff/t1/record-7-c.md", ".handoff/t1/tasks.md")
        p = subprocess.run([sys.executable, __file__, "git", "records-commit", ".handoff/t1/record-7-c.md",
                            ".handoff/t1/tasks.md", "-m", "Team records"], cwd=r, capture_output=True, text=True)
        assert p.returncode == 0 and "committed " in p.stdout and "its card 7 is still open" in p.stdout, (p.stdout, p.stderr)
        (t / "tasks.md").write_text(head + row("building"), encoding="utf-8")
        g(r, "commit", "-qm", "board back", "-o", ".handoff/t1/tasks.md")

        def records(stage: str, nxt: str = "work. Assigned: Builder", files: tuple = ("tasks.md",)) -> tuple:
            was = g(r, "rev-parse", "HEAD")
            (t / "tasks.md").write_text(head + row(stage, nxt), encoding="utf-8")
            p = subprocess.run([sys.executable, __file__, "git", "records-commit", *(f".handoff/t1/{f}" for f in files), "-m", "Team records"],
                               cwd=r, capture_output=True, text=True)
            return p.returncode, g(r, "rev-parse", "HEAD") != was, p.stdout + p.stderr

        for stage in ("built", "built. Hold: outside (a reply)"):  # (PS76)
            code, made, out = records(stage, "work")
            assert (code, made) == (5, False) and f"board row 7 {nobody}" in out, (code, made, out)
            assert "fix each board row named above" in out and "tell the owner" not in out, (code, made, out)
        # a board stop rewrites no record: only a secret shape does (PS76)
        shape = "tok" + "en = " + "abc123" * 4  # built here: the commit guard refuses it spelled out
        note, other = t / "note.md", t / "other.md"
        note.write_text(shape + "\n", encoding="utf-8")
        g(r, "add", "-f", ".handoff/t1/note.md")
        g(r, "commit", "-qm", "an older record")
        note.write_text(shape + "\na new line\n", encoding="utf-8")
        was = note.read_bytes()
        code, made, out = records("built", "work", ("tasks.md", "note.md"))
        assert (code, made) == (5, False) and note.read_bytes() == was and "redacted" not in out, (code, made, out)
        # a board stop leaves staged only what was staged before, so another save goes on (PS76)
        g(r, "reset", "-q")
        other.write_text("staged by someone else\n", encoding="utf-8")
        g(r, "add", "-f", ".handoff/t1/other.md")
        staged = lambda: g(r, "diff", "--cached", "--name-only").split()
        code, made, out = records("built", "work", ("tasks.md", "note.md"))
        assert (code, made, staged()) == (5, False, [".handoff/t1/other.md"]), (code, made, staged(), out)
        assert "run again with its tasks.md among the files" in out, out
        code, made, out = records("built", "work", ("other.md",))
        assert (code, made, staged()) == (0, True, []), (code, made, staged(), out)
        # a board someone else staged stays staged (PS76)
        g(r, "add", ".handoff/t1/tasks.md")
        code, made, out = records("built", "work", ("tasks.md", "note.md"))
        assert (code, made, staged()) == (5, False, [".handoff/t1/tasks.md"]), (code, made, staged(), out)
        g(r, "reset", "-q")
        other.write_text(shape + "\n", encoding="utf-8")  # a new secret shape is still replaced
        code, made, out = records("built", files=("other.md",))
        assert (code, made) == (0, True) and FIXTURE in other.read_text(encoding="utf-8"), (code, made, out)
        assert "abc123" not in g(r, "show", "HEAD:.handoff/t1/other.md"), "the value is not in the commit"
        code, made, out = records("built. waits for the owner")
        assert (code, made) == (5, False) and f"board row 7 {waits}" in out, (code, made, out)
        assert "fix each board row named above" in out and "tell the owner" not in out, (code, made, out)
        code, made, out = records("built. Hold: owner")
        assert (code, made) == (0, True), (code, made, out)


def rec_git_selftest() -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        r = Path(tmp)
        git = ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(git + ["init", "-q"], check=True)
        handoff(r)
        ex = r / ".git" / "info" / "exclude"
        assert ".handoff/" in ex.read_text(encoding="utf-8").split(), "untracked project: exclude added"
        ex.write_text("", encoding="utf-8")
        (r / ".handoff" / "a.md").write_text("note\n", encoding="utf-8")
        subprocess.run(git + ["add", ".handoff/a.md"], check=True)
        subprocess.run(git + ["commit", "-qm", "x"], check=True)
        handoff(r)
        assert ".handoff/" not in ex.read_text(encoding="utf-8").split(), "tracked project: exclude skipped"
        assert commit_problems(r) == []
        (r / ".handoff" / "gateway" / "maps").mkdir(parents=True)
        (r / ".handoff" / "gateway" / "maps" / "m.json").write_text("{}\n", encoding="utf-8")
        kept = (".private/x.md", ".env", ".env.local", "t/settings.local.json")  # PS22: each kind still stops
        for f in kept:
            (r / ".handoff" / f).parent.mkdir(exist_ok=True)
            (r / ".handoff" / f).write_text("x\n", encoding="utf-8")
        (r / "out.txt").write_text("x\n", encoding="utf-8")
        (r / ".handoff" / "b.md").write_text("api_key = zqvalsecret123\n", encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff", "out.txt"], check=True)
        probs = commit_problems(r)
        assert "blocked name: .handoff/gateway/maps/m.json" in probs, probs
        assert all(f"blocked name: .handoff/{f}" in probs for f in kept), probs
        assert "outside .handoff/: out.txt" in probs, probs
        assert "secret shape in .handoff/b.md: line 1" in probs, probs
        assert not any("zqvalsecret" in x for x in probs)
        sha = hashlib.sha1(b"zq-made-up").hexdigest()
        real = run_git(r, "rev-parse", "HEAD").strip()
        (r / ".handoff" / "e.md").write_text(f"note {real}\n", encoding="utf-8")
        (r / ".handoff" / "f.md").write_text(f"- `git push`: ls-remote: {sha}\n", encoding="utf-8")
        (r / ".handoff" / "g.md").write_text(f"note {sha}\n", encoding="utf-8")
        (r / ".handoff" / "h.md").write_text(f"commit token = {sha}\n", encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        probs = commit_problems(r)
        assert not any(p.startswith("secret shape in .handoff/e.md") for p in probs), "a commit of this repo passes with no git word (card 871)"
        assert "secret shape in .handoff/f.md: line 1" in probs, "an id nothing proves stops on a git line too (card 871)"
        assert "secret shape in .handoff/g.md: line 1" in probs, "a bare 40-hex that is no commit still counts"
        assert "secret shape in .handoff/h.md: line 1" in probs, "an assigned token still counts on a git line"
        (r / ".handoff" / "checkpoints").mkdir(exist_ok=True)  # PS34: the stop says whose file it is, when that is knowable
        (r / ".handoff" / "checkpoints" / "dev.md").write_text("working in t9\n", encoding="utf-8")
        assert owner_hint(r, ".handoff/t9/k.md") == " (named in checkpoint: dev)", owner_hint(r, ".handoff/t9/k.md")
        assert owner_hint(r, ".handoff/checkpoints/dev.md") == " (session checkpoint: dev)"
        assert owner_hint(r, ".handoff/h.md") == "" and owner_hint(r, ".handoff/t8/k.md") == "", "nothing to say, nothing added"
        kw = "pass" + "word"  # built here: the commit guard refuses these shapes spelled out
        (r / ".handoff" / "i.md").write_text(f"    {kw}: process.env.DB_PASSWORD,\n", encoding="utf-8")
        (r / ".handoff" / "j.md").write_text(f"    {kw}: process.env.DB_PASSWORD || 'zq-typed',\n", encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        probs = commit_problems(r)
        assert not any(p.startswith("secret shape in .handoff/i.md") for p in probs), ("P116", probs)
        assert "secret shape in .handoff/j.md: line 1" in probs, ("P116: a typed fallback still counts", probs)
        # Owner, 2026-11-27: FILES vs commit, MEMORY committed, FIX re-tested, owner quotes on record.
        subprocess.run(git + ["reset", "-q"], check=True)
        for f in ("b.md", "e.md", "f.md", "g.md", "h.md"):
            (r / ".handoff" / f).unlink()
        (r / "x").mkdir()
        (r / "x" / "a.py").write_text("a\n", encoding="utf-8")
        (r / "x" / "y.md").write_text("y\n", encoding="utf-8")
        subprocess.run(git + ["add", "x"], check=True)
        subprocess.run(git + ["commit", "-qm", "piece"], check=True)
        sha = subprocess.run(git + ["rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        t = r / ".handoff" / "t1"
        t.mkdir()
        (t / "answers.md").write_text('Owner: "Keep the panel on the left."\n', encoding="utf-8")
        (r / ".handoff" / "memory").mkdir(exist_ok=True)
        (r / ".handoff" / "memory" / "agent-memory.jsonl").write_text('{"id": "M0001", "text": "x"}\n', encoding="utf-8")
        (t / "qa-P1.md").write_text("QA: FAIL B1\n", encoding="utf-8")
        (t / "result-P1.md").write_text(
            f"MEMORY: M0001, M0002.\nCOMMIT: team {sha}, local.\nFILES: x/a.py (the fix; also see z/zz.py), x/b.py.\n"
            'OWNER ANSWERS: "Keep the panel on the left."; "Use red."\nFIX: B1 fixed.\n', encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        probs = found(r)
        n = ".handoff/t1/result-P1.md"
        assert not any("no commit id" in x for x in probs), probs  # P137: a COMMIT line with an id passes
        assert f"warning: FILES misses x/y.md (in {sha}) in {n}" in probs, probs
        assert f"warning: FILES names x/b.py, not in {sha}, in {n}" in probs, probs
        assert not any("zz.py" in x or "x/a.py" in x for x in probs), "parenthesised names and matches pass"
        assert any("MEMORY M0002" in x for x in probs) and not any("MEMORY M0001" in x for x in probs), probs
        assert f"warning: FIX in {n} but qa-P1.md has no RE-TEST {sha[:7]}: PASS" in probs, probs
        assert any("owner answer not in answers.md" in x and "Use red." in x for x in probs), probs
        assert not any("Keep the panel" in x for x in probs), probs
        mem = r / ".handoff" / "memory" / "agent-memory.jsonl"
        mem.write_text('{"id": "M0001", "kind": "setup-change", "text": "owner: \\"Keep the panel on the left.\\""}\n',
                       encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        probs = found(r)  # audit-P49 W1: each owner line is quoted in a setup-change entry
        assert any("not quoted in a setup-change memory entry" in x and "Use red." in x for x in probs), probs
        assert not any("not quoted" in x and "Keep the panel" in x for x in probs), probs
        mem.write_text('{"id": "M0001", "text": "x"}\n', encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        (t / "qa-P1.md").write_text(f"QA: FAIL B1\n## RE-TEST {sha}\nRE-TEST {sha}: FAIL\n", encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        assert any("RE-TEST" in x for x in found(r)), "a FAIL re-test is not done (audit W T3)"
        (t / "qa-P1.md").write_text(f"QA: FAIL B1\n## RE-TEST {sha}\nRE-TEST {sha}: PASS\n", encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        assert not any("RE-TEST" in x for x in found(r))
        # P91: a QA record citing an uncommitted browser-check file warns until that file is staged too
        (t / "qa-P1.md").write_text(f"QA: FAIL B1\nSee browser-pass.md lines 3-9.\nRE-TEST {sha}: PASS\n", encoding="utf-8")
        (t / "browser-pass.md").write_text("Seen: 768 light\n", encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff/t1/qa-P1.md"], check=True)
        bp = "qa-P1.md cites .handoff/t1/browser-pass.md, which has uncommitted changes"
        assert any(bp in x for x in found(r)), "untracked browser-check file"
        subprocess.run(git + ["add", "-f", ".handoff/t1/browser-pass.md"], check=True)
        assert not any(bp in x for x in found(r)), "staged browser-check file passes"
        assert not any("screenshot" in x.lower() for x in found(r)), "PS57: no screenshots report line is asked for"
        (t / "browser-pass.md").write_text("Seen: 768 light\nmore\n", encoding="utf-8")
        assert any(bp in x for x in found(r)), "unstaged edits to the browser-check file"
        subprocess.run(git + ["add", "-f", ".handoff/t1/browser-pass.md"], check=True)
        assert not any("browser" in x for x in found(r))
        # P137: a result file with no commit id is warned about; the id in the first lines is enough.
        keep137 = (t / "result-P1.md").read_text(encoding="utf-8")
        for body, refused in (("MODEL: x\nGATEWAY: none: y\n", True), ("COMMIT: none, nothing built.\n", True),
                              ("COMMIT: none, 20261209.\n", True), ("# Result 20261209 piece\nMODEL: x\n", True),
                              (f"COMMIT: none.\nMODEL: x\nBuilt in team {sha}.\n", False),
                              ("COMMIT: not applicable: no code change needed.\n", False),
                              ("COMMIT: not applicable:\n", True), ("COMMIT: not applicable: x\n", True),
                              (f"MODEL: x\nBuilt in team {sha}.\n", False)):
            (t / "result-P1.md").write_text(body, encoding="utf-8")
            subprocess.run(git + ["add", "-f", ".handoff"], check=True)
            got = [x for x in found(r) if "no commit id in" in x]
            assert bool(got) == refused, (body, got)
        # P187: a result file with no MODEL line warns.
        na = "COMMIT: not applicable: no code change needed.\n"
        for body, refused in ((na, True), (na + "MODEL:\nGATEWAY: y\n", True), (na + "MODEL: x (QA session)\n", False)):
            (t / "result-P1.md").write_text(body, encoding="utf-8")
            subprocess.run(git + ["add", "-f", ".handoff"], check=True)
            got = [x for x in found(r) if "result-P1.md has no MODEL line" in x and "audit brief" not in x]
            assert bool(got) == refused, ("P187", body, got)
        (t / "result-P1.md").write_text(keep137, encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        # P139: adding a QA or result file warns while the board row still shows it open.
        board = t / "tasks.md"
        for row, fname, refused in (("| 7 | piece P7 | QA open |", "qa-P7.md", True),
                                    ("| 7 | piece P7 | QA PASS (qa-P7.md) |", "qa-P7.md", False),
                                    ("| 7 | piece P7 | QA open |", "result-P7.md", False),
                                    ("| 7 | piece P70 | QA open |", "qa-P7.md", False),
                                    ("| 7 | piece P7 | waits for the result |", "result-P7.md", True),
                                    ("| 7 | piece P7 | QA pending |", "qa-P7.md", True),
                                    ("| 7 | piece P7 | QA round 2 open |", "qa-P7.md", True),
                                    ("| 7 | piece P7 | QA PASS, audit open |", "qa-P7.md", False),
                                    ("| 7 | piece P7 | QA pending |", "result-P7.md", False),
                                    ("| 181 | audit-181 open |", "audit-181.md", True),
                                    ("| 7 | piece P7 | QA: open |", "qa-P7.md", True),
                                    ("| 7 | piece P7 | QA PASS audit open |", "qa-P7.md", False),
                                    ("| 181 | audit-181 PASS |", "audit-181.md", False)):
            board.write_text("# board\n" + row + "\n", encoding="utf-8")
            (t / fname).write_text(f"COMMIT: team {sha}.\n", encoding="utf-8")
            subprocess.run(git + ["add", "-f", ".handoff/t1/tasks.md", f".handoff/t1/{fname}"], check=True)
            got = [x for x in found(r) if "still shows it open" in x]
            assert bool(got) == refused, (row, fname, got)
            subprocess.run(git + ["rm", "-qf", "--cached", ".handoff/t1/tasks.md", f".handoff/t1/{fname}"], check=True)
            board.unlink()
            (t / fname).unlink()
        # P190: a small change's combined record holds QA and audit as sections of its result file
        res, board_add = t / "result-P8.md", git + ["add", "-f", ".handoff/t1/tasks.md", ".handoff/t1/result-P8.md"]
        res.write_text(f"COMMIT: team {sha}.\n", encoding="utf-8")
        board.write_text("# board\n| 8 | piece P8 | QA open, audit open |\n", encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff/t1/result-P8.md"], check=True)
        subprocess.run(git + ["commit", "-qm", "p8", "-o", ".handoff/t1/result-P8.md"], check=True)
        for section, refused in (("Notes: QA open points none.\n", False), ("## QA\nQA: PASS\n", True),
                                 ("AUDIT\nVERDICT: PASS\n", True)):
            res.write_text(f"COMMIT: team {sha}.\n{section}", encoding="utf-8")
            subprocess.run(board_add, check=True)
            got = [x for x in found(r) if "still shows it open" in x]
            assert bool(got) == refused, ("P190 combined record", section, got)
        subprocess.run(git + ["rm", "-qf", ".handoff/t1/result-P8.md"], check=True)
        subprocess.run(git + ["commit", "-qm", "p8-rm", "-o", ".handoff/t1/result-P8.md"], check=True)
        subprocess.run(git + ["rm", "-qf", "--cached", ".handoff/t1/tasks.md"], check=True)
        board.unlink()
        # Audit W T1: FILES is checked against every commit on the COMMIT line together.
        (r / "x" / "c.py").write_text("c\n", encoding="utf-8")
        subprocess.run(git + ["add", "x/c.py"], check=True)
        subprocess.run(git + ["commit", "-qm", "fix", "-o", "x/c.py"], check=True)
        sha2 = subprocess.run(git + ["rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        (t / "result-P1.md").write_text(f"COMMIT: team {sha} (fix {sha2}).\nFILES: x/a.py, x/y.md.\n", encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        probs = found(r)
        assert f"warning: FILES misses x/c.py (in {sha2}) in {n}" in probs and not any("x/y.md" in x for x in probs), probs
        (t / "result-P1.md").write_text(f"COMMIT: team {sha} (fix {sha2}).\nFILES: x/a.py, x/y.md, x/c.py.\nFIX: B1.\n", encoding="utf-8")
        (t / "qa-P1.md").unlink()  # QA W B3: a FIX with no QA record at all warns too
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        assert any(f"has no RE-TEST {sha[:7]}" in x for x in found(r))
        # Owner, 2026-11-30 (audit-W4 W1): with a FIX line, each RED WITHOUT FIX line names its commit.
        for red, refused in ((f"the selftest fails on {sha2}", False), ("the selftest fails (scratchpad copy)", True),
                             ("the selftest fails on 20261130", True), ("the selftest fails on deadbeef", True),
                             ("not applicable: rule text only", False), ("not applicable", True),
                             ("not applicable: none", True), ("it is not applicable: x", True),
                             ("not applicable: never", True), ("not applicable: not run", True)):
            (t / "result-P1.md").write_text(f"COMMIT: team {sha} (fix {sha2}).\nFILES: x/a.py, x/y.md, x/c.py.\nFIX: B1.\n"
                                            f"RED WITHOUT FIX (B1): {red}\n", encoding="utf-8")
            subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
            hit = [x for x in found(r) if "RED WITHOUT FIX names no commit" in x]
            assert bool(hit) == refused, (red, hit)
        (t / "result-P1.md").write_text(f"COMMIT: team {sha}.\nFILES: x/a.py, x/y.md.\nRED WITHOUT FIX: (scratchpad copy)\n", encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        assert any("RED WITHOUT FIX names no commit" in x for x in found(r)), "checked with no FIX line too"
        # P149: a bug fix needs proof its test failed without it; a fix commit that adds tests is named.
        before, shas = (t / "result-P1.md").read_text(encoding="utf-8"), []
        for name, code in (("d.py", "assert 1 == 2\n"), ("e.md", "assert in prose only\n"), ("f.py", "assert 2 == 3\n")):
            (r / "x" / name).write_text(code, encoding="utf-8")
            subprocess.run(git + ["add", f"x/{name}"], check=True)
            subprocess.run(git + ["commit", "-qm", name, "-o", f"x/{name}"], check=True)
            shas.append(subprocess.run(git + ["rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip())
        tests, prose, more = shas
        full = subprocess.run(git + ["rev-parse", tests], capture_output=True, text=True).stdout.strip()
        na = "RED WITHOUT FIX: not applicable: rule text only\n"
        old = f'RED WITHOUT FIX: "a test" failed on {sha}\n'
        both = f"FIX: {tests} {more} answer B1."

        def red(v):
            return f"RED WITHOUT FIX: {v}\n"
        # P178: only "<commit>: <quote opening with failure output>" proves a commit that adds tests (QA B3, B8, B10)
        rows = [(f"FIX: {tests} answers B1.", old, True), (f"FIX: {tests} answers B1.", na, True),
                (f"FIX: {tests} answers B1.", old + red(f'{tests}: "AssertionError: 1 != 2"'), False),
                (f"FIX: {tests} answers B1.", red(f"{tests}: not applicable: old behaviour"), True),
                (f"FIX: {tests} answers B1.", red(f'{tests}: not applicable: an "assert" line'), True),
                ("", na, True), ("", old, True), ("", red(f'{tests}: "AssertionError: 1 != 2"'), False),
                (f"FIX: {tests} answers B1.", red(f"{tests} not run"), True),
                (f"FIX: B1,\n  fixed in {tests}.", na, True), ("FIX: B1.", na, True),
                (f"FIX: {sha2} answers B1.", na, True), (f"FIX: {prose} answers B1.", na, True),  # COMMIT counts too (P178)
                (f"FIX: {sha2} answers B1.", "", True), ("", red(f"{tests}: `AssertionError: not applicable: old; x`"), False)]
        for v in ('"assert 1 == 2" failed on {t}', '"AssertionError: 1 != 2" on {t}', '{t}: not applicable - "assert 1" is new',
                  '"assert 1 == 1" did not fail on {t}', '"assert 1 == 1" passed without the fix on {t}',
                  '"assert 1 == 1" stayed green on {t}', '"assert 1 == 1" never failed on {t}',
                  # B10: real output, then denied in words (P178)
                  '"AssertionError: 1 != 2" was not seen on {t}', '{t}: "AssertionError: 1 != 2" was not seen',
                  '{t}: "FAIL: test_a" never appeared', '{t}: `AssertionError: 1 != 2` raised, {s}: not applicable: wording',
                  '{s}: `FAIL: test_a` raised, {t}: not applicable: wording',
                  # B3: a source line, a test name or a green run's output (P178)
                  '`assert res.error is None` on {t}', '{t}: `assert res.error is None`', '{t}: `with pytest.raises(ValueError):`',
                  '{t}: "it(should fail on bad input)"', '{t}: `assert status == "failed"`', '{t}: "login fails closed"',
                  '{t}: `rejects with a TypeError`', '{t}: "12 passed, 0 failed"', '{t}: "# fail 0"', '{t}: "ValueError is raised"',
                  '{t}: "failed: 0"', '"12 passed, 0 failed" on {t}',
                  # borrowing: words before, after or around the quote, or the commit in the label (P178)
                  'see {t}: "AssertionError: x"', '"AssertionError: x": {t}', '{t}: "AssertionError: x" (code of {s})',
                  '{t}: "AssertionError: x".', '{t}: "AssertionError: x"\nand it was not run', '{t} "AssertionError: x"'):
            rows.append(("", red(v.format(t=tests, s=sha2)), True))
        rows += [("", f'RED WITHOUT FIX (on {tests}): "AssertionError: x"\n', True),
                 ("", f'RED WITHOUT FIX (B1): {tests}: "AssertionError: x"\n', True),
                 # B8: each commit that adds tests needs its own line (P178)
                 (both, red(f'{tests}: "AssertionError: 1 != 2"; {more}: no test, not applicable'), True),
                 (both, red(f'{tests}, {more}: "AssertionError: 1 != 2"'), True),
                 (both, red(f'{tests}: "AssertionError: 1 != 2"') + red(f'{more}: "FAIL: test_b"'), False)]
        for v in ('"FAIL: test_a (x.T)"', "`--- FAIL: TestA (0.00s)`", '"not ok 1 - adds numbers"', '"AssertionError"',
                  '"Traceback (most recent call last):"', "\"thread 'main' panicked at src/lib.rs:5:9:\"",
                  "`AssertionError [ERR_ASSERTION]: 1 == 2`", "`Test Case '-[T testA]' failed (0.01 seconds).`",
                  '"XCTAssertEqual failed: (1) is not equal to (2)"', '"java.lang.AssertionError: expected"', '"Error: boom"',
                  '"FAILED tests/t.py::test_a - assert 1 == 2"', "`NameError: name 'x' is not defined`"):
            rows.append(("", red(f"{tests}: {v}"), False))
        for v in ("{u}: not applicable: wording", "{u}: no test, not applicable", "{u} is not applicable", "not applicable for {u}",
                  "{u} (wording only): not applicable", "{u} passed without it", "{u} was never run", "{u}: no red run"):
            rows.append((both, red(f'{tests}: "AssertionError: 1 != 2"') + red(v.format(u=more)), True))  # QA B8 (P178)
        rows.append(("", f'- RED WITHOUT FIX: {full}: "AssertionError: 1 != 2"\n', False))
        worked = red(f"{tests}: none: the behaviour already worked")  # P182
        rows += [("", worked, False), (f"FIX: {tests} answers B1.", worked, True),
                 ("", red(f"{tests}: none: nothing"), True), (both, worked, True),
                 (f"FIX: {prose} answers B1.", worked, False), ("FIX: B1.", worked, True),
                 ("FIX: B1 from the 20261213 run.", worked, True), ("FIX: the defaced label.", worked, True)]  # QA B1 (P182)
        bad = [(fix, rd, refused) for fix, rd, refused in rows
               if bool([x for x in red_line_problems(r, n, f"COMMIT: team {tests}.\n{fix}\n{rd}") if "no proof for the" in x]) != refused]
        assert not bad, bad
        got = red_line_problems(r, n, f"COMMIT: team {tests}.\nFIX: {prose} answers B1.\n{worked}")
        assert not got, got  # P182: a fix elsewhere in the result leaves the none line clean
        checked = []  # P183: lines added to a *.check.* or *.test.* JS or TS file are a test; removals, other files are not
        for name, code in (("g.check.ts", "eq(a, b);\nthrow new Error('x');\n"), ("g.check.ts", "eq(a, b);\n"),
                           ("h.ts", "eq(a, b);\n"),
                           ("i.check.spec.ts", "eq(a, b);\n"), ("é.check.ts", "eq(a, b);\n")):
            (r / "x" / name).write_text(code, encoding="utf-8")
            subprocess.run(git + ["add", f"x/{name}"], check=True)
            subprocess.run(git + ["commit", "-qm", name, "-o", f"x/{name}"], check=True)
            checked.append(subprocess.run(git + ["rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip())
        for c, refused in zip(checked, (True, False, False, True, True)):
            body = f"COMMIT: team {c}.\nRED WITHOUT FIX: not applicable: rule text only\n"
            got = [x for x in red_line_problems(r, n, body) if f"commit {c} adds tests" in x]
            assert bool(got) == refused, (c, refused, got)
        # QA B11, B14, B15 (P178): every FIX and COMMIT line counts, an "on top of" base does not, a note under a proof is named
        ok, okm = red(f'{tests}: "AssertionError: 1 != 2"'), red(f'{more}: "FAIL: test_b"')
        for body, refused in ((f"COMMIT: team {tests}.\nCOMMIT: plugin {more}.\n{ok}", True),
                              (f"COMMIT: team {tests}.\nCOMMIT: plugin {more}.\n{ok}{okm}", False),
                              (f"COMMIT: team {tests},\n  {more}.\n{ok}", True), (f"COMMIT: team {tests},\n{more} too.\n{ok}", True),
                              (f"- COMMIT: {tests}\n- COMMIT: {more}\n{ok}", True), (f"**COMMIT:** {more}\n\n{ok}", True),
                              (f"Commit: {more} (local only).\n{ok}", True), (f"COMMIT: team {tests}, {more.upper()}.\n{ok}", True),
                              (f"COMMIT: team {tests}.\nFix: {more} answers B1.\n{ok}", True), (f"COMMITS {tests} and {more}\n{ok}", True),
                              (f"COMMIT: team {tests}.\n- FIX: {more} answers B1.\n{ok}", True),
                              (f"COMMIT: team {more} (on top of {tests}).\nFIX: {more} answers B1.\n{okm}", False),
                              (f"COMMIT: team {more}\n  (on top of origin/main {tests}).\n{okm}", False),
                              (f"COMMIT: team {tests} (on top of {more}).\n{ok}", True),  # not under it: no base (P178)
                              (f"COMMIT: team {more} (on top of {tests}).\nFIX: {tests} answers B1.\n{okm}", True),
                              (f"COMMIT: team {more} (on top of {more} {tests}).\n{okm}", True),
                              (f"COMMIT: team (on top of {tests}).\n{na}", True),
                              (f"COMMIT: team {tests}.\n{ok}\nRan on Windows.\n", False),
                              (f"COMMIT: team {tests}.\n{ok}NOT PROVEN HERE: nothing\n", False)):
            got = [x for x in red_line_problems(r, n, body) if "no proof for the" in x]
            assert bool(got) == refused, (body, got)
        got = red_line_problems(r, n, f"COMMIT: team {tests}.\n{ok}Ran on Windows.\n")
        assert any("Ran on Windows" in x and "blank line" in x for x in got), got
        # QA B16, B17 (P178): a commit not on a remote yet counts wherever it is written; a pushed one on FIX and COMMIT lines.
        loose = (f"COMMIT:\n\n- {more} add the check\n{ok}", f"COMMIT: team {tests}.\nFIX: answers QA.\n\n  - B1: fixed in {more}\n{ok}",
                 f'Commit {more} "Row 1: x".\n{ok}', f"COMMIT: team {tests}.\nFix for {more}: the check.\n{ok}",
                 f"COMMIT: team {tests}.\n{ok}\nDEVIATION: see {more}.\n")
        for body in loose:
            assert any("no proof for the" in x for x in red_line_problems(r, n, body)), body
        # card 896: a commit is left out only when another record claims it and this one's COMMIT and FIX lines do not
        env = {**os.environ, "GIT_INDEX_FILE": str(r / ".git" / "side-index")}
        def plumb(*args, text=None):
            return subprocess.run(git + list(args), input=text, env=env, capture_output=True, text=True,
                                  check=True).stdout.strip()
        def dangling(body, *parents):
            plumb("read-tree", "HEAD")
            blob = plumb("hash-object", "-w", "--stdin", text=body)
            plumb("update-index", "--add", "--cacheinfo", f"100644,{blob},x/side_test.py")
            tree = plumb("write-tree")
            return plumb("commit-tree", tree, *[a for x in parents for a in ("-p", x)], "-m", "side")[:7]
        side = dangling("s.assertEqual(1, 2)\n", "HEAD")
        joined = dangling("s.assertEqual(3, 4)\n", "HEAD", side)  # differs from both parents, so it shows a diff
        other = t / "record-other.md"
        proof = red(f'{side}: "AssertionError: 1 != 2"')
        other.write_text(f"## QA\n\n## Result\nCOMMIT: {side} another piece\nCOMMIT: team {joined}\n"
                         f"DEVIATION: see {more}.\n{proof}" + red(f'{joined}: "AssertionError: 3 != 4"'), encoding="utf-8")
        mine, own_later = f"COMMIT: team {tests}.\n{ok}\n", f"\n\n- B1: fixed in {more}\n"
        rows896 = [(mine + f"DEVIATION: {side} is another piece's.\n", side, False),
                   (mine + f"FIX: {side} answers B1.\n", side, True),  # on its own FIX line
                   (mine + f"COMMIT: team {side}\n", side, True),  # claimed by both
                   (mine + f"COMMIT: {side} mine\n", side, True), (mine + f"COMMIT: {tests}, {side} mine\n", side, True),
                   (f"COMMIT: {tests} Copy from source {side}\n{ok}\n", side, False),  # named in the subject only
                   (f"COMMIT: {more} (on top of {side}).\n{okm}\nVERIFY: full check on {joined} -> exit 0\n", side, True),
                   # a claimed combined commit excuses no base
                   (f"COMMIT: team {more} (on top of {side}).\n{okm}\nVERIFY: full check on {joined} -> exit 0\n", side, True)]
        # QA B1-B3: a commit no other record claims stays asked, in any layout
        rows896 += [(mine + text, more, True) for text in (
            f"DEVIATION: tests added in {more}.\n", f"Follow-up commit: {more}\n",
            f"COMMITS (second round):\n\n- {more} more tests\n", "FIX answers QA B1" + own_later,
            "Fix: answers QA B1." + own_later, f"FIX: QA finding on {tests}.\n\n- fixed in {more}\n")]
        # a COMMIT line's own id is the one it opens with: a later one is a mention, as in a merge line
        rows896 += [(f"COMMIT: {more} Merge of {side} (another piece)\n{okm}", side, False),
                    (f"COMMIT: {tests} Merge of {more} (another piece)\n{ok}", more, True),  # no other record claims it
                    (mine + f"FIX: QA finding on {tests}, fixed in {side}\n", side, True),  # a FIX line keeps every id
                    (mine + f"COMMIT: 20261230 Merge of {side}\n", side, True)]  # the first id that is a commit
        bad = [i for i, (body, sha, asked) in enumerate(rows896)
               if any(f"commit {sha} adds tests" in x for x in red_line_problems(r, n, body)) != asked]
        assert not bad, ("card 896 rows", bad)
        claims, excused = other.read_text(encoding="utf-8"), []
        # a merge line names a commit another record claims without its red line
        other.write_text(f"## Result\nCOMMIT: {side} another piece\n{na}", encoding="utf-8")
        got = red_line_problems(r, n, f"COMMIT: {more} Merge of {side} (another piece)\n{okm}")
        assert any(f"commit {side} adds tests" in x for x in got), ("card 896: a merge line names an unproven claim", got)
        for where in ("## Brief\n", "## QA\n", "## Audit\n", "## Brief\n```\n## Result\n", "## Result (QA fix)\n"):  # or a quoted or unread one
            other.write_text(f"## Result\n\n{where}COMMIT: {side} another piece\n", encoding="utf-8")
            if not any(f"commit {side} adds tests" in x for x in red_line_problems(r, n, rows896[0][0])):
                excused.append(where)
        assert not excused, ("card 896: claimed outside ## Result", excused)
        # nor does one whose record has no proof for it
        other.write_text(f"## Result\nCOMMIT: team {joined}\n{na}", encoding="utf-8")
        got = [body for body, sha, _ in rows896 if joined in body and not any(f"commit {side} adds tests" in x for x in red_line_problems(r, n, body))]
        assert not got, ("card 896: an unproven claim excuses a base", got)
        # the other record's claim counts in any round's Result block, and only with its red line there
        for text, asked in ((f"## Result\nCOMMIT: {tests} x\n\n## Result, round 3\nCOMMIT: {side} x\n{proof}", False),
                            (f"## Result\nCOMMIT: {side} x\n{red(f'{side}: none: it already worked')}", False),
                            (f"## Result\nCOMMIT: {side} x\n", True), (f"## Result, round 3\nCOMMIT: {side} x\n", True),
                            (f"## Result\nCOMMIT: {side} x\n{na}", True), (f"## Result\nCOMMIT: {side} x\nFIX: {side}\n{red(f'{side}: none: it already worked')}", True),
                            (f"## Result\nCOMMIT: {side} x\n\n## QA\n{proof}", True), (f"## Result\n{proof}", True),
                            (f"## Result\n```\nCOMMIT: {side} x\n{proof}```\n", True),
                            (f"## Result\n\n## Round 2 brief\nCOMMIT: {side} x\n{proof}", True)):
            other.write_text(text, encoding="utf-8")
            got = any(f"commit {side} adds tests" in x for x in red_line_problems(r, n, rows896[0][0]))
            assert got == asked, ("another piece's commit", text)
        other.write_text(claims, encoding="utf-8")
        own_record = other.relative_to(r).as_posix()  # a record's own claim leaves nothing out
        assert any(f"commit {side} adds tests" in x for x in red_line_problems(r, own_record, rows896[0][0])), "card 896 self"
        alone = dangling("s.assertEqual(5, 6)\n", "HEAD")
        # card 914 (B1): two records that open with a range from one commit never excuse each other
        ranges = f"COMMIT: {alone}..{tests}\n{na}", f"COMMIT: {alone}..{more}\n{na}"
        for name, body, theirs in ((n, *ranges), (own_record, *ranges[::-1])):
            (r / (own_record if name == n else n.replace("result-", "record-"))).write_text("## Result\n" + theirs, encoding="utf-8")
            assert any(f"commit {alone} adds tests" in x for x in red_line_problems(r, name, body)), ("card 914: B1", name)
        (r / n.replace("result-", "record-")).unlink()
        # card 906: two commits that share their first 7 characters are told apart by the full id
        tree, seen = plumb("rev-parse", f"{alone}^{{tree}}"), {}
        for i in range(10 ** 6):
            body = f"tree {tree}\nauthor t <t@t> 1 +0000\ncommitter t <t@t> 1 +0000\n\n{i}\n".encode()
            one = hashlib.sha1(b"commit %d\0" % len(body) + body).hexdigest()
            if one[:7] in seen:
                break
            seen[one[:7]] = one, body
        for raw in (seen[one[:7]][1], body):
            subprocess.run(git + ["hash-object", "-t", "commit", "-w", "--stdin"], input=raw, capture_output=True, check=True)
        one, two, twin = one[:12], seen[one[:7]][0][:12], one[:7]
        fail = red(f'{one}: "FAIL: x"')
        other.write_text(f"## Result\nCOMMIT: {two}\n" + red(f'{two}: "FAIL: x"'), encoding="utf-8")
        many, bad = f"{one[:7]} names more than one commit", []
        for body, want in ((f"COMMIT: {one[:7]}\n{na}", many), (f"COMMIT: {tests}\nFIX: {twin}\n{ok}", many),
                           (f"COMMIT: {one}\n" + red(f'{one[:7]}: "FAIL: x"'), many),
                           (f"COMMIT: {one}\n{na}", f"commit {one} adds tests"), (f"COMMIT: {two}\n{fail}", f"commit {two} adds tests"),
                           (f"COMMIT: {tests}\n{ok}\nDEVIATION: see {one}.\n", f"commit {one} adds tests"),  # the other record claims its twin
                           (f"COMMIT: {tests}\n{ok}\nDEVIATION: see {two}.\n", ""), (f"COMMIT: {one}\n{fail}", ""),
                           (f"COMMIT: {one}\nFIX: {tests}\n{ok}" + red(f"{one}: none: it already worked"), ""),
                           (f"COMMIT: {one}\nFIX: {one}\n" + red(f"{one}: none: it already worked"), f"commit {one} adds tests")):
            got = red_line_problems(r, n, body)
            if not (any(want in x for x in got) if want else not got):
                bad.append((body, want, got))
        # in prose each commit a shared id can mean is checked; it is never a base
        note, asks = mine + f"DEVIATION: see {twin}.\n", lambda c: f"commit {c} adds tests"
        for claimed, body, wants in (((one, two), note, []), ((two,), note, [one]), ((one,), note, [two]), ((), note, [one, two]),
                                     ((two,), f"COMMIT: {tests} (on top of {twin}).\n{ok}", [many]),
                                     ((two,), mine + f"Built on top of {twin}.\n", [one])):
            other.write_text("## Result\n" + "".join(f"COMMIT: {c}\n" + red(f'{c}: "FAIL: x"') for c in claimed), encoding="utf-8")
            got = red_line_problems(r, n, body)
            if len(got) != len(wants) or not all(any((w if w == many else asks(w)) in x for x in got) for w in wants):
                bad.append((claimed, body, wants, got))
        assert not bad, ("card 906 rows", bad)
        # card 906: a TEAM REPO CLONE that is not on this machine is passed over, and the rest is still asked
        (r / "CLAUDE.md").write_text(f"TEAM REPO CLONE: {r / 'missing'}\n", encoding="utf-8")
        try:
            if not any(asks(alone) in x for x in red_line_problems(r, n, mine + f"DEVIATION: see {alone}.\n")):
                bad.append("missing clone: not asked")
        except SystemExit as e:
            bad.append(f"missing clone: {e}")
        (r / "CLAUDE.md").unlink()
        assert not bad, ("card 906: missing clone", bad)
        other.unlink()
        subprocess.run(git + ["update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
        # QA B17 (P178): a pushed commit between "Commit" or "Fix" and the colon, and a base under a commit only in prose.
        na_line = "RED WITHOUT FIX: not applicable: rule text only\n"
        for body, refused in ((f"Commit {more}: add the check\n{ok}", True), (f'Commit {more} "Row 1: x".\n{ok}', True),
                              (f"COMMIT: team {tests}.\nFix for {more}: the check.\n{ok}", True),
                              (f"Commit {more} adds the check\n{ok}", True),
                              (f"COMMIT: team (on top of {tests}).\n{na_line}DEVIATION: {more} came later.\n", True),
                              (loose[-1], False), (f"COMMIT: team {more}.\n{ok}", True),
                              (f"COMMIT: {tests} the page, {more} the tests\n{ok}", True),  # card 914: B2
                              (f"COMMIT: team {more} (on top of {tests}).\n{okm}\nDEVIATION: built on {tests}.\n", False)):
            got = [x for x in red_line_problems(r, n, body) if "no proof for the" in x]
            assert bool(got) == refused, (body, got)
        subprocess.run(git + ["update-ref", "-d", "refs/remotes/origin/main"], check=True)
        (t / "result-P1.md").write_text(f"COMMIT: team {tests}.\nFIX: {sha2}.\n", encoding="utf-8")  # wired into the commit check
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        assert any("no proof for the" in x for x in found(r))
        for line in ("s.assertEqual(1, 2)", "assert_eq!(a, b);", "func TestX(t *testing.T) {", "  it.each([1])(", "assert.strictEqual(1, 2)",
                     "  expect(x)", "def test_a():", "    assert x"):
            assert ADDED_TEST.search("+" + line), line
        assert not ADDED_TEST.search("+reassertion = 1\n+++ b/test_x.py"), "plain words and file headers"
        # P152: every result has a RED WITHOUT FIX line, fix or not; an empty file is not judged here.
        for body, refused in (("COMMIT: team x.\n", True), ("COMMIT: team x.\nRED WITHOUT FIX: not applicable: rule text only\n", False),
                              ("COMMIT: team x.\nRED WITHOUT FIX: nothing\n", False), ("", False)):
            got = [x for x in red_line_problems(r, n, body) if "no RED WITHOUT FIX line" in x]
            assert bool(got) == refused, (body, got)
        (t / "result-P1.md").write_text(before, encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        # L0001 (owner, 2026-12-03): an audit brief's result files are tracked, with GATEWAY, MODEL and a quoted red run.
        keep = (t / "result-P1.md").read_text(encoding="utf-8")
        (t / "brief-audit-P1.md").write_text("Audit P1; also result-P9.md.\n", encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        got = [x for x in found(r) if "audit brief" in x]
        for want in ("result-P9.md, which is untracked or missing", "result-P1.md has no GATEWAY line"):
            assert any(want in x for x in got), (want, got)
        assert not any("shortens" in x for x in got), got
        # P84 (owner, 2026-12-03): shortened result file names in an audit brief warn
        (t / "brief-audit-P1.md").write_text("Audit result-P1/2/3 and result-P1.md, -2, -3. Also result-P9.md; result-P80 LIMITS.\n",
                                             encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        got = [x for x in found(r) if "shortens" in x]
        assert len(got) == 2 and {x.split("(")[1].split(")")[0] for x in got} == {"result-P1/2/3", "result-P1.md, -2, -3"}, got
        (t / "brief-audit-P1.md").write_text("Audit P1; also result-P9.md.\n", encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        (t / "result-P1.md").write_text(keep.replace("RED WITHOUT FIX: (scratchpad copy)\n", "") + f'MODEL: x\nGATEWAY: none: failed twice\nRED WITHOUT FIX: "assert 1 == 2" failed on {sha}\n',
                                        encoding="utf-8")
        (t / "result-P9.md").write_text("MODEL: x\nGATEWAY: y\nRED WITHOUT FIX: not applicable: rule text only\n", encoding="utf-8")
        assert any("result-P9.md, which is untracked" in x for x in found(r)), "untracked result refused"
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        got = [x for x in found(r) if "audit brief" in x]
        assert not got, got
        # L0007 (owner, 2026-12-03): a design brief, proposal or plan a result names is tracked.
        (t / "result-P9.md").write_text("MODEL: x\nGATEWAY: y\nRED WITHOUT FIX: not applicable: rule text only\n"
                                        "From design/x-brief.md, ./design/x-proposal.md and plan-x.md; see `*-brief.md`"
                                        " and other-plan.md (kept elsewhere).\n", encoding="utf-8")
        (r / "design").mkdir()
        for f in (r / "design" / "x-brief.md", r / "design" / "x-proposal.md", t / "plan-x.md"):
            f.write_text("x\n", encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        subprocess.run(git + ["rm", "-q", "--cached", str(t / "plan-x.md")], check=True)
        got = [x for x in found(r) if "git does not track" in x]
        for want in ("names design/x-brief.md", "names design/x-proposal.md", "plan-x.md, a design brief"):
            assert any(want in x for x in got), (want, got)
        assert len(got) == 3, got
        subprocess.run(git + ["add", "-A", "-f", ".handoff", "design"], check=True)
        assert not [x for x in found(r) if "audit brief" in x], "tracked design files pass"
        subprocess.run(git + ["rm", "-r", "-q", "--cached", "design"], check=True)
        (r / "design" / "x-brief.md").unlink()
        (r / "design" / "x-proposal.md").unlink()
        (r / "design").rmdir()
        (t / "plan-x.md").unlink()
        (t / "brief-audit-P1.md").unlink()
        # How the RED lines are read and detected (audit-169 W1, audit-170 W1; QA's B1 to B5).
        res, qa = (f"{t.relative_to(r).as_posix()}/{k}-P9.md" for k in ("result", "qa"))

        def red(text, what):
            (t / "result-P9.md").write_text(text + "\n", encoding="utf-8")
            subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
            return any(what in x for x in red_problems(r, [res]))

        for text, refused in (("RED WITHOUT FIX: at abc1234, three tests failed\nand a probe gave 7 unexpected.", True),
                              ('RED WITHOUT FIX: three tests failed.\nFILES: "x/a.py"', True),
                              ('RED WITHOUT FIX: the test "keeps the\nroom hidden" fails.', False),
                              ("RED WITHOUT FIX: with the guard out,\n`assert 1 == 2` fails.", False),
                              ('RED WITHOUT FIX: it fails with\nAssertionError: "wanted" missing', False),
                              ('RED WITHOUT FIX: "assert 1" fails.\nRED WITHOUT FIX (B1): two tests failed.', True),
                              ("- RED WITHOUT FIX: two tests failed.", True),
                              ('RED WITHOUT FIX: two tests failed.\nNotes: see "the plan".', True),
                              ('RED WITHOUT FIX: 3 fail.\n- a.test.ts "keeps it hidden":\n  `expected 404`', False),
                              ('RED WITHOUT FIX: two tests failed.\n- NOTES: see "the plan".', True),
                              ('RED WITHOUT FIX: yes, re-run.\n- Commit: abc\n- "assert 1 == 2" failed', False),
                              ('- RED WITHOUT FIX: two tests failed.\n- a "quoted" sibling', True),
                              ("RED WITHOUT FIX: not run; the function is new.", False),
                              ('RED WITHOUT FIX: see the run:\n- "assert 1 == 2" failed', False),
                              ("RED WITHOUT FIX: none of the three tests passed.", True),
                              ("RED WITHOUT FIX: not run here, but two tests failed.", True),
                              ("RED WITHOUT FIX: not applicable: rule text only", False),
                              ("RED WITHOUT FIX: 1234abc, 5678def, and 9abc012: not applicable: text", False),
                              ("RED WITHOUT FIX: 1234abc not applicable: text", False),
                              ("- RED WITHOUT FIX: not run (new file).", False),
                              ("  - RED WITHOUT FIX: two tests failed.", True),
                              ("1. RED WITHOUT FIX: two tests failed.", True),
                              ("**RED WITHOUT FIX:** two tests failed.", True),
                              ('  - RED WITHOUT FIX: two tests failed.\n  - a "quoted" sibling', True),
                              ("- RED WITHOUT FIX lines in this piece: two", False)):
            assert red(text, "quotes no failing test") == refused, text
        for text, refused in ((f'RED WITHOUT FIX: "a test name" fails on {sha2}', False),
                              ('RED WITHOUT FIX: "a test name" fails', True),
                              (f'RED WITHOUT FIX: "a test name"\nfails on {sha2}', False),
                              ("RED WITHOUT FIX: not run (new file)", False),
                              (f'RED WITHOUT FIX (on {sha2}): "a test name" fails.', False)):
            assert red(text, "names no commit") == refused, text
        (t / "result-P9.md").write_text("RED WITHOUT FIX: two tests failed\n", encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        subprocess.run(git + ["commit", "-q", "-m", "code"], check=True)
        (t / "qa-P9.md").write_text("PASS\n", encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        assert red_problems(r, [qa]), "a staged QA record checks its result"
        assert any("quotes no failing test" in x and res in x for x in found(r)), "wired into the check"
        subprocess.run(git + ["rm", "-q", "-f", str(t / "qa-P9.md")], check=True)
        (t / "result-P9.md").unlink()
        # audit-166 W1: uncommitted legal notes or browser-pass lines that name a commit stop the records commit
        notes = r / ".handoff" / "legal" / "notes.md"
        notes.parent.mkdir(exist_ok=True)
        notes.write_text(f"approved, built in {sha2}\n", encoding="utf-8")
        assert left_out_problems(r), "untracked notes naming a commit"
        subprocess.run(git + ["add", "-f", ".handoff/legal/notes.md"], check=True)
        assert not left_out_problems(r), "staged with the commit"
        notes.write_text(f"approved, built in {sha2}\nasked on 20261208\n", encoding="utf-8")
        assert not left_out_problems(r), "an added line naming no commit"
        (t / "browser-pass.md").write_text(f"seen at {sha2}\n", encoding="utf-8")
        assert any("browser-pass.md has uncommitted lines" in x for x in found(r)), "wired into the check"
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        (t / "result-P1.md").write_text(keep, encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        assert owner_quotes('"1 = yes" to W1; "1 = keep the skip" to T1') == ["1 = keep the skip"], "a short quote first: the gap is not a quote"


# ---- conversations: per-session, per-day chat files plus a hand-kept SUMMARY.md ----

CHAT_CUT = 3000  # shortcut: long replies are cut at 3000 chars; the transcript holds the rest
SUMMARY_TEMPLATE = """# Conversation summary (read this first, open a sub file only when the task needs it)

Last updated <date>. One entry per task. Paths are relative to `.handoff/`.
- **Chat** = what the owner typed and each reply, in `conversations/<session>-<date>.md`.
- **Records** = the task's turn folder (`record-<piece>.md`; older folders: `result-*.md`, `qa-*.md`, `audit.md`).
- Search instead of reading whole files: Grep `conversations/` for a word, or `team.py records find <words>`.

## Where things stand
- (what is live, what is committed but not shipped, what waits on the owner)

## Tasks, oldest first
| # | When | Asked for | Outcome | Chat | Records |
|---|------|-----------|---------|------|---------|

## Keeping this current
At each task's close: run `team.py conversations build`, add one row above and update "Where things
stand". Keep this file under about 60 lines.
"""


def transcripts_dir(proj: Path) -> Path:
    # Claude Code names a project's transcript folder after its path, every non-alphanumeric as "-"
    return claude_home() / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(proj.resolve()))


def chat_text(content):
    if isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return None  # a tool result, not a message
        content = "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return content or ""


def owner_said(raw: str) -> str:
    cmd = re.search(r"<command-name>(.*?)</command-name>", raw, re.S)
    if cmd:
        args = re.search(r"<command-args>(.*?)</command-args>", raw, re.S)
        return (cmd.group(1) + " " + (args.group(1) if args else "")).strip()
    raw = re.sub(r"<(system-reminder|pasted_content[^>]*)>.*?</\1>", "", raw, flags=re.S).strip()
    return "" if raw.startswith(("<", "[Request interrupted")) else raw


def chat_clean(s: str) -> str:
    s = EMAIL.sub("[REDACTED]", SHAPES.sub("[REDACTED]", s.strip()))
    return s if len(s) <= CHAT_CUT else s[:CHAT_CUT] + "\n[cut: the rest is in the transcript]"


def conversations_build(proj: Path, src: Path):
    """Write .handoff/conversations/<session>-<YYYYMMDD>.md; return (files, owner messages) or None."""
    if not src.is_dir():
        return None
    out = proj / ".handoff" / "conversations"
    out.mkdir(parents=True, exist_ok=True)
    turns = sorted(p.name for p in (proj / ".handoff").iterdir() if p.is_dir() and re.match(r"\d{8}-\d{4}", p.name))
    files, owner_count = {}, 0
    for path in sorted(src.glob("*.jsonl")):
        title, entries, reply = "session", [], None
        for line in path.open(encoding="utf-8", errors="replace"):
            try:
                d = json.loads(line)
                if d.get("type") == "custom-title":
                    title = d.get("customTitle") or title
                if d.get("isSidechain") or d.get("type") not in ("user", "assistant"):
                    continue
                when = datetime.datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).astimezone()
                content = d["message"].get("content")
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            if d["type"] == "assistant":
                for b in content if isinstance(content, list) else []:
                    if isinstance(b, dict) and b.get("type") == "text" and b.get("text", "").strip():
                        reply = (when, "Reply", b["text"])  # keep only the turn's last text
                continue
            raw = chat_text(content)
            if raw is None:
                continue
            if reply:  # a new message closes the previous turn
                entries.append(reply)
                reply = None
            human = (d.get("origin") or {}).get("kind") == "human" and not d.get("isMeta")
            said = owner_said(raw) if human else ""
            if said:
                entries.append((when, "OWNER", said))
        if reply:
            entries.append(reply)
        if not any(who == "OWNER" for _, who, _ in entries):
            continue  # a session the owner never typed in
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "session"
        for when, who, said in entries:
            key = f"{slug}-{when:%Y%m%d}.md"
            files.setdefault(key, [f"# {title}, {when:%Y-%m-%d}\nTranscript: {path}\n"]).append(
                f"\n## {when:%H:%M} {who}\n{chat_clean(said)}\n")
            owner_count += who == "OWNER"
    for name, parts in files.items():
        started = [t for t in turns if t.startswith(name[-11:-3])]
        if started:
            parts.insert(1, "Turn folders started this day: " + ", ".join(started) + "\n")
        (out / name).write_text("".join(parts), encoding="utf-8")
    summary = out / "SUMMARY.md"
    if not summary.exists():
        summary.write_text(SUMMARY_TEMPLATE.replace("<date>", datetime.date.today().isoformat()), encoding="utf-8")
    return len(files), owner_count


def conv_build(_a) -> None:
    proj = root()
    src = transcripts_dir(proj)
    got = conversations_build(proj, src)
    if got is None:
        print(f"no transcript folder for this project ({src.as_posix()}); nothing written")
        return
    print(f"{got[0]} files, {got[1]} owner messages -> .handoff/conversations/")


def conv_selftest(_a) -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        proj, src = t / "proj", t / "transcripts"
        (proj / ".handoff" / "20260301-0900-demo").mkdir(parents=True)
        src.mkdir()
        assert conversations_build(proj, t / "missing") is None and not (proj / ".handoff" / "conversations").exists()
        ts = "2026-03-01T10:00:00Z"

        def u(content, human=True, **kw):
            return dict({"type": "user", "timestamp": ts, "origin": {"kind": "human"} if human else {},
                         "message": {"content": content}}, **kw)

        def a(text):
            return {"type": "assistant", "timestamp": ts, "message": {"content": [{"type": "text", "text": text}]}}

        rows = [{"type": "custom-title", "customTitle": "Demo Chat"},
                u("please ask-all-users and fix the widget <system-reminder>hidden rule</system-reminder>"),
                a("first draft reply"),
                u([{"type": "tool_result", "content": "tool output here"}], human=False),
                a("final reply one"),
                u("<command-name>/demo-cmd</command-name><command-args>now</command-args>"),
                a("x" * 4000),
                u("my password=hunter2secret and ghp_abcdefghijklmnopqrstuvwxyz"),
                a("noted"),
                dict(a("sidechain text"), isSidechain=True)]
        (src / "s1.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows) + "not json\n", encoding="utf-8")
        (src / "s2.jsonl").write_text(json.dumps(a("no owner here")) + "\n", encoding="utf-8")
        assert conversations_build(proj, src) == (1, 3)
        out = proj / ".handoff" / "conversations"
        day = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone()
        body = (out / f"demo-chat-{day:%Y%m%d}.md").read_text(encoding="utf-8")
        assert "ask-all-users" in body and "hidden rule" not in body, "owner kept, reminder dropped"
        assert "tool output" not in body and "first draft" not in body and "final reply one" in body
        assert "/demo-cmd now" in body and "sidechain" not in body
        assert "hunter2" not in body and "abcdefghijklmnop" not in body and "[REDACTED]" in body
        assert "[cut: the rest is in the transcript]" in body and "x" * 3001 not in body
        if day.strftime("%Y%m%d") == "20260301":
            assert "Turn folders started this day: 20260301-0900-demo" in body
        assert "| # | When | Asked for | Outcome | Chat | Records |" in (out / "SUMMARY.md").read_text(encoding="utf-8")
        (out / "SUMMARY.md").write_text("hand-kept\n", encoding="utf-8")
        conversations_build(proj, src)
        assert (out / "SUMMARY.md").read_text(encoding="utf-8") == "hand-kept\n", "SUMMARY.md changed"
    print("conversations selftest ok")


# --- git: the repeated git steps as one command each (owner, 2026-11-23: scripts save tokens) ---
FIXTURE = "<redacted-fixture>"
PICTURES = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a")


# What the secret and private-word checks parse comes from this git: color.ui or color.diff = always would put a color code before each
# "+", and the check would see no added line (card 871). -c wins over any git config; color.diff wins over color.ui.
PLAIN_GIT = ("git", "-c", "color.diff=false")


def run_git(repo, *args, check=True, stdin=None) -> str:
    out = subprocess.run([*PLAIN_GIT, "-C", str(repo), *args], input=stdin, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and out.returncode:
        raise SystemExit(f"git {' '.join(a for a in args if not a.startswith('user.'))[:60]} failed: {(out.stderr or out.stdout).strip()[:200]}")
    return out.stdout


def is_picture(raw: bytes) -> bool:
    return raw.startswith(PICTURES) or (raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")


def redact_fixtures(path: Path, values=(), repo=None) -> int:
    """Replace secret shapes in one record file with a placeholder; returns the count (values never printed).
    A full id that git proves to be a commit of `repo` or its team clone stays, as in commit_problems. On a line with a shape, any
    of `values` (the settings values) and any key format on it are replaced too."""
    count = 0
    raw = path.read_bytes()
    if is_picture(raw):
        return 0  # a screenshot: a rewrite would break it. By header, never by a stray NUL, so text is still redacted
    text = raw.decode("utf-8", errors="surrogateescape")
    def clean(line):
        nonlocal count
        seen = hide_commits(line, repo)
        if not SHAPES.search(seen):
            return line
        # Spans taken from the whole line, then joined: a shape can end inside a settings value (one with a space),
        # and a value can hold the word that made the line a shape.
        spans = [m.span() for rx in (SHAPES, KEY_FORMAT) for m in rx.finditer(seen)]
        spans += [m.span() for v in values for m in re.finditer(re.escape(v), line)]
        out, at = "", 0
        for a, b in sorted(spans):
            if a >= at:
                count += 1
                out += line[at:a] + FIXTURE
            at = max(at, b)
        return out + line[at:]

    new = "".join(clean(l) for l in text.splitlines(True))
    if count:
        path.write_bytes(new.encode("utf-8", errors="surrogateescape"))  # line endings stay as they were
    return count


PIECE_ID = re.compile(r"(?<![-\w])P\d+\b")  # "audit-P67" names an audit, not a piece


def piece_problems(r: Path, message: str) -> list:
    """Owner, 2026-12-01 (P70): a records commit carries only its own piece's lines, or its title names every
    piece whose answers.md or memory lines it carries; else a warning (PS22)."""
    diff = run_git(r, "diff", "--cached", "-U0", "--", ":(glob).handoff/*/answers.md",
                   ".handoff/memory/agent-memory.jsonl", check=False)
    named = set(PIECE_ID.findall(message))
    said = []  # P197: the lines this commit adds under ## Owner words
    for n in run_git(r, "diff", "--cached", "--name-only", "--", ":(glob).handoff/*/record-*.md", check=False).splitlines():
        old = set(sections(run_git(r, "show", f"HEAD:{n}", check=False))["Owner words"].splitlines())
        said += [x for x in sections(run_git(r, "show", f":{n}", check=False))["Owner words"].splitlines() if x not in old]
    return [f"records commit carries {p} lines (owner words or agent-memory.jsonl) but its title does not name {p}: "
            f"stage only this piece's lines, or name every piece it carries"
            for p in sorted(set(PIECE_ID.findall("\n".join([added_lines(diff), *said]))) - named, key=lambda x: int(x[1:]))]


def pieces_selftest() -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        r = Path(tmp)
        git = ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(git + ["init", "-q"], check=True)
        (r / ".handoff" / "t1").mkdir(parents=True)
        (r / ".handoff" / "memory").mkdir()
        (r / ".handoff" / "t1" / "answers.md").write_text("- (x, P7, audit-P5 W1): \"1 = yes\"\n", encoding="utf-8")
        (r / ".handoff" / "memory" / "agent-memory.jsonl").write_text('{"text": "P8 (qa-P6 U1)"}\n', encoding="utf-8")
        (r / ".handoff" / "t1" / "result-P7.md").write_text("P9 is only in a result\n", encoding="utf-8")
        subprocess.run(git + ["add", "-A"], check=True)
        got = piece_problems(r, "Team records: P7")
        assert len(got) == 1 and "carries P8 lines" in got[0], got
        assert piece_problems(r, "Team records: P7 and P8") == [], "every piece named"
        assert piece_problems(r, "Team records: P70 P80") != [], "P7 is not P70"


def records_only_selftest() -> None:
    """Card 886, through the real command: a records save commits only the files it was given."""
    import contextlib
    import io
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        r = Path(tmp)
        git = ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@t"]
        g = lambda *a: subprocess.run(git + list(a), check=True, capture_output=True, text=True).stdout
        g("init", "-q")
        t = r / ".handoff" / "t1"
        t.mkdir(parents=True)

        def put(name: str, text: str) -> None:
            (t / name).write_text(text, encoding="utf-8")

        def save(*names: str) -> tuple:
            head = g("rev-parse", "HEAD")
            p = subprocess.run([sys.executable, __file__, "git", "records-commit", *(f".handoff/t1/{n}" for n in names),
                                "-m", "Team records"], cwd=r, capture_output=True, text=True)
            return p.returncode, g("rev-parse", "HEAD") != head, p.stdout + p.stderr

        inside = lambda *a: sorted(n.rsplit("/", 1)[-1] for n in g(*a, "--name-only", "--no-renames", "--format=").split())
        saved, staged = lambda: inside("show", "HEAD"), lambda: inside("diff", "--cached")
        for name in ("old.md", "moved.md", "theirs.md"):
            put(name, name + "\n")
        g("add", "-f", ".handoff")
        g("commit", "-qm", "start")

        # another session's staged files stay staged and uncommitted
        put("theirs.md", "half done\n")
        put("new.md", "theirs\n")
        g("add", "-f", ".handoff/t1/theirs.md", ".handoff/t1/new.md")
        put("mine.md", "mine\n")
        g("add", "-f", ".handoff/t1/mine.md")
        code, made, out = save("mine.md")
        assert (code, made, saved()) == (0, True, ["mine.md"]), (code, saved(), out)
        assert staged() == ["new.md", "theirs.md"], (staged(), out)

        # a name is never read as a pattern: a[1].md does not take another session's a1.md
        put("a[1].md", "mine\n")
        put("a1.md", "theirs\n")
        g("add", "-f", ".handoff/t1/a1.md")
        code, made, out = save("a[1].md")
        assert (code, made, saved()) == (0, True, ["a[1].md"]) and "a1.md" in staged(), (code, saved(), staged(), out)
        g("reset", "-q", "--", ".handoff/t1/a1.md")

        # a named deletion, and both names of a rename, are saved
        g("rm", "-q", ".handoff/t1/old.md")
        g("mv", ".handoff/t1/moved.md", ".handoff/t1/there.md")
        code, made, out = save("old.md", "moved.md", "there.md")
        assert (code, made) == (0, True) and saved() == ["moved.md", "old.md", "there.md"], (code, saved(), out)
        assert staged() == ["new.md", "theirs.md"], (staged(), out)

        code, made, out = save("mine.md")
        assert (code, made, staged()) == (1, False, ["new.md", "theirs.md"]) and "no changes" in out, (code, made, out)

        # another session's secret shape stops the save and its file is not rewritten; one's own is redacted
        shape = "tok" + "en = " + "abc123" * 4  # built here: the commit guard refuses it spelled out
        put("new.md", shape + "\n")
        g("add", "-f", ".handoff/t1/new.md")
        put("mine.md", "a note\n")
        code, made, out = save("mine.md")
        assert (code, made) == (5, False) and shape in (t / "new.md").read_text(encoding="utf-8"), (code, made, out)
        g("reset", "-q", "--", ".handoff/t1/new.md")
        put("mine.md", shape + "\n")
        code, made, out = save("mine.md")
        assert (code, made, saved(), staged()) == (0, True, ["mine.md"], ["theirs.md"]), (code, saved(), staged(), out)
        assert shape not in g("show", "HEAD:.handoff/t1/mine.md"), out

        # what is committed is what was checked: a later edit is left out, a later `git add` stops the save
        real = commit_problems
        was = os.getcwd()
        os.chdir(tmp)
        try:
            for stage, want in ((False, "checked\n"), (True, "before the second round\n")):
                def meddle(root_: Path, stage=stage) -> list:
                    found_ = real(root_)
                    put("mine.md", "edited after the check\n")
                    if stage:
                        g("add", "-f", ".handoff/t1/mine.md")
                    return found_

                put("mine.md", "checked\n")
                globals()["commit_problems"] = meddle
                head, said = g("rev-parse", "HEAD"), ""
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        git_records_commit(argparse.Namespace(files=[".handoff/t1/mine.md"], message="Team records", trailer=""))
                except SystemExit as e:
                    said = str(e)
                assert (g("rev-parse", "HEAD") != head) is not stage and ("staged again" in said) is stage, (stage, said)
                assert g("show", "HEAD:.handoff/t1/mine.md") == want and not (r / ".git" / "index.lock").exists(), said
                globals()["commit_problems"] = real
                if not stage:
                    put("mine.md", "before the second round\n")
                    g("add", "-f", ".handoff/t1/mine.md")
                    g("commit", "-qm", "reset", "-o", ".handoff/t1/mine.md")
        finally:
            globals()["commit_problems"] = real
            os.chdir(was)
        assert staged() == ["mine.md", "theirs.md"], staged()
        g("reset", "-q", "--", ".handoff/t1/mine.md")

        # a partial commit would end a merge: stop before anything is staged
        (r / ".git" / "MERGE_HEAD").write_text(g("rev-parse", "HEAD"), encoding="utf-8")
        put("mine.md", "in a merge\n")
        code, made, out = save("mine.md")
        assert (code, made, staged()) == (1, False, ["theirs.md"]) and "merge" in out, (code, made, staged(), out)


def stop_mid_merge(r: Path) -> None:
    """A records save during a merge, cherry-pick or revert would end it with only part of its files."""
    for head in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD"):
        if run_git(r, "rev-parse", "-q", "--verify", head, check=False).strip():
            raise SystemExit(f"STOP: {head[:-5].lower().replace('_', '-')} in progress; nothing committed: finish it first")


def staged_entries(r: Path, names: list) -> str:
    """The staged mode and blob of each changed file among `names`, as `update-index -z --index-info` reads them."""
    raw = run_git(r, "diff-index", "--cached", "--no-renames", "-z", "HEAD").split("\0")
    wanted = set(names)
    return "".join(f"{meta.split()[1]} {meta.split()[3]}\t{name}\0" for meta, name in zip(raw[::2], raw[1::2]) if name in wanted)


def commit_entries(r: Path, names: list, checked: str, *commit) -> None:
    """Commit HEAD plus the checked staged content of `names`, from a private index: whatever else is staged stays
    staged, and an edit made to a file after the check is not taken. The real index is locked meanwhile, so no other
    session can stage or commit under it (card 886)."""
    import tempfile
    lock = r / (run_git(r, "rev-parse", "--git-path", "index").strip() + ".lock")
    try:
        lock.open("x").close()
    except FileExistsError:
        raise SystemExit("STOP: another git command holds the index lock; nothing committed: run again")
    old = os.environ.get("GIT_INDEX_FILE")
    try:
        stop_mid_merge(r)
        if staged_entries(r, names) != checked:
            raise SystemExit("STOP: a named file was staged again while it was checked; nothing committed: run again")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["GIT_INDEX_FILE"] = str(Path(tmp) / "index")
            run_git(r, "read-tree", "HEAD")
            run_git(r, "update-index", "-z", "--index-info", stdin=checked)
            run_git(r, *commit)
    finally:
        if old is None:
            os.environ.pop("GIT_INDEX_FILE", None)
        else:
            os.environ["GIT_INDEX_FILE"] = old
        lock.unlink()


def git_records_commit(a) -> None:
    r = root()
    files = [f for f in a.files if f]
    if not files:
        raise SystemExit("no files given")
    stop_mid_merge(r)  # before anything is staged
    staged = lambda *f: set(filter(None, run_git(r, "--literal-pathspecs", "diff", "--cached", "--name-only", "--no-renames", "-z", "--", *f).split("\0")))
    before = staged(*files)
    had = staged_entries(r, before)
    # a file already removed with `git rm` or `git mv` has nothing left to add, and add refuses its name
    add = [f for f in files if (r / f).exists() or f not in before]
    if add:
        run_git(r, "--literal-pathspecs", "add", "--", *add)  # a name is a name, never a pattern
    mine = sorted(staged(*files))
    if not mine:
        raise SystemExit("STOP: the named files have no changes; commit nothing")
    checked = staged_entries(r, mine)
    probs = commit_problems(r)  # reads everything staged, so another session's file can still stop the save
    if any(p.startswith("secret shape in ") for p in probs):  # no other stop rewrites a record (PS76)
        # Records quote test values; a placeholder keeps the record and keeps any real value out of git.
        for n in mine:  # only the named files: another session's is never rewritten
            f = r / n
            if n.startswith(".handoff/") and f.is_file():
                c = redact_fixtures(f, settings_values(str(r)), r)
                if c:
                    print(f"redacted {c} secret shape(s) in {n}")
                    run_git(r, "--literal-pathspecs", "add", "--", n)
        checked = staged_entries(r, mine)
        probs = commit_problems(r)  # again only when the first run found a secret shape (P191, PS76)
    WARNINGS.extend(f"warning: {x}" for x in piece_problems(r, a.message))
    said = sorted(WARNINGS + probs, key=lambda x: x.endswith("(card 985)"))  # the part lines last: a reader may see only the end
    if probs:
        # left staged, the files would stop every other save too (PS76); before the print, as a reader that stops early ends it (card 985)
        new = sorted(set(mine) - before)  # never what was staged before this command
        for i in range(0, len(new), 100):  # a command line has a length limit
            run_git(r, "--literal-pathspecs", "reset", "-q", "--", *new[i:i + 100])
        run_git(r, "update-index", "-z", "--index-info", stdin=had)  # that goes back as it was (card 985)
        for x in said:  # P203
            print(x)
        print(stop_line(probs), flush=True)
        sys.exit(5)
    try:
        name = run_git(r, "log", "-1", "--format=%an").strip()
        mail = run_git(r, "log", "-1", "--format=%ae").strip()
        msg = a.message + ("\n\n" + a.trailer if a.trailer else "")
        if not checked:  # a redaction may have left the named files as they were
            raise SystemExit("STOP: the named files have no changes; commit nothing")
        commit_entries(r, mine, checked, "-c", f"user.name={name}", "-c", f"user.email={mail}", "commit", "-q", "-m", msg)
        void_receipts(r)
    finally:  # after the commit, as a reader that stops early ends the print (card 985)
        for x in said:  # P203
            print(x)
    print("committed " + run_git(r, "rev-parse", "--short", "HEAD").strip() + " (local, not pushed)")


def word_hits(text: str, words_file) -> int:
    words = [w.strip().lower() for w in Path(words_file).read_text(encoding="utf-8").splitlines() if w.strip()] if words_file else []
    low = text.lower()
    return sum(low.count(w) for w in words)


def added_lines(diff: str) -> str:
    return "\n".join(l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++"))


# PS57: the push stops unless QA and audit passed the exact commit (owner, 2026-12-24, PS57); what is read as a verdict,
# which commits are skipped and the STOP wording are the builder's (PS57).
COMMIT_ID = re.compile(r"\b(?!20\d{6}\b)[0-9a-f]{7,40}\b")  # an 8-digit date is no commit id (PS61)
RANGE_BASE = re.compile(r"\b[0-9a-f]{7,40}\.\.\.?(?=[0-9a-f]{7})")  # "base..tip" judges the tip
HEADING = re.compile(r"(#{1,6})[ \t]+(.*)")
VERDICT = re.compile(r"[ \t*#>-]*(?:(QA|VERDICT|AUDIT[ \t:*]*VERDICT)\b[ \t:*]*|(RE-TEST)\b([^:\n]*):[ \t*]*)?(PASS|FAIL)\b")
# a FAIL with words before it on its line, as in Round 2: VERDICT: FAIL, or after the verdict the line is read as, as in
# QA: PASS <id>, then QA: FAIL; one in double quotes or backticks (QUOTED) is no verdict, single quotes exempt nothing (PS57)
PREFIXED_FAIL = re.compile(r"(?<![\w-])(?:(QA|VERDICT)[ \t*]*|RE-TEST\b[^:\n]*):[ \t*]*FAIL\b")


def fail_ids(rest: str) -> list:
    """The ids that open the text after a FAIL, all of them: a list with only spaces, / or & between its ids is read as
    one with commas, as lead_ids would drop every id after the first and lift its veto. [] when anything else opens it."""
    rest = re.sub(r"[*`]", "", rest).lstrip(" \t:")
    if not COMMIT_ID.match(rest):  # an id in opening brackets too, which lead_ids would drop
        return []
    return lead_ids(":" + re.sub(rf"(?:[\s,;+/&]|\band\b)+(?={COMMIT_ID.pattern})", ", ", rest))


def record_verdicts(text: str, name: str):
    """(qa|audit, PASS|FAIL, ids) of each verdict line of a record, in file order (PS57). A PASS counts for the first id
    of its line's first sentence, else for the one id of its heading; a bare PASS, first under a QA heading, for that one
    id only. A FAIL counts for the ids it opens with (fail_ids), every id of its line when it opens with none, and the ids
    of its heading; ids None, a FAIL that names none or has words before it, fails any. A FAIL with words before it is
    given once more with its ids, if any, and a RE-TEST FAIL with every id of its line and heading."""
    ids_in = lambda t: COMMIT_ID.findall(RANGE_BASE.sub(" ", t))
    kind = "qa" if name.startswith("qa-") else "audit" if name.startswith("audit") else None
    fixed, top, under, first, run = kind is not None, [], [], False, None
    for line in text.splitlines():
        head = HEADING.match(line)
        if head:
            ids = ids_in(head[2])
            if len(head[1]) <= 2:
                top = under = ids
                word = re.match(r"\W*(QA|Audit|Owner words|Brief|Result)\b", head[2], re.I)
                if word and not fixed:
                    kind = {"qa": "qa", "audit": "audit"}.get(word[1].lower())
            else:
                under = ids or top
            first, run = True, None
        if not line.strip():
            continue
        m = VERDICT.match(line)
        opening = first
        first = bool(head)  # a heading line leaves the next one the opening line
        word, retest, named, verdict = m.groups() if m else (None,) * 4
        read = bool(m and (word or retest or opening)) and kind == ("audit" if word and word != "QA" else "qa")
        at = m.end() if read else 0
        late = [fail_ids(line[at + f.end():]) if f[1] else []  # a RE-TEST names its id before the FAIL: the whole line
                for f in PREFIXED_FAIL.finditer(QUOTED.sub(lambda q: " " * len(q[0]), line[at:]))
                if kind == ("audit" if f[1] == "VERDICT" else "qa")]
        # a passing re-test line inside a failed run is no pass
        if read and not (retest and run == "FAIL" and verdict == "PASS"):
            one = under if len(set(under)) == 1 else []
            if retest:
                ids = ids_in(named)
            else:
                run, rest = verdict, line[m.end():]
                if verdict == "FAIL":
                    ids = (fail_ids(rest) or ids_in(rest)) + under
                elif word:
                    ids = ids_in(re.split(r"\.(?:\s|$)|;", rest)[0])[:1] or one
                else:
                    ids = one
            yield kind, verdict, ids or (None if verdict == "FAIL" else [])
        if late:
            run = "FAIL"
            yield kind, "FAIL", None  # it cancels every earlier PASS of this kind in the record, this line's too
        if late or read and retest and verdict == "FAIL":
            ids = (sum(late, []) if all(late) and not (read and retest and verdict == "FAIL") else ids_in(line)) + under
            if ids:
                yield kind, "FAIL", ids  # the commit it names, which review_gate stops for


def records_only(repo: Path, sha: str, team: bool) -> bool:
    """A commit that changes only .handoff/ or design/ (in the team repo, plugin.json too) is no code (PS57)."""
    names = run_git(repo, "diff", "--name-only", "--no-renames", sha + "^1", sha).splitlines()
    return bool(names) and all(n.startswith((".handoff/", "design/"))
                               or team and n.endswith(".claude-plugin/plugin.json") for n in names)


def judged_commits(repo: Path, base: str, sha: str, team: bool) -> list:
    """`sha` and the parents down to the commit QA and audit judge, past trailing commits that are no code
    (records_only); [] when nothing that is not yet on `base` is code."""
    out = []
    while subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", sha, base]).returncode:
        out.append(sha)
        if not records_only(repo, sha, team):
            return out
        sha = run_git(repo, "rev-parse", sha + "^1").strip()
    return []


def repo_top(repo: Path):
    """(the checkout's top folder, whether it is the team repo)."""
    top = Path(run_git(repo, "rev-parse", "--show-toplevel").strip())
    return top, (top / ".claude-plugin" / "marketplace.json").is_file()


def record_files(folder: Path):
    return (f for pattern in ("record-*.md", "qa-*.md", "audit*.md") for f in folder.glob(".handoff/*/" + pattern)
            if f.parent.name != "conversations")  # a saved chat is no record (card 990)


def review_gate(repo: Path, base: str, sha: str, project, anyway) -> None:
    """STOP unless the project's records show a QA PASS and an audit VERDICT: PASS naming the commit, and none shows a
    FAIL naming it with no later PASS of that kind in the same record (PS57). The records are read from the pushed repo's
    checkout, and for the team repo from `project`."""
    if anyway is not None:
        if not anyway.strip():
            raise SystemExit("STOP: --ship-anyway needs the owner's words; nothing pushed")
        print(f'ship anyway, the owner\'s words: "{anyway}" (QA and audit records not checked)')
        return
    top, team = repo_top(repo)
    commits = judged_commits(repo, base, sha, team)
    if not commits:
        return
    if team and not project:
        raise SystemExit("STOP: a team repo push reads QA and audit from the project's records: add --project <folder>, "
                         "or --records <folder> to leave the plugin alone (push-team); nothing pushed")
    folder = Path(project) if team else top
    passed, failed = set(), {}
    for f in record_files(folder):
        last, named = {}, set()  # named: the kinds with a FAIL naming the commit and no later PASS for it
        for kind, verdict, ids in record_verdicts(f.read_text(encoding="utf-8", errors="replace"), f.name):
            hit = any(c.startswith(i) for i in ids or () for c in commits)
            if hit:
                (named.add if verdict == "FAIL" else named.discard)(kind)
            if ids is None or hit:
                last[kind] = verdict
        for kind in named:
            failed.setdefault(kind, []).append(f.relative_to(folder).as_posix())
        if "FAIL" not in last.values():  # a record whose latest verdict for the commit is a FAIL counts for nothing
            passed |= set(last)
    missing = [words + (f" that stands (FAIL in {', '.join(sorted(failed[kind]))})" if kind in failed else "")
               for kind, words in (("qa", "QA PASS"), ("audit", "audit VERDICT: PASS")) if kind in failed or kind not in passed]
    if missing:
        raise SystemExit(f"STOP: no {' and no '.join(missing)} naming {commits[-1][:7]} in {folder.as_posix()}/.handoff; "
                         "nothing pushed. The commit stands on the verdict line (QA: PASS <commit>, VERDICT: PASS <commit>); "
                         'or the owner says ship anyway: --ship-anyway "<the owner\'s words>"')


LEAD_IDS = re.compile(rf"\s*:\s*({COMMIT_ID.pattern}(?:\s*(?:[,;+]|\band\b)(?:\s*and\b)?\s*{COMMIT_ID.pattern})*)")  # (PS61)


def lead_ids(value: str) -> list:
    """The ids that open the value of a COMMIT line, joined by , ; + or and, bracketed parts dropped, "base..tip" read
    as the tip (PS61); any other word ends the list, but an id before it stays named (`b1; a1 reverted` names both)."""
    value, n = RANGE_BASE.sub(" ", re.sub(r"[*`]", "", value)), 1
    while n:  # nested brackets, the inner ones first (PS61)
        value, n = re.subn(r"\([^()]*\)", " ", value)
    m = LEAD_IDS.match(value)
    return COMMIT_ID.findall(m[1]) if m else []


def cover_gate(repo: Path, base: str, sha: str, project) -> None:
    """PS61: STOP unless every code commit in base..sha is covered and not vetoed. Covered: one record names it, by the
    ids that open a COMMIT line of its ## Result (lead_ids) or the one id of a PASS, and its latest QA and audit
    verdicts on a commit that holds it and that `sha` holds are both PASS; a FAIL with no id counts in its own record.
    Vetoed: any file has a FAIL naming it with no later such PASS of that kind in the same file. The commits
    judged_commits gives are review_gate's, which runs first."""
    top, team = repo_top(repo)
    judged = set(judged_commits(repo, base, sha, team))
    has = {}  # commit of the range -> the commits of the range it holds, itself too (PS61)
    for line in run_git(repo, "rev-list", "--reverse", "--topo-order", "--parents", f"{base}..{sha}").splitlines():
        c, *parents = line.split()
        has[c] = {c}.union(*(has.get(p, ()) for p in parents))
    todo = [c for c in has if c not in judged and not records_only(repo, c, team)]
    if not todo:
        return
    folder = Path(project) if team else top

    @functools.lru_cache(maxsize=None)
    def held(i: str) -> set:  # the commits of the range that the commit `i` names holds; none for one outside it (PS61)
        return next((has[c] for c in has if c.startswith(i)), set())

    @functools.lru_cache(maxsize=None)
    def pushed(i: str) -> bool:  # `sha` holds the commit `i` names (PS61)
        return bool(held(i)) or not subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", i, base],
                                                   capture_output=True).returncode

    covered, vetoes = set(), {}
    for f in record_files(folder):
        text = f.read_text(encoding="utf-8", errors="replace")
        verdicts = list(record_verdicts(text, f.name))
        named = {i for label, v in red_values(sections(text)["Result"], ID_HEAD) if label.lower().startswith("commit")
                 for i in lead_ids(v)}
        named.update(ids[0] for _, verdict, ids in verdicts if verdict == "PASS" and len(set(ids)) == 1)
        for c in todo:
            stands, veto = {}, set()
            for kind, verdict, ids in verdicts:
                on = any(c in held(i) for i in ids or ())
                if verdict == "PASS":
                    if on and all(map(pushed, ids)):  # a PASS that names a commit not in the push proves nothing (PS61)
                        stands[kind] = True
                        veto.discard(kind)
                    continue
                if on or ids is None:  # ids None: a FAIL that names no commit (PS61)
                    stands[kind] = False
                if any(c.startswith(i) for i in ids or ()):
                    veto.add(kind)
            if veto:
                vetoes.setdefault(c, []).append(f.relative_to(folder).as_posix())
            if stands.get("qa") and stands.get("audit") and any(c.startswith(i) for i in named):
                covered.add(c)
    found = [f"{len(vetoes)} commit(s) with a FAIL that stands: "
             + ", ".join(f"{c[:7]} (in {', '.join(sorted(files))})" for c, files in vetoes.items())] if vetoes else []
    bare = [c[:7] for c in todo if c not in covered]
    if bare:
        found.append(f"{len(bare)} commit(s) with no record that names it and passes QA and audit: {', '.join(bare)}")
    if found:
        raise SystemExit(f"STOP: {'; '.join(found)}; nothing pushed. Name each first on a COMMIT: line of its record's "
                         "## Result (a rebased copy by its new id), with QA and audit PASS on it or on a later commit that is "
                         "pushed too; a FAIL stands until its own file has a later such PASS; "
                         'or the owner says ship anyway: --ship-anyway "<the owner\'s words>"')


def receipt_dir(repo: Path) -> Path:
    """PS61: where a passing dry run leaves <full sha>.json, the proof the hub shows a card in Ready to push on."""
    return Path(repo) / run_git(repo, "rev-parse", "--git-common-dir").strip() / "claudia-ready"


def drop_receipt(repo: Path, sha: str) -> Path:
    """Delete the receipt of `sha`, so a run that stops leaves no proof behind; the path of it."""
    full = run_git(repo, "rev-parse", "--verify", sha + "^{commit}").strip()
    f = receipt_dir(repo) / f"{full}.json"
    f.unlink(missing_ok=True)
    return f


def void_receipts(project: Path) -> None:
    """PS61: after a records commit each receipt, of the project and of its team clone, is judged again by the records;
    one that no longer passes, or stands on an older origin/main, is deleted. Never stops: the commit is already made."""
    for repo in repos(project):
        try:
            found = list(receipt_dir(repo).glob("*.json"))
        except (SystemExit, OSError):
            continue
        for f in found:
            try:
                got = json.loads(f.read_text(encoding="utf-8"))
                if got["base"] != run_git(repo, "rev-parse", "origin/main").strip():
                    raise ValueError("origin/main moved")
                review_gate(repo, got["base"], got["sha"], project, None)
                cover_gate(repo, got["base"], got["sha"], project)
            except (SystemExit, OSError, ValueError, KeyError, TypeError):
                try:
                    f.unlink(missing_ok=True)
                    print(f"ready receipt removed: {f.stem[:7]} (run the dry run again)")
                except OSError:
                    print(f"warning: could not remove the ready receipt {f.stem[:7]}")


def words_project(words_file):
    """Card 723: the project a commit is made for is the folder whose .handoff holds the words file, else None."""
    words = Path(words_file).resolve() if words_file else None
    return words.parent.parent if words and words.parent.name == ".handoff" else None


def own_project(repo: Path):
    """Card 990: with no project named it is the main checkout behind a linked work copy, when that holds a .handoff. A plain
    clone or a main checkout names none: it would approve its own lines. Nor does the team repo."""
    own, common = (Path(x) for x in run_git(repo, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir").splitlines())
    linked = own != common and common.name == ".git" and (common.parent / ".handoff").is_dir()
    return common.parent if linked and not repo_top(repo)[1] else None


def outgoing_secrets(repo: Path, base: str, sha: str, project, hints: list) -> list:
    """Card 871: "<commit> <file>" for each file of each commit in base..sha that adds a secret shape, read as commit-team
    reads it, so one taken out again later is seen too. Of a merge only what no parent holds is read: the rest is a
    parent's own commit, or already pushed. The value is never in it. `hints` as in shaped_lines."""
    found = []
    for row in run_git(repo, "rev-list", "--reverse", "--topo-order", "--parents", f"{base}..{sha}").splitlines():
        c, *parents = row.split()
        parents = parents or [run_git(repo, "hash-object", "-t", "tree", "/dev/null").strip()]  # a first commit: against nothing
        added = set.intersection(*(set(added_pieces(repo, p, c, at=c)) for p in parents))
        stopped = {}
        for n, l in added:
            marks = []
            if shaped_secret(l[1:], n, repo, project, at=c, text=l[1:], marks=marks):
                stopped[n, l] = marks
        found += [f"{c[:7]} {n}" for n in sorted({n for n, _ in stopped})]
        if any(stopped.values()):
            hints += dict.fromkeys(unlisted(n, number, m) for n, number, l in numbered_pieces(repo, parents[0], c, at=c)
                                   for m in stopped.get((n, l), ()))
    return found


def push_checked(repo: Path, sha: str, branch: str, words_file, dry_run: bool, project=None, anyway=None) -> str:
    """Push one exact commit to origin/<branch>: fast-forward only; blocked names checked first, private words too
    unless the list is the repo's own (own_list), then every outgoing commit for secrets (outgoing_secrets), which no
    "ship anyway" skips, and then QA and audit (review_gate, cover_gate). A passing dry run to main writes the receipt."""
    sha = run_git(repo, "rev-parse", "--verify", sha + "^{commit}").strip()
    receipt = drop_receipt(repo, sha)  # PS61
    if words_file and not Path(words_file).is_file():
        raise SystemExit(f"STOP: words file not found: {words_file}")
    run_git(repo, "fetch", "-q", "origin", branch)
    onto = f"origin/{branch}"
    base = run_git(repo, "rev-parse", "--verify", onto + "^{commit}").strip()  # read once: it may move while the checks run (PS61)
    if subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", base, sha]).returncode:
        raise SystemExit(f"STOP: not a fast-forward of {onto}")
    names = run_git(repo, "diff", "--name-only", base, sha).splitlines()
    blocked = [n for n in names if BLOCKED_STAGED.search(n)]
    if blocked:
        raise SystemExit("STOP: blocked file(s) in the range: " + ", ".join(blocked[:5]))
    text = added_lines(run_git(repo, "diff", base, sha)) + "\n" + run_git(repo, "log", "--format=%B", f"{base}..{sha}")
    skip = own_list(repo, words_file)
    hits = 0 if skip else word_hits(text, words_file)
    if hits:
        raise SystemExit(f"STOP: {hits} private-word hit(s); nothing pushed")
    hints = []
    shaped = outgoing_secrets(repo, base, sha, words_project(words_file) or project, hints)
    if shaped:
        raise SystemExit(f"STOP: secret shape in {len(shaped)} file(s) of the outgoing commits: {', '.join(shaped[:5])}; nothing "
                         "pushed. A later commit that takes it out does not help: the push would carry the earlier one too"
                         + "".join(f"\n{x}" for x in hints))
    review_gate(repo, base, sha, project, anyway)
    if anyway is None:
        cover_gate(repo, base, sha, project)
    n = run_git(repo, "rev-list", "--count", f"{base}..{sha}").strip()
    if dry_run:
        if branch == "main" and anyway is None:  # PS61
            receipt.parent.mkdir(exist_ok=True)
            receipt.write_text(json.dumps({"sha": sha, "branch": branch, "base": base}),
                               encoding="utf-8")
        checked = "own word list not applied" if skip else "0 private-word hits"
        print(f"ready: {sha[:7]} ({n} commit(s)) fast-forward of {onto}, {checked} (dry run, nothing pushed)")
        if branch == "main" and anyway is None:  # card 887
            print(f"next: the card's Stage names its commit ids, so it shows in Ready to push (with `Push to Prod runs: in "
                  f"Claudia`, write release/cleared and release-cleared.json too); run `hub.py ready-check`; only then post "
                  f"the push ask for {sha[:7]}")
        return sha
    run_git(repo, "push", "-q", "origin", f"{sha}:refs/heads/{branch}")
    remote = run_git(repo, "ls-remote", "origin", f"refs/heads/{branch}").split()[:1]
    if remote != [sha]:
        raise SystemExit(f"STOP: ls-remote {branch} does not show the pushed commit")
    print(f"pushed {sha[:7]} ({n} commit(s)) to {branch}; ls-remote {sha}")
    try:
        if branch == "main":  # a side branch makes nothing live
            live_copies(repo, base, sha, Path(project) if project else repo_top(repo)[0])
    except (Exception, SystemExit) as e:  # the push is done: a failing list must not hide that
        print(f"note: could not list work copies ({type(e).__name__}); the push above stands")
    return sha


def live_copies(repo: Path, base: str, sha: str, project: Path) -> None:
    """Card 888: list the clean work copies whose HEAD this push made live, each with the record that names it and that
    record's MODEL line. It lists only and removes nothing."""
    new = set(run_git(repo, "rev-list", f"{base}..{sha}").split())
    listed = run_git(repo, "worktree", "list", "--porcelain").splitlines()
    records, found = None, False
    for path in [x[len("worktree "):] for x in listed if x.startswith("worktree ")][1:]:  # the first is the main one
        head = run_git(path, "rev-parse", "HEAD", check=False).strip()  # "" for a folder that is gone
        if head not in new:
            continue
        try:
            if run_git(path, "--no-optional-locks", "status", "--porcelain", "--untracked-files=normal").strip():
                continue
        except SystemExit:  # no answer is not "clean"; the other copies are still listed
            print(f"work copy not checked: {path} ({head[:7]}); its git status failed, so it may hold unsaved work")
            continue
        if records is None:
            records = [(f, f.read_text(encoding="utf-8", errors="replace")) for f in project.glob(".handoff/*/record-*.md")]
        here = re.compile(re.escape(Path(path).name) + r"(?![\w-])", re.I)
        named = ([x for x in records if any(head.startswith(c) for c in claims(x[1]))]
                 or [x for x in records if here.search(x[1])])
        who = "; ".join(f"{f.name}: {', '.join(re.findall(r'(?m)^MODEL:[ \t]*(.+?)[ \t\r]*$', text)) or 'no MODEL line'}"
                        for f, text in named[:3])
        print(f"work copy now live: {path} ({head[:7]}); {who or 'maker not found'}")
        found = True
    if found:
        print("each had no unsaved change; check it is not in use before removing it (nothing was removed)")


def plugin_update(project) -> None:
    for cmd in (["claude", "plugin", "marketplace", "update", "claudia-team-setup"],
                ["claude", "plugin", "update", "claudia-team-setup@claudia-team-setup"]):
        out = subprocess.run(cmd, cwd=project, capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(("ok: " if out.returncode == 0 else "FAILED: ") + " ".join(cmd[1:]))


PAGE = "plugins/claudia-team-setup/skills/team-hub/page"


def git_blob(repo, spec: str):
    """Raw bytes of `git show <spec>`, or None when it is not there."""
    out = subprocess.run(["git", "--no-replace-objects", "-C", str(repo), "show", spec], capture_output=True)
    return None if out.returncode else out.stdout


def page_stale(page_dir_sha: str, top: Path, project) -> tuple:
    """Paths whose sha256 in the page's sync-manifest differs from the project's origin/main, the live app, fetched now; a
    fetch that fails stops here, never read from an older origin/main. No checkout is touched. A path missing there counts
    only when it is a copied file, not a watched one. Names only.
    Second value: the manifest's sourceCommit when it is on that origin/main and has every file, watched ones too, with
    exactly the manifest's sha256 (M0885), else ""."""
    raw = git_blob(top, f"{page_dir_sha}:{PAGE}/sync-manifest.json")
    if not project or raw is None:
        return [], ""
    # the refspec is written out, as a clone may be set to fetch other branches only
    run_git(project, "fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main")
    live = run_git(project, "rev-parse", "--verify", "refs/remotes/origin/main^{commit}").strip()  # once: it may move
    manifest = json.loads(raw.decode("utf-8"))
    want = {p: f["source"] for p, f in manifest.get("files", {}).items()}
    want.update({p: h for p, h in manifest.get("watched", {}).items() if p not in want})
    stale = []
    for path, digest in sorted(want.items()):
        blob = git_blob(project, f"{live}:{path}")
        if (blob is None and path in manifest.get("files", {})) or (blob is not None and hashlib.sha256(blob).hexdigest() != digest):
            stale.append(path)
    source = manifest.get("sourceCommit")
    if not (stale and isinstance(source, str) and re.fullmatch(r"[0-9a-f]{40}", source)):
        return stale, ""
    on_main = subprocess.run(["git", "--no-replace-objects", "-C", str(project), "merge-base", "--is-ancestor", source, live],
                             capture_output=True).returncode == 0
    for path, digest in want.items() if on_main else ():
        blob = git_blob(project, f"{source}:{path}")
        if blob is None or hashlib.sha256(blob).hexdigest() != digest:
            return stale, ""
    return stale, source if on_main else ""


def page_gate(repo: Path, sha: str, words_file, project=None) -> None:
    """Claudia's copied page (card 663) goes out only when its last sync did not stop, which the sync marks with a file
    beside the words list, every copied file has a `<blob id> <path>` line, naming the content that was audited, in the
    repo's own untracked list (page-approved.txt), and, with a
    project, the copy matches that project's live app or an older commit on its main (page_stale). A page that can be built
    also ships built (page-dist), from exactly this page."""
    if words_file and (Path(words_file).parent / "claudia-sync-failed.txt").is_file():
        raise SystemExit("STOP: the Claudia page sync stopped (claudia-sync-failed.txt beside the words file); nothing pushed")
    top = Path(run_git(repo, "rev-parse", "--show-toplevel").strip())
    listed = run_git(top, "show", f"{sha}:{PAGE}/FILES.txt", check=False).splitlines()
    blobs = {}  # page path -> blob id of the content this push carries
    for entry in run_git(top, "ls-tree", "-r", "-z", sha, "--", PAGE, check=False).split("\0"):
        if entry:
            meta, path = entry.split("\t", 1)
            blobs[path[len(PAGE) + 1:]] = meta.split()[2]
    ok = top / ".handoff" / "page-approved.txt"
    approved = set(ok.read_text(encoding="utf-8").splitlines()) if ok.is_file() else set()
    names = set(listed) | {n for n in blobs if n.split("/")[0] in ("app", "shared")}
    new = sorted(n for n in names if n and (n not in blobs or f"{blobs[n]} {n}" not in approved))
    if new:
        gone = "; a FILES.txt name with no file in the commit needs a page sync" if any(n not in blobs for n in new) else ""
        raise SystemExit(f"STOP: {len(new)} Claudia page file(s) not audited as they are now (.handoff/page-approved.txt): "
                         + ", ".join(new[:5]) + "; after a file passes its audit, add the line `<blob id> <path>`, the blob id from "
                         f"git rev-parse <audited commit>:{PAGE}/<path>; a line with only the path no longer counts{gone}; "
                         "nothing pushed")
    stale, source = page_stale(sha, top, project)
    # PS45: a stale copy stops only a push that carries the page, and not a proven copy of an older commit (M0885); no origin/main
    # ref (any diff failure) counts as carrying it.
    # The sync tool itself (sync.mjs, .gitattributes) lives in the page folder but is not the copied page.
    tool = [f":(exclude){PAGE}/sync.mjs", f":(exclude){PAGE}/.gitattributes"]
    carries = subprocess.run(["git", "-C", str(top), "diff", "--quiet", "origin/main", sha, "--", PAGE] + tool, stderr=subprocess.DEVNULL).returncode != 0
    if stale and not carries:
        print(f"note: the Claudia page copy is {len(stale)} file(s) behind the project; this push does not carry the page")
    elif stale and source:  # M0885: only being behind the newest is no stop
        print(f"note: the Claudia page copy is {len(stale)} file(s) behind the project; it is the copy of commit {source[:7]} on its main")
    elif stale:
        raise SystemExit(f"STOP: the Claudia page copy is stale for {len(stale)} file(s) (first: {stale[0]}); "
                         "run the page sync (sync.mjs) and commit it; nothing pushed")
    has = lambda path: run_git(top, "ls-tree", "--name-only", sha, "--", path, check=False).strip()
    if has(f"{PAGE}/overlay/build.mjs") and not (has(f"{PAGE}-dist/hub.html") and has(f"{PAGE}-dist/sha256.txt") and
            run_git(top, "show", f"{sha}:{PAGE}-dist/source.txt", check=False).strip() == run_git(top, "rev-parse", f"{sha}:{PAGE}").strip()):
        raise SystemExit("STOP: the shipped Claudia page is not built from this page; run build.mjs --ship and commit page-dist; "
                         "nothing pushed")


def page_gate_selftest() -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        r = Path(tmp) / "team"
        (r / PAGE / "app").mkdir(parents=True)
        (r / ".handoff").mkdir()
        words = Path(tmp) / "words.txt"
        git = ["git", "-C", str(r), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(git + ["init", "-q"], check=True)

        def commit() -> None:
            subprocess.run(git + ["add", "--", "plugins"], capture_output=True, check=True)
            subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "c"], check=True)

        def stop() -> str:
            try:
                page_gate(r, "HEAD", str(words))
            except SystemExit as e:
                return str(e)
            return ""

        def approve(*names) -> None:
            # the line written after an audit: the audited content's blob id, then the path
            (r / ".handoff" / "page-approved.txt").write_text(
                "".join(f"{run_git(r, 'rev-parse', f'HEAD:{PAGE}/{n}').strip()} {n}\n" for n in names), encoding="utf-8")

        commit()
        assert stop() == "", "a repo without the page pushes"
        (r / PAGE / "app" / "a.ts").write_text("a", encoding="utf-8")
        (r / PAGE / "FILES.txt").write_text("app/a.ts\n", encoding="utf-8")
        commit()
        assert "not audited" in stop(), "no approved list"
        (r / ".handoff" / "page-approved.txt").write_text("app/a.ts\n", encoding="utf-8")
        got = stop()
        assert "app/a.ts" in got and "only the path" in got and "git rev-parse" in got, ("a path-only line", got)
        approve("app/a.ts")
        assert stop() == "", "every file audited"
        audited = (r / ".handoff" / "page-approved.txt").read_text(encoding="utf-8")
        (r / PAGE / "app" / "a.ts").write_text("a2", encoding="utf-8")
        commit()
        assert "app/a.ts" in stop(), "a file changed after its audit needs a new one"
        approve("app/a.ts")
        with (r / ".handoff" / "page-approved.txt").open("a", encoding="utf-8") as f:
            f.write(audited)
        assert stop() == "", "the line of an older audit beside the new one changes nothing"
        (r / PAGE / "FILES.txt").write_text("app/a.ts\napp/gone.ts\n", encoding="utf-8")
        commit()
        with (r / ".handoff" / "page-approved.txt").open("a", encoding="utf-8") as f:
            f.write("app/gone.ts\nNone app/gone.ts\n")
        assert "app/gone.ts" in stop(), "a listed name with no file in the commit has nothing audited"
        (r / PAGE / "FILES.txt").write_text("app/a.ts\n", encoding="utf-8")
        commit()
        (r / PAGE / "app" / "b.ts").write_text("b", encoding="utf-8")
        commit()
        assert "app/b.ts" in stop(), "a file FILES.txt does not name still needs the audit"
        (r / PAGE / "app" / "b.ts").unlink()
        subprocess.run(git + ["add", "-A", "--", "plugins"], check=True)
        commit()
        (r / PAGE / "shared").write_text("s", encoding="utf-8")
        commit()
        assert "shared" in stop(), "a file in the place of a copied folder still needs the audit"
        (r / PAGE / "shared").unlink()
        subprocess.run(git + ["add", "-A", "--", "plugins"], check=True)
        commit()
        words.with_name("claudia-sync-failed.txt").write_text("x", encoding="utf-8")
        assert "sync stopped" in stop(), "a stopped sync holds the push"
        words.with_name("claudia-sync-failed.txt").unlink()

        # a page that can be built must ship built from exactly this source
        (r / PAGE / "overlay").mkdir(exist_ok=True)
        (r / PAGE / "overlay" / "build.mjs").write_text("b", encoding="utf-8")
        commit()
        assert "shipped Claudia page is not built" in stop(), "a page with no shipped build was let out"
        built = r / (PAGE + "-dist")
        built.mkdir()
        (built / "source.txt").write_text(run_git(r, "rev-parse", f"HEAD:{PAGE}"), encoding="utf-8")
        commit()
        assert "shipped Claudia page is not built" in stop(), "a stamp with no page was let out"
        (built / "hub.html").write_text("<html>", encoding="utf-8")
        commit()
        assert "shipped Claudia page is not built" in stop(), "a page with no file list, which every hub refuses, was let out"
        (built / "sha256.txt").write_text("x", encoding="utf-8")
        commit()
        assert stop() == "", "a page built from this source was held"
        (r / PAGE / "overlay" / "build.mjs").write_text("b2", encoding="utf-8")
        commit()
        assert "shipped Claudia page is not built" in stop(), "a stale build was let out"
        (r / PAGE / "overlay" / "build.mjs").unlink()
        (r / PAGE / "overlay").rmdir()
        subprocess.run(git + ["add", "-A", "--", "plugins"], check=True)
        commit()

        # stale check: a manifest in the team repo against the origin/main of a temp project repo
        pr, live = Path(tmp) / "proj", Path(tmp) / "live.git"
        subprocess.run(["git", "init", "-q", "--bare", str(live)], check=True)
        (pr / "app").mkdir(parents=True)
        pgit = ["git", "-C", str(pr), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(pgit + ["init", "-q"], check=True)
        subprocess.run(pgit + ["remote", "add", "origin", str(live)], check=True)

        def pcommit(push=True) -> None:
            subprocess.run(pgit + ["add", "-A"], capture_output=True, check=True)
            subprocess.run(pgit + ["commit", "-q", "--allow-empty", "-m", "c"], check=True)
            if push:
                subprocess.run(pgit + ["push", "-q", "origin", "HEAD:refs/heads/main"], check=True)

        def digest(name: str) -> str:
            return hashlib.sha256(git_blob(pr, f"HEAD:{name}")).hexdigest()  # the committed bytes, as the sync reads them

        (pr / "app" / "s.ts").write_bytes(b"one\r\ntwo\n")
        (pr / "app" / "w.json").write_bytes(b"{}")
        pcommit()
        (r / PAGE / "sync-manifest.json").write_text(json.dumps(
            {"watched": {"app/w.json": digest("app/w.json")}, "files": {"app/s.ts": {"source": digest("app/s.ts")}}}), encoding="utf-8")
        commit()

        def stale(project) -> str:
            try:
                page_gate(r, "HEAD", str(words), project)
            except SystemExit as e:
                return str(e)
            return ""

        assert stale(pr) == "", "a copy in step with the project passes"
        (pr / "app" / "s.ts").write_bytes(b"changed")
        pcommit()
        assert "stale for 1 file(s) (first: app/s.ts)" in stale(pr), "a changed source file holds the push"
        assert stale(None) == "", "no project, no check"

        # the live app is origin/main as it is now: not the checkout, and not the origin/main of an earlier fetch
        pgit_out = lambda *a: run_git(pr, *a).strip()
        shipped = pgit_out("rev-parse", "HEAD")
        ref = "refs/remotes/origin/main"
        bad = []

        def row(name: str, ok) -> None:
            if not ok:
                bad.append(name)

        (pr / "app" / "s.ts").write_bytes(b"one\r\ntwo\n")
        pcommit(push=False)  # the checkout has the copied bytes again, the live app has not
        row("an unpushed local commit hides a stale copy", "stale for 1 file(s)" in stale(pr))
        subprocess.run(pgit + ["push", "-q", "origin", "HEAD:refs/heads/main"], check=True)
        (pr / "app" / "s.ts").write_bytes(b"local only")
        pcommit(push=False)
        row("an unpushed local commit makes a copy of the live app stale", stale(pr) == "")
        subprocess.run(pgit + ["update-ref", ref, shipped], check=True)  # as an earlier fetch left it
        subprocess.run(pgit + ["config", "remote.origin.fetch", "+refs/heads/other:refs/remotes/origin/other"], check=True)
        (pr / "app" / "w.json").write_bytes(b"dirty")
        state = lambda: (pgit_out("rev-parse", "HEAD"), pgit_out("symbolic-ref", "HEAD"), pgit_out("status", "--porcelain"),
                         pgit_out("for-each-ref", "refs/heads"), (pr / "app" / "s.ts").read_bytes(), (pr / "app" / "w.json").read_bytes())
        was = state()
        row("an old origin/main is read, not the live app", stale(pr) == "" and pgit_out("rev-parse", ref) != shipped)
        row("the check changed the checkout", state() == was)
        subprocess.run(pgit + ["remote", "set-url", "origin", str(Path(tmp) / "gone.git")], check=True)
        got = stale(pr)  # the origin/main of the last fetch still matches the copy
        row("a fetch that fails falls back to the last origin/main", got.startswith("git fetch ") and " failed: " in got)
        assert not bad, ("the page check against the live app", bad)
        subprocess.run(pgit + ["remote", "set-url", "origin", str(live)], check=True)
        pcommit()  # live now: the copy is stale for app/s.ts, and for the watched app/w.json until it is put back
        (pr / "app" / "w.json").write_bytes(b"{}")
        pcommit()

        # PS45: with origin/main a ref, a stale copy stops only a push that carries the page
        import contextlib, io

        def origin_here() -> None:
            subprocess.run(git + ["update-ref", "refs/remotes/origin/main", "HEAD"], check=True)

        def other_commit(name: str) -> None:
            (r / "plugins" / name).write_text(name, encoding="utf-8")
            commit()

        def noted() -> tuple:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                got = stale(pr)
            return got, buf.getvalue()

        origin_here()
        (r / PAGE / "app" / "c.ts").write_text("c", encoding="utf-8")
        commit()
        approve("app/a.ts", "app/c.ts")
        assert "stale for 1 file(s) (first: app/s.ts)" in stale(pr), "a push that changes the page with a stale copy is stopped"
        origin_here()
        other_commit("o1.txt")
        got, out = noted()
        assert got == "" and "1 file(s) behind the project; this push does not carry the page" in out, (got, out)
        words.with_name("claudia-sync-failed.txt").write_text("x", encoding="utf-8")
        assert "sync stopped" in stale(pr), "a stopped sync still holds a push that does not carry the page"
        words.with_name("claudia-sync-failed.txt").unlink()
        (r / PAGE / "app" / "d.ts").write_text("d", encoding="utf-8")
        commit()
        origin_here()
        other_commit("o2.txt")
        assert "app/d.ts" in stale(pr) and "not audited" in stale(pr), "an unaudited page file still stops a push that does not carry the page"

        # PS45 fix: the sync tool files are not the page; anything else under the page folder still is
        approve("app/a.ts", "app/c.ts", "app/d.ts")
        origin_here()
        (r / PAGE / "sync.mjs").write_text("s", encoding="utf-8")
        (r / PAGE / ".gitattributes").write_text("g", encoding="utf-8")
        commit()
        got, out = noted()
        assert got == "" and "this push does not carry the page" in out, ("sync tool only", got, out)
        origin_here()
        (r / PAGE / "sync.mjs").write_text("s2", encoding="utf-8")
        (r / PAGE / "app" / "c.ts").write_text("c2", encoding="utf-8")
        commit()
        approve("app/a.ts", "app/c.ts", "app/d.ts")
        assert "stale for 1 file(s)" in stale(pr), "sync tool plus an app file carries the page"
        origin_here()
        (r / PAGE / "overlay").mkdir()
        (r / PAGE / "overlay" / "x").write_text("x", encoding="utf-8")
        commit()
        assert "stale for 1 file(s)" in stale(pr), "a new overlay file carries the page"

        # M0885: a copy of an older commit on the project's main goes out with a note; any other stale copy is stopped
        def copied(**change) -> None:
            data = {"sourceCommit": pgit_out("rev-parse", "HEAD"), "watched": {"app/w.json": digest("app/w.json")},
                    "files": {"app/s.ts": {"source": digest("app/s.ts")}}, **change}
            (r / PAGE / "sync-manifest.json").write_text(json.dumps(data), encoding="utf-8")
            commit()

        older, old_s, old_w = pgit_out("rev-parse", "HEAD"), digest("app/s.ts"), digest("app/w.json")
        copied()
        (pr / "app" / "s.ts").write_bytes(b"newer")
        pcommit()
        got, out = noted()
        assert got == "" and "1 file(s) behind the project" in out and f"commit {older[:7]} on its main" in out, (got, out)
        was_old = {"sourceCommit": older, "watched": {"app/w.json": old_w}, "files": {"app/s.ts": {"source": old_s}}}
        wrong, empty = (hashlib.sha256(b).hexdigest() for b in (b"never committed", b""))  # a missing file is no empty one
        for name, change in (("one source hash of another file", {"files": {"app/s.ts": {"source": wrong}}}),
                             ("one watched hash of another file", {"watched": {"app/w.json": wrong}}),
                             ("a copied file that commit has not", {"files": {**was_old["files"], "app/no.ts": {"source": empty}}}),
                             ("a watched file that commit has not", {"watched": {**was_old["watched"], "app/no.json": empty}}),
                             ("no sourceCommit", {"sourceCommit": None}), ("a short sourceCommit", {"sourceCommit": older[:12]}),
                             ("a ref for a sourceCommit", {"sourceCommit": "HEAD~1"}),
                             ("an unknown sourceCommit", {"sourceCommit": wrong[:40]})):
            copied(**{**was_old, **change})
            assert "STOP: the Claudia page copy is stale for" in stale(pr), ("M0885", name)
        # every hash matches this commit, so only its place outside main can stop it, a local replace ref included
        (pr / "app" / "s.ts").write_bytes(b"never on main")
        pcommit(push=False)
        copied()
        assert "stale for 1 file(s) (first: app/s.ts)" in stale(pr), "M0885: a sourceCommit that is not on main"
        aside = pgit_out("rev-parse", "HEAD")
        subprocess.run(pgit + ["replace", "--graft", ref, aside], check=True)
        assert run_git(pr, "merge-base", "--is-ancestor", aside, ref) == "", "the replace ref puts it on main for a plain git"
        assert "stale for 1 file(s)" in stale(pr), "M0885: a replace ref puts no commit on main"


def git_push_team(a) -> None:
    """Push the team repo to main (only after the owner's push word); --project then updates that project's plugin copy,
    --records only names the project whose records and page the checks read."""
    project = a.project or a.records
    drop_receipt(Path(a.repo), a.sha)  # PS61: a page gate STOP leaves no proof either
    page_gate(Path(a.repo), a.sha, a.words, project)
    push_checked(Path(a.repo), a.sha, "main", a.words, a.dry_run, project, a.ship_anyway)
    if a.project and not a.dry_run:
        plugin_update(a.project)


def git_push_project(a) -> None:
    """Push the project repo's branch (after the owner's push word or 1)."""
    repo = Path(a.repo).resolve() if a.repo else root()
    branch = a.branch or run_git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    push_checked(repo, a.sha or "HEAD", branch, a.words, a.dry_run, anyway=a.ship_anyway)


def bump_patch(repo: Path):
    found = sorted(repo.glob("plugins/*/.claude-plugin/plugin.json")) or sorted(repo.glob(".claude-plugin/plugin.json"))
    if len(found) != 1:
        raise SystemExit("STOP: --bump needs exactly one plugin.json")
    text = found[0].read_text(encoding="utf-8")
    m = re.search(r'"version":\s*"(\d+)\.(\d+)\.(\d+)"', text)
    if not m:
        raise SystemExit("STOP: no version in plugin.json")
    ver = f"{m.group(1)}.{m.group(2)}.{int(m.group(3)) + 1}"
    found[0].write_text(text[:m.start(1)] + ver + text[m.end(3):], encoding="utf-8")
    return found[0].relative_to(repo).as_posix(), ver


def own_list(repo: Path, words_file) -> bool:
    """The words file is the .handoff list at this repo's root, so it does not stop the repo's commits (P121) or pushes
    (P122) (owner, 2026-12-09). Never in the team setup repo, which holds the marketplace file."""
    if not words_file:
        return False
    top = Path(run_git(repo, "rev-parse", "--show-toplevel").strip())  # --repo may name a subfolder
    return not (top / ".claude-plugin" / "marketplace.json").is_file() \
        and Path(words_file).resolve() == (top / ".handoff" / "private-words.txt").resolve()


def git_commit_team(a) -> None:
    """One local commit: given files only, optional patch bump, secrets checked, and private words too unless the
    list is the repo's own (own_list)."""
    repo = Path(a.repo)
    def rel(f):
        # A path that exists from the current folder is taken from there, else as repo-relative.
        here = Path(f.replace("\\", "/"))
        if not here.is_absolute() and (Path.cwd() / here).exists():
            here = Path.cwd() / here
        if here.is_absolute():
            return Path(os.path.relpath(here.resolve(), repo.resolve())).as_posix()
        return Path(os.path.normpath(here)).as_posix()
    files = [rel(f) for f in a.files if f]
    msg = a.message
    # Checked before anything is staged or bumped, so a STOP changes nothing.
    mine = lambda n: any(n == f or n.startswith(f + "/") for f in files) or (a.bump and n.endswith(".claude-plugin/plugin.json"))
    extra = [n for n in run_git(repo, "diff", "--cached", "--name-only").splitlines() if not mine(n)]
    if extra:
        raise SystemExit("STOP: other staged files, commit nothing: " + ", ".join(extra[:5]))
    run_git(repo, "add", "--", *files)  # a bad path stops here, before any bump
    # Owner, 2026-12-01 (P62): an edit that did not apply leaves nothing staged; never commit the bump alone.
    if not run_git(repo, "diff", "--cached", "--name-only").strip():
        raise SystemExit("STOP: the given files have no changes, so only the version would change; commit nothing")
    if a.bump:
        pj, ver = bump_patch(repo)
        files.append(pj)
        msg = f"{msg} ({ver})"
        run_git(repo, "add", "--", pj)
    staged = run_git(repo, "diff", "--cached", "--name-only").splitlines()
    blocked = [n for n in staged if BLOCKED_STAGED.search(n)]
    diff = run_git(repo, "diff", "--cached")
    hits = 0 if own_list(repo, a.words) else word_hits(added_lines(diff) + "\n" + msg, a.words)
    project = words_project(a.words)
    notes, hints = [], []
    shaped = shaped_lines(repo, 1, project=project, notes=notes, hints=hints)
    if blocked or hits or shaped:
        why = [x for x in (blocked and "blocked name", hits and f"{hits} private-word hit(s)", shaped and "secret shape") if x]
        run_git(repo, "reset", "-q", "--", *files, check=False)
        print("STOP: " + "; ".join(why) + "; nothing committed, files unstaged")
        for f, at in shaped.items():
            print(f"{f}: {at}")
        for note in notes:
            print(f"unreviewed match: {note} (look at it, then add the short hash to {PAGE}-reviewed.txt)")
        for x in hints:
            print(x)
        sys.exit(5)
    name = run_git(repo, "log", "-1", "--format=%an").strip()
    mail = run_git(repo, "log", "-1", "--format=%ae").strip()
    full = msg + ("\n\n" + a.trailer if a.trailer else "")
    run_git(repo, "-c", f"user.name={name}", "-c", f"user.email={mail}", "commit", "-q", "-m", full)
    print("committed " + run_git(repo, "rev-parse", "--short", "HEAD").strip() + " (local, not pushed)")


def git_status_line(a) -> None:
    """One line: branch, ahead/behind origin, changed and untracked counts."""
    repo = Path(a.repo).resolve() if a.repo else root()
    if not a.no_fetch:
        run_git(repo, "fetch", "-q", "origin", check=False)
    br = run_git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    ab = run_git(repo, "rev-list", "--left-right", "--count", f"HEAD...origin/{br}", check=False).split()
    st = run_git(repo, "status", "--porcelain").splitlines()
    unt = sum(l.startswith("??") for l in st)
    ahead, behind = (ab + ["?", "?"])[:2]
    head = run_git(repo, "rev-parse", "--short", "HEAD").strip()
    print(f"{repo.name}: {br}, ahead {ahead}, behind {behind} of origin; {len(st) - unt} changed, {unt} untracked; HEAD {head}")


def git_sync(a) -> None:
    """Bring the branch up to origin: fast-forward only; never merges, rebases, stashes or switches."""
    repo = Path(a.repo).resolve() if a.repo else root()
    br = run_git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    run_git(repo, "fetch", "-q", "origin", br)
    out = subprocess.run(["git", "-C", str(repo), "merge", "--ff-only", "-q", f"origin/{br}"], capture_output=True, text=True)
    if out.returncode:
        raise SystemExit(f"STOP: {br} cannot fast-forward to origin/{br} (local commits or changes in the way); nothing changed")
    print(f"{repo.name}: {br} at {run_git(repo, 'rev-parse', '--short', 'HEAD').strip()} (fast-forward only)")


def script_hash(plug: Path) -> str:
    """One hash of the plugin's script and hook files, names and bytes (P208)."""
    h = hashlib.sha256()
    for d in ("skills/team-workflow/scripts", "hooks"):
        for f in sorted((plug / d).rglob("*")):
            rel = f.relative_to(plug)
            if f.is_file() and "__pycache__" not in rel.parts:
                data = f.read_bytes()
                h.update(f"{rel.as_posix()}\0{len(data)}\0".encode() + data)
    return h.hexdigest()


def chain_setup_change(a) -> None:
    """Memory entry, exclude fix and every selftest (records only after a script or hook change, always without git; P208), one line each."""
    r = root()
    a.kind, a.turn, a.tags = "setup-change", None, None
    setattr(a, "for", None)
    mem_add(a)
    ex = r / ".git" / "info" / "exclude"
    if ex.exists() and handoff_tracked(r):
        lines = ex.read_text(encoding="utf-8").splitlines()
        keep = [l for l in lines if l.strip() not in (".handoff", ".handoff/")]
        if keep != lines:
            ex.write_text("\n".join(keep) + ("\n" if keep else ""), encoding="utf-8")
    plug = Path(__file__).resolve().parents[3]
    me = str(Path(__file__).resolve())
    tests = [[me, "records", "selftest"], [me, "git", "selftest"], [me, "loadout", "selftest"], [me, "conversations", "selftest"], [me, "board", "selftest"],
             [str(plug / "hooks" / "notes.py"), "selftest"], [str(plug / "hooks" / "clear-gate.py"), "selftest"], [str(plug / "hooks" / "scan-gate.py"), "selftest"], [str(plug / "hooks" / "version-sync.py"), "--selftest"], [str(plug / "hooks" / "answered-gate.py"), "selftest"],
             [str(plug / "hooks" / "split-ask.py"), "selftest"], [str(plug / "hooks" / "status-gate.py"), "selftest"],
             [str(Path(me).with_name("gateway.py")), "selftest"], [str(plug / "hooks" / "old-names-selftest.py"), "selftest"],
             [str(Path(me).with_name("heavy.py")), "selftest"]]
    # P208: records selftest takes minutes, so it runs only when a script or hook changed since it last passed.
    # The stamp sits in the project's git folder, so it outlives plugin updates; with no git folder it always runs (P208).
    at = run_git(r, "rev-parse", "--git-path", "records-selftest.sha256", check=False).strip()
    stamp, now = r / at if at else None, script_hash(plug)
    bad = 0
    for t in tests:
        if not Path(t[0]).exists():
            continue
        records = t[1] == "records"
        if records and stamp and stamp.is_file() and stamp.read_text(encoding="utf-8") == now:
            print("skip team.py records selftest (scripts and hooks unchanged since it last passed)")
            continue
        slow = t[1] in ("records", "git")
        # card 928: slow ones wait in the heavy queue, with no limit (the wait would count, and stopping heavy.py leaves its
        # test running); their stderr is shown, as it says who is ahead
        cmd = [sys.executable, str(Path(me).with_name("heavy.py")), "run", sys.executable, *t] if slow else [sys.executable, *t]
        out = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=None if slow else subprocess.PIPE, text=True,
                             stdin=subprocess.DEVNULL, timeout=None if slow else 300)
        bad += out.returncode != 0
        if records and stamp and out.returncode == 0:
            stamp.write_text(now, encoding="utf-8")
        print(("ok " if out.returncode == 0 else "FAIL ") + Path(t[0]).name + " " + " ".join(t[1:]))
    reg = r / ".handoff" / "team-sessions.json"
    if reg.is_file():
        try:
            names = [n for n in json.loads(reg.read_text(encoding="utf-8")) if n != a.source]
        except ValueError:
            names = []
        if names:
            print("next: send the RULE: notice to " + ", ".join(names))
    if bad:
        sys.exit(6)


def live_copies_selftest() -> None:
    """Card 888: a real push lists the clean work copies whose commits it made live, with who made them; all stay."""
    import contextlib
    import io
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        origin, repo = t / "origin.git", t / "repo"

        def g(at: Path, *args) -> str:
            return run_git(at, "-c", "user.name=t", "-c", "user.email=t@t", *args).strip()

        def commit(at: Path, name: str) -> str:
            (at / name).write_text(name, encoding="utf-8")
            g(at, "add", name)
            g(at, "commit", "-qm", name)
            return g(at, "rev-parse", "HEAD")

        def copy(name: str, own: bool = True) -> Path:
            at = t / name
            g(repo, "worktree", "add", "-q", "-b", name, str(at), "main")
            if own:
                commit(at, name + ".txt")
            return at

        subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
        (repo / ".gitignore").write_text(".handoff/\n", encoding="utf-8")
        g(repo, "add", ".gitignore")
        commit(repo, "base.txt")
        g(repo, "remote", "add", "origin", str(origin))
        g(repo, "push", "-q", "origin", "main")
        fresh = copy("wc-fresh", own=False)
        done, lone, dirty, held = copy("wc-done"), copy("wc-lone"), copy("wc-dirty"), copy("wc-held")
        (dirty / "unsaved.txt").write_text("x", encoding="utf-8")
        g(repo, "config", "status.showUntrackedFiles", "no")  # hides wc-dirty's only change from a plain git status
        broken = copy("wc-broken")
        (broken / "unsaved.txt").write_text("x", encoding="utf-8")
        Path(g(broken, "rev-parse", "--absolute-git-dir"), "index").write_bytes(b"damaged")  # git status fails here
        for name in ("wc-done", "wc-lone", "wc-dirty", "wc-broken"):
            g(repo, "merge", "-q", "--no-ff", "-m", name, name)
        sha = g(repo, "rev-parse", "HEAD")
        (repo / ".handoff" / "t1").mkdir(parents=True)
        (repo / ".handoff" / "t1" / "record-P1.md").write_text(
            f"## Result\nMODEL: m1 (Developer session)\nCOMMIT: {g(done, 'rev-parse', '--short', 'HEAD')} x\n",
            encoding="utf-8")

        def push(dry: bool, branch: str = "main") -> str:
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                push_checked(repo, sha, branch, None, dry, anyway="selftest")
            return said.getvalue()

        assert "work copy" not in push(True), "card 888: a dry run lists nothing"
        said = push(False)
        rows = {Path(m[1]).name: m[2] for m in re.finditer(r"(?m)^work copy now live: (.+) \([0-9a-f]{7}\); (.*)$", said)}
        assert "wc-dirty" not in rows, "card 888: new, unsaved files count even where git is set to hide them"
        assert "wc-broken" not in rows, "card 888: a copy whose git status fails is not called clean"
        assert re.search(r"(?m)^work copy not checked: .*wc-broken ", said), "card 888: a copy that is not checked is named"
        assert set(rows) == {"wc-done", "wc-lone"}, ("card 888: the copies listed", said)
        assert "record-P1.md" in rows["wc-done"] and "m1 (Developer session)" in rows["wc-done"], said
        assert rows["wc-lone"] == "maker not found" and "nothing was removed" in said, said
        assert all(x.is_dir() for x in (fresh, done, lone, dirty, held, broken)), "card 888: nothing is removed"
        g(repo, "push", "-q", "origin", "wc-fresh:refs/heads/side")
        sha = g(held, "rev-parse", "HEAD")
        said = push(False, "side")
        assert "pushed " in said and "work copy" not in said, "card 888: a push to a side branch makes no copy live"
        sha, real = commit(repo, "list.txt"), run_git

        def no_list(at, *args, **kw) -> str:
            if args[:2] == ("worktree", "list"):
                raise SystemExit("git worktree list failed")
            return real(at, *args, **kw)

        globals()["run_git"] = no_list
        try:
            said = push(False)
        except SystemExit:
            said = ""
        finally:
            globals()["run_git"] = real
        assert run_git(origin, "rev-parse", "main").strip() == sha, "card 888: the push itself is done"
        assert "note: could not list work copies" in said, "card 888: a failing git list must not make a push look failed"
        (repo / ".handoff" / "t1" / "record-P2.md").mkdir()  # a record that cannot be read
        sha = commit(repo, "more.txt")
        g(repo, "merge", "-q", "--no-ff", "-m", "held", "wc-held")
        sha = g(repo, "rev-parse", "HEAD")
        said = push(False)
        assert "pushed " in said and "note: could not list work copies" in said, ("card 888: a push stays a push", said)
    print("live copies selftest ok")


def push_gate_selftest() -> None:
    """PS57: the push stops unless the records pass QA and audit for the commit it ships."""
    import contextlib
    import io
    import shutil
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        o, c, proj = Path(tmp) / "o.git", Path(tmp) / "c", Path(tmp) / "proj"
        subprocess.run(["git", "init", "-q", "--bare", str(o)], check=True)
        subprocess.run(["git", "init", "-q", str(c)], check=True)
        g = ["git", "-C", str(c), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(g + ["checkout", "-q", "-b", "main"], check=True)
        subprocess.run(g + ["remote", "add", "origin", str(o)], check=True)

        def commit(*names) -> str:
            for name in names:
                (c / name).parent.mkdir(parents=True, exist_ok=True)
                with (c / name).open("a", encoding="utf-8") as f:
                    f.write("x\n")
            subprocess.run(g + ["add", "-f", "--", *names], capture_output=True, check=True)
            subprocess.run(g + ["commit", "-qm", "c"], check=True)
            return run_git(c, "rev-parse", "HEAD").strip()

        def records(where: Path, **files) -> None:
            shutil.rmtree(where / ".handoff" / "t", ignore_errors=True)
            (where / ".handoff" / "t").mkdir(parents=True)
            for name, body in files.items():
                (where / ".handoff" / "t" / (name.replace("_", "-") + ".md")).write_text(body, encoding="utf-8")

        def push(project=None, anyway=None, dry=True) -> str:
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    push_checked(c, "HEAD", "main", None, dry, project, anyway)
            except SystemExit as e:
                return str(e)
            return out.getvalue()

        stops = lambda got, what="STOP: no ": got.startswith(what)
        ready = lambda got: "ready: " in got and "STOP" not in got

        commit("a.txt")
        subprocess.run(g + ["push", "-q", "origin", "main"], check=True)
        old = run_git(c, "rev-parse", "HEAD").strip()[:9]
        sha = commit("app.py")[:7]
        rec = lambda qa, audit: f"## Result\n\n## QA\n\n{qa}\n\n## Audit\n\n{audit}\n"
        good = rec(f"QA: PASS {sha}", f"VERDICT: PASS {sha}")

        records(c)
        got = push()
        assert stops(got) and "no QA PASS and no audit VERDICT: PASS naming " + sha in got, "PS57: a push with no records stops"
        got = push(dry=False)
        assert stops(got) and run_git(o, "rev-parse", "main").strip()[:9] == old, "PS57: a stopped push pushes nothing"
        records(c, record_p=good)
        assert ready(push()), "PS57: QA PASS and audit PASS naming the commit push"
        records(c, record_p=rec(f"QA: PASS {sha}", ""))
        got = push()
        assert stops(got) and "no audit VERDICT: PASS" in got and "no QA" not in got, "PS57: QA alone does not push"
        records(c, record_p=rec("", f"VERDICT: PASS {sha}"))
        assert stops(push(), "STOP: no QA PASS naming"), "PS57: audit alone does not push"
        records(c, record_p=f"## Result\n\nQA: PASS {sha}\nVERDICT: PASS {sha}\n")
        assert stops(push()), "PS57: a verdict outside ## QA and ## Audit does not count"
        for passing in (rec(f"RE-TEST {sha}: PASS", f"**VERDICT: PASS** for the code of {sha}. More words."),
                        rec(f"QA: PASS {sha}", f"VERDICT: PASS {sha}\nREASON: none\nASKED: 2026-12-26 10:00\nANSWERED: 2026-12-26 10:05"),
                        f"## QA ({sha}, 2026-12-24)\nPASS. All cases.\n## Audit (round 2, {sha})\n\nVERDICT: PASS\n",
                        f"## QA (diff {old}..{sha})\nQA: PASS\n## Audit\nVERDICT: PASS (auditor, {sha})\n"):
            records(c, record_p=passing)
            assert ready(push()), ("PS57: a verdict form the records use", passing)
        records(c, qa_p=f"QA: PASS {sha}\n", audit=f"VERDICT: PASS {sha}\n")
        assert ready(push()), "PS57: the older two-file records count"
        # card 917: saving a note no longer stops a FIX with no passed re-test, so the push must
        for qa in (f"QA: FAIL {old}", f"QA: PASS {old}", f"QA: FAIL {old}\n\n### Re-test at {sha}\nQA: FAIL\nRE-TEST {sha}: FAIL"):
            records(c, record_p=rec(qa, f"VERDICT: PASS {sha}").replace("## Result\n", f"## Result\n\nCOMMIT: {sha}\nFIX: B1.\n"))
            got = push(dry=False)
            assert stops(got, "STOP: no QA PASS") and run_git(o, "rev-parse", "main").strip()[:9] == old, ("card 917: pushed", qa, got)
        for failing in (rec(f"QA: PASS {sha}\nQA: FAIL {sha}", f"VERDICT: PASS {sha}"),
                        rec(f"QA: PASS {sha}", f"VERDICT: PASS {sha}\nVERDICT: FAIL {sha}"),
                        rec(f"QA: PASS {sha}\nQA: FAIL", f"VERDICT: PASS {sha}"),
                        rec(f"QA: FAIL\nRE-TEST {sha}: PASS", f"VERDICT: PASS {sha}"),
                        rec(f"QA: PASS {sha}", f"VERDICT: PASS for {old} only. It moved to {sha}, NOT covered."),
                        rec(f"QA: PASS {sha}", f"VERDICT: PASS. The base ({sha}) is open."),
                        f"## QA ({old} and {sha})\nPASS on one.\n## Audit ({sha})\nVERDICT: PASS\n",
                        f"## QA ({sha})\nFAIL: one bug.\n## Audit ({sha})\nVERDICT: PASS\n"):
            records(c, record_p=failing)
            assert stops(push()), ("PS57: this record does not pass the commit", failing)
        for late in (rec(f"QA: PASS {sha}", f"VERDICT: PASS {sha}\nRound 2 (auditor, second look): VERDICT: FAIL"),
                     rec(f"QA: PASS {sha}\nRound 2, after the fix: QA: FAIL\nRE-TEST {sha}: PASS", f"VERDICT: PASS {sha}")):
            records(c, record_p=late)
            assert stops(push()), "PS57: a later FAIL with words before it left an earlier PASS standing"
        audit = f"VERDICT: PASS {sha}"
        for late in (rec(f"QA: PASS {sha}, but on the second look QA: FAIL", audit),
                     rec(f"RE-TEST {sha}: PASS, but on the second look QA: FAIL", audit),
                     rec(f"QA: PASS {sha}; RE-TEST {sha}: FAIL", audit),
                     rec(f"QA: PASS {sha} (the VERDICT: FAIL above is fixed), then QA: FAIL", audit),
                     rec(f"QA: PASS {sha}", f"VERDICT: PASS {sha}, then VERDICT: FAIL"),
                     rec(f"QA: PASS {sha}\nThe 'QA: FAIL' case.", audit)):
            records(c, record_p=late)
            assert stops(push()), ("PS57: a later FAIL on a PASS line, or in single quotes, left the PASS standing", late)
        records(c, record_p=rec(f"QA: PASS {sha}, no \"QA: FAIL\" and no `RE-TEST {sha}: FAIL` left", audit + ", not `VERDICT: FAIL`"))
        assert ready(push()), "PS57: a FAIL in double quotes or backticks on a PASS line does not cancel it"
        records(c, record_p=rec(f"Round 1: QA: FAIL\nQA: PASS {sha}", f"VERDICT: PASS {sha}\nA `VERDICT: FAIL` and an \"earlier VERDICT: FAIL\" are quoted."))
        assert ready(push()), "PS57: an earlier or quoted FAIL does not cancel a PASS"
        records(c, record_p=rec(f"QA: PASS {sha}\nQA: FAIL {sha}\nQA: PASS {sha}", f"VERDICT: PASS {sha}"))
        assert ready(push()), "PS57: the latest verdict counts"
        records(c, record_p=rec("QA: FAIL", f"VERDICT: PASS {sha}"), record_q=good)
        assert ready(push()), "PS57: a record with a FAIL counts for nothing and does not stop another one"

        for bad in (rec(f"QA: FAIL {sha}", ""), rec("", f"VERDICT: FAIL {sha}"), rec(f"QA: FAIL {sha}\nQA: FAIL", ""),
                    rec(f"Round 2: QA: FAIL {sha}", ""), rec(f"QA: PASS {sha}, but then QA: FAIL", ""),
                    rec("", f"Round 2: VERDICT: FAIL {sha}"), f"## QA ({sha})\nFAIL: one bug.\n",
                    rec(f"QA: FAIL {sha}", f"VERDICT: PASS {sha}"), rec(f"RE-TEST after the fix: FAIL on {sha}", ""),
                    f"## QA\n### Re-test at {sha}\nRE-TEST {old}: FAIL\n"):
            for failing, passing in (("record_p", "record_q"), ("record_q", "record_p")):
                records(c, **{failing: bad, passing: good})
                got = push()
                assert stops(got) and f"/{failing.replace('_', '-')}.md" in got and f"/{passing.replace('_', '-')}.md" not in got, \
                    ("PS57: a FAIL naming the commit in one record did not stop a pass in another", failing, bad, got)
        got = push(anyway="ship it, the owner said")
        assert ready(got), "PS57: ship anyway pushes past a FAIL naming the commit"
        for cleared in (rec(f"QA: FAIL {sha}\nQA: PASS {sha}", ""), rec(f"QA: FAIL {old}", ""),
                        rec(f"Round 2: QA: FAIL {sha}\nQA: PASS {sha}", f"VERDICT: FAIL {sha}\nVERDICT: PASS {sha}")):
            records(c, record_p=good, record_q=cleared)
            assert ready(push()), ("PS57: a later PASS in the failing record, or a FAIL of another commit, still stops", cleared)

        # a FAIL counts for every id it opens with, and for its whole line when it opens with none; one it only mentions is not failed
        a1, b1, c1 = "aaaaaa1", "bbbbbb2", "cccccc3"
        rows = [(f"QA: FAIL {x}", want) for x, want in (
            (f"{a1} (compared with {b1})", {a1}), (f"{a1}. Same tree as {b1}.", {a1}), (f"`{a1}`, not {b1}", {a1}),
            (f"{a1} and {b1}", {a1, b1}), (f"{a1}, {b1} and {c1}: two bugs", {a1, b1, c1}), (f"`{a1}` and `{b1}`", {a1, b1}),
            (f"{a1} {b1}", {a1, b1}), (f"{a1} / {b1}", {a1, b1}), (f"{a1} & {b1}", {a1, b1}), (f"{a1} (server) {b1} (app)", {a1, b1}),
            (f"({a1}) {b1}", {a1, b1}), (f"on {a1}, after {b1}", {a1, b1}), (f"team {a1} and {b1}", {a1, b1}))]
        rows += [(f"### Round 2 at {c1}\nQA: FAIL {a1}, not {b1}", {a1, c1}),
                 (f"NOTE (after QA: FAIL {a1}): {b1} is dropped", {a1}), (f"Round 2: QA: FAIL {a1} and {b1}, not {c1}", {a1, b1}),
                 (f"Round 2: QA: FAIL `{a1}` {b1}", {a1, b1}), (f"Round 2 at {a1}: QA: FAIL, see {b1}", {a1, b1}),
                 (f"QA: PASS {a1}, but then QA: FAIL", {a1}), (f"QA: FAIL {a1}, then QA: FAIL on {b1}", {a1, b1}),
                 (f"RE-TEST {a1}: FAIL {b1}", {a1, b1}), (f"Then RE-TEST {a1}: FAIL {b1}", {a1, b1})]
        got = [{i for _, verdict, ids in record_verdicts(line, "qa-p.md") if verdict == "FAIL" for i in ids or ()} for line, _ in rows]
        bad = [(line, sorted(ids)) for (line, want), ids in zip(rows, got) if ids != want]
        assert not bad, ("the ids a FAIL counts for", bad)
        for line, stop in ((f"QA: FAIL {old} (compared with {sha})", False), (f"NOTE (after QA: FAIL {old}): {sha} is dropped", False),
                           (f"QA: FAIL {old} and {sha}", True), (f"QA: FAIL compared with {sha}", True)):
            records(c, record_p=good, record_q=rec(line, ""))
            got = push()
            assert stops(got) if stop else ready(got), ("a FAIL in another record that names the commit, or only mentions it", line, got)

        records(c, record_p=good)
        commit("design/d.md")
        commit(".handoff/n.md")
        assert ready(push()), "PS57: trailing records and design commits are skipped"
        commit("plugins/p/.claude-plugin/plugin.json")
        assert stops(push()), "PS57: plugin.json is code outside the team repo"
        got = push(anyway="ship it, the owner said")
        assert ready(got) and '"ship it, the owner said"' in got, "PS57: ship anyway prints the words and pushes"
        assert stops(push(anyway="  "), "STOP: --ship-anyway"), "PS57: ship anyway with no words stops"

        (c / ".claude-plugin").mkdir()
        (c / ".claude-plugin" / "marketplace.json").write_text("{}", encoding="utf-8")
        assert stops(push(), "STOP: a team repo push"), "PS57: a team push with no project folder stops"
        records(proj)
        assert stops(push(proj)), "PS57: a team push does not read its own records"
        records(proj, record_p=good)
        assert ready(push(proj)), "PS57: a team push reads the project's records and skips a version bump"
        commit("app.py")
        assert stops(push(proj)), "PS57: a newer code commit needs its own QA and audit"

        # a commit named only in a later "## Result (...)" block; the tip's verdicts are in a record of their own, so
        # the push reaches the check of the commits below the tip
        subprocess.run(g + ["push", "-q", "origin", "main"], check=True)
        first, tip = commit("app.py")[:9], commit("app.py")[:9]
        qa, audit = f"QA: PASS {tip}", f"VERDICT: PASS {tip}"
        tip_rec = f"## Result\n\nCOMMIT: {tip}\n\n## QA\n\n{qa}\n\n## Audit\n\n{audit}\n"
        head = "## Result\n\n## QA\n\n## Audit\n\n"
        later = f"{head}## Result (follow-up)\n\nCOMMIT: {first}\n\n## QA (follow-up)\n\n{qa}\n\n## Audit (follow-up)\n\n{audit}\n"
        records(proj, record_p=later, record_q=tip_rec)
        got = push(proj)
        assert ready(got), ("a commit named in a later Result block, with QA and audit, pushes", got)
        for bad in (later.replace(audit, ""),
                    later + f"\n## QA (round 3)\n\nQA: FAIL {first}\n",
                    f"{head}## Result (follow-up)\n\n## QA (follow-up)\n\nCOMMIT: {first}\n{qa}\n\n## Audit\n\n{audit}\n",
                    f"{head}## Result (follow-up)\n\n## Audit (follow-up)\n\nCOMMIT: {first}\n\n## QA\n\n{qa}\n\n## Audit\n\n{audit}\n"):
            records(proj, record_p=bad, record_q=tip_rec)
            got = push(proj)
            assert got.startswith("STOP: ") and first[:7] in got, ("the later-block commit must still stop", bad, got)

        # card 990: a saved chat repeats verdicts and is no record; the same words in a turn folder's file count
        chats, wrong = proj / ".handoff" / "conversations", []
        chats.mkdir()
        for case, chat, turn, want in (
                ("a FAIL of a lower commit in a chat", f"QA: FAIL {first}\n", {"record_p": later, "record_q": tip_rec}, "ready"),
                ("a FAIL of the tip in a chat", f"QA: FAIL {tip}\n", {"record_p": later, "record_q": tip_rec}, "ready"),
                ("a PASS only in a chat", f"{qa}\n", {"audit": f"{audit}\n"}, "STOP: no QA PASS naming"),
                ("a FAIL in a turn folder", "", {"record_p": later, "record_q": tip_rec, "qa_x": f"QA: FAIL {first}\n"}, "/t/qa-x.md")):
            (chats / "qa-x.md").write_text(chat, encoding="utf-8")
            records(proj, **turn)
            got = push(proj)
            if not (ready(got) if want == "ready" else got.startswith("STOP: ") and want in got):
                wrong.append(case)
        assert not wrong, f"card 990: {', '.join(wrong)}"


def ready_selftest(only=None) -> None:
    """PS61: only a passing dry run proves a commit Ready to push, and every code commit it ships is named by a passing
    record. Each case stands alone: ready_selftest("<name>") runs one."""
    import contextlib
    import io
    import tempfile

    @contextlib.contextmanager
    def world():
        with tempfile.TemporaryDirectory() as tmp:
            w = argparse.Namespace(tmp=Path(tmp), c=Path(tmp) / "c")
            o, c = w.tmp / "o.git", w.c
            subprocess.run(["git", "init", "-q", "--bare", str(o)], check=True)
            subprocess.run(["git", "init", "-q", str(c)], check=True)
            git = lambda *a: run_git(c, "-c", "user.name=t", "-c", "user.email=t@t", *a).strip()
            git("checkout", "-q", "-b", "main")
            git("remote", "add", "origin", str(o))

            def commit(name) -> str:
                (c / name).parent.mkdir(parents=True, exist_ok=True)
                with (c / name).open("a", encoding="utf-8") as f:
                    f.write("x\n")
                git("add", "-f", "--", name)
                git("commit", "-qm", "c")
                return git("rev-parse", "HEAD")

            def record(name, result="", qa="", audit="") -> None:
                (c / ".handoff" / "t").mkdir(parents=True, exist_ok=True)
                (c / ".handoff" / "t" / f"record-{name}.md").write_text(
                    f"## Owner words\n\n## Brief\n\n## Result\n\n{result}\n\n## QA\n\n{qa}\n\n## Audit\n\n{audit}\n",
                    encoding="utf-8")

            def passed(name, sha, result="") -> None:
                record(name, result, f"QA: PASS {sha[:9]}", f"VERDICT: PASS {sha[:9]}")

            def push(sha="HEAD", branch="main", anyway=None, dry=True) -> str:
                out = io.StringIO()
                try:
                    with contextlib.redirect_stdout(out):
                        push_checked(c, sha, branch, None, dry, None, anyway)
                except SystemExit as e:
                    return str(e)
                return out.getvalue()

            def records_commit(name) -> None:
                was = os.getcwd()
                os.chdir(w.c)
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        git_records_commit(argparse.Namespace(files=[f".handoff/t/record-{name}.md"], message="Team records",
                                                              trailer=""))
                finally:
                    os.chdir(was)

            ready_dir = c / ".git" / "claudia-ready"

            def stale(sha) -> None:  # a receipt an earlier run left behind (PS61)
                ready_dir.mkdir(exist_ok=True)
                (ready_dir / f"{sha}.json").write_text("{}", encoding="utf-8")

            w.git, w.commit, w.record, w.passed, w.push, w.stale = git, commit, record, passed, push, stale
            w.records_commit = records_commit
            w.receipts = lambda: sorted(f.stem for f in ready_dir.glob("*.json"))
            w.receipt = lambda sha: json.loads((ready_dir / f"{sha}.json").read_text(encoding="utf-8"))
            w.base = commit("a.txt")
            git("push", "-q", "origin", "main")
            yield w

    def proven(w):
        red, first = w.commit("test_a.py"), w.commit("a.py")
        w.commit(".handoff/n.md")
        w.commit("design/d.md")
        tip = w.commit("a.py")
        w.record("p", f"COMMIT: {red[:9]} red test\nCOMMIT: {first[:9]} first try",
                 f"QA: FAIL {first[:9]}\nQA: PASS {tip[:9]}", f"VERDICT: PASS {tip[:9]}")
        got = w.push()
        assert "ready: " in got, ("PS61: red-test and failed-round commits under a passing tip are allowed", got)
        assert w.receipts() == [tip], ("PS61: a passing dry run writes a receipt", w.receipts())
        said = w.push()
        assert "next: " in said and "ready-check" in said and tip[:7] in said.split("next: ")[1], ("card 887: what to do next", said)
        assert w.receipt(tip) == {"sha": tip, "branch": "main", "base": w.base}, ("PS61: what the receipt says", w.receipt(tip))

    def unnamed(w):
        other, tip = w.commit("other.py"), w.commit("a.py")
        w.passed("p", tip)
        w.stale(tip)
        got = w.push()
        assert got.startswith("STOP: ") and other[:7] in got, ("PS61: an unnamed commit under a passed tip stops the push", got)
        assert not w.receipts(), ("PS61: a stopped dry run leaves no receipt", w.receipts())

    def late_result(w):
        a1 = w.commit("a.py")
        a2 = w.commit("a.py")
        w.passed("a", a1, f"COMMIT: {a1[:9]}\nCOMMIT: {a2[:9]}")
        w.passed("b", w.commit("b.py"))
        got = w.push()
        assert got.startswith("STOP: ") and a2[:7] in got and a1[:7] not in got, \
            ("PS61: a commit added to Result after the PASS stops the dry run", got)

    def rebased(w):
        old = w.commit("a.py")
        w.git("commit", "-q", "--amend", "-m", "rebased")
        new = w.git("rev-parse", "HEAD")
        w.passed("a", old, f"COMMIT: {old[:9]}")
        w.passed("b", w.commit("b.py"))
        got = w.push()
        assert got.startswith("STOP: ") and new[:7] in got, ("PS61: a rebased copy needs its new id", got)
        w.passed("a", new, f"COMMIT: {new[:9]}")
        assert "ready: " in w.push(), "PS61: the new id is covered"

    def later_fail(w):
        a1, a2 = w.commit("a.py"), w.commit("a.py")
        tip = w.commit("b.py")
        w.passed("b", tip)
        verdicts = f"QA: PASS {a2[:9]}\nQA: FAIL"
        w.record("a", f"COMMIT: {a1[:9]}\nCOMMIT: {a2[:9]}", verdicts, f"VERDICT: PASS {a2[:9]}")
        got = w.push()
        assert got.startswith("STOP: ") and a1[:7] in got and a2[:7] in got, ("PS61: a later FAIL cancels the cover", got)
        w.record("a", f"COMMIT: {a1[:9]}\nCOMMIT: {a2[:9]}", verdicts + f"\nQA: PASS {a2[:9]}", f"VERDICT: PASS {a2[:9]}")
        assert "ready: " in w.push(), "PS61: a later standing PASS in the same record outweighs an older FAIL"

    def no_receipt(w):
        tip = w.commit("a.py")
        w.passed("p", tip)
        w.push()
        assert w.receipts() == [tip], ("PS61: a passing dry run writes a receipt", w.receipts())
        w.push(anyway="ship it, the owner said")
        assert not w.receipts(), "PS61: --ship-anyway writes none and leaves none"
        w.git("push", "-q", "origin", "origin/main:refs/heads/other")
        w.stale(tip)
        assert "ready: " in w.push(branch="other") and not w.receipts(), "PS61: only a push to main writes one"
        w.stale(tip)
        (w.c / ".handoff" / "t" / "record-p.md").unlink()
        assert w.push().startswith("STOP: ") and not w.receipts(), "PS61: a STOP leaves no receipt"
        w.stale(tip)
        assert w.push(anyway="   ").startswith("STOP: ") and not w.receipts(), "PS61: nor does any other STOP"

    def two(w):
        a = w.commit("a.py")
        w.passed("a", a)
        w.push()
        w.git("checkout", "-q", "-b", "side", w.base)
        b = w.commit("b.py")
        w.passed("b", b)
        w.push()
        assert w.receipts() == sorted([a, b]), ("PS61: two candidates keep two receipts", w.receipts())

    def page(w):
        tip = w.commit("a.py")
        w.stale(tip)
        words = w.tmp / "words.txt"
        words.write_text("", encoding="utf-8")
        (w.tmp / "claudia-sync-failed.txt").write_text("", encoding="utf-8")
        try:
            git_push_team(argparse.Namespace(repo=str(w.c), sha="HEAD", words=str(words), dry_run=True, project=None,
                                             records=None, ship_anyway=None))
            raise AssertionError("the page gate passed")
        except SystemExit as e:
            assert "sync stopped" in str(e), e
        assert not w.receipts(), "PS61: a page gate STOP removes the old receipt"

    def voided(w):
        a = w.commit("a.py")
        w.passed("p", a)
        w.push()
        assert w.receipts() == [a], ("PS61: a passing dry run writes a receipt", w.receipts())

        w.record("q", qa="no verdict here")
        w.records_commit("q")
        assert w.receipts() == [a], "PS61: a receipt that still passes stays"
        w.record("q", qa=f"QA: FAIL {a[:9]}")
        w.records_commit("q")
        assert not w.receipts(), "PS61: a records commit with a FAIL naming the commit removes its receipt"
        w.record("q", qa=f"QA: PASS {a[:9]}")
        w.push(a)
        w.git("push", "-q", "origin", "HEAD:main")
        w.record("r", qa="moved")
        w.records_commit("r")
        assert not w.receipts(), "PS61: a receipt on an older origin/main is removed"

    def voided_clone(w):  # the team clone's receipt is judged by the project's records (PS61)
        (w.c / ".claude-plugin").mkdir()
        (w.c / ".claude-plugin" / "marketplace.json").write_text("{}", encoding="utf-8")
        a = w.commit("a.py")
        proj = w.tmp / "proj"
        subprocess.run(["git", "init", "-q", str(proj)], check=True)
        (proj / "CLAUDE.md").write_text(f"- TEAM REPO CLONE: {w.c}\n", encoding="utf-8")
        (proj / ".handoff" / "t").mkdir(parents=True)
        rec = proj / ".handoff" / "t" / "record-p.md"
        rec.write_text(f"## QA\n\nQA: PASS {a[:9]}\n\n## Audit\n\nVERDICT: PASS {a[:9]}\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            push_checked(w.c, "HEAD", "main", None, True, str(proj))
        assert w.receipts() == [a], ("PS61: a team dry run writes a receipt in the clone", w.receipts())
        with contextlib.redirect_stdout(io.StringIO()):
            void_receipts(proj)
        assert w.receipts() == [a], "PS61: it stays while the project's records pass it"
        rec.write_text(rec.read_text(encoding="utf-8") + f"VERDICT: FAIL {a[:9]}\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            void_receipts(proj)
        assert not w.receipts(), "PS61: and goes when they no longer do"

    def records_only_push(w):  # --records shows QA and audit as --project does, but never updates the plugin
        (w.c / ".claude-plugin").mkdir()
        (w.c / ".claude-plugin" / "marketplace.json").write_text("{}", encoding="utf-8")
        proj, words, updated = w.tmp / "proj", w.tmp / "words.txt", []
        proj.mkdir()
        words.write_text("", encoding="utf-8")

        def push_team(option, *more) -> str:
            out, argv, real = io.StringIO(), sys.argv, plugin_update
            globals()["plugin_update"] = updated.append  # the real one would update this PC's plugin
            sys.argv = ["team.py", "git", "push-team", w.git("rev-parse", "HEAD"), "--repo", str(w.c), "--words", str(words),
                        option, str(proj), *more]
            try:
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    main()
            except SystemExit as e:
                return out.getvalue() + str(e)
            finally:
                sys.argv, globals()["plugin_update"] = argv, real
            return out.getvalue()

        for option, updates in (("--records", []), ("--project", [str(proj)])):
            tip = w.commit("a.py")
            (proj / ".handoff" / "t").mkdir(parents=True, exist_ok=True)
            rec = proj / ".handoff" / "t" / "record-p.md"
            rec.write_text("## QA\n\n## Audit\n", encoding="utf-8")
            got = push_team(option)
            assert "STOP: no QA PASS and no audit" in got and not updated, (option + " stops with no PASS in the records", got)
            rec.write_text(f"## QA\n\nQA: PASS {tip[:9]}\n\n## Audit\n\nVERDICT: PASS {tip[:9]}\n", encoding="utf-8")
            assert "ready: " in push_team(option, "--dry-run") and not updated, option + " passes a dry run and updates nothing"
            got = push_team(option)
            assert "pushed " in got and run_git(w.tmp / "o.git", "rev-parse", "main").strip() == tip, (option + " pushes", got)
            assert updated == updates, ("only --project updates the plugin", option, updated)

    def board(w):  # the writer here and the reader in hub.py agree on the receipt (PS61)
        hub = hub_module()
        tip = w.commit("a.py")
        w.passed("p", tip)

        def col() -> str:
            row = {"col": "ready", "tags": [], "stage": f"audit PASS {tip[:9]}"}
            hub.drop_pushed(str(w.c), [row])
            return row["col"]

        assert col() == "qa", "PS61: no dry run, not Ready to push"
        w.push()
        assert col() == "ready", "PS61: the receipt the dry run wrote makes the card Ready"
        w.git("checkout", "-q", "-b", "side", w.base)
        w.commit("b.py")
        w.git("push", "-q", "origin", "side:main")
        assert col() == "qa", "PS61: origin/main moved, so the card leaves Ready with no board edit"

    def side_branch(w):  # piece B branched off piece A before A's fix (PS61)
        a1 = w.commit("a.py")
        w.git("checkout", "-q", "-b", "piece-b")
        b1 = w.commit("b.py")
        w.git("checkout", "-q", "main")
        a2 = w.commit("a.py")
        w.record("a", f"COMMIT: {a1[:9]}\nCOMMIT: {a2[:9]}", f"QA: FAIL {a1[:9]}\nQA: PASS {a2[:9]}", f"VERDICT: PASS {a2[:9]}")
        w.passed("b", b1, f"COMMIT: {b1[:9]}")
        got = w.push(b1)
        assert got.startswith("STOP: ") and a1[:7] in got, \
            ("PS61: a PASS on a commit the pushed tip does not hold covers nothing in it", got)
        assert not w.receipts(), ("PS61: a stopped dry run leaves no receipt", w.receipts())
        assert "ready: " in w.push(a2), "PS61: piece A's own tip still covers its first commit"

    def mentioned(w):  # (PS61) an id beside the ones a record names is not named by it
        a1, b1 = w.commit("a.py"), w.commit("b.py")
        a, b = a1[:9], b1[:9]
        qa, audit = f"QA: PASS {b}", f"VERDICT: PASS {b}"
        forms = [(line, qa) for line in (
            f"COMMIT: {b} (base {a})", f"COMMIT: {b}, (base (was {a}) {a})", f"COMMIT: {b} Revert of {a}",
            f"COMMIT: {b}\nbuilds on {a}", f"COMMIT: {b}\n{a} is not in this piece", f"COMMIT: {b}, on top of {a}",
            f"COMMIT: {b}\nCommits not in this piece: {a}", f"COMMIT: {a}..{b}")]
        forms += [(f"COMMIT: {b}", f"QA: FAIL {b}, {a} is open\n{qa}"), (f"COMMIT: {b}", f"RE-TEST {b} (base {a}): PASS")]
        slipped = []
        for own in ("", f"QA: FAIL {a}"):
            w.record("a", f"COMMIT: {a}", own)
            for result, verdict in forms:
                w.record("b", result, verdict, audit)
                got = w.push()
                if not got.startswith("STOP: ") or a1[:7] not in got or w.receipts():
                    slipped.append((own, result, verdict))
        assert not slipped, ("PS61: a commit only mentioned by a passed record stops the push", slipped)

    def listed(w):  # (PS61) every id of the list that opens a COMMIT line is named
        a, b, c, d = (w.commit(n)[:9] for n in ("a.py", "b.py", "c.py", "d.py"))
        for line in (f"COMMIT: {a} (P1), {b} (P2, base (x)) and {c}; {d}", f"**COMMITS:** `{a}` + `{b}`, and {c}, {d} tail"):
            w.passed("p", w.git("rev-parse", "HEAD"), line)
            got = w.push()
            assert "ready: " in got, ("PS61: the ids that open a COMMIT line are named", line, got)

    def vetoed(w):  # (PS61) a FAIL naming a covered commit, in any record or audit file
        a, tip = w.commit("a.py")[:9], w.commit("b.py")
        w.passed("a", tip, f"COMMIT: {a}\nCOMMIT: {tip[:9]}")
        for name, kind in (("record-b", "QA"), ("audit-2", "VERDICT"), ("qa-0", "QA")):
            f = w.c / ".handoff" / "t" / f"{name}.md"
            head = "## QA\n\n" if name == "record-b" else ""
            for fail in (f"{kind}: FAIL {a}\n", f"Round 2: {kind}: FAIL {a}\n"):
                f.write_text(head + fail, encoding="utf-8")
                w.stale(tip)
                got = w.push()
                assert got.startswith("STOP: ") and a[:7] in got and f"/{name}.md" in got and "record-a.md" not in got, \
                    ("PS61: a FAIL naming a covered commit in another file stops the push, which names the file", fail, got)
                assert not w.receipts(), "PS61: and leaves no receipt"
                f.write_text(head + fail + f"{kind}: PASS {tip[:9]}\n", encoding="utf-8")
                got = w.push()
                assert "ready: " in got, ("PS61: that file's later PASS on a pushed commit that holds it clears it", fail, got)
            f.write_text(head + f"{kind}: FAIL\n", encoding="utf-8")
            assert "ready: " in w.push(), "PS61: a FAIL with no id acts in its own record only"
            f.unlink()

    def vetoed_later(w):  # (PS61) the same FAIL after the dry run
        a, tip = w.commit("a.py")[:9], w.commit("b.py")
        w.passed("a", tip, f"COMMIT: {a}\nCOMMIT: {tip[:9]}")
        w.push()
        assert w.receipts() == [tip], ("PS61: a passing dry run writes a receipt", w.receipts())
        w.record("b", qa=f"QA: FAIL {a}")
        w.records_commit("b")
        assert not w.receipts(), "PS61: a FAIL on a middle commit in another record removes the receipt"
        assert w.push(tip, dry=False).startswith("STOP: ") and w.git("ls-remote", "origin", "main").split()[0] == w.base, \
            "PS61: and the real push stops"
        w.record("b", qa=f"QA: FAIL {a}\nQA: PASS {tip[:9]}")
        w.records_commit("b")
        assert "ready: " in w.push(tip) and w.receipts() == [tip], "PS61: it is Ready again once that record passes"

    def unpushed_pass(w):  # (PS61) a PASS on a fix that is not in the push clears and covers nothing
        a, tip = w.commit("a.py")[:9], w.commit("b.py")
        w.git("checkout", "-q", "-b", "fix")
        fix = w.commit("a.py")[:9]
        w.git("checkout", "-q", "main")
        w.passed("b", tip)
        for retest in (f"QA: PASS {fix}", f"\nRE-TEST {fix} (base {a}): PASS"):
            w.record("a", f"COMMIT: {a}", f"QA: FAIL {a}\n" + retest, f"VERDICT: PASS {a}")
            assert w.push().startswith("STOP: "), ("PS61: the fix is not in the push", retest)
        w.record("a", f"COMMIT: {a}", f"RE-TEST {fix} (base {a}): PASS", f"VERDICT: PASS {a}")
        assert w.push().startswith("STOP: "), "PS61: a re-test of a commit not in the push is no pass for its base"

    def base_moves(w):  # (PS61) origin/main moves while the checks run
        tip = w.commit("a.py")
        w.passed("p", tip)
        w.git("checkout", "-q", "-b", "side", w.base)
        other = w.commit("b.py")
        w.git("checkout", "-q", "main")
        real = globals()["cover_gate"]

        def moving(*args):
            w.git("update-ref", "refs/remotes/origin/main", other)
            return real(*args)

        globals()["cover_gate"] = moving
        try:
            w.push()
        finally:
            globals()["cover_gate"] = real
        assert w.receipt(tip)["base"] == w.base, ("PS61: the receipt's base is the one the checks started from", w.receipt(tip))

    def unpushed_fail(w):  # (PS61) a follow-up that failed and is not pushed
        a1, a2, a3 = (w.commit("a.py") for _ in range(3))
        w.record("a", "\n".join(f"COMMIT: {x[:9]}" for x in (a1, a2, a3)), f"QA: PASS {a2[:9]}\nQA: FAIL {a3[:9]}",
                 f"VERDICT: PASS {a2[:9]}")
        got = w.push(a2)
        assert "ready: " in got, ("PS61: a FAIL on a commit that is not pushed does not stop the passed one before it", got)
        assert w.push(a3).startswith("STOP: ") and w.receipts() == [a2], "PS61: the failed one still stops"

    cases = (proven, unnamed, late_result, rebased, later_fail, no_receipt, two, page, voided, voided_clone,
             records_only_push, board, side_branch, mentioned, listed, vetoed, vetoed_later, unpushed_pass, base_moves, unpushed_fail)
    for case in cases:
        if only in (None, case.__name__):
            with world() as w:
                case(w)


def watched_selftest() -> None:
    """A watched fingerprint of the page's sync manifest passes only when proven (M0872)."""
    import secrets
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        app, team = Path(tmp) / "app-repo", Path(tmp) / "team"
        for r in (app, team):
            subprocess.run(["git", "init", "-q", str(r)], check=True)
        git = ["git", "-C", str(app), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false"]
        (app / "app").mkdir()
        body = f"export const v = '{secrets.token_hex(8)}';\n".encode()
        (app / "app/a.ts").write_bytes(body)
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-qm", "a"], check=True)
        commit, good = run_git(app, "rev-parse", "HEAD").strip(), hashlib.sha256(body).hexdigest()
        man = PAGE + "/sync-manifest.json"

        def stage(watched: dict, source: str = commit) -> None:
            (team / man).parent.mkdir(parents=True, exist_ok=True)
            (team / man).write_text(json.dumps({"sourceCommit": source, "watched": watched}, indent=1), encoding="utf-8")
            subprocess.run(["git", "-C", str(team), "add", "-A"], check=True)

        def stops(name: str, value: str, path: str = man, repo=team, project=app, at: str = "") -> bool:
            return shaped_secret(f'+  "{name}": "{value}",', path, repo, project, at=at)

        stage({"app/a.ts": good})
        assert not stops("app/a.ts", good), "M0872: the true line passes"
        wrong, key = secrets.token_hex(32), "AKIA" + secrets.token_hex(8).upper()
        assert stops("app/a.ts", good, PAGE + "/other.json"), "M0872: the same line in another file"
        assert stops("app/a.ts", good, project=None) and stops("app/a.ts", good, repo=None), "M0872: no app repo"
        assert stops("app/a.ts", wrong), "M0872: a value the manifest does not hold"
        for name, value in (("app/a.ts", wrong), ("app/none.ts", wrong), ("app/a.ts", key)):
            stage({name: value})
            assert stops(name, value), ("M0872: stops", name)
        stage({"app/a.ts": good}, secrets.token_hex(20))
        assert stops("app/a.ts", good), "M0872: an unknown source commit"


def secret_line_selftest() -> None:
    """Card 889: a secret-shape stop names the file and line numbers, and carries no repair and no line content."""
    import contextlib
    import io
    import tempfile
    kw, read = "pass" + "word", "process.env.DB_PASSWORD"  # built here, so no line of this file is a shape
    typed, mark, key = "zq-typed-1", "zqMarker", "S" + "K_" + "A" * 20
    shared = f"const {mark} = connect({{ host: process.env.DB_HOST, {kw}: {read}, x: true }});"
    lines = (shared, f"{kw}: {read} || '{typed}',", f"{kw}: {read} ?? '{typed}';", f"{kw} = '{typed}';",
             f"const pw = '{typed}', {kw} = {read};", f"{kw}: {read}, {kw}: '{typed}',", f"{kw}: {typed}, {kw}: {read},",
             f"{kw}: {read}, x, // {mark}", f"{'tok' + 'en'}: {read}, {mark}", f"{kw}: process.env.{key}, {mark}: 1",
             f"+  {kw}: {read}, {mark}", *(f"db({{ {v}, {kw}: {read} }});" for v in (f"user: {mark}", f"...{mark}", mark)))
    with tempfile.TemporaryDirectory() as tmp:
        r = Path(tmp)
        g = ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(g + ["init", "-q"], check=True)
        (r / "c.mts").write_text("const a = 1;\n" * 5, encoding="utf-8")
        subprocess.run(g + ["add", "."], check=True)
        subprocess.run(g + ["commit", "-qm", "init"], check=True)
        words = r / ".git" / "w.txt"
        words.write_text("zqbrand\n", encoding="utf-8")

        def clean(said: str) -> str:
            assert not any(w in said for w in (mark, typed, read, key)), "line printed"
            return said

        def commit(text, name="s.mts") -> str:
            (r / name).write_text(text, encoding="utf-8")
            said = io.StringIO()
            try:
                with contextlib.redirect_stdout(said):
                    git_commit_team(argparse.Namespace(repo=tmp, files=[name], message="m", bump=False,
                                                       words=str(words), trailer=""))
            except SystemExit:
                return clean(said.getvalue())
            raise AssertionError("a refused line was committed")

        def saved(text, name="check.mjs", *extra) -> list:
            f = r / ".handoff" / "t" / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
            subprocess.run(g + ["add", "-f", f".handoff/t/{name}", *extra], check=True)
            probs = commit_problems(r)
            subprocess.run(g + ["reset", "-q"], check=True)
            f.unlink()
            clean("\n".join(probs))
            return probs

        stop = "STOP: secret shape; nothing committed, files unstaged\n"
        for n, line in enumerate(lines):
            text = f"const a = 1;\n{line}\n"
            out = commit(text)
            assert out == stop + "s.mts: line 2\n", (n, "the commit stop is the file and line number only", out)
            for name in ("check.mjs", "note.md"):
                probs = saved(text, name)
                assert probs == [f"secret shape in .handoff/t/{name}: line 2"], (n, "a records stop", probs)
                assert stop_line(probs) == "STOP: do not commit; tell the owner", (n, "plain stop line")
        two = f"a\n{shared}\nb\n{lines[1]}\n"
        assert commit(two) == stop + "s.mts: line 2, 4\n", "every line is named"
        assert saved(two) == ["secret shape in .handoff/t/check.mjs: line 2, 4"], "every line is named"
        added = "const a = 1;\n" * 3 + shared + "\n" + "const a = 1;\n" * 2
        assert commit(added, "c.mts") == stop + "c.mts: line 4\n", "the number is the file's own line"
        out = commit(f"{shared}\n// zqbrand\n")
        assert out == "STOP: 1 private-word hit(s); secret shape; nothing committed, files unstaged\ns.mts: line 1\n", out
        (r / "out.txt").write_text("x\n", encoding="utf-8")
        probs = saved(shared + "\n", "check.mjs", "out.txt")
        assert probs == ["outside .handoff/: out.txt", "secret shape in .handoff/t/check.mjs: line 1"], probs


def git_selftest() -> None:
    watched_selftest()
    secret_line_selftest()
    import contextlib
    import io
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "x.md"
        sha = "a" * 40
        f.write_text("token = abc123abc123abc123abc123\ncommit " + sha + "\nplain\n", encoding="utf-8")
        assert redact_fixtures(f) == 2, "the value and an id nothing proves (card 871)"
        t = f.read_text(encoding="utf-8")
        assert "abc123abc123" not in t and sha not in t and "commit " + FIXTURE in t, "both gone, the git word kept"
        assert redact_fixtures(f) == 0, "second run changes nothing"
        f.write_text(sha + "\n", encoding="utf-8")
        assert redact_fixtures(f) == 1, "a bare id redacted, as the check flags it"
        shape = ("tok" + "en = " + "abc123" * 4).encode()  # built here: the commit guard refuses it spelled out
        png = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR\x89 " + shape + b"\n"
        f.write_bytes(png)
        assert redact_fixtures(f) == 0 and f.read_bytes() == png, "a screenshot was read as text or rewritten"
        f.write_bytes(b"caf\xe9\r\n" + shape + b"\r\n")
        assert redact_fixtures(f) == 1, "a text file with a stray byte was not redacted"
        got = f.read_bytes()
        assert got.startswith(b"caf\xe9\r\n") and got.endswith(b"\r\n") and b"\r\r" not in got and b"abc123" not in got, got
        f.write_bytes(b"a\0b\n" + shape + b"\n")
        assert redact_fixtures(f) == 1 and shape not in f.read_bytes(), "a text record with a NUL byte kept its value"
        f.write_bytes(b"Review: WEBP upload\n" + shape + b"\n")
        assert redact_fixtures(f) == 1, "text with WEBP at byte 8 was taken for a picture"
        riff = b"RIFF\0\0\0\0WEBP" + shape
        f.write_bytes(riff)
        assert redact_fixtures(f) == 0 and f.read_bytes() == riff, "a WEBP picture was rewritten"
        o, c = Path(tmp) / "o.git", Path(tmp) / "c"
        subprocess.run(["git", "init", "-q", "--bare", str(o)], check=True)
        subprocess.run(["git", "init", "-q", str(c)], check=True)
        g = ["git", "-C", str(c), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(g + ["checkout", "-q", "-b", "main"], check=True)
        subprocess.run(g + ["remote", "add", "origin", str(o)], check=True)
        (c / "plugins" / "p" / ".claude-plugin").mkdir(parents=True)
        (c / "plugins" / "p" / ".claude-plugin" / "plugin.json").write_text('{"version": "1.2.3"}', encoding="utf-8")
        subprocess.run(g + ["add", "."], check=True)
        subprocess.run(g + ["commit", "-qm", "init"], check=True)
        subprocess.run(g + ["push", "-q", "origin", "main"], capture_output=True, check=True)
        kw, read = "pass" + "word", "process.env.DB_PASSWORD"  # built here, as above
        py = 'os.getenv("DB_PW")'
        for ok in (f"    {kw}: {read},", f"const {kw} = {read};", f"  {kw}: {read}!,", f"export const DB_{kw.upper()} = {read};",
                   f"this.{kw} = {read};", f"{kw} = import.meta.env['VITE_KEY'];", f'    {kw}=os.environ["DB_PW"],',
                   f"    {kw}={py},", f'    {kw}=os.environ.get("DB_PW"),'):
            assert not shaped_secret("+" + ok), ("P116 passes", ok)
        typed = "zq-typed-1"
        for bad in (f"{kw}: {read} || '{typed}',", f"{kw}: {read} ?? '{typed}';", f"{kw}: {read} + '{typed}';",
                    f"{kw}: `${{{read}}}{typed}`,", f'{kw}: "{read}",', f"{kw}: {read}", f"{kw}: {read} ||",
                    f'{kw} = os.getenv("DB_PW", "{typed}"),', f'{kw} = os.environ.get("DB_PW") or "{typed}",',
                    f"    {kw}={py}", f"const pw = '{typed}', {kw} = {read};", f"db('{typed}', {{ {kw}: {read} }});",
                    f"{kw}: process.env.{'S' + 'K_' + 'A' * 20},", f"{kw}: process.env.{'A' * 40},",
                    f"{kw}: {typed}, {kw}: {read},", f"{kw}: {read}, {kw}: '{typed}',", f"{kw}: {typed},",
                    f"{'tok' + 'en'}: {read},"):
            assert shaped_secret("+" + bad), ("P116 stops", bad)
        tk, big = "tok" + "en", "Tok" + "en"  # P120: code values pass, typed values and key shapes still stop
        for ok in (f"const u = `?my{big}=${{encodeURIComponent(value)}}`;", f"get(`/f/${{n}}?my{big}=${{value}}`, opts)",
                   f"const q = `?{tk}=${{ID}}`;", f"const u = `?a=1&{tk}=${{row.id}}&b=2`;",
                   f"const s = shape({{ my{big}: v.text().max(64).optional() }}).check(data);", f"  {kw}: v.text().min(8),"):
            assert not shaped_secret("+" + ok), ("P120 passes", ok)
        keys = ("gh" + "p_" + "a1" * 10, "s" + "k_live_" + "a1" * 10, "AK" + "IA" + "A1B2" * 4, "ab" * 20,
                "ey" + "J" + "a" * 12 + "." + "b" * 12 + ".c")
        for key in keys:
            for line in (f"`?{tk}=${{{key}}}`;", f"{tk}: v.literal({key}),", f"{tk}: {key}.x(),"):
                assert shaped_secret("+" + line), ("P120 stops a key", line)
        for bad in (f"?my{big}={typed}", f"`?{tk}=${{f('{typed}')}}`;", f"{tk}=${{X:-{typed}}}",
                    f"`?{tk}=${{x||'{typed}'}}`;", f"`?{tk}=${{code}}{typed}`;", f"{tk}=${{USER}}#{typed}",
                    f'{tk}=${{USER}}"-{typed}"', f"{tk}=${{USER}},{typed}", f"{tk}=${{USER}};{typed}",
                    f"{tk}=${{USER}}){typed}", f"{tk}=${{USER}}&{typed}", f"`?{tk}=${{code}}&k={typed}`;",
                    f"`?{tk}=${{code}}`{typed}", f"API_{tk.upper()}=${{OTHER}}", f"{tk}: v.text().default('{typed}'),",
                    f"{tk}: v.literal('{typed}'),", f"{tk}: v.text()", f"{tk}: ab.cdefgh.ijklmn,",
                    f"{tk}: v.text(), {kw}: '{typed}',", f"{tk}: v.text(),{typed}", f"{tk}: a.b(123456789),"):
            assert shaped_secret("+" + bad), ("P120 stops", bad)
        sha = "ab12" * 10  # card 990: a full id in a link passes only when git proves it; built here, so this file holds no 40-hex
        real = run_git(c, "rev-parse", "HEAD").strip()
        link = "+# https://example.com/a/+/"
        for form in (link + "%s/f.cpp#61", "+https://example.com/%s/f", "+see [x](https://example.com/%s/f)",
                     "+**https://example.com/%s/f**"):
            assert shaped_secret(form % sha, "a.md", c), ("990: a made-up id in a link stops", form)
            assert not shaped_secret(form % real, "a.md", c), ("990: a real commit in a link passes", form)
        for bad in (f"{link}f?id={sha}/x", f"{link}f#{sha}/x", f"{link}id={sha}/x", f"{link}{sha}",
                    f"{link}f?u=https://e.io/{sha}/x", f"{link}f?u='https://e.io/{sha}/x",
                    f"{link}f?u=(https://e.io/{sha}/x)", f"{link}f#<https://e.io/{sha}/x",
                    f"+id=https://e.io/{sha}/x", f'+href="https://e.io/{sha}/x"', f"+https://u:{sha}/x@example.com",
                    f"{link}{sha}/f {tk}={typed}"):
            assert shaped_secret(bad), ("a code in a link stops", bad)
        # P196: a bare literal is no secret, nor in program source a call with no quoted text
        sc = "sec" + "ret"
        for path, ok in (("a.ts", f"const needs{big} = false;"), ("a.ts", f"  has{kw.title()}: false,"),
                         ("a.tsx", f"  {kw}: undefined,"), ("a.ts", f"  readonly needs{big}: false;  // off"),
                         ("a.ts", f"f({{ {kw}: false }});  // off"),
                         ("a.ts", f"    has{kw.title()}: false, items: [], accepted: true, lastId: null,"),
                         (".env", f"{tk.upper()}=false;"), ("a.py", f"{sc} = make_value()"),
                         ("a.py", f"{sc} = secrets.token_hex(32)  # fresh"),
                         ("a.ts", f"const {tk} = build(user.id, load(n));"), ("a.go", f"{tk} = wrap(seed).String()")):
            assert not shaped_secret("+" + ok, path), ("P196 passes", path, ok)
        for path, bad in (("a.ts", f"{kw}: '{typed}',"), (".env", f"DB_{kw.upper()}={typed}"),
                          ("a.py", f"{sc} = load('{typed}')"), ("a.ts", f"const {tk} = f(`{typed}`);"),
                          ("a.py", f"{kw} = 123456789"), ("a.py", f"{kw} = falsehood12"), (".env", f"{kw}=null{typed}"),
                          ("a.ts", f"{kw}: false{typed},"), (".env", f"{kw}=false,{typed}"), (".env", f"{kw}=false#{typed}"),
                          ("a.ts", f"{kw}: false||{typed};"), ("a.py", f"{sc} = make() or {typed}"),
                          ("a.py", f"{sc} = f({kw}={typed})"), (".env", f"{tk}=make_value()"), ("a.sh", f"{tk}=make_value()"),
                          ("a.yml", f"{tk}: make_value()"), ("notes.md", f"{tk} = make_value()"),
                          ("a.py", f"{tk} = {keys[0]}()"), ("a.py", f"{tk} = wrap({keys[3]})"),
                          (".env", f"{kw}=false,//{typed}"), (".env", f"{kw}=false;#{typed}")):
            assert shaped_secret("+" + bad, path), ("P196 stops", path, bad)
        made = "zq9x" + "Made7"  # a made-up value shaped like a name, so it reads as a call (P196)
        for path, bad in (("a.py", f"# {kw}: {made}(2024)"), ("a.ts", f"// {kw}: {made}(2024)"),
                          ("a.ts", f"  * {kw}: {made}(2024)"), ("a.py", f"x = 1  # old {kw}: {made}(2024)"),
                          ("a.ts", f"/* {kw}: {made}(2024)")):
            assert shaped_secret("+" + bad, path), ("qa-P196 B1: no call rule in a comment", path, bad)
        ak = "api" + "Key"  # qa-P196 B2: a "#" that is no comment mark in the file's language
        for path, ok in (("a.ts", f"this.#{ak} = loadKey();"), ("a.py", f"    self.{sc} = make_{sc}()"),
                         ("a.ts", f"export const {tk} = get();")):
            assert not shaped_secret("+" + ok, path), ("qa-P196 B2: a real call passes", path, ok)
        # qa-P196 B4: only an assignment that starts its line passes; the three mid-line call rows that passed before now stop
        for path, bad in (("a.ts", f"""s = s.replace(/'/g, ""); // the user's {kw}: {made}(2024)"""),
                          ("a.ts", f"""s = s.replace(/"/g, ''); // the "new" {kw}: {made}(2024)"""),
                          ("a.py", f"#{kw}: {made}(2024)"), ("a.ts", f"//{kw}: {made}(2024)"),
                          ("a.py", f'url = "http://h"; {sc} = make_{sc}()'), ("a.py", f'x = "#"; {sc} = make_{sc}()'),
                          ("a.ts", f'const u = "http://h", {tk} = get();'),
                          ("a.ts", f"// old {kw}: false, {typed}"), ("a.ts", f"  has{kw.title()}: false, {tk}: '{typed}',"),
                          ("a.ts", f"  {kw}: false, {tk}: {made}(2024),"), (".env", f"{kw}=false, {typed}"),
                          ("a.ts", f"{kw}: false,{typed}")):
            assert shaped_secret("+" + bad, path), ("qa-P196 B4: only at the line start", path, bad)
        for path, bad in (("a.py", f'# x = "a"; {kw} = {made}(2024)'), ("a.ts", f'// see "http://x" {kw}: {made}(2024)'),
                          ("a.ts", f"x = 1; // {kw}: {made}(2024)"), ("a.py", f"x = 1  # {kw}: {made}(2024)")):
            assert shaped_secret("+" + bad, path), ("qa-P196 B2: a commented call still stops", path, bad)
        # qa-P196 B6: a value after a line-start literal's comma or closing mark still stops
        for path, bad in (("a.py", f"{kw} = False, '{typed}'"), ("a.ts", f"  {kw}: false, '{typed}',"),
                          ("a.ts", f"  {kw}: false, {typed}"), ("a.ts", f"  {kw}: false) '{typed}'")):
            assert shaped_secret("+" + bad, path), ("qa-P196 B6: a value after the literal stops", path, bad)
        for path, ok in (("a.py", f"{kw} = None, other = 1"), ("a.ts", f"  {kw}: null }}, // off"),
                         ("a.ts", f"  has{kw.title()}: false, items: [], accepted: true, lastId: null,")):
            assert not shaped_secret("+" + ok, path), ("qa-P196 B6: nothing, a comment or a field may follow", path, ok)
        for path, bad in (("a.ts", f"  {kw}: false, /* old */ '{typed}',"), ("a.ts", f"  {kw}: false, /* off */")):
            assert shaped_secret("+" + bad, path), ("qa-P196 B7: a /* comment after the literal stops", path, bad)
        for path, bad in (("a.py", f"{kw} = load() // '{typed}'"), ("a.ts", f"  {kw}: false, #x '{typed}'"),
                          ("a.py", f"{kw} = False, // '{typed}'"), ("a.ts", f"const {tk} = build(seed) #x '{typed}'")):
            assert shaped_secret("+" + bad, path), ("audit-P196: the comment mark is the file's own", path, bad)
        for path, ok in (("a.py", f"{kw} = None,  # off"), ("a.ts", f"  {kw}: null, // off"), ("a.go", f"{tk} = wrap(seed) // new")):
            assert not shaped_secret("+" + ok, path), ("audit-P196: the file's own comment still passes", path, ok)
        # P201: in TypeScript a plain type name after the colon is no value
        for path, ok in (("a.ts", f"interface Pairing {{ id: string; {sc}: CryptoKey; seq: number }}"),
                         ("a.ts", f"const got = body as {{ pair: string; {sc}: string }};"),
                         ("a.tsx", f"  {kw}: string | null,"), ("a.ts", f"  {tk}: unknown")):
            assert not shaped_secret("+" + ok, path), ("P201 passes", path, ok)
        for path, bad in (("a.ts", f"  {sc}: '{typed}',"), ("a.ts", f"  {sc}: string{typed},"),
                          ("a.ts", f"  {sc}: string = '{typed}';"), ("a.ts", f"  {sc}: CryptoKey | {typed};"),
                          ("a.ts", f"  {sc}: string; {tk}: '{typed}' }}"),
                          (".env", f"{sc}: string;"), ("a.yml", f"{sc}: string"), ("notes.txt", f"{sc}: CryptoKey;")):
            assert shaped_secret("+" + bad, path), ("P201 stops", path, bad)
        # PS63: only a file hash line in the page's sync manifest passes. Messages name no line, so no hash is printed.
        man, h64, h40 = PAGE + "/sync-manifest.json", "ab12" * 16, "ab12" * 10
        for n, ok in enumerate((f'   "source": "{h64}"', f'   "clean": "{h64}"', f' "sourceCommit": "{h40}"')):
            for line in (ok, ok + ",", "+" + ok, "+" + ok + ", \r"):
                assert not shaped_secret(line, man), ("PS63 passes", n)
            for path in ("x/" + man, "sync-manifest.json", man + ".bak", ""):
                assert shaped_secret("+" + ok, path), ("PS63 stops another path", n, path)
        for n, bad in enumerate((f'"source": "{h64[1:]}",', f'"clean": "{h64}a",', f'"source": "{h40}",',
                                 f'"sourceCommit": "{h64}",', f'"sourceCommit": "{h40}a",',
                                 f'"source": "{h64.upper()}",', f'"sourceCommit": "{h40.upper()}",',
                                 f'"other": "{h64}",', f'"app/x.ts": "{h64}",', f'"{tk}": "{typed}",',
                                 f'"source": "{h64}-{typed}",', f'"source": "{h64}", "x": 1', f'"source": "{h64}" x',
                                 f'x "source": "{h64}",',
                                 *(f'"{k}": "{key}",' for k in ("source", "clean") for key in keys),
                                 *(f'"sourceCommit": "{key}",' for key in keys if key != "ab" * 20))):
            assert shaped_secret("+  " + bad, man), ("PS63 stops", n)
        # P124: in test files and task notes a made-up value passes; key formats and settings values still stop
        note = ".handoff/20260101-000000-a/result-P1.md"
        fake, real, inurl, quoted = f"{kw}: 'zq-made-up-1',", "zq-real-9x7", "zq-url-pw-3", "zq-php-pw-5"
        (c / ".env").write_text(f"PORT=3000\nDB_PW={real}  # local\nDB_URL=db://u:{inurl}@h/d\n", encoding="utf-8")
        (c / "s" / ".private").mkdir(parents=True)
        (c / "s" / ".private" / "c.php").write_text(f"<?php return ['db_{kw}_key' => '{quoted}'];\n", encoding="utf-8")
        for path in ("a.test.ts", "s/b.spec.jsx", "test_a.py", "s/a_test.go", note,
                     ".handoff/20260101-000000-a/sub/qa.md"):
            assert not shaped_secret(fake, path, c), ("P124 passes", path)
        for path in ("a.ts", "tests/a.ts", "docs/a.md", ".handoff/memory/a.md", ".handoff/conversations/a.md",
                     ".handoff/20260101-000000-a/answers.md", ".handoff/20260101-000000-a/a.txt", '"b/a.test.ts"', ""):
            assert shaped_secret(fake, path, c), ("P124 stops elsewhere", path)
        assert shaped_secret(fake, "a.test.ts"), "P124: with no repo given nothing is relaxed"
        spaced = "diff --git a/m y b/m y\n+++ b/my login.test.ts\t\n@@ -0 +1 @@\n+v\n"
        assert [n for n, _ in added_by_file(spaced)] == ["my login.test.ts"], "qa-P124 B6: a space in the name"
        (c / ".env.bom").write_bytes(b"\xef\xbb\xbfFIRST=zq-bom-pw-2\n")
        (c / ".env.wide").write_bytes("FIRST=zq-wide-pw-4\n".encode("utf-16"))
        (c / "s" / ".private" / "c.yml").write_text("db_pw: zq-yaml-pw-8\n", encoding="utf-8")
        settings_values.cache_clear()  # one run of the check reads the files once
        for value in ("zq-bom-pw-2", "zq-wide-pw-4", "zq-yaml-pw-8"):  # qa-P124 B1, B2
            assert shaped_secret(f"{kw}: '{value}',", "a.test.ts", c), ("P124: read from the settings files", value)
        r3 = Path(tmp) / "r3.md"
        r3.write_text(f"{'tok' + 'en'}: Bearer {real}\nplain {real}\n", encoding="utf-8")
        assert redact_fixtures(r3, {real}) == 2 and r3.read_text(encoding="utf-8").count(real) == 1, \
            "qa-P124 B3: the settings value goes with the shape, and only from that line"
        gkey, spaced_value = "AI" + "za" + "a1" * 18, "zqfirst7 two-words-7"
        r3.write_text(f"{'tok' + 'en'}: Bearer {gkey}\n{kw}: {spaced_value}\n", encoding="utf-8")
        redact_fixtures(r3, {spaced_value})
        left = r3.read_text(encoding="utf-8")
        assert gkey not in left and "two-words" not in left, "qa-P124 B9, B10: nothing of a key or value stays"
        r3.write_text(f"{kw}: zq-typed-value-4\n", encoding="utf-8")
        redact_fixtures(r3, {kw})  # qa-P124 B13: a setting whose value is the keyword itself
        assert "zq-typed-value-4" not in r3.read_text(encoding="utf-8"), "qa-P124 B13: the typed value goes too"
        (c / "s" / ".private" / "api.key").write_text("zqbarevalue\n", encoding="utf-8")
        (c / "s" / ".private" / "list.txt").write_text("# ids\nzq-bare-id-6\nreturn\n", encoding="utf-8")
        settings_values.cache_clear()
        for value in ("zqbarevalue", "zq-bare-id-6"):  # qa-P124 B11
            assert shaped_secret(f"{kw}: '{value}',", "a.test.ts", c), ("P124: a bare value is read", value)
        assert not shaped_secret(f"{kw}: 'return',", "a.test.ts", c), "P124: a bare word is no value"
        for value in (real, inurl, quoted):
            assert shaped_secret(f"{kw}: '{value}',", "a.test.ts", c), "P124: a settings value stops"
        assert not shaped_secret(f"{kw}: 'zq-3000-db_{kw}_key',", "a.test.ts", c), "P124: short values and keys do not stop"
        for key in keys + ("AI" + "za" + "a1" * 18, "GOC" + "SPX-" + "a1" * 10, "-----BEGIN " + "RSA PRIVATE KEY-----"):
            assert shaped_secret(f"{kw}: '{key}',", "a.test.ts", c), "P124: a key format stops"
        assert [n for n, _ in added_by_file("diff --git a/x b/x\n+++ b/x\n@@ -0 +1 @@\n+++ b/a.test.ts\n+v\n")] == ["x", "x"], \
            "P124: an added line cannot name a file"

        # card 723: the built page's two list files and packed script; messages give a case number, never the line
        dist = PAGE + "-dist/"
        js, sums, src = dist + "assets/hub-a.js", dist + "sha256.txt", dist + "source.txt"
        h64, h40, made = "ab12" * 16, "cd34" * 10, "zq-made-up-1"
        pr = Path(tmp) / "pr"
        (pr / ".handoff").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(pr)], check=True)
        short = lambda span: hashlib.sha256(span.encode()).hexdigest()[:32]
        listed, reviewed = c / (PAGE + "-reviewed.txt"), []

        def review(*spans: str) -> None:  # the list counts only as staged, so the test commits it
            reviewed.extend(short(x) for x in spans)
            listed.write_text("# reviewed\n" + "".join(f"{h}  # note\n" for h in reviewed), encoding="utf-8")
            subprocess.run(["git", "-C", str(c), "add", "--", str(listed)], check=True)
            subprocess.run(["git", "-C", str(c), "-c", "user.name=t", "-c", "user.email=t", "commit", "-qm", "list", "--allow-empty"], check=True)

        for rel, body in ((PAGE + "/a.ts", "export {};\n"), (dist + "assets/hub-a.js", "x=1\n")):
            (c / rel).parent.mkdir(parents=True, exist_ok=True)
            (c / rel).write_bytes(body.encode())
            subprocess.run(["git", "-C", str(c), "add", "--", rel], check=True)
        review()
        h40 = run_git(c, "rev-parse", "HEAD:" + PAGE).strip()
        good = hashlib.sha256(b"x=1\n").hexdigest()
        passing = [(f"{good}  assets/hub-a.js", sums), (h40, src)]
        for word in (kw, "pass" + "wd", "sec" + "ret", tk):
            passing += [(f"{word}:{made},", js), (f'{{"{word}":"{made}"}}', js)]
            review(f"{word}:{made},", f'{word}":"{made}"}}')
        for n, (ok, path) in enumerate(passing):
            for line in (ok, "+" + ok, "+" + ok + "\r"):
                assert not shaped_secret(line, path, c, pr), ("723 passes", n)
            assert shaped_secret("+" + ok, path), ("723 stops with no repo", n)
            others = {js: (PAGE + "/assets/hub-a.js", dist + "hub.html", dist + "assets/sub/x.js", dist + "assets/x.css", "x/" + js),
                      sums: (PAGE + "/sha256.txt", dist + "other.txt", dist + "sub/sha256.txt", "x/" + sums),
                      src: (PAGE + "/source.txt", dist + "other.txt", dist + "sha256.txt", "x/" + src)}
            for m, other in enumerate(others[path]):
                assert shaped_secret("+" + ok, other, c, pr), ("723 stops at a neighbouring path", n, m)
            if path == js:
                assert shaped_secret("+" + ok, path, c), ("723 stops with no project", n)
        api = "api" + "_key"
        shapes = keys + ("AI" + "za" + "a1" * 18, "GOC" + "SPX-" + "a1" * 10, "-----BEGIN " + "RSA PRIVATE KEY-----",
                         "AK" + "IA" + "A1" * 8, "ey" + "J" + "a1" * 6 + "." + "a1" * 6 + ".", "Bear" + "er " + "a1" * 10,
                         "https://u:" + "zq-link-6" + "@h/", h64, real, inurl)
        inside = [f'{w}:"{shape}",' for shape in shapes for w in (kw, tk)] + [f"x='{shape}';" for shape in shapes]
        inside += [f"{api}:{made},", f'"{api}":"{made}"', f'{tk}:{api}={made}', f'{kw}:x,git="{h40}",',
                   f'{tk}:x,u="https://h/c/{h40}",']
        for bad in inside:  # even a reviewed match leaves every other check on
            review(*(m[1] for m in BUILT_LOOSE.finditer(bad)))
        for n, bad in enumerate(inside):
            notes = []  # empty: another check stopped the line, not a match missing from the list
            assert shaped_secret("+" + bad, js, c, pr, notes) and not notes, ("723 still stops", n)
        for key in keys:
            (c / dist / "assets" / key).write_bytes(b"x=1\n")  # the fingerprint is true, only the name stops
            subprocess.run(["git", "-C", str(c), "add", "--", dist + "assets/" + key], check=True)
        review()
        for n, key in enumerate(keys):  # the rest of that line is checked as any line
            assert shaped_secret(f"+{good}  assets/{key}", sums, c, pr), ("723 a key in the path part", n)
        for n, bad in enumerate((f"{h64} assets/a.js", f"{h64.upper()}  assets/a.js", f"{h64}a  assets/a.js",
                                 f"x {h64}  assets/a.js", f"{h64}  {h64}")):
            assert shaped_secret("+" + bad, sums, c, pr), ("723 not a fingerprint line", n)
        for n, bad in enumerate((h40 + " x", "x " + h40, h40.upper(), h40 + "a", h64)):
            assert shaped_secret("+" + bad, src, c, pr), ("723 not a lone id", n)
        # a fingerprint is its staged file's, the source id the staged page's, and a loose match a reviewed one
        for n, bad in enumerate((("0" if good[0] != "0" else "1") + good[1:] + "  assets/hub-a.js", good + "  assets/none.js",
                                 good + "  assets/../assets/hub-a.js")):
            assert shaped_secret("+" + bad, sums, c, pr), ("723 a changed fingerprint line", n)
        assert shaped_secret("+" + ("0" if h40[0] != "0" else "1") + h40[1:], src, c, pr), "723 a wrong source id"
        late = f"{kw}:zq-late-match-2,"
        notes = []
        assert shaped_secret("+" + late, js, c, pr, notes) and notes == [f"{js} {short(late)}"], "723 an unreviewed match"
        listed.write_text(listed.read_text(encoding="utf-8") + short(late) + "\n", encoding="utf-8")
        assert shaped_secret("+" + late, js, c, pr), "723 a list entry that is not staged does not count"
        subprocess.run(["git", "-C", str(c), "checkout", "-q", "--", str(listed)], check=True)
        head = f"{kw}:{made},{tk}:"  # a reviewed match that ends at a second word, its value after the space
        review(head)
        assert shaped_secret(f"+{head} zq-tail-value-3", js, c, pr), "723 a value behind a reviewed match"

        # the project's settings: secret-named keys, web-address passwords and unnamed values stop, other values do not
        stop = [f"zq-proj-{i}-v" for i in range(8)]
        fine = ["zq-mode-word-1", "zq-host-name-2", "zq-other-value-3"]
        upper = (kw.upper(), "SEC" + "RET", "TOK" + "EN", "SALT")
        (pr / ".env").write_text(
            f"DB_{upper[0]}={stop[0]}\nAPP_{upper[1]}='{stop[1]}'  # local\nAPI_{upper[2]}={stop[2]}\nIP_{upper[3]}={stop[3]}\n"
            f"SIGN_KEY={stop[4]}\nLINK=db://u:{stop[5]}@h/d\nDB_PASS={stop[6]}\nMODE={fine[0]}\nSITE: \"{fine[1]}\",\n",
            encoding="utf-8")
        (pr / "settings.local.json").write_text(f'{{"allow": ["{stop[7]}"], "mode": "{fine[2]}"}}', encoding="utf-8")
        settings_values.cache_clear()
        for n, value in enumerate(stop):
            assert shaped_secret(f"+x=`{value}`;", js, c, pr), ("723 a project value stops", n)
        for n, value in enumerate(fine):
            assert not shaped_secret(f"+x=`{value}`;", js, c, pr), ("723 a harmless project value passes", n)
        (pr / ".handoff" / "private-words.txt").write_text("zqbrand\n", encoding="utf-8")
        built = c / (dist + "assets")
        for n, (value, refused) in enumerate(((stop[0], True), (fine[0], False))):
            (built / f"hub-{n}.js").write_text(f"x=`{value}`;{kw}:{made},\n", encoding="utf-8")
            try:
                git_commit_team(argparse.Namespace(repo=str(c), files=[f"{dist}assets/hub-{n}.js"], message="page", bump=False,
                                                   words=str(pr / ".handoff" / "private-words.txt"), trailer=""))
                got = False
            except SystemExit:
                got = True
            assert got == refused, ("723 the commit tool reads the project's settings", n)

        # card 620: a database host, user or name line is not read; passwords, two fields and URLs still are
        word, url = kw.upper(), "zq-db-url-6"
        host, user, name, pre = "zq-db-host-1", "zq-db-user-2", "zq-db-name-3", "zq-db-pre-4"
        both, one, two = "zq-db-both-5", "zq-db-two-7", "zq-db-two-8"
        (c / ".env.db").write_bytes(
            (f"DB_HOST={host}\r\nexport DB_USER='{user}'  # local\r\nDB_NAME: \"{name}\",\r\n"
             f"APP_DATABASE_USERNAME={pre}\r\nDB_USER={both}\r\nDB_{word}={both}\r\n"
             f"DB_USER='{one}', DB_{word}='{two}'\r\nDB_HOST=db://u:{url}@h\r\n").encode())
        settings_values.cache_clear()
        for value in (host, user, name, pre):
            for line in (f"{kw}: '{value}',", f"{kw} = {value}"):
                assert not shaped_secret(line, "a.test.ts", c), ("620: a database setting passes", line)
        for value in (both, one, two, url):
            assert shaped_secret(f"{kw}: '{value}',", "a.test.ts", c), ("620: still stops", value)

        words = Path(tmp) / "w.txt"
        words.write_text("secretbrand\n", encoding="utf-8")
        (c / "env.ts").write_text(f"    {kw}: {read},\n", encoding="utf-8")
        git_commit_team(argparse.Namespace(repo=str(c), files=["env.ts"], message="env", bump=False,
                                           words=str(words), trailer=""))
        assert "env.ts" in run_git(c, "ls-files"), "P116: a bare environment read is committed"
        ns = argparse.Namespace
        # P121: the repo's own list does not stop its commit; another list, the team repo and a secret still do
        own = c / ".handoff" / "private-words.txt"
        own.parent.mkdir()
        own.write_text("ownbrand\n", encoding="utf-8")

        def stopped(name: str, text: str, listed) -> bool:
            (c / name).write_text(text, encoding="utf-8")
            try:
                git_commit_team(ns(repo=str(c), files=[name], message="w", bump=False, words=str(listed), trailer=""))
            except SystemExit:
                return True
            return False

        assert not stopped("own.ts", "import x from '@ownbrand/shared';\n", own), "P121: own list commits"
        assert stopped("other.ts", "secretbrand\n", words), "P121: a list from elsewhere still stops"
        assert stopped("shape.ts", f"{kw} = '{typed}',\n", own), "P121: a secret still stops"
        assert not stopped("made.test.ts", f"{fake}\n", own), "P124: a made-up value in a test file is committed"
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            assert stopped("real.test.ts", f"{kw}: '{real}',\n", own), "P124: a settings value is not committed"
        assert "secret shape" in said.getvalue() and real not in said.getvalue(), "P124: the value is never printed"
        market = c / ".claude-plugin" / "marketplace.json"
        market.parent.mkdir(exist_ok=True)
        market.write_text("{}", encoding="utf-8")
        assert stopped("team.ts", "ownbrand\n", own), "P121: never in the team repo"
        deep = c / "deep"
        (deep / ".handoff").mkdir(parents=True)
        assert not own_list(deep, own), "P121: never in the team repo, from a subfolder either"
        market.unlink()
        assert own_list(deep, own), "P121: the root's list, from a subfolder too"
        assert not own_list(deep, deep / ".handoff" / "private-words.txt"), "P121: only the root's list"
        for name in ("other.ts", "shape.ts", "team.ts"):
            (c / name).unlink()
        (c / "a.txt").write_text("hello\n", encoding="utf-8")
        git_commit_team(ns(repo=str(c), files=["./a.txt"], message="add a", bump=True, words=str(words), trailer=""))
        (c / "sub").mkdir()
        (c / "sub" / "s.txt").write_text("s\n", encoding="utf-8")
        git_commit_team(ns(repo=str(c), files=["sub\\s.txt"], message="add s", bump=False, words=str(words), trailer=""))
        assert "sub/s.txt" in run_git(c, "ls-files"), "backslash path committed"
        named = "Co-Authored-By: Claude Some 1.2 <noreply@anthropic.com>"
        for n, (given, credit) in enumerate((([], "Co-Authored-By: Claude <noreply@anthropic.com>"), (["--trailer", named], named))):
            (c / "sub" / f"credit{n}.txt").write_text("x\n", encoding="utf-8")  # from the command line, where the default is (card 990)
            subprocess.run([sys.executable, "-I", os.path.abspath(__file__), "git", "commit-team", f"sub/credit{n}.txt", "--repo", str(c),
                            "-m", "credit", "--words", str(words), *given], cwd=c, capture_output=True, check=True)
            assert run_git(c, "log", "-1", "--format=%B").strip() == f"credit\n\n{credit}", ("990 credit line", given)
        before = (c / "plugins/p/.claude-plugin/plugin.json").read_text(encoding="utf-8")
        try:
            git_commit_team(ns(repo=str(c), files=["nope.txt"], message="x", bump=True, words=str(words), trailer=""))
            raise AssertionError("bad path committed")
        except SystemExit:
            pass
        assert (c / "plugins/p/.claude-plugin/plugin.json").read_text(encoding="utf-8") == before, "bad path: no bump"
        try:
            git_commit_team(ns(repo=str(c), files=["a.txt"], message="unchanged", bump=True, words=str(words), trailer=""))
            raise AssertionError("version-only commit made")
        except SystemExit as e:
            assert "only the version" in str(e), "P62: an unchanged file is a STOP"
        assert (c / "plugins/p/.claude-plugin/plugin.json").read_text(encoding="utf-8") == before, "P62: no bump"
        cwd = os.getcwd()
        os.chdir(c / "sub")
        try:
            (c / "sub" / "s.txt").write_text("s2\n", encoding="utf-8")
            git_commit_team(ns(repo=str(c), files=["s.txt"], message="s2", bump=False, words=str(words), trailer=""))
        finally:
            os.chdir(cwd)
        assert run_git(c, "log", "-1", "--format=%s").strip() == "s2", "cwd-relative path committed"
        assert '"1.2.4"' in (c / "plugins/p/.claude-plugin/plugin.json").read_text(encoding="utf-8"), "bumped"
        (c / "b.txt").write_text("our secretbrand here\n", encoding="utf-8")
        try:
            git_commit_team(ns(repo=str(c), files=["b.txt"], message="b", bump=False, words=str(words), trailer=""))
            raise AssertionError("private word committed")
        except SystemExit as e:
            assert e.code == 5, "private word stops the commit"
        subprocess.run(g + ["reset", "-q", "--", "b.txt"], check=True)
        (c / "a.txt").write_text("hello again\n", encoding="utf-8")
        subprocess.run(g + ["add", "b.txt"], check=True)
        try:
            git_commit_team(ns(repo=str(c), files=["a.txt"], message="a2", bump=False, words=str(words), trailer=""))
            raise AssertionError("other staged file committed")
        except SystemExit as e:
            assert "other staged" in str(e), "other staged file is a STOP"
        assert run_git(c, "diff", "--cached", "--name-only").split() == ["b.txt"], "given file not staged by a STOP"
        subprocess.run(g + ["reset", "-q", "--", "b.txt"], check=True)
        subprocess.run(g + ["checkout", "-q", "--", "a.txt"], check=True)
        def judged() -> None:  # PS57: records that pass QA and audit for HEAD
            head = run_git(c, "rev-parse", "HEAD").strip()
            (c / ".handoff" / "t").mkdir(parents=True, exist_ok=True)
            named = "".join(f"COMMIT: {x}\n" for x in run_git(c, "rev-list", "HEAD").split())  # PS61: the range's commits
            (c / ".handoff" / "t" / "record-p.md").write_text(
                f"## Result\n\n{named}\n## QA\n\nQA: PASS {head}\n\n## Audit\n\nVERDICT: PASS {head}\n", encoding="utf-8")

        judged()
        push_checked(c, "HEAD", "main", str(words), False, str(pr))  # card 871: the built page needs its project here too
        assert run_git(o, "rev-parse", "main").strip() == run_git(c, "rev-parse", "HEAD").strip(), "pushed"
        try:
            push_checked(c, "HEAD", "main", str(Path(tmp) / "none.txt"), True)
            raise AssertionError("missing words file passed")
        except SystemExit as e:
            assert "words file" in str(e), "missing words file is a STOP"
        # P122: the repo's own list does not stop its push; another list and the team repo still do
        (c / "p.txt").write_text("ownbrand secretbrand\n", encoding="utf-8")
        git_commit_team(ns(repo=str(c), files=["p.txt"], message="p", bump=False, words=str(own), trailer=""))
        judged()

        def pushes(listed) -> str:
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    push_checked(c, "HEAD", "main", str(listed), True)
            except SystemExit as e:
                assert "private-word" in str(e), e
                return ""
            return out.getvalue()

        assert "own word list not applied" in pushes(own), "P122: own list pushes, and says so"
        assert not pushes(words), "P122: a list from elsewhere still stops"
        market.write_text("{}", encoding="utf-8")
        assert not pushes(own), "P122: never in the team repo"
        market.unlink()
    guard_selftest()


def guard_selftest(only=None) -> None:
    """Card 871: what the secret check reads. Every value is made up and built here; a message never shows one."""
    import contextlib
    import io
    import tempfile
    kw, made = "pass" + "word", "zq-made-up-1"
    key = "gh" + "p_" + "a1" * 10
    google, client = "AI" + "za" + "a1" * 18, "GOC" + "SPX-" + "a1" * 10
    with tempfile.TemporaryDirectory() as tmp:
        o, c = Path(tmp) / "o.git", Path(tmp) / "c"
        subprocess.run(["git", "init", "-q", "--bare", str(o)], check=True)
        subprocess.run(["git", "init", "-q", str(c)], check=True)
        g = ["git", "-C", str(c), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(g + ["checkout", "-q", "-b", "main"], check=True)
        subprocess.run(g + ["remote", "add", "origin", str(o)], check=True)

        def commit(files: dict) -> str:  # plain git, so no check has seen it
            for name, body in files.items():
                (c / name).parent.mkdir(parents=True, exist_ok=True)
                (c / name).write_bytes(body.encode())
            subprocess.run(g + ["add", "-f", "--", *files], check=True, capture_output=True)
            subprocess.run(g + ["commit", "-qm", "c"], check=True)
            return run_git(c, "rev-parse", "HEAD").strip()

        def push(project=None) -> str:
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    push_checked(c, "HEAD", "main", None, True, project, "ship anyway")
            except SystemExit as e:
                return str(e)
            return out.getvalue()

        def refused(name: str, body: bytes) -> bool:
            (c / name).write_bytes(body)
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    git_commit_team(argparse.Namespace(repo=str(c), files=[name], message="m", bump=False, words=None, trailer=""))
            except SystemExit:
                assert "secret shape" in out.getvalue(), out.getvalue()
                (c / name).unlink()
                return True
            return False

        first = commit({"a.txt": "a\n", ".gitattributes": "* -text\n"})

        def formats() -> None:  # item 4
            for n, one in enumerate((google, client)):
                assert KEY_FORMAT.search(one), ("871 a key format", n)
                assert shaped_secret(f"+x = '{one}'", "a.ts"), ("871 a key format with no word before it", n)
            assert not KEY_FORMAT.search(f"{kw}: {made}"), "871 a made-up value is no key format"

        def line_ends() -> None:  # item 5
            for n, body in enumerate((f"x\r{key}\n", f"x\r\r\n{key}\r", f"\0x\n{key}\n", f"x\0\r{key}")):
                assert refused(f"k{n}.txt", body.encode()), ("871 a key after a lone carriage return or a NUL", n)
            assert refused("wide.txt", f"x\n{key}\n".encode("utf-16")), "871 a key in a UTF-16 file"
            assert refused("two.txt", ("ab" * 20 + "\rcommit\n").encode()), "871 an id is not excused by the next line"
            shot = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR\0" + b"ab" * 25 + b"\0x"
            assert not refused("shot.png", shot), "871 a screenshot with a colour profile id still passes"
            assert refused("key.png", shot + b"\n" + key.encode()), "871 a key in a picture"
            assert refused("notpic.bin", b"x\0" + b"ab" * 25), "871 a long hex run in another file with a NUL"
            assert refused("text.png", shot.replace(b"\0", b" ")), "871 a picture name or header alone excuses nothing"
            # git's own converter for a file type (Git for Windows has one for .docx and .pdf) is still read
            run_git(c, "config", "diff.zq.textconv", "f() { tr '#' '_' < \"$1\"; }; f")
            (c / ".git" / "info" / "attributes").write_text("*.zq diff=zq\n", encoding="utf-8")
            assert refused("doc.zq", key.replace("_", "#").encode()), "871 a converted file is read as git shows it"
            assert not refused("fine.txt", b"x\ry\r\n\0z\n"), "871 plain text with both still passes"
            (c / ".handoff" / "t").mkdir(parents=True, exist_ok=True)
            (c / ".handoff" / "t" / "n.md").write_bytes(f"\0x\r{key}\n".encode())
            subprocess.run(g + ["add", "-f", "--", ".handoff/t/n.md"], check=True)
            assert any("secret shape" in x for x in staged_problems(c)), "871 the records check reads them too"
            subprocess.run(g + ["reset", "-q"], check=True)
            (c / ".handoff" / "t" / "n.md").unlink()

        def encoded() -> None:  # item 3
            value, plain = "zq/real pw+9x7?", "zq-real-9x7"
            (c / ".env").write_text(f"DB_PW={value}\nAPP_PW={plain}\n", encoding="utf-8")
            settings_values.cache_clear()
            b64 = lambda x: base64.b64encode(x.encode()).decode()
            forms = [b64(value), b64(plain), base64.urlsafe_b64encode(value.encode()).decode(), quote(value, safe=""),
                     quote(value, safe="").lower(), quote(value, safe="/").replace("%20", "+"), quote(value, safe="/+?")]
            forms += [b64(before + v + after) for v in (value, plain) for before in ("", "u", "u:", "us:") for after in ("", "z", "zz")]
            for n, form in enumerate(forms):
                assert shaped_secret(f"{kw}: 'x-{form}',", "a.test.ts", c), ("871 a settings value in another form, test file", n)
                assert shaped_secret(f"+x=`{form}`;", PAGE + "-dist/assets/hub-a.js", c, c), ("871 the same, built page", n)
            for n, other in enumerate((made, "zq-fake-9x8", "u:zq-fake-9x8")):
                assert not shaped_secret(f"{kw}: 'x-{b64(other)}',", "a.test.ts", c), ("871 another value still passes", n)
            (c / ".env").unlink()
            settings_values.cache_clear()

        def outgoing() -> None:  # item 1
            def start() -> None:
                subprocess.run(g + ["reset", "-q", "--hard", first], check=True)
                subprocess.run(g + ["push", "-q", "-f", "origin", "main"], check=True, capture_output=True)

            start()
            commit({"b.txt": "plain\n"})
            assert "ready: " in push(), "871 a clean range pushes"
            bad = commit({"k.txt": key + "\n"})
            commit({"k.txt": "gone\n"})
            got = push()
            assert got.startswith("STOP: secret shape") and bad[:7] + " k.txt" in got and key not in got, \
                "871 added in one commit and taken out in the next"
            start()
            commit({"k.txt": f"x\r{key}\n"})
            assert push().startswith("STOP: secret shape"), "871 the push reads line ends as the commit does"
            # a merge: what a parent already holds is that parent's; what only the merge adds is read
            start()
            subprocess.run(g + ["checkout", "-q", "-b", "side"], check=True)
            commit({"s.txt": "s\n"})
            subprocess.run(g + ["checkout", "-q", "main"], check=True)
            commit({"m.txt": "m\n"})
            subprocess.run(g + ["merge", "-q", "--no-commit", "--no-ff", "side"], check=True, capture_output=True)
            subprocess.run(g + ["commit", "-qm", "merge"], check=True)
            assert "ready: " in push(), "871 a clean merge pushes"
            (c / "m.txt").write_text(key + "\n", encoding="utf-8")
            subprocess.run(g + ["commit", "-qam", "merge", "--amend"], check=True)
            assert push().startswith("STOP: secret shape"), "871 a line only the merge adds"
            # the built page's list and fingerprints are those of the commit that is read, never the index or the tip
            start()
            js, loose = PAGE + "-dist/assets/hub-a.js", f"{kw}:{made},"
            short = hashlib.sha256(loose.encode()).hexdigest()[:32]
            files = {PAGE + "/a.ts": "a\n", js: loose + "\n", PAGE + "-reviewed.txt": short + "\n",
                     PAGE + "-dist/sha256.txt": hashlib.sha256((loose + "\n").encode()).hexdigest() + "  assets/hub-a.js\n"}
            commit(files)
            commit({PAGE + "-dist/source.txt": run_git(c, "rev-parse", "HEAD:" + PAGE)})
            commit({PAGE + "/a.ts": "b\n", js: "x\n", PAGE + "-reviewed.txt": "# none\n"})
            assert "ready: " in push(str(c)), "871 a built page that was right in its own commit"
            assert push().startswith("STOP: secret shape"), "871 with no project no loose match passes"
            start()
            commit({**files, PAGE + "-reviewed.txt": "# none\n"})
            commit({PAGE + "-reviewed.txt": short + "\n"})
            assert push(str(c)).startswith("STOP: secret shape"), "871 a match reviewed only later"

        def colored() -> None:  # qa-871 B1: git set to color all its output, which puts a code before each "+"
            subprocess.run(g + ["reset", "-q", "--hard", first], check=True)
            subprocess.run(g + ["push", "-q", "-f", "origin", "main"], check=True, capture_output=True)
            words = Path(tmp) / "colored-words.txt"
            words.write_text("zqbrand\n", encoding="utf-8")

            def says(run) -> str:
                out = io.StringIO()
                try:
                    with contextlib.redirect_stdout(out):
                        run()
                except SystemExit as e:
                    return out.getvalue() + str(e)
                return out.getvalue()

            for setting in ("color.ui", "color.diff"):
                run_git(c, "config", setting, "always")
                missed = []
                if not refused("k.txt", key.encode()):
                    missed.append("key at commit")
                (c / "w.txt").write_text("zqbrand\n", encoding="utf-8")
                if "private-word hit(s)" not in says(lambda: git_commit_team(argparse.Namespace(
                        repo=str(c), files=["w.txt"], message="m", bump=False, words=str(words), trailer=""))):
                    missed.append("word at commit")
                subprocess.run(g + ["reset", "-q", "--hard", first], check=True)
                commit({"w.txt": "zqbrand\n"})
                if "private-word hit(s)" not in says(lambda: push_checked(c, "HEAD", "main", str(words), True, None, "ship anyway")):
                    missed.append("word at push")
                commit({"w.txt": "gone\n", "k.txt": key + "\n"})
                commit({"k.txt": "gone\n"})
                if not push().startswith("STOP: secret shape"):
                    missed.append("key at push")
                subprocess.run(g + ["reset", "-q", "--hard", first], check=True)
                note = c / ".handoff" / "t" / "result-P1.md"
                note.parent.mkdir(parents=True, exist_ok=True)
                note.write_text(f"## QA\n{key}\n", encoding="utf-8")
                (note.parent / "tasks.md").write_text("| 1 | P1 | QA open |\n", encoding="utf-8")
                subprocess.run(g + ["add", "-f", "--", ".handoff"], check=True, capture_output=True)
                had = len(WARNINGS)
                if not any("secret shape" in x for x in staged_problems(c)):
                    missed.append("key in records")
                if not any("still shows it open" in x for x in WARNINGS[had:]):
                    missed.append("records warning")
                del WARNINGS[had:]
                subprocess.run(g + ["reset", "-q", "--hard", first], check=True)
                run_git(c, "config", "--unset", setting)
                assert not missed, ("871 missed with git always in color", setting, missed)

        def commit_ids() -> None:  # a full id passes only when git proves it is a commit
            subprocess.run(g + ["reset", "-q", "--hard", first], check=True)
            subprocess.run(g + ["push", "-q", "-f", "origin", "main"], check=True, capture_output=True)
            fake = hashlib.sha1(b"zq-made-up").hexdigest()
            named = hashlib.sha1(b"zq-made-up-2").hexdigest()  # a branch, a tag and a replace ref carry this name
            for ref in ("heads", "tags", "replace"):
                run_git(c, "update-ref", f"refs/{ref}/{named}", first)
            run_git(c, "-c", "user.name=t", "-c", "user.email=t@t", "tag", "-a", "-m", "t", "zq-tag")
            tag, tree = (run_git(c, "rev-parse", x).strip() for x in ("refs/tags/zq-tag", "HEAD^{tree}"))
            blob = run_git(c, "rev-parse", "HEAD:a.txt").strip()
            # a commit only the remote holds: a partial clone must not fetch it to prove it
            far = run_git(o, "-c", "user.name=t", "-c", "user.email=t@t", "commit-tree", "-m", "far", tree).strip()
            run_git(o, "update-ref", "refs/heads/far", far)
            for k, v in (("extensions.partialClone", "origin"), ("remote.origin.promisor", "true"), ("core.repositoryFormatVersion", "1")):
                run_git(c, "config", k, v)
            pr, team = Path(tmp) / "ids-project", Path(tmp) / "ids-team"
            ids = {}
            for where, body in ((team, "team\n"), (pr, f"- TEAM REPO CLONE: {team.as_posix()}\n")):
                subprocess.run(["git", "init", "-q", str(where)], check=True)
                (where / "CLAUDE.md").write_text(body, encoding="utf-8")
                run_git(where, "add", "CLAUDE.md")
                run_git(where, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", where.name)
                ids[where] = run_git(where, "rev-parse", "HEAD").strip()
            stop = {"made up": f"git push: ls-remote {fake}", "ref name": f"push {named}", "sk": f"commit sk-{fake}",
                    "halves": f"commit {fake}-{fake}", "tree": f"commit {tree}", "blob": f"commit {blob}", "tag": f"commit {tag}",
                    "upper": f"commit {first.upper()}", "longer": f"commit {first}a", "word": f"commit {'tok' + 'en'} = {first}",
                    "key beside": f"commit {first} {key}", "sk real": f"commit sk-{first}", "bearer": f"commit {'Bear' + 'er'} {first}",
                    "second id": f"commit {first} {fake}", "remote only": f"commit {far}"}
            wrong = [n for n, x in stop.items() if not shaped_secret("+" + x, "a.md", c, pr)]
            wrong += [f"no proof: {n}" for n, where in (("no repo", None), ("not a repo", Path(tmp)), ("no folder", Path(tmp) / "none"))
                      if not shaped_secret(f"+commit {first}", "a.md", where)]
            wrong += [f"stopped: {n}" for n, one in (("own", first), ("project", ids[pr]), ("team clone", ids[team]))
                      if shaped_secret(f"+x {one}", "a.md", c, pr)]
            f = Path(tmp) / "ids.md"
            f.write_text(f"x {ids[pr]}\nx {ids[team]}\npush {fake}\n{'tok' + 'en'} = {ids[pr]}\n", encoding="utf-8")
            try:
                redact_fixtures(f, (), pr)
            except TypeError:
                wrong.append("redact takes no repo")
            if f.read_text(encoding="utf-8") != f"x {ids[pr]}\nx {ids[team]}\npush {FIXTURE}\n{FIXTURE}\n":
                wrong.append("redact")
            if not refused("ids.txt", f"push {fake}\n".encode()):
                wrong.append("commit-team")
            subprocess.run(g + ["reset", "-q", "--hard", first], check=True)
            commit({"ids.txt": f"x {first}\n"})
            if "ready: " not in push():
                wrong.append("push of a real id")
            commit({"ids.txt": f"push {fake}\n"})
            commit({"ids.txt": "gone\n"})
            got = push()
            if not got.startswith("STOP: secret shape") or fake in got:
                wrong.append("push, added then removed")
            # audit-871 T1: a real id as a secret word's value stops where a made-up value may stand, and in the forms
            # that read as code or as a typed value elsewhere; a bare one beside a made-up value still passes
            tk, note = "tok" + "en", ".handoff/20260101-000000-a/result-P1.md"
            value = {"plain": f"{tk} = {first}", "quoted": f"{kw}: '{first}',", "json": f'"{tk}": "{first}"',
                     "typed": f"{tk}: string = '{first}'", "short type": f'{tk}: str = "{first}"', "text": f"{tk} = 'a b {first}'",
                     "arrow": f"'{tk}' => '{first}'", "compared": f"{tk} !== '{first}'", "bearer": f"{'Bear' + 'er'} {first}",
                     "both": f"{tk}: {'Bear' + 'er'} {first}", "address": f"db://u:{first}@h/d", "call": f"{tk} = f({first})",
                     "second argument": f"{tk} = f(a, {first})", "chain": f"{tk} = abc.f({first}).g()", "hole": f"`x?{tk}=${{{first}}}`"}
            bare = {"bare": f"x {first}", "before": f"x {first} {kw}: '{made}'", "after": f"{kw}: '{made}', x {first}"}
            for path in ("a.test.ts", note, "a.ts"):
                wrong += [f"{path}: {n}" for n, x in value.items() if not shaped_secret("+" + x, path, c, pr)]
                wrong += [f"{path}: stopped {n}" for n, x in bare.items() if path != "a.ts" and shaped_secret("+" + x, path, c, pr)]
            for path in ("a.test.ts", note):
                subprocess.run(g + ["reset", "-q", "--hard", first], check=True)
                (c / path).parent.mkdir(parents=True, exist_ok=True)
                if not refused(path, value["plain"].encode()):
                    wrong.append(f"commit-team, {path}")
                subprocess.run(g + ["reset", "-q", "--hard", first], check=True)
                commit({path: bare["before"] + "\n"})
                if "ready: " not in push():
                    wrong.append(f"push of a bare id, {path}")
                commit({path: value["plain"] + "\n"})
                if not push().startswith("STOP: secret shape"):
                    wrong.append(f"push, {path}")
            subprocess.run(g + ["reset", "-q", "--hard", first], check=True)
            (c / note).parent.mkdir(parents=True, exist_ok=True)
            (c / note).write_text(f"{bare['bare']}\n{value['plain']}\n", encoding="utf-8")
            subprocess.run(g + ["add", "-f", "--", note], check=True, capture_output=True)
            if not any("secret shape" in x for x in staged_problems(c)):
                wrong.append("records save")
            redact_fixtures(c / note, (), c)
            if (c / note).read_text(encoding="utf-8") != f"{bare['bare']}\n{FIXTURE}\n":
                wrong.append("records save, placeholder")
            subprocess.run(g + ["reset", "-q", "--hard", first], check=True)
            assert not wrong, ("871 commit ids", wrong)

        def checked_list() -> None:  # card 990: a harmless line passes once QA and the auditor both marked its fingerprint
            words = Path(tmp) / "listed" / ".handoff" / "private-words.txt"
            home, away, rel = words.parent.parent, Path(tmp) / "listed-copy", ".handoff/checked-lines.txt"
            words.parent.mkdir(parents=True)
            words.write_text("zqbrand\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q", "-b", "main", str(home)], check=True)
            mark = lambda path, text: hashlib.sha256(f"{path}\0{text}".encode()).hexdigest()[:32]
            show = lambda where: lambda text: subprocess.run(["git", "-C", str(where), *text], check=True, capture_output=True)

            def listing(*rows: str, where: Path = home, step: str = "commit") -> None:
                (where / rel).parent.mkdir(exist_ok=True)
                (where / rel).write_text("# read by both\n" + "".join(f"{x}\n" for x in rows), encoding="utf-8")
                if step != "write":
                    show(where)(["add", "-f", "--", rel])
                if step == "commit":
                    show(where)(["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "list", "--allow-empty"])

            def saves(path: str, text: str, project=home) -> tuple:
                """(passes, what the stops said): commit-team and the push must agree on the line."""
                subprocess.run(g + ["reset", "-q", "--hard", first], check=True)
                (c / path).parent.mkdir(parents=True, exist_ok=True)
                (c / path).write_bytes(f"x\n{text}\n".encode())
                out, by = io.StringIO(), project and str(project / ".handoff" / "private-words.txt")
                try:
                    with contextlib.redirect_stdout(out):
                        git_commit_team(argparse.Namespace(repo=str(c), files=[path], message="m", bump=False, words=by, trailer=""))
                    passed = True
                except SystemExit:
                    passed = False
                subprocess.run(g + ["reset", "-q", "--hard", first], check=True)
                commit({path: f"x\n{text}\n"})
                pushed = push(project and str(project))
                assert passed == ("ready: " in pushed), ("990 the commit and the push differ", path)
                assert passed or "secret shape" in out.getvalue() and pushed.startswith("STOP: secret shape"), "990 another stop"
                said = out.getvalue() + pushed
                assert text not in said and made not in said, "990 a stop shows the line"
                subprocess.run(g + ["reset", "-q", "--hard", first], check=True)
                return passed, said

            subprocess.run(g + ["reset", "-q", "--hard", first], check=True)
            subprocess.run(g + ["push", "-q", "-f", "origin", "main"], check=True, capture_output=True)
            src, line = "s/my page.ts", f'const {kw} = "{made}";'
            entry = f"{mark(src, line)} {src}"
            show(home)(["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "start", "--allow-empty"])
            passed, said = saves(src, line)  # no list yet: how a first entry is made
            assert not passed and said.count(mark(src, line)) == 2 and said.count(f"{src}, line 2") == 2, \
                "990 both stops name the file, the line number and the fingerprint"
            listing(f"{entry} QA AUDIT  # read")
            assert saves(src, line)[0], "990 a line with both marks passes"
            for n, (path, text) in enumerate(((src, line.replace("-1", "-2")), (src, line + " "), (src, "+" + line), ("s/other.ts", line),
                                              ("s/my page.tsx", line), ("s/my page.md", line), ("s/my page.yml", line))):
                marks = []
                assert shaped_secret(text, path, c, home, text=text, marks=marks), ("990 another line or file stops", n)
                assert marks == ([mark(path, text)] if path[-3:] in (".ts", "tsx") else []), ("990 only program source gets a fingerprint", n)
            assert not saves(src, line.replace("-1", "-2"))[0], "990 one letter changed"
            passed, said = saves(src, line, None)
            assert not passed and "fingerprint" not in said, "990 with no project it stops as before"
            assert shaped_secret(line, src, c, Path(tmp), text=line), "990 a project folder git does not know"
            assert shaped_secret(line, src, None, home, text=line) and shaped_secret(line, src, c, home), "990 nothing to go by"
            for n, row in enumerate((f"{entry} QA", f"{entry} AUDIT", entry, f"{entry} QA QA", f"# {entry} QA AUDIT", f"{entry} QA # AUDIT",
                                     f"{mark(src, line)} s/other.ts QA AUDIT", f"{mark(src, line)[:31]} {src} QA AUDIT", mark(src, line))):
                listing(row)
                assert shaped_secret(line, src, c, home, text=line), ("990 an entry that is not whole", n)
            listing(f"{entry} QA")
            assert not saves(src, line)[0], "990 one mark is not enough"
            # only what the project's main checkout has committed counts
            for step in ("write", "add"):
                listing(f"{entry} QA AUDIT", step=step)
                assert not saves(src, line)[0], ("990 an entry not committed yet", step)
            show(home)(["reset", "-q", "--hard"])
            show(home)(["worktree", "add", "-q", "-b", "aside", str(away)])
            listing(f"{entry} QA AUDIT", where=away)
            (away / ".handoff" / "private-words.txt").write_text("zqbrand\n", encoding="utf-8")
            assert not saves(src, line)[0] and not saves(src, line, away)[0], "990 a work copy cannot approve its own line"
            theirs, ours = (run_git(home, "rev-parse", f"{x}:{rel}").strip() for x in ("aside", "main"))
            show(home)(["replace", ours, theirs])
            assert not saves(src, line)[0], "990 a replace ref cannot stand in for the list"
            show(home)(["replace", "-d", ours])
            commit({rel: f"{entry} QA AUDIT\n", src: line + "\n"})
            assert push(str(home)).startswith("STOP: secret shape"), "990 a list in the pushed commits themselves"
            listing(f"{entry} QA AUDIT")
            assert saves(src, line)[0] and saves(src, line, away)[0], "990 the main checkout's list counts from a work copy too"

            def helper(*rows: str) -> tuple:  # a commit in a linked work copy with no words file; its own branch holds a full entry
                listing(*rows)
                (away / "s").mkdir(exist_ok=True)
                (away / src).write_text(line + "\n", encoding="utf-8")
                head, out = run_git(away, "rev-parse", "HEAD"), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.suppress(SystemExit):
                    git_commit_team(argparse.Namespace(repo=str(away), files=[src], message="m", bump=False, words=None, trailer=""))
                made_one = run_git(away, "rev-parse", "HEAD") != head
                if made_one:
                    show(away)(["reset", "-q", "--hard", "HEAD~1"])
                return made_one, out.getvalue()

            saved, said = helper(f"{entry} QA")
            assert not saved and mark(src, line) in said, "990 a work copy with no words file: one mark stops"
            assert helper(f"{entry} QA AUDIT")[0], "990 a work copy with no words file finds the main checkout's list"
            (away / ".claude-plugin").mkdir()
            (away / ".claude-plugin" / "marketplace.json").write_text("{}", encoding="utf-8")
            saved, said = helper(f"{entry} QA AUDIT")
            assert not saved and "secret shape" in said and "fingerprint" not in said, "990 the team repo names no project by itself"
            shutil.rmtree(away / ".claude-plugin")
            # these stop, listed or not, and get no fingerprint
            value, other, plain = "zq/real pw+9x7?", "zq-real-9x7", "zqplainmode"
            (c / ".env").write_text(f"DB_PW={value}\n", encoding="utf-8")
            (home / ".env").write_text(f"APP_PW={other}\nMODE={plain}\n", encoding="utf-8")
            settings_values.cache_clear()
            b64 = lambda x: base64.b64encode(x.encode()).decode()
            holds = [*(f"x('{k}')" for k in (key, google, client, "ab" * 20, first, "AK" + "IA" + "A1" * 8)),
                     *(f"x('{f(v)}')" for v in (value, other) for f in (str, b64, lambda v: b64("u:" + v), lambda v: quote(v, safe=""))),
                     f"x('{plain}')", f"x('{'Bear' + 'er'} {'a1' * 10}')", f"x('https://u:{'zq-link-6'}@h/')", f"x('db://:{'zq-link-6'}@h/')",
                     f"x('https://h/{first}/x')", f"x('\0{key}')", f"x('{chr(0).join(key)}')"]
            rows = [f"{entry} QA AUDIT"]
            for n, more in enumerate(holds):
                rows += [f"{mark(src, x)} {src} QA AUDIT" for x in (f"{line} {more}", f"{line} {more}".replace("\0", ""))]
            listing(*rows)
            for n, more in enumerate(holds):
                for text in (f"{line} {more}", f"{line} {more}".replace("\0", "")):
                    marks = []
                    assert shaped_secret(text, src, c, home, text=text, marks=marks) and not marks, ("990 always stops, with no fingerprint", n)
            for n in (0, 6, 10):  # a key format, a value of the repo's settings and one of the project's, through both checks
                passed, said = saves(src, f"{line} {holds[n]}")
                assert not passed and "fingerprint" not in said and holds[n] not in said, ("990 both stops stay plain", n)
            broken = line + " // \ufffd"
            listing(f"{mark(src, broken)} {src} QA AUDIT")
            assert not saves(src, broken)[0], "990 text git cannot decode has no exact line"
            assert not shaped_secret(f"+x {first}", src, c, home, text=f"x {first}"), "990 a proven commit id alone still passes"
            (c / ".env").unlink()
            (home / ".env").unlink()
            settings_values.cache_clear()
            # QA's findings on the first round; `wrong` names every case that is not right
            far, wrong = Path(tmp) / "listed.git", []
            subprocess.run(["git", "init", "-q", "--bare", str(far)], check=True)
            listing()
            show(home)(["remote", "add", "origin", str(far)])
            show(home)(["push", "-q", "origin", "main"])

            def told(run, **more) -> str:
                out = io.StringIO()
                try:
                    with contextlib.redirect_stdout(out):
                        run(argparse.Namespace(**more))
                except SystemExit as e:
                    return f"{out.getvalue()} refused {e}"
                return out.getvalue()

            save = lambda where, name, by=None: told(git_commit_team, repo=str(where), files=[name], message="m", bump=False, words=by, trailer="")
            sends = lambda where, by=None: told(git_push_project, repo=str(where), branch="main", sha=None, words=by, dry_run=True, ship_anyway="ship anyway")
            twin = Path(tmp) / "listed-twin"  # B1: a plain clone is its own main checkout, so it must name the project
            subprocess.run(["git", "clone", "-q", "-b", "main", str(far), str(twin)], check=True, capture_output=True)
            (twin / "s").mkdir()
            (twin / src).write_text(line + "\n", encoding="utf-8")
            said = save(twin, src)
            if "secret shape" not in said or "fingerprint" in said:
                wrong.append("B1 the first stop")
            listing(f"{entry} QA AUDIT", where=twin)
            if "secret shape" not in save(twin, src):
                wrong.append("B1 the clone approves its own save")
            if mark(src, line) not in save(twin, src, str(words)):
                wrong.append("B1 the project named: its list, not the clone's")
            show(twin)(["add", "--", src])
            show(twin)(["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "line", "--allow-empty"])
            for by in (None, str(words)):
                if "STOP: secret shape" not in sends(twin, by):
                    wrong.append(f"B1 the push takes the list it carries, project named: {bool(by)}")
            third = Path(tmp) / "listed-third"  # B5: linked to that clone, it may save there, but its push must name the project
            show(twin)(["worktree", "add", "-q", "-b", "third", str(third)])
            for by in (None, str(words)):
                if "STOP: secret shape" not in (said := sends(third, by)) or not by and "fingerprint" in said:
                    wrong.append(f"B5 a work copy of the clone pushes, project named: {bool(by)}")
            quoted, slashed, dollar = 'zq"real"9x7', "zq\\real\\9x7", "zq$real9x7"
            (home / ".env").write_text(f"A_PW={quoted}\nB_PW={slashed}\nC_PW={dollar}\n", encoding="utf-8")
            settings_values.cache_clear()
            escaped = lambda v: "".join(f"\\{x}" if x in '"\\' else x for x in v)
            coded = lambda form: "".join(form(x) if x in '"\\' else x for x in quoted)
            for name, held in (("B2 a quote", escaped(quoted)), ("B2 a backslash", escaped(slashed)), ("B2 hex", coded(lambda x: f"\\x{ord(x):02x}")),
                               ("B2 an HTML entity", coded(lambda x: "&quot;")), ("B2 an HTML number", coded(lambda x: f"&#{ord(x)};")),
                               ("B2 a quoted dollar", dollar.replace("$", "${'$'}")), ("B2 a dollar", dollar),
                               ("B4 an @ in the user name", "db://a@b:" + "zq-link-6@h/d"), ("B4 an opening brace", "db://u:{" + "zq-link-6@h/d"),
                               ("B4 an early @", "db://u:z@" + "q-link-6@h/d")):
                marks, text = [], f'const {kw} = "{held}";'
                if not shaped_secret(text, src, c, home, text=text, marks=marks) or marks:
                    wrong.append(name)
            # the audit's finding: the settings file and the source spell one value differently; both marks do not help
            (home / ".env").write_text('LINK=db:/' '/u:' 'zq%40link9x7@h/d\nA_' 'PW="zq\\"quote9x7"\nB_PW=zq{brace9x7\nC_PW=zq%parts9x7\nD_PW=zq$money9x7\n'
                                       "E_PW=zq-joined-9x7\nF_PW=caf%E9-zq-9x7\nLONG=db://u:zq@early@9x7@h/d\nG_PW=a-!-!-b\n", encoding="utf-8")
            (home / "settings.local.json").write_text('{"a_pw": "zq\\"json9x7", "b_pw": "zq\\u0021code9x7", "c_pw": "zqlong\\ttab9x7"}', encoding="utf-8")
            settings_values.cache_clear()
            spelled = {"an address, percent form": "'zq@link9x7'", "a quoted setting": "'zq\"quote9x7'", "JSON, a quote": "'zq\"json9x7'",
                       "JSON, a unicode form": '"zq!code9x7"', "a doubled brace": 'f"zq{{brace9x7"', "a doubled percent": '"zq%%parts9x7" % x',
                       "a dollar in backticks": "`zq${`$`}money9x7`", "two strings": '"zq-joi" + "ned-9x7"', "two strings, a letter between": '"zq-joi" f"ned-9x7"',
                       "a list of strings": '["zq-joi", x, "ned-9x7"]', "part percent form": '"zq%2djoined%2d9x7"', "other case": '"ZQ-JOINED-9X7"',
                       "an accent": '"caf\u00e9-zq-9x7"', "an accent in two characters": '"cafe\u0301-zq-9x7"', "JSON, a tab": '"zqlong\ttab9x7"',
                       "an address with an early @": '"zq@early@9x7"', "base64 of the decoded value": f'"{base64.b64encode(b"zq@link9x7").decode()}"',
                       "under 4 letters": '"a-!-!-b"'}
            spelled = {n: f"const {kw} = {x};" for n, x in spelled.items()}
            listing(*(f"{mark(src, x)} {src} QA AUDIT" for x in (line, *spelled.values())))
            for name, text in spelled.items():
                marks = []
                if not shaped_secret(text, src, c, home, text=text, marks=marks) or marks:
                    wrong.append(f"T1 {name}")
            if shaped_secret(line, src, c, home, text=line):
                wrong.append("T1 a harmless line")
            word, module = "zqs" + "un", src[:-2] + "mts"  # round 5: a plain short word of the settings, and the two module endings
            signs = {x: f"zq{x}{end}" for x, end in (("{", "ab-cd"), ("%", "ef-gh"), ("$", "ij-kl"))}  # B6: letters and signs, no digit
            (home / ".env").write_text("".join(f'{n}_{"P" + "W"}="{v}"\n' for n, v in zip("ABCDE", (word, word + "7", *signs.values()))),
                                       encoding="utf-8")
            (home / "settings.local.json").write_text('{\n"x": false,\n"y": 1\n}\n', encoding="utf-8")
            settings_values.cache_clear()
            plain, digit, held = f"{line} // {word}", f"{line} // {word}7", f"{line} x('{key}')"
            respelled = [f"{line} // " + signs[x].replace(x, y) for x, y in (("{", "{{"), ("%", "%%"), ("$", "${`$`}"))]
            listing(*(f"{mark(module, x)} {module} QA AUDIT" for x in (line, held)), *(f"{mark(src, x)} {src} QA AUDIT" for x in respelled))
            for name, path, text, want in (("a plain short word", src, plain, [mark(src, plain)]), ("the word with a digit", src, digit, []),
                                           (".mts, listed", module, line, None), (".mts, not listed", module, plain, [mark(module, plain)]),
                                           (".cts, not listed", module[:-3] + "cts", line, [mark(module[:-3] + "cts", line)]),
                                           (".mts, a key format", module, held, []),
                                           ("a JSON word with its comma", src, line + " || false", [mark(src, line + " || false")]),
                                           *((f"B6 signs, form {n}", src, x, []) for n, x in enumerate(respelled))):
                marks = []
                if shaped_secret(text, path, c, home, text=text, marks=marks) != (want is not None) or marks != (want or []):
                    wrong.append(f"R5 {name}")
            if SOURCE_FILE.search(module):
                wrong.append("R5 the other exceptions reach .mts")
            # card 1018: a harmless line with a backslash can be listed; one that hides a value or a key behind it never
            (home / ".env").write_text(f'A_{"P" + "W"}=zq-joined-9x7\nB_{"P" + "W"}="zq real9x7"\nC_{"P" + "W"}=zq"quote9x7\n'
                                       f'D_{"P" + "W"}="zqs{"e"}un"\nE_{"P" + "W"}="a! -!-!b"\n', encoding="utf-8")
            settings_values.cache_clear()
            bs, bearer, linked, aws = "\\", "Bear" + "er", "zq-link-6", "AK" + "IA" + "A1" * 8
            codes = lambda x: "".join(f"%{ord(y):02x}" for y in x)
            for n, text in enumerate((f"{line} // /{bs}bpin{bs}b{bs}s*({bs}S|{bs}d+)/", f"{line} + `Go:{bs}nthere`")):
                for more, want in (([], False), ([f"{mark(src, text)} {src} QA"], False), ([f"{mark(src, text)} {src} QA AUDIT"], True)):
                    listing(*more)
                    passed, said = saves(src, text)
                    if passed != want or not want and mark(src, text) not in said:
                        wrong.append(f"1018 harmless {n}, rows {more[:1] and more[0][-8:]}")
            hidden = {"six digits": "zq-joi~u{00006e}ed-9x7", "eight digits": "zq-joi~U0000006eed-9x7", "a named letter": "zq-joi~N{LATIN SMALL LETTER N}ed-9x7",
                      "a named sign": "zq~N{HYPHEN-MINUS}joined-9x7", "two u": "zq-joi~uu006eed-9x7", "x": "zq-joi~x6eed-9x7", "octal": "zq-joi~156ed-9x7",
                      "a space as s": "zq~sreal9x7", "e and x": "zq-join~ed-~x39x7", "two strings, x": 'zq-joi~x6e" f"ed-9x7',
                      "two strings, a quote": 'zq~"quo" f"te9x7', "two strings, a line break": 'zq~nreal" f"9x7',
                      "a key after n": f"a~n{key}", "a key after s": f"a~s{key}", "a key with x": f"~x{ord(key[0]):02x}{key[1:]}",
                      "bearer after n": f"a~n{bearer} {'a1' * 10}", "bearer, x20": f"{bearer}~x20{'a1' * 10}", "bearer, s+": f"{bearer}~s+{'a1' * 10}",
                      "an address, slashes": f"db:~/~/u:{linked}@h/d", "an address, x40": f"db://u:{linked}~x40h/d", "an address, plain": f"~n db://u:{linked}@h/d",
                      "a key, plain": f"~d {key}", "B1 s before a key": f"~~s{key}", "B1 w before a key": f"~~w{aws}", "B1 s in a value": "zq~~sreal9x7",
                      "B2 a word": "zqs~eun", "B2 a key": f"{key[:8]}~a{key[8:]}", "B2 bearer": f"b~e{bearer[2:]} {'a1' * 12}",
                      "B3 a class": "zq~p{Zs}real9x7", "B3 a short value": "a!~~s-!-!b", "B3 a repeat count": "zq~s{1,3}?real9x7",
                      "B3 a star after bearer": f"{bearer}~s*{'a1' * 12}", "B4 one letter in code": "zq~sre%61l9x7",
                      "B4 all letters in code": "~s".join(codes(x) for x in ("zq", "real9x7")), "B4 a coded key after s": f"~s{codes(aws)}",
                      "B4 a coded key after d": f"~d{codes(key)}", "B4 a coded pair": "zq%5Csre%61l9x7"}
            hidden = {n: f'{line} + f("{x.replace("~", bs)}")' for n, x in hidden.items()}
            listing(*(f"{mark(src, x)} {src} QA AUDIT" for x in hidden.values()))
            for name, text in hidden.items():
                marks = []
                if not shaped_secret(text, src, c, home, text=text, marks=marks) or marks:
                    wrong.append(f"1018 {name}")
            (home / ".env").unlink()
            (home / "settings.local.json").unlink()
            settings_values.cache_clear()
            assert not wrong, ("990 QA's and the audit's findings", wrong)
            # in a linked work copy the records check reads the main checkout's list with nothing named, a push only with it named
            note, plus = ".handoff/t/x.mjs", "+ " + line
            listing(f"{mark(note, plus)} {note} QA AUDIT")
            show(home)(["push", "-q", "origin", "main"])
            show(away)(["reset", "-q", "--hard", "main"])

            def records(text: str, where: Path = away) -> tuple:
                (where / note).parent.mkdir(exist_ok=True)
                (where / note).write_text(f"x\n{text}\n", encoding="utf-8")
                show(where)(["add", "-f", "--", note])
                probs, notes = commit_problems(where), "\n".join(WARNINGS)
                assert made not in "\n".join(probs) + notes, "990 a records stop shows the line"
                WARNINGS.clear()
                show(where)(["reset", "-q", "--", note])
                return probs, notes

            stop = [f"secret shape in {note}: line 2"]
            probs, notes = records(line)
            assert probs == stop and f"{note}, line 2" in notes and mark(note, line) in notes, "990 the records stop names the fingerprint"
            probs, notes = records(plus, home)
            assert probs == stop and "fingerprint" not in notes, "990 a main checkout with nothing named has no list"
            (home / note).unlink()
            assert records(plus)[0] == [], "990 the records check honours the list, a plus sign included"
            show(away)(["add", "-f", "--", note])
            show(away)(["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "note"])
            assert "ready: " in sends(away, str(words)), "990 the push passes what the records check let through"
            said = sends(away)
            assert "STOP: secret shape" in said and "fingerprint" not in said, "990 a push with nothing named has no list"
            show(home)(["merge", "-q", "--ff-only", "aside"])
            assert "ready: " in sends(home, str(words)), "990 the main checkout pushes it with the project named"
            assert "STOP: secret shape" in sends(home), "990 and stops with nothing named"
            listing()
            assert "STOP: secret shape" in sends(away, str(words)), "990 an entry taken out again stops"

        def page_build() -> None:  # item 2
            page_build_selftest(Path(tmp) / "b")

        for case in (formats, line_ends, encoded, outgoing, colored, commit_ids, checked_list, page_build):
            if only in (None, case.__name__):
                case()


def page_build_selftest(tmp: Path) -> None:
    """Card 871 item 2: build.mjs --ship with a stand-in for vite that writes down what it was given."""
    import shutil
    if not shutil.which("node"):
        print("note: no node here, the page build check did not run")
        return
    hub = Path(__file__).resolve().parents[2] / "team-hub"
    build = (hub / "page" / "overlay" / "build.mjs").read_bytes()
    r, state = tmp / "r", tmp / "state"
    page, work = r / "page", state / "page-build"
    lock = '{"packages": {}}'
    vite = ("const fs = require('fs'), p = require('path'), out = process.env.HUB_OUT;"
            "fs.mkdirSync(p.join(out, 'assets'), { recursive: true }); fs.writeFileSync(p.join(out, 'hub.html'), 'x');"
            "fs.writeFileSync(p.join(out, 'assets', 'a.js'), JSON.stringify({ env: Object.keys(process.env),"
            " files: ['app', 'shared'].flatMap((d) => fs.readdirSync(d, { recursive: true }).map(String)), text: fs.readFileSync('app/a.txt', 'utf8') }));")
    for f, body in {page / "app/src/hub/link.ts": "dataset.project", page / "app/a.txt": "committed", page / "shared/s.ts": "s",
                    page / "app/scripts/check-mobile.mjs": "", page / "overlay/app/o.ts": "o", page / "overlay/package.json": "{}",
                    page / "overlay/package-lock.json": lock, page / "overlay/vite.config.ts": "", page / "sync-manifest.json": "{}",
                    r / "scripts/hub.py": "DEFAULT_STATE_DIR = ''\nMAXFILE = 1 << 20\ndef norm(p): return p\ndef ui_dir(s, p): return s\n",
                    r / ".gitignore": ".env\nignored.ts\n", work / "package.json": "{}", work / "package-lock.json": lock,
                    work / "node_modules/.installed": "", work / "node_modules/vite/bin/vite.js": vite}.items():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(body.encode())
    (page / "overlay" / "build.mjs").write_bytes(build)
    git = ["git", "-C", str(r), "-c", "user.name=t", "-c", "user.email=t@t"]
    for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "c"], ["update-index", "--assume-unchanged", "page/app/a.txt"]):
        subprocess.run(git + args, check=True, capture_output=True)
    for f in ("app/.env", "app/src/ignored.ts", "shared/.env", "overlay/app/ignored.ts"):
        (page / f).write_text("VITE_ZQ=zq-made-up-1\n", encoding="utf-8")
    (page / "app" / "a.txt").write_text("changed", encoding="utf-8")
    run = subprocess.run(["node", str(page / "overlay" / "build.mjs"), "--ship"], capture_output=True, text=True,
                         env={**os.environ, "TEAM_HUB_STATE_DIR": str(state), "VITE_ZQ": "zq-made-up-1", "ZQ_OTHER": "1"})
    assert run.returncode == 0, ("871 the page build", run.stderr[-600:])
    got = json.loads((r / "page-dist" / "assets" / "a.js").read_text(encoding="utf-8"))
    loose = [f for f in got["files"] if f.endswith((".env", "ignored.ts"))]
    assert not loose and got["text"] == "committed" and any(f.endswith("o.ts") for f in got["files"]), \
        ("871 only committed files are built", loose, got["text"])
    assert not {"VITE_ZQ", "ZQ_OTHER"} & set(got["env"]), "871 the build gets only the variables it needs"
    assert (r / "page-dist" / "source.txt").read_text().strip() == run_git(r, "rev-parse", "HEAD:page").strip(), "871 source.txt"
    assert re.search(r"(?m)^\s*envDir: false,", (hub / "page" / "overlay" / "vite.config.ts").read_text(encoding="utf-8")), \
        "871 the page build reads no env file"


def main() -> None:
    p = argparse.ArgumentParser(description="claudia-team-setup: turn folders, shared memory, learning loop")
    sub = p.add_subparsers(dest="area", required=True)

    t = sub.add_parser("turn").add_subparsers(dest="cmd", required=True)
    tn = t.add_parser("new")
    tn.add_argument("slug")
    tn.add_argument("piece", nargs="?", help="the id the task board names the piece by")
    tn.set_defaults(fn=turn_new)

    m = sub.add_parser("memory").add_subparsers(dest="cmd", required=True)
    ma = m.add_parser("add")
    ma.add_argument("--kind", required=True, choices=KINDS)
    ma.add_argument("--text", required=True)
    ma.add_argument("--source", default="main")
    ma.add_argument("--turn")
    ma.add_argument("--evidence")
    ma.add_argument("--for")
    ma.add_argument("--tags")
    ma.set_defaults(fn=mem_add)
    mq = m.add_parser("query")
    mq.add_argument("words", nargs="+")
    mq.set_defaults(fn=mem_query)
    md = m.add_parser("digest")
    md.add_argument("--for")
    md.add_argument("--words", nargs="*", default=[])
    md.set_defaults(fn=mem_digest)
    mx = m.add_parser("done")
    mx.add_argument("id")
    mx.set_defaults(fn=mem_done)

    le = sub.add_parser("learn").add_subparsers(dest="cmd", required=True)
    lp = le.add_parser("propose")
    lp.add_argument("--text", required=True)
    lp.add_argument("--evidence", required=True)
    lp.add_argument("--source", default="main")
    lp.add_argument("--agent", default="all", choices=("all", "tech-lead", "architect", "designer", "executor", "qa", "auditor", "devops", "security", "skill-sub", "dispatcher", "messenger", "video", "activator", "paralegal", "marshal", "marshall"))
    lp.set_defaults(fn=learn_propose)
    lap = le.add_parser("apply")
    lap.add_argument("id")
    lap.add_argument("--repo", required=True)
    lap.set_defaults(fn=learn_apply)
    le.add_parser("list").set_defaults(fn=learn_list)
    ld = le.add_parser("decide")
    ld.add_argument("id")
    ld.add_argument("answer", choices=("0", "1"))
    ld.set_defaults(fn=learn_decide)

    lo = sub.add_parser("loadout").add_subparsers(dest="cmd", required=True)
    li = lo.add_parser("inventory")
    li.add_argument("--json", action="store_true")
    li.set_defaults(fn=lo_inventory)
    lpl = lo.add_parser("plan")
    lpl.add_argument("--needs", required=True)
    lpl.set_defaults(fn=lo_plan)
    for c in ("on", "off"):
        ls = lo.add_parser(c)
        ls.add_argument("plugin")
        ls.add_argument("--scope", default="local")
        ls.add_argument("--approved", action="store_true", help="the owner's yes, never given by an agent itself")
        ls.add_argument("--by", default="main")
        ls.set_defaults(fn=lo_switch)
    lo.add_parser("selftest").set_defaults(fn=lo_selftest)

    rc = sub.add_parser("records").add_subparsers(dest="cmd", required=True)
    rc.add_parser("index").set_defaults(fn=rec_index)
    rf = rc.add_parser("find")
    rf.add_argument("words", nargs="+")
    rf.add_argument("--kind", choices=RECORD_KINDS + ("checkpoint", "other"))
    rf.add_argument("--last", type=int, help="only the N newest turn folders")
    rf.set_defaults(fn=rec_find)
    c = rc.add_parser("check-commit")
    c.add_argument("files", nargs="*")
    c.set_defaults(fn=rec_check_commit)
    h = rc.add_parser("handoff", help="name the proof lines a result still misses or gets wrong before it is handed on (form only)")
    h.add_argument("files", nargs="+")
    h.add_argument("--qa", action="store_true", help="for a record file, the same check with or without it, but only with it a record with no commit owes the full check (card 912)")
    h.add_argument("--brief", action="store_true", help="before the build: only the owner words and the SCREENS line (card 912)")
    h.set_defaults(fn=rec_handoff)
    rr = rc.add_parser("run", help="run one check at the top of a clean work copy, without a shell, and write its VERIFY line into the record")
    rr.add_argument("--record", required=True, help="the record-<piece>.md, from the project root")
    rr.add_argument("--repo", help="the work copy on the commit to check; the one here when left out")
    rr.set_defaults(fn=rec_run, argv=[])
    fl = rc.add_parser("full-line", help="write the full-check line into each record from a full run's saved log, or into none and say why")
    fl.add_argument("log", help='the log `records run` saved, with the whole line "FULL <commit>: ALL PASSED of <n>" or "all passed <commit>"')
    fl.add_argument("files", nargs="+", metavar="record")
    fl.set_defaults(fn=rec_full_line)
    rc.add_parser("selftest").set_defaults(fn=rec_selftest)

    g = sub.add_parser("git").add_subparsers(dest="cmd", required=True)
    gr = g.add_parser("records-commit", help="stage, check (placeholders for secret shapes), commit locally")
    gr.add_argument("files", nargs="+")
    gr.add_argument("--message", "-m", required=True)
    gr.add_argument("--trailer", default="Co-Authored-By: Claude <noreply@anthropic.com>")
    gr.set_defaults(fn=git_records_commit)
    gp = g.add_parser("push-team", help="only after the owner's push word")
    gp.add_argument("sha")
    gp.add_argument("--repo", required=True)
    gp.add_argument("--words", required=True, help="the project's private-words file")
    gp.add_argument("--project", help="project folder: its records show QA and audit, its plugin copy is updated after the push")
    gp.add_argument("--records", metavar="PROJECT", help="project folder: its records show QA and audit; no plugin update")
    gp.add_argument("--dry-run", action="store_true")
    gp.add_argument("--ship-anyway", metavar="WORDS", help="the owner's own words: push without the QA and audit check")
    gp.set_defaults(fn=git_push_team)
    gc = g.add_parser("commit-team", help="one local commit in the team repo")
    gc.add_argument("files", nargs="+")
    gc.add_argument("--repo", required=True)
    gc.add_argument("--message", "-m", required=True)
    gc.add_argument("--words", help="the project's private-words file (always for the team repo)")
    gc.add_argument("--bump", action="store_true", help="raise the plugin's patch version and add it")
    gc.add_argument("--trailer", default="Co-Authored-By: Claude <noreply@anthropic.com>")
    gc.set_defaults(fn=git_commit_team)
    gq = g.add_parser("push-project", help="after the owner's push word or 1")
    gq.add_argument("sha", nargs="?")
    gq.add_argument("--repo")
    gq.add_argument("--branch")
    gq.add_argument("--words")
    gq.add_argument("--dry-run", action="store_true")
    gq.add_argument("--ship-anyway", metavar="WORDS", help="the owner's own words: push without the QA and audit check")
    gq.set_defaults(fn=git_push_project)
    gs = g.add_parser("status", help="one line per repo")
    gs.add_argument("--repo")
    gs.add_argument("--no-fetch", action="store_true")
    gs.set_defaults(fn=git_status_line)
    gy = g.add_parser("sync", help="fast-forward the branch to origin, nothing else")
    gy.add_argument("--repo")
    gy.set_defaults(fn=git_sync)
    g.add_parser("selftest").set_defaults(fn=lambda _a: (git_selftest(), page_gate_selftest(), push_gate_selftest(), live_copies_selftest(), ready_selftest(), board_hold_selftest(), board_part_selftest(), records_only_selftest(),
                                                  print("git selftest ok")))

    bo = sub.add_parser("board").add_subparsers(dest="cmd", required=True)
    ba = bo.add_parser("archive", help="move finished cards to tasks-archive.md beside the board; a dry run unless --write")
    ba.add_argument("--repo", default=".")
    ba.add_argument("--write", action="store_true")
    ba.set_defaults(fn=board_archive)
    bn = bo.add_parser("next", help="the next free card number, archived ones counted")
    bn.add_argument("--repo", default=".")
    bn.set_defaults(fn=lambda a: print(board_next(Path(a.repo).resolve())))
    bo.add_parser("selftest").set_defaults(fn=lambda _a: board_archive_selftest())

    ch = sub.add_parser("chain").add_subparsers(dest="cmd", required=True)
    cs = ch.add_parser("setup-change", help="memory entry + exclude fix + every selftest (records only after a script or hook change, always without git; P208)")
    cs.add_argument("--text", required=True)
    cs.add_argument("--evidence", required=True)
    cs.add_argument("--source", default="optimization")
    cs.set_defaults(fn=chain_setup_change)

    cv = sub.add_parser("conversations").add_subparsers(dest="cmd", required=True)
    cv.add_parser("build").set_defaults(fn=conv_build)
    cv.add_parser("selftest").set_defaults(fn=conv_selftest)

    args, cut = sys.argv[1:], len(sys.argv)
    if args[:2] == ["records", "run"] and "--" in args:
        cut = args.index("--")  # what follows is the command's own, a second "--" too
    a = p.parse_args(args[:cut])
    if a.area in ("records", "git") and hasattr(sys.stdout, "reconfigure"):  # None when it is closed, a plain buffer in a selftest
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a command or a record can hold what the console's own set cannot
    if args[cut + 1:]:
        a.argv = args[cut + 1:]
    a.fn(a)


if __name__ == "__main__":
    main()
