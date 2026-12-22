import type { RoomActivity } from '@app/shared';

export function diffActivity(prev: ReadonlyMap<number, number> | null, rooms: Pick<RoomActivity, 'id' | 'latest'>[], openId: number | null) {
  const next = new Map<number, number>();
  const pulsed: number[] = [];
  for (const r of rooms) {
    next.set(r.id, r.latest);
    if (prev && r.id !== openId && r.latest > (prev.get(r.id) ?? 0)) pulsed.push(r.id);
  }
  return { next, pulsed };
}
