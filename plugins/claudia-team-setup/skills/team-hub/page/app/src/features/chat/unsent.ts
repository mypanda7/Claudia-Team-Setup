import { withLine } from '@app/shared';
import type { Item } from './useChat.ts';

type Message = Extract<Item, { kind: 'message' }>;
type Info = Message['m'];

export function keepUnsent(prev: Item[], page: Info[]): Item[] {
  const unsent = prev.filter((x): x is Message => x.kind === 'message' && Boolean(x.pending));
  const arrived = new Set(page.flatMap((m) => m.clientId ?? []));
  const kept = unsent.filter((x) => x.pending === 'sending' || !arrived.has(x.clientId!));
  const sending = new Set(kept.map((x) => x.clientId));
  let out: Item[] = page.filter((m) => !m.clientId || !sending.has(m.clientId)).map((m) => ({ kind: 'message', m }));
  for (const x of kept) {
    const above = new Set(prev.slice(0, prev.indexOf(x)).flatMap((p) => (p.kind === 'message' ? [p.m.id] : [])));
    const floor = out.reduce((n, o, i) => (o.kind === 'message' && above.has(o.m.id) ? i + 1 : n), 0);
    out = [...out.slice(0, floor), ...withLine<Item>(out.slice(floor), { ...x, m: freshQuote(x.m, page) }, x.m.createdAt, (o) => (o.kind === 'message' ? o.m.createdAt : undefined))];
  }
  return out;
}

export const unsentQuotes = (items: Item[], page: Info[]): Item[] => items.map((x) => (x.kind === 'message' && x.pending ? { ...x, m: freshQuote(x.m, page) } : x));

function freshQuote(m: Info, page: Info[]): Info {
  const q = m.replyTo;
  if (!q) return m;
  const now = page.find((p) => p.id === q.id);
  if (!now) return { ...m, replyTo: null };
  return now.deleted ? { ...m, replyTo: { ...q, body: null, deleted: true } } : m;
}
