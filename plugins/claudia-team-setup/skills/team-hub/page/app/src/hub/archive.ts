export type Keep = { mode: 'all' } | { mode: 'days'; days: number } | { mode: 'last'; last: number };
export const DAYS_MAX = 365;
export const LAST_MAX = 1000;
const KEY = 'hub-done-keep';
const whole = (v: unknown, max: number) => (Number.isInteger(v) && (v as number) >= 1 && (v as number) <= max ? (v as number) : null);

export function readKeep(text: string | null): Keep {
  try {
    const got = JSON.parse(text ?? 'null') as { mode?: string; days?: unknown; last?: unknown } | null;
    const days = whole(got?.days, DAYS_MAX);
    const last = whole(got?.last, LAST_MAX);
    if (got?.mode === 'days' && days) return { mode: 'days', days };
    if (got?.mode === 'last' && last) return { mode: 'last', last };
  } catch {
  }
  return { mode: 'all' };
}
export const loadKeep = () => {
  try {
    return readKeep(localStorage.getItem(KEY));
  } catch {
    return readKeep(null);
  }
};
export const saveKeep = (keep: Keep) => {
  try {
    localStorage.setItem(KEY, JSON.stringify(keep));
  } catch {
  }
};
export const validDays = (n: number) => whole(n, DAYS_MAX) !== null;
export const validLast = (n: number) => whole(n, LAST_MAX) !== null;

interface Done { n: string | null; col: string; doneAt?: string; updates?: { at: string }[] }
const DAY = /^\d{4}-\d\d-\d\d/;
const dayOf = (r: Done) => r.doneAt ?? (DAY.exec(r.updates?.at(-1)?.at ?? '')?.[0]);

export function archivedOf(rows: Done[], keep: Keep, today: string) {
  const done = rows.filter((r): r is Done & { n: string } => r.col === 'done' && !!r.n);
  if (keep.mode === 'all') return new Set<string>();
  if (keep.mode === 'days') {
    const cut = new Date(`${today}T00:00:00Z`);
    cut.setUTCDate(cut.getUTCDate() - keep.days);
    const from = cut.toISOString().slice(0, 10);
    return new Set(done.filter((r) => (dayOf(r) ?? today) < from).map((r) => r.n));
  }
  const newest = [...done].sort((a, b) => (dayOf(b) ?? today).localeCompare(dayOf(a) ?? today) || Number(b.n) - Number(a.n));
  return new Set(newest.slice(keep.last).map((r) => r.n));
}
