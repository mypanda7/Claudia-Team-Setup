import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Link } from 'react-router';
import { Loading } from '../components/Loading';
import { Avatar, RetryButton } from '../components/ui';
import { contacts, type Contact } from './api';
import { downWords, hubGet, hubTask, isRestarted } from './link';

interface Task { id: string; text: string; assignee: string; state: 'open' | 'done' }

const WORDS: Record<string, string> = { busy: 'Working', waiting: 'Needs you', idle: 'Idle', off: 'Not running' };
const FAILED = "Couldn't save that. Your text is still here. Try again.";

function taskList(body: unknown): Task[] | undefined {
  const all = (body as { tasks?: unknown }).tasks;
  if (!Array.isArray(all)) return;
  return (all as Task[]).filter((t) => t && typeof t.id === 'string' && typeof t.text === 'string'
    && typeof t.assignee === 'string' && (t.state === 'open' || t.state === 'done'));
}

let last: { rows: Contact[]; tasks: Task[] } | undefined;
const draft = { text: '', who: '' };
let pickWho = false;

export function assign(text: string) {
  draft.text = text;
  draft.who = '';
  pickWho = true;
}

const needsYou = (r: Contact) => r.session === 'waiting' || !!r.asking;

function Jump({ row }: { row: Contact }) {
  return (
    <Link className="pc-hub-row" to={`/dm/${row.id}`} title={row.other.handle ?? undefined}>
      <Avatar emoji={row.other.avatar} imageUrl={row.other.avatarUrl} status={row.other.status} size={40} />
      <span className="pc-hub-name">{row.other.handle}</span>
      <span className={needsYou(row) ? 'pill pc-wait-pill' : 'note'}>{needsYou(row) ? WORDS.waiting : WORDS[row.session] ?? 'Unknown'}</span>
    </Link>
  );
}

function TaskRow({ task, write }: { task: Task; write: (op: object) => Promise<boolean> }) {
  const [note, setNote] = useState('');
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const text = useRef<HTMLSpanElement>(null);

  const copy = () => {
    setNote('');
    const failed = () => {
      setNote('Select and copy the text above');
      if (text.current) getSelection()?.selectAllChildren(text.current);
    };
    if (!navigator.clipboard?.writeText) return failed();
    navigator.clipboard.writeText(task.text).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }, failed);
  };
  const run = async (op: object) => {
    setNote('');
    setBusy(true);
    if (!(await write(op))) setNote(FAILED);
    setBusy(false);
  };

  return (
    <li className="pc-hub-task">
      <span className="pc-hub-text" ref={text}>{task.text}</span>
      <span className="row wrap-row">
        {task.state === 'open' && (
          <>
            <button type="button" className="btn ghost" onClick={copy}>{copied ? 'Copied' : 'Copy'}</button>
            <button type="button" className="btn ghost" disabled={busy} onClick={() => void run({ op: 'set', id: task.id, state: 'done' })}>Done</button>
          </>
        )}
        <button type="button" className="btn ghost" disabled={busy} onClick={() => void run({ op: 'remove', id: task.id })}>Remove</button>
      </span>
      <p className="note" role="status">{note}</p>
    </li>
  );
}

export function Home() {
  const [data, setData] = useState(last);
  const [down, setDown] = useState('');
  const [text, setText] = useState(draft.text);
  const [who, setWho] = useState(draft.who);
  const [said, setSaid] = useState<{ text: string; bad?: 'text' | 'who' | 'save' }>();
  const [saving, setSaving] = useState(false);
  const [done, setDone] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null);
  const select = useRef<HTMLSelectElement>(null);
  const writing = useRef(0);
  const writes = useRef(0);

  const load = useCallback(async () => {
    const before = writes.current;
    try {
      const [all, answer] = await Promise.all([contacts(), hubGet('/api/tasks')]);
      const rows = all.filter((c) => !c.room);
      const tasks = taskList(answer);
      if (!tasks) throw new Error('no tasks');
      if (writing.current || before !== writes.current) return;
      rows.sort((a, b) => a.place - b.place);
      setData((last = { rows, tasks }));
      setDown('');
    } catch {
      if (!writing.current && before === writes.current) setDown(downWords("Can't reach Claudia. Statuses are out of date."));
    }
  }, []);
  useEffect(() => {
    const seen = () => void (document.visibilityState === 'visible' && load());
    void load();
    const timer = setInterval(seen, 5000);
    document.addEventListener('visibilitychange', seen);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', seen);
    };
  }, [load]);

  const write = async (op: object) => {
    writing.current++;
    let tasks: Task[] | undefined;
    try {
      const got = await hubTask(op);
      if (got.status === 200) tasks = taskList(got.body);
    } catch {
    }
    writing.current--;
    writes.current++;
    if (tasks && last) setData((last = { ...last, tasks }));
    return !!tasks;
  };

  const shown = !down && !!data?.rows.length;
  useEffect(() => {
    if (!pickWho || !shown) return;
    const timer = setTimeout(() => {
      pickWho = false;
      select.current?.focus();
    });
    return () => clearTimeout(timer);
  }, [shown]);

  const add = async (e: FormEvent) => {
    e.preventDefault();
    if (saving) return;
    const task = text.trim();
    if (!task) return setSaid({ text: 'Write a task first.', bad: 'text' }), box.current?.focus();
    if (!chosen) return setSaid({ text: 'Choose who it is for.', bad: 'who' }), select.current?.focus();
    setSaid(undefined);
    setSaving(true);
    const ok = await write({ op: 'add', text: task, assignee: chosen });
    setSaving(false);
    if (!ok) return setSaid({ text: FAILED, bad: 'save' });
    setText((draft.text = ''));
    setSaid({ text: 'Task added' });
    box.current?.focus();
  };

  const rows = data?.rows ?? [];
  const tasks = data?.tasks ?? [];
  const chosen = rows.some((r) => r.key === who) ? who : '';
  const waiting = rows.filter(needsYou);
  const busy = rows.filter((r) => r.session === 'busy' && !needsYou(r));
  const open = tasks.filter((t) => t.state === 'open');
  const finished = tasks.filter((t) => t.state === 'done');
  const keys = [...new Set([...rows.map((r) => r.key), ...open.map((t) => t.assignee)])];
  const group = (list: Contact[]) => <div className="card pc-hub-card">{list.map((r) => <Jump key={r.key} row={r} />)}</div>;

  let body: ReactNode = null;
  if (down) {
    body = (
      <>
        <div className="pc-banner row spread wrap-row" role="alert">
          <span>{down}</span>
          {!isRestarted() && <RetryButton onClick={() => void load()} />}
        </div>
        <h1>Your team</h1>
        <p className="note">You can still pick a session on the left.</p>
      </>
    );
  } else if (!data) {
    body = <Loading />;
  } else if (!rows.length) {
    body = (
      <>
        <h1>No team yet</h1>
        <p className="note">In Claude, open your project and run <code>/claudia-team-setup:start-team</code>. Your sessions show up here.</p>
      </>
    );
  } else {
    body = (
      <>
        <h1>{waiting.length === 1 ? '1 session needs you' : waiting.length ? `${waiting.length} sessions need you` : 'Nobody needs you right now'}</h1>
        {waiting.length > 0 && group(waiting)}
        {busy.length > 0 && (
          <>
            <h2 className="note">Working now</h2>
            {group(busy)}
          </>
        )}
        <p className="note">Click any name to chat with them here.</p>

        <section className="pc-hub-tasks" aria-labelledby="t-h">
          <h2 id="t-h">Tasks</h2>
          <p className="note">Open the session, paste the task there.</p>
          <form className="card pc-hub-add" noValidate onSubmit={(e) => void add(e)}>
            <div className="field">
              <label htmlFor="t-text">New task</label>
              <textarea
                id="t-text" ref={box} maxLength={500} rows={3} placeholder="What should they do?" aria-describedby="t-msg"
                aria-invalid={said?.bad === 'text' || undefined} value={text}
                onChange={(e) => (setText((draft.text = e.target.value)), setSaid(undefined))}
              />
            </div>
            <div className="field">
              <label htmlFor="t-who">Assign to</label>
              <select
                id="t-who" ref={select} aria-describedby="t-msg" aria-invalid={said?.bad === 'who' || undefined} value={chosen}
                onChange={(e) => (setWho((draft.who = e.target.value)), setSaid(undefined))}
              >
                <option value="">Choose a session</option>
                {rows.map((r) => <option key={r.key} value={r.key}>{r.other.handle}</option>)}
              </select>
            </div>
            <p id="t-msg" className={said?.bad ? 'msg err' : 'msg'} role={said && (said.bad ? 'alert' : 'status')}>{said?.text}</p>
            <button type="submit" className="btn" disabled={saving}>{saving ? 'Saving…' : 'Add task'}</button>
          </form>
          {!tasks.length && <p className="note">No tasks yet. Write one above and pick who it is for.</p>}

          {keys.map((key) => {
            const mine = open.filter((t) => t.assignee === key);
            if (!mine.length) return null;
            const row = rows.find((r) => r.key === key);
            return (
              <section key={key} className="card pc-hub-card" aria-labelledby={`g-${key}`}>
                <h3 id={`g-${key}`}>{row ? <Jump row={row} /> : key}</h3>
                <ul>{mine.map((t) => <TaskRow key={t.id} task={t} write={write} />)}</ul>
              </section>
            );
          })}
          {finished.length > 0 && (
            <details className="card pc-hub-card" open={done} onToggle={(e) => setDone(e.currentTarget.open)}>
              <summary>Done</summary>
              <ul>{finished.map((t) => <TaskRow key={t.id} task={t} write={write} />)}</ul>
            </details>
          )}
        </section>
      </>
    );
  }

  return (
    <main id="main" className="pc-hub-home">
      <div className="pc-hub-col">{body}</div>
    </main>
  );
}
