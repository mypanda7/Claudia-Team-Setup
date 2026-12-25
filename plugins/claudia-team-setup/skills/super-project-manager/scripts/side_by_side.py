"""Side-by-side share: how much of the working time had two or more workers running at once.

python side_by_side.py <session logs folder> [--since T] [--until T] [--leave-out <session id> ...]
python side_by_side.py selftest                     prints "side-by-side selftest ok"

T is an ISO time, local when it has no zone; the default is the last 24 hours. The folder holds <session id>.jsonl and
<session id>/subagents/**/agent-*.jsonl. A session id is the log's file name, or a start of it that fits one log only.

A worker is a session or one of its helpers. Per session: minutes with two or more workers busy, and minutes with at
least one; the share is the first summed over all sessions, divided by the second summed over all sessions.
Busy is the time between two log lines, except after a finished turn (until the next user or assistant line) or a gap
over 15 minutes. The time a worker waits for the answer of its own helper call does not count for that worker.

Reads only times, types, ids and tool names. It never prints or stores text from a chat.
"""
import argparse, datetime as dt, glob, json, os, re, subprocess, sys, tempfile

GAP = 15 * 60
START = ('Agent', 'Task')      # the tools that start a helper
STAMP = re.compile(r'"timestamp":\s*"([^"]+Z)"')
HAND_BACK = 'SubagentHandback'  # a helper's last call: it ends the helper's turn


def when(text):
    return dt.datetime.fromisoformat(text.replace('Z', '+00:00')).astimezone(dt.timezone.utc).timestamp()


def read(path, since, until):
    """One log as (time, is a user or assistant line, ends the turn, tool calls, tool results), sorted, and its broken lines.

    Lines more than an hour outside the window are skipped unparsed: a day's logs are hundreds of MB.
    """
    events, broken = [], 0
    low, high = (dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M') for t in (since - 3600, until + 3600))
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            stamps = STAMP.findall(line)
            if not stamps or max(stamps) < low or min(stamps) > high:
                continue
            try:
                o = json.loads(line)
                if not o.get('timestamp'):
                    continue
                m = o.get('message') if isinstance(o.get('message'), dict) else {}
                blocks = [b for b in m['content'] if isinstance(b, dict)] if isinstance(m.get('content'), list) else []
                calls = [(b['id'], b['name']) for b in blocks if b.get('type') == 'tool_use']
                results = [(b['tool_use_id'], bool(b.get('is_error'))) for b in blocks if b.get('type') == 'tool_result']
                ends = m.get('stop_reason') in ('end_turn', 'stop_sequence') or any(n == HAND_BACK for _, n in calls)
                events.append((when(o['timestamp']), o.get('type') in ('user', 'assistant'), ends, calls, results))
            except (ValueError, TypeError, KeyError, AttributeError):
                broken += 1
    return sorted(events, key=lambda e: e[0]), broken  # lines are not always written in time order


def minus(spans, holes):
    for h0, h1 in holes:
        spans = [(a, b) for s0, s1 in spans for a, b in ((s0, min(s1, h0)), (max(s0, h1), s1)) if a < b]
    return spans


def worker(events, since, until):
    """The busy spans of one worker inside the window, and the ids of the helpers it started there."""
    busy, blocked, started, handed, idle, prev = [], [], {}, set(), True, None
    for t, turn, ends, calls, results in events:
        for i, name in calls:
            if name in START:
                started[i] = t
            elif name == HAND_BACK:
                handed.add(i)
        for i, failed in results:
            if i in started:
                blocked.append((started[i], t))
                if failed:
                    del started[i]
        if idle:
            if not turn or any(i in handed for i, _ in results):
                continue
            idle = False
        elif t - prev <= GAP:
            busy.append((prev, t))
        prev, idle = t, ends
    clip = lambda spans: [(max(a, since), min(b, until)) for a, b in spans if a < until and b > since]
    return minus(clip(busy), clip(blocked)), {i for i, t in started.items() if since <= t < until}


def overlap(workers):
    """Seconds with at least one worker busy, and with two or more."""
    one = two = n = 0
    prev = None
    for t, step in sorted(p for spans in workers for a, b in spans for p in ((a, 1), (b, -1))):
        if n:
            one += t - prev
        if n > 1:
            two += t - prev
        n, prev = n + step, t
    return one, two


def measure(folder, since, until, leave_out=()):
    """The numbers for one window; since and until are seconds since 1970."""
    if not os.path.isdir(folder):
        sys.exit(f'side-by-side: no such folder: {folder}')
    if since >= until:
        sys.exit('side-by-side: --since must be before --until')
    paths = glob.glob(os.path.join(glob.escape(folder), '*.jsonl')) + glob.glob(
        os.path.join(glob.escape(folder), '*', 'subagents', '**', 'agent-*.jsonl'), recursive=True)
    logs = {}
    for p in paths:
        top = os.path.relpath(p, folder).split(os.sep)[0]
        logs.setdefault(top.removesuffix('.jsonl'), []).append(p)
    out = set()
    for wanted in leave_out:
        hits = [s for s in logs if s.startswith(wanted)]
        if len(hits) != 1:  # a miss would report the full share as the share without that session
            sys.exit(f'side-by-side: --leave-out {wanted} fits {len(hits)} session logs, not 1')
        out.add(hits[0])
    rows, broken = {}, 0
    for sid, files in logs.items():
        spans, helpers = [], set()
        for p in files:
            if os.path.getmtime(p) < since:
                continue
            events, bad = read(p, since, until)
            broken += bad
            busy, started = worker(events, since, until)
            spans.append(busy)
            helpers |= started
        one, two = overlap(spans)
        if one or helpers:
            rows[sid] = (one, two, len(helpers))

    def total(ids):
        one, two = sum(rows[i][0] for i in ids), sum(rows[i][1] for i in ids)
        return {'share_pct': round(100 * two / one, 1) if one else None, 'busy_min': round(one / 60, 1),
                'side_by_side_min': round(two / 60, 1), 'helpers_started': sum(rows[i][2] for i in ids)}
    iso = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat(timespec='minutes')
    snap = {'since': iso(since), 'until': iso(until), 'all': total(rows)}
    if out:
        snap['left_out'] = sorted(out)
        snap['without_left_out'] = total([i for i in rows if i not in out])
    snap['sessions'] = {i: total([i]) for i in sorted(rows, key=lambda i: -rows[i][0])}
    snap['broken_lines'] = broken
    return snap


def options(parser):
    parser.add_argument('--since', type=when)
    parser.add_argument('--until', type=when)
    parser.add_argument('--leave-out', action='append', default=[], metavar='SESSION_ID')


def window(args):
    until = args.until if args.until is not None else dt.datetime.now().timestamp()
    return (args.since if args.since is not None else until - 86400), until


def selftest():
    base = when('2000-01-01T00:00:00Z')
    filler = 'words-' + os.urandom(6).hex()

    def line(minute, kind, stop=None, call=None, result=None, failed=False):
        content = [{'type': 'text', 'text': filler}]
        if call:
            content.append({'type': 'tool_use', 'id': call[0], 'name': call[1], 'input': {'prompt': filler}})
        if result:
            content.append({'type': 'tool_result', 'tool_use_id': result, 'is_error': failed, 'content': filler})
        stamp = dt.datetime.fromtimestamp(base + minute * 60, dt.timezone.utc).isoformat().replace('+00:00', 'Z')
        o = {'type': kind, 'timestamp': stamp}
        if kind in ('user', 'assistant'):
            o['message'] = {'content': content, 'stop_reason': stop}
        return json.dumps(o)

    with tempfile.TemporaryDirectory() as t:
        def case(name, session, *helpers):
            os.makedirs(os.path.join(t, name, 'subagents', 'deeper'))
            for n, lines in enumerate((session, *helpers)):
                path = os.path.join(t, name, 'subagents', 'deeper', f'agent-{n}.jsonl') if n else os.path.join(t, name + '.jsonl')
                with open(path, 'w', encoding='utf-8') as f:
                    f.write('\n'.join(lines) + '\n')

        case('overlap', [line(0, 'user'), line(10, 'assistant', call=('o1', 'Agent')), line(10, 'user', result='o1'),
                         line(20, 'assistant', 'end_turn')],
             [line(10, 'user'), line(20, 'assistant', call=('o2', HAND_BACK))])
        # the lines after a finished turn do not start the next one, nor does the answer to a hand-back
        case('finished', [line(0, 'user'), line(5, 'assistant', 'end_turn'), line(6, 'system'), line(8, 'queue-operation'),
                          line(12, 'user'), line(14, 'assistant', 'end_turn')],
             [line(0, 'user'), line(10, 'assistant', call=('f1', HAND_BACK)), line(10, 'user', result='f1'),
              line(13, 'user'), line(14, 'assistant', call=('f2', HAND_BACK))])
        case('gap', [line(0, 'user'), line(15, 'assistant'), line(31, 'user'), line(33, 'assistant', 'end_turn')])
        case('blocking', [line(0, 'user'), line(2, 'assistant', call=('b1', 'Agent')), line(12, 'user', result='b1'),
                          line(13, 'assistant', call=('b2', 'Agent')), line(13, 'user', result='b2', failed=True),
                          line(14, 'assistant', 'end_turn')],
             [line(2, 'user'), line(12, 'assistant', call=('b3', HAND_BACK))])
        case('broken', [line(0, 'user'), line(3, 'assistant')[:-9], line(8, 'assistant', 'end_turn'), line(4, 'user'),
                        line(10, 'user'), line(11, 'assistant', 'end_turn')])

        def run(since, until, *leave_out):
            return measure(t, base + since * 60, base + until * 60, leave_out)
        got = run(0, 60)
        want = {'overlap': (20, 10, 1), 'finished': (12, 6, 0), 'gap': (17, 0, 0), 'blocking': (14, 0, 1), 'broken': (9, 0, 0)}
        for name, numbers in want.items():
            s = got['sessions'][name]
            assert (s['busy_min'], s['side_by_side_min'], s['helpers_started']) == numbers, (name, numbers, s)
        assert got['broken_lines'] == 1, got['broken_lines']
        assert got['all'] == {'share_pct': 22.2, 'busy_min': 72, 'side_by_side_min': 16, 'helpers_started': 2}, got['all']
        assert filler not in json.dumps(got), 'text from a chat came out'
        less = run(0, 60, 'over')
        assert (less['all'], less['without_left_out']['share_pct']) == (got['all'], 11.5), less
        cut = run(5, 12)['sessions']['overlap']  # both edges cut a span
        assert (cut['busy_min'], cut['side_by_side_min']) == (7, 2), cut
        assert run(100, 110)['all']['share_pct'] is None
        for unclear in ('nobody', 'b'):
            try:
                run(0, 60, unclear)
            except SystemExit:
                continue
            raise AssertionError(f'--leave-out {unclear} was accepted')

        # pm_metrics.py: the old call has no new key; with --logs the cards closed in the same window stand beside the share
        repo = os.path.join(t, 'repo')
        os.makedirs(repo)
        board, hub, out = (os.path.join(repo, n) for n in ('board.md', 'fakehub.py', 'metrics.jsonl'))
        with open(hub, 'w', encoding='utf-8') as f:
            f.write('def stage_col(s):\n    return (s, s)\n')
        git = ['git', '-C', repo, '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', '-c', 'core.hooksPath=']
        subprocess.run(git + ['init', '-q'], check=True)
        for minute, stages in ((0, ('doing', 'doing')), (30, ('done', 'doing')), (90, ('done', 'done'))):
            with open(board, 'w', encoding='utf-8') as f:
                f.writelines(f'| {n} | card | {s} | x | x |\n' for n, s in enumerate(stages, 1))
            stamp = f'{int(base + minute * 60)} +0000'
            subprocess.run(git + ['add', 'board.md'], check=True)
            subprocess.run(git + ['commit', '-qm', 'x'], check=True,
                           env={**os.environ, 'GIT_AUTHOR_DATE': stamp, 'GIT_COMMITTER_DATE': stamp})

        def metrics(*more):
            here = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pm_metrics.py')
            return json.loads(subprocess.run([sys.executable, here, hub, board, out, *more], check=True,
                                             capture_output=True, text=True).stdout)
        old = metrics('3', '2')
        assert 'side_by_side' not in old and (old['idle_sessions'], old['open_questions']) == (3, 2), old
        new = metrics('--logs', t, '--since', '2000-01-01T00:00Z', '--until', '2000-01-01T01:00Z')
        assert new.pop('side_by_side') == {'cards_closed': 1, **got}, new
        assert set(new) == set(old), new
    print('side-by-side selftest ok')


if __name__ == '__main__':
    if sys.argv[1:] == ['selftest']:
        selftest()
    else:
        p = argparse.ArgumentParser(description='Side-by-side share of the session logs in one folder.')
        p.add_argument('logs')
        options(p)
        a = p.parse_args()
        print(json.dumps(measure(a.logs, *window(a), a.leave_out), indent=1))
