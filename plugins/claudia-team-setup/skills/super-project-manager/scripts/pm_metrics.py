"""PM efficiency snapshot.

python pm_metrics.py <hub.py> <board.md> <metrics.jsonl> [idle_sessions] [open_questions]

Reads the board's whole git history once (git log -p), takes each row's column from the hub's own stage_col, and
reports two clocks per row: made -> Ready to push (the team's clock) and Ready to push -> Live/Done (the push wait).
Times come from commit dates, and records commits are batched: read them to the hour, not the minute.
Appends one line to <metrics.jsonl>. Generic: knows nothing about the product.
"""
import importlib.util, json, re, subprocess, sys, os, datetime as dt, statistics as st

hub, board, out = sys.argv[1:4]
idle = int(sys.argv[4]) if len(sys.argv) > 4 else None
asks = int(sys.argv[5]) if len(sys.argv) > 5 else None
spec = importlib.util.spec_from_file_location('hubmod', hub)
H = importlib.util.module_from_spec(spec); spec.loader.exec_module(H)
now = dt.datetime.now(dt.timezone.utc)
board = os.path.abspath(board)
cwd = os.path.dirname(board)

def col_of(line):
    c = [x.strip() for x in line.split('|')]
    if len(c) > 5 and c[1].isdigit():
        return int(c[1]), H.stage_col(c[3])[0]
    return None

# per row: list of (time, column), in time order
hist = {}
log = subprocess.run(['git', 'log', '--reverse', '-p', '-U0', '--format=@@%aI', '--', board], capture_output=True,
                     cwd=cwd, check=True).stdout.decode('utf-8', 'replace')
t = None
for ln in log.split('\n'):
    if ln.startswith('@@') and len(ln) > 10 and ln[2:6].isdigit():
        t = dt.datetime.fromisoformat(ln[2:]).astimezone(dt.timezone.utc)
    elif ln.startswith('+|') and t:
        r = col_of(ln[1:])
        if r:
            hist.setdefault(r[0], []).append((t, r[1]))
present = set()
for ln in open(board, encoding='utf-8', errors='replace'):  # the working copy counts as now
    r = col_of(ln)
    if r:
        present.add(r[0])
        hist.setdefault(r[0], []).append((now, r[1]))

def first(h, cols):
    return next((t for t, c in h if c in cols), None)

hrs = lambda a, b: round((b - a).total_seconds() / 3600, 1)
team, wait, recent, nowcol = [], [], [], {}
for i, h in hist.items():
    made = h[0][0]
    ready = first(h, ('ready', 'done'))
    done = first(h, ('done',))
    nowcol[i] = h[-1][1]
    if ready:
        team.append(hrs(made, ready))
        if (now - ready).days < 7:
            recent.append(hrs(made, ready))
    if ready and done:
        wait.append(hrs(ready, done))
q = lambda v, p: sorted(v)[min(len(v) - 1, int(p * len(v)))] if v else None
alltime = dict(nowcol)
nowcol = {i: c for i, c in nowcol.items() if i in present}  # rows folded off the board no longer count as open
done_ids = [i for i, c in nowcol.items() if c == 'done']
week = [i for i, c in alltime.items() if c == 'done' and (done := first(hist[i], ('done',))) and (now - done).days < 7]
cols = {}
for i, c in nowcol.items():
    cols[c] = cols.get(c, 0) + 1
age = {i: hrs(hist[i][0][0], now) for i, c in nowcol.items() if c != 'done'}
p85 = q(recent, .85) or q(team, .85)  # the last week is the baseline: old rows were made before the board was lean
snap = {'at': now.isoformat(timespec='minutes'), 'columns_now': cols,
        'team_clock_h': {'n': len(team), 'median': st.median(team) if team else None, 'p85': p85},
        'team_clock_last_7d_h': {'n': len(recent), 'median': st.median(recent) if recent else None, 'p85': q(recent, .85)},
        'push_wait_h': {'n': len(wait), 'median': st.median(wait) if wait else None, 'p85': q(wait, .85)},
        'closed_last_7d': len(week), 'open': len(age), 'oldest_open': sorted(age.items(), key=lambda x: -x[1])[:5],
        'open_older_than_team_p85': sorted(i for i, a in age.items() if p85 and a > p85)[:40],
        'idle_sessions': idle, 'open_questions': asks}
open(out, 'a', encoding='utf-8').write(json.dumps(snap) + '\n')
print(json.dumps(snap, indent=1))
