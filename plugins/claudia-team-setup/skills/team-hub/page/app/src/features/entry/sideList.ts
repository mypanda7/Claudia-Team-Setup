import type { DirectSummary, GroupSummary } from '@app/shared';

export type RoomsState = 'loading' | 'error' | 'empty';
export type Team = 'sales' | 'tech' | 'advisory';
const TEAMS: Team[] = ['sales', 'tech', 'advisory'];
export type Teams<C> = { words: Record<Team, string>; icons: Record<Team, string>; of: (c: C) => Team; top: (c: C) => boolean };
export type Group = 'unread' | 'rooms' | 'contacts' | 'support' | 'requests' | Team;
export type Folds = { unread?: string; rooms?: true; contacts?: true; support?: true; requests?: true; sales?: true; tech?: true; advisory?: true };
export type SideItem<R, C> = { head: Group; open: boolean } | { state: RoomsState } | { room: R; unread: boolean } | { chat: C };

export function newestUnread(unreadAt: ReadonlyMap<number, string>, chats: Pick<DirectSummary, 'unread' | 'lastAt'>[]): string {
  return [...unreadAt.values(), ...chats.filter((c) => c.unread).map((c) => c.lastAt)].reduce((a, b) => (b > a ? b : a), '');
}

export const badge = (n: number): string => (n > 99 ? '99+' : String(n));

export const askOpened = <C extends Pick<DirectSummary, 'unread' | 'count' | 'askOnly'>>(c: C, seen = 1, all = true): C =>
  c.askOnly && all ? { ...c, unread: false } : { ...c, count: Math.max((c.count ?? 0) - seen, 0) };

export function seenAsks<C extends Pick<DirectSummary, 'unread' | 'count' | 'askOnly' | 'familyKey' | 'askKeys'>>(c: C, seen: ReadonlySet<string>): C {
  const keys = [...(c.familyKey != null ? [c.familyKey] : []), ...(c.askKeys ?? [])];
  const n = keys.filter((k) => seen.has(k)).length;
  return n ? askOpened(c, n, n === keys.length) : c;
}

export function withActs<C extends Pick<DirectSummary, 'unread' | 'count' | 'asks' | 'acts' | 'actsCounted' | 'actsOnly'>>(c: C, seen: ReadonlySet<string>): C {
  if (!c.acts) return c;
  const fresh = c.acts.filter((k) => !seen.has(k));
  const count = Math.min(Math.max((c.unread ? (c.count ?? 0) : 0) - (c.actsCounted ?? 0), 0) + fresh.length, 100);
  return { ...c, acts: fresh, count, unread: fresh.length > 0 || (c.unread && !(c.actsOnly && !count)), asks: fresh.some((k) => k.startsWith('kid:')) ? c.asks : undefined };
}

export const votesIn = (chats: Pick<DirectSummary, 'unread' | 'count' | 'acts'>[]): number =>
  chats.reduce((n, c) => n + (c.unread ? (c.acts?.length ?? 0) : 0), 0);

export function openedChat<C extends Pick<DirectSummary, 'unread' | 'count' | 'acts'>>(c: C, seen: ReadonlySet<string>): C {
  const fresh = c.acts?.filter((k) => !seen.has(k)).length;
  return fresh ? { ...c, count: fresh } : { ...c, unread: false };
}

export function waitingElsewhere(roomInvites: number, askKeys: readonly string[], chats: Pick<DirectSummary, 'unread' | 'familyKey' | 'askKeys'>[], seen: ReadonlySet<string>): number {
  const rows = chats.flatMap((c) => [...(c.familyKey != null ? [c.familyKey] : []), ...(c.askKeys ?? [])].flatMap((key) => (seen.has(key) ? [] : [{ key, unread: c.unread }])));
  const shown = new Set(rows.filter((r) => r.unread).map((r) => r.key));
  return roomInvites + new Set([...askKeys.filter((k) => !seen.has(k)), ...rows.map((r) => r.key)]).size - shown.size;
}

export function unreadTotal(
  mine: Pick<GroupSummary, 'id'>[] | null | 'error', unreadAt: ReadonlyMap<number, string>, counts: ReadonlyMap<number, number>,
  chats: Pick<DirectSummary, 'unread' | 'count'>[], actions: ReadonlyMap<number, number> = new Map(),
): number {
  const rooms = Array.isArray(mine) ? mine.filter((r) => unreadAt.has(r.id)) : [];
  return [...rooms.map((r) => (counts.get(r.id) ?? 0) + (actions.get(r.id) ?? 0)), ...chats.map((c) => (c.unread ? (c.count ?? 0) : 0))].reduce((a, b) => a + b, 0);
}

export function sideList<R extends Pick<GroupSummary, 'id'>, C extends Pick<DirectSummary, 'unread' | 'lastAt'> & { state?: string }>(
  mine: R[] | null | 'error', unreadAt: ReadonlyMap<number, string>, chats: C[], keep: (r: R) => boolean = () => true,
  folds: Folds = {}, teams?: Teams<C>,
): SideItem<R, C>[] {
  const state: RoomsState | null = mine === null ? 'loading' : mine === 'error' ? 'error' : mine.length ? null : 'empty';
  const rooms = Array.isArray(mine) ? mine.filter(keep) : [];
  const unread = [
    ...rooms.filter((r) => unreadAt.has(r.id)).map((room) => ({ at: unreadAt.get(room.id)!, item: { room, unread: true } })),
    ...chats.filter((c) => c.unread).map((chat) => ({ at: chat.lastAt, item: { chat } })),
  ].sort((a, b) => (a.at < b.at ? 1 : a.at > b.at ? -1 : 0));
  const read = rooms.filter((r) => !unreadAt.has(r.id));
  const isRoom = (c: C) => (c as { room?: boolean }).room === true;
  const requests = chats.filter((c) => !c.unread && c.state === 'incoming');
  const hubRooms = chats.filter((c) => !c.unread && isRoom(c));
  const isSupport = (c: C) => (c as { support?: { admin?: true } }).support?.admin === true;
  const support = chats.filter((c) => !c.unread && isSupport(c));
  const contacts = chats.filter((c) => !c.unread && c.state !== 'incoming' && !isRoom(c) && !isSupport(c));
  const group = (head: Group, list: C[]) => (list.length ? [{ head, open: !folds[head as Team] }, ...(folds[head as Team] ? [] : list.map((chat) => ({ chat })))] : []);
  const team = (t: Team) => { const all = contacts.filter((c) => teams!.of(c) === t); return [...all.filter(teams!.top), ...all.filter((c) => !teams!.top(c))]; };
  const unreadOpen = folds.unread === undefined || newestUnread(unreadAt, chats) > folds.unread;
  return [
    ...(unread.length ? [{ head: 'unread' as const, open: unreadOpen }, ...(unreadOpen ? unread.map((u) => u.item) : [])] : []),
    ...(read.length || state === 'loading' || state === 'error' ? [{ head: 'rooms' as const, open: !folds.rooms }] : []),
    ...(state ? [{ state }] : []),
    ...(folds.rooms ? [] : read.map((room) => ({ room, unread: false }))),
    ...(hubRooms.length ? [{ head: 'rooms' as const, open: !folds.rooms }, ...(folds.rooms ? [] : hubRooms.map((chat) => ({ chat })))] : []),
    ...(teams ? TEAMS.flatMap((t) => group(t, team(t))) : group('contacts', contacts)),
    ...(chats.some(isSupport) ? [{ head: 'support' as const, open: !folds.support }, ...(folds.support ? [] : support.map((chat) => ({ chat })))] : []),
    ...(requests.length ? [{ head: 'requests' as const, open: !folds.requests }, ...(folds.requests ? [] : requests.map((chat) => ({ chat })))] : []),
  ];
}

export const TOP = 5;
export type More = { more: 'rooms' | 'contacts'; total: number; hidden: number; expanded: boolean };
export function capRows<R, C>(rows: SideItem<R, C>[], expanded: { rooms?: boolean; contacts?: boolean }, current: (x: { room: R } | { chat: C }) => boolean, searching: boolean): (SideItem<R, C> | More)[] {
  if (searching) return rows;
  const out: (SideItem<R, C> | More)[] = [];
  let sec: Group | null = null;
  let seen = 0;
  let shown = 0;
  const flush = () => {
    if ((sec === 'rooms' || sec === 'contacts') && seen > TOP && (seen > shown || expanded[sec])) out.push({ more: sec, total: seen, hidden: seen - shown, expanded: Boolean(expanded[sec]) });
    seen = 0;
    shown = 0;
  };
  for (const x of rows) {
    if ('head' in x) { flush(); sec = x.head; out.push(x); continue; }
    const counted = ('room' in x && !x.unread && sec === 'rooms') || ('chat' in x && sec === 'contacts');
    if (!counted) { out.push(x); continue; }
    seen += 1;
    if (seen <= TOP || expanded[sec as 'rooms' | 'contacts'] || current(x as { room: R } | { chat: C })) (out.push(x), shown += 1);
  }
  flush();
  return out;
}
