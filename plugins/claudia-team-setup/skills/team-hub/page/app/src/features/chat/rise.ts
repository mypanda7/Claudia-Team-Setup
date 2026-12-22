import type { Item } from './useChat';

type Count = { v: number; n: number };
export interface RiseState { started: boolean; extrasStarted: boolean; seen: Set<string | number>; risen: Set<string | number>; counts: Map<string | number, Map<string, Count>> }
export const riseState = (): RiseState => ({ started: false, extrasStarted: false, seen: new Set(), risen: new Set(), counts: new Map() });
export const rowKey = (x: Item): string | number => (x.kind === 'message' ? x.clientId ?? x.m.id : x.id);

export function riseKeys(items: Item[], st: RiseState, ready: boolean, synced = true, extra: string[] = []): Set<string | number> {
  if (!synced || !st.extrasStarted) {
    for (const k of extra) st.seen.add(k);
    st.extrasStarted = synced && ready;
  }
  if (!ready) {
    st.started = false;
    st.extrasStarted = false;
    st.seen.clear();
    st.risen.clear();
    st.counts.clear();
    return st.risen;
  }
  if (!st.started) {
    st.started = true;
    for (const x of items) st.seen.add(rowKey(x));
    for (const k of extra) st.seen.add(k);
    return st.risen;
  }
  let last = -1;
  items.forEach((x, i) => st.seen.has(rowKey(x)) && (last = i));
  items.forEach((x, i) => {
    const k = rowKey(x);
    if (st.seen.has(k)) return;
    st.seen.add(k);
    if (i > last) st.risen.add(k);
  });
  for (const k of extra) if (!st.seen.has(k)) (st.seen.add(k), st.risen.add(k));
  return st.risen;
}

export function bumps(st: RiseState, id: string | number, values: Record<string, number>, still = false): Record<string, number> {
  const old = st.counts.get(id);
  const next = new Map<string, Count>();
  const out: Record<string, number> = {};
  for (const [name, v] of Object.entries(values)) {
    const o = old?.get(name);
    const n = !old ? 0 : !o ? (still ? 0 : 3) : v > o.v && !still ? (o.n === 1 ? 2 : 1) : o.n;
    next.set(name, { v, n });
    out[name] = n;
  }
  st.counts.set(id, next);
  return out;
}
