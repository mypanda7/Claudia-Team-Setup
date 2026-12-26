import type { Item } from './useChat.ts';

export function leaveOut(items: Item[], hidden: ReadonlySet<number>): Item[] {
  if (!hidden.size) return items;
  return items
    .filter((x) => !(x.kind === 'message' && hidden.has(x.m.id)))
    .map((x) => (x.kind === 'message' && x.m.replyTo && hidden.has(x.m.replyTo.id) ? { ...x, m: { ...x.m, replyTo: { ...x.m.replyTo, body: null, deleted: true, removedByStaff: false, hidden: true as const } } } : x));
}

export function canHide(m: { id: number }, o: { hub: boolean; mine: boolean; can: boolean }): boolean {
  return !o.hub && !o.mine && m.id > 0 && o.can;
}

export function canEdit(m: { id: number; body: string | null; deleted: boolean; byStaff?: true; isVoteReply: boolean }, o: { hub: boolean; mine: boolean; can: boolean }): boolean {
  return !o.hub && o.mine && o.can && m.id > 0 && Boolean(m.body) && !m.deleted && !m.byStaff && !m.isVoteReply;
}

export function neighbour(items: Item[], id: number): number | undefined {
  const ids = items.flatMap((x) => (x.kind === 'message' ? [x.m.id] : []));
  const i = ids.indexOf(id);
  return ids[i + 1] ?? ids[i - 1];
}
