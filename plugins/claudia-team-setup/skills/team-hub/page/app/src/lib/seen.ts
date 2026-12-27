import type { RoomActivity } from '@app/shared';

const key = (me: number) => `pc-seen-${me}`;
const listeners = new Set<() => void>();
let version = 0;

export function seenKeys(me: number): ReadonlySet<string> {
  try {
    return new Set(JSON.parse(localStorage.getItem(key(me)) ?? '[]') as string[]);
  } catch {
    return new Set();
  }
}
export function markSeen(me: number, keys: readonly string[]): void {
  const had = seenKeys(me);
  const fresh = keys.filter((k) => !had.has(k));
  if (!fresh.length) return;
  try {
    localStorage.setItem(key(me), JSON.stringify([...had, ...fresh].slice(-500)));
  } catch {
    return;
  }
  version++;
  listeners.forEach((f) => f());
}
export const onSeen = (f: () => void) => (listeners.add(f), () => void listeners.delete(f));
export const seenVersion = () => version;

const cardOf = (act: string) => act.split(':', 2).join(':');

export function unseenRooms(rooms: RoomActivity[], seen: ReadonlySet<string>): RoomActivity[] {
  return rooms.flatMap((r) => {
    if (!r.acts) return r.latest || r.actions ? [r] : [];
    const actions = r.acts.filter((k) => !seen.has(cardOf(k))).length;
    return actions || r.latest ? [{ ...r, actions }] : [];
  });
}
