"""PM status snapshot: one timestamped verdict per session, from a fresh read of the hub.

python pm_status.py <hub.py> <project_dir> [--stamp <file>] [--sessions <json file>] [--json]
python pm_status.py selftest

Runs the hub's read-only `open-questions`, `queue` and `delivery-check` (each with --project <project_dir>, in that
folder) and prints ONE line per session: `<UTC time> <name>: <VERDICT> (<detail>)`. VERDICT is exactly one of:
  IN CLAUDIA     open-questions shows open=yes for it
  ANSWER HELD    a message is held for it in the hub queue (queue rows, or HELD in delivery-check), not picked up
  HELD, SESSION OFF  as ANSWER HELD, and its --sessions entry has a non-empty "hold" (a standing hold covers it: no WAKE)
  IN OWN WINDOW  its state is needs_input and open-questions shows open=no
  UNCONFIRMED    a check could not run, its output could not be read, or the session's state is not known: never a guess
  CLEAR          none of the above
A session that is both IN CLAUDIA and held shows IN CLAUDIA; held beats needs_input (the held message explains it).
Sessions: `--sessions` is a JSON list of {name, sessionId, state, isArchived, hold} (hold optional: the reason a standing
hold covers the session, printed on one line, cut at 80 characters; not a string = no hold) that the PM session writes from its own
session list (archived ones are skipped); this script never calls the app. Without it the names come from
open-questions and no state is known, so a session that would be CLEAR is UNCONFIRMED instead.
The timestamp and the verdict lines are also written to the stamp file (default
<project_dir>/.handoff/checkpoints/pm-status.stamp), replaced each run: the time of the last fresh read.
Never prints a question's text, a message id or a token. Exit 0, or 2 on a usage error. Generic: knows nothing about
the product. Stdlib only.
"""
import datetime as dt, json, os, re, subprocess, sys


def verdicts(sessions, oq, queue, dc, keys):
    """sessions: [{name, state, hold}]; oq/queue/dc: (exit code, text) or None when the call could not run;
    keys: {session name: hub row key}. Returns [(name, verdict, detail)]."""
    names = {}
    if oq and oq[0] == 0:
        for line in oq[1].splitlines():
            m = re.fullmatch(r"(.+): open=(yes|no)(?: age=(\d+)m)?", line.strip())
            if m:
                names[m.group(1)] = (m.group(2) == "yes", m.group(3))
    if not names:
        return [(s["name"], "UNCONFIRMED", "open-questions not readable") for s in sessions]
    held, why = set(), []
    try:
        if not queue or queue[0] != 0:
            raise ValueError
        held |= set(json.loads(queue[1])["rows"])
    except (ValueError, KeyError, TypeError):
        why.append("queue not readable")
    if not dc or dc[0] not in (0, 1):
        why.append("delivery-check not readable")
    else:
        held |= {l.split()[0] for l in dc[1].splitlines() if re.fullmatch(r"\S+ HELD age=\d+m id=\S+", l.strip())}
    out = []
    for s in sessions:
        n, st, k = s["name"], s.get("state"), keys.get(s["name"])
        hold = " ".join(s["hold"].split())[:80] if isinstance(s.get("hold"), str) else ""  # one line; non-string = no hold
        if n not in names:
            out.append((n, "UNCONFIRMED", "not in open-questions"))
        elif names[n][0]:
            out.append((n, "IN CLAUDIA", "open=yes" + (" age=%sm" % names[n][1] if names[n][1] else "")))
        elif k in held and hold:
            out.append((n, "HELD, SESSION OFF", "hold: " + hold))
        elif k in held:
            out.append((n, "ANSWER HELD", "held in the hub queue"))
        elif why:
            out.append((n, "UNCONFIRMED", "; ".join(why)))
        elif st == "needs_input":
            out.append((n, "IN OWN WINDOW", "needs_input, open=no"))
        elif st is None:
            out.append((n, "UNCONFIRMED", "session state not known"))
        else:
            out.append((n, "CLEAR", "state %s, open=no" % st))
    return out


def run(hub, project, sub):
    try:
        p = subprocess.run([sys.executable, hub, sub, "--project", project], cwd=project, capture_output=True, timeout=90)
        return p.returncode, p.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return None


def selftest():
    S = lambda *a: [{"name": n, "state": s} for n, s in a]
    oq = (0, "A: open=yes age=4m\nB: open=no\nC: open=no\nD: open=no\nE: open=no\n")
    q, dc = (0, '{"questions": [], "answers": [], "rows": ["c"]}'), (0, "c HELD age=9m id=x1\nWAKE c")
    keys = {"A": "a", "B": "b", "C": "c", "D": "d", "E": "e"}
    sess = S(("A", "needs_input"), ("B", "needs_input"), ("C", "needs_input"), ("D", "idle"), ("E", None), ("F", "idle"))
    got = {n: v for n, v, _ in verdicts(sess, oq, q, dc, keys)}
    want = {"A": "IN CLAUDIA", "B": "IN OWN WINDOW", "C": "ANSWER HELD", "D": "CLEAR", "E": "UNCONFIRMED", "F": "UNCONFIRMED"}
    assert got == want, got
    hs = [dict(x, hold="paused") for x in sess]  # a hold changes only a held answer; open=yes still wins
    got = {n: v for n, v, _ in verdicts(hs, oq, q, dc, keys)}
    assert got == dict(want, C="HELD, SESSION OFF"), got
    assert verdicts(hs, oq, q, dc, keys)[2][2] == "hold: paused"
    h2 = [dict(x, hold="off\nsecond  line") for x in sess]  # a line break in a hold must not split the line
    assert verdicts(h2, oq, q, dc, keys)[2][2] == "hold: off second line"
    h3 = [dict(x, hold=5) for x in sess]  # a non-string hold is no hold
    assert verdicts(h3, oq, q, dc, keys)[2][1] == "ANSWER HELD"
    for bad in ((2, "state folder not readable"), (0, "garbage"), None):  # unreadable open-questions: nobody is CLEAR
        assert {v for _, v, _ in verdicts(sess, bad, q, dc, keys)} == {"UNCONFIRMED"}
    got = {n: v for n, v, _ in verdicts(sess, oq, None, (3, "db unreadable: X"), keys)}  # queue and delivery unreadable
    assert got["D"] == "UNCONFIRMED" and got["A"] == "IN CLAUDIA" and got["B"] == "UNCONFIRMED", got
    print("selftest ok")


def main(argv):
    if argv == ["selftest"]:
        return selftest() or 0
    stamp, sfile, as_json, pos, i = None, None, False, [], 0
    while i < len(argv):
        a = argv[i]
        if a in ("--stamp", "--sessions") and i + 1 < len(argv):
            stamp, sfile = (argv[i + 1], sfile) if a == "--stamp" else (stamp, argv[i + 1])
            i += 2
        elif a == "--json":
            as_json, i = True, i + 1
        elif a.startswith("--"):
            return 2
        else:
            pos, i = pos + [a], i + 1
    if len(pos) != 2:
        print(__doc__.split("\n\n")[0], file=sys.stderr)
        return 2
    hub, project = pos[0], os.path.abspath(pos[1])
    reg = {}
    try:
        with open(os.path.join(project, ".handoff", "team-sessions.json"), encoding="utf-8") as f:
            reg = json.load(f)
    except (OSError, ValueError):
        pass
    keys = {v["title"]: k for k, v in reg.items() if isinstance(v, dict) and isinstance(v.get("title"), str)}
    oq, queue, dc = (run(hub, project, c) for c in ("open-questions", "queue", "delivery-check"))
    sessions = None
    if sfile:
        try:
            with open(sfile, encoding="utf-8") as f:
                sessions = [{"name": s["name"], "state": s.get("state"), "hold": s.get("hold")}
                            for s in json.load(f) if not s.get("isArchived")]
        except (OSError, ValueError, KeyError, TypeError):
            sessions = []
    if sessions is None:
        sessions = [{"name": l.rsplit(": open=", 1)[0], "state": None}
                    for l in (oq[1].splitlines() if oq and oq[0] == 0 else []) if ": open=" in l]
    res = verdicts(sessions, oq, queue, dc, keys)
    if not res:
        res = [("(all sessions)", "UNCONFIRMED", "no session list readable")]
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    lines = ["%s %s: %s (%s)" % (now, n, v, d) for n, v, d in res]
    stamp = stamp or os.path.join(project, ".handoff", "checkpoints", "pm-status.stamp")
    try:
        os.makedirs(os.path.dirname(os.path.abspath(stamp)), exist_ok=True)
        with open(stamp, "w", encoding="utf-8", newline="") as f:
            f.write("".join(l + "\n" for l in lines))
    except OSError:
        print("stamp not written", file=sys.stderr)
    print(json.dumps([{"time": now, "name": n, "verdict": v, "detail": d} for n, v, d in res]) if as_json
          else "\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
