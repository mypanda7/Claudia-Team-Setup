import type { Item } from './useChat.ts';

type MessageInfo = Extract<Item, { kind: 'message' }>['m'];
type Quote = NonNullable<MessageInfo['replyTo']>;

export function quoteLook(q: Quote): 'hidden' | 'staff' | 'gone' | 'before' | 'text' {
  if (q.hidden) return 'hidden';
  if (q.deleted) return q.removedByStaff ? 'staff' : 'gone';
  return q.before ? 'before' : 'text';
}

export function withEdited(items: Item[], msgs: MessageInfo[]): Item[] {
  const edited = new Map(msgs.filter((m) => m.editedAt && !m.deleted && m.body != null).map((m) => [m.id, m.body]));
  if (!edited.size) return items;
  const batch = new Set(msgs.map((m) => m.id));
  let changed = false;
  const next = items.map((x) => {
    if (x.kind !== 'message' || x.m.id <= 0 || batch.has(x.m.id)) return x;
    const q = x.m.replyTo;
    if (!q || q.deleted || q.hidden || q.body == null || !edited.has(q.id)) return x;
    if (Boolean(q.before) === (q.body !== edited.get(q.id))) return x;
    changed = true;
    const { before: _was, ...rest } = q;
    return { ...x, m: { ...x.m, replyTo: q.body !== edited.get(q.id) ? { ...rest, before: true as const } : rest } };
  });
  return changed ? next : items;
}
