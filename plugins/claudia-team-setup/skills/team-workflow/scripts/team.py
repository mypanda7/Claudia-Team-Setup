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
  team.py records index | find <words...> [--kind K] [--last N] | check-commit [files...] | selftest
  team.py conversations build | selftest
"""
import argparse
import collections
import datetime
import functools
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

KINDS = ("owner-answer", "fact", "open-item", "pointer", "learned", "setup-change")
SECRET = re.compile(
    r"(-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\b(sk|pk|rk|ghp|gho|ghs|ghu|ghr|github_pat|xox[abprs])[-_][A-Za-z0-9_\-]{16,}"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\."
    r"|(password|passwd|secret|token|api[_-]?key)\s*[:=]\s*\S{6,}"
    r"|(password|passwd|secret|token|api[_-]?key)[\"']\s*[:=]\s*[\"'](?![{<$%*]|x{4}|your_|string[\"'])\S{6,}"  # P223: a quoted key with a quoted value, not a placeholder
    r"|\bbearer\s+[A-Za-z0-9._~+/=\-]{16,}"
    r"|://[A-Za-z0-9._~%-]+:(?![{<$%]|password@|pass@|secret@)[^/\s@]{4,}@"  # a password inside a web address
    r"|\b[A-Fa-f0-9]{40,}\b)",
    re.I,
)
# P124: the real key formats that still stop where a made-up value may stand.
# shortcut: SECRET's key patterns are written again here (P223 changed both prefix lists; still not merged: this list adds AIza and GOCSPX and has no keyword or web-address pattern), merge the two when this is next worked on.
KEY_FORMAT = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\b(sk|pk|rk|ghp|gho|ghs|ghu|ghr|github_pat|xox[abprs])[-_][A-Za-z0-9_\-]{16,}"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\."
    r"|\b[A-Fa-f0-9]{40,}\b"
    r"|\bAIza[0-9A-Za-z_\-]{30,}"
    r"|\bGOCSPX-[A-Za-z0-9_\-]{16,}",
    re.I,
)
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
    if SECRET.search(text):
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
    if SECRET.search(title) or EMAIL.search(title):
        title = "[title withheld]"
    # blank whole secret and email matches before splitting, so no part of a value becomes a keyword
    clean = SECRET.sub(" ", EMAIL.sub(" ", text))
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
            assert SECRET.search(shape), ("P223", shape)
        for fine in ('{"secret": secret, "seq": 0}', "scheme://user:password@host", "db://u:{inurl}@h/d", "bearer of bad news",
                     '"password": "********"', '"token": "<redacted>"', '"token": "${TOKEN}"', '"api_key": "YOUR_API_KEY"', '"secret": "xxxxxxxx"'):
            assert not SECRET.search(fine), ("P223", fine)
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
    global UNNAMED_NOW
    UNNAMED_NOW = 1893456000 + 25 * 3600  # P203: the selftest commits, dated 2030-01-01 or earlier, are a day old or more
    parts = ("rec_git_selftest", "slips_selftest", "pieces_selftest", "unnamed_commit_selftest", "screenshot_selftest",
             "onefile_selftest")
    only = os.environ.get("TEAM_SELFTEST_PART")  # a child run of the parent below (P227)
    try:
        if only:
            assert only in parts, only
            globals()[only]()
        else:
            # The six parts share nothing but the clock, and each waits mostly on git: run them side by side (P227).
            kids = [(p, subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), "records", "selftest"],
                                         env={**os.environ, "TEAM_SELFTEST_PART": p}, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True)) for p in parts]
            bad = []
            for p, k in kids:
                out = k.communicate()[0]
                if k.returncode != 0 or "records selftest ok" not in out:
                    bad.append(f"--- {p} (exit {k.returncode}) ---\n{out[-3000:]}")
            assert not bad, "\n".join(bad)
    finally:
        UNNAMED_NOW = None
    print("records selftest ok")


BLOCKED_STAGED = re.compile(r"(^|/)(gateway/maps/|\.private(/|$)|\.env(\.|$)|settings\.local\.json$)")


UNNAMED_SINCE = "2026-12-13T10:15:00+08:00"  # P165: commits made before this are not asked for
UNNAMED_GRACE = 24 * 3600  # owner, 2026-12-14: a fresh unrecorded commit only warns until it is a day old
UNNAMED_NOW = None  # P203: the selftests set the clock here; None reads the real one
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
    """Owner, 2026-12-13 (P165): an unpushed code commit that no result file names stops a records commit; a day old
    or more (owner, 2026-12-14), as its commit time shows, while a younger one only warns (P203)."""
    named = set(re.findall(r"\b[0-9a-f]{7,40}\b", run_git(r, "grep", "--cached", "-h", "-I", "-E", "[0-9a-f]{7}", "--",
                                                           ":(glob).handoff/**/result-*.md", check=False)))
    section = {}  # P197: in a one-file record only ## Result names a commit
    for row in run_git(r, "grep", "--cached", "-z", "-I", "-E", "^##[[:space:]]|[0-9a-f]{7}", "--",
                       ":(glob).handoff/**/record-*.md", check=False).splitlines():
        path, _, line = row.partition("\0")
        head = SECTION_HEAD.match(line)
        if head:
            section[path] = head.group(1)
        elif section.get(path) == "Result":
            named.update(re.findall(r"\b[0-9a-f]{7,40}\b", line))
    out = []
    now = time.time() if UNNAMED_NOW is None else UNNAMED_NOW
    for repo in repos(r):
        if not run_git(repo, "for-each-ref", "refs/remotes", check=False).strip():
            continue  # never pushed anywhere: every commit would count (P165)
        log = run_git(repo, "log", "--no-merges", "--no-show-signature", f"--since={UNNAMED_SINCE}", "--format=%x01%H %ct",
                      "--name-only", "HEAD", "--not", "--remotes", check=False)  # one call for every commit (P191)
        for top, *files in (block.splitlines() for block in log.split("\x01")[1:]):
            sha, ct = top.split()
            if all(f.startswith((".handoff/", "design/")) for f in files if f):
                continue  # records and design papers are not code (P165)
            if any(sha.startswith(n) for n in named):
                continue
            if now - int(ct) < UNNAMED_GRACE:  # owner, 2026-12-14: warn, and the check still passes (P203)
                when = datetime.datetime.fromtimestamp(int(ct) + UNNAMED_GRACE).strftime("%Y-%m-%d %H:%M")
                WARNINGS.append(f"warning: unpushed code commit {sha[:7]} is named in no result file yet; the records check "
                                f"stops on it from {when}: name it in the ## Result section of its record-*.md under .handoff/")
            else:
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
            return commit_problems(r)

        def stops(probs: list, *want: str) -> None:
            for w in want:
                assert any(w in x for x in probs), ("P197: not stopped", w, probs)

        na = "RED WITHOUT FIX: not applicable: rule text only\n"
        head = f"COMMIT: {sha}\nMODEL: x (Developer session)\nGATEWAY: none: not delegable (running tests)\n"
        good = head + "FILES: x/a.py.\n" + na
        stops(write(good.replace("MODEL: x (Developer session)\n", ""), qa="MODEL: y\n"), "has no MODEL line")
        stops(write(good.replace(f"COMMIT: {sha}\n", ""), qa=f"COMMIT: {sha}\n"), "no commit id in")
        stops(write(good.replace("x/a.py", "x/b.py")), "FILES misses x/a.py", "FILES names x/b.py")
        stops(write(good + "MEMORY: M0002\n"), "MEMORY M0002")
        stops(write(head + na.replace("not applicable: rule text only", "two tests failed.")), "quotes no failing test")
        stops(write(head), "no RED WITHOUT FIX line")
        fix = head.replace("x (Developer session)", "sonnet (Developer session), attempt 2 after sonnet") + \
            f'FIX: B1.\nRED WITHOUT FIX: {sha}: "AssertionError: 1 != 2"\n'
        stops(write(fix, brief=f"RE-TEST {sha}: PASS\n"), "has no RE-TEST")
        assert not write(fix, qa=f"RE-TEST {sha}: PASS\n"), ("P197: re-test in ## QA", commit_problems(r))
        # PS10: a FIX line is checked against the commit of its own entry (the nearest COMMIT: line above it), so a
        # first build that failed QA on purpose does not need a passing RE-TEST when a later fix entry passed
        fixb = "1a2b3c4"
        entry2 = f'\n### Fix entry\nCOMMIT: {fixb}\nMODEL: x (Developer session)\nFIX: B1.\nRED WITHOUT FIX: {fixb}: "AssertionError: 1 != 2"\n'
        assert not [x for x in write(good + entry2, qa=f"RE-TEST {fixb}: PASS\n") if "has no RE-TEST" in x], ("PS10: own commit passed", commit_problems(r))
        stops(write(good + entry2, qa=f"RE-TEST {sha}: PASS\n"), f"FIX in {n} but its ## QA section has no RE-TEST {fixb}: PASS")
        stops(write(fix + entry2, qa=f"RE-TEST {fixb}: PASS\n"), f"FIX in {n} but its ## QA section has no RE-TEST {sha[:7]}: PASS")
        stops(write(good + "FIX: B1.\n", qa=""), f"FIX in {n} but its ## QA section has no RE-TEST {sha[:7]}: PASS")
        # PS19: a FAIL superseded by a later fix commit that passed counts as re-tested; nothing less does
        sup = f"QA: FAIL\nRE-TEST {sha}: FAIL\nSUPERSEDED {sha}: fixed by {fixb}\n"
        gone = f"FIX in {n} but its ## QA section has no RE-TEST {sha[:7]}: PASS"
        fixa = good + "FIX: B1.\n"
        assert not [x for x in write(fixa + entry2, qa=sup + f"RE-TEST {fixb}: PASS\n") if "has no RE-TEST" in x], ("PS19: superseded", commit_problems(r))
        stops(write(fixa + entry2, qa=f"QA: FAIL\nSUPERSEDED {sha}: x\nRE-TEST {fixb}: PASS\n"), gone)
        stops(write(fixa + entry2, qa=sup), gone)
        stops(write(fixa + entry2, qa=sup + f"RE-TEST {fixb}: FAIL\n"), gone)
        stops(write(fixa, qa=sup), gone)
        stops(write(entry2.lstrip() + fixa, qa=sup + f"RE-TEST {fixb}: PASS\n"), gone)  # the passing commit is the earlier one
        # P200: a repeat attempt says so on its MODEL line, and from attempt 3 it ran higher than the failed one
        def ran(model: str, more: str = "") -> list:
            return write(good.replace("x (Developer session)", model) + more)

        for model, want in (("sonnet (Developer session), attempt 3 after sonnet", "did not go up"),
                            ("sonnet (Developer session), attempt 3 after opus", "did not go up"),
                            ("fable high (Developer session), attempt 4 after fable high", "did not go up"),
                            ("fable (Developer session), attempt 4 after fable", "did not go up"),
                            ("sonnet (Developer session), attempt 3", "cannot read the attempt"),
                            ("x (Developer session), attempt 3 after sonnet", "on each side"),
                            ("sonnet, advisor opus (Developer session), attempt 3 after sonnet", "on each side")):
            stops(ran(model), want)
        stops(ran("opus (Developer session)", "ATTEMPT: 3 after sonnet\n"), "on the MODEL line")
        # failed rounds are counted from QA's verdict lines, not FIX lines (qa-P200 B1)
        # P204: a failed run is its QA: FAIL line, so each re-test here has its own: one, two and a passing run
        once, two = f"QA: FAIL\n", f"QA: FAIL\n\n### Re-test at {sha}\nQA: FAIL\n"
        passed = f"\n### Re-test at {sha}\nQA: PASS\nRE-TEST {sha}: PASS\n"
        # P204: one QA run counts once, however many verdict lines it writes (the shapes of real records)
        ids = "1a2b3c4", "5d6e7f8", "9a0b1c2"
        run1 = f"QA: FAIL\n\nB1 open.\n\nRE-TEST {ids[0]}: FAIL\nRE-TEST {ids[1]}: FAIL\n"
        run2 = f"\n### Re-test at {ids[2]} (third build)\n\nQA: FAIL\n"
        run3 = f"\n### Re-test at {ids[2]}\n\nQA: PASS\nRE-TEST {ids[0]}: PASS\nRE-TEST {ids[2]}: PASS\n"
        for text, want in ((run1, 1), (run1 + run2, 2), ("QA: FAIL\n" + run2 + run3, 3),
                           (f"RE-TEST {ids[0]}: FAIL\nRE-TEST {ids[1]}: FAIL\n", 1), ("QA: FAIL\nQA: FAIL\n", 2),
                           (run1 + f"\n### Re-test\nRE-TEST {ids[0]}: FAIL\nRE-TEST {ids[1]}: PASS\n", 2)):
            assert attempts_due(text) == want, ("P204: one round per QA run", want, attempts_due(text), text)
        stops(write(fix.replace(", attempt 2 after sonnet", ""), qa=once + passed), "needs attempt 2")
        assert not write(fix, qa=once + passed), ("P200: a first fix on the same model", commit_problems(r))
        stops(write(fix, qa=two + passed), "needs attempt 3")
        body = "QA: FAIL\nMODEL: x\n\nCASES:\n- C1 (positive) works - FAIL\n"
        assert attempts_due(body + f"\nRE-TEST {sha}: PASS\n") == 2, "P204: a fail, then a passing re-test"
        # P204 fix 3: the shapes of three real records count their runs, with no guess at where a run ends
        assert attempts_due(run1 + run2 + run2) == 3, "P204: a re-test line is no run, a QA: FAIL line is"
        assert attempts_due(f"QA: FAIL\n\n### Re-test\n\nQA: FAIL\n\nRE-TEST {ids[0]}: FAIL\nRE-TEST {ids[1]}: FAIL\n" + run3) == 3
        assert attempts_due(f"QA: FAIL\nRE-TEST {ids[0]}: FAIL\nRE-TEST {ids[1]}: PASS\n", True) == 3, "P204: qa-<piece>.md by line"
        rejudged = f"QA: FAIL\n\nQA: FAIL\nRE-TEST {ids[0]}: FAIL\n\nQA: PASS\nRE-TEST {ids[0]}: PASS\n"
        assert attempts_due(rejudged) == 2, ("PS7: a re-judged build adds no attempt", attempts_due(rejudged))
        assert attempts_due(rejudged.replace(f"{ids[0]}: PASS", f"{ids[1]}: PASS")) == 3, "PS7: a pass on a new build counts"
        assert attempts_due(rejudged.replace(f"{ids[0]}: PASS", f"{ids[0]} then {ids[1]}: PASS")) == 3, "PS7: every id on a line"
        # qa-P204 B1, B4: a later run that writes only a failed RE-TEST line, whatever its shape and whatever the run
        # above it holds (list items, re-test lines, prose only), is stopped: it adds no QA: FAIL line
        top = run_git(r, "rev-parse", "HEAD").strip()
        for first in (body, run1, "QA: FAIL\n\nThe second case fails as before.\n"):
            write(fix, qa=first)
            g("commit", "-qm", n, "-o", n, env=env)
            for later in (f"\nRE-TEST {sha}: FAIL\n", f"\n### RE-TEST {sha}: FAIL\n", f"\n**RE-TEST {sha}: FAIL**\n",
                          f"\n**Re-test at {sha}**\n\nRE-TEST {sha}: FAIL\n"):
                stops(write(fix, qa=first + later), "with no new QA: FAIL line")
            # qa-P204 B4: with its QA: FAIL line the second run is committed, and the developer's next commit is attempt 3
            again = first + f"\n### Re-test at {sha}\n\nQA: FAIL\nRE-TEST {sha}: FAIL\n"
            assert not [x for x in write(fix, qa=again) if "QA: FAIL line" in x], ("P204: a run with its QA line", commit_problems(r))
            g("commit", "-qm", n, "-o", n, env=env)
            more = fix + f"FIX: B2, in {ids[1]}\n"
            stops(write(more, qa=again), "needs attempt 3")
            # and it stays attempt 3 when the same commit also changes ## QA or brings a passing re-test line (P204)
            stops(write(more, qa=again + "\nNote for the auditor.\n"), "needs attempt 3")
            stops(write(more, qa=again + f"\nRE-TEST {ids[1]}: PASS\n"), "needs attempt 3")
            g("update-ref", "HEAD", top)
        # qa-P204 B5: QA's second failed run and the build made after it, staged in one records commit, whatever HEAD
        # holds (nothing, build one and run one, or both builds and run one): that third build is attempt 3
        one = good + f"COMMIT: {ids[0]}\nMODEL: sonnet (Developer session), attempt 2 after sonnet\n"
        both = once + f"\n### Re-test at {ids[0]}\n\nQA: FAIL\nRE-TEST {ids[0]}: FAIL\n"
        for held in ("", good, one):
            if held:
                write(held, qa=once)
                g("commit", "-qm", n, "-o", n, env=env)
            for third in (f"COMMIT: {ids[1]}\n", f"FIX: B2 in {ids[1]}\n"):
                stops(write(one + third, qa=both), "needs attempt 3")
            # no third build (P204): the second one as QA failed it, the commit it started from, a third one gone up
            for built in (one, one.replace(ids[0], f"{ids[0]} (on top of {ids[2]})"),
                          one + f"COMMIT: {ids[1]}\nMODEL: opus (Developer session), attempt 3 after sonnet\n"):
                assert not [x for x in write(built, qa=both) if "attempt" in x], ("P204: no attempt owed", held, built)
            g("update-ref", "HEAD", top)
        # the same after one failed run (P204): a build written below the commit QA failed is attempt 2
        stops(write(good + f"COMMIT: {ids[0]}\n", qa=once + f"Tested at {sha}.\n"), "needs attempt 2")
        assert not [x for x in write(fix, qa=two) if "attempt" in x], ("P200: the second FAIL is recorded", commit_problems(r))
        up = fix.replace("sonnet (Developer session), attempt 2 after sonnet", "opus (Developer session), attempt 3 after sonnet")
        assert not write(up, qa=two + passed), ("P200: a second fix one rung up", commit_problems(r))
        for model in ("claude-opus-5 (Developer session), attempt 3 after claude-sonnet-5-5.",
                      "sonnet (Developer session), attempt 2 after sonnet",
                      "fable xhigh (Developer session), attempt 4 after fable high"):
            assert not ran(model), ("P200: passes", model, commit_problems(r))
        said = 'OWNER ANSWERS: "Use red now."\n'
        stops(write(good + said, brief=said), "owner answer not in")
        assert not write(good + said, words='- "Use red now."\n'), ("P197: ## Owner words", commit_problems(r))
        assert not write(good), ("P197: a good record passes", commit_problems(r))
        got = write()
        assert len(got) == 1 and "named in no result" in got[0], ("P197: empty sections are not judged", got)
        rule = commit("agents/qa.md", "rule\n")
        ruled = good.replace(sha, f"{sha}, {rule}").replace("x/a.py", "x/a.py, agents/qa.md")
        stops(write(ruled.replace("running tests", "writing files")), "adds rule or brief text")
        stops(write(ruled), "does not name agents/qa.md")
        later = (datetime.datetime.now() + datetime.timedelta(hours=1)).strftime("%Y%m%d-%H%M%S") + "-ab12"
        stops(write(ruled.replace("none: not delegable (running tests)", f"{later} copy pass (agents/qa.md)")),
              "is later than")
        stops(write(qa=f"COMMIT: {sha}\n"), "named in no result")
        assert not any("named in no" in x for x in write(f"COMMIT: {sha}, {rule}\n")), "P197: named in ## Result"
        # the layout: every heading, nothing above the first (P197)
        for body, want in ((RECORD_SKELETON.replace("## QA\n", ""), "no `## QA` heading"),
                           ("COMMIT: x\n" + RECORD_SKELETON, "above its first heading")):
            rec.write_text(body, encoding="utf-8")
            g("add", "-f", n)
            stops(commit_problems(r), want)
        rec.write_text(RECORD_SKELETON, encoding="utf-8")
        g("add", "-f", n)
        assert not [x for x in commit_problems(r) if n in x], ("P197: a new record", commit_problems(r))
        # P200: a FIX record already committed with no attempt on its MODEL line stays valid
        write(fix.replace(", attempt 2 after sonnet", ""), qa=once + passed)
        g("commit", "-qm", "old record", env=env)
        got = write(fix.replace(", attempt 2 after sonnet", ""), qa=once + passed + "more\n")
        assert not any("attempt" in x for x in got), ("P200: an old record", got)
        # the second fix is stopped at hand-over too, before QA re-tests it (qa-P200 B1)
        write(fix, qa=two)
        g("commit", "-qm", "two rounds", env=env)
        stops(write(fix.replace("FIX: B1.", f"FIX: B1; {rule} answers B2."), qa=two), "needs attempt 3")
        # a QA section that cites an uncommitted browser pass (P197)
        (t / "browser-pass.md").write_text("SCREENSHOTS: `a.png`\n", encoding="utf-8")
        stops(write(good, qa="See browser-pass.md.\n"), "which has uncommitted changes")
        (t / "browser-pass.md").unlink()
        # an audit brief under ## Audit: its own record and each record it names (P197)
        bare = f"COMMIT: {sha}, {rule}\nRED WITHOUT FIX: two tests failed.\n"
        got = write(bare, audit="Audit P1 and record-P9.md; record-P1/2/3 too.\n")
        stops(got, "record-P1.md has no GATEWAY line (audit brief", "record-P1.md has no RED WITHOUT FIX quote",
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
        assert any("still shows it open" in x for x in commit_problems(u)), ("P197: the board sees it", commit_problems(u))
        d = Path(turn("no piece yet").stdout.strip())
        assert d.is_dir() and not list(d.iterdir()), "P197: no record under a name no board row has"
        h = r / "h"
        (h / "t").mkdir(parents=True)
        (h / "t" / "record-S.md").write_text(
            "## Owner words\n\n## Brief\nMODEL: b (Brief session)\nGATEWAY: none: y\n## Result\n"
            "MODEL: a (Developer session)\nGATEWAY: 20261201-101010-abcd code pass, slip: a\n## QA\n"
            "MODEL: b (QA Engineer session)\nGATEWAY: 20261202-101010-abcd code pass, slip: b\n## Audit\n"
            "MODEL: c (Tech Lead session)\nGATEWAY: 20261203-101010-abcd code pass, slip: c\n", encoding="utf-8")
        got = slip_counts(h)
        assert got == {"Developer": {"2026-12-01": 1}, "QA Engineer": {"2026-12-02": 1},
                       "Tech Lead": {"2026-12-03": 1}}, ("P197: slips", got)
        # the four checks that read ## Result and ## Audit the same way as a result file (P197)
        tst = commit("x/b.py", "assert (1 == 1)\n")
        mid = f"COMMIT: {tst}\nMODEL: x (Developer session)\nGATEWAY: none: not delegable (running tests)\nFILES: x/b.py.\n"
        stops(write(mid + na), "no proof for the change")  # tests added, "not applicable" claimed (P149, P178, P197)
        stops(write(mid + 'RED WITHOUT FIX: "AssertionError: 1 != 2"\n'), "RED WITHOUT FIX names no commit")
        mem = r / ".handoff" / "memory" / "agent-memory.jsonl"  # a setup change's memory entry quotes the owner (P197)
        mem.parent.mkdir(parents=True, exist_ok=True)
        mem.write_text('{"id": "M0009", "kind": "setup-change", "text": "owner: \\"Keep it.\\""}\n', encoding="utf-8")
        g("add", "-f", ".handoff/memory/agent-memory.jsonl")
        said = 'OWNER ANSWERS: "Use red now."\n'
        stops(write(good + "MEMORY: M0009\n" + said, words='- "Use red now."\n'),
              "owner answer not quoted in a setup-change memory entry")
        (r / "design").mkdir(exist_ok=True)  # an untracked design brief the audited record names (P197)
        (r / "design" / "y-brief.md").write_text("x\n", encoding="utf-8")
        stops(write(good + "From design/y-brief.md.\n", audit="Audit record-P1.md.\n"), "git does not track")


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
        assert len(unnamed_commit_problems(r)) == 1 and sha[:7] in unnamed_commit_problems(r)[0]
        assert stop_line(unnamed_commit_problems(r)).endswith("tell the owner")
        global UNNAMED_NOW
        old_now, UNNAMED_NOW = UNNAMED_NOW, 1893456000 + 23 * 3600  # P203: 23 hours old warns, and nothing stops
        try:
            got = unnamed_commit_problems(r)
            assert got == [], ("P203: a commit under a day old only warns", got)
            WARNINGS.clear()
            assert commit_problems(r) == [] and len(WARNINGS) == 1 and sha[:7] in WARNINGS[0], ("P203", WARNINGS)
            assert "stops on it from " in WARNINGS[0], WARNINGS
            UNNAMED_NOW = 1893456000 + 24 * 3600  # P203: from a day old it stops as before
            assert len(unnamed_commit_problems(r)) == 1, "P203: a day old stops"
        finally:
            UNNAMED_NOW = old_now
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


def staged_problems(r: Path) -> list:
    """Problems in the staged change of a records commit: names outside .handoff/, blocked names, secret shapes."""
    git = ["git", "-C", str(r)]
    names = subprocess.run(git + ["diff", "--cached", "--name-only"], capture_output=True, text=True).stdout.splitlines()
    out = []
    for n in filter(None, names):
        if not n.startswith(".handoff/"):
            out.append(f"outside .handoff/: {n}")
        elif BLOCKED_STAGED.search(n):
            out.append(f"blocked name: {n}")
    diff = subprocess.run(git + ["diff", "--cached", "-U0"], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    for fname, line in added_by_file(diff):
        if shaped_secret(line, fname, r):
            out.append(f"secret shape in {fname}")  # the value itself is never printed
        else:
            m = GATEWAY_NONE.match(line[1:])
            if m and not m.group(1).lower().startswith(GATEWAY_REASONS):
                out.append(f"GATEWAY reason not allowed in {fname}: {m.group(1)[:60] or '(none)'}")
            elif m and m.group(1).lower().startswith("not delegable") and not STAYS_HERE.search(m.group(1)):
                out.append(f"GATEWAY 'not delegable' names nothing that stays here in {fname}: {m.group(1)[:60]}")
            elif m and m.group(1).lower().startswith("failed"):
                out += [f"GATEWAY failed line in {fname}: {p}" for p in ledger_problems(line[1:], ledger_ids(r))]
            # Owner, 2026-12-01 (P63, audit-P58 W1): each part done here names a launch id or an allowed reason.
            # A `none:` line with an allowed reason covers every part on it (qa-P63 B1).
            if line[1:].lstrip().upper().startswith("GATEWAY:") and not (m and m.group(1).lower().startswith(GATEWAY_REASONS)):
                out += [f"GATEWAY part done here without a launch id or an allowed reason in {fname}: {c.strip()[:60]}"
                        for c in top_clauses(line[1:]) if HERE_PART.search(c) and not HERE_REASON.search(c)]
    out += layout_problems(r, names)
    out += record_problems(r, [n for n in names if n])
    out += red_problems(r, names)
    out += left_out_problems(r)
    out += audit_brief_problems(r, [n for n in names if n])
    out += browser_check_problems(r, [n for n in names if n])
    out += board_open_problems(r, diff)
    out += checkpoint_next_problems(diff)
    out += screenshot_problems(diff)
    out += unnamed_commit_problems(r)
    return sorted(set(out))


# P140: a checkpoint line "records commit ... next" goes stale once the commit lands; `;` or `.` ends the phrase, a sha
# right after "records commit" means it is done (P140)
CHECKPOINT_NEXT = re.compile(r"records commit(?! [0-9a-f]{7,40}\b)[^;.\n]*\bnext\b", re.I)


def checkpoint_next_problems(diff: str) -> list:
    """P140: a staged checkpoint line that says records commit ... next is refused (owner, 2026-12-09, P140 answer)."""
    removed, name = set(), ""  # P140: a line removed and added again in the same file is old, not new
    for x in diff.split("\n"):
        if x.startswith("diff --git "):
            name = x.rsplit(" b/", 1)[-1]
        elif x.startswith("-") and not x.startswith("---"):
            removed.add((name, x[1:]))
    return sorted({f"{f} has a line saying records commit ... next, which goes stale once committed: say what is done, "
                   "then what is open, in two parts split by a semicolon"
                   for f, line in added_by_file(diff)
                   if re.match(r"\.handoff/checkpoints/[^/]+\.md$", f) and CHECKPOINT_NEXT.search(line)
                   and (f, line[1:]) not in removed})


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
RECORD_SKELETON = "".join(f"## {name}\n\n" for name in SECTIONS)
RECORD_NAME = re.compile(r"(\.handoff/.+/)record-([^/]+)\.md$")
VERDICT_LINE = re.compile(r"(?m)^[ \t*#]*(?:AUDIT[ \t:*]*)?VERDICT\b")  # where an audit's report starts (P197)
# a QA round's verdict in ## QA: a QA heading or verdict line, or a RE-TEST verdict (qa-P197 B1)
QA_VERDICT = re.compile(rf"(?m)^[ \t*]*(?:{SECTION_QA}|RE-TEST\b[^\n]*?:[ \t]*(?:PASS|FAIL)\b)")


def sections(text: str) -> dict:
    """The sections of a one-file record, stripped; "" for one that is empty or missing (P197)."""
    parts = SECTION_HEAD.split(text)
    out = dict.fromkeys(SECTIONS, "")
    for name, body in zip(parts[1::2], parts[2::2]):
        out[name] = (out[name] + "\n" + body.strip()).strip()
    return out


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
    """P139: a records commit is refused while a task-board row still shows an item open; it is checked when the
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


def browser_check_problems(r: Path, names: list) -> list:
    """A records commit is refused when a QA record in it cites the turn folder's browser-check file and that file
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


LEDGER_ID = re.compile(r"\b\d{8}-\d{6}-[0-9a-f]{4}\b")


def ledger_ids(r: Path) -> set:
    ids = set()
    try:
        for line in (r / ".handoff" / "gateway" / "ledger.jsonl").read_text(encoding="utf-8").splitlines():
            ids.update(LEDGER_ID.findall(line[:40]))
    except OSError:
        pass
    return ids


def ledger_problems(line: str, known: set) -> list:
    """A `GATEWAY: none: failed` line cites its ledger ids and the real try count (owner, 2026-11-27)."""
    ids = sorted(set(LEDGER_ID.findall(line)))
    out = [f"ledger id not found: {i}" for i in ids if i not in known]
    if not ids:
        out.append("no ledger id")
    n = re.search(r"\b(\d+)\s+(?:try|tries)\b", line)
    if not n:
        out.append("no try count")
    elif ids and int(n.group(1)) != len(ids):
        out.append(f"try count {n.group(1)} but {len(ids)} ledger ids")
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


PROSE_FILE = re.compile(r"(^|/)((agents|sessions|commands|templates)/[^/]+|SKILL|CLAUDE)\.md$")
# Only a reason that starts with the value counts: "(secrets)", "(a secret value)", "(personal data)" (audit W2 T1).
VALUE_REASON = re.compile(r"not delegable\s*\(\s*(?:an?\s+|the\s+)?(?:secrets?|personal)\b(?!-)", re.I)


def prose_problems(r: Path, text: str, name: str) -> list:
    """`not delegable` is refused when the result's commits add rule or brief prose (owner, 2026-11-30)."""
    gw = field(text, "GATEWAY")
    if not re.match(r"none\b:?\s*not delegable", gw, re.I) or VALUE_REASON.search(gw):
        return []
    for sha in dict.fromkeys(re.findall(r"\b[0-9a-f]{7,40}\b", field(text, "COMMIT"))):
        repo = commit_repo(r, sha)
        if repo is None:
            continue
        for line in shown(repo, sha, "--numstat", "--format=").splitlines():
            added, _, path = (line.split("\t") + ["", ""])[:3]
            if added.isdigit() and int(added) and PROSE_FILE.search(path):
                return [f"GATEWAY 'not delegable' in {name} but {sha} adds rule or brief text ({path}): send "
                        f"the draft to the gateway and cite the launch id, or give a real reason"]
    return []

# Rule and roster files whose added text the GATEWAY line must name (owner, 2026-11-30, audit-P50 W1).
RULE_FILE = re.compile(r"(^|/)((agents|sessions|commands|templates)/[^/]+|SKILL|CLAUDE|ROSTER)\.md$")


def unnamed_problems(r: Path, text: str, name: str) -> list:
    """The GATEWAY line names each rule or roster file the result's commits add text to (owner, audit-P50 W1)."""
    gw = field(text, "GATEWAY")
    # Owner, 2026-12-01 (audit-P58 T1): only a line that starts with the secrets or personal reason skips the check.
    if re.match(r"none\b:?\s*" + VALUE_REASON.pattern, gw, re.I):
        return []
    low, touched = gw.lower(), {}
    for sha in dict.fromkeys(re.findall(r"\b[0-9a-f]{7,40}\b", field(text, "COMMIT"))):
        repo = commit_repo(r, sha)
        if repo is None:
            continue
        for line in shown(repo, sha, "--numstat", "--format=").splitlines():
            added, _, path = (line.split("\t") + ["", ""])[:3]
            if added.isdigit() and int(added) and RULE_FILE.search(path):
                touched.setdefault(path, sha)
    paths = [p.lower() for p in touched]
    out = []
    for path, sha in touched.items():
        p = path.lower()
        parts = p.split("/")
        # A shorter suffix names the file only when no other touched file shares it (QA P58 B2).
        short = ["/".join(parts[i:]) for i in range(1, len(parts))]
        if not (names_file(low, p, True) or any(
                names_file(low, s, False) for s in short
                if not any(o != p and (o == s or o.endswith("/" + s)) for o in paths))):
            out.append(f"GATEWAY line in {name} does not name {path} ({sha} adds text to it): "
                       f"name the file with its launch id or its reason")
    return out


PATH_TAIL = re.compile(r"[\w./-]*$")
NEGATED_NAME = re.compile(r"\b(?:not|no|without|except|never)\s+(?:the\s+|a\s+)?$")


def names_file(low: str, ref: str, strict: bool) -> bool:
    """`ref` stands in `low` as its own token, not right after a negation (QA P58 B1)."""
    before = r"(?<![\w./-])" if strict else r"(?<![\w.-])"
    # The negation may stand before a longer path that ends in `ref` ("not agents/qa.md" for "qa.md").
    return any(not NEGATED_NAME.search(re.sub(PATH_TAIL, "", low[:m.start()]))
               for m in re.finditer(before + re.escape(ref) + r"(?![\w-]|\.\w)", low))


# A stated reason must not start by negating; shared by the `late:` and `not applicable:` exemptions (QA W4, W5).
REAL_REASON = r"(?!(?:none|no|not|nothing|without|never|nobody|nope|nil|n/?a)\b|-)\S"


def late_problems(r: Path, text: str, name: str) -> list:
    """A gateway launch made after the last commit that adds rule or brief text is refused, unless the GATEWAY
    line gives `late: <why>` (owner, 2026-11-30, audit-P48 W1)."""
    gw = field(text, "GATEWAY")
    last = None  # (author time, sha, path) of the latest prose-adding commit
    for sha in dict.fromkeys(re.findall(r"\b[0-9a-f]{7,40}\b", field(text, "COMMIT"))):
        repo = commit_repo(r, sha)
        if repo is None:
            continue
        paths = [p for a, _, p in ((line.split("\t") + ["", ""])[:3]
                 for line in shown(repo, sha, "--numstat", "--format=").splitlines())
                 if a.isdigit() and int(a) and PROSE_FILE.search(p)]
        when = int(shown(repo, sha, "-s", "--format=%at").strip() or 0)
        if paths and (last is None or when > last[0]):
            last = (when, sha, paths[0])
    if last is None:
        return []
    # Owner, 2026-12-01 (P66, audit-P63 W1): `late:` covers only its own clause; naming a later commit is no
    # exemption (owner, audit-P66 T1: "0 = remove it").
    for c in top_clauses(gw):
        # `late:` counts only at the start of a clause or after "," or "(", with a reason that does not negate (QA W4).
        if re.search(r"(?:^|[;,(])\s*late:\s*" + REAL_REASON, c, re.I):
            continue
        for lid in re.findall(r"\b(\d{8}-\d{6})-[0-9a-f]{4}\b", c):
            at = datetime.datetime.strptime(lid, "%Y%m%d-%H%M%S").timestamp()  # ids are local time
            if at > last[0]:
                return [f"GATEWAY launch {lid} in {name} is later than {last[1]}, which adds rule or brief text "
                        f"({last[2]}): send the draft before the build, or give the reason as `late: <why>` "
                        f"in the same clause"]
    return []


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
# "on top of <commit>" or "on top of origin/main <commit>" names the commit the work started from (P178).
BASE = re.compile(r"\bon top of (?:[\w.-]+/[\w./-]+ )?([0-9a-f]{7,40})\b")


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
    (owner, 2026-12-08, audit-170 W1) is refused. A staged QA record checks its result file too: a result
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
    """The problems of each RED WITHOUT FIX line in one result file's text, for the records commit and the audit
    brief (P125)."""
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
    fixes = [[s for s in re.findall(r"\b[0-9a-f]{7,40}\b", v.lower()) if commit_repo(r, s)]
             for k, v in red_values(text, ID_HEAD) if k.lower() == "fix"]
    return all(fixes) and sha[:7].lower() not in {s[:7] for f in fixes for s in f}


def fix_proof_problems(r: Path, n: str, text: str, fix) -> list:
    """A bug fix needs proof its test failed without it (owner, 2026-12-12, P149). A result is blocked when a commit
    adds tests and there is no proof they failed without it (owner, 2026-12-13, P178). This holds fix or not, and the
    proof is a RED_PROOF line naming the commit (P178), or a NONE_PROOF line naming it (P182) where none_ok allows it.
    The commits are every id on every FIX and COMMIT line, wrapped lines included, and every id written anywhere
    in the file whose commit is on no remote (P178). An id after "on top of" is a base and is not asked, only when,
    where its ids are read from (the whole file for a commit on no remote, the FIX and COMMIT lines for a pushed one),
    every mention of it is one and it is an ancestor of another commit named there. That hides no more than leaving the id out does
    (P178)."""
    reds = red_values(text)
    if not reds:  # with no FIX line the caller already reports the missing line (P178)
        return [f"no proof for the fix in {n}: it has a FIX line and no RED WITHOUT FIX line; write {PROOF_FORM}, "
                f"or, where no commit adds a test, RED WITHOUT FIX: not applicable: <why>"] if fix else []
    proven = {m.group(1)[:7] for label, v in reds if not label.strip() and (m := RED_PROOF.fullmatch(v))}
    proven |= {m.group(1)[:7] for label, v in reds if not label.strip() and (m := NONE_PROOF.match(v))
               and none_ok(r, text, m.group(1))}
    def mentions(s: str) -> list:  # (ids, bases) in s; git reads an upper-case id too (P178)
        s = s.lower()
        return [[x[:7] for x in re.findall(p, s)] for p in (r"\b[0-9a-f]{7,40}\b", BASE)]

    lined = mentions(" ".join(v for _, v in red_values(text, ID_HEAD)))
    every = mentions(text)
    found = {s: commit_repo(r, s) for s in every[0]}
    out = []
    for sha, repo in found.items():
        if not repo or sha in proven:
            continue
        pushed = run_git(repo, "branch", "-r", "--contains", sha, check=False).strip()
        if pushed and sha not in lined[0]:
            continue  # prose about an older commit (P178)
        ids, bases = lined if pushed else every
        if ids.count(sha) == bases.count(sha) and any(
                o not in bases and found[o] == repo and subprocess.run(
                    ["git", "-C", str(repo), "merge-base", "--is-ancestor", sha, o], capture_output=True).returncode == 0
                for o in ids):
            continue
        diff = subprocess.run(["git", "-C", str(repo), "show", "--format=", "-U0", sha, "--", ".",
                               ":(exclude)*.md"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
        if ADDED_TEST.search(diff) or TEST_FILE.search(diff):
            more = next((v[m.end():] for _, v in reds if (m := RED_PROOF.match(v)) and m.group(1)[:7] == sha), "")
            out.append(f"no proof for the change in {n}: commit {sha} adds tests that no RED WITHOUT FIX line "
                       f"covers; write {PROOF_FORM.replace('<commit>', sha)}"
                       + (f", or, for a test of something that already worked, RED WITHOUT FIX: {sha}: none: <why>"
                          if none_ok(r, text, sha) else "")
                       +(f"; its line goes on after the quote with '{more.strip()[:50]}': put a blank line or an "
                          f"upper-case FIELD: line after the quote" if more else ""))
    return out


def left_out_problems(r: Path) -> list:
    """Owner, 2026-12-08 (audit-166 W1): stop while the legal notes or a turn's browser-pass.md has uncommitted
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


# P173: the added lines of a browser-pass.md say which screenshots were looked at, or why none
# The value starts with a backticked name or id (any form), or `none looked at` and a reason (P173).
# A backticked value with no letter or digit, or one that opens with a word for "nothing" (after any
# punctuation), is not a name; one that ends in an image file extension is a name whatever it opens with.
# shortcut: a fixed word list, so another word for "nothing" in backticks still passes; add it here when one shows up.
NOT_A_NAME = r"(?:none|nothing|nil|null|no|not|never|nope|n[/.]?a|tbd|todo|skipped|unchecked|unknown|did|didn'?t|0+)"
SCREENSHOTS_SEEN = re.compile(
    r"^\s*(?:-\s+)?SCREENSHOTS:\s*(?:`?none looked at`?\s*[:;,(\u2014\u2013-]\s*\w"
    r"|`[^`<>]*\w\.(?:png|jpe?g|gif|webp|svg|bmp|avif)\s*`"
    r"|`(?!(?:[^\w`]|_)*" + NOT_A_NAME + r"(?:\s|(?:[^\w`]|_)*`))[^`<>]*[^\W_][^`<>]*`)", re.I)


def screenshot_problems(diff: str) -> list:
    """Owner, 2026-12-13 (M0314, P173): stop when a browser-pass.md gains lines that name no screenshot looked at."""
    added = {}
    for fname, line in added_by_file(diff):
        if fname.endswith("/browser-pass.md") and line[1:].strip():
            added.setdefault(fname, []).append(line[1:])
    return [f"{fname} names no screenshot looked at: add a line `SCREENSHOTS:` with each file name or id in backticks"
            " (SCREENSHOTS: `home.png`, `ucum4h`) or `SCREENSHOTS: none looked at: <why>`"
            for fname, lines in added.items() if not any(SCREENSHOTS_SEEN.match(x) for x in lines)]


def screenshot_selftest() -> None:
    def diff(*lines: str) -> str:
        head = "diff --git a/.handoff/t/browser-pass.md b/.handoff/t/browser-pass.md\n+++ b/.handoff/t/browser-pass.md\n@@ -0,0 +1 @@\n"
        return head + "".join(f"+{x}\n" for x in lines)

    assert screenshot_problems(diff("Seen: 768 light", "SCREENSHOTS: `1795572355370-09zlkh`")) == []
    for good in ("none looked at: measured only", "`ucum4h`, `yfdlkk`", "`yfdlkk`", "`abcdef`, `ghijkl`",
                 "`1795572355370`", "`ss_12`", "`a1b2c`", "`home.svg`", "`home.png`"):
        assert screenshot_problems(diff(f"SCREENSHOTS: {good}")) == [], good
        assert screenshot_problems(diff(f"- SCREENSHOTS: {good}")) == [], good
    for good in ("`no.png`", "`none.png`", "`notes-768.png`", "`not_seen.png`", "`007abc`", "`Screen 2 at 10.14.png`",
                 "`none looked at`: measured only", "`none looked at: measured only`",
                 "`No rooms 375.png`", "`not signed in.jpg`", "`(none).PNG`", "`n.a.b`"):
        assert screenshot_problems(diff(f"SCREENSHOTS: {good}")) == [], good
    for bad in ("`none looked at`", "`none`", "`None.`", "`n/a`", "`N/A`", "`nothing`", "`-`", "``", "` `", "`...`", "`_`",
                "`nil`", "`0`", "`TBD`", "`skipped`", "`not looked at`", "`no screenshot file`", "`did not look`",
                "`none looked at`:", "`none`, `home.png`", "`(none)`", "`[none]`", "`'none'`", "`*none*`", "`n.a.`",
                "`n.a`", "`_none_`", "`- none`", "`(n/a)`", "`no rooms 375.png.`"):
        assert len(screenshot_problems(diff(f"SCREENSHOTS: {bad}"))) == 1, bad
    assert len(screenshot_problems(diff("Seen: 768 light"))) == 1
    for bad in ("", "none", "none.", "none looked at:", "none looked at: <why>", "none looked at yet", "nothing", "nil",
                "-", "0", "nope", "never looked", "did not look", "skipped", "unchecked", "TBD", "n/a", "not applicable",
                "no screenshot file", "<the files you looked at>", "`<the files you looked at>`", "home.png",
                "not looked, 1280px only measured", "nothing at 1280px", "did not open home.png",
                "did not open `home.png`", "not looked at (ran out of time on step12)"):
        assert len(screenshot_problems(diff(f"SCREENSHOTS: {bad}"))) == 1, bad


# P200: the ladder of P151, and the one form a repeat attempt takes, on its MODEL line
LADDER = ("haiku", "sonnet", "opus", "fable")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
ATTEMPT_LINE = re.compile(r"(?m)^\W*MODEL\**\s*:(.*?)\b((?i:attempt)\b.*?)\s*$")
ATTEMPT_FORM = "MODEL: <model> (<Name> session), attempt <n> after <model the failed attempt ran on>"
# P200: QA's verdict lines, "QA: FAIL" or "RE-TEST <commit>: PASS"; attempts_due counts runs from them (P204)
QA_ROUND = re.compile(r"(?m)^[ \t*#>-]*(?:QA|RE-TEST\b[^\n:]*):[ \t*]*(PASS|FAIL)\b")


def rank(s: str):
    """(rung, effort) of the one ladder model `s` names, effort -1 where unnamed; None for no model or two (P200)."""
    words = re.findall(r"[a-z]+", s.lower())
    rungs = {LADDER.index(w) for w in words if w in LADDER}
    if len(rungs) != 1:
        return None
    return rungs.pop(), max((EFFORTS.index(w) for w in words if w in EFFORTS), default=-1)


def attempts_due(qa: str, lines: bool = False) -> int:
    """How many attempts QA has judged (P200): one failed round per QA run (owner, 2026-12-14). A failed run is a
    `QA: FAIL` line; `RE-TEST` lines add nothing, but a text with no `QA:` line and a failed `RE-TEST` line is one
    failed run. A last verdict line that is a PASS, of either kind, adds the attempt it judged, unless it re-judged
    a failed build: the last `QA:` line is a PASS and every passing `RE-TEST` line below it names only commits that
    `RE-TEST` lines above it failed, every id on a line counted. `lines`, for the old two-file `qa-<piece>.md`, counts every FAIL line as it
    always did, never lower (P204)."""
    found = [("RE-TEST" in m[0], m[1], re.findall(r"\b[0-9a-f]{7}", m[0]) or [""]) for m in QA_ROUND.finditer(qa)]
    every, own = [v for _, v, _ in found], [v for retest, v, _ in found if not retest]
    fails = every.count("FAIL") if lines else own.count("FAIL") if own else int("FAIL" in every)
    passed = every[-1:] == ["PASS"]
    if passed and own[-1:] == ["PASS"] and not lines:
        k = max(i for i, (retest, _, _) in enumerate(found) if not retest)
        failed = {s for retest, v, ids in found[:k] if retest and v == "FAIL" for s in ids if s}
        again = [s for _, v, ids in found[k + 1:] if v == "PASS" for s in ids]
        passed = not (again and set(again) <= failed)
    return fails + passed


def retest_problems(qa: str, old_qa: str, n: str) -> list:
    """P204: a records commit that adds a failed RE-TEST line to ## QA adds a `QA: FAIL` line too, as RE-TEST lines
    add nothing under an earlier run's `QA:` line. It asks one for the commit, not one per run: a second failed run
    added in the same commit as a RE-TEST line alone passes, and counts as nothing (qa-P204 B6)."""
    fails = lambda t, retest: collections.Counter(m[0].strip() for m in QA_ROUND.finditer(t)
                                                  if m[1] == "FAIL" and ("RE-TEST" in m[0]) == retest)
    if fails(qa, True) - fails(old_qa, True) and sum(fails(qa, False).values()) <= sum(fails(old_qa, False).values()):
        return [f"{n} adds a RE-TEST <commit>: FAIL line under ## QA with no new QA: FAIL line: "
                f"a failed QA run writes one QA: FAIL line (P204)"]
    return []


def attempt_problems(text: str, before: str, qa: str, old_qa: str, n: str, lines: bool = False) -> list:
    """P200: from attempt 3 the model is higher than the failed one (P151; on fable, more effort), and the MODEL
    lines reach the attempt QA's verdicts show, from attempt 2. `before` and `old_qa` are the text at HEAD: a
    record with no new verdict round and no new COMMIT or FIX id is not asked, so old records pass. `lines` is
    attempts_due's (P204)."""
    out, numbers = [], []
    if re.search(r"(?mi)^\W*ATTEMPT\**\s*:", text):
        out.append(f"the attempt goes on the MODEL line in {n}: {ATTEMPT_FORM}")
    for model, said in ATTEMPT_LINE.findall(text):
        m = re.fullmatch(r"attempt (\d+) after ([^;()]+)", said.rstrip("."), re.I)
        if not m:
            out.append(f"cannot read the attempt in {n}: {said[:40]}; write {ATTEMPT_FORM}")
            continue
        numbers.append(int(m[1]))
        now, was = rank(model), rank(m[2])
        if not now or not was:
            out.append(f"name one of {', '.join(LADDER)} on each side of the attempt in {n}: {said[:40]}")
        elif int(m[1]) >= 3 and not (now[0] > was[0] or now[0] == was[0] == 3 and -1 < was[1] < now[1]):
            out.append(f"the model did not go up in {n}: attempt {m[1]} after {m[2][:30]} runs one rung higher, "
                       f"on fable with more effort, both named (P151)")
    hexes = lambda t: re.findall(r"\b[0-9a-f]{7,40}\b", t)
    rows = lambda t: re.findall(r"(?m)^(?:COMMIT|FIX)\b.*$", t)
    ids = lambda t: set(hexes(" ".join(rows(t))))
    due, was = attempts_due(qa, lines), attempts_due(old_qa, lines)
    new, runs = due > was, max(due, was)
    # a new commit after a committed FAIL is the next attempt, whatever QA wrote since (P204)
    if QA_ROUND.findall(old_qa)[-1:] == ["FAIL"] and ids(text) - ids(before):
        due, new = max(due, was + 1), True
    # qa-P204 B5: so is a new commit first written on a COMMIT or FIX line below the last commit ## QA names, when
    # the last verdict line is a FAIL: it was built after every run there, staged or at HEAD, whatever this commit
    # holds. An id beside a named one on its line (the commit it started from) is not below it.
    first = {s: k for k, row in reversed(list(enumerate(rows(text)))) for s in hexes(row)}  # each id's first line
    seen = {s[:7] for s in hexes(qa + old_qa)}
    judged = [k for s, k in first.items() if s[:7] in seen]
    if QA_ROUND.findall(qa)[-1:] == ["FAIL"] and judged and {s for s in first if first[s] > max(judged)} - ids(before):
        due, new = runs + 1, True
    if new and due >= 2 and max(numbers, default=0) < due:
        out.append(f"{n} needs attempt {due} or later on a MODEL line, as QA's verdicts show: {ATTEMPT_FORM}")
    return out


def record_problems(r: Path, names: list) -> list:
    """Checks on staged result files (owner, 2026-11-27): FILES vs the commit, MEMORY ids committed,
    a FIX re-tested by QA, quoted owner answers on record."""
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
        # P137: a result file with no commit id is refused; the id is on its COMMIT line or in its first 8 lines.
        # A date or a plain number is no id: it needs a letter and a digit, or to be a commit on this machine.
        head = field(text, "COMMIT") + " " + "\n".join(text.splitlines()[:8])
        # P138: `COMMIT: not applicable: <why>` passes for a piece that builds nothing; the reason needs at least 4 characters, no word count is checked
        na = re.match(r"not applicable:\s*\w[^\n]{3,}", field(text, "COMMIT"), re.I)
        if not na and not any(re.search(r"[a-f]", s) and re.search(r"\d", s) or commit_repo(r, s)
                              for s in re.findall(r"\b[0-9a-f]{7,40}\b", head)):
            out.append(f"no commit id in {n}: add a line COMMIT: <id>, or name the id in its first lines")
        # P187: a result file with no MODEL line is refused (owner, 2026-12-13).
        if not re.search(r"(?m)^MODEL:[ \t]*\S", text):
            out.append(f"{n} has no MODEL line: add MODEL: <the model that did the work> (<Name> session)")
        out += files_problems(r, text, n)
        out += prose_problems(r, text, n)
        out += late_problems(r, text, n)
        out += unnamed_problems(r, text, n)
        for mid in re.findall(r"\bM\d{3,}\b", field(text, "MEMORY")):
            if f'"id": "{mid}"' not in memory:
                out.append(f"MEMORY {mid} not in the committed memory file ({n}); stage .handoff/memory/agent-memory.jsonl")
        # PS10: each FIX line is checked against the commit of its own entry: the nearest COMMIT: line above it (the first when none)
        commits = [(c.start(), re.search(r"\b[0-9a-f]{7,40}\b", c.group(1))) for c in re.finditer(r"(?m)^COMMIT:\s*(.*)$", text)]
        fixed = {}  # 7-char commit id -> True, one per commit a FIX line belongs to
        for f in re.finditer(r"(?m)^FIX\b", text):
            above = [s for p, s in commits if p < f.start()]
            own = above[-1] if above else (commits[0][1] if commits else None)
            if own:
                fixed[own.group(0)[:7]] = True
        qa = parts["QA"] if record else staged_text(r, f"{folder}qa-{piece}.md")
        old = run_git(r, "show", f"HEAD:{n}", check=False)
        old_qa = sections(old)["QA"] if record else run_git(r, "show", f"HEAD:{folder}qa-{piece}.md", check=False)
        out += attempt_problems(text, sections(old)["Result"] if record else old, qa, old_qa, n, not record)
        out += retest_problems(qa, old_qa, n) if record else []
        for k, short in enumerate(fixed):
            passes = lambda s: re.search(rf"RE-TEST\s+{s}[0-9a-f]*:\s*PASS\b", qa)
            # PS19: a re-test that really failed is superseded by a later fix commit of this record that passed
            superseded = (re.search(rf"(?m)^[ \t*#>-]*SUPERSEDED\s+{short}[0-9a-f]*:", qa)
                          and re.search(rf"RE-TEST\s+{short}[0-9a-f]*:\s*FAIL\b", qa)
                          and any(passes(later) for later in list(fixed)[k + 1:]))
            if not passes(short) and not superseded:
                where = "its ## QA section" if record else f"qa-{piece}.md"
                out.append(f"FIX in {n} but {where} has no RE-TEST {short}: PASS")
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
    """L0001 (owner, 2026-12-03): an audit brief's result files are tracked, with GATEWAY, MODEL and a quoted red run."""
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
        # P84: shortened file names in an audit brief are refused (owner, 2026-12-03); the two forms checked, a slash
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
            out += [f"{p} has no {k} line (audit brief {n})" for k in ("GATEWAY", "MODEL") if not re.search(rf"(?m)^{k}:", text)]
            reds = [v for _, v in red_values(text)]
            if not any(QUOTED.search(v) or NONE_PROOF.match(v)
                       or re.search(r"not applicable\s*:\s*" + REAL_REASON, v, re.I) for v in reds):
                out.append(f"{p} has no RED WITHOUT FIX quote of its test failing without the fix (audit brief {n})")
            out += [f"{x} (audit brief {n})" for x in red_line_problems(r, p, text)]  # P125: every line, not one
            out += [f"{p} names {d}, a design brief, proposal or plan git does not track; stage it (audit brief {n})"
                    for d in named_design_files(folder, text) if (r / d).is_file() and not tracked(r, d)]
    return out


DESIGN_FILE = re.compile(r"[\w./-]*\w(?:-brief|-proposal|-plan)\.md|[\w./-]*\bplan-[\w.-]*\w\.md")


def named_design_files(folder: str, text: str) -> list:
    """L0007 (owner, 2026-12-03): design briefs, proposals and plans a result names; only one on disk but untracked
    is refused (owner, 2026-12-03, audit-L0007 T1). A bare name is looked up in the brief's folder (builder's choice)."""
    names = {m.removeprefix("./") for m in DESIGN_FILE.findall(text)}
    return sorted(n if "/" in n else folder + n for n in names if not n.rsplit("/", 1)[-1].startswith("brief-audit-"))


@once
def tracked(r: Path, p: str) -> bool:
    return not subprocess.run(["git", "-C", str(r), "ls-files", "--error-unmatch", p], capture_output=True).returncode


# A full git commit id (40 lowercase hex) on a line that talks about git is not a secret.
GIT_SHA = re.compile(r"\b[0-9a-f]{40}\b")
GIT_WORD = re.compile(r"\b(git|commit|sha|ls-remote|push|merge|rev-parse|HEAD|origin)\b", re.I)
# P158 (owner, 2026-12-12): nor is one that is a middle part of a web link's path (a source permalink); a token
# after "?", "#" or "=" is still stopped. The builder's limits, not the owner's: the link ending just before the id
# is plain (no port, "user@" or "%"), and no "?", "#" or "=" stands anywhere before it in its unbroken word, so one
# typed inside another link's query or fragment does not count, quoted or bracketed there or not.
URL_SHA = re.compile(r"(?<!\S)([^\s?#=]*https?://[\w.-]+(?:/[\w.~+-]+)*/)[0-9a-f]{40}(?=/[\w.~+-])")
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


def setting_values(text: str) -> set:
    """The values of 6 or more characters in one settings file: NAME=value and NAME: value lines, quoted strings
    that are not keys, the password inside a URL, and a bare value: the file's only line, or a line with no space
    and a digit in it."""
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


@functools.lru_cache(maxsize=None)
def settings_values(repo: str) -> frozenset:
    """The values in the repo's secret settings files: its untracked or ignored SETTINGS_FILES, in this checkout
    and in the main one behind a worktree. Only ever used to stop a line; never printed."""
    top = Path(run_git(repo, "rev-parse", "--show-toplevel").strip())
    common = Path(run_git(top, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    found = set()
    for base in {top, common.parent if common.name == ".git" else top}:
        names = run_git(base, "ls-files", "-o", "-z", "--", *(f":(glob)**/{p}" for p in SETTINGS_FILES),
                        ":(exclude,glob)**/node_modules/**")
        for n in filter(None, names.split("\0")):
            raw = (base / n).read_bytes()
            utf16 = raw[:2] in (b"\xff\xfe", b"\xfe\xff")
            found |= setting_values(raw.decode("utf-16" if utf16 else "utf-8-sig", errors="replace"))
    return frozenset(found)


def added_by_file(diff: str):
    """(file, added line) pairs of a git diff. A "+++" line names a file only before that file's first hunk, so an
    added line cannot pass itself off as another file."""
    name, header = "", True
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            name, header = "", True
        elif line.startswith("@@"):
            header = False
        elif header and line.startswith("+++ "):
            name = (line[6:] if line.startswith("+++ b/") else line[4:]).rstrip("\t\r")
        elif not header and line.startswith("+"):
            yield name, line


def shaped_secret(line: str, path: str = "", repo=None) -> bool:
    """A secret shape in one added line, as both commit guards read it: a full git id on a git line is not one,
    nor is a line that only reads a password from the environment (owner, 2026-12-09), nor a value written as
    code (P120, limits above CODE_VALUE). Where a made-up value may stand, such a line is one only if it holds
    a real key format or a value from the repo's secret settings files (owner, 2026-12-09, P124). Those places
    are the MADE_UP_OK paths, and only with the repo given (P124). A commit id in a web link's path is not one
    either (URL_SHA, P158). Nor is a bare literal or a quote-free call (P196, above LITERAL)."""
    line = URL_SHA.sub(r"\1gitsha", line)
    if GIT_WORD.search(line):
        line = GIT_SHA.sub("gitsha", line)
    source = SOURCE_FILE.search(path)
    py = path.endswith(".py")
    code = (LITERAL_IN_PY if py else LITERAL_IN_CODE if source else LITERAL_IN_FILE).sub(r"\1 ", ENV_READ.sub(r"\1", line))
    if source:
        code = (CALL_IN_PY if py else CALL_VALUE).sub(r"\1 ", code)
    if path.endswith((".ts", ".tsx")):
        code = TYPE_ONLY.sub(" ", code)
    if not SECRET.search(CODE_VALUE.sub(" ", code)):
        return False
    if repo is None or not MADE_UP_OK.search(path):
        return True
    return bool(KEY_FORMAT.search(line)) or any(v in line for v in settings_values(str(repo)))

# The allowed reasons for skipping the gateway (SKILL.md "Delegation first", Record line).
GATEWAY_NONE = re.compile(r"\s*GATEWAY:\s*none\b:?\s*(.*)$", re.I)
GATEWAY_REASONS = ("not delegable", "gateway refused", "gateway unreachable", "failed twice")
HERE_PART = re.compile(r"\b(?:drafted|written|done|made|kept)\s+here\b", re.I)
def top_clauses(s: str) -> list:
    """`s` split on the ";" outside parentheses (qa-P63 B1)."""
    d, parts, cur = 0, [], ""
    for c in s:
        if c == ";" and d == 0:
            parts.append(cur)
            cur = ""
            continue
        d = d + 1 if c == "(" else max(0, d - 1) if c == ")" else d
        cur += c
    return parts + [cur]


HERE_REASON = re.compile(r"\b\d{8}-\d{6}-[0-9a-f]{4}\b|not delegable|refused|unreachable|failed twice|rate.?limit|\bslip:", re.I)  # slip: owner, 2026-12-01 (P64)
# What stays here (SKILL.md "Delegation first"); drafts around a run (test lists, write-ups) are delegable.
STAYS_HERE = re.compile(r"\b(auth\w*|permission\w*|payment\w*|database\w*|migration\w*|secret\w*|personal|"
                        r"owner questions?|questions? (to|for) the owner|approvals?|push\w*|deploy\w*|re-?run only|"
                        r"running (commands?|tests?|commands or tests)|run (the )?(commands?|tests?)|"
                        r"(reading|writing|reading or writing) files?|browsers?)\b", re.I)


# Owner, 2026-12-09: a reason-line stop and a title-left-a-piece-out stop are fixed and committed without asking.
SELF_FIX = ("GATEWAY reason ", "GATEWAY 'not delegable'", "GATEWAY part done here", "records commit carries ")


def stop_line(probs: list) -> str:
    if all(p.startswith(SELF_FIX) for p in probs):
        return "STOP: do not commit yet; fix what is listed and run it again (no need to ask the owner)"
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


def slip_counts(h: Path) -> dict:
    """Owner, 2026-12-01 (P67, audit-P64 W1): `slip:` clauses on GATEWAY lines, as {source: {date: count}}.
    Source: the "(<Name> session)" on the MODEL line, else the turn folder; date: the first launch id's day."""
    out = {}
    for f in sorted(h.glob("*/*.md")):
        if f.parent.name in SKIP_DIRS | {"checkpoints"}:
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        # P190: a combined record has its own MODEL and GATEWAY lines in its QA and AUDIT sections
        for part in (SECTION_HEAD.split(text)[::2] if f.name.startswith("record-")
                     else re.split(rf"(?m)^(?={SECTION_QA}|{SECTION_AUDIT})", text)):
            g = field(part, "GATEWAY")
            n = sum(1 for c in top_clauses(g) if re.search(r"\bslip:", c, re.I))
            if not n:
                continue
            m = re.search(r"\(([^()]*?)\s+session\)", field(part, "MODEL"), re.I)
            src = m.group(1).strip() if m and m.group(1).strip().lower() not in ("", "this") else f.parent.name  # qa-P67 B1
            d = re.search(r"\b(\d{4})(\d\d)(\d\d)-\d{6}-[0-9a-f]{4}\b", g)
            day = "-".join(d.groups()) if d else record_day(h, f)  # audit-P67 T2: no launch id, the record's own day
            out.setdefault(src, {})
            out[src][day] = out[src].get(day, 0) + n
    return out


def record_day(h: Path, f: Path) -> str:
    """The day `f` was first committed in the repo holding `h`, else the day it was last modified."""
    added = run_git(h.parent, "log", "--follow", "--diff-filter=A", "--format=%as", "--",  # --follow: qa-P67 B2
                    str(f.relative_to(h.parent)), check=False)
    days = [l for l in added.splitlines() if l.strip()]
    return days[-1] if days else datetime.date.fromtimestamp(f.stat().st_mtime).isoformat()


def rec_slips(_a) -> None:
    counts = slip_counts(handoff())
    for src, days in sorted(counts.items(), key=lambda x: (-sum(x[1].values()), x[0])):
        print(f"{src}: {sum(days.values())} ({', '.join(f'{d}: {n}' for d, n in sorted(days.items()))})")
    if not counts:
        print("no slip: clauses recorded")


def slips_selftest() -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        h = Path(tmp)
        for d in ("t1", "t2", "gateway"):
            (h / d).mkdir()
        (h / "t1" / "result-A.md").write_text(
            "MODEL: x (Developer session)\nGATEWAY: 20261201-101010-abcd code pass; the test written here, slip: "
            "forgot; the doc written here, slip: forgot (it was late; not sent)\n", encoding="utf-8")
        (h / "t1" / "result-B.md").write_text("MODEL: x (this session)\nGATEWAY: none: slip: y\nRULE: slip: z\n", encoding="utf-8")
        (h / "t2" / "result-C.md").write_text("GATEWAY: 20261130-090000-0a0a copy pass\n", encoding="utf-8")
        (h / "t2" / "result-D.md").write_text("MODEL: z ( session)\nGATEWAY: slip: x\n", encoding="utf-8")  # qa-P67 B1
        (h / "gateway" / "x.md").write_text("GATEWAY: slip: not a record\n", encoding="utf-8")
        got = slip_counts(h)
        today = datetime.date.today().isoformat()  # not a git repo: the file's modified day (audit-P67 T2)
        assert got == {"Developer": {"2026-12-01": 2}, "t1": {today: 1}, "t2": {today: 1}}, got
        (h / "t2" / "result-E.md").write_text(
            "MODEL: a (Developer session)\nGATEWAY: 20261201-101010-abcd code pass\n\n## QA\nQA: PASS\n"
            "MODEL: b (QA Engineer session)\nGATEWAY: 20261202-101010-abcd code pass, slip: b\n", encoding="utf-8")
        got = slip_counts(h)
        assert got.get("QA Engineer") == {"2026-12-02": 1}, ("P190: the QA section of a combined record", got)
        # qa-P67 B2: a renamed record keeps the day it was first committed.
        import os as _os
        git = ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@t"]
        old = {**_os.environ, "GIT_AUTHOR_DATE": "2026-11-20T10:00:00", "GIT_COMMITTER_DATE": "2026-11-20T10:00:00"}
        subprocess.run(git + ["init", "-q"], check=True)
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-qm", "a"], check=True, env=old)
        subprocess.run(git + ["mv", "t1/result-B.md", "t1/result-B2.md"], check=True)
        subprocess.run(git + ["commit", "-qm", "b"], check=True)
        # record_day looks in the repo holding the records folder's parent: tmp, as for a folder tmp/x
        assert record_day(h / "x", h / "t1" / "result-B2.md") == "2026-11-20", record_day(h / "x", h / "t1" / "result-B2.md")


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
        (r / "out.txt").write_text("x\n", encoding="utf-8")
        (r / ".handoff" / "b.md").write_text("api_key = zqvalsecret123\n", encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff", "out.txt"], check=True)
        probs = commit_problems(r)
        assert "blocked name: .handoff/gateway/maps/m.json" in probs, probs
        assert "outside .handoff/: out.txt" in probs, probs
        assert "secret shape in .handoff/b.md" in probs, probs
        assert not any("zqvalsecret" in x for x in probs)
        (r / ".handoff" / "gateway").mkdir(exist_ok=True)
        (r / ".handoff" / "gateway" / "ledger.jsonl").write_text(
            '{"id": "20261125-090740-e100"}\n{"id": "20261125-090741-e101"}\n', encoding="utf-8")
        (r / ".handoff" / "c.md").write_text(
            "GATEWAY: none: not delegable (database migration)\n"
            "GATEWAY: none: failed twice (2 tries: 20261125-090740-e100, 20261125-090741-e101)\n"
            "GATEWAY: none: gateway unreachable (worker)\nGATEWAY: 2026-ab12 copy pass\n", encoding="utf-8")
        (r / ".handoff" / "d.md").write_text("GATEWAY: none: small change, nothing to draft\n", encoding="utf-8")
        (r / ".handoff" / "e.md").write_text("GATEWAY: none\n", encoding="utf-8")
        (r / ".handoff" / "e2.md").write_text("GATEWAY: none: not delegable (writing a test list)\n", encoding="utf-8")
        (r / ".handoff" / "e3.md").write_text(
            "GATEWAY: 20261125-090740-e100 code pass; the SKILL.md line was drafted here, a slip\n"
            "GATEWAY: 20261125-090740-e100 code pass; the docs line written here (20261125-090741-e101 rate-limited)\n"
            "GATEWAY: the auth check kept here (not delegable: auth)\n"
            "GATEWAY: 20261125-090740-e100 code pass; the test written here, slip: it restates the guard\n"
            "GATEWAY: none: failed twice (2 tries: 20261125-090740-e100, 20261125-090741-e101); the text was written here\n"
            "GATEWAY: 20261125-090740-e100 code fail (wrong shape; the plain version written here was used)\n",
            encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        probs = commit_problems(r)
        assert not any("c.md" in x for x in probs), probs
        assert any("e2.md" in x and "names nothing that stays here" in x for x in probs), probs
        assert "GATEWAY reason not allowed in .handoff/d.md: small change, nothing to draft" in probs, probs
        assert "GATEWAY reason not allowed in .handoff/e.md: (none)" in probs, probs
        assert "no need to ask" in stop_line(["GATEWAY reason not allowed in x: y"]), "reason line fixes itself"
        assert stop_line(["GATEWAY reason not allowed in x: y", "secret shape in z"]).endswith("tell the owner")
        here = [x for x in probs if "e3.md" in x]
        assert top_clauses("a (b; c); d)") == ["a (b; c)", " d)"], "qa-P63 B1: split outside parentheses only"
        assert here == ["GATEWAY part done here without a launch id or an allowed reason in .handoff/e3.md: "
                        "the SKILL.md line was drafted here, a slip"], ("P63", here)
        sha = "330e1a47f7908561464c89a7ca89f29670d2ba92"
        (r / ".handoff" / "f.md").write_text(f"- `git push`: ls-remote: {sha}\n", encoding="utf-8")
        (r / ".handoff" / "g.md").write_text(f"note {sha}\n", encoding="utf-8")
        (r / ".handoff" / "h.md").write_text(f"commit token = {sha}\n", encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        probs = commit_problems(r)
        assert "secret shape in .handoff/f.md" not in probs, probs
        assert "secret shape in .handoff/g.md" in probs, "a bare 40-hex with no git word still counts"
        assert "secret shape in .handoff/h.md" in probs, "token = <value> still counts on a git line"
        kw = "pass" + "word"  # built here: the commit guard refuses these shapes spelled out
        (r / ".handoff" / "i.md").write_text(f"    {kw}: process.env.DB_PASSWORD,\n", encoding="utf-8")
        (r / ".handoff" / "j.md").write_text(f"    {kw}: process.env.DB_PASSWORD || 'zq-typed',\n", encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        probs = commit_problems(r)
        assert "secret shape in .handoff/i.md" not in probs, ("P116", probs)
        assert "secret shape in .handoff/j.md" in probs, ("P116: a typed fallback still counts", probs)
        # Owner, 2026-11-27: FILES vs commit, MEMORY committed, FIX re-tested, owner quotes on record, ledger ids.
        subprocess.run(git + ["reset", "-q"], check=True)
        for f in ("b.md", "c.md", "d.md", "e.md", "e2.md", "e3.md", "f.md", "g.md", "h.md"):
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
        (t / "note.md").write_text("GATEWAY: none: failed twice (2 tries, 20261125-090740-e100)\n"
                                   "GATEWAY: none: failed twice (1 try, 20261125-090740-e100)\n", encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        probs = commit_problems(r)
        n = ".handoff/t1/result-P1.md"
        assert not any("no commit id" in x for x in probs), probs  # P137: a COMMIT line with an id passes
        assert f"FILES misses x/y.md (in {sha}) in {n}" in probs, probs
        assert f"FILES names x/b.py, not in {sha}, in {n}" in probs, probs
        assert not any("zz.py" in x or "x/a.py" in x for x in probs), "parenthesised names and matches pass"
        assert any("MEMORY M0002" in x for x in probs) and not any("MEMORY M0001" in x for x in probs), probs
        assert f"FIX in {n} but qa-P1.md has no RE-TEST {sha[:7]}: PASS" in probs, probs
        assert any("owner answer not in answers.md" in x and "Use red." in x for x in probs), probs
        assert not any("Keep the panel" in x for x in probs), probs
        assert any("try count 2 but 1 ledger ids" in x for x in probs), probs
        assert sum("GATEWAY failed line" in x for x in probs) == 1, probs
        mem = r / ".handoff" / "memory" / "agent-memory.jsonl"
        mem.write_text('{"id": "M0001", "kind": "setup-change", "text": "owner: \\"Keep the panel on the left.\\""}\n',
                       encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        probs = commit_problems(r)  # audit-P49 W1: each owner line is quoted in a setup-change entry
        assert any("not quoted in a setup-change memory entry" in x and "Use red." in x for x in probs), probs
        assert not any("not quoted" in x and "Keep the panel" in x for x in probs), probs
        mem.write_text('{"id": "M0001", "text": "x"}\n', encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        (t / "qa-P1.md").write_text(f"QA: FAIL B1\n## RE-TEST {sha}\nRE-TEST {sha}: FAIL\n", encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        assert any("RE-TEST" in x for x in commit_problems(r)), "a FAIL re-test is not done (audit W T3)"
        (t / "qa-P1.md").write_text(f"QA: FAIL B1\n## RE-TEST {sha}\nRE-TEST {sha}: PASS\n", encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        assert not any("RE-TEST" in x for x in commit_problems(r))
        # P91: a QA record citing an uncommitted browser-check file is refused until that file is staged too
        (t / "qa-P1.md").write_text(f"QA: FAIL B1\nSee browser-pass.md lines 3-9.\nRE-TEST {sha}: PASS\n", encoding="utf-8")
        (t / "browser-pass.md").write_text("SCREENSHOTS: `a.png`\n", encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff/t1/qa-P1.md"], check=True)
        bp = "qa-P1.md cites .handoff/t1/browser-pass.md, which has uncommitted changes"
        assert any(bp in x for x in commit_problems(r)), "untracked browser-check file"
        subprocess.run(git + ["add", "-f", ".handoff/t1/browser-pass.md"], check=True)
        assert not any(bp in x for x in commit_problems(r)), "staged browser-check file passes"
        (t / "browser-pass.md").write_text("SCREENSHOTS: `a.png`\nmore\n", encoding="utf-8")
        assert any(bp in x for x in commit_problems(r)), "unstaged edits to the browser-check file"
        subprocess.run(git + ["add", "-f", ".handoff/t1/browser-pass.md"], check=True)
        assert not any("browser" in x for x in commit_problems(r))
        # P137: a result file with no commit id is refused; the id in the first lines is enough.
        keep137 = (t / "result-P1.md").read_text(encoding="utf-8")
        for body, refused in (("MODEL: x\nGATEWAY: none: y\n", True), ("COMMIT: none, nothing built.\n", True),
                              ("COMMIT: none, 20261209.\n", True), ("# Result 20261209 piece\nMODEL: x\n", True),
                              (f"COMMIT: none.\nMODEL: x\nBuilt in team {sha}.\n", False),
                              ("COMMIT: not applicable: no code change needed.\n", False),
                              ("COMMIT: not applicable:\n", True), ("COMMIT: not applicable: x\n", True),
                              (f"MODEL: x\nBuilt in team {sha}.\n", False)):
            (t / "result-P1.md").write_text(body, encoding="utf-8")
            subprocess.run(git + ["add", "-f", ".handoff"], check=True)
            got = [x for x in commit_problems(r) if "no commit id in" in x]
            assert bool(got) == refused, (body, got)
        # P187: a result file with no MODEL line is refused.
        na = "COMMIT: not applicable: no code change needed.\n"
        for body, refused in ((na, True), (na + "MODEL:\nGATEWAY: y\n", True), (na + "MODEL: x (QA session)\n", False)):
            (t / "result-P1.md").write_text(body, encoding="utf-8")
            subprocess.run(git + ["add", "-f", ".handoff"], check=True)
            got = [x for x in commit_problems(r) if "result-P1.md has no MODEL line" in x and "audit brief" not in x]
            assert bool(got) == refused, ("P187", body, got)
        (t / "result-P1.md").write_text(keep137, encoding="utf-8")
        subprocess.run(git + ["add", "-f", ".handoff"], check=True)
        # P140: a staged checkpoint line "records commit ... next" is refused; a sha or a semicolon before next passes.
        cp = r / ".handoff" / "checkpoints"
        cp.mkdir(parents=True, exist_ok=True)
        for line, refused in (("audit done, records commit next.", True), ("Re-test passed, then records commit, audit next", True),
                              (f"records commit {sha[:7]} done; audit next.", False), ("records commit done; audit next.", False),
                              ("the audit comes next, no commit yet", False),
                              ("records commit decaffeinated, audit next", True)):
            (cp / "optimization.md").write_text(f"2026-12-09: {line}\n", encoding="utf-8")
            subprocess.run(git + ["add", "-f", ".handoff/checkpoints/optimization.md"], check=True)
            got = [x for x in commit_problems(r) if "records commit ... next" in x]
            assert bool(got) == refused, (line, got)
            subprocess.run(git + ["rm", "-qf", "--cached", ".handoff/checkpoints/optimization.md"], check=True)
            (cp / "optimization.md").unlink()
        # P140: an old stale line committed with no final newline is re-added by git; it is not new
        cpf = ".handoff/checkpoints/optimization.md"
        (cp / "optimization.md").write_text("2026-12-09: audit done, records commit next.", encoding="utf-8")
        subprocess.run(git + ["add", "-f", cpf], check=True)
        subprocess.run(git + ["commit", "-qm", "cp", "-o", cpf], check=True)
        with open(cp / "optimization.md", "a", encoding="utf-8") as fh:
            fh.write("\nunrelated\n")
        subprocess.run(git + ["add", cpf], check=True)
        assert not any("records commit ... next" in x for x in commit_problems(r)), "an old line is not refused"
        subprocess.run(git + ["rm", "-qf", cpf], check=True)
        subprocess.run(git + ["commit", "-qm", "cp-rm", "-o", cpf], check=True)
        # P139: adding a QA or result file is refused while the board row still shows it open.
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
            got = [x for x in commit_problems(r) if "still shows it open" in x]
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
            got = [x for x in commit_problems(r) if "still shows it open" in x]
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
        probs = commit_problems(r)
        assert f"FILES misses x/c.py (in {sha2}) in {n}" in probs and not any("x/y.md" in x for x in probs), probs
        (t / "result-P1.md").write_text(f"COMMIT: team {sha} (fix {sha2}).\nFILES: x/a.py, x/y.md, x/c.py.\nFIX: B1.\n", encoding="utf-8")
        (t / "qa-P1.md").unlink()  # QA W B3: a FIX with no QA record at all is refused too
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        assert any(f"has no RE-TEST {sha[:7]}" in x for x in commit_problems(r))
        # Owner, 2026-11-30 (audit-W4 W1): with a FIX line, each RED WITHOUT FIX line names its commit.
        for red, refused in ((f"the selftest fails on {sha2}", False), ("the selftest fails (scratchpad copy)", True),
                             ("the selftest fails on 20261130", True), ("the selftest fails on deadbeef", True),
                             ("not applicable: rule text only", False), ("not applicable", True),
                             ("not applicable: none", True), ("it is not applicable: x", True),
                             ("not applicable: never", True), ("not applicable: not run", True)):
            (t / "result-P1.md").write_text(f"COMMIT: team {sha} (fix {sha2}).\nFILES: x/a.py, x/y.md, x/c.py.\nFIX: B1.\n"
                                            f"RED WITHOUT FIX (B1): {red}\n", encoding="utf-8")
            subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
            hit = [x for x in commit_problems(r) if "RED WITHOUT FIX names no commit" in x]
            assert bool(hit) == refused, (red, hit)
        (t / "result-P1.md").write_text(f"COMMIT: team {sha}.\nFILES: x/a.py, x/y.md.\nRED WITHOUT FIX: (scratchpad copy)\n", encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        assert any("RED WITHOUT FIX names no commit" in x for x in commit_problems(r)), "checked with no FIX line too"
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
        subprocess.run(git + ["update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
        # QA B17 (P178): a pushed commit between "Commit" or "Fix" and the colon, and a base under a commit only in prose.
        na_line = "RED WITHOUT FIX: not applicable: rule text only\n"
        for body, refused in ((f"Commit {more}: add the check\n{ok}", True), (f'Commit {more} "Row 1: x".\n{ok}', True),
                              (f"COMMIT: team {tests}.\nFix for {more}: the check.\n{ok}", True),
                              (f"Commit {more} adds the check\n{ok}", True),
                              (f"COMMIT: team (on top of {tests}).\n{na_line}DEVIATION: {more} came later.\n", True),
                              (loose[-1], False), (f"COMMIT: team {more}.\n{ok}", True),
                              (f"COMMIT: team {more} (on top of {tests}).\n{okm}\nDEVIATION: built on {tests}.\n", False)):
            got = [x for x in red_line_problems(r, n, body) if "no proof for the" in x]
            assert bool(got) == refused, (body, got)
        subprocess.run(git + ["update-ref", "-d", "refs/remotes/origin/main"], check=True)
        (t / "result-P1.md").write_text(f"COMMIT: team {tests}.\nFIX: {sha2}.\n", encoding="utf-8")  # wired into the commit check
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        assert any("no proof for the" in x for x in commit_problems(r))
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
        got = [x for x in commit_problems(r) if "audit brief" in x]
        for want in ("result-P9.md, which is untracked or missing", "result-P1.md has no GATEWAY line",
                     "result-P1.md has no MODEL line", "result-P1.md has no RED WITHOUT FIX quote"):
            assert any(want in x for x in got), (want, got)
        assert not any("shortens" in x for x in got), got
        # P84 (owner, 2026-12-03): shortened result file names in an audit brief are refused
        (t / "brief-audit-P1.md").write_text("Audit result-P1/2/3 and result-P1.md, -2, -3. Also result-P9.md; result-P80 LIMITS.\n",
                                             encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        got = [x for x in commit_problems(r) if "shortens" in x]
        assert len(got) == 2 and {x.split("(")[1].split(")")[0] for x in got} == {"result-P1/2/3", "result-P1.md, -2, -3"}, got
        (t / "brief-audit-P1.md").write_text("Audit P1; also result-P9.md.\n", encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        (t / "result-P1.md").write_text(keep.replace("RED WITHOUT FIX: (scratchpad copy)\n", "") + f'MODEL: x\nGATEWAY: none: failed twice\nRED WITHOUT FIX: "assert 1 == 2" failed on {sha}\n',
                                        encoding="utf-8")
        (t / "result-P9.md").write_text("MODEL: x\nGATEWAY: y\nRED WITHOUT FIX: not applicable: rule text only\n", encoding="utf-8")
        assert any("result-P9.md, which is untracked" in x for x in commit_problems(r)), "untracked result refused"
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        got = [x for x in commit_problems(r) if "audit brief" in x]
        assert not got, got
        # P125: each RED line of a result the audit brief names is read, not one of them
        (t / "result-P9.md").write_text('MODEL: x\nGATEWAY: y\nRED WITHOUT FIX: "a test" failed on the old file\n'
                                        'RED WITHOUT FIX: not applicable: rule text only\n', encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        got = [x for x in commit_problems(r) if "(audit brief" in x]
        assert len(got) == 1 and "names no commit in" in got[0] and "result-P9.md" in got[0], ("P125", got)
        (t / "result-P9.md").write_text(f'MODEL: x\nGATEWAY: y\nRED WITHOUT FIX: "a test" failed on {sha}\n', encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        assert not [x for x in commit_problems(r) if "(audit brief" in x], "P125: a full line passes"
        # L0007 (owner, 2026-12-03): a design brief, proposal or plan a result names is tracked.
        (t / "result-P9.md").write_text("MODEL: x\nGATEWAY: y\nRED WITHOUT FIX: not applicable: rule text only\n"
                                        "From design/x-brief.md, ./design/x-proposal.md and plan-x.md; see `*-brief.md`"
                                        " and other-plan.md (kept elsewhere).\n", encoding="utf-8")
        (r / "design").mkdir()
        for f in (r / "design" / "x-brief.md", r / "design" / "x-proposal.md", t / "plan-x.md"):
            f.write_text("x\n", encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        subprocess.run(git + ["rm", "-q", "--cached", str(t / "plan-x.md")], check=True)
        got = [x for x in commit_problems(r) if "git does not track" in x]
        for want in ("names design/x-brief.md", "names design/x-proposal.md", "plan-x.md, a design brief"):
            assert any(want in x for x in got), (want, got)
        assert len(got) == 3, got
        subprocess.run(git + ["add", "-A", "-f", ".handoff", "design"], check=True)
        assert not [x for x in commit_problems(r) if "audit brief" in x], "tracked design files pass"
        subprocess.run(git + ["rm", "-r", "-q", "--cached", "design"], check=True)
        (r / "design" / "x-brief.md").unlink()
        (r / "design" / "x-proposal.md").unlink()
        (r / "design").rmdir()
        (t / "plan-x.md").unlink()
        (t / "result-P9.md").write_text("MODEL: x\nGATEWAY: y\nRED WITHOUT FIX: not applicable: none\n", encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        assert any("result-P9.md has no RED WITHOUT FIX quote" in x for x in commit_problems(r)), "empty reason refused"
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
        assert any("quotes no failing test" in x and res in x for x in commit_problems(r)), "wired into the check"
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
        assert any("browser-pass.md has uncommitted lines" in x for x in commit_problems(r)), "wired into the check"
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        (t / "result-P1.md").write_text(keep, encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        # Owner, 2026-11-30 (audit-W1 W1): `not delegable` is refused when a commit adds rule or brief prose.
        (r / "agents").mkdir()
        (r / "agents" / "qa.md").write_text("rule\n", encoding="utf-8")
        subprocess.run(git + ["add", "agents/qa.md"], check=True)
        subprocess.run(git + ["commit", "-qm", "rule", "-o", "agents/qa.md"], check=True)
        sha3 = subprocess.run(git + ["rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        for gw, refused in (("none: not delegable (writing files)", True), ("none: not delegable (a secret value)", False),
                            ("none: not delegable (secrets)", False), ("none: not delegable (personal data)", False),
                            ("none: not delegable (writing files, no secret involved)", True),
                            ("none: not delegable (writing files; no personal data)", True),
                            ("none: not delegable (secret-detection rule text)", True),
                            ("20261125-090740-e100 pass", False), ("none: gateway unreachable", False)):
            (t / "result-P1.md").write_text(f"GATEWAY: {gw}\nCOMMIT: team {sha3}.\nFILES: agents/qa.md.\n", encoding="utf-8")
            subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
            hit = [x for x in commit_problems(r) if "adds rule or brief text (agents/qa.md)" in x]
            assert bool(hit) == refused, (gw, hit)
        (t / "result-P1.md").write_text(f"GATEWAY: none: not delegable (writing files)\nCOMMIT: team {sha2}.\nFILES: x/c.py.\n", encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        assert not any("rule or brief text" in x for x in commit_problems(r)), "code only: not refused"
        assert owner_quotes('"1 = yes" to W1; "1 = keep the skip" to T1') == ["1 = keep the skip"], "a short quote first: the gap is not a quote"
        # Owner, 2026-11-30 (audit-P50 W1): the GATEWAY line names each rule or roster file the commits add text to.
        for gw, refused in (("20000101-000000-ab12 copy pass (agents/qa.md)", False),
                            ("20000101-000000-ab12 copy pass (the qa.md rule)", False),
                            ("20000101-000000-ab12 copy pass (the rule)", True),
                            ("none: not delegable (secrets)", False),
                            ("20000101-000000-ab12 copy pass; none: not delegable (secrets)", True),
                            ("20000101-000000-ab12 copy pass (not agents/qa.md)", True),
                            ("20000101-000000-ab12 copy pass (agents/qa.md.bak)", True),
                            ("none: gateway unreachable", True),
                            ("none: gateway unreachable (agents/qa.md.)", False)):
            (t / "result-P1.md").write_text(f"GATEWAY: {gw}\nCOMMIT: team {sha3}.\nFILES: agents/qa.md.\n", encoding="utf-8")
            subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
            hit = [x for x in commit_problems(r) if "does not name agents/qa.md" in x]
            assert bool(hit) == refused, (gw, hit)
        (t / "result-P1.md").write_text(f"GATEWAY: 20000101-000000-ab12 code pass\nCOMMIT: team {sha2}.\nFILES: x/c.py.\n",
                                        encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        assert not any("does not name" in x for x in commit_problems(r)), "code only: no file to name"
        assert RULE_FILE.search("skills/x/ROSTER.md") and not RULE_FILE.search("README.md")
        assert names_file("a (x/agents/qa.md)", "agents/qa.md", False)
        assert not names_file("a (x/agents/qa.md)", "agents/qa.md", True), "QA P58 B2: a longer path is another file"
        assert not names_file("no skill.md change", "skill.md", False), "QA P58 B1: negated"
        # Owner, 2026-11-30 (audit-P48 W1): a launch after the rule-text commit is refused unless `late: <why>`.
        later = (datetime.datetime.now() + datetime.timedelta(hours=1)).strftime("%Y%m%d-%H%M%S") + "-ab12"
        for gw, refused in ((f"20000101-000000-ab12 copy pass", False), (f"{later} copy pass", True),
                            (f"{later} copy pass; late: the draft was redone after QA", True),  # P66: other clause
                            (f"{later} copy pass, late: the draft was redone after QA", False),
                            (f"{later} copy pass (late: x); {later} code pass", True),
                            (f"{later} copy pass; not late", True), (f"{later} copy pass; not late: x", True),
                            (f"{later} copy pass; too late: x", True), (f"{later} copy pass; late: none", True),
                            (f"{later} copy pass; late: no reason", True), (f"{later} copy pass; late: not late", True),
                            (f"{later} copy pass; late: never", True), (f"{later} copy pass; late: nobody asked", True),
                            (f"{later} copy pass (late: drafted after QA)", False)):
            (t / "result-P1.md").write_text(f"GATEWAY: {gw}\nCOMMIT: team {sha3}.\nFILES: agents/qa.md.\n", encoding="utf-8")
            subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
            hit = [x for x in commit_problems(r) if "is later than" in x]
            assert bool(hit) == refused, (gw, hit)
        # P66 audit T1 (owner, "0 = remove it"): naming a later commit does not excuse a late launch.
        (r / "x" / "d.py").write_text("d\n", encoding="utf-8")
        subprocess.run(git + ["add", "x/d.py"], check=True)
        future = (datetime.datetime.now() + datetime.timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S")
        subprocess.run(git + ["commit", "-qm", "fix", "-o", "x/d.py"], check=True, env={**os.environ, "GIT_AUTHOR_DATE": future})
        sha4 = run_git(r, "rev-parse", "--short", "HEAD").strip()
        for gw, refused in ((f"{later} code pass (the fix {sha4})", True), (f"{later} code pass (the fix)", True),
                            (f"{later} code pass (the fix {sha4}, late: drafted after QA)", False)):
            (t / "result-P1.md").write_text(f"GATEWAY: {gw}\nCOMMIT: team {sha3}, fix {sha4}.\nFILES: agents/qa.md, x/d.py.\n",
                                            encoding="utf-8")
            subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
            hit = [x for x in commit_problems(r) if "is later than" in x]
            assert bool(hit) == refused, ("P66", gw, hit)
        (t / "result-P1.md").write_text(f"GATEWAY: {later} code pass\nCOMMIT: team {sha2}.\nFILES: x/c.py.\n", encoding="utf-8")
        subprocess.run(git + ["add", "-A", "-f", ".handoff"], check=True)
        assert not any("is later than" in x for x in commit_problems(r)), "code only: a late launch is not refused"
        assert PROSE_FILE.search("skills/x/SKILL.md") and PROSE_FILE.search("CLAUDE.md") and not PROSE_FILE.search("README.md")
        assert ledger_problems("GATEWAY: none: failed twice", set()) == ["no ledger id", "no try count"]
        assert ledger_problems("x 1 try 20261125-090740-e101", {"20261125-090740-e100"}) == ["ledger id not found: 20261125-090740-e101"]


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
    s = EMAIL.sub("[REDACTED]", SECRET.sub("[REDACTED]", s.strip()))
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


def run_git(repo, *args, check=True) -> str:
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and out.returncode:
        raise SystemExit(f"git {' '.join(a for a in args if not a.startswith('user.'))[:60]} failed: {(out.stderr or out.stdout).strip()[:200]}")
    return out.stdout


def redact_fixtures(path: Path, values=()) -> int:
    """Replace secret shapes in one record file with a placeholder; returns the count (values never printed).
    A full git commit id on a line that talks about git stays, as in commit_problems. On a line with a shape, any
    of `values` (the settings values) and any key format on it are replaced too."""
    count = 0
    raw = path.read_bytes()
    if raw.startswith(PICTURES) or (raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"):
        return 0  # a screenshot: a rewrite would break it. By header, never by a stray NUL, so text is still redacted
    text = raw.decode("utf-8", errors="surrogateescape")
    def clean(line):
        nonlocal count
        git_line = bool(GIT_WORD.search(line))
        if not SECRET.search(GIT_SHA.sub("gitsha", line) if git_line else line):
            return line
        # Spans taken from the whole line, then joined: a shape can end inside a settings value (one with a space),
        # and a value can hold the word that made the line a shape.
        spans = [m.span() for rx in (SECRET, KEY_FORMAT) for m in rx.finditer(line)
                 if not (git_line and GIT_SHA.fullmatch(m.group(0)))]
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
    piece whose answers.md or memory lines it carries."""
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


def git_records_commit(a) -> None:
    r = root()
    files = [f for f in a.files if f]
    if not files:
        raise SystemExit("no files given")
    run_git(r, "add", "--", *files)
    probs = commit_problems(r)
    if probs:
        # Records quote test values; a placeholder keeps the record and keeps any real value out of git.
        for n in filter(None, run_git(r, "diff", "--cached", "--name-only").splitlines()):
            f = r / n
            if n.startswith(".handoff/") and f.is_file():
                c = redact_fixtures(f, settings_values(str(r)))
                if c:
                    print(f"redacted {c} secret shape(s) in {n}")
                    run_git(r, "add", "--", n)
        probs = commit_problems(r)  # again only when the first run found something (P191)
    probs += piece_problems(r, a.message)
    for x in WARNINGS:  # P203
        print(x)
    if probs:
        for x in probs:
            print(x)
        print(stop_line(probs))
        sys.exit(5)
    name = run_git(r, "log", "-1", "--format=%an").strip()
    mail = run_git(r, "log", "-1", "--format=%ae").strip()
    msg = a.message + ("\n\n" + a.trailer if a.trailer else "")
    run_git(r, "-c", f"user.name={name}", "-c", f"user.email={mail}", "commit", "-q", "-m", msg)
    print("committed " + run_git(r, "rev-parse", "--short", "HEAD").strip() + " (local, not pushed)")


def word_hits(text: str, words_file) -> int:
    words = [w.strip().lower() for w in Path(words_file).read_text(encoding="utf-8").splitlines() if w.strip()] if words_file else []
    low = text.lower()
    return sum(low.count(w) for w in words)


def added_lines(diff: str) -> str:
    return "\n".join(l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++"))


def push_checked(repo: Path, sha: str, branch: str, words_file, dry_run: bool) -> str:
    """Push one exact commit to origin/<branch>: fast-forward only; blocked names checked first, and private words too
    unless the list is the repo's own (own_list)."""
    if words_file and not Path(words_file).is_file():
        raise SystemExit(f"STOP: words file not found: {words_file}")
    sha = run_git(repo, "rev-parse", "--verify", sha + "^{commit}").strip()
    run_git(repo, "fetch", "-q", "origin", branch)
    base = f"origin/{branch}"
    if subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", base, sha]).returncode:
        raise SystemExit(f"STOP: not a fast-forward of {base}")
    names = run_git(repo, "diff", "--name-only", base, sha).splitlines()
    blocked = [n for n in names if BLOCKED_STAGED.search(n)]
    if blocked:
        raise SystemExit("STOP: blocked file(s) in the range: " + ", ".join(blocked[:5]))
    text = added_lines(run_git(repo, "diff", base, sha)) + "\n" + run_git(repo, "log", "--format=%B", f"{base}..{sha}")
    own = own_list(repo, words_file)
    hits = 0 if own else word_hits(text, words_file)
    if hits:
        raise SystemExit(f"STOP: {hits} private-word hit(s); nothing pushed")
    n = run_git(repo, "rev-list", "--count", f"{base}..{sha}").strip()
    if dry_run:
        checked = "own word list not applied" if own else "0 private-word hits"
        print(f"ready: {sha[:7]} ({n} commit(s)) fast-forward of {base}, {checked} (dry run, nothing pushed)")
        return sha
    run_git(repo, "push", "-q", "origin", f"{sha}:refs/heads/{branch}")
    remote = run_git(repo, "ls-remote", "origin", f"refs/heads/{branch}").split()[:1]
    if remote != [sha]:
        raise SystemExit(f"STOP: ls-remote {branch} does not show the pushed commit")
    print(f"pushed {sha[:7]} ({n} commit(s)) to {branch}; ls-remote {sha}")
    return sha


def plugin_update(project) -> None:
    for cmd in (["claude", "plugin", "marketplace", "update", "claudia-team-setup"],
                ["claude", "plugin", "update", "claudia-team-setup@claudia-team-setup"]):
        out = subprocess.run(cmd, cwd=project, capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(("ok: " if out.returncode == 0 else "FAILED: ") + " ".join(cmd[1:]))


PAGE = "plugins/claudia-team-setup/skills/team-hub/page"


def git_blob(repo, spec: str):
    """Raw bytes of `git show <spec>`, or None when it is not there."""
    out = subprocess.run(["git", "-C", str(repo), "show", spec], capture_output=True)
    return None if out.returncode else out.stdout


def page_stale(page_dir_sha: str, top: Path, project) -> list:
    """Paths whose sha256 in the page's sync-manifest differs from the project's HEAD commit (same bytes the sync reads);
    a path missing there counts only when it is a copied file, not a watched one. Names only."""
    raw = git_blob(top, f"{page_dir_sha}:{PAGE}/sync-manifest.json")
    if not project or raw is None:
        return []
    manifest = json.loads(raw.decode("utf-8"))
    want = {p: f["source"] for p, f in manifest.get("files", {}).items()}
    want.update({p: h for p, h in manifest.get("watched", {}).items() if p not in want})
    stale = []
    for path, digest in sorted(want.items()):
        blob = git_blob(project, f"HEAD:{path}")
        if (blob is None and path in manifest.get("files", {})) or (blob is not None and hashlib.sha256(blob).hexdigest() != digest):
            stale.append(path)
    return stale


def page_gate(repo: Path, sha: str, words_file, project=None) -> None:
    """Claudia's copied page (card 663) goes out only when its last sync did not stop, which the sync marks with a file
    beside the words list, every copied file is named in the repo's own untracked list of audited paths, and, with a
    project, the copy matches that project's HEAD (the post-commit hook does not run on rebase, merge or pull)."""
    if words_file and (Path(words_file).parent / "claudia-sync-failed.txt").is_file():
        raise SystemExit("STOP: the Claudia page sync stopped (claudia-sync-failed.txt beside the words file); nothing pushed")
    top = Path(run_git(repo, "rev-parse", "--show-toplevel").strip())
    listed = run_git(top, "show", f"{sha}:{PAGE}/FILES.txt", check=False).splitlines()
    there = run_git(top, "ls-tree", "-r", "--name-only", sha, "--", f"{PAGE}/app", f"{PAGE}/shared", check=False).splitlines()
    ok = top / ".handoff" / "page-approved.txt"
    approved = set(ok.read_text(encoding="utf-8").splitlines()) if ok.is_file() else set()
    new = sorted({n for n in listed + [p[len(PAGE) + 1:] for p in there] if n} - approved)
    if new:
        raise SystemExit(f"STOP: {len(new)} Claudia page file(s) not audited (.handoff/page-approved.txt): "
                         + ", ".join(new[:5]) + "; nothing pushed")
    stale = page_stale(sha, top, project)
    if stale:
        raise SystemExit(f"STOP: the Claudia page copy is stale for {len(stale)} file(s) (first: {stale[0]}); "
                         "run the page sync (sync.mjs) and commit it; nothing pushed")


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

        commit()
        assert stop() == "", "a repo without the page pushes"
        (r / PAGE / "app" / "a.ts").write_text("a", encoding="utf-8")
        (r / PAGE / "FILES.txt").write_text("app/a.ts\n", encoding="utf-8")
        commit()
        assert "not audited" in stop(), "no approved list"
        (r / ".handoff" / "page-approved.txt").write_text("app/a.ts\n", encoding="utf-8")
        assert stop() == "", "every file audited"
        (r / PAGE / "app" / "b.ts").write_text("b", encoding="utf-8")
        commit()
        assert "app/b.ts" in stop(), "a file FILES.txt does not name still needs the audit"
        (r / PAGE / "app" / "b.ts").unlink()
        subprocess.run(git + ["add", "-A", "--", "plugins"], check=True)
        commit()
        words.with_name("claudia-sync-failed.txt").write_text("x", encoding="utf-8")
        assert "sync stopped" in stop(), "a stopped sync holds the push"
        words.with_name("claudia-sync-failed.txt").unlink()

        # stale check: a manifest in the team repo against a temp project repo's HEAD
        pr = Path(tmp) / "proj"
        (pr / "app").mkdir(parents=True)
        pgit = ["git", "-C", str(pr), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(pgit + ["init", "-q"], check=True)

        def pcommit() -> None:
            subprocess.run(pgit + ["add", "-A"], capture_output=True, check=True)
            subprocess.run(pgit + ["commit", "-q", "--allow-empty", "-m", "c"], check=True)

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


def git_push_team(a) -> None:
    """Push the team repo to main (only after the owner's push word), then update the project's plugin copy."""
    page_gate(Path(a.repo), a.sha, a.words, a.project)
    push_checked(Path(a.repo), a.sha, "main", a.words, a.dry_run)
    if a.project and not a.dry_run:
        plugin_update(a.project)


def git_push_project(a) -> None:
    """Push the project repo's branch (after the owner's push word or 1)."""
    repo = Path(a.repo).resolve() if a.repo else root()
    branch = a.branch or run_git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    push_checked(repo, a.sha or "HEAD", branch, a.words, a.dry_run)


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
    shaped = any(shaped_secret(l[1:], n, repo) for n, l in added_by_file(diff))
    if blocked or hits or shaped:
        why = [x for x in (blocked and "blocked name", hits and f"{hits} private-word hit(s)", shaped and "secret shape") if x]
        run_git(repo, "reset", "-q", "--", *files, check=False)
        print("STOP: " + "; ".join(why) + "; nothing committed, files unstaged")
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
    tests = [[me, "records", "selftest"], [me, "git", "selftest"], [me, "loadout", "selftest"], [me, "conversations", "selftest"],
             [str(plug / "hooks" / "notes.py"), "selftest"], [str(plug / "hooks" / "clear-gate.py"), "selftest"], [str(plug / "hooks" / "version-sync.py"), "--selftest"], [str(plug / "hooks" / "answered-gate.py"), "selftest"],
             [str(Path(me).with_name("gateway.py")), "selftest"], [str(plug / "hooks" / "old-names-selftest.py"), "selftest"]]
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
        out = subprocess.run([sys.executable, *t], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                             timeout=900 if records else 300)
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


def git_selftest() -> None:
    import contextlib
    import io
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "x.md"
        sha = "a" * 40
        f.write_text("token = abc123abc123abc123abc123\ncommit " + sha + "\nplain\n", encoding="utf-8")
        assert redact_fixtures(f) == 1, "one fixture redacted"
        t = f.read_text(encoding="utf-8")
        assert FIXTURE in t and "abc123abc123" not in t and sha in t, "value gone, git sha kept"
        assert redact_fixtures(f) == 0, "second run changes nothing"
        f.write_text(sha + "\n", encoding="utf-8")
        assert redact_fixtures(f) == 1, "bare sha (no git word) redacted, as the check flags it"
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
        sha = "ab12" * 10  # P158: built here, so this file holds no 40-hex
        link = "+# https://example.com/a/+/"
        for ok in (f"{link}{sha}/f.cpp#61", f"+https://example.com/{sha}/f", f"+see [x](https://example.com/{sha}/f)",
                   f"+**https://example.com/{sha}/f**"):
            assert not shaped_secret(ok), ("P158: a commit id inside a link path passes", ok)
        for bad in (f"{link}f?id={sha}/x", f"{link}f#{sha}/x", f"{link}id={sha}/x", f"{link}{sha}",
                    f"{link}f?u=https://e.io/{sha}/x", f"{link}f?u='https://e.io/{sha}/x",
                    f"{link}f?u=(https://e.io/{sha}/x)", f"{link}f#<https://e.io/{sha}/x",
                    f"+id=https://e.io/{sha}/x", f'+href="https://e.io/{sha}/x"', f"+https://u:{sha}/x@example.com",
                    f"{link}{sha}/f {tk}={typed}"):
            assert shaped_secret(bad), ("P158 stops", bad)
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
        push_checked(c, "HEAD", "main", str(words), False)
        assert run_git(o, "rev-parse", "main").strip() == run_git(c, "rev-parse", "HEAD").strip(), "pushed"
        try:
            push_checked(c, "HEAD", "main", str(Path(tmp) / "none.txt"), True)
            raise AssertionError("missing words file passed")
        except SystemExit as e:
            assert "words file" in str(e), "missing words file is a STOP"
        # P122: the repo's own list does not stop its push; another list and the team repo still do
        (c / "p.txt").write_text("ownbrand secretbrand\n", encoding="utf-8")
        git_commit_team(ns(repo=str(c), files=["p.txt"], message="p", bump=False, words=str(own), trailer=""))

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
    lp.add_argument("--agent", default="all", choices=("all", "tech-lead", "architect", "designer", "executor", "qa", "auditor", "devops", "security", "skill-sub", "dispatcher", "messenger", "video", "activator", "paralegal"))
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
    rc.add_parser("slips", help="count of slip: clauses per session and day (owner, P67)").set_defaults(fn=rec_slips)
    rc.add_parser("selftest").set_defaults(fn=rec_selftest)

    g = sub.add_parser("git").add_subparsers(dest="cmd", required=True)
    gr = g.add_parser("records-commit", help="stage, check (placeholders for secret shapes), commit locally")
    gr.add_argument("files", nargs="+")
    gr.add_argument("--message", "-m", required=True)
    gr.add_argument("--trailer", default="Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>")
    gr.set_defaults(fn=git_records_commit)
    gp = g.add_parser("push-team", help="only after the owner's push word")
    gp.add_argument("sha")
    gp.add_argument("--repo", required=True)
    gp.add_argument("--words", required=True, help="the project's private-words file")
    gp.add_argument("--project", help="project folder whose local plugin copy is updated after the push")
    gp.add_argument("--dry-run", action="store_true")
    gp.set_defaults(fn=git_push_team)
    gc = g.add_parser("commit-team", help="one local commit in the team repo")
    gc.add_argument("files", nargs="+")
    gc.add_argument("--repo", required=True)
    gc.add_argument("--message", "-m", required=True)
    gc.add_argument("--words", help="the project's private-words file (always for the team repo)")
    gc.add_argument("--bump", action="store_true", help="raise the plugin's patch version and add it")
    gc.add_argument("--trailer", default="Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>")
    gc.set_defaults(fn=git_commit_team)
    gq = g.add_parser("push-project", help="after the owner's push word or 1")
    gq.add_argument("sha", nargs="?")
    gq.add_argument("--repo")
    gq.add_argument("--branch")
    gq.add_argument("--words")
    gq.add_argument("--dry-run", action="store_true")
    gq.set_defaults(fn=git_push_project)
    gs = g.add_parser("status", help="one line per repo")
    gs.add_argument("--repo")
    gs.add_argument("--no-fetch", action="store_true")
    gs.set_defaults(fn=git_status_line)
    gy = g.add_parser("sync", help="fast-forward the branch to origin, nothing else")
    gy.add_argument("--repo")
    gy.set_defaults(fn=git_sync)
    g.add_parser("selftest").set_defaults(fn=lambda _a: (git_selftest(), page_gate_selftest(), print("git selftest ok")))

    ch = sub.add_parser("chain").add_subparsers(dest="cmd", required=True)
    cs = ch.add_parser("setup-change", help="memory entry + exclude fix + every selftest (records only after a script or hook change, always without git; P208)")
    cs.add_argument("--text", required=True)
    cs.add_argument("--evidence", required=True)
    cs.add_argument("--source", default="optimization")
    cs.set_defaults(fn=chain_setup_change)

    cv = sub.add_parser("conversations").add_subparsers(dest="cmd", required=True)
    cv.add_parser("build").set_defaults(fn=conv_build)
    cv.add_parser("selftest").set_defaults(fn=conv_selftest)

    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
