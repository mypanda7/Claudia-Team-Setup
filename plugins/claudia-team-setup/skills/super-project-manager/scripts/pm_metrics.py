"""PM efficiency snapshot.

python pm_metrics.py <hub.py> <board.md> <metrics.jsonl> [idle_sessions] [open_questions]
    [--logs <session logs folder> [--since T] [--until T] [--leave-out <session id> ...]]

Reads the board's whole git history once (git log -p), takes each row's column from the hub's own stage_col, and
reports two clocks per row: made -> Ready to push (the team's clock) and Ready to push -> Live/Done (the push wait).
Times come from commit dates, and records commits are batched: read them to the hour, not the minute.
With --logs it adds the side-by-side share (side_by_side.py) and the cards closed in the same window.
Appends one line to <metrics.jsonl>. Generic: knows nothing about the product.
"""
import argparse, importlib.util, json, re, subprocess, sys, os, datetime as dt, statistics as st
import side_by_side

p = argparse.ArgumentParser(description='PM efficiency snapshot.')
for name in ('hub', 'board', 'out'):
    p.add_argument(name)
p.add_argument('idle', nargs='?', type=int)
p.add_argument('asks', nargs='?', type=int)
p.add_argument('--logs')
side_by_side.options(p)
a = p.parse_args()
if not a.logs and (a.since is not None or a.until is not None or a.leave_out):
    p.error('--since, --until and --leave-out need --logs')
hub, board, out, idle, asks = a.hub, a.board, a.out, a.idle, a.asks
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
if a.logs:
    since, until = side_by_side.window(a)
    closed = [d for i, c in alltime.items() if c == 'done' and (d := first(hist[i], ('done',)))]
    snap['side_by_side'] = {'cards_closed': sum(since <= d.timestamp() < until for d in closed),
                            **side_by_side.measure(a.logs, since, until, a.leave_out)}
open(out, 'a', encoding='utf-8').write(json.dumps(snap) + '\n')
print(json.dumps(snap, indent=1))
