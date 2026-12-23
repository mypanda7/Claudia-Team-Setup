export interface Marks { created: string | null; started: string | null; paused: { at: string; why: string } | null; resumed: string | null; done: string | null }
export interface Timed { col: string; marks?: Marks; working?: string[]; assigned?: string[] }
export type Fmt = (at: string, day?: boolean) => string;

export const local: Fmt = (at, day) => new Date(at).toLocaleString(undefined, day ? { day: 'numeric', month: 'short' } : { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

const DAY = 86_400_000;
export function daysBetween(from: string | null | undefined, to: string | null | undefined) {
  const span = from && to ? Date.parse(to) - Date.parse(from) : NaN;
  return Number.isNaN(span) ? null : Math.max(0, Math.round(span / DAY));
}
export const daysText = (n: number) => `${n} ${n === 1 ? 'day' : 'days'}`;

export const isPaused = (m: Marks) => !!m.paused && (!m.resumed || m.resumed < m.paused.at);

const waitingFor = (why: string) => (why.trim() ? `waiting for ${/^owner$/i.test(why.trim()) ? 'you' : why.trim()}` : '');
const tookText = (m: Marks) => { const n = daysBetween(m.created, m.done); return n === null ? '' : ` · took ${n === 0 ? 'under a day' : daysText(n)}`; };

export function cardLine(row: Timed, f: Fmt = local): string | null {
  const m = row.marks;
  if (!m?.created) return null;
  if (row.col === 'done') return m.done ? `Done ${f(m.done)}${tookText(m)}` : null;
  if (m.paused && isPaused(m)) return `Paused ${f(m.paused.at)}${waitingFor(m.paused.why) && ` · ${waitingFor(m.paused.why)}`}`;
  if (m.started && m.resumed && m.resumed >= m.started) return `Resumed ${f(m.resumed)} · Started ${f(m.started, true)}`;
  if (m.started) return `Started ${f(m.started)} · Created ${f(m.created, true)}`;
  return `Created ${f(m.created, true)} · Not started yet`;
}

export function openLines(row: Timed, f: Fmt = local): string[] {
  const m = row.marks;
  if (!m?.created) return [];
  const who = row.working?.[0] ?? row.assigned?.[0];
  const all: [string, string][] = [[m.created, `Created ${f(m.created)}`]];
  if (m.started) all.push([m.started, `${who ? `${who} started` : 'Started'} ${f(m.started)}`]);
  if (m.paused) all.push([m.paused.at, `Paused ${f(m.paused.at)}${waitingFor(m.paused.why) && ` (${waitingFor(m.paused.why)})`}`]);
  if (m.resumed) all.push([m.resumed, `Resumed ${f(m.resumed)}`]);
  if (m.done) all.push([m.done, `Done ${f(m.done)}`]);
  return all.sort((a, b) => a[0].localeCompare(b[0])).map(([, text]) => text);
}
