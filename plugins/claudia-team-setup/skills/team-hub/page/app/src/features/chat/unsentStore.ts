import type { Item } from './useChat.ts';

export type Failed = Extract<Item, { kind: 'message' }>;
export type SendWhy = 'offline' | 'fast' | 'lost';

export const whyFailed = (status?: number): SendWhy | undefined => (status === 0 ? 'offline' : status === 429 ? 'fast' : undefined);

const chats = new Map<string, Map<string, Failed>>();
const subs = new Set<() => void>();
const at = (me: number, chat: number) => `pc-draft:${me}:unsent:${chat}`;
const lasts = () => typeof __HUB__ !== 'undefined' && __HUB__;
const sending = new Map<string, Map<string, Failed>>();
const unquoted = (x: Failed): Failed => ({
  ...x,
  m: { ...x.m, replyTo: null },
  ...(x.draft && { draft: { ...x.draft, replyTo: null, ...(x.draft.replyTo && { lost: true }) } }),
});

function rowsAt(k: string): Map<string, Failed> {
  let rows = chats.get(k);
  if (!rows) {
    let stored: Failed[] = [];
    try {
      if (lasts()) stored = (JSON.parse(sessionStorage.getItem(k) ?? '[]') as Failed[])
        .map(unquoted)
        .map((x) => (x.draft?.lost ? { ...x, why: 'lost' as const } : x));
    } catch {   }
    chats.set(k, (rows = new Map(stored.map((x) => [x.clientId!, x]))));
  }
  return rows;
}
function save(k: string): void {
  if (!lasts()) return;
  const rows = [...rowsAt(k).values(), ...(sending.get(k)?.values() ?? [])];
  try {
    if (rows.length) sessionStorage.setItem(k, JSON.stringify(rows.map(unquoted)));
    else sessionStorage.removeItem(k);
  } catch {   }
}

export const failedIn = (me: number, chat: number): Failed[] => [...rowsAt(at(me, chat)).values()];
export function keepSending(me: number, chat: number, row: Failed): void {
  if (!lasts()) return;
  const k = at(me, chat);
  sending.set(k, (sending.get(k) ?? new Map<string, Failed>()).set(row.clientId!, row));
  save(k);
}
export function keepFailed(me: number, chat: number, row: Failed): void {
  sending.get(at(me, chat))?.delete(row.clientId!);
  rowsAt(at(me, chat)).set(row.clientId!, row);
  save(at(me, chat));
  subs.forEach((f) => f());
}
export function forgetFailed(me: number, chat: number, clientId: string): void {
  const k = at(me, chat);
  const onItsWay = sending.get(k)?.delete(clientId);
  if (rowsAt(k).delete(clientId) || onItsWay) save(k);
}
export function wipeChat(me: number, chat: number): void {
  rowsAt(at(me, chat)).clear();
  save(at(me, chat));
}
export function wipeFailed(): void {
  for (const k of [...chats.keys()]) {
    sending.delete(k);
    chats.set(k, new Map());
    save(k);
    chats.delete(k);
  }
}
export const onFailed = (f: () => void) => (subs.add(f), () => void subs.delete(f));
