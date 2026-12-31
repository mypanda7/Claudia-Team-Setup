import type { ChatEvent } from '@app/shared';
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

export function systemItem(e: ChatEvent): Extract<Item, { kind: 'system' }> {
  const p = e.payload as { key: string; vars?: Record<string, string> };
  return { kind: 'system', at: e.createdAt, id: `e${e.id}`, key: p.key, vars: p.vars ?? {}, ...(e.from === 'muted' ? { quiet: true } : {}) };
}

export function placeLines(items: Item[], lines: ChatEvent[] = [], hasOlder: boolean): Item[] {
  const ids = new Set(lines.map((e) => `e${e.id}`));
  const list = items.filter((x) => !(x.kind === 'system' && ids.has(x.id)));
  const oldest = list.find((x): x is Message => x.kind === 'message' && x.m.id > 0)?.m.createdAt;
  return lines
    .filter((e) => !(hasOlder && oldest && Date.parse(e.createdAt) <= Date.parse(oldest)))
    .reduce((out, e) => withLine<Item>(out, systemItem(e), e.createdAt, (x) => (x.kind === 'message' ? x.m.createdAt : undefined)), list);
}

export const unsentQuotes = (items: Item[], page: Info[]): Item[] => items.map((x) => (x.kind === 'message' && x.pending ? { ...x, m: freshQuote(x.m, page) } : x));

function freshQuote(m: Info, page: Info[]): Info {
  const q = m.replyTo;
  if (!q) return m;
  const now = page.find((p) => p.id === q.id);
  if (!now) return { ...m, replyTo: null };
  return now.deleted ? { ...m, replyTo: { ...q, body: null, deleted: true } } : m;
}
