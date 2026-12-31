import { useCallback, useEffect, useSyncExternalStore, type RefObject } from 'react';
import { useLocation } from 'react-router';
import type { RoomActivity } from '@app/shared';
import { api } from '../../lib/api';
import { useSession } from '../../lib/sessionContext';
import { chime } from '../../lib/sound';
import { markSeen, onSeen, seenKeys, unseenRooms } from '../../lib/seen';
import { diffActivity } from './activityDiff';
import { bounceSet } from './bounces';

export const ACTIVITY_POLL_MS = 3_000;
const HIDDEN_POLL_MS = 60_000;
const IDLE_MS = 5 * 60_000;
const INPUTS = ['pointerdown', 'keydown', 'wheel', 'touchstart'] as const;
let lastInput = Date.now();
const touched = () => void (lastInput = Date.now());
const shown = () => void (document.hidden || poll());
function watch(on: boolean) {
  const add = on ? addEventListener : removeEventListener;
  for (const e of INPUTS) add(e, touched, { capture: true, passive: true });
  (on ? document.addEventListener : document.removeEventListener).call(document, 'visibilitychange', shown);
}

let latest = new Map<number, number>();
let primed = false;
let openId: number | null = null;
const NONE: ReadonlyMap<number, string> = new Map();
let unread = NONE;
const NO_COUNTS: ReadonlyMap<number, number> = new Map();
let counts = NO_COUNTS;
let actions = NO_COUNTS;
let asks = '';
let account: number | null = null;
let polls = 0;
let version = 0;
let top: number | null = null;
const listeners = new Set<() => void>();
const bounces = bounceSet(() => listeners.forEach((f) => f()));
let timer: ReturnType<typeof setTimeout> | undefined;
let loading: Promise<void> | null = null;

function setUnread(rooms: Iterable<[number, string]>) {
  const next = new Map([...rooms].filter(([id]) => id !== openId || actions.has(id)));
  if (next.size !== unread.size || [...next.keys()].some((id) => !unread.has(id))) (version++, (top = null));
  else if ([...next].every(([id, at]) => unread.get(id) === at)) return;
  unread = next;
}

function setCounts(rooms: RoomActivity[]) {
  const next = new Map(rooms.flatMap((r) => (r.count && r.id !== openId ? [[r.id, r.count] as const] : [])));
  if (next.size !== counts.size || [...next].some(([id, n]) => counts.get(id) !== n)) counts = next;
}

function setActions(rooms: RoomActivity[]) {
  const next = new Map(rooms.flatMap((r) => (r.actions ? [[r.id, r.actions] as const] : [])));
  if (next.size !== actions.size || [...next].some(([id, n]) => actions.get(id) !== n)) actions = next;
}

export function useCardSeen(card: RefObject<Element | null>, what: string) {
  useEffect(() => {
    if (!card.current) return;
    let inView = false;
    const tell = () => void (inView && !document.hidden && account != null && markSeen(account, [what]));
    const watcher = new IntersectionObserver((e) => ((inView = e.at(-1)!.intersectionRatio > 0.2), tell()), { threshold: 0.25 });
    watcher.observe(card.current);
    document.addEventListener('visibilitychange', tell);
    return () => (watcher.disconnect(), document.removeEventListener('visibilitychange', tell));
  }, [card, what]);
}

let lastRooms: RoomActivity[] = [];
function apply() {
  if (account == null) return;
  const rooms = unseenRooms(lastRooms, seenKeys(account));
  setActions(rooms);
  setUnread(rooms.map((x) => [x.id, x.at]));
}
onSeen(() => (apply(), listeners.forEach((f) => f())));
const readRoom = (id: number) => void (lastRooms = lastRooms.map((r) => (r.id === id ? { ...r, latest: 0 } : r)));

function setAsks(ids: number[] = []) {
  const next = [...ids].sort((a, b) => a - b).join();
  if (next !== asks) (version++, (asks = next));
}

function poll(): Promise<void> {
  loading ??= (async () => {
    const who = account;
    try {
      const active = !document.hidden && Date.now() - lastInput < IDLE_MS ? 1 : 0;
      const r = await api.get<{ rooms: RoomActivity[]; asks?: number[] }>(`/api/groups/mine/activity?active=${active}`);
      const d = diffActivity(primed ? latest : null, r.rooms, openId);
      latest = d.next;
      if (who === account) ((lastRooms = r.rooms), apply(), setCounts(r.rooms), setAsks(r.asks));
      d.pulsed.forEach(bounces.start);
      if (d.pulsed.length) (chime(), dispatchEvent(new Event('pc-news')));
      primed = listeners.size > 0;
    } catch {
      primed = false;
    }
    polls++;
    listeners.forEach((f) => f());
    clearTimeout(timer);
    timer = listeners.size ? setTimeout(() => void poll(), document.hidden ? HIDDEN_POLL_MS : ACTIVITY_POLL_MS) : undefined;
    loading = null;
  })();
  return loading;
}

function subscribe(f: () => void, user: number) {
  if (account !== user) (account = user), (unread = NONE), (counts = NO_COUNTS), (actions = NO_COUNTS), (asks = ''), (lastRooms = []);
  if (!listeners.size) (lastInput = Date.now()), watch(true);
  listeners.add(f);
  return () => {
    listeners.delete(f);
    if (!listeners.size) watch(false), (latest = new Map()), bounces.clear(), (primed = false), clearTimeout(timer);
  };
}

export function useRoomBounce(id: number | null): boolean {
  const { me, termsAsk } = useSession();
  const loc = useLocation();
  const on = me != null && id != null && !termsAsk;
  const sub = useCallback((f: () => void) => (on ? subscribe(f, me.id) : () => undefined), [on, me?.id]);
  const snap = useSyncExternalStore(sub, () => on && bounces.has(id));
  useEffect(() => {
    if (on) void poll();
  }, [on, me?.id, loc.pathname]);
  return snap;
}

export const useActivityFeed = () => void useRoomBounce(0);

export function useUnreadRooms() {
  const { me, termsAsk } = useSession();
  const id = termsAsk ? null : (me?.id ?? null);
  const sub = useCallback((f: () => void) => (id == null ? () => undefined : subscribe(f, id)), [id]);
  return {
    unreadAt: useSyncExternalStore(sub, () => (id != null && account === id ? unread : NONE)),
    counts: useSyncExternalStore(sub, () => (id != null && account === id ? counts : NO_COUNTS)),
    actions: useSyncExternalStore(sub, () => (id != null && account === id ? actions : NO_COUNTS)),
    version: useSyncExternalStore(sub, () => version),
  };
}

export function usePolls(on: boolean): number {
  const { me } = useSession();
  const id = me?.id ?? null;
  const sub = useCallback((f: () => void) => (on && id != null ? subscribe(f, id) : () => undefined), [on, id]);
  return useSyncExternalStore(sub, () => (on ? polls : 0));
}

export function roomMoved(id: number) {
  if (top === id) return;
  top = id;
  version++;
  listeners.forEach((f) => f());
}

export function mineChanged() {
  version++;
  listeners.forEach((f) => f());
}

export function bounceRoom(id: number) {
  bounces.start(id);
  listeners.forEach((f) => f());
}

export function useOpenRoom(id: number | null) {
  useEffect(() => {
    if (id == null) return;
    openId = id;
    top = null;
    readRoom(id);
    if (counts.has(id)) (counts = new Map(counts)).delete(id);
    apply();
    setUnread(unread);
    listeners.forEach((f) => f());
    return () => (readRoom(id), void (openId === id && (openId = null)));
  }, [id]);
}
