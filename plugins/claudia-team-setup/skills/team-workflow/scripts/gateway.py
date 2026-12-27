"""claudia-team-setup gateway: send a delegated piece to an OpenAI-compatible endpoint and keep a ledger.

  gateway.py health
  gateway.py launch --brief <file> --out <file> [--job <type>] [--terms <file>] [--model <name>] [--max-brief-kb n]
  gateway.py review <id> pass|wrong|partly|unusable|unused [--note <text>]   (sends nothing; appends a review row)
  gateway.py scores [--job <type>] [--last n]        (sends nothing; per job and model)
  gateway.py pick --job <type>                       (sends nothing; prints one model name)
  gateway.py list [--last n]
  gateway.py log <id>
  gateway.py usage                                   (sends nothing; jobs today, router state; exit 1 = UNUSED, PS46)
  gateway.py mask --brief <file> --out <file> [--terms <file>]      (sends nothing)
  gateway.py unmask --map <task id | file> --in <file> --out <file>  (sends nothing)
  gateway.py cycle --job <type> --text <requirements> | --brief <file> [--model <doer>] [--checker-model <m>[,<m>...], the first judges; the rest: the models with the best judging
                   record (3+ reviewed verdicts), then the best-scoring other models with 3+ reviews, else auto
                   routes: P99]  [--max-cycles n, default 3; 0 or less: no cap: P131]   (--brief a b c: one piece per file, all at once, each
                   with its own judges; one combined file; exit 1 if a piece is not approved: P96)   (doer + judge 1, then judge 2, judge 3
                   on a split; a progress line per step; exit 0 approved, 1 failed, 2 refused, 3 not approved
                   within --max-cycles: P78, P86)  [--keepalive s, default 30: a keep-alive line while a
                   launch is open; 0 turns it off: P88]
  gateway.py selftest

Common options (or environment), accepted before or after the command:
  --base-url <url>      TEAM_GATEWAY_URL      the endpoint, e.g. http://localhost:<port>
  --key-env <NAME>      TEAM_GATEWAY_KEY_ENV  the NAME of the variable that holds the key
  --allow-host <host>                         a non-local host the project's CLAUDE.md names
  --project <folder>                          default: the current folder
  --timeout <seconds>                         default 120

The key is read from that variable at call time and is never printed, logged or written; it is
scrubbed from error text and from the answer. Redirects are never followed and no proxy is used.
Guards refuse before any network call (exit 2, error class "guard"): a non-local host that is not
allowed; a key variable that is unset, empty or holds whitespace or control characters; a
.handoff/private-words.txt that is missing or lists no word; a brief that still holds a private
word, an email address or secret-shaped text after masking, or holds a placeholder bracket; a brief that is empty, not UTF-8 or over the size limit; an --out that exists
or whose folder does not.
Masking, always on for launch: every private word (.handoff/private-words.txt), email-shaped and
secret-shaped string and every --terms line is replaced by an opaque placeholder like ⟦a7f3-1⟧
(a random tag per task and a number; the type is kept only in the map) before the guards run and
before anything is sent. The map stays in .handoff/gateway/maps/<task id>.json and is never sent
or printed; the answer gets the real values back (only exact bracketed placeholders) before --out
is written. A map not used for --keep-maps-days days (default 7) is deleted at the next launch.
The --model value is checked like the brief (private words, emails, secret shapes); it is never
masked.
Ledger: <project>/.handoff/gateway/ledger.jsonl. Python 3.9+, standard library only. Launch rows
carry a `job` type; review rows ({"kind": "review", id, verdict, note, time}) are only ever appended.
verdict is pass, fail or unused. `review <id> wrong|partly|unusable` stores a fail with that word as `why`, so the
three stay apart; `unused` (nobody judged or used the answer) counts for no model, neither way; `fail` alone is
still taken, with no `why` (card 823).
A judge's approval in a cycle adds {"kind": "judged", id: the judge's launch, of: the answer}; `review` of that
answer then gives each such judge the same verdict (P99).
A judge call is asked of the named model only: no retry on `auto` and no rate-limit wait; a timeout still gets its
one longer try on that model (P77). A judge whose call fails, or whose name the guard on --model
refuses, gives way to the next judge at once, and each failed call counts against its model for 24 hours only (P106).
A 429 that names its reset (Retry-After seconds, else retryAtMs) keeps that named model out of the gateway's own picks until
then while that is its last call by that name, and does not count against it; a model with no key leaves the judge
pool the same way: for 1 hour when it answered in the day before, else for 24 hours at most (P108, P132).
pick: a model with a good record (2 or more passes and a smoothed rate of 0.5 or more), on the job first, then over
all jobs, never one with a poor record on the job (P119). Ranked by the smoothed pass rate
((passed + 1) / (reviewed + 2), P77), so a model with few reviews still gets a fair chance (owner, 2026-12-03),
ties -> the lower median tokens of passed answers. About 1 pick in 5 (from that job's own launch count, so it is
deterministic) tries a model with < 3 reviews for that job instead, never one poor on it. With no good record and
no such turn: "auto". `ask`, `cycle`'s doer and `launch` try the pick when no model, or an auto route, is asked, then
one more model with a good record, then the router (the auto route asked for, else `auto`). A judge is asked as
named, auto routes included (P119).
Every chat request asks the router for its answer cache (X-FreeLLM-Cache: on; a hit costs no quota) and the
ledger keeps the provider that answered (X-Routed-Via) as routed_via (P77). A timeout is error class
"timeout"; ask retries it once on the same model with a longer limit (twice --timeout, 300 to 600 s) (P77).
scores --last n: the reviewed, pass and median columns cover only each job+model's last n reviewed
launches (ledger order); launches stay all-time.
"""
import argparse
import concurrent.futures
import contextlib
import http.client
import io
import json
import os
import re
import secrets
import socket
import sys
import threading
import tempfile
import threading
import time
import unittest.mock
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
EMAIL = re.compile(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)*\.[^\W\d_]{2,}")  # Unicode letters in both parts
PH_OPEN, PH_CLOSE = "\u27e6", "\u27e7"  # ⟦ ⟧: rare in normal text, so a placeholder can't collide
PH_TYPES = ("SECRET", "EMAIL", "PRIVATE", "TERM")  # overlap priority, highest first
# Opaque placeholders: ⟦<4 hex tag>-<n>⟧. They hold no word a list could hold, and the guards skip them.
PH_ANY = re.compile("\u27e6\\s*([0-9a-fA-F]{4})-(\\d+)\\s*\u27e7")
# A safety net, not a scanner: shapes of common secrets. It misses split, encoded or unusual ones.
SECRET_SHAPES = (
    ("a private-key header", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("a secret, password, token or key assignment",
     re.compile(r"(?i)\b[\w-]*(?:secret|password|passwd|token|key)[\w-]*\s*[=:]\s*\S+")),
    ("a bearer token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{6,}")),
    ("a URL with a user and password", re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://[^\s/:@]+:[^\s/@]+@\S*")),
    ("a known key prefix", re.compile(r"(?<![A-Za-z0-9])(sk-[A-Za-z0-9_-]{8,}|ghp_[A-Za-z0-9]{8,}|"
                                      r"gho_[A-Za-z0-9]{8,}|github_pat_[A-Za-z0-9_]{8,}|xox[bp]-[A-Za-z0-9-]{8,}|"
                                      r"AIza[0-9A-Za-z_-]{20,}|AKIA[0-9A-Z]{12,})")),
)
WHY = ("wrong", "partly", "unusable")  # the kinds of fail, stored beside verdict "fail" (card 823)
REVIEW_FORM = "|".join(("pass", *WHY, "unused"))
MIN_REVIEWS = 3   # a model with fewer reviewed launches for a job is one pick explores (P77)
EXPLORE_EVERY = 5  # one pick in this many explores an under-reviewed model
JUDGE_FAIL_HOURS = 24  # a failed judge call counts against its model this long (P106)
REST_AFTER, REST_HOURS = 3, 1  # card 904: this many failures in a row rest a named model this long
NO_KEY_SKIP_HOURS = 1  # a no-key reply skips a model that answered in the day before it only this long (P132)
NO_KEY = "No candidate model has a configured, usable provider key"  # the router's text for a model with no key
LONG_TOKEN = re.compile(r"[A-Za-z0-9+/_=-]{40,}")
_SEEN_KEYS = set()  # every key value read this run, so any output can be scrubbed of it


class Refused(Exception):
    """A guard refused the call; nothing was sent."""


class Failed(Exception):
    def __init__(self, error_class: str, text: str, reset_at: float = None):
        super().__init__(text)
        self.error_class = error_class
        self.reset_at = reset_at  # epoch seconds, when a 429 names its reset (P108)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # urllib then raises HTTPError with the 3xx code, and nothing is re-sent


# No proxy handler from the environment and no redirect following: the key goes to one host only.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)


def scrub(text: str) -> str:
    for k in sorted(_SEEN_KEYS, key=len, reverse=True):
        if k:
            text = text.replace(k, "<key>")
    return text


_tls = threading.local()  # P96: per piece when pieces run at once: its output buffer and line prefix
_ledger_lock = threading.Lock()


def say(text: str) -> None:
    buf = getattr(_tls, "buf", None)
    out = buf or sys.stdout
    out.write(("" if buf else getattr(_tls, "prefix", "")) + str(text) + "\n")  # one write: lines don't interleave
    out.flush()


def ledger_path(project: Path) -> Path:
    folder = project / ".handoff" / "gateway"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "ledger.jsonl"


def append_ledger(project: Path, row: dict) -> None:
    with _ledger_lock, ledger_path(project).open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_ledger(project: Path) -> list:
    """Every valid JSON-object line; a line that is not UTF-8 or not an object is skipped."""
    p = ledger_path(project)
    if not p.exists():
        return []
    rows = []
    for raw in p.read_bytes().splitlines():
        try:
            row = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def job_type(text) -> str:
    return " ".join(str(text or "").lower().split()) or "general"


def score_table(rows: list, last: int = 0) -> dict:
    """{(job, model): {"launches", "reviewed", "passed", "tokens": [tokens of passed answers]}}.

    Counts answered launches by the model that actually answered; the latest review of an id wins.
    last > 0: reviewed/passed/tokens cover only the last `last` reviewed launches of each key. A key also gets
    "wrong", "partly", "unusable" (same window) and "unused" (all time) counts, each only when above 0."""
    reviews = {r.get("id"): r for r in rows if r.get("kind") == "review"}
    table, seen = {}, {}
    for r in rows:
        if r.get("kind") == "review" or r.get("status") != "done":
            continue
        key = (job_type(r.get("job")), r.get("model_answered") or r.get("model_asked") or "auto")
        s = table.setdefault(key, {"launches": 0, "reviewed": 0, "passed": 0, "tokens": []})
        s["launches"] += 1
        review = reviews.get(r.get("id"), {})
        v = review.get("verdict")
        if v in ("pass", "fail"):
            seen.setdefault(key, []).append((v, r.get("tokens"), review.get("why")))
        elif v == "unused":
            s["unused"] = s.get("unused", 0) + 1
    for key, marks in seen.items():
        s = table[key]
        for v, tokens, why in marks[-last:] if last > 0 else marks:
            s["reviewed"] += 1
            if v == "pass":
                s["passed"] += 1
                if isinstance(tokens, (int, float)):
                    s["tokens"].append(tokens)
            elif why in WHY:
                s[why] = s.get(why, 0) + 1
    return table


def median(values: list):
    v = sorted(values)
    if not v:
        return None
    mid = len(v) // 2
    return v[mid] if len(v) % 2 else (v[mid - 1] + v[mid]) / 2


def smoothed_rate(passed: int, reviewed: int) -> float:
    """P77: Laplace-smoothed pass rate, so 2 of 2 outranks 6 of 16 (a fair chance for few reviews: owner, 2026-12-03)."""
    return (passed + 1) / (reviewed + 2)


def is_timeout(e: BaseException) -> bool:
    if isinstance(e, (TimeoutError, socket.timeout)):
        return True
    reason = getattr(e, "reason", e)
    return isinstance(reason, (TimeoutError, socket.timeout)) or "timed out" in str(reason).lower()


def epoch(stamp: str):
    """Epoch seconds of a ledger time, or None."""
    try:
        return time.mktime(time.strptime(stamp or "", "%Y-%m-%d %H:%M:%S"))
    except (ValueError, OverflowError):
        return None


def named_reset(retry_after, body: str):
    """Epoch seconds of the reset a 429 names: its Retry-After seconds, else retryAtMs in the body; None when it
    names neither (P108)."""
    if re.fullmatch(r"[0-9]{1,7}", str(retry_after or "").strip()):
        return time.time() + int(retry_after)
    m = re.search(r'"retryAtMs"\s*:\s*([0-9]{13})(?![0-9])', body)
    return int(m.group(1)) / 1000 if m else None


def last_calls(rows: list) -> dict:
    """{model asked: its last launch row}. A launch refused by a guard sent nothing, so it is no call; a refused
    --model value still counts, as it turns the model itself away."""
    return {r["model_asked"]: r for r in rows if not r.get("kind") and r.get("model_asked")
            and (r.get("status") != "refused" or "--model" in str(r.get("error") or ""))}


def resting_models(rows: list, now: float, skipped: set = frozenset()) -> set:
    """A free model that fails 3 times in a row rests for an hour while the others keep working (owner, 2026-12-27).
    Card 904: a success resets the count; a launch that reached no model (guard, gateway-down, auth) and a 429 that
    names its reset (P108) don't count; none rests unless a model that answered in that hour is still in use (not
    resting and not in `skipped`)."""
    streak, answered = {}, []  # streak: model -> (failures in a row, time of the last)
    for r in rows:
        if r.get("kind"):
            continue
        if r.get("status") == "done":
            streak.pop(r.get("model_asked"), None)
            streak.pop(r.get("model_answered"), None)
            if now - (epoch(r.get("time")) or 0) < REST_HOURS * 3600:
                answered.append(r.get("model_answered") or r.get("model_asked"))
        elif r.get("status") == "failed" and r.get("error_class") not in ("gateway-down", "auth") \
                and not r.get("reset_at"):
            m = r.get("model_asked")
            streak[m] = (streak.get(m, (0, 0))[0] + 1, epoch(r.get("time")) or 0)
    rest = {m for m, (n, at) in streak.items()
            if m and not m.startswith("auto") and n >= REST_AFTER and now - at < REST_HOURS * 3600}
    return rest if set(answered) - rest - skipped else set()


def down_models(rows: list, now: float = None) -> set:
    """Models whose last call was turned away by name (by the router, a no-key reply aside, or by the guard on the
    --model value), named models whose last call got a 429 naming a reset that has not passed (P108), and resting
    models (card 904)."""
    now = time.time() if now is None else now
    out = {
        m for m, r in last_calls(rows).items()
            if (r.get("status") == "failed" and r.get("error_class") == "model" and NO_KEY not in str(r.get("error")))
            or (not m.startswith("auto") and (epoch(r.get("reset_at")) or 0) > now)
            or (r.get("status") == "refused" and "--model" in str(r.get("error") or ""))}
    return out | resting_models(rows, now, out)


def model_refused(project: Path, model: str) -> bool:
    """The guard on the --model value would turn this name away (the same check as in launch)."""
    if model in {r.get("model_answered") for r in read_ledger(project)}:
        return False
    try:
        check_text(project, model, "the --model value")
    except Refused:
        return True
    return False


def is_poor(s: dict) -> bool:
    return s["reviewed"] >= 2 and smoothed_rate(s["passed"], s["reviewed"]) < 0.5


def good_models(rows: list, job: str) -> list:
    """P119: the models with a good record, best first: 2 or more passes and a smoothed rate of 0.5 or more; those
    with that record on this job, then those with it over all jobs and no poor record on this one."""
    job = job_type(job)
    down = down_models(rows)
    here, ever = {}, {}
    for (j, m), s in score_table(rows).items():
        if m in down or m.startswith("auto"):
            continue
        total = ever.setdefault(m, {"reviewed": 0, "passed": 0, "tokens": []})
        for k in total:
            total[k] += s[k]
        if j == job:
            here[m] = s

    def rank(table: dict) -> list:
        good = [m for m, s in table.items() if s["passed"] >= 2 and smoothed_rate(s["passed"], s["reviewed"]) >= 0.5]
        return sorted(good, key=lambda m: (-smoothed_rate(table[m]["passed"], table[m]["reviewed"]),
                                           median(table[m]["tokens"]) if table[m]["tokens"] else float("inf"), m))

    poor = {m for m, s in here.items() if is_poor(s)}
    return list(dict.fromkeys(rank(here) + [m for m in rank(ever) if m not in poor]))


def pick_model(rows: list, job: str) -> str:
    job = job_type(job)
    down = down_models(rows)
    table = {k: v for k, v in score_table(rows).items() if k[1] not in down}
    launches = sum(1 for r in rows if r.get("kind") != "review" and "status" in r and job_type(r.get("job")) == job)
    if launches % EXPLORE_EVERY == EXPLORE_EVERY - 1:
        reviewed = {m: s["reviewed"] for (j, m), s in table.items() if j == job}
        poor = {m for (j, m), s in table.items() if j == job and is_poor(s)}
        fresh = sorted(m for m in {m for (_, m) in table} - poor
                       if not m.startswith("auto") and reviewed.get(m, 0) < MIN_REVIEWS)
        if fresh:
            return fresh[(launches // EXPLORE_EVERY) % len(fresh)]
    return (good_models(rows, job) or ["auto"])[0]


def get_key(key_env: str) -> str:
    """The key, or Refused. The message names the variable, never its value."""
    if not key_env:
        raise Refused("no key variable named (--key-env or TEAM_GATEWAY_KEY_ENV)")
    raw = os.environ.get(key_env, "")
    key = raw.strip()
    _SEEN_KEYS.update({raw, key} - {""})
    if not key:
        raise Refused(f"the key variable {key_env} is unset or empty")
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in key):
        raise Refused(f"the key variable {key_env} holds whitespace or control characters")
    return key


def check_host(base_url: str, allow_host: str) -> None:
    parsed = urllib.parse.urlparse(base_url or "")
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise Refused("no usable base URL (--base-url or TEAM_GATEWAY_URL)")
    host = parsed.hostname.lower()
    if host not in LOCAL_HOSTS and host != (allow_host or "").lower():
        raise Refused(f"host {host} is not local and not allowed with --allow-host")


def check_brief(project: Path, text: str, max_kb: float = 200) -> None:
    if not text.strip():
        raise Refused("the brief is empty")
    if len(text.encode("utf-8")) > max_kb * 1024:
        raise Refused(f"the brief is over {max_kb:g} KB (raise it with --max-brief-kb)")
    check_text(project, text, "the brief")


def check_text(project: Path, text: str, what: str) -> None:
    """Refuse a private word, an email or a secret shape in text; placeholders are skipped."""
    text = PH_ANY.sub(" ", text)
    for kind, shape in SECRET_SHAPES:
        if shape.search(text):
            raise Refused(f"{what} holds something shaped like a secret ({kind})")
    for m in LONG_TOKEN.finditer(text):
        tok = m.group(0)
        if any(c.isdigit() for c in tok) and any(c.isalpha() for c in tok):
            raise Refused(f"{what} holds something shaped like a secret (a long token-like string)")
    low = text.lower()
    for n, word in private_words(project):
        if word.lower() in low:
            # Names the line number only, so the private word itself is not echoed.
            raise Refused(f"{what} holds private word line {n} of .handoff/private-words.txt")
    if EMAIL.search(text):
        raise Refused(f"{what} holds something shaped like an email address")


def read_list(f: Path, label: str, min_len: int = 1) -> list:
    """[(line, entry)] of a utf-8-sig list file, skipping blanks and # comments."""
    try:
        lines = f.read_text(encoding="utf-8-sig").splitlines()
    except UnicodeDecodeError:
        raise Refused(f"{label} is not UTF-8")
    return [(n, w.strip()) for n, w in enumerate(lines, 1)
            if len(w.strip()) >= min_len and not w.strip().startswith("#")]


def private_words(project: Path) -> list:
    f = project / ".handoff" / "private-words.txt"
    if not f.exists():
        raise Refused(".handoff/private-words.txt must exist before anything is sent")
    words = read_list(f, ".handoff/private-words.txt")
    if not words:
        raise Refused(".handoff/private-words.txt lists no word; an empty list guards nothing")
    return words


def _flex(term: str) -> str:
    """A term as a pattern that also matches across spaces and line breaks."""
    return r"\s+".join(re.escape(t) for t in term.split())


def mask(project: Path, text: str, terms=(), tag: str = ""):
    """(masked text, {"<tag>-<n>": value}, {"<tag>-<n>": type}, {type: count}, tag).

    Overlapping hits merge into one; one placeholder per distinct value."""
    tag = (tag or secrets.token_hex(2)).lower()
    if PH_OPEN in text or PH_CLOSE in text:
        raise Refused("the brief holds a placeholder bracket; remove it before sending")
    spans = []
    for _, shape in SECRET_SHAPES:
        spans += [(m.start(), m.end(), "SECRET") for m in shape.finditer(text)]
    for m in LONG_TOKEN.finditer(text):
        if any(c.isdigit() for c in m.group(0)) and any(c.isalpha() for c in m.group(0)):
            spans.append((m.start(), m.end(), "SECRET"))
    spans += [(m.start(), m.end(), "EMAIL") for m in EMAIL.finditer(text)]
    for kind, entries in (("PRIVATE", [w for _, w in private_words(project)]), ("TERM", list(terms))):
        for entry in entries:
            spans += [(m.start(), m.end(), kind) for m in re.finditer(_flex(entry), text, re.I) if m.end() > m.start()]
    merged = []
    for start, end, kind in sorted(spans):
        if merged and start < merged[-1][1]:
            last = merged[-1]
            top = min(last[2], kind, key=PH_TYPES.index)
            merged[-1] = (last[0], max(last[1], end), top)
        else:
            merged.append((start, end, kind))
    mapping, types, by_value, counts, parts, pos = {}, {}, {}, {k: 0 for k in PH_TYPES}, [], 0
    for start, end, kind in merged:
        value = text[start:end]
        if value not in by_value:
            counts[kind] += 1
            name = f"{tag}-{len(mapping) + 1}"
            by_value[value] = name
            mapping[name] = value
            types[name] = kind
        parts += [text[pos:start], PH_OPEN + by_value[value] + PH_CLOSE]
        pos = end
    parts.append(text[pos:])
    return "".join(parts), mapping, types, {k: v for k, v in counts.items() if v}, tag


def unmask(answer: str, mapping: dict, tag: str):
    """(answer with real values back, [what could not be restored]).

    Only exact bracketed placeholders are restored. A bare look-alike (the tag without brackets),
    an unknown placeholder or a lone bracket is left as it is and reported."""
    unrestored = []

    def put_back(m):
        name = f"{m.group(1).lower()}-{m.group(2)}"
        if name in mapping:
            return PH_OPEN + "\x00" + str(list(mapping).index(name)) + PH_CLOSE  # restored below
        unrestored.append(m.group(0))
        return m.group(0)
    staged = PH_ANY.sub(put_back, answer)
    rest = staged
    for u in unrestored:
        rest = rest.replace(u, " ")
    rest = re.sub("\u27e6\x00\\d+\u27e7", " ", rest)
    leftover = re.compile("[\u27e6\u27e7]|(?<![0-9A-Za-z])" + re.escape(tag) + "-\\d+(?!\\d)", re.I)
    unrestored += [m.group(0) for m in leftover.finditer(rest)]
    names = list(mapping)
    out = re.sub("\u27e6\x00(\\d+)\u27e7", lambda m: mapping[names[int(m.group(1))]], staged)
    return out, unrestored


def read_terms(path: str) -> list:
    if not path:
        return []
    f = Path(path)
    if not f.is_file():
        raise Refused("the --terms file does not exist")
    return [w for _, w in read_list(f, "the --terms file", min_len=2)]


def maps_dir(project: Path) -> Path:
    d = project / ".handoff" / "gateway" / "maps"
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_map(project: Path, map_id: str, tag: str, mapping: dict, types: dict) -> None:
    (maps_dir(project) / f"{map_id}.json").write_text(
        json.dumps({"tag": tag, "placeholders": mapping, "types": types}, ensure_ascii=False), encoding="utf-8")


def touch_map(path: Path) -> None:
    """A map's last-used time is its file's modification time."""
    try:
        os.utime(path, None)
    except OSError:
        pass


def expire_maps(project: Path, keep_days: float) -> int:
    """Delete maps not used for keep_days days; returns how many. Their contents are never read."""
    cutoff = time.time() - keep_days * 86400
    deleted = 0
    for f in maps_dir(project).glob("*.json"):
        try:
            if f.stat().st_mtime < cutoff:
                f.unlink()
                deleted += 1
        except OSError:
            pass
    return deleted


def request(base_url: str, path: str, key: str, body=None, timeout: float = 120.0, headers_out=None):
    url = base_url.rstrip("/") + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    req.add_header("Authorization", "Bearer " + key)
    req.add_header("Content-Type", "application/json")
    if data:
        req.add_header("X-FreeLLM-Cache", "on")  # P77: an identical request is answered from the router's cache
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            if headers_out is not None:
                headers_out.update(resp.headers.items())
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if 300 <= e.code < 400:
            raise Failed("gateway-down", f"redirect HTTP {e.code} refused; nothing was re-sent")
        try:
            body_text = e.read().decode("utf-8", "replace")
        except (OSError, http.client.HTTPException):
            body_text = ""
        detail = scrub(body_text[:300])
        if e.code in (401, 403):
            raise Failed("auth", f"HTTP {e.code}")
        if e.code == 429:
            reset_at = named_reset(e.headers.get("Retry-After") if e.headers else None, body_text)
            raise Failed("rate-limit", f"HTTP 429 {detail}", reset_at)
        if e.code < 500 and "model" in detail.lower():
            raise Failed("model", f"HTTP {e.code} {detail}")
        raise Failed("worker", f"HTTP {e.code} {detail}")
    except http.client.HTTPException as e:
        raise Failed("worker", f"broken reply ({type(e).__name__})")
    except (urllib.error.URLError, OSError) as e:
        if is_timeout(e):
            raise Failed("timeout", f"no answer within {timeout:.0f} s")
        raise Failed("gateway-down", scrub(str(getattr(e, "reason", e))))
    try:
        return json.loads(raw)
    except ValueError:
        raise Failed("worker", "the answer was not JSON")


def cmd_health(a) -> int:
    try:
        check_host(a.base_url, a.allow_host)
        key = get_key(a.key_env)
    except Refused as e:
        print(f"refused: {e}")
        return 2
    try:
        data = request(a.base_url, "/v1/models", key, timeout=a.timeout)
    except Failed as e:
        print("auth" if e.error_class == "auth" else f"down {e}")
        return 1
    models = data.get("data") if isinstance(data, dict) else None
    print(f"ok {len(models) if isinstance(models, list) else 0}")
    return 0


def cmd_launch(a) -> int:
    project = Path(a.project)
    task_id = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
    row = {"id": task_id, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "model_asked": None,
           "model_answered": None, "status": "refused", "tokens": None, "brief": a.brief,
           "out": a.out, "error_class": None, "error": None, "job": job_type(a.job)}
    a.row = row  # callers read their own launch here: other launches append to the same ledger (P96)
    try:
        check_host(a.base_url, a.allow_host)
        key = get_key(a.key_env)
        brief_file = Path(a.brief)
        if not brief_file.is_file():
            raise Refused("the brief file does not exist")
        try:
            text = brief_file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise Refused("the brief file is not UTF-8")
        if not text.strip():
            raise Refused("the brief is empty")
        # A model id the gateway itself answered with is known, even when it is long enough to look secret-shaped.
        known = {r.get("model_answered") for r in read_ledger(project) if r.get("model_answered")}
        if a.model not in known:
            check_text(project, a.model, "the --model value")
        row["model_asked"] = a.model  # recorded only once it is known to hold nothing identifying
        row["maps_deleted"] = expire_maps(project, a.keep_maps_days)
        masked, mapping, types, counts, tag = mask(project, text, read_terms(a.terms))
        row["masked"] = counts
        check_brief(project, masked, a.max_brief_kb)
        out = Path(a.out)
        if out.exists():
            raise Refused("the --out file already exists; it is never overwritten")
        if not out.parent.resolve().is_dir():
            raise Refused("the --out file's folder does not exist")
        row["brief_bytes"] = len(text.encode("utf-8"))
        write_map(project, task_id, tag, mapping, types)
    except Refused as e:
        row.update(error_class="guard", error=scrub(str(e)))
        append_ledger(project, row)
        say(f"{task_id} refused: {e}")
        return 2
    try:
        heads = {}
        data = request(a.base_url, "/v1/chat/completions", key,
                       {"model": a.model, "messages": [{"role": "user", "content": masked}]}, a.timeout, heads)
        via = {k.lower(): v for k, v in heads.items()}.get("x-routed-via")
        row["routed_via"] = scrub(urllib.parse.unquote(via))[:200] if via else None
        try:
            answer = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise Failed("worker", "the answer had no message content")
        if not isinstance(answer, str) or not answer:
            raise Failed("worker", "the answer content was empty or not text")
        answer, unrestored = unmask(answer, mapping, tag)
        answer = scrub(answer)
        row["unrestored"] = unrestored
        try:
            out.write_text(answer, encoding="utf-8")
        except OSError as e:
            raise Failed("worker", f"could not write --out ({type(e).__name__})")
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        model = data.get("model")
        row.update(status="done", model_answered=model if isinstance(model, str) else None,
                   tokens=usage.get("total_tokens"), out_bytes=len(answer.encode("utf-8")))
        append_ledger(project, row)
        say(task_id + (f" ({len(unrestored)} placeholder(s) not restored; see log)" if unrestored else ""))
        return 0
    except Failed as e:
        row.update(status="failed", error_class=e.error_class, error=scrub(str(e)))
        if e.reset_at:
            row["reset_at"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(e.reset_at))
        append_ledger(project, row)
        say(f"{task_id} failed: {e.error_class}")
        return 1


def project_gateway(project: Path):
    """(base url, key variable name) from the project's CLAUDE.md gateway section, or ("", "")."""
    try:
        text = (project / "CLAUDE.md").read_text(encoding="utf-8")
    except OSError:
        return "", ""
    url = re.search(r"Base URL:\s*(https?://[^\s`(]+)", text)
    key = re.search(r"Key variable:\s*`?([A-Z][A-Z0-9_]+)`?", text)
    return (url.group(1).rstrip(".,") if url else ""), (key.group(1) if key else "")


def reset_wait(error: str, cap: int = 120):
    """Seconds to wait from a router's rate-limit text ("Soonest reset ~78s"), capped; None when not given."""
    m = re.search(r"reset\D{0,6}(\d+)\s*s", error)
    return min(int(m.group(1)) + 2, cap) if m else None


def route_tries(rows: list, job: str, asked: str) -> list:
    """P119: the models one call tries, in order: the named model, or the pick when none or an auto route is asked;
    one more with a good record; then the router: the auto route asked for, else `auto`."""
    routed = not asked or asked.startswith("auto")
    route = asked if routed and asked else "auto"
    model = pick_model(rows, job) if routed else asked
    if model == "auto":
        return [route]
    return [model] + [m for m in good_models(rows, job) if m != model][:1] + [route]


def brief_refused(rc: int, row: dict) -> bool:
    """The guard turned the brief itself away, not the model's name: another model would get the same."""
    return rc == 2 and "--model" not in str(row.get("error") or "")


# P145: the words a verdict is made of
VERDICT_WORDS = re.compile(r"(?<![A-Za-z0-9])(?:(?:(?:final|overall)[\W_]+)?(?:verdict|result)[\W_]+)?"
                           r"(?:pass(?:ed)?|fail(?:ed)?|approved?|rejected|fixes(?:[\W_]+(?:needed|required))?|lgtm)"
                           r"(?![A-Za-z0-9])", re.I)
REASON_NUDGE = "\n\nYour last reply was a verdict with no reason. Give your verdict and say why."  # P145


def bare_verdict(text: str) -> bool:
    """P145: verdict words and nothing else, such as PASS, **Final verdict: FAIL** or LGTM."""
    return bool(VERDICT_WORDS.search(text)) and not re.search(r"[^\W_]", VERDICT_WORDS.sub("", text))


def launch_reasoned(a) -> int:
    """P145 (owner, 2026-12-11): a verdict with no reason is no answer, and it is asked again. Asked once more,
    the same model with a reminder; each bare reply counts as a fail and is kept beside the answer file (P145)."""
    brief, out, rc = a.brief, Path(a.out), 1
    a.rows = []  # every try, for the "failed twice" count (P145)
    for _ in range(2):
        rc = cmd_launch(a)
        a.rows.append(a.row)
        if rc or not bare_verdict(out.read_text(encoding="utf-8")):
            break
        rc, first = 1, a.row["id"]
        append_review(Path(a.project), first, "fail", "a verdict with no reason", "unusable")
        say("failed: a verdict with no reason")
        out.replace(out.with_name(first + ".no-reason.txt"))
        nudged = out.with_name(first + ".reason.brief.txt")
        nudged.write_text(Path(brief).read_text(encoding="utf-8") + REASON_NUDGE, encoding="utf-8")
        a.brief = str(nudged)
    a.brief = brief
    return rc


def cmd_launch_cli(a) -> int:
    """P119: `launch` with no model, or an auto route, tries the same models in the same order as `ask`; it has no
    timeout or rate-limit retry."""
    if not a.model.startswith("auto"):
        return launch_reasoned(a)
    for model in route_tries(read_ledger(Path(a.project)), a.job, a.model):
        la = argparse.Namespace(**vars(a))
        la.model = model
        rc = launch_reasoned(la)
        if rc == 0 or brief_refused(rc, la.row):
            break
    return rc


def cmd_ask(a) -> int:
    """One call: write the brief, pick the model from the scores, launch, retry on another model with a good record
    and then on `auto`, print the answer. P119: no --model, or an auto route, means the pick."""
    with contextlib.suppress(Exception):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to a code page
    project = Path(a.project)
    url, key_env = project_gateway(project)
    a.base_url = a.base_url or url
    a.key_env = a.key_env or key_env
    folder = project / ".handoff" / "gateway"
    folder.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", a.name or job_type(a.job)).strip("-")[:40] or "ask"
    stem = f"{stem}-{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}"
    if a.text:
        brief = folder / f"{stem}.brief.txt"
        brief.write_text(a.text, encoding="utf-8")
    elif a.brief:
        brief = Path(a.brief)
    else:
        say("refused: give --text or --brief")
        return 2
    terms = Path(a.terms) if a.terms else folder / f"{stem}.terms.txt"
    if not a.terms:
        terms.write_text("", encoding="utf-8")
    no_auto = getattr(a, "no_auto", False)  # P106: a judge call; the cycle moves on to the next judge itself
    # a judge is asked as named, an auto route included (P119)
    tries = [a.model] if no_auto else route_tries(read_ledger(project), a.job, a.model)
    ran, stretched = [], False
    call = cmd_launch if no_auto else launch_reasoned  # a judge: cmd_cycle asks it again itself (P145)
    for n, m in enumerate(tries):
        out = folder / f"{stem}{'' if n == 0 else '-' + str(n + 1)}.out.txt"
        la = argparse.Namespace(**vars(a))
        la.brief, la.out, la.model, la.terms = str(brief), str(out), m, str(terms)
        rc = call(la)
        ran.extend(getattr(la, "rows", [la.row]))
        if rc == 1 and not stretched and la.row.get("error_class") == "timeout":
            # P77 (owner, 2026-12-03): a slow, smarter model gets one more try with a longer limit.
            stretched = True
            la.timeout = min(max(2 * a.timeout, 300.0), 600.0)
            out = folder / f"{stem}-{n + 1}-long.out.txt"
            la.out = str(out)
            say(f"timed out: one more try on {m} with {la.timeout:.0f} s")
            rc = call(la)
            ran.extend(getattr(la, "rows", [la.row]))
        if rc == 0:
            a.row = la.row
            say("--- answer (" + str(out.relative_to(project)).replace("\\", "/") + ") ---")
            say(out.read_text(encoding="utf-8"))
            say(f"--- review it: gateway.py review <id> {REVIEW_FORM} --note ...")
            return 0
        # A guard refusal of the picked model id (some ids look secret-shaped) goes on to the next try.
        if brief_refused(rc, la.row):
            break
    if rc == 2:
        say("refused: nothing was sent; fix the brief and ask again")
        return 2
    if no_auto:
        return 1
    # Delegate as much as possible (owner): a rate limit is waited out once, then auto is tried again.
    last = ran[-1]
    wait = reset_wait(last.get("error") or "") if last.get("error_class") == "rate-limit" else None
    if wait is not None:
        say(f"rate-limited: waiting {wait} s for the router's reset, then one more try on {tries[-1]}")
        time.sleep(wait)
        out = folder / f"{stem}-{len(tries) + 1}.out.txt"
        la = argparse.Namespace(**vars(a))
        la.brief, la.out, la.model, la.terms = str(brief), str(out), tries[-1], str(terms)
        rc = call(la)
        ran.extend(getattr(la, "rows", [la.row]))
        if rc == 0:
            a.row = la.row
            say("--- answer (" + str(out.relative_to(project)).replace("\\", "/") + ") ---")
            say(out.read_text(encoding="utf-8"))
            say(f"--- review it: gateway.py review <id> {REVIEW_FORM} --note ...")
            return 0
    # The records check wants the ledger ids and the real try count on this line (owner).
    k = len(ran)
    ids = ", ".join(str(e.get("id", "?")) for e in ran)
    say(f"failed twice: do the part here and record `GATEWAY: none: failed twice ({k} tries: {ids})`")
    return 1


def append_review(project: Path, task_id: str, verdict: str, note: str, why: str = "") -> None:
    append_ledger(project, {"kind": "review", "id": task_id, "verdict": verdict, "note": " ".join(note.split())[:200],
                            **({"why": why} if why else {}), "time": time.strftime("%Y-%m-%d %H:%M:%S")})


def _ask_quiet(a, text: str, job: str, model, name: str, no_auto: bool = False):
    """Run cmd_ask with its output kept back; pass on only the progress lines. Returns (rc, its own answered row, {} on failure)."""
    ns = argparse.Namespace(**vars(a))
    ns.text, ns.brief, ns.job, ns.model, ns.name = text, "", job, model or "", name  # a.terms stays: every call masks it
    ns.no_auto = no_auto
    buf, out, stop = io.StringIO(), sys.stdout, threading.Event()
    prefix = getattr(_tls, "prefix", "")

    def beat(every: float, t0: float) -> None:  # P88: a keep-alive line while the launch is open
        while not stop.wait(every):
            out.write(f"{prefix}keep-alive: {name} working ({int(time.time() - t0)} s)\n")
            out.flush()

    if getattr(a, "keepalive", 0) > 0:
        threading.Thread(target=beat, args=(a.keepalive, time.time()), daemon=True).start()
    _tls.buf = buf  # not redirect_stdout: that is process-wide, and pieces run in threads (P96)
    try:
        rc = cmd_ask(ns)
    finally:
        _tls.buf = None
        stop.set()
    for line in buf.getvalue().splitlines():
        if line.startswith(("timed out", "rate-limited", "failed", "refused")):
            say(line)
    return rc, (ns.row if rc == 0 else {})


def pick_checker(rows: list, doer_model: str, want_all: bool = False, min_reviews: int = 1):
    """P78 audit T1: the best-scoring requestable model other than the doer's, else auto:smart (which, like a
    failed named model's fallback in ask, may route to the doer's model). A failed launch counts as a failed
    review (except a 429 that names its reset, P108), and a model with no passed review is never picked (P82)."""
    reviews = {r["id"]: r["verdict"] for r in rows if r.get("kind") == "review" and "id" in r and "verdict" in r}
    cand = {}
    for r in rows:
        # P99: an answer counts for the model that gave it, so models reached through an auto route are in the pool
        m = (r.get("model_answered") if r.get("status") == "done" else None) or r.get("model_asked")
        if not r.get("kind") and r.get("status") in ("done", "failed") and not r.get("reset_at") \
                and isinstance(m, str) and m \
                and not m.startswith("auto") and m.split("/")[-1] != doer_model.split("/")[-1]:
            c = cand.setdefault(m, [0, 0, 0])
            if r.get("status") == "failed":
                c[0] += 1
            elif reviews.get(r.get("id")) in ("pass", "fail"):
                c[0] += 1
                c[1] += reviews[r["id"]] == "pass"
                c[2] += 1
    valid = {m: c for m, c in cand.items() if c[1] and c[2] >= min_reviews}
    ranked = sorted(valid, key=lambda m: (-smoothed_rate(valid[m][1], valid[m][0]), -valid[m][0], m))
    return ranked if want_all else (ranked[0] if ranked else "auto:smart")


def judge_pool(rows: list, doer_model: str, now: float = None) -> list:
    """P99: judges are picked by their judging record, from a wider pool of models (owner, 2026-12-07). The record
    is the reviewed `check` launches, counted under the model that answered, plus failed judge calls under the
    model asked; first the models with 3 or more reviewed verdicts and a smoothed rate of 0.5 or more, then the
    general ranking; a model with 3 or more counted judge calls and a rate under 0.5, the doer's model and a model
    the router turns away are left out (P99; a no-key reply: for 24 hours at
    most, P108; 1 hour for a model that answered in the day before, P132). A failed judge call counts for JUDGE_FAIL_HOURS only (a row with no
    readable time always counts), so one outage does not remove a good judge for good (P106)."""
    reviews = {r["id"]: r["verdict"] for r in rows if r.get("kind") == "review" and "id" in r and "verdict" in r}
    now = time.time() if now is None else now

    def stale(r) -> bool:
        at = epoch(r.get("time"))
        return at is not None and now - at > JUDGE_FAIL_HOURS * 3600

    rec = {}  # model -> [counted, passed, reviewed]
    for r in rows:
        if r.get("kind") or job_type(r.get("job")) != "check":
            continue
        v = reviews.get(r.get("id"))
        if r.get("status") == "failed":
            if stale(r) or r.get("reset_at"):  # a rate limit that names its reset is no failure (P108)
                continue
            m = r.get("model_asked")
        elif r.get("status") == "done" and v in ("pass", "fail"):
            m = r.get("model_answered") or r.get("model_asked")
        else:
            continue
        if isinstance(m, str) and m and not m.startswith("auto"):
            c = rec.setdefault(m, [0, 0, 0])
            c[0] += 1
            if r.get("status") == "done":
                c[1] += v == "pass"
                c[2] += 1
    rate = {m: smoothed_rate(c[1], c[0]) for m, c in rec.items()}
    proven = sorted((m for m, c in rec.items() if c[2] >= 3 and c[1] and rate[m] >= 0.5),
                    key=lambda m: (-rate[m], -rec[m][0], m))
    out = {m for m, c in rec.items() if c[0] >= 3 and rate[m] < 0.5} | down_models(rows, now)

    def nokey_out(m, r) -> bool:
        """P132: a no-key reply skips a model that answered in the 24 hours before it for NO_KEY_SKIP_HOURS (a
        rate-limited key looks the same); one that did not, or a reply with no readable time, for JUDGE_FAIL_HOURS."""
        at = epoch(r.get("time"))
        if at is None:
            return True
        ok = any(x.get("status") == "done" and m in (x.get("model_asked"), x.get("model_answered"))
                 and (epoch(x.get("time")) or 0) and 0 <= at - epoch(x.get("time")) <= 24 * 3600 for x in rows)
        return now - at <= (NO_KEY_SKIP_HOURS if ok else JUDGE_FAIL_HOURS) * 3600

    out |= {m for m, r in last_calls(rows).items() if NO_KEY in str(r.get("error") or "") and nokey_out(m, r)}  # P108
    pool = dict.fromkeys(proven + pick_checker(rows, doer_model, want_all=True, min_reviews=3))
    return [m for m in pool if m not in out and m.split("/")[-1] != doer_model.split("/")[-1]]


def pick_judges(rows: list, doer_model: str, given: list = ()) -> list:
    """P83: three judges: the given models, then the best-scoring other models, padded with auto routes. P85: a
    picked judge has 3 or more reviewed answers (owner, 2026-12-03); failed launches don't count toward the 3 (P85).
    P99: the best-scoring come from judge_pool."""
    judges = list(dict.fromkeys(given))
    for m in judge_pool(rows, doer_model) + ["auto:smart", "auto:fast", "auto"]:
        if len(judges) < 3 and m not in judges:
            judges.append(m)
    return judges[:3]


def cmd_cycle(a) -> int:
    """P78: a doer carries out the requirements and a checker checks the output, cycling as needed with a progress
    update each time (owner, 2026-12-03); the numbered fixes and the --max-cycles stop are builder detail (P78).
    P86: one executor and judge 1 cycle until judge 1 is satisfied; judge 2 then checks the output and goes back to
    the executor as many cycles as needed; once judges 1 and 2 agree the cycle ends, and if they can't agree judge 3
    is called in (owner, 2026-12-03). Judge 1 rechecking judge 2's answer, judge 3 cycling with the executor and
    having the final say, a judge with no verdict giving way to the next model, the opt-in --max-cycles cap and
    the stop with no answer on a failed executor launch are builder detail (P86). A judge whose call fails gives
    way to the next judge at once; with no judge left the cycle stops (P106)."""
    with contextlib.suppress(Exception):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(a.brief) > 1:
        return cmd_pieces(a)
    project = Path(a.project)
    reqs = a.text
    if not reqs and a.brief:
        try:
            reqs = Path(a.brief[0]).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            say(f"refused: cannot read the brief ({type(e).__name__})")
            return 2
    if not reqs or not reqs.strip():
        say("refused: give --text or --brief")
        return 2
    base, total = a.name or job_type(a.job), max(0, a.max_cycles)  # 0 or less = no cap; the default is 3 (owner, 2026-12-09, P131)
    given = [m.strip() for m in a.checker_model.split(",") if m.strip()]
    st = {"answer": "", "fixes": "", "id": None, "out": None, "i": 0, "judges": None, "doer": "", "used": set()}

    def step() -> str:
        return f"cycle {st['i']}"

    def do() -> int:
        if total and st["i"] >= total:
            return 3
        st["i"] += 1
        prompt = reqs if st["i"] == 1 else (reqs + "\n\nYour previous answer:\n" + st["answer"] + "\n\nA judge found "
                                            "these problems. Fix every one and return the full corrected answer "
                                            "only:\n" + st["fixes"])
        rc, row = _ask_quiet(a, prompt, a.job, a.model, f"{base}-do{st['i']}")
        if rc != 0:
            say(f"{step()}: doer {'refused' if rc == 2 else 'failed'}; stopping")
            return rc
        out = Path(row.get("out") or "")
        out = out if out.is_absolute() else project / out
        st.update(id=row.get("id"), out=out, answer=out.read_text(encoding="utf-8"))
        if st["judges"] is None:
            doer = row.get("model_asked") or ""
            doer = row.get("model_answered") or doer if doer.startswith("auto") else doer  # auto: who answered
            st["judges"], st["doer"] = pick_judges(read_ledger(project), doer, given), doer
            say(f"judges: {', '.join(st['judges'])}")
        say(f"{step()}: doer {st['id']} answered ({row.get('model_answered')})")
        return 0

    def judge(j: int, again: bool = False):
        check = ("Judge a delegated answer against its requirements, for correctness and quality.\n\nRequirements:\n"
                 + reqs + "\n\nAnswer to judge:\n" + st["answer"] + "\n\nReply with the first line exactly APPROVED "
                 "if the answer meets every requirement, has no errors and is good quality, then one line saying why. "
                 "Otherwise reply with the first line FIXES, then a numbered list of each concrete problem and how "
                 "to fix it. A verdict with no reason is not counted. Nothing else. "
                 "Do not carry out the requirements yourself: only judge the answer.")  # P99: judges redid the task
        if again:
            check += ("\n\nYour last reply had no verdict with a reason. The first line must be exactly APPROVED or "
                      "exactly FIXES, with your reason under it.")
        rc, row = _ask_quiet(a, check, "check", st["judges"][j - 1], f"{base}-judge{j}-{st['i']}", no_auto=True)
        if rc == 1 or (rc == 2 and model_refused(project, st["judges"][j - 1])):
            st["down"] = True  # P106: this judge cannot be reached, or its name is refused; verdict() swaps it at once
            return 0, None
        if rc != 0:  # refused for the text sent, so the next judge would be refused too
            say(f"{step()}: judge {j} refused; answer {st['id']} is unchecked")
            return rc, False
        c_out = Path(row.get("out") or "")
        lines = [x for x in (c_out if c_out.is_absolute() else project / c_out).read_text(encoding="utf-8")
                 .splitlines() if x.strip()]
        # reasoning models think aloud first, so the verdict is the last APPROVED or FIXES line
        at = [k for k, x in enumerate(lines) if x.strip(" *#`_").upper().startswith(("APPROVED", "FIXES"))]
        # no verdict, or nothing but verdict words (P145): a failed review for this judge only, then it is asked again
        if not at or bare_verdict("\n".join(lines)):
            append_review(project, row.get("id", ""), "fail", "cycle judge: no APPROVED or FIXES line with a reason",
                          "unusable")
            return 0, None
        if lines[at[-1]].strip(" *#`_").upper().startswith("APPROVED"):
            # P99: cmd_review scores this approval once the final check of the answer is recorded
            # shortcut: only approvals are scored, score FIXES too if judges start objecting to good answers
            append_ledger(project, {"kind": "judged", "id": row.get("id", ""), "of": st["id"],
                                    "time": time.strftime("%Y-%m-%d %H:%M:%S")})
            say(f"{step()}: judge {j} approved")
            return 0, True
        else:
            # the fixes follow the verdict, on its line or under it, else they came before it (P145)
            rest = VERDICT_WORDS.sub("", lines[at[-1]], count=1).strip(" *#`_:.-")
            st["fixes"] = ("\n".join([rest] + lines[at[-1] + 1:]).strip() or "\n".join(lines[:at[-1]]).strip())
        n = max(1, sum(1 for x in st["fixes"].splitlines() if re.match(r"\s*\d+[.)]", x)))
        say(f"{step()}: judge {j} asked for {n} fix(es)")
        append_review(project, st["id"], "fail", f"cycle judge {j}: " + st["fixes"][:150])
        return 0, False

    def verdict(j: int):
        """A judge with no verdict is asked once more (P99), then gives way to the next qualified model not yet used
        in this run (P86). A judge whose call failed gives way at once (P106)."""
        again = False
        while True:
            rc, ok = judge(j, again)
            if rc or ok is not None:
                return rc, ok
            down = st.pop("down", False)
            what = "failed" if down else "gave no verdict"
            again = not again and not down
            if again:
                say(f"{step()}: judge {j} gave no verdict; asking it once more")
                continue
            st["used"].add(st["judges"][j - 1])
            nxt = [m for m in judge_pool(read_ledger(project), st["doer"]) +
                   ["auto:smart", "auto:fast", "auto"] if m not in st["used"] and m not in st["judges"]]
            if not nxt:
                say(f"{step()}: judge {j} {what} and no judge is left; stopping")
                return 1, False
            say(f"{step()}: judge {j} {what}; judge {j} is now {nxt[0]}")
            st["judges"][j - 1] = nxt[0]

    def until_ok(j: int) -> int:
        while True:
            rc, ok = verdict(j)
            if rc or ok:
                return rc
            rc = do()
            if rc:
                return rc

    def run() -> int:
        rc = do() or until_ok(1)
        first = st["id"]
        rc = rc or until_ok(2)
        if rc or st["id"] == first:  # judge 2 approved judge 1's answer as it was: they agree
            return rc
        rc, ok = verdict(1)
        if rc or ok:
            return rc
        say(f"{step()}: judges 1 and 2 disagree; judge 3 decides")
        return until_ok(3)

    rc = run()
    if rc == 0:
        a.result = (st["out"], st["id"])
        say(f"approved after {st['i']} cycle(s): {st['out']} (doer {st['id']}); verify it, then: "
              f"gateway.py review {st['id']} {REVIEW_FORM}")
    elif rc == 3:
        say(f"not approved after {total} cycle(s); last answer {st['out']} (doer {st['id']}); "
            f"if {total} is not enough, run it again with --max-cycles {total * 2} (P131)")
    return rc


def cmd_pieces(a) -> int:
    """P96: a task broken into smaller tasks, as many FreeLLM executors as possible working on them at once with their
    judges, and one final check by Claude on the combined output (owner, 2026-12-07). One brief file per smaller task,
    one cycle each, joined in brief order, no cap on how many run and the NOT APPROVED marker are builder detail (P96)."""
    project = Path(a.project)
    if a.text or not all(Path(b).is_file() for b in a.brief):
        say("refused: give one existing brief file per piece, and no --text")
        return 2
    base = a.name or job_type(a.job)

    def one(item):
        k, brief = item
        ns = argparse.Namespace(**vars(a))
        ns.brief, ns.name, ns.result = [brief], f"{base}-p{k}", None
        _tls.prefix = f"[{k}] "
        try:
            cmd_cycle(ns)
        except Exception as e:  # one broken piece must not lose the others
            say("error: " + scrub(f"{type(e).__name__}: {e}"))
        return ns.result

    say(f"{len(a.brief)} pieces, all running at once")
    with concurrent.futures.ThreadPoolExecutor(len(a.brief)) as pool:
        results = list(pool.map(one, enumerate(a.brief, 1)))
    parts = [r[0].read_text(encoding="utf-8").rstrip("\n") if r else f"[PIECE {k} NOT APPROVED: {Path(b).name}]"
             for k, (r, b) in enumerate(zip(results, a.brief), 1)]
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", base).strip("-")[:40] or "pieces"
    out = ledger_path(project).parent / f"{stem}-combined-{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}.out.txt"
    out.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    ids = [r[1] for r in results if r]
    say(f"{len(ids)} of {len(a.brief)} pieces approved; combined: {out}")
    say(f"one final check: read the combined file, then gateway.py review <id> {REVIEW_FORM} for: {', '.join(ids) or 'none'}")
    return 0 if len(ids) == len(a.brief) else 1


def cmd_list(a) -> int:
    for r in [r for r in read_ledger(Path(a.project)) if not r.get("kind")][-a.last:]:
        print(f"{r.get('id')} {r.get('time')} {r.get('status')} {r.get('model_answered') or r.get('model_asked')} "
              f"tokens={r.get('tokens')} out={r.get('out')}")
    return 0


def usage_counts(rows: list, now: float) -> tuple:
    """(today, yesterday, judged today, last launch time or None) by local date; rows without a valid time are skipped.
    A refused launch sent nothing, so it is no job."""
    day = lambda t: time.strftime("%Y-%m-%d", time.localtime(t))
    today, yesterday = day(now), day(now - 86400)
    n = {today: 0, yesterday: 0}
    judged, last = 0, None
    for r in rows:
        t = str(r.get("time") or "")
        if epoch(t) is None:
            continue
        if r.get("kind") == "judged":
            judged += t[:10] == today
        elif not r.get("kind") and r.get("status") != "refused":
            n[t[:10]] = n.get(t[:10], 0) + 1
            last = max(last or t, t)
    return n[today], n[yesterday], judged, last


def usage_verdict(today: int, router: str, hour: int) -> tuple:
    """(exit code, note line or None): a day with no gateway job while the router answers is UNUSED after 10:00 (PS46).
    router is "up", "down" (no answer at all) or "error" (it answered, but with an error)."""
    if today > 0:
        return 0, None
    if router == "down":
        return 0, "note: router down, use the Claude cycle"
    if hour < 10:
        return 0, "note: early"
    if router == "error":
        return 1, "UNUSED: router answered with an error and no gateway job ran today; fix the router, then send every delegable text part through cycle"
    return 1, "UNUSED: router up, no gateway job today; send every delegable text part through cycle"


def cmd_usage(a) -> int:
    try:
        check_host(a.base_url, a.allow_host)
        key = get_key(a.key_env)
    except Refused as e:
        print(f"refused: {e}")
        return 2
    now = time.time()
    today, yesterday, judged, last = usage_counts(read_ledger(Path(a.project)), now)
    age = f"{(now - epoch(last)) / 3600:.1f}h" if epoch(last) else "none"
    print(f"usage today={today} yesterday={yesterday} judged_today={judged} last={last or 'none'} age={age}")
    heads = {}
    try:
        request(a.base_url, "/v1/models", key, timeout=a.timeout, headers_out=heads)
        state = "up"
    except Failed as e:  # no answer (down, timeout) is down; an answer with an error is not
        state = "error " + e.error_class if e.error_class in ("auth", "rate-limit", "worker", "model") else "down"
    upstream = {k.lower(): v for k, v in heads.items()}.get("x-freellm-upstream") or "none"
    print(f"router={state} upstream={upstream}")
    code, note = usage_verdict(today, state.split()[0], time.localtime(now).tm_hour)
    if note:
        print(note)
    return code


def cmd_log(a) -> int:
    for r in read_ledger(Path(a.project)):
        if r.get("id") == a.id and not r.get("kind"):
            for k in ("id", "time", "status", "job", "model_asked", "model_answered", "routed_via", "tokens", "brief",
                      "brief_bytes", "masked", "maps_deleted", "out", "out_bytes", "error_class", "error"):
                print(f"{k}: {r.get(k)}")
            print(f"unrestored: {len(r.get('unrestored') or [])}")
            return 0
    print(f"no task {a.id}")
    return 1


def cmd_review(a) -> int:
    """Append a review row for an answered launch. Old rows are never edited."""
    project = Path(a.project)
    note = " ".join((a.note or "").split())
    if len(note) > 200:
        print("refused: the note is over 200 characters")
        return 2
    rows = read_ledger(project)
    if not any(r.get("id") == a.id and not r.get("kind") and r.get("status") == "done" for r in rows):
        print(f"refused: no answered launch {a.id}")
        return 2
    verdict, why = ("fail", a.verdict) if a.verdict in WHY else (a.verdict, "")
    append_review(project, a.id, verdict, note, why)
    # P99: judges are scored on judging: every judge that approved this answer gets the final check's verdict
    judges = {r.get("id") for r in rows if r.get("kind") == "judged" and r.get("of") == a.id and r.get("id")}
    for jid in sorted(judges):
        # an approval of an answer with any kind of fail was wrong; an unused answer counts for no judge either
        append_review(project, jid, verdict, f"judge of {a.id}: approved an answer the final check "
                      + {"pass": "passed", "fail": "failed", "unused": "left unused"}[verdict],
                      "wrong" if why else "")
    print(f"{a.id} {a.verdict}" + (f"; {len(judges)} judge(s) scored" if judges and verdict != "unused" else ""))
    if a.verdict == "fail":
        print("note: say which next time: wrong, partly or unusable (unused if nobody judged or used it)")
    return 0


def cmd_scores(a) -> int:
    rows = sorted(score_table(read_ledger(Path(a.project)), a.last).items())
    if a.job:
        rows = [r for r in rows if r[0][0] == job_type(a.job)]
    print(f"{'job':<14} {'model':<32} {'launches':>8} {'reviewed':>8} {'pass':>5} {'med.tok':>8} "
          f"{'wrong':>5} {'partly':>6} {'unusable':>8} {'unused':>6}")
    for (job, model), s in rows:
        rate = f"{100 * s['passed'] / s['reviewed']:.0f}%" if s["reviewed"] else "-"
        med = median(s["tokens"])
        med_text = "-" if med is None else f"{med:g}"
        print(f"{job:<14} {model:<32} {s['launches']:>8} {s['reviewed']:>8} {rate:>5} {med_text:>8} "
              f"{s.get('wrong', 0):>5} {s.get('partly', 0):>6} {s.get('unusable', 0):>8} {s.get('unused', 0):>6}")
    return 0


def cmd_pick(a) -> int:
    print(pick_model(read_ledger(Path(a.project)), a.job))
    return 0


def cmd_mask(a) -> int:
    """Mask a brief locally, write the masked text and its map, and run the guards. Sends nothing."""
    project = Path(a.project)
    task_id = "mask-" + time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
    try:
        brief, out = Path(a.brief), Path(a.out)
        if not brief.is_file():
            raise Refused("the brief file does not exist")
        if out.exists():
            raise Refused("the --out file already exists; it is never overwritten")
        try:
            text = brief.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise Refused("the brief file is not UTF-8")
        masked, mapping, types, counts, tag = mask(project, text, read_terms(a.terms))
        check_brief(project, masked, a.max_brief_kb)
    except Refused as e:
        print(f"refused: {e}")
        return 2
    out.write_text(masked, encoding="utf-8")
    write_map(project, task_id, tag, mapping, types)
    print(f"{task_id} masked {counts or 'nothing'}; guards ok")
    return 0


def cmd_unmask(a) -> int:
    """Put the real values back into a file from a map. Sends nothing."""
    project = Path(a.project)
    m = Path(a.map)
    if not m.is_file():
        m = maps_dir(project) / f"{a.map}.json"
    out = Path(a.out)
    if not m.is_file() or not Path(a.in_file).is_file():
        print("refused: no such map or --in file")
        return 2
    if out.exists():
        print("refused: the --out file already exists; it is never overwritten")
        return 2
    data = json.loads(m.read_text(encoding="utf-8"))
    touch_map(m)
    text, unrestored = unmask(Path(a.in_file).read_text(encoding="utf-8"), data.get("placeholders", {}),
                              str(data.get("tag", "")))
    out.write_text(text, encoding="utf-8")
    print(f"restored; {len(unrestored)} placeholder(s) not restored")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="claudia-team-setup gateway to an OpenAI-compatible endpoint")
    p.add_argument("--base-url", default=os.environ.get("TEAM_GATEWAY_URL", ""))
    p.add_argument("--key-env", default=os.environ.get("TEAM_GATEWAY_KEY_ENV", ""))
    p.add_argument("--allow-host", default="")
    p.add_argument("--project", default=os.getcwd())
    p.add_argument("--timeout", type=float, default=120.0)
    sub = p.add_subparsers(dest="cmd", required=True)
    he = sub.add_parser("health")
    la = sub.add_parser("launch")
    la.add_argument("--brief", required=True)
    la.add_argument("--out", required=True)
    la.add_argument("--model", default="auto")
    la.add_argument("--max-brief-kb", type=float, default=200)
    la.add_argument("--terms", default="")
    la.add_argument("--keep-maps-days", type=float, default=7)
    la.add_argument("--job", default="general")
    ak = sub.add_parser("ask", help="one call: brief, pick, launch, retry, print the answer")
    ak.add_argument("--job", required=True)
    ak.add_argument("--text", default="")
    ak.add_argument("--brief", default="")
    ak.add_argument("--terms", default="")
    ak.add_argument("--name", default="")
    ak.add_argument("--model", default="")
    ak.add_argument("--max-brief-kb", type=float, default=200)
    ak.add_argument("--keep-maps-days", type=float, default=7)
    cy = sub.add_parser("cycle", help="doer + judge 1, then judge 2, judge 3 on a split (P78, P86)")
    cy.add_argument("--job", required=True)
    cy.add_argument("--text", default="")
    cy.add_argument("--brief", nargs="+", action="extend", default=[])  # one per piece, repeated flag too (P96, P98)
    cy.add_argument("--name", default="")
    cy.add_argument("--model", default="")
    cy.add_argument("--checker-model", default="")
    cy.add_argument("--terms", default="")  # the anonymizer's list, masked in every executor and judge call (P98)
    cy.add_argument("--max-cycles", type=int, default=3)
    cy.add_argument("--keepalive", type=float, default=30)
    cy.add_argument("--max-brief-kb", type=float, default=200)
    cy.add_argument("--keep-maps-days", type=float, default=7)
    rv = sub.add_parser("review")
    rv.add_argument("id")
    rv.add_argument("verdict", choices=("pass", *WHY, "unused", "fail"), metavar=REVIEW_FORM)
    rv.add_argument("--note", default="")
    sc = sub.add_parser("scores")
    sc.add_argument("--job", default="")
    sc.add_argument("--last", type=int, default=0)
    pk = sub.add_parser("pick")
    pk.add_argument("--job", required=True)
    ma = sub.add_parser("mask")
    ma.add_argument("--brief", required=True)
    ma.add_argument("--out", required=True)
    ma.add_argument("--terms", default="")
    ma.add_argument("--max-brief-kb", type=float, default=200)
    um = sub.add_parser("unmask")
    um.add_argument("--map", required=True)
    um.add_argument("--in", dest="in_file", required=True)
    um.add_argument("--out", required=True)
    li = sub.add_parser("list")
    li.add_argument("--last", type=int, default=20)
    lo = sub.add_parser("log")
    lo.add_argument("id")
    us = sub.add_parser("usage", help="jobs today and router state; exit 1 = UNUSED (sends nothing)")
    sub.add_parser("selftest")
    # The common options may also come after the command.
    for sp in (he, la, ak, cy, li, lo, us, ma, um, rv, sc, pk):
        sp.add_argument("--base-url", dest="base_url_late")
        sp.add_argument("--key-env", dest="key_env_late")
        sp.add_argument("--allow-host", dest="allow_host_late")
        sp.add_argument("--project", dest="project_late")
        sp.add_argument("--timeout", type=float, dest="timeout_late")
    a = p.parse_args(argv)
    for name in ("base_url", "key_env", "allow_host", "project", "timeout"):
        late = getattr(a, name + "_late", None)
        if late:
            setattr(a, name, late)
    if a.cmd == "selftest":
        return selftest()
    return {"health": cmd_health, "launch": cmd_launch_cli, "list": cmd_list, "log": cmd_log,
            "mask": cmd_mask, "unmask": cmd_unmask, "review": cmd_review, "scores": cmd_scores,
            "pick": cmd_pick, "ask": cmd_ask, "cycle": cmd_cycle, "usage": cmd_usage}[a.cmd](a)


def run(argv=None) -> int:
    """main() behind a catch-all: one scrubbed line, never a traceback."""
    try:
        return main(argv)
    except SystemExit:
        raise
    except Exception as e:  # last line of defence: the key must never reach a traceback
        print("error: " + scrub(f"{type(e).__name__}: {e}"))
        return 1


# ---------------------------------------------------------------- selftest (127.0.0.1 stubs only)
def _stub(behaviour: dict):
    """A loopback HTTP server; behaviour["kind"] picks the reply. Returns (server, port, counter)."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    counter = [0]

    class H(BaseHTTPRequestHandler):
        def _go(self):
            counter[0] += 1
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else b""
            behaviour.setdefault("bodies", []).append(body)
            behaviour.setdefault("headers", []).append(dict(self.headers.items()))
            kind = behaviour["kind"]
            if body and behaviour.get("down_model") == json.loads(body.decode("utf-8")).get("model"):
                self.send_response(500)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if kind == "slow":
                time.sleep(behaviour["sleep"])
                kind = "ok"
            if kind == "redirect":
                self.send_response(behaviour["code"])
                self.send_header("Location", behaviour["location"])
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if kind == "limited":
                raw = json.dumps({"error": {"message": "x" * 400, "retryAtMs": behaviour.get("retry_at_ms")}}).encode()
                self.send_response(429)
                if behaviour.get("retry_after"):
                    self.send_header("Retry-After", behaviour["retry_after"])
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if kind == "truncated":
                self.send_response(200)
                self.send_header("Content-Length", "1000")
                self.end_headers()
                self.wfile.write(b'{"choices": [')
                return
            bodies = {
                "ok": {"data": [{"id": "a"}], "model": "m", "usage": {"total_tokens": 3},
                       "choices": [{"message": {"content": "fine"}}]},
                "list_content": {"choices": [{"message": {"content": ["a", "b"]}}]},
                "no_choices": {"choices": []},
                "echo_key": {"choices": [{"message": {"content": "got " + self.headers.get("Authorization", "")}}]},
            }
            if kind == "echo_brief":
                sent = json.loads(body.decode("utf-8"))["messages"][0]["content"]
                bodies[kind] = {"choices": [{"message": {"content": sent}}]}
            if kind == "pieces":
                sent = json.loads(body.decode("utf-8"))["messages"][0]["content"]
                judging = sent.startswith("Judge a")
                if not judging and behaviour.get("meet"):
                    behaviour["meet"].wait()  # breaks unless all the executors are open together
                if judging and behaviour.get("judge_down"):
                    self.send_response(500)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                bodies[kind] = {"choices": [{"message": {"content": "APPROVED\nok" if sent.startswith("Judge a")
                                                         else "done " + sent.split()[-1]}}], "model": "m"}
            if kind == "fixed":
                bodies[kind] = {"choices": [{"message": {"content": behaviour["answer"]}}]}
            if kind == "seq":
                bodies[kind] = {"choices": [{"message": {"content": behaviour["answers"].pop(0)}}], "model": "m"}
            raw = b"not json at all" if kind == "bad_json" else json.dumps(bodies[kind]).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("X-Routed-Via", "prov/model%20one")
            self.end_headers()
            with contextlib.suppress(OSError):
                self.wfile.write(raw)

        do_GET = _go
        do_POST = _go

        def log_message(self, *a):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1], counter


def selftest_words() -> None:
    """(card 823) wrong, partly and unusable stay apart from unused, and the rule text names the words; no network."""
    buf = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)

        def gw(*args) -> int:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                try:
                    return run(list(args) + ["--project", tmp])
                except SystemExit as e:  # argparse turns a word it does not know away
                    return e.code

        # word -> (stored verdict, stored why, the why of the judge that approved the answer)
        words = {"pass": ("pass", None, None), "wrong": ("fail", "wrong", "wrong"),
                 "partly": ("fail", "partly", "wrong"), "unusable": ("fail", "unusable", "wrong"),
                 "unused": ("unused", None, None), "fail": ("fail", None, None)}
        for w in words:
            append_ledger(project, {"id": w, "status": "done", "job": "review", "model_asked": "m", "tokens": 1})
            append_ledger(project, {"kind": "judged", "id": "j-" + w, "of": w})
            code = gw("review", w, w)
            assert code == 0, f"(card 823) review {w} was refused"
        last = {r["id"]: r for r in read_ledger(project) if r.get("kind") == "review"}
        for w, (verdict, why, judge_why) in words.items():
            assert (last[w]["verdict"], last[w].get("why")) == (verdict, why), last[w]
            assert (last["j-" + w]["verdict"], last["j-" + w].get("why")) == (verdict, judge_why), last["j-" + w]
        s = score_table(read_ledger(project))[("review", "m")]
        counts = ("launches", "reviewed", "passed", "wrong", "partly", "unusable", "unused")
        assert [s.get(k, 0) for k in counts] == [6, 5, 1, 1, 1, 1, 1], s  # unused counts neither way
        assert gw("scores") == 0 and buf.getvalue().split()[-4:] == ["1", "1", "1", "1"], buf.getvalue()
        assert gw("review", "wrong", "unused") == 0  # the latest word wins, so it leaves the fails
        s = score_table(read_ledger(project))[("review", "m")]
        assert (s["reviewed"], s.get("wrong", 0), s["unused"]) == (4, 0, 2), s

    # the rule text asks for the words
    plugin = Path(__file__).resolve().parents[3]
    old = [f"{f.name}: {line.strip()}" for f in plugin.rglob("*.md")
           for line in f.read_text(encoding="utf-8").splitlines()
           if re.search(r"review (<id> )?pass\|fail", line)]
    assert not old, ("(card 823) the old command form is left", old)
    rules = " ".join((plugin / "skills" / "team-workflow" / "parts" / "gateway.md").read_text(encoding="utf-8").split())
    assert "a second opinion only" in rules and "last look from Claude" in rules, "(card 823) the rule is missing"


def selftest() -> int:
    """Assert-based. Network only to 127.0.0.1 stubs it starts and stops itself."""
    assert reset_wait('HTTP 429 ... Soonest reset ~78s. 615 models') == 80
    assert reset_wait('reset ~900s') == 120 and reset_wait('HTTP 429') is None
    dummy = "dummy-SELFTEST-key-7f3a91"
    env = "TEAM_GATEWAY_SELFTEST_KEY"
    os.environ[env] = dummy
    servers = []
    buf = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        (project / ".handoff").mkdir()
        words = project / ".handoff" / "private-words.txt"

        def refused(fn, *args) -> str:
            try:
                fn(*args)
            except Refused as e:
                return str(e)
            raise AssertionError(f"{fn.__name__} did not refuse")

        def gw(*args) -> int:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                return run(list(args) + ["--project", str(project), "--key-env", env])

        # usage (PS46): counts by local date, a row without kind, a bad time, the verdict, a down router; no real network
        t0 = time.mktime((2026, 12, 23, 14, 0, 0, 0, 0, -1))
        rows = [{"id": "a", "time": "2026-12-23 09:00:00"}, {"id": "b", "time": "2026-12-23 11:30:00", "kind": None},
                {"id": "c", "time": "2026-12-22 23:59:59", "status": "done"}, {"kind": "judged", "time": "2026-12-23 10:00:00"},
                {"kind": "review", "time": "2026-12-23 10:01:00"}, {"id": "d", "time": "garbage"}, {"id": "e"}]
        assert usage_counts(rows, t0) == (2, 1, 1, "2026-12-23 11:30:00"), usage_counts(rows, t0)
        assert usage_counts([], t0) == (0, 0, 0, None)
        assert usage_verdict(1, "up", 9) == (0, None) and usage_verdict(0, "down", 15)[0] == 0
        assert usage_verdict(0, "up", 9) == (0, "note: early") and usage_verdict(0, "up", 10)[0] == 1
        assert usage_verdict(0, "up", 10)[1].startswith("UNUSED: router up")
        # a refused launch sent nothing: no job, not even as `last`; a ledger of only that is a zero day (T1)
        refused_row = {"id": "r", "time": "2026-12-23 12:00:00", "status": "refused"}
        assert usage_counts(rows + [refused_row], t0) == (2, 1, 1, "2026-12-23 11:30:00")
        assert usage_counts([refused_row], t0) == (0, 0, 0, None), usage_counts([refused_row], t0)
        assert usage_verdict(0, "up", 10)[0] == 1 and usage_verdict(0, "up", 10)[1].startswith("UNUSED")
        # a router that answered with an error is not down (T2)
        assert usage_verdict(0, "error", 10)[0] == 1 and usage_verdict(0, "error", 9)[0] == 0
        assert usage_verdict(0, "error", 10)[1].startswith("UNUSED: router answered with an error")
        assert usage_verdict(1, "error", 10) == (0, None)
        ledger_path(project).write_text(json.dumps(rows[0]) + "\nnot json\n", encoding="utf-8")
        buf.seek(0), buf.truncate()
        assert gw("usage", "--base-url", "http://127.0.0.1:9") == 0 and "router=down upstream=none" in buf.getvalue()
        assert "usage today=" in buf.getvalue() and env not in buf.getvalue() and dummy not in buf.getvalue()
        ledger_path(project).unlink()
        # exit codes at 14:00 on a stub that answers 429: zero day = 1, a day with a job = 0; a dead port stays 0
        lim, lport, _ = _stub({"kind": "limited"})
        servers.append(lim)
        with unittest.mock.patch.object(time, "time", lambda: t0):
            buf.seek(0), buf.truncate()
            assert gw("usage", "--base-url", f"http://127.0.0.1:{lport}") == 1, buf.getvalue()
            assert "router=error rate-limit" in buf.getvalue() and "UNUSED: router answered with an error" in buf.getvalue()
            buf.seek(0), buf.truncate()
            assert gw("usage", "--base-url", "http://127.0.0.1:9") == 0 and "router=down" in buf.getvalue()
            assert "router down, use the Claude cycle" in buf.getvalue() and "UNUSED" not in buf.getvalue()
            ledger_path(project).write_text(json.dumps(rows[0]) + "\n", encoding="utf-8")
            assert gw("usage", "--base-url", f"http://127.0.0.1:{lport}") == 0
        ledger_path(project).unlink()

        # private-words file: missing, empty, comments only (U1), BOM (B3)
        assert "must exist" in refused(check_brief, project, "a clean brief")
        words.write_text("", encoding="utf-8")
        assert "lists no word" in refused(check_brief, project, "a clean brief")
        words.write_text("# only a comment\n\n   \n", encoding="utf-8")
        assert "lists no word" in refused(check_brief, project, "a clean brief")
        words.write_text("AcmeWidget\n# list\n", encoding="utf-8-sig")
        assert "line 1 of .handoff/private-words.txt" in refused(check_brief, project, "about acmewidget")
        msg = refused(check_brief, project, "Summarise the ACMEWIDGET docs")
        assert "acmewidget" not in msg.lower()
        # email, empty brief, size limit (N4)
        assert "email" in refused(check_brief, project, "write to someone@example.org")
        assert "empty" in refused(check_brief, project, "  \n ")
        assert "over 1 KB" in refused(check_brief, project, "x" * 2000, 1)
        check_brief(project, "Summarise this public README in five lines.")
        # secret shapes
        for shaped in ("-----BEGIN RSA PRIVATE KEY-----", "password = hunter22", "API_KEY: abc123",
                       "token=xyz", "secret: s3", "passwd=pw", "use sk-abcdefghijk1", "ghp_abcdefgh1234",
                       "gho_abcdefgh1234", "AKIAABCDEFGHIJKL", "x " + "a1B2" * 11):
            assert "shaped like a secret" in refused(check_brief, project, shaped), shaped
        check_brief(project, "Count the tokens in this passage and keep the secret of good copy short.")
        check_brief(project, "See https://example.com/docs/getting-started/install-guide for steps.")
        # host
        assert "not local" in refused(check_host, "http://example.com:8080", "")
        for ok in ("http://localhost:8080", "http://127.0.0.1:8080", "http://[::1]:8080"):
            check_host(ok, "")
        check_host("https://gw.example.net", "gw.example.net")
        # key (B2): unset, newline, inner space
        assert "unset or empty" in refused(get_key, "TEAM_GATEWAY_SELFTEST_UNSET")
        assert get_key(env) == dummy
        os.environ[env] = dummy + "\n"
        assert get_key(env) == dummy  # stripped, so the header is valid
        os.environ[env] = "dum my"
        assert "whitespace or control" in refused(get_key, env)
        os.environ[env] = "dum\x07my"
        assert "whitespace or control" in refused(get_key, env)
        os.environ[env] = dummy

        brief = project / "brief.txt"
        brief.write_text("Summarise this public README.", encoding="utf-8")
        target_behaviour = {"kind": "ok"}
        target, tport, tcount = _stub(target_behaviour)
        front_behaviour = {"kind": "ok"}
        front, fport, fcount = _stub(front_behaviour)
        servers += [target, front]
        base = f"http://127.0.0.1:{fport}"

        # B1: a redirect to another host name is never followed, for every 3xx
        for code in (301, 302, 303, 307, 308):
            front_behaviour.update(kind="redirect", code=code, location=f"http://localhost:{tport}/v1/models")
            assert gw("health", "--base-url", base) == 1
            assert gw("launch", "--base-url", base, "--brief", str(brief), "--out", str(project / f"r{code}.txt")) == 1
        assert tcount[0] == 0, "a redirect reached the second host"

        # P108: the launch row carries the reset a 429 names: Retry-After, else retryAtMs past the 300-character cut
        in_two_hours = int((time.time() + 7200) * 1000)
        for n, (after, at_ms, want) in enumerate((("3600", None, 3600), (None, in_two_hours, 7200), (None, None, None))):
            front_behaviour.update(kind="limited", retry_after=after, retry_at_ms=at_ms)
            assert gw("launch", "--base-url", base, "--brief", str(brief), "--out", str(project / f"l{n}.txt"),
                      "--model", "limited-model") == 1
            row = read_ledger(project)[-1]
            got = row.get("reset_at")
            assert row["error_class"] == "rate-limit", row
            assert got is None if want is None else abs(epoch(got) - time.time() - want) < 30, got
        # B4: refused before sending, then odd replies fail cleanly with a ledger line
        before = fcount[0]
        front_behaviour.update(kind="ok")
        bad = project / "latin1.txt"
        bad.write_bytes("caf\xe9".encode("latin-1"))
        assert gw("launch", "--base-url", base, "--brief", str(bad), "--out", str(project / "b1.txt")) == 2
        assert gw("launch", "--base-url", base, "--brief", str(brief), "--out", str(project / "nope" / "b2.txt")) == 2
        (project / "exists.txt").write_text("keep", encoding="utf-8")
        assert gw("launch", "--base-url", base, "--brief", str(brief), "--out", str(project / "exists.txt")) == 2
        assert fcount[0] == before, "a refused launch reached the stub"
        for i, kind in enumerate(("list_content", "truncated", "bad_json", "no_choices")):
            front_behaviour.update(kind=kind)
            assert gw("launch", "--base-url", base, "--brief", str(brief), "--out", str(project / f"odd{i}.txt")) == 1
            assert read_ledger(project)[-1]["error_class"] == "worker", kind
        # N5: the key echoed into the answer is scrubbed before --out is written
        front_behaviour.update(kind="echo_key")
        assert gw("launch", "--base-url", base, "--brief", str(brief), "--out", str(project / "echo.txt")) == 0
        assert "<key>" in (project / "echo.txt").read_text(encoding="utf-8")
        # masking: values never leave, come back byte-exact, overlaps merge, line breaks, repeats
        words.write_text("AcmeWidget\nAcme\nProject Nimbus\nHostCo\n", encoding="utf-8")
        terms = project / "terms.txt"
        terms.write_text("Jane Roe\nAcmeWidget Pro\n", encoding="utf-8")
        values = ["AcmeWidget Pro", "acmewidget", "Acme", "project\nNIMBUS", "preHostCoTech", "jane@example.org",
                  "password = hunter22", "Jane  Roe", "ghp_abcdefgh1234"]
        secret_brief = ("Plan for AcmeWidget Pro, made by acmewidget and Acme; see project\nNIMBUS and "
                        "preHostCoTech. Mail jane@example.org, password = hunter22, owner Jane  Roe, "
                        "token ghp_abcdefgh1234. Again: Acme and jane@example.org.\n")
        sb = project / "secret_brief.txt"
        sb.write_text(secret_brief, encoding="utf-8")
        masked, mapping, types, counts, tag = mask(project, secret_brief, read_terms(str(terms)))
        low = masked.lower()
        for v in values:
            assert v.lower() not in low, v
        assert "acme" not in low and "hostco" not in low and "nimbus" not in low
        assert list(mapping.values()).count("Acme") == 1  # the same value twice -> one placeholder
        assert list(mapping.values()).count("jane@example.org") == 1
        assert all(PH_ANY.fullmatch(PH_OPEN + n + PH_CLOSE) for n in mapping)  # opaque: tag-number only
        assert "private" not in low and "email" not in low and "secret_" not in low  # B2: no type words sent
        assert unmask(masked, mapping, tag) == (secret_brief, [])  # byte-exact round trip
        front_behaviour.update(kind="echo_brief", bodies=[])
        assert gw("launch", "--base-url", base, "--brief", str(sb), "--out", str(project / "m1.txt"),
                  "--terms", str(terms)) == 0
        assert (project / "m1.txt").read_text(encoding="utf-8") == secret_brief
        sent = b"".join(front_behaviour["bodies"]).decode("utf-8")
        sent_text = json.loads(sent)["messages"][0]["content"]
        for v in list(mapping.values()) + ["AcmeWidget", "Acme", "HostCo", "Nimbus", "hunter22", "jane@"]:
            assert v.lower() not in sent.lower() and v.lower() not in sent_text.lower(), v
        # a brief that is all private data sends only placeholders
        allp = project / "all_private.txt"
        allp.write_text("AcmeWidget HostCo jane@example.org", encoding="utf-8")
        front_behaviour.update(kind="echo_brief", bodies=[])
        assert gw("launch", "--base-url", base, "--brief", str(allp), "--out", str(project / "m2.txt")) == 0
        only = json.loads(front_behaviour["bodies"][0].decode("utf-8"))["messages"][0]["content"]
        assert PH_ANY.sub("", only).strip() == "", only
        # N6: a bare look-alike (brackets dropped) is left as it is and reported, never guessed
        name = next(iter(mapping))
        assert unmask(f"see {name} now", mapping, tag) == (f"see {name} now", [name])
        assert unmask("const TERM_1 = 5", mapping, tag) == ("const TERM_1 = 5", [])
        # an unknown placeholder or a lone bracket in the answer is reported, not crashed
        front_behaviour.update(kind="fixed", answer="Result for \u27e6ffff-99\u27e7 and \u27e6 half")
        assert gw("launch", "--base-url", base, "--brief", str(sb), "--out", str(project / "m3.txt")) == 0
        assert len(read_ledger(project)[-1]["unrestored"]) == 2, read_ledger(project)[-1]["unrestored"]
        # B2: list words that look like type names mask and send normally
        words.write_text("private\nemail\nterm\nmail\n", encoding="utf-8")
        tw = project / "typewords.txt"
        tw.write_text("Our private beta: email the term sheet by mail.", encoding="utf-8")
        front_behaviour.update(kind="echo_brief", bodies=[])
        assert gw("launch", "--base-url", base, "--brief", str(tw), "--out", str(project / "m6.txt")) == 0
        assert (project / "m6.txt").read_text(encoding="utf-8") == tw.read_text(encoding="utf-8")
        body = json.loads(front_behaviour["bodies"][0].decode("utf-8"))["messages"][0]["content"].lower()
        assert not any(w in body for w in ("private", "email", "term", "mail")), body
        assert read_ledger(project)[-1]["unrestored"] == []
        words.write_text("AcmeWidget\nAcme\nProject Nimbus\nHostCo\n", encoding="utf-8")
        # B3: Unicode emails are masked whole
        for addr in ("j\u00e9r\u00f4me@example.org", "jane@b\u00fccher.de", "\u00e5sa.str\u00f6m@f\u00f6retag.se"):
            m_text, m_map, *_ = mask(project, f"Contact {addr} please.")
            assert addr in m_map.values() and addr.split("@")[0][:3] not in m_text, (addr, m_text)
        # N4: more secret shapes are masked (and refused if they were ever sent unmasked)
        for shaped in ("SECRET_KEY=abc123", "apikey=zz99", "api-key: zz99", "my_token: t0k3n",
                       "Authorization: Bearer abc123def456", "postgres://admin:hunter2@db.local/app",
                       "xoxb-12345678-abcdef", "xoxp-12345678-abcdef", "AIza" + "B" * 30,
                       "github_pat_ABCDEFGH1234"):
            m_text, m_map, *_ = mask(project, "Config: " + shaped + " end")
            assert not any(part in m_text for part in (shaped,)), shaped
            assert "shaped like a secret" in refused(check_text, project, shaped, "x"), shaped
        # B1: the --model value is checked, never masked; a hit refuses with 0 requests
        before = fcount[0]
        for model in ("AcmeWidget-model", "jane@example.org", "sk-abcdefghijk1"):
            assert gw("launch", "--base-url", base, "--brief", str(brief), "--out", str(project / "mm.txt"),
                      "--model", model) == 2, model
            assert read_ledger(project)[-1]["model_asked"] is None
        assert fcount[0] == before
        # guards after masking: a placeholder bracket or an oversize masked brief refuses, 0 requests
        br = project / "bracket.txt"
        br.write_text("a \u27e6 b", encoding="utf-8")
        assert gw("launch", "--base-url", base, "--brief", str(br), "--out", str(project / "m4.txt")) == 2
        assert gw("launch", "--base-url", base, "--brief", str(sb), "--out", str(project / "m5.txt"),
                  "--max-brief-kb", "0.05") == 2
        assert fcount[0] == before
        # mask / unmask commands send nothing and round-trip
        assert gw("mask", "--brief", str(sb), "--out", str(project / "masked.txt")) == 0
        map_id = sorted(maps_dir(project).glob("mask-*.json"))[-1]
        assert gw("unmask", "--map", str(map_id), "--in", str(project / "masked.txt"),
                  "--out", str(project / "unmasked.txt")) == 0
        assert (project / "unmasked.txt").read_text(encoding="utf-8") == secret_brief
        assert fcount[0] == before
        # retention: a map unused for 8 days is deleted at the next launch, one used 1 day ago is kept,
        # and unmask refreshes a map's last-used time
        old_map, new_map = maps_dir(project) / "old.json", maps_dir(project) / "new.json"
        for f, days in ((old_map, 8), (new_map, 1)):
            f.write_text("{}", encoding="utf-8")
            os.utime(f, (time.time() - days * 86400,) * 2)
        os.utime(map_id, (time.time() - 30 * 86400,) * 2)
        assert gw("unmask", "--map", str(map_id), "--in", str(project / "masked.txt"),
                  "--out", str(project / "unmasked2.txt")) == 0
        front_behaviour.update(kind="ok")
        assert gw("launch", "--base-url", base, "--brief", str(brief), "--out", str(project / "m7.txt")) == 0
        assert not old_map.exists() and new_map.exists() and map_id.exists()
        assert read_ledger(project)[-1]["maps_deleted"] == 1
        os.utime(new_map, (time.time() - 3 * 86400,) * 2)
        assert gw("launch", "--base-url", base, "--brief", str(brief), "--out", str(project / "m8.txt"),
                  "--keep-maps-days", "2") == 0
        assert not new_map.exists()
        assert "acme" not in buf.getvalue().lower(), "a private value reached the printed output"
        words.write_text("AcmeWidget\n# list\n", encoding="utf-8")

        # N6: --timeout after every command
        front_behaviour.update(kind="ok")
        assert gw("health", "--base-url", base, "--timeout", "5") == 0
        assert gw("list", "--timeout", "5") == 0

        # B2: the catch-all prints one scrubbed line, never a traceback
        global request
        real_request = request

        def boom(*args, **kwargs):
            raise ValueError("Invalid header value b'Bearer " + dummy + "'")
        request = boom
        try:
            assert gw("health", "--base-url", base) == 1
        finally:
            request = real_request

        # B5: corrupt ledger lines are skipped by list and log
        with ledger_path(project).open("ab") as f:
            f.write(b'123\n[1, 2]\n"text"\nnull\n\xff\xfe broken\n{"id": "t-ok", "status": "done"}\n')
        assert gw("list") == 0
        assert gw("log", "t-ok") == 0
        assert gw("log", "no-such-id") == 1

        # review: appends, never edits, refuses an unknown or unanswered id and a long note
        ok_id = next(r["id"] for r in read_ledger(project) if r.get("status") == "done")
        bad_id = next(r["id"] for r in read_ledger(project) if r.get("status") == "refused")
        before_rows = ledger_path(project).read_bytes()
        assert gw("review", ok_id, "pass", "--note", "fine") == 0
        assert ledger_path(project).read_bytes().startswith(before_rows)
        last = read_ledger(project)[-1]
        assert (last["kind"], last["id"], last["verdict"], last["note"]) == ("review", ok_id, "pass", "fine")
        n = len(read_ledger(project))
        assert gw("review", "no-such-id", "pass") == 2
        assert gw("review", bad_id, "fail") == 2
        assert gw("review", ok_id, "fail", "--note", "x" * 201) == 2
        assert len(read_ledger(project)) == n
        assert gw("list") == 0 and gw("log", ok_id) == 0  # review rows don't break list / log
        front_behaviour.update(kind="ok")
        assert gw("launch", "--base-url", base, "--brief", str(brief), "--out", str(project / "j1.txt"),
                  "--job", " Code-Draft ") == 0
        assert read_ledger(project)[-1]["job"] == "code-draft"
        assert gw("scores") == 0 and gw("scores", "--job", "code-draft") == 0 and gw("pick", "--job", "x") == 0
        # P77: the router cache is asked for on chat requests, the answering provider is kept
        assert {k.lower(): v for k, v in front_behaviour["headers"][-1].items()}.get("x-freellm-cache") == "on"
        assert read_ledger(project)[-1]["routed_via"] == "prov/model one"
        # P77: a timeout is class "timeout", and ask retries it once on the same model with a longer limit
        front_behaviour.update(kind="slow", sleep=1.0)
        assert gw("launch", "--base-url", base, "--brief", str(brief), "--out", str(project / "slow1.txt"),
                  "--timeout", "0.3") == 1
        assert read_ledger(project)[-1]["error_class"] == "timeout"
        time.sleep(1.0)
        n0 = len(read_ledger(project))
        assert gw("ask", "--base-url", base, "--job", "slowjob", "--text", "Summarise this public README.",
                  "--timeout", "0.3") == 0
        new = read_ledger(project)[n0:]
        assert [r.get("error_class") or r.get("status") for r in new] == ["timeout", "done"], new
        assert new[0]["model_asked"] == new[1]["model_asked"] == "auto"
        assert "one more try on auto with 300 s" in buf.getvalue()
        front_behaviour.update(kind="ok")
        time.sleep(1.0)

        # scores and pick on hand-made ledgers (no network)
        def L(i, job, model, tokens=1, status="done"):
            return {"id": f"t{i}", "status": status, "job": job, "model_answered": model, "tokens": tokens}

        def R(i, v="pass"):
            return {"kind": "review", "id": f"t{i}", "verdict": v}
        rows = [L(1, "copy", "a", 100), L(2, "copy", "a", 300), L(3, "copy", "a", 200), L(4, "copy", "a", 50),
                R(1), R(2), R(3, "fail"), R(3), R(4, "fail"),
                L(5, "copy", "b", 10), L(6, "copy", "b", 20), L(7, "copy", "b", 30), L(8, None, "c", 5),
                R(5), R(6, "fail"), R(7), L(9, "copy", "a", 9, "failed"), L(10, "copy", "a", 9, "refused"),
                L(11, "copy", "a", 9, "failed")]
        t = score_table(rows)
        assert t[("copy", "a")] == {"launches": 4, "reviewed": 4, "passed": 3, "tokens": [100, 300, 200]}
        assert median(t[("copy", "a")]["tokens"]) == 200 and median([1, 2, 3, 4]) == 2.5
        assert t[("copy", "b")]["reviewed"] == 3 and t[("general", "c")]["launches"] == 1
        # --last 2: only a's last two reviewed launches (t3 pass, t4 fail); launches stay all-time
        assert score_table(rows, 2)[("copy", "a")] == {"launches": 4, "reviewed": 2, "passed": 1, "tokens": [200]}
        assert score_table(rows, 10) == t and gw("scores", "--last", "10") == 0
        # best: 10 copy launch rows (10 % 5 == 0, no exploration); a 75% beats b 67%; job case/space ignored
        assert pick_model(rows, " COPY ") == "a"
        assert pick_model(rows, "never-seen") == "a"  # P119: no data for the job -> the good record elsewhere
        assert pick_model([], "plan") == "auto"
        # exploration: 14 copy launch rows (14 % 5 == 4) -> c, the one model with < 3 reviews for copy
        more = rows + [L(20 + i, "copy", "a", 1, "failed") for i in range(4)]
        assert pick_model(more, "copy") == "c"
        # tie at 3/3 passes each -> the lower median tokens of passed answers wins (6 launches)
        tie = [L(i, "plan", m, tok) for i, (m, tok) in enumerate(
            [("x", 100), ("x", 100), ("x", 100), ("y", 50), ("y", 60), ("y", 70)])] + [R(i) for i in range(6)]
        assert pick_model(tie, "plan") == "y"
        # exploration counts the job's own launches: 9 launches in all, only 6 for plan -> no exploring
        assert pick_model(tie + [L(30 + i, "q", "x") for i in range(3)], "plan") == "y"
        nine = tie + [L(40 + i, "plan", "x", 1, "failed") for i in range(3)]  # 9 plan launches
        # exploring with every seen model already at 3 reviews -> the pick (P119)
        assert pick_model(nine, "plan") == "y"
        # P119: one pass is no good record; a model poor on the job is never taken from its record elsewhere
        once = [L(90, "plan", "u"), R(90)]
        assert good_models(once, "plan") == [] and pick_model(once, "plan") == "auto"
        marks = (("plan", "p", "pass"), ("plan", "p", "pass"), ("copy", "q", "pass"), ("copy", "q", "pass"),
                 ("plan", "w", "fail"), ("plan", "w", "fail"), ("copy", "w", "pass"), ("copy", "w", "pass"),
                 ("copy", "w", "pass"))
        mixed = [row for i, (j, m, v) in enumerate(marks) for row in (L(100 + i, j, m), R(100 + i, v))]
        assert good_models(mixed, "plan") == ["p", "q"] and good_models(mixed, "copy")[:2] == ["w", "q"]
        bad = [row for i, v in enumerate(("pass",) * 3 + ("fail",) * 2)
               for row in (L(200 + i, "j", "g" if i < 3 else "w"), R(200 + i, v))]
        bad += [L(210 + i, "j", "g", 1, "failed") for i in range(4)]  # 9 launches: a trying turn
        assert pick_model(bad, "j") == "g"
        # exploring with an under-reviewed model seen under another job -> that model
        assert pick_model(nine + [L(50, "q", "z")], "plan") == "z"
        # P86: doer + judge 1 (FIXES, then APPROVED), judge 2 approves as is -> done
        front_behaviour.update(kind="seq", answers=["draft one", "FIXES\n1. add the word blue", "draft two blue",
                                                    "**APPROVED** all met", "APPROVED\nok"])
        mark = len(front_behaviour["bodies"])
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write a short public line.") == 0
        sent = [json.loads(b.decode("utf-8"))["messages"][0]["content"] for b in front_behaviour["bodies"][mark:]]
        assert len(sent) == 5 and "add the word blue" in sent[2] and "draft one" in sent[2], sent
        assert "Answer to judge:\ndraft two blue" in sent[3] and "Answer to judge:\ndraft two blue" in sent[4]
        got = buf.getvalue()
        assert "cycle 1: judge 1 asked for 1 fix(es)" in got and "approved after 2 cycle(s)" in got
        assert any(r.get("kind") == "review" and "add the word blue" in r.get("note", "") for r in read_ledger(project))
        # P86: judge 2 sends it back (verdict last); judge 1's recheck gives no verdict, so it is swapped for the next
        # model with no fail for the doer (audit-P86 T2); the new judge 1 rejects -> judge 3 decides
        front_behaviour.update(kind="seq", answers=["d1", "APPROVED\nok", "We think.\nFIXES\n1. wrong", "d2", "APPROVED\nok",
                                                    "musing only", "musing again", "FIXES\n1. still wrong",
                                                    "APPROVED\nok"])
        mark = len(front_behaviour["bodies"])
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write a line.", "--checker-model",
                  "j1,j2,j3") == 0
        got = buf.getvalue()
        sent = [json.loads(b.decode("utf-8"))["messages"][0]["content"] for b in front_behaviour["bodies"][mark:]]
        # P99: the no-verdict judge is asked once more, with the reminder, before it is swapped
        assert "cycle 2: judge 1 gave no verdict; asking it once more" in got
        nudge = "Your last reply had no verdict"
        assert nudge in sent[6] and nudge not in sent[5] and nudge not in sent[7], sent[5:8]
        assert "only judge the answer" in sent[1]
        assert "cycle 2: judge 1 gave no verdict; judge 1 is now auto:smart" in got
        assert "cycle 2: judges 1 and 2 disagree; judge 3 decides" in got and "cycle 2: judge 3 approved" in got
        assert any(r.get("kind") == "review" and "no APPROVED or FIXES" in r.get("note", "") for r in read_ledger(project))
        assert not any(r.get("kind") == "review" and "no verdict" in r.get("note", "") for r in read_ledger(project))
        # P145: a judge's verdict with nothing but verdict words is no verdict: it is asked once more
        for bare in ("APPROVED", "**FIXES**", "FIXES NEEDED", "APPROVED\nVerdict: APPROVED"):
            front_behaviour.update(kind="seq", answers=["d", bare, "APPROVED: meets it", "APPROVED\nok"])
            mark, at = len(front_behaviour["bodies"]), len(buf.getvalue())
            assert gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write a line.") == 0, bare
            assert "judge 1 gave no verdict; asking it once more" in buf.getvalue()[at:], bare
            assert len(front_behaviour["bodies"]) - mark == 4, bare
        # P145: a reason before the verdict counts, for an approval and for fixes
        front_behaviour.update(kind="seq", answers=["d", "It meets every point.\nAPPROVED", "Fine.\nAPPROVED"])
        mark = len(front_behaviour["bodies"])
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write a line.") == 0
        assert len(front_behaviour["bodies"]) - mark == 3
        front_behaviour.update(kind="seq", answers=["d", "Say it in blue.\nFIXES", "d2", "APPROVED\nok",
                                                    "APPROVED\nok"])
        mark = len(front_behaviour["bodies"])
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write a line.") == 0
        assert "Say it in blue." in json.loads(front_behaviour["bodies"][mark + 2])["messages"][0]["content"]
        for s in ("PASS", " pass\n", "**Verdict: FAIL**", "APPROVED.", "FIXES", "PASSED", "Final verdict: PASS",
                  "Result: PASS", "APPROVE", "REJECTED", "LGTM", "FIXES REQUIRED"):
            assert bare_verdict(s), s
        for s in ("PASS: marks are scoped", "FAIL\n1. wrong", "It is fine.\nPASS", "passing", "ok", "", "Results"):
            assert not bare_verdict(s), s
        # P145: `ask` and `launch` ask the same model again, with the reminder, and hand back the reasoned answer
        def asked(mark):
            return [(b["model"], "with no reason" in b["messages"][0]["content"])
                    for b in map(json.loads, front_behaviour["bodies"][mark:])]
        one = ("ask", "--base-url", base, "--job", "bare", "--text", "Review this public line.", "--model", "mb")
        front_behaviour.update(kind="seq", answers=["PASS", "PASS: the line is clear"])
        mark, at = len(front_behaviour["bodies"]), len(buf.getvalue())
        assert gw(*one) == 0 and "the line is clear" in buf.getvalue()[at:]
        assert asked(mark) == [("mb", False), ("mb", True)], asked(mark)
        assert any(r.get("note") == "a verdict with no reason" for r in read_ledger(project))
        (project / "bare.md").write_text("Review this public line.", encoding="utf-8")
        front_behaviour.update(kind="seq", answers=["LGTM", "LGTM: the line is clear"])
        mark = len(front_behaviour["bodies"])
        assert gw("launch", "--base-url", base, "--job", "bare", "--model", "mb", "--brief", str(project / "bare.md"),
                  "--out", str(project / "bare.out.txt")) == 0
        assert asked(mark) == [("mb", False), ("mb", True)], asked(mark)
        assert "the line is clear" in (project / "bare.out.txt").read_text(encoding="utf-8")
        # P145: never a reason -> no answer is handed back; the next model is asked without the reminder first
        front_behaviour.update(kind="seq", answers=["FAIL"] * 6)
        mark, at = len(front_behaviour["bodies"]), len(buf.getvalue())
        assert gw(*one) == 1 and "--- answer" not in buf.getvalue()[at:] and "failed twice" in buf.getvalue()[at:]
        assert [n for _, n in asked(mark)] == [False, True] * (len(asked(mark)) // 2), asked(mark)
        assert f"failed twice ({len(asked(mark))} tries:" in buf.getvalue()[at:]  # QA B5: every try is counted (P145)
        # P88: a keep-alive line while a launch is open
        front_behaviour.update(kind="slow", sleep=0.3)
        gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write a line.", "--max-cycles", "1",
           "--keepalive", "0.05", "--checker-model", "auto:smart,auto:fast,auto")
        assert re.search(r"keep-alive: cyc-do1 working \(\d+ s\)", buf.getvalue()), buf.getvalue()[-500:]
        front_behaviour.update(kind="seq", answers=["d", "musing", "musing"])  # only auto routes, all in use -> stop
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write a line.", "--checker-model",
                  "auto:smart,auto:fast,auto") == 1 and "no judge is left; stopping" in buf.getvalue()
        front_behaviour.update(kind="seq", answers=["only draft", "FIXES\n1. wrong"])
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write a line.", "--max-cycles", "1") == 3
        assert "not approved after 1 cycle(s)" in buf.getvalue()
        # P131: the default cap is 3 doer rounds, and the stop line says how to raise it
        front_behaviour.update(kind="seq", answers=["d1", "FIXES\n1. a", "d2", "FIXES\n1. b", "d3", "FIXES\n1. c"])
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write a line.") == 3
        assert "not approved after 3 cycle(s)" in buf.getvalue() and "--max-cycles 6" in buf.getvalue()
        front_behaviour.update(kind="seq", answers=["d", "APPROVED\nok", "APPROVED\nok"])  # -1 = no cap
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write a line.", "--max-cycles", "-1") == 0
        # P99: the reminder alone can settle it; the final check then scores both judges that approved the answer
        front_behaviour.update(kind="seq", answers=["d", "musing", "APPROVED\nok", "APPROVED\nok"])
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write a line.") == 0
        assert "judge 1 is now" not in buf.getvalue().rsplit("judges:", 1)[1]
        said = [r for r in read_ledger(project) if r.get("kind") == "judged"][-2:]
        assert len(said) == 2 and said[0]["of"] == said[1]["of"] and said[0]["id"] != said[1]["id"], said
        assert gw("review", said[0]["of"], "fail", "--note", "wrong") == 0 and "2 judge(s) scored" in buf.getvalue()
        last = {r["id"]: r for r in read_ledger(project) if r.get("kind") == "review"}
        assert all(last[r["id"]]["verdict"] == "fail" and "final check failed" in last[r["id"]]["note"] for r in said)
        assert gw("list", "--last", "500") == 0 and " None None " not in buf.getvalue()  # no `judged` row listed
        assert gw("cycle", "--base-url", base, "--job", "cyc") == 2
        # P96: pieces run at once, each answer stays with its piece, and they are joined in brief order
        for n in ("ALPHA", "BETA", "GAMMA"):
            (project / f"{n}.md").write_text(f"Write about {n}", encoding="utf-8")
        front_behaviour.update(kind="pieces", meet=threading.Barrier(3, timeout=5))
        briefs = [str(project / f"{n}.md") for n in ("ALPHA", "BETA", "GAMMA")]
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--brief", *briefs, "--name", "fan") == 0
        front_behaviour.pop("meet")
        joined = max((project / ".handoff" / "gateway").glob("fan-combined-*")).read_text(encoding="utf-8")
        assert joined == "done ALPHA\n\ndone BETA\n\ndone GAMMA\n", joined
        assert "[2] cycle 1: judge 1 approved" in buf.getvalue() and "3 of 3 pieces approved" in buf.getvalue()
        (project / "BAD.md").write_text("  ", encoding="utf-8")
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--brief", briefs[0], str(project / "BAD.md"),
                  "--name", "half") == 1
        joined = max((project / ".handoff" / "gateway").glob("half-combined-*")).read_text(encoding="utf-8")
        assert joined == "done ALPHA\n\n[PIECE 2 NOT APPROVED: BAD.md]\n", joined
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--brief", briefs[0], "no-such-file") == 2
        # P106: a judge that cannot be reached gives way to the next judge at once and is never retried on plain
        # auto; with no judge left the piece ends, never a crash
        def asked(n0, job):
            return [r.get("model_asked") for r in read_ledger(project)[n0:] if r.get("job") == job]

        front_behaviour.update(judge_down=True)
        n0 = len(read_ledger(project))
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write about EPSILON", "--checker-model",
                  "jx,jy,jz") == 1
        assert "judge 1 failed and no judge is left; stopping" in buf.getvalue() and "TypeError" not in buf.getvalue()
        assert asked(n0, "check") == ["jx", "auto:smart", "auto:fast", "auto"], asked(n0, "check")
        front_behaviour.pop("judge_down")
        front_behaviour.update(down_model="jx")  # only jx is down: the next judge takes over, the cycle ends approved
        n0 = len(read_ledger(project))
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write about ZETA", "--checker-model",
                  "jx,jy,jz") == 0
        assert "cycle 1: judge 1 failed; judge 1 is now auto:smart" in buf.getvalue()
        assert asked(n0, "check") == ["jx", "auto:smart", "jy"], asked(n0, "check")
        front_behaviour.update(down_model="dx")  # the doer keeps its retry on auto
        n0 = len(read_ledger(project))
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write about ETA", "--model", "dx",
                  "--checker-model", "jy,jz") == 0
        assert asked(n0, "cyc") == ["dx", "auto"], asked(n0, "cyc")
        front_behaviour.pop("down_model")
        # P119: an auto route asks a model with a good record, then the next one, then the router
        kept = ledger_path(project).read_bytes()  # later judge tests must not see these rows
        for i, (m, v) in enumerate((("g1", "pass"),) * 3 + (("g2", "pass"),) * 2 + (("g2", "fail"),)):
            append_ledger(project, {"id": f"g{i}", "status": "done", "job": "p119", "model_answered": m, "tokens": 1})
            append_ledger(project, {"kind": "review", "id": f"g{i}", "verdict": v})
        before = dict(front_behaviour)
        front_behaviour.update(kind="ok")
        line = ("--base-url", base, "--job", "p119", "--text", "Write a line.")
        public = project / "p119.md"
        public.write_text("Write a line.", encoding="utf-8")

        def launch(out: str):
            return gw("launch", "--base-url", base, "--job", "p119", "--brief", str(public),
                      "--out", str(project / out))

        for call, down, want in ((lambda: gw("ask", *line, "--model", "auto:smart"), None, ["g1"]),
                                 (lambda: launch("p1.txt"), None, ["g1"]),
                                 (lambda: gw("ask", *line, "--model", "auto:fast"), "g1", ["g1", "g2"]),
                                 (lambda: launch("p2.txt"), "g1", ["g1", "g2"])):
            front_behaviour.update(down_model=down)
            n0 = len(read_ledger(project))
            assert call() == 0 and asked(n0, "p119") == want, (want, asked(n0, "p119"), buf.getvalue()[-300:])
        front_behaviour.clear()
        front_behaviour.update(before, kind="ok")
        for args in (("ask", "--base-url", base, "--job", "p119", "--text", "  "),
                     ("launch", "--base-url", base, "--job", "p119", "--brief", str(project / "BAD.md"),
                      "--out", str(project / "p3.txt"))):
            n0 = len(read_ledger(project))
            assert gw(*args) == 2 and len(read_ledger(project)) == n0 + 1, args  # a refused brief is tried once
        ledger_path(project).write_bytes(b"")  # no record at all: the asked route is the one sent
        assert gw("ask", *line, "--model", "auto:smart") == 0 and asked(0, "p119") == ["auto:smart"]
        front_behaviour.clear()
        front_behaviour.update(before)
        ledger_path(project).write_bytes(kept)
        # P106 audit T2: a judge whose model name the guard refuses gives way too; it does not end the cycle
        n0 = len(read_ledger(project))
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write about THETA", "--checker-model",
                  "sk-abcdefghijk1,jy,jz") == 0, buf.getvalue()[-300:]
        assert asked(n0, "check") == [None, "auto:smart", "jy"], asked(n0, "check")
        # P96: another launch appending to the shared ledger never swaps its answer in
        real = globals()["cmd_ask"]

        def noisy(ns):
            rc = real(ns)
            append_ledger(project, {"id": "other", "status": "done", "out": str(project / "BAD.md")})
            return rc

        globals()["cmd_ask"] = noisy
        try:
            front_behaviour.update(kind="pieces")
            assert gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write about DELTA") == 0
            assert "(doer other)" not in buf.getvalue(), "took another launch's answer"
        finally:
            globals()["cmd_ask"] = real
        # P98: a repeated --brief adds a piece, it never replaces the one before
        front_behaviour.update(kind="pieces")
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--brief", briefs[0], "--brief", briefs[1],
                  "--name", "twice") == 0
        joined = max((project / ".handoff" / "gateway").glob("twice-combined-*")).read_text(encoding="utf-8")
        assert joined == "done ALPHA\n\ndone BETA\n", joined
        # P98: --terms is masked in every executor and judge call of a cycle
        (project / "terms.txt").write_text("Zebulon\n", encoding="utf-8")
        front_behaviour.update(kind="pieces")
        mark = len(front_behaviour["bodies"])
        assert gw("cycle", "--base-url", base, "--job", "cyc", "--text", "Write about Zebulon", "--terms",
                  str(project / "terms.txt")) == 0
        sent = [b.decode("utf-8") for b in front_behaviour["bodies"][mark:]]
        assert len(sent) == 3 and not any("Zebulon" in b for b in sent), "a listed term was sent"
        # P78 audit T1: pick_checker skips the doer's model; best-scoring other model, else auto:smart
        lr = [{"id": "1", "status": "done", "model_asked": "d"}, {"kind": "review", "id": "1", "verdict": "pass"},
              {"id": "2", "status": "done", "model_asked": "m2"}, {"kind": "review", "id": "2", "verdict": "fail"},
              {"kind": "review", "id": "2", "verdict": "pass"},
              {"id": "3", "status": "done", "model_asked": "auto:smart"}, {"kind": "review", "id": "3", "verdict": "pass"}]
        assert pick_checker(lr, "d") == "m2" and pick_checker(lr, "m2") == "d" and pick_checker([], "d") == "auto:smart"
        assert pick_checker(lr[:2], "d") == "auto:smart" and pick_checker(lr, "vendor/m2") == "d"
        # P82: failed launches count as failed reviews, so a flaky model loses to a steady one
        flaky = [{"id": f"f{i}", "status": "done", "model_asked": "m3"} for i in (1, 2)] + \
            [{"kind": "review", "id": f"f{i}", "verdict": "pass"} for i in (1, 2)] + \
            [{"id": f"x{i}", "status": "failed", "model_asked": "m3"} for i in (1, 2, 3)]
        assert pick_checker(lr + flaky, "m2") == "d" and pick_checker(lr + flaky[:4], "m2") == "m3"
        assert pick_checker(flaky[4:], "d") == "auto:smart"  # only failed launches: never picked
        # P83: three distinct judges, given ones first, padded with auto routes
        assert pick_judges(lr, "m2") == ["auto:smart", "auto:fast", "auto"] == pick_judges([], "d")
        assert pick_judges(lr, "d", ["x", "x"]) == ["x", "auto:smart", "auto:fast"]
        # P85: a judge needs 3+ reviewed answers; m3's failed launches don't count toward them
        seasoned = [{"id": f"s{i}", "status": "done", "model_asked": "m4"} for i in (1, 2, 3)] + \
            [{"kind": "review", "id": f"s{i}", "verdict": v} for i, v in ((1, "pass"), (2, "pass"), (3, "fail"))]
        assert pick_judges(lr + flaky + seasoned, "m2") == ["m4", "auto:smart", "auto:fast"]
        # P99: the judging record ranks first and counts under the model that answered; a poor judge is left out of
        # the general ranking too; the doer's model and a model the router turns away never judge
        def C(i, asked, answered=None, status="done"):
            return {"id": f"c{i}", "status": status, "job": "check", "model_asked": asked, "model_answered": answered}

        def V(i, v):
            return {"kind": "review", "id": f"c{i}", "verdict": v}

        jr = [C(i, "auto:smart", "good") for i in (1, 2, 3)] + [V(1, "pass"), V(2, "pass"), V(3, "fail")]
        jr += [C(i, "m4", "m4") for i in (4, 5)] + [V(4, "fail"), V(5, "fail")] + [C(6, "m4", status="failed")]
        jr += [C(7, "auto", "two"), C(8, "auto", "two"), V(7, "pass"), V(8, "pass")]  # 2 verdicts: not proven yet
        assert judge_pool(lr + seasoned + jr, "m2") == ["good"], judge_pool(lr + seasoned + jr, "m2")
        assert pick_judges(lr + seasoned + jr, "m2") == ["good", "auto:smart", "auto:fast"]
        assert judge_pool(seasoned + jr, "vendor/good") == [] and judge_pool(seasoned, "x") == ["m4"]
        gone = [{"id": "g1", "status": "failed", "model_asked": "good", "error_class": "model", "job": "check"}]
        assert judge_pool(jr + gone, "x") == [] and down_models(jr + gone) == {"good"}
        # P106: a failed judge call counts for JUDGE_FAIL_HOURS only, so one outage does not remove a good judge for
        # good; a row with no time always counts
        t0 = time.mktime(time.strptime("2026-01-02 10:00:00", "%Y-%m-%d %H:%M:%S"))
        outage = [dict(C(20 + i, "good", status="failed"), time="2026-01-02 09:00:00") for i in range(4)]
        assert judge_pool(jr + outage, "x", now=t0) == [], judge_pool(jr + outage, "x", now=t0)
        assert judge_pool(jr + outage, "x", now=t0 + JUDGE_FAIL_HOURS * 3600 + 1) == ["good"]
        # P108: a rate-limited named model sits out until its reset, without a failure on its record
        limited = [dict(C(30 + i, "good", status="failed"), time="2026-01-02 09:00:00", error_class="rate-limit",
                        reset_at="2026-01-02 11:00:00") for i in range(4)]
        assert down_models(jr + limited, t0) == {"good"} and judge_pool(jr + limited, "x", now=t0) == []
        assert down_models(jr + limited, t0 + 3601) == set()
        assert judge_pool(jr + limited, "x", now=t0 + 3601) == ["good"]
        assert pick_checker(jr + limited, "x", want_all=True) == pick_checker(jr, "x", want_all=True)
        # P108: a model with no key by name leaves the judge pool for JUDGE_FAIL_HOURS, or until it answers by name
        nokey = [dict(C(40, "good", status="failed"), time="2026-01-02 09:00:00",
                      error="HTTP 503 No candidate model has a configured, usable provider key. Add")]
        assert judge_pool(jr + nokey, "x", now=t0) == []
        assert judge_pool(jr + nokey, "x", now=t0 + JUDGE_FAIL_HOURS * 3600 + 1) == ["good"]
        assert judge_pool(jr + nokey + [C(41, "good", "good")], "x", now=t0) == ["good"]
        # P132: a model that answered in the day before the no-key reply sits out 1 hour only
        answered = [dict(C(43, "good", "good"), time="2026-01-02 08:00:00")]
        assert judge_pool(jr + answered + nokey, "x", now=t0) == []
        assert judge_pool(jr + answered + nokey, "x", now=t0 + NO_KEY_SKIP_HOURS * 3600 + 1) == ["good"]
        old = [dict(C(44, "good", "good"), time="2025-12-30 08:00:00")]  # answered more than a day before: 24 hours
        assert judge_pool(jr + old + nokey, "x", now=t0 + NO_KEY_SKIP_HOURS * 3600 + 1) == []
        # P108 (QA B2, B3): a launch a guard refused sent nothing, so it ends no sit-out; the no-key text is never a
        # refusal without a time limit
        unsent = dict(C(42, "good", status="refused"), error="the --out file already exists; it is never overwritten")
        assert down_models(jr + limited + [unsent], t0) == {"good"}
        assert judge_pool(jr + nokey + [unsent], "x", now=t0) == []
        assert down_models(jr + [dict(nokey[0], error_class="model")], t0) == set()
        # card 904: 3 failures in a row rest a named model for an hour while another model still answers
        def F(model, at="2026-01-02 09:30:00", **kw):
            return dict({"status": "failed", "model_asked": model, "error_class": "worker", "time": at}, **kw)

        ok = {"status": "done", "model_asked": "auto", "model_answered": "other", "time": "2026-01-02 09:40:00"}
        bad = [F("dead"), F("dead"), F("dead")]
        assert down_models(bad + [ok], t0) == {"dead"}, down_models(bad + [ok], t0)
        assert down_models(bad[:2] + [ok], t0) == set()
        assert down_models(bad + [ok], t0 + 1800) == set()  # the hour is over
        # a success resets the count, one through an auto route too
        assert down_models(bad[:2] + [dict(ok, model_answered="dead"), bad[2]], t0) == set()
        # nothing else answering, or every answering model failing too: none is left out
        assert down_models(bad, t0) == set()
        assert down_models(bad + [dict(ok, model_answered="dead")] + bad, t0) == set()
        # a router that cannot be reached, a guard refusal and a named reset say nothing about the model
        for skip in ({"error_class": "gateway-down"}, {"error_class": "auth"}, {"status": "refused"},
                     {"error_class": "rate-limit", "reset_at": "2026-01-02 09:31:00"}):
            assert down_models(bad[:2] + [F("dead", **skip), ok], t0) == set(), skip
        assert down_models([F("auto:smart")] * 3 + [ok], t0) == set()
        # the only model that answered is now sitting out for another reason: none rests
        later = F("other", "2026-01-02 09:50:00", error_class="rate-limit", reset_at="2026-01-02 11:00:00")
        assert down_models(bad + [ok, later], t0) == {"other"}, down_models(bad + [ok, later], t0)
        # P99: an answer given through an auto route counts for the model that answered in the general ranking
        via = [{"id": f"a{i}", "status": "done", "model_asked": "auto", "model_answered": "wide"} for i in (1, 2, 3)]
        via += [{"kind": "review", "id": f"a{i}", "verdict": "pass"} for i in (1, 2, 3)]
        assert judge_pool(via, "x") == ["wide"] and judge_pool(via[:5], "x") == []
        front_behaviour.update(kind="ok")
        # P77: smoothed rate: 2 of 2 (0.75) beats 6 of 16 (0.39), which the old 3-review floor kept out
        few = [L(60 + i, "code", "n", 10) for i in range(16)] + [R(60 + i, "pass" if i < 6 else "fail") for i in range(16)]
        few += [L(80, "code", "s", 10), L(81, "code", "s", 10), R(80), R(81)]
        assert len([r for r in few if r.get("status")]) % EXPLORE_EVERY != EXPLORE_EVERY - 1
        assert pick_model(few, "code") == "s"
        assert smoothed_rate(0, 0) == 0.5 and is_timeout(TimeoutError()) and \
            not is_timeout(urllib.error.URLError(ConnectionRefusedError()))

        for s in servers:
            s.shutdown()
            s.server_close()
        out = buf.getvalue() + ledger_path(project).read_bytes().decode("utf-8", "replace")
        for f in project.glob("*.txt"):
            out += f.read_text(encoding="utf-8", errors="replace")
        assert dummy not in out, "the key leaked into output, the ledger or a file"
        assert "Traceback" not in out
    del os.environ[env]
    selftest_words()
    print("selftest ok")
    return 0


if __name__ == "__main__":
    sys.exit(run())
