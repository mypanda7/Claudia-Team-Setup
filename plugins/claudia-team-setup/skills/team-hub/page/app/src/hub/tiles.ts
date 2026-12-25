import { daysBetween, daysText, spanBetween, local, type Fmt, type Marks } from './marks.ts';
import { UNASSIGNED, isHeld } from './filters.ts';

export interface Item { id: string; row: { n: string | null; piece: string; col: string; tags: string[]; assigned?: string[]; working?: string[]; heldForPush?: boolean; marks?: Marks } }
export interface BoardTile { title: string; number?: string; note?: string; rows?: { label: string; value?: string | number; go?: () => void }[]; empty?: string }

const name = ({ row }: Item) => `${row.n ? `#${row.n} ` : ''}${row.piece}`;
const agentsOf = ({ row }: Item) => [...new Set([...(row.assigned ?? []), ...(row.working ?? [])])];

const unknown = (items: Item[], kind: (r: Item['row']) => boolean) => items.some((i) => kind(i.row));

export function oldestOpen(items: Item[], now: string) {
  let best: { item: Item; days: number; span: number } | undefined;
  for (const item of items) {
    const span = item.row.col === 'done' ? null : spanBetween(item.row.marks?.created, now);
    if (span !== null && (!best || span > best.span)) best = { item, days: daysBetween(item.row.marks?.created, now)!, span };
  }
  return best;
}

export function longestFinish(items: Item[]) {
  let best: { item: Item; days: number; span: number } | undefined;
  for (const item of items) {
    const span = item.row.col === 'done' ? spanBetween(item.row.marks?.created, item.row.marks?.done) : null;
    if (span !== null && (!best || span > best.span)) best = { item, days: daysBetween(item.row.marks?.created, item.row.marks?.done)!, span };
  }
  return best;
}

export function heldPerAgent(items: Item[], known: string[] = []): [string, number][] {
  const agents = [...new Set([...known, ...items.flatMap(agentsOf)])].sort();
  const held = items.filter(({ row }) => row.col !== 'done' && isHeld(row));
  return [...agents, UNASSIGNED].map((a): [string, number] => [a, held.filter((i) => (a === UNASSIGNED ? agentsOf(i).length === 0 : agentsOf(i).includes(a))).length]);
}

export function boardTiles(items: Item[], open: (id: string) => void, now: string, f: Fmt = local, known: string[] = []): BoardTile[] {
  const old = oldestOpen(items, now);
  const long = longestFinish(items);
  return [
    {
      title: 'Oldest open task', number: old ? daysText(old.days) : unknown(items, (r) => r.col !== 'done') ? '—' : '0 days', note: old ? `Created ${f(old.item.row.marks!.created!, true)}` : unknown(items, (r) => r.col !== 'done') ? undefined : 'No open tasks.',
      rows: old ? [{ label: name(old.item), go: () => open(old.item.id) }] : [],
    },
    {
      title: 'Longest time to finish a task', number: long ? daysText(long.days) : unknown(items, (r) => r.col === 'done') ? '—' : '0 days', note: long ? `Created ${f(long.item.row.marks!.created!, true)}, done ${f(long.item.row.marks!.done!, true)}` : unknown(items, (r) => r.col === 'done') ? undefined : 'All quiet here. Finished tasks land here ✨',
      rows: long ? [{ label: name(long.item), go: () => open(long.item.id) }] : [],
    },
    { title: 'Held tasks per agent', rows: heldPerAgent(items, known).map(([label, value]) => ({ label, value })) },
  ];
}
