import { flagOf } from './flags';
import { Fragment, useCallback, useEffect, useRef, useState, type DragEvent, type ReactNode } from 'react';
import { Link } from 'react-router';
import { ExpandIcon, GearIcon } from '../components/icons';
import { archivedOf, loadKeep } from './archive';
import { found, numberOf } from './find';
import { Loading } from '../components/Loading';
import { Chip, RetryButton, toast } from '../components/ui';
import { ApiError, contacts, initials } from './api';
import { chats, isOpen as isAsking } from './chat';
import { pushable, withHold } from './hold';
import { showCard } from './CardPanel';
import { Clear, clearRows } from './Clear';
import { Choose, type Entry } from './Choose';
import { Filter, type Options } from './Filter';
import { CHOICES, NO_GROUP, UNASSIGNED, choiceCount, countRules, inChoice, isPriority, loadRules, passes, saveRules, type Choice, type Rule } from './filters';
import { cardLine, type Marks } from './marks';
import { Push } from './Push';
import { Scroller } from './Scroller';
import { downWords, hubGet, hubPost, isRestarted } from './link';

export const COLUMNS = [
  ['good', 'Good to have'], ['backlog', 'Backlog'], ['triage', 'Triage'], ['design', 'Design'], ['plan', 'Plan'], ['build', 'Build'],
  ['qa', 'QA'], ['audit', 'Audit'], ['ready', 'Ready to push'], ['done', 'Live / Done'],
] as const;
export type Col = (typeof COLUMNS)[number][0];
const inView = (el: HTMLElement | null) => el?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
export const colName = (col: Col) => COLUMNS.find(([id]) => id === col)![1];
const SHUT: readonly Col[] = ['good', 'backlog', 'audit', 'ready', 'done'];
const OPEN_KEY = 'hub-board-open';

const TAGS = { security: 'Security', legal: 'Legal', held: 'Held', unsorted: 'Unsorted', fixes: 'Fixes', partial: 'Partial' } as const;
type Tag = keyof typeof TAGS;

export interface Comment { at: string; me: boolean; who: string; text: string; i: number; reply_to?: Target | null }
export interface Target { name: string; how: 'last' | 'default' | 'reply'; running: boolean | null }
export interface Row { priority?: { on: boolean; why: string }; marks?: Marks; subtasks?: { name: string; done: boolean }[]; line: number; n: string | null; piece: string; stage: string; next: string | null; col: Col; tags: Tag[]; doneAt?: string; group?: string | null; move: boolean; assigned?: string[]; working?: string[]; updates?: { at: string; who: string; text: string; i?: number }[]; comments?: Comment[]; target?: Target | null; waiting?: { who: string; what: string } | null; outside?: string; heldForPush?: boolean; asking?: { name: string; chat: number | null; line: string } | null }
interface Doc { state: 'ok' | 'none' | 'unreadable'; rev?: string; rows: Row[]; agents?: string[] }
interface Held { id: string; row: Row; rev: string }

const OUT_OF_DATE = "Can't reach Claudia. The board is out of date.";

const norm = (d: Doc): Doc => (d.rows ? { ...d, rows: d.rows.map(withHold) } : d);

let last: Doc | undefined;

const moved = new Set<(doc: Doc) => void>();

export async function reloadBoard() {
  try {
    const got = await hubGet<Doc>('/api/board');
    if (got.state === 'ok') (last = norm(got), moved.forEach((f) => f(last!)));
  } catch {
  }
}

const kept: Record<string, unknown> = {};
function useKept<T>(key: string, start: T) {
  const [value, set] = useState<T>(() => (key in kept ? (kept[key] as T) : start));
  return [value, (next: T | ((now: T) => T)) => set((now) => (kept[key] = typeof next === 'function' ? (next as (now: T) => T)(now) : next))] as const;
}

export function useBoard() {
  const [doc, setDoc] = useState(last);
  const [down, setDown] = useState('');
  const [moving, setMoving] = useState<{ line: number; to: Col }>();
  const busy = useRef(false);
  const inMove = useRef(false);
  const moves = useRef(0);
  const load = useCallback(async () => {
    if (busy.current || dragging) return;
    busy.current = true;
    const before = moves.current;
    try {
      const got = await hubGet<Doc>('/api/board');
      if (before !== moves.current) return;
      if (got.state !== 'unreadable') {
        const focused = (document.activeElement as HTMLElement | null)?.dataset.card;
        setDoc((last = norm(got)));
        if (focused) requestAnimationFrame(() => document.activeElement === document.body && document.querySelector<HTMLElement>(`[data-card="${CSS.escape(focused)}"]`)?.focus());
      }
      setDown(got.state === 'unreadable' ? OUT_OF_DATE : '');
    } catch {
      setDown(downWords(OUT_OF_DATE));
    } finally {
      busy.current = false;
    }
  }, []);
  useEffect(() => {
    const seen = () => void (document.visibilityState === 'visible' && load());
    void load();
    moved.add(setDoc);
    const timer = setInterval(seen, 5000);
    document.addEventListener('visibilitychange', seen);
    return () => {
      clearInterval(timer);
      moved.delete(setDoc);
      document.removeEventListener('visibilitychange', seen);
    };
  }, [load]);
  const move = async ({ row, rev }: Held, to: Col) => {
    if (inMove.current) return;
    inMove.current = true;
    moves.current++;
    setMoving({ line: row.line, to });
    let status = 0;
    try {
      const got = await hubPost('/api/board', { op: 'move', rev, line: row.line, n: row.n, to });
      status = got.status;
      const next = got.body as Doc;
      if (status === 200 && next.state === 'ok') (last = norm(next), moved.forEach((f) => f(last!)));
    } catch (e) {
      if (e instanceof ApiError && e.status === 403) status = 403;
    }
    moves.current++;
    inMove.current = false;
    setMoving(undefined);
    if (status === 200) return;
    toast(status === 409 ? 'The board changed. Try again.'
      : status === 403 ? "This window can't move cards. Open Claudia again with /claudia-team-setup:team-hub."
      : "Couldn't move that. Try again.");
    if (status === 409) void load();
  };
  const shownDoc = doc && moving ? { ...doc, rows: doc.rows.map((r) => (r.line === moving.line ? { ...r, col: moving.to } : r)) } : doc;
  return { doc: shownDoc, down, load, move, moving: !!moving };
}

export function useWide() {
  const [wide, setWide] = useState(() => matchMedia('(min-width: 768px)').matches);
  useEffect(() => {
    const mq = matchMedia('(min-width: 768px)');
    const onChange = () => setWide(mq.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);
  return wide;
}

function readFlipped(): ReadonlySet<Col> {
  try {
    const got: unknown = JSON.parse(localStorage.getItem(OPEN_KEY) ?? '[]');
    return new Set(Array.isArray(got) ? COLUMNS.map(([c]) => c).filter((c) => got.includes(c)) : []);
  } catch {
    return new Set();
  }
}

let dragging = false;

const num = (r: Row) => (r.n ? parseInt(r.n, 10) : -1);
const latest = (r: Row) => r.updates?.at(-1)?.at ?? '';
const line = (r: Row) => r.updates?.at(-1)?.i ?? 0;
const order = (a: Row, b: Row) => +!!b.working?.length - +!!a.working?.length || latest(b).localeCompare(latest(a)) || line(b) - line(a) || +b.tags.includes('held') - +a.tags.includes('held') || num(b) - num(a);
export const nextOf = (r: Row) => {
  const text = r.waiting ? r.next?.replace(/Waiting for:.*?(?=Assigned:|$)/, '').trim() : r.next;
  const clean = r.col === 'done' ? text?.replace(/\s*Assigned:.*$/, '').trim() : text;
  return clean && !/^(none|-)$/i.test(clean) ? clean : null;
};
export { flagOf };
export function FlagTag({ flag }: { flag?: { kind: string; label: string } }) {
  return flag ? <span className="pc-flag" data-flag={flag.kind}>{flag.label}</span> : null;
}
export const FlagPill = ({ row }: { row: Row }) => <FlagTag flag={flagOf(row)} />;
const DashLink = () => <a className="icon-btn" href="#tech-dashboard" aria-label="Dashboard"><GearIcon /></a>;
export const NoBoard = ({ banner }: { banner?: ReactNode }) => (
  <>
    {banner}
    <p>No task board found</p>
    <p className="note">{"Claudia reads your project's task board. When it has one, its tasks show up here."}</p>
  </>
);
export function Asking({ row, go }: { row: Row; go: () => void }) {
  const ask = row.col === 'done' ? null : row.asking;
  if (!ask) return null;
  return (
    <div className="pc-flag-ask">
      <p><strong>{ask.name} is asking you</strong></p>
      <p className="pc-flag-line">{ask.line}</p>
      {ask.chat != null && <Link className="btn small pc-flag-answer" to={`/dm/${ask.chat}`} state={{ name: ask.name }} onClick={go}>{`Answer in ${ask.name}'s chat`}</Link>}
    </div>
  );
}
export const tagsOf = (r: Row) => (r.col === 'done' ? r.tags : r.tags.filter((t) => t !== 'held'));
export function Who({ row, all }: { row: Row; all?: boolean }) {
  if (row.col === 'done') return null;
  const on = row.working ?? [];
  const names = [...on.filter((w) => !row.assigned?.includes(w)), ...(row.assigned ?? [])];
  if (names.length === 0) return null;
  const shown = (all ? names : names.slice(0, 2)).map((n) => (on.includes(n) ? `${n} · Working` : n));
  return (
    <span className={`pc-who${all ? ' pc-who-all' : ''}`}>
      <span className="pc-who-dot" aria-hidden="true">{initials(names[0]!)}</span>
      <span className="pc-who-name">{shown.join(', ')}{!all && names.length > 2 ? ` +${names.length - 2}` : ''}</span>
    </span>
  );
}

export const PriorityPill = ({ row }: { row: Row }) => (isPriority(row) ? <span className="pill pc-prio">★ Priority</span> : null);
export const Working = () => <span className="pc-working"><i className="pc-working-dot" aria-hidden="true" />Working</span>;
export const pill = (t: Tag) => <span key={t} className={t === 'held' ? 'pill pc-wait-pill' : 'pill'}>{TAGS[t]}</span>;

export function withIds(rows: Row[]) {
  const seen = new Map<string, number>();
  return rows.map((row) => {
    const name = `${row.n} ${row.piece}`;
    const nth = seen.get(name) ?? 0;
    seen.set(name, nth + 1);
    return { row, id: `${nth} ${name}` };
  });
}

export const boardRow = (id: string) => (last ? withIds(last.rows).find((c) => c.id === id)?.row : undefined);

function Card({ row, id, show, drag, group, onGroup, quiet, since }: {
  since?: string;
  quiet?: boolean;
  row: Row; id: string; show: (id: string) => void;
  group?: string; onGroup: (name: string) => void;
  drag?: (on: boolean) => void;
}) {
  const next = nextOf(row);
  const tags = tagsOf(row);
  const flag = flagOf(row);
  const time = cardLine(row);
  return (
    <li
      className={quiet ? 'card pc-board-card pc-board-quiet' : 'card pc-board-card'}
      data-working={row.working?.length ? '' : undefined}
      data-flag={flag?.kind}
      draggable={!!drag}
      onDragStart={drag && ((e) => (e.dataTransfer.setData('text/plain', row.piece), drag(true)))}
      onDragEnd={drag && (() => drag(false))}
    >
      <button type="button" className="pc-board-open" data-card={id} aria-haspopup="dialog" onClick={() => show(id)}>
        <span className="note pc-board-top">
          <span>{row.n && `#${row.n}`}{row.working?.length ? <Working /> : null}</span>
          {(tags.length > 0 || isPriority(row)) && <span className="pc-pills"><PriorityPill row={row} />{tags.length > 0 && pill(tags[0]!)}{tags.length > 1 && <span className="pill">+{tags.length - 1}</span>}</span>}
        </span>
        <FlagPill row={row} />
        <span className="pc-board-piece">{row.piece}</span>
        <Who row={row} />
        {time && <span className="note">{time}</span>}
        {row.col !== 'done' && (row.asking || row.waiting || row.outside) && <span className="note pc-board-one">{row.asking ? `Asking: ${row.asking.name}` : row.waiting ? `Waiting for: ${row.waiting.who}` : `Outside: ${row.outside}`}</span>}
        {row.col !== 'done' && (row.asking?.line || row.waiting?.what) && <span className="note pc-board-one">{row.asking ? row.asking.line : row.waiting!.what}</span>}
        {next && <span className="note pc-board-one">Next: {next}</span>}
      </button>
      {since !== undefined && <span className="note pc-board-one">{since ? `Waiting since ${since}` : 'Waiting since: not dated'}</span>}
      {since !== undefined && <Asking row={row} go={() => undefined} />}
      {row.group && <button type="button" className="pill pc-group-chip" aria-pressed={group === row.group} onClick={() => onGroup(row.group!)}>{row.group}</button>}
    </li>
  );
}

const NEEDS_KEY = 'hub-needs-open';
interface Ask { name: string; chat: number; line: string; at: string }
async function openAsks(): Promise<Ask[]> {
  const [all, chat] = await Promise.all([contacts(), chats()]);
  return all.flatMap((c) => {
    if (c.room) return [];
    const conv = chat.convs[c.key] ?? [];
    return conv.filter((m) => isAsking(m, conv)).map((m) => ({ name: c.other.handle ?? 'A session', chat: c.id, line: m.text.trim().split('\n')[0]!, at: m.at }));
  });
}

function NeedsYou({ rows, asks, show }: { rows: ReturnType<typeof withIds>; asks: Ask[]; show: (id: string) => void }) {
  const mine = rows.filter((c) => flagOf(c.row)?.kind === 'you').sort((a, b) => (num(a.row) < 0 ? 1e9 : num(a.row)) - (num(b.row) < 0 ? 1e9 : num(b.row)));
  const tied = new Set(rows.flatMap((c) => (c.row.asking?.chat != null ? [c.row.asking.name] : [])));
  const loose = asks.filter((a) => !tied.has(a.name)).sort((a, b) => a.at.localeCompare(b.at));
  const count = mine.length + loose.length;
  const [pref, setPref] = useState(() => {
    try {
      return localStorage.getItem(NEEDS_KEY);
    } catch {
      return null;
    }
  });
  const open = pref == null ? count > 0 : pref === '1';
  const flip = () => {
    const next = open ? '0' : '1';
    setPref(next);
    try {
      localStorage.setItem(NEEDS_KEY, next);
    } catch {
    }
  };
  return (
    <section className="card pc-needs" aria-label="Needs you">
      <h2 className="pc-fold">
        <button type="button" aria-expanded={open} onClick={flip}>
          <span>Needs you <span className="pill">{count}</span></span>
          <span className="pc-fold-chevron" aria-hidden="true"><ExpandIcon size={16} stroke={3} /></span>
        </button>
      </h2>
      {open && (count === 0 ? <p className="note">Nothing is waiting for you.</p> : (
        <ul>
          {mine.map((c) => <Card key={c.id} {...c} show={show} onGroup={() => undefined} since={(c.row.updates?.[0]?.at ?? '').slice(0, 10)} />)}
          {loose.map((a) => (
            <li key={`${a.chat}-${a.at}`} className="card pc-board-card" data-flag="you">
              <FlagTag flag={{ kind: 'you', label: 'Waiting for you' }} />
              <span className="pc-board-piece">{a.name} is asking you</span>
              <span className="note pc-flag-line">{a.line}</span>
              <Link className="btn small pc-flag-answer" to={`/dm/${a.chat}`}>{`Answer in ${a.name}'s chat`}</Link>
            </li>
          ))}
        </ul>
      ))}
    </section>
  );
}

function byGroup<T extends { row: Row }>(list: T[]) {
  const groups = new Map<string, T[]>();
  for (const c of list) {
    const name = c.row.group?.replace(/^Wishlist - /, '') || NO_GROUP;
    groups.set(name, [...(groups.get(name) ?? []), c]);
  }
  return [...groups].sort(([a], [b]) => +(a === NO_GROUP) - +(b === NO_GROUP) || a.localeCompare(b));
}

export function Board() {
  const { doc, down, load, move } = useBoard();
  const wide = useWide();
  const dragged = useRef<Held>(undefined);
  const [picked, setPicked] = useState<Col>();
  const [shown, setShown] = useState<Partial<Record<Col, number>>>({});
  const [flipped, setFlipped] = useState(readFlipped);
  const isOpen = (col: Col) => SHUT.includes(col) === flipped.has(col);
  const refocus = useRef<string>(undefined);
  useEffect(() => {
    if (!refocus.current) return;
    document.querySelector<HTMLElement>(refocus.current)?.focus();
    refocus.current = undefined;
  });
  const openCol = (col: Col, on: boolean) => setFlipped((was) => {
    const now = new Set(was);
    if (on === SHUT.includes(col)) now.add(col);
    else now.delete(col);
    try {
      localStorage.setItem(OPEN_KEY, JSON.stringify([...now]));
    } catch {
    }
    refocus.current = on ? `[data-shut="${col}"]` : `.pc-board-rail[data-col="${col}"]`;
    return now;
  });
  const [filter, setFilter] = useKept<Choice | undefined>('filter', undefined);
  const [rules, setRules0] = useState(loadRules);
  const setRules = (next: Rule[]) => (setRules0(next), saveRules(next));
  const group = rules.find((r) => r.field === 'group' && r.value && r.value !== NO_GROUP)?.value;
  const toggleGroup = (g: string) => setRules([...rules.filter((r) => r.field !== 'group'), ...(group === g ? [] : [{ field: 'group' as const, value: g }])]);
  const [showOld, setShowOld] = useState(false);
  const [q, setQ] = useKept('q', '');
  const [asks, setAsks] = useState<Ask[]>([]);
  const board = doc;
  useEffect(() => {
    if (board) void openAsks().then(setAsks, () => undefined);
  }, [board]);

  const banner = down && (
    <div className="pc-banner row spread wrap-row" role="alert">
      <span>{down}</span>
      {!isRestarted() && <RetryButton onClick={() => void load()} />}
    </div>
  );
  if (!doc) return banner || <Loading />;
  if (doc.state === 'none') return <NoBoard banner={banner} />;

  const cards = withIds(doc.rows);
  const find = q.trim().toLowerCase();
  const narrowed = !!filter || countRules(rules) > 0 || !!find;
  const hit = ({ row }: (typeof cards)[number]) =>
    inChoice(row, filter) && passes(row, rules) && found(row.n, `${row.piece} ${nextOf(row) ?? ''}`, find);
  const old = archivedOf(doc.rows, loadKeep(), new Date().toISOString().slice(0, 10));
  const inCol = (col: Col) => cards.filter((c) => c.row.col === col && !(col === 'done' && c.row.n && old.has(c.row.n)));
  const oldCards = cards.filter((c) => c.row.col === 'done' && c.row.n && old.has(c.row.n) && hit(c));
  const numbered = cards.find((c) => c.row.n === numberOf(find) && hit(c))?.row.col;
  const options: Options = {
    stage: COLUMNS.map(([id, name]) => [id, name]),
    assigned: [...[...new Set(doc.rows.flatMap((r) => [...(r.assigned ?? []), ...(r.working ?? [])]))].sort().map((v): [string, string] => [v, v]), [UNASSIGNED, UNASSIGNED]],
    label: (Object.keys(TAGS) as Tag[]).map((t) => [t, TAGS[t]]),
    group: [...[...new Set(doc.rows.flatMap((r) => (r.group ? [r.group] : [])))].sort().map((v): [string, string] => [v, v]), [NO_GROUP, NO_GROUP]],
  };
  const unfinished = doc.rows.filter((r) => r.col !== 'done');
  const heldCount = choiceCount(doc.rows, 'held');
  const entries: Entry[] = [{ value: '', label: 'All', count: unfinished.length, short: `All · ${unfinished.length} open` }, ...CHOICES.map(([c, name]) => ({ value: c, label: name, count: choiceCount(doc.rows, c) }))];
  const at = numbered ?? picked ?? COLUMNS.find(([id]) => id !== 'done' && id !== 'good' && inCol(id).length)?.[0] ?? 'backlog';
  const holdOf = (c: (typeof cards)[number]): Held | undefined => (c.row.move && doc.rev && !isRestarted() ? { ...c, rev: doc.rev } : undefined);
  const drop = (id: Col) => ({
    onDragOver: (e: DragEvent) => void (dragged.current && e.preventDefault()),
    onDrop: (e: DragEvent) => {
      e.preventDefault();
      dragging = false;
      const held = dragged.current;
      dragged.current = undefined;
      if (held && held.row.col !== id) void move(held, id);
    },
  });
  return (
    <>
      {banner}
      {doc.rows.length === 0 ? (
        <>
          <p>No open tasks. Nice.</p>
          <div className="pc-board-bar"><DashLink /></div>
        </>
      ) : (
        <>
          {unfinished.length === 0 ? <p>No open tasks. Nice.</p> : (
            <p className="note">{`${unfinished.length} open, ${heldCount} held. From your project's task board. Moving a card only updates the board. No session is told.`}</p>
          )}
          <NeedsYou rows={cards} asks={asks} show={showCard} />
          <div className="pc-board-bar pc-kbar">
            <div className="pc-search">
              <label htmlFor="board-q" className="visually-hidden">Search tasks</label>
              <input id="board-q" type="search" autoCapitalize="none" autoCorrect="off" spellCheck={false} placeholder="Search tasks" value={q} onChange={(e) => setQ(e.target.value)} />
            </div>
            <Choose label="Show" entries={entries} value={filter ?? ''} onPick={(v) => setFilter((v || undefined) as Choice | undefined)} />
            {group && <Chip pressed onToggle={() => toggleGroup(group)}>{`Group: ${group}`}</Chip>}
            <Filter rules={rules} set={setRules} options={options} />
            <DashLink />
          </div>
          <div className="pc-board-picker">
            {COLUMNS.map(([id, name]) => {
              const all = inCol(id);
              return <Chip key={id} pressed={at === id} onToggle={() => setPicked(id)}>{`${name} ${narrowed ? `${all.filter(hit).length} / ${all.length}` : all.length}`}</Chip>;
            })}
          </div>
          <div className="pc-board" role="region" aria-label="Task board" tabIndex={0}>
            {COLUMNS.map(([id, name]) => {
              const all = inCol(id);
              const list = all.filter(hit).sort((a, b) => order(a.row, b.row));
              const count = narrowed ? `${list.length} / ${all.length}` : `${all.length}`;
              if (wide && !isOpen(id) && numbered !== id) {
                return (
                  <button key={id} type="button" className="pc-board-rail" data-col={id} aria-expanded={false} onClick={() => openCol(id, true)} {...drop(id)}>
                    <span>{`${name} · ${count}`}</span>
                    {all.some(({ row }) => row.working?.length) && <><i className="pc-working-dot" aria-hidden="true" /><span className="visually-hidden">Working</span></>}
                  </button>
                );
              }
              const upTo = id === 'good' ? Infinity : (shown[id] ?? 10);
              const card = (c: (typeof cards)[number]) => {
                const held = holdOf(c);
                return <Card key={c.id} {...c} show={showCard} group={group} onGroup={toggleGroup} drag={held && ((on) => ((dragging = on), (dragged.current = on ? held : undefined)))} />;
              };
              return (
                <section key={id} ref={wide && numbered === id ? inView : undefined} className="card pc-board-col" data-picked={at === id || undefined} {...drop(id)}>
                  { }
                  {wide ? (
                    <h2 className="pc-fold">
                      <button type="button" data-shut={id} aria-expanded onClick={() => openCol(id, false)}>
                        <span>{name} <span className="note">{count}</span></span>
                        <span className="pc-fold-chevron" aria-hidden="true"><ExpandIcon size={16} stroke={3} /></span>
                      </button>
                    </h2>
                  ) : (
                    <h2><span>{name} <span className="note">{count}</span></span></h2>
                  )}
                  { }
                  {id === 'ready' && doc.rev && !isRestarted() && (
                    <Push wide={wide} rev={doc.rev} cards={all.flatMap(({ row }) => (row.n && pushable(row) ? [{ n: row.n, piece: row.piece }] : []))} />
                  )}
                  { }
                  {id === 'done' && doc.rev && !isRestarted() && <Clear count={clearRows(doc.rows)} rev={doc.rev} wide={wide} />}
                  { }
                  <Scroller>
                    {list.length === 0 ? (numbered === id ? null : <p className="note">Nothing here</p>) : id === 'good' ? (
                      byGroup(list).map(([heading, under]) => (
                        <Fragment key={heading}>
                          <h3 className="note">{heading}</h3>
                          <ul>{under.map(card)}</ul>
                        </Fragment>
                      ))
                    ) : (
                      <ul>{list.slice(0, upTo).map(card)}</ul>
                    )}
                    {id === 'done' && old.size > 0 && (
                      <button type="button" className="btn ghost small" aria-expanded={showOld || numbered === id} onClick={() => setShowOld(!showOld)}>{`Archived (${old.size})`}</button>
                    )}
                    {id === 'done' && (showOld || numbered) && oldCards.length > 0 && (
                      <ul>{oldCards.map((c) => <Card key={c.id} {...c} show={showCard} onGroup={() => undefined} quiet />)}</ul>
                    )}
                    {list.length > upTo && (
                      <button type="button" className="btn ghost small" onClick={() => setShown((s) => ({ ...s, [id]: upTo + 10 }))}>Show 10 more</button>
                    )}
                  </Scroller>
                </section>
              );
            })}
          </div>
        </>
      )}
    </>
  );
}
