import { useCallback, useEffect, useRef, useState } from 'react';
import type { ChatEvent, ChildRequestCard, GroupDetail, HistoryCheckResponse, JoinRequestInfo, MessageInfo, RoomEditInfo, SyncResponse, UserStatus, VoteInfo } from '@app/shared';
import { messageCode, withLine } from '@app/shared';
import { acceptedKey } from './inviteText';
import { setMine } from './myReaction';
import { leaveOut } from './hides';
import { withEdited } from './edits';
import { reconcilePlan } from './reconcile';
import { keepUnsent, placeLines, systemItem, unsentQuotes } from './unsent';
import { failedIn, forgetFailed, keepFailed, keepSending, onFailed, whyFailed, type SendWhy } from './unsentStore';
import { tapMissed } from './gone';
import { knownEmpty } from './knownEmpty';
import { api, API_BASE, ApiError, uuid } from '../../lib/api';
import { dropSaved, readSaved, saveSoon, type SavedChat } from '../../lib/savedChats';
import { useSession } from '../../lib/sessionContext';
import { chime, othersActivity } from '../../lib/sound';
import { bounceRoom, roomMoved } from '../entry/roomActivity';
import { bounceDirect, useOpenDirect } from '../entry/Shell';

export type Item =
  | { kind: 'message'; m: MessageInfo; pending?: 'sending' | 'failed'; switched?: boolean; why?: SendWhy; clientId?: string; draft?: Draft }
  | { kind: 'system'; id: string; key: string; vars: Record<string, string>; at?: string; quiet?: boolean };

export interface Draft {
  body?: string;
  replyTo?: MessageInfo | null;
  gif?: { url: string; source: 'giphy' | 'tenor'; alt?: string };
  previewUrl?: string;
  previewSize?: { width?: number; height?: number };
  voteReply?: boolean;
  as?: 'real' | 'anon';
  lost?: boolean;
}

const quoteDeleted = (m: MessageInfo): MessageInfo => (m.replyTo ? { ...m, replyTo: { ...m.replyTo, body: null, deleted: true } } : m);

export function mergeItems(prev: Item[], msgs: MessageInfo[], hasOlder: boolean): Item[] {
  const replaced = new Set(msgs.flatMap((m) => (m as { replaces?: number[] }).replaces ?? []));
  const next = prev.filter((x) => !(x.kind === 'message' && replaced.has(x.m.id)));
  const loaded = prev.flatMap((x) => (x.kind === 'message' && x.m.id > 0 ? [x.m.id] : []));
  const oldest = loaded.length ? Math.min(...loaded) : 0;
  for (const m of msgs) {
    const i = next.findIndex((x) => x.kind === 'message' && (x.m.id === m.id || Boolean(x.pending && m.clientId && x.clientId === m.clientId)));
    const at = next[i];
    if (at?.kind === 'message') next[i] = at.pending ? { kind: 'message', m, clientId: at.clientId } : { ...at, m };
    else if (!(hasOlder && m.id < oldest)) next.push({ kind: 'message', m });
  }
  const gone = new Set(msgs.filter((m) => m.deleted).map((m) => m.id));
  return withEdited(gone.size ? next.map((x) => (x.kind === 'message' && x.m.replyTo && gone.has(x.m.replyTo.id) ? { ...x, m: quoteDeleted(x.m) } : x)) : next, msgs);
}

const msgIds = (list: Item[]) => list.flatMap((x) => (x.kind === 'message' && x.m.id > 0 ? [x.m.id] : []));

type History = { messages: MessageInfo[]; lines?: ChatEvent[]; cursor: number; more?: boolean };

const savedCode = (m: MessageInfo) =>
  messageCode(JSON.parse(JSON.stringify(m), (_, v: unknown) => {
    const path = typeof v === 'string' && API_BASE && v.startsWith(`${API_BASE}/api/`) ? v.slice(API_BASE.length) : v;
    return typeof path === 'string' && path.startsWith('/api/') ? path.replace(/[?&]ads=1$/, '') : v;
  }) as MessageInfo);

async function checkSaved(groupId: number, saved: SavedChat): Promise<History> {
  const url = `/api/groups/${groupId}/history`;
  try {
    const r = await api.post<HistoryCheckResponse>(url, { limit: 45, have: saved.messages.map((m) => [m.id, savedCode(m)]) });
    const known = new Map([...saved.messages, ...r.messages].map((m) => [m.id, m]));
    return { ...r, messages: r.ids.map((id) => known.get(id)!) };
  } catch (e) {
    if (e instanceof ApiError && e.status === 0) throw e;
    return api.get<History>(`${url}?limit=50`);
  }
}

const BLINK_MS = 2000;
const POLL_MS = 2500;
const HIDDEN_POLL_MS = 10000;

const withFailed = (list: Item[], me: number, chat: number): Item[] => {
  const have = new Set(list.flatMap((x) => (x.kind === 'message' ? [x.clientId, x.m.clientId] : [])));
  return failedIn(me, chat).filter((x) => !have.has(x.clientId)).reduce((to, x) => withLine<Item>(to, x, x.m.createdAt, (o) => (o.kind === 'message' ? o.m.createdAt : undefined)), list);
};

export function useChat(groupId: number, meId: number | undefined, direct?: () => Promise<void>) {
  const [detail, setDetail] = useState<(GroupDetail & { deleted: boolean; removed: boolean }) | null>(null);
  const [detailFailed, setDetailFailed] = useState(false);
  const [notFound, setNotFound] = useState(false);
  const shownAnon = useRef<boolean | null>(null);
  shownAnon.current = detail ? Boolean(detail.anon) : null;
  const [items, setItems] = useState<Item[]>([]);
  const [hiddenIds, setHiddenIds] = useState<ReadonlySet<number>>(new Set());
  const reloadRef = useRef<(() => Promise<void>) | null>(null);
  const itemsRef = useRef<Item[]>([]);
  itemsRef.current = items;
  const [olderBusy, setOlderBusy] = useState(false);
  const [tries, setTries] = useState(0);
  const [ready, setReady] = useState(false);
  const [roomRev, setRoomRev] = useState(0);
  const [synced, setSynced] = useState(false);
  const [vote, setVote] = useState<VoteInfo | null>(null);
  const [edit, setEdit] = useState<RoomEditInfo | null>(null);
  const [background, setBackground] = useState<string | null>(null);
  const [deletion, setDeletion] = useState<{ endsAt: string } | null>(null);
  const [deletedByVote, setDeletedByVote] = useState(false);
  const [requests, setRequests] = useState<JoinRequestInfo[]>([]);
  const [childRequests, setChildRequests] = useState<ChildRequestCard[]>([]);
  const [counts, setCounts] = useState({ members: 0, online: 0 });
  const [statuses, setStatuses] = useState<ReadonlyMap<number, UserStatus>>(new Map());
  const [reads, setReads] = useState<ReadonlyMap<number, number>>(new Map());
  const [typers, setTypers] = useState<ReadonlySet<number>>(new Set());
  const atEnd = useRef(true);
  const [myState, setMyState] = useState<SyncResponse['myState'] | 'loading'>('loading');
  const [myRequest, setMyRequest] = useState<SyncResponse['myRequest']>(null);
  const [myRemoval, setMyRemoval] = useState<SyncResponse['myRemoval']>();
  const [canJoin, setCanJoin] = useState(false);
  const [joinAs, setJoinAs] = useState<SyncResponse['joinAs']>();
  const [retryAt, setRetryAt] = useState<string | null>(null);
  const [parentNeeded, setParentNeeded] = useState(false);
  const [joinAgain, setJoinAgain] = useState<SyncResponse['joinAgain']>();
  const [offline, setOffline] = useState(false);
  const [hasOlder, setHasOlderState] = useState(true);
  const older = useRef(true);
  const setHasOlder = useCallback((v: boolean) => {
    older.current = v;
    setHasOlderState(v);
  }, []);
  const asked = useRef(15);
  const olderRun = useRef<Promise<void> | null>(null);
  const olderFailed = useRef(false);
  const [olderRound, setOlderRound] = useState(0);
  const [lastVoteResult, setLastVoteResult] = useState<{ outcome: string; targetUserId: number } | null>(null);
  const [cancelledRequests, setCancelledRequests] = useState<{ id: number; handle: string }[]>([]);
  const cursor = useRef<number | null>(null);
  const started = useRef(false);
  const checkedAt = useRef(0);
  const { refresh } = useSession();
  useOpenDirect(direct ? groupId : null);
  const live = useRef(false);
  const quiet = useRef<Set<string>>(new Set());

  const visit = useRef<{ id: number; me?: number }>({ id: groupId });
  if (visit.current.id !== groupId) visit.current = { id: groupId };
  const sameVisit = useCallback(() => {
    const at = visit.current;
    return () => at.id === groupId && visit.current === at;
  }, [groupId]);

  const mergeMessages = useCallback((msgs: MessageInfo[]) => {
    if (!msgs.length) return;
    setItems((prev) => mergeItems(prev, msgs, older.current));
  }, []);

  const markMine = useCallback((messageId: number, emoji: string, on: boolean) => {
    setItems((prev) => prev.map((x) => (x.kind === 'message' && x.m.id === messageId ? { ...x, m: { ...x.m, reactions: setMine(x.m.reactions, emoji, on) } } : x)));
  }, []);

  const applyEvents = useCallback((events: ChatEvent[]) => {
    const sys: { line: Extract<Item, { kind: 'system' }>; at: string }[] = [];
    for (const e of events) {
      if (e.type === 'system') sys.push({ at: e.createdAt, line: systemItem(e) });
      if (e.type === 'age_changed') sys.push({ at: e.createdAt, line: { kind: 'system', at: e.createdAt, id: `e${e.id}`, key: direct ? 'ageChangedChat' : 'ageChangedRoom', vars: { handle: String((e.payload as { handle?: string }).handle ?? '') } } });
      if (e.type === 'accepted') sys.push({ at: e.createdAt, line: { kind: 'system', at: e.createdAt, id: `e${e.id}`, key: acceptedKey(e.payload as { invited?: unknown }), vars: { handle: String((e.payload as { handle?: string }).handle ?? '') } } });
      if ((e.payload as { decided?: string } | null)?.decided === 'staff') sys.push({ at: e.createdAt, line: { kind: 'system', at: e.createdAt, id: `d${e.id}`, key: 'decidedByStaff', vars: {} } });
      if (e.type === 'hidden') {
        const p = e.payload as { messageId: number; on: boolean };
        setHiddenIds((s) => { const n = new Set(s); if (p.on) n.add(p.messageId); else n.delete(p.messageId); return n; });
        if (!p.on) void reloadRef.current?.();
      }
      if (e.type === 'vote_closed') setLastVoteResult(e.payload as { outcome: string; targetUserId: number });
      if (e.type === 'request_cancelled') setCancelledRequests((c) => (c.some((x) => x.id === e.id) ? c : [...c, { id: e.id, handle: String((e.payload as { handle: string }).handle) }]));
    }
    const sentAt = (x: Item) => (x.kind === 'message' && x.m.id > 0 ? x.m.createdAt : undefined);
    if (sys.length) setItems((prev) => sys.reduce((list, s) => (list.some((x) => x.kind === 'system' && x.id === s.line.id) ? list : withLine<Item>(list, s.line, s.at, sentAt)), prev));
  }, [direct]);

  const loadDetail = useCallback(async () => {
    if (direct) return direct();
    const open = sameVisit();
    try {
      const g = await api.get<GroupDetail & { deleted: boolean; removed: boolean }>(`/api/groups/${groupId}`);
      if (open()) (setDetail(g), setDetailFailed(false));
    } catch (e) {
      if (open()) setDetailFailed(true);
      if (open() && e instanceof ApiError && e.status === 404) (setNotFound(true), void dropSaved(groupId));
    }
  }, [groupId, direct, sameVisit]);

  const reloadHistory = useCallback(async () => {
    const open = sameVisit();
    try {
      const h = await api.get<{ messages: MessageInfo[]; lines?: ChatEvent[]; cursor: number; more?: boolean }>(`/api/groups/${groupId}/history`);
      if (!open()) return;
      const more = h.more ?? h.messages.length === 50;
      asked.current = 50;
      setItems((prev) => placeLines(keepUnsent(prev, h.messages), h.lines, more));
      setHasOlder(more);
      cursor.current = h.cursor;
    } catch {
    }
  }, [groupId, setHasOlder, sameVisit]);

  const latestRoom = useCallback(async () => {
    const open = sameVisit();
    const noted = new Set(msgIds(itemsRef.current));
    try {
      const h = await api.get<{ messages: MessageInfo[]; cursor: number; more?: boolean }>(`/api/groups/${groupId}/history`);
      if (!open()) return;
      const plan = reconcilePlan(msgIds(itemsRef.current), noted, h.messages, older.current);
      if (plan.reload) return void reloadHistory();
      const drop = new Set(plan.drop), put = h.messages.filter((m) => plan.put.includes(m.id));
      if (drop.size || put.length || itemsRef.current.some((x) => x.kind === 'message' && x.pending)) setItems((prev) => mergeItems(unsentQuotes(prev.filter((x) => !(x.kind === 'message' && drop.has(x.m.id))), h.messages), put, false));
    } catch {
    }
  }, [groupId, reloadHistory, sameVisit]);

  const typedAt = useRef(0);
  const [typing, setTyping] = useState(false);
  const noteTyping = useCallback(() => {
    const fresh = Date.now() - typedAt.current > 2500;
    typedAt.current = Date.now();
    if (fresh && document.visibilityState === 'visible') void syncRef.current?.();
  }, []);
  const stopTyping = useCallback(() => { typedAt.current = 0; }, []);
  const syncRef = useRef<(() => Promise<void>) | null>(null);
  const asking = useRef(false);
  const goneAsked = useRef(false);
  const sync = useCallback(async () => {
    const open = sameVisit();
    if (!open() || (!started.current && cursor.current === null)) return;
    try {
      const qs = [cursor.current === null ? '' : `after=${cursor.current}`, Date.now() - typedAt.current < 2500 ? 'typing=1' : '', document.visibilityState === 'visible' && document.hasFocus() ? 'seen=1' : '', !__HUB__ && document.visibilityState === 'visible' && document.hasFocus() && atEnd.current ? 'read=1' : '', Date.now() - typedAt.current < 2500 ? `typed=${Date.now() - typedAt.current}` : ''].filter(Boolean).join('&');
      const r = await api.get<SyncResponse>(`/api/groups/${groupId}/sync${qs && `?${qs}`}`);
      if (!open()) return;
      setOffline(false);
      goneAsked.current = false;
      setMyState(r.myState);
      if (r.deletedByVote) setDeletedByVote(true);
      setMyRequest(r.myRequest);
      asking.current = r.myRequest?.state === 'pending';
      setMyRemoval(r.myRemoval);
      setCanJoin(Boolean(r.canJoin));
      setJoinAs(r.joinAs);
      setRetryAt(r.retryAt ?? null);
      setJoinAgain(r.joinAgain);
      setParentNeeded(Boolean(r.parentNeeded));
      if (r.myState !== 'member') return void ((checkedAt.current = 0), dropSaved(groupId));
      checkedAt.current = Date.now();
      if (olderFailed.current) (olderFailed.current = false, setOlderRound((n) => n + 1));
      cursor.current = r.lastEventId;
      setTyping(Boolean(r.typing));
      if (live.current && othersActivity(r.events)) (chime(), (direct ? bounceDirect : bounceRoom)(groupId));
      if (live.current && !direct && r.events.some((e) => e.type === 'message')) roomMoved(groupId);
      live.current = true;
      const q = new Set<string>(), loud = new Set<string>();
      for (const e of r.events) {
        const p = e.payload as { messageId?: number; voteId?: number; requestId?: number; editId?: number };
        const k = e.type === 'reaction' ? `m${p.messageId}` : e.type === 'ballot' ? `vote:${p.voteId}` : e.type === 'request_yes' ? `req:${p.requestId}` : e.type === 'edit_ballot' ? `edit:${p.editId}` : null;
        if (k) (e.from === 'muted' ? q : loud).add(k);
      }
      quiet.current = new Set([...q].filter((k) => !loud.has(k)));
      mergeMessages(r.messages);
      applyEvents(r.events);
      const switched = !direct && shownAnon.current != null && Boolean(r.anon) !== shownAnon.current;
      const roomEvent = r.events.some((e) => e.type === 'room');
      if (switched || roomEvent || (!direct && r.events.some((e) => e.type === 'system'))) setRoomRev((n) => n + 1);
      if (switched || roomEvent) void loadDetail();
      if (roomEvent && !direct) void latestRoom();
      setVote(r.vote);
      setEdit(r.edit);
      setBackground(r.background ?? null);
      setDeletion(r.deletion ?? null);
      setRequests(r.requests);
      setChildRequests(r.childRequests ?? []);
      setCounts({ members: r.members, online: r.online });
      setStatuses(new Map(r.statuses.map((s) => [s.id, s.status])));
      setReads(new Map(r.statuses.flatMap((s) => (s.read ? [[s.id, s.read] as const] : []))));
      setTypers(new Set(r.statuses.filter((s) => s.typing).map((s) => s.id)));
      setSynced(true);
    } catch (e) {
      if (!open()) return;
      if (!(e instanceof ApiError) || e.status === 0 || e.status >= 500) {
        setOffline(true);
        live.current = false;
      }
      else if (e instanceof ApiError && e.status === 401) void refresh().catch(() => undefined);
      else if (e instanceof ApiError && e.status === 404) {
        checkedAt.current = 0;
        void dropSaved(groupId);
        setMyState('not_member');
        if (asking.current) (asking.current = false, setMyRequest(null), void loadDetail());
        else if (direct && !goneAsked.current) (goneAsked.current = true, void loadDetail());
      }
    }
  }, [groupId, direct, mergeMessages, applyEvents, refresh, loadDetail, latestRoom, sameVisit]);

  reloadRef.current = reloadHistory;

  useEffect(() => {
    if (!meId) return;
    let stop = false;
    let blink: ReturnType<typeof setTimeout> | undefined;
    started.current = false;
    live.current = false;
    cursor.current = null;
    checkedAt.current = 0;
    typedAt.current = 0;
    setTyping(false);
    setNotFound(false);
    setDetail(null);
    setDetailFailed(false);
    setMyState('loading');
    setCanJoin(false);
    setHasOlder(true);
    const same = visit.current.me === meId;
    visit.current.me = meId;
    setItems((prev) => withFailed(same ? keepUnsent(prev, []) : [], meId, groupId));
    setHiddenIds(new Set());
    setReady(false);
    setOlderBusy(false);
    asked.current = 15;
    olderRun.current = null;
    olderFailed.current = false;
    setSynced(false);
    setVote(null);
    setChildRequests([]);
    setEdit(null);
    setBackground(null);
    setDeletion(null);
    setDeletedByVote(false);
    setStatuses(new Map());
    setReads(new Map());
    setTypers(new Set());
    setCancelledRequests([]);
    void (async () => {
      let saved: SavedChat | null = null;
      const hide = () => setItems((prev) => keepUnsent(prev, []));
      const arm = () => (clearTimeout(blink), (blink = setTimeout(() => navigator.onLine !== false && hide(), BLINK_MS)));
      const paint = async () => {
        saved = __HUB__ ? null : await readSaved(groupId);
        if (stop || !saved) return;
        const { messages } = saved;
        setItems((prev) => keepUnsent(prev, messages));
        setHasOlder(saved.more);
        arm();
      };
      if (!direct) await paint();
      await loadDetail();
      if (direct) await paint();
      let retried = false;
      while (!stop) {
        try {
          const h = saved ? await checkSaved(groupId, saved) : await api.get<History>(`/api/groups/${groupId}/history?limit=15`);
          if (stop) return;
          clearTimeout(blink);
          const limit = saved ? 45 : 15;
          const more = h.more ?? h.messages.length >= limit;
          asked.current = limit;
          setItems((prev) => placeLines(keepUnsent(prev, h.messages), h.lines, more));
          setHasOlder(more);
          cursor.current = h.cursor;
          checkedAt.current = Date.now();
          if (retried) void loadDetail();
        } catch (e) {
          if (stop) return;
          if (saved) {
            const status = e instanceof ApiError ? e.status : undefined;
            clearTimeout(blink);
            if (status !== 401 && status !== 403 && status !== 404 && status !== 410) {
              retried = true;
              if (status === 0) {
                const { messages } = saved;
                setItems((prev) => keepUnsent(prev, messages));
                setOffline(true);
              } else hide();
              await new Promise((r) => setTimeout(r, POLL_MS));
              if (status === 0 && !stop) arm();
              continue;
            }
            if (status !== 401) void dropSaved(groupId);
            hide();
          } else if (!(e instanceof ApiError) || e.status === 0 || e.status >= 500) {
            retried = true;
            setOffline(true);
            await new Promise((r) => setTimeout(r, POLL_MS));
            continue;
          }
        }
        break;
      }
      if (stop) return;
      setReady(true);
      knownEmpty.delete(groupId);
      started.current = true;
      await sync();
    })();
    return () => {
      stop = true;
      clearTimeout(blink);
    };
  }, [groupId, meId, loadDetail, sync, setHasOlder, tries]);

  useEffect(() => {
    if (__HUB__ || !ready || !checkedAt.current) return;
    const messages = leaveOut(items, hiddenIds).flatMap((x) => (x.kind === 'message' && !x.pending && x.m.id > 0 ? [x.m] : []));
    saveSoon({ id: groupId, messages, more: hasOlder, checkedAt: checkedAt.current });
  }, [groupId, ready, items, hiddenIds, hasOlder]);

  useEffect(() => {
    if (!meId) return;
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    const tick = async () => {
      if (started.current) await sync();
      if (stopped) return;
      clearTimeout(timer);
      timer = setTimeout(tick, document.hidden ? HIDDEN_POLL_MS : POLL_MS);
    };
    timer = setTimeout(tick, POLL_MS);
    const onVis = () => {
      if (!document.hidden) {
        clearTimeout(timer);
        void tick();
      }
    };
    document.addEventListener('visibilitychange', onVis);
    return () => {
      stopped = true;
      clearTimeout(timer);
      document.removeEventListener('visibilitychange', onVis);
    };
  }, [meId, sync]);

  syncRef.current = sync;
  useEffect(() => { typedAt.current = 0; }, [detail?.anon]);

  useEffect(() => {
    if (!meId) return;
    return onFailed(() => setItems((prev) => withFailed(prev, meId, groupId)));
  }, [groupId, meId]);
  useEffect(() => {
    if (meId) for (const x of items) if (x.kind === 'message' && !x.pending) forgetFailed(meId, groupId, x.clientId ?? x.m.clientId ?? '');
  }, [groupId, meId, items]);

  const loadOlder = useCallback((limit = 30): Promise<void> => {
    if (olderRun.current) return olderRun.current;
    const oldest = () => msgIds(itemsRef.current)[0];
    const first = oldest();
    if (first === undefined || olderFailed.current) return Promise.resolve();
    const open = sameVisit();
    setOlderBusy(true);
    return (olderRun.current = (async () => {
      try {
        const h = await api.get<{ messages: MessageInfo[]; lines?: ChatEvent[]; more?: boolean }>(`/api/groups/${groupId}/history?before=${first}&limit=${limit}`);
        if (!open() || oldest() !== first) return;
        const more = h.more ?? h.messages.length >= limit;
        asked.current = limit;
        setHasOlder(more);
        setItems((prev) => {
          const have = new Set(msgIds(prev));
          return placeLines([...h.messages.filter((m) => !have.has(m.id)).map((m) => ({ kind: 'message' as const, m })), ...prev], h.lines, more);
        });
      } catch {
        if (open()) olderFailed.current = true;
      } finally {
        if (open()) (olderRun.current = null, setOlderBusy(false));
      }
    })());
  }, [groupId, setHasOlder, sameVisit]);

  const send = useCallback(
    async (d: Draft, me: { id: number; handle: string; avatar: string; avatarUrl: string | null }, retryClientId?: string) => {
      const clientId = retryClientId ?? uuid();
      typedAt.current = 0;
      if (meId) forgetFailed(meId, groupId, clientId);
      const temp: MessageInfo = {
        id: -Date.now(),
        userId: me.id,
        handle: me.handle,
        avatar: me.avatar,
        avatarUrl: me.avatarUrl,
        body: d.body ?? null,
        replyTo: d.replyTo ? { id: d.replyTo.id, handle: d.replyTo.handle, body: d.replyTo.body, deleted: false, removedByStaff: false, ...(d.replyTo.media && d.replyTo.media.kind !== 'file' ? { kind: d.replyTo.media.kind } : {}) } : null,
        media: d.previewUrl ? { url: d.previewUrl, alt: d.gif?.alt ?? '', kind: 'gif', source: d.gif?.source, nudity: false, ...(d.previewSize?.width && d.previewSize.height ? d.previewSize : {}) } : null,
        mediaHidden: false,
        isVoteReply: Boolean(d.voteReply),
        reactions: [],
        createdAt: new Date().toISOString(),
        deleted: false,
        reportable: true,
        removedByStaff: false,
        removal: null,
        ai: null,
      };
      setItems((prev) => {
        const quoted = prev.find((x) => x.kind === 'message' && x.m.id === d.replyTo?.id);
        const row = quoted?.kind !== 'message' ? { ...temp, replyTo: null } : quoted.m.deleted ? quoteDeleted(temp) : temp;
        return [
          ...prev.filter((x) => !(x.kind === 'message' && x.clientId === clientId)),
          { kind: 'message', m: row, pending: 'sending', clientId },
        ];
      });
      if (meId) keepSending(meId, groupId, { kind: 'message', m: temp, pending: 'failed', clientId, draft: d });
      const arrived = () => (meId && forgetFailed(meId, groupId, clientId), true);
      try {
        const r = await api.post<{ id: number }>(`/api/groups/${groupId}/messages`, {
          body: d.body,
          replyTo: d.replyTo?.id,
          gif: d.gif,
          clientId,
          voteReply: d.voteReply,
          as: d.as,
        });
        setItems((prev) =>
          prev
            .filter((x) => !(x.kind === 'message' && x.m.id === r.id && x.clientId !== clientId))
            .map((x) => (x.kind === 'message' && x.clientId === clientId ? { kind: 'message', m: { ...x.m, id: r.id }, clientId } : x)),
        );
        void sync();
        return arrived();
      } catch (e) {
        if (itemsRef.current.some((x) => x.kind === 'message' && x.clientId === clientId && !x.pending)) return arrived();
        if (e instanceof ApiError && e.code === 'already_replied') {
          setItems((prev) => prev.filter((x) => !(x.kind === 'message' && x.clientId === clientId)));
          void sync();
          return arrived();
        }
        const switched = e instanceof ApiError && e.code === 'speaking_changed';
        const lost = e instanceof ApiError && e.code === 'reply_invalid';
        if (lost) tapMissed();
        const state = { pending: 'failed' as const, switched, why: d.lost ? 'lost' as const : whyFailed(e instanceof ApiError ? e.status : undefined), draft: lost ? { ...d, replyTo: null } : d };
        const unquoted = (m: MessageInfo) => (lost ? { ...m, replyTo: null } : m);
        const shown = itemsRef.current.find((x) => x.kind === 'message' && x.clientId === clientId);
        if (meId) keepFailed(meId, groupId, { kind: 'message', m: unquoted(shown?.kind === 'message' ? shown.m : temp), clientId, ...state });
        setItems((prev) => prev.map((x) => (x.kind === 'message' && x.clientId === clientId && x.pending ? { ...x, m: unquoted(x.m), ...state } : x)));
        return false;
      }
    },
    [groupId, meId, sync],
  );

  const removeFailed = useCallback((clientId: string) => {
    const row = itemsRef.current.find((x) => x.kind === 'message' && x.clientId === clientId);
    if (!meId || row?.kind !== 'message' || row.pending !== 'failed') return undefined;
    forgetFailed(meId, groupId, clientId);
    setItems((prev) => prev.filter((x) => !(x.kind === 'message' && x.clientId === clientId)));
    return () => keepFailed(meId, groupId, row);
  }, [groupId, meId]);

  return {
    detail, detailFailed, setDetail, notFound, items: leaveOut(items, hiddenIds), hide: setHiddenIds, ready, synced, vote, edit, background, deletion, deletedByVote, requests, childRequests, counts, statuses, reads, typers, atEnd, myState, myRemoval, canJoin, joinAs, retryAt, joinAgain, parentNeeded, myRequest, offline, hasOlder,
    lastVoteResult, cancelledRequests, roomRev, sync, markMine, typing, noteTyping, stopTyping, loadOlder, olderBusy, olderRound, asked, send, removeFailed, again: () => setTries((n) => n + 1), reload: loadDetail, reloadHistory, quiet,
  };
}
