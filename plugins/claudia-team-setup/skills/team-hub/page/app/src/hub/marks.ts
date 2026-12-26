export interface Pause { at: string | null; why: string; who: string; resumed: string | null }
export interface Marks { created: string | null; started: string | null; startedBy?: string[]; paused: { at: string | null; why: string; who?: string } | null; resumed: string | null; pauses?: Pause[]; done: string | null }
export interface Timed { col: string; marks?: Marks }
export type Fmt = (at: string, day?: boolean) => string;

export const local: Fmt = (at, day) => new Date(at).toLocaleString(undefined, day ? { day: 'numeric', month: 'short' } : { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

const DAY = 86_400_000;
export function spanBetween(from: string | null | undefined, to: string | null | undefined) {
  const span = from && to ? Date.parse(to) - Date.parse(from) : NaN;
  return Number.isNaN(span) ? null : Math.max(0, span);
}
export function daysBetween(from: string | null | undefined, to: string | null | undefined) {
  const span = spanBetween(from, to);
  return span === null ? null : Math.round(span / DAY);
}
export const daysText = (n: number) => `${n} ${n === 1 ? 'day' : 'days'}`;

export const isPaused = (m: Marks) => !!m.paused && (!m.resumed || (m.paused.at !== null && m.resumed < m.paused.at));
const pausedAt = (at: string | null, f: Fmt) => (at ? `Paused ${f(at)}` : 'Paused');

const waitingFor = (who?: string) => (/(^|,)\s*owner\b/i.test(who ?? '') ? 'waiting for you' : who?.trim() ? `waiting for ${who.trim()}` : '');
const tookText = (m: Marks) => { const n = daysBetween(m.created, m.done); return n === null ? '' : ` · took ${n === 0 ? 'under a day' : daysText(n)}`; };

function ageText(from: string, now: string) {
  const day = (at: string) => { const d = new Date(at); return Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()); };
  const n = Math.max(0, Math.round((day(now) - day(from)) / DAY));
  return n === 0 ? 'today' : n === 1 ? 'yesterday' : `${n} days ago`;
}

export function cardLine(row: Timed, f: Fmt = local, now = new Date().toISOString()): string | null {
  const m = row.marks;
  if (!m) return null;
  if (row.col === 'done') return m.done ? `Done ${f(m.done)}${tookText(m)}` : null;
  if (m.paused && isPaused(m)) return `${pausedAt(m.paused.at, f)}${waitingFor(m.paused.who) && ` · ${waitingFor(m.paused.who)}`}`;
  if (m.started && m.resumed && m.resumed >= m.started) return `Resumed ${f(m.resumed)} · Started ${f(m.started, true)}`;
  if (m.started) return `Started ${f(m.started)}${m.created ? ` · Created ${f(m.created, true)}` : ''}`;
  return m.created ? `Created ${f(m.created, true)} · ${row.col === 'good' || row.col === 'backlog' || row.col === 'triage' ? 'Not started yet' : ageText(m.created, now)}` : null;
}

export function openLines(row: Timed, f: Fmt = local): string[] {
  const m = row.marks;
  if (!m) return [];
  const all: [string, string][] = m.created ? [[m.created, `Created ${f(m.created)}`]] : [];
  if (m.started) all.push([m.started, `${m.startedBy?.length ? `${m.startedBy.join(', ')} started` : 'Started'} ${f(m.started)}`]);
  const pauses = m.pauses ?? (m.paused ? [{ ...m.paused, resumed: m.resumed }] : []);
  for (const p of pauses) {
    all.push([p.at ?? p.resumed ?? m.started ?? m.created ?? '', `${pausedAt(p.at, f)}${waitingFor(p.who) && ` (${waitingFor(p.who)})`}`]);
    if (p.resumed) all.push([p.resumed, `Resumed ${f(p.resumed)}`]);
  }
  if (m.done) all.push([m.done, `Done ${f(m.done)}`]);
  return all.sort((a, b) => a[0].localeCompare(b[0])).map(([, text]) => text);
}
