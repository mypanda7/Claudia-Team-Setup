import { useCallback, useEffect, useRef, useState } from 'react';
import type { ChatEvent, GroupDetail, JoinRequestInfo, MessageInfo, RoomEditInfo, SyncResponse, UserStatus, VoteInfo } from '@app/shared';
import { withLine } from '@app/shared';
import { acceptedKey } from './inviteText';
import { reconcilePlan } from './reconcile';
import { api, ApiError, uuid } from '../../lib/api';
import { useSession } from '../../lib/sessionContext';
import { chime, othersActivity } from '../../lib/sound';
import { bounceRoom, roomMoved } from '../entry/roomActivity';
import { bounceDirect, useOpenDirect } from '../entry/Shell';

export type Item =
  | { kind: 'message'; m: MessageInfo; pending?: 'sending' | 'failed'; switched?: boolean; clientId?: string; draft?: Draft }
  | { kind: 'system'; id: string; key: string; vars: Record<string, string>; quiet?: boolean };

export interface Draft {
  body?: string;
  replyTo?: MessageInfo | null;
  gif?: { url: string; source: 'giphy' | 'tenor'; alt?: string };
  previewUrl?: string;
  voteReply?: boolean;
  as?: 'real' | 'anon';
}

const quoteDeleted = (m: MessageInfo): MessageInfo => (m.replyTo ? { ...m, replyTo: { ...m.replyTo, body: null, deleted: true } } : m);

export function mergeItems(prev: Item[], msgs: MessageInfo[], hasOlder: boolean): Item[] {
  const replaced = new Set(msgs.flatMap((m) => (m as { replaces?: number[] }).replaces ?? []));
  const next = prev.filter((x) => !(x.kind === 'message' && replaced.has(x.m.id)));
  const loaded = prev.flatMap((x) => (x.kind === 'message' && x.m.id > 0 ? [x.m.id] : []));
  const oldest = loaded.length ? Math.min(...loaded) : 0;
  for (const m of msgs) {
    const i = next.findIndex((x) => x.kind === 'message' && x.m.id === m.id);
    if (i >= 0) next[i] = { ...next[i], kind: 'message', m };
    else if (!(hasOlder && m.id < oldest)) next.push({ kind: 'message', m });
  }
  const gone = new Set(msgs.filter((m) => m.deleted).map((m) => m.id));
  return gone.size ? next.map((x) => (x.kind === 'message' && x.m.replyTo && gone.has(x.m.replyTo.id) ? { ...x, m: quoteDeleted(x.m) } : x)) : next;
}

const msgIds = (list: Item[]) => list.flatMap((x) => (x.kind === 'message' && x.m.id > 0 ? [x.m.id] : []));

const POLL_MS = 2500;
const HIDDEN_POLL_MS = 10000;

export function useChat(groupId: number, meId: number | undefined, direct?: () => Promise<void>) {
  const [detail, setDetail] = useState<(GroupDetail & { deleted: boolean; removed: boolean }) | null>(null);
  const [notFound, setNotFound] = useState(false);
  const shownAnon = useRef<boolean | null>(null);
  shownAnon.current = detail ? Boolean(detail.anon) : null;
  const [items, setItems] = useState<Item[]>([]);
  const itemsRef = useRef<Item[]>([]);
  itemsRef.current = items;
  const [ready, setReady] = useState(false);
  const [roomRev, setRoomRev] = useState(0);
  const [synced, setSynced] = useState(false);
  const [vote, setVote] = useState<VoteInfo | null>(null);
  const [edit, setEdit] = useState<RoomEditInfo | null>(null);
  const [background, setBackground] = useState<string | null>(null);
  const [deletion, setDeletion] = useState<{ endsAt: string } | null>(null);
  const [deletedByVote, setDeletedByVote] = useState(false);
  const [requests, setRequests] = useState<JoinRequestInfo[]>([]);
  const [counts, setCounts] = useState({ members: 0, online: 0 });
  const [statuses, setStatuses] = useState<ReadonlyMap<number, UserStatus>>(new Map());
  const [myState, setMyState] = useState<SyncResponse['myState'] | 'loading'>('loading');
  const [myRequest, setMyRequest] = useState<SyncResponse['myRequest']>(null);
  const [myRemoval, setMyRemoval] = useState<SyncResponse['myRemoval']>();
  const [canJoin, setCanJoin] = useState(false);
  const [joinAs, setJoinAs] = useState<SyncResponse['joinAs']>();
  const [retryAt, setRetryAt] = useState<string | null>(null);
  const [offline, setOffline] = useState(false);
  const [hasOlder, setHasOlderState] = useState(true);
  const older = useRef(true);
  const setHasOlder = useCallback((v: boolean) => {
    older.current = v;
    setHasOlderState(v);
  }, []);
  const [lastVoteResult, setLastVoteResult] = useState<{ outcome: string; targetUserId: number } | null>(null);
  const [cancelledRequests, setCancelledRequests] = useState<string[]>([]);
  const cursor = useRef<number | null>(null);
  const started = useRef(false);
  const { refresh } = useSession();
  useOpenDirect(direct ? groupId : null);
  const live = useRef(false);
  const quiet = useRef<Set<string>>(new Set());

  const visit = useRef({ id: groupId });
  if (visit.current.id !== groupId) visit.current = { id: groupId };
  const sameVisit = useCallback(() => {
    const at = visit.current;
    return () => at.id === groupId && visit.current === at;
  }, [groupId]);

  const mergeMessages = useCallback((msgs: MessageInfo[]) => {
    if (!msgs.length) return;
    setItems((prev) => mergeItems(prev, msgs, older.current));
  }, []);

  const applyEvents = useCallback((events: ChatEvent[]) => {
    const sys: { line: Item; at: string }[] = [];
    for (const e of events) {
      if (e.type === 'system') {
        const p = e.payload as { key: string; vars?: Record<string, string> };
        sys.push({ at: e.createdAt, line: { kind: 'system', id: `e${e.id}`, key: p.key, vars: p.vars ?? {}, ...(e.from === 'muted' ? { quiet: true } : {}) } });
      }
      if (e.type === 'age_changed') sys.push({ at: e.createdAt, line: { kind: 'system', id: `e${e.id}`, key: direct ? 'ageChangedChat' : 'ageChangedRoom', vars: { handle: String((e.payload as { handle?: string }).handle ?? '') } } });
      if (e.type === 'accepted') sys.push({ at: e.createdAt, line: { kind: 'system', id: `e${e.id}`, key: acceptedKey(e.payload as { invited?: unknown }), vars: { handle: String((e.payload as { handle?: string }).handle ?? '') } } });
      if ((e.payload as { decided?: string } | null)?.decided === 'staff') sys.push({ at: e.createdAt, line: { kind: 'system', id: `d${e.id}`, key: 'decidedByStaff', vars: {} } });
      if (e.type === 'vote_closed') setLastVoteResult(e.payload as { outcome: string; targetUserId: number });
      if (e.type === 'request_cancelled') setCancelledRequests((c) => [...c, String((e.payload as { handle: string }).handle)]);
    }
    const sentAt = (x: Item) => (x.kind === 'message' && x.m.id > 0 ? x.m.createdAt : undefined);
    if (sys.length) setItems((prev) => sys.reduce((list, s) => withLine(list, s.line, s.at, sentAt), prev));
  }, [direct]);

  const loadDetail = useCallback(async () => {
    if (direct) return direct();
    const open = sameVisit();
    try {
      const g = await api.get<GroupDetail & { deleted: boolean; removed: boolean }>(`/api/groups/${groupId}`);
      if (open()) setDetail(g);
    } catch (e) {
      if (open() && e instanceof ApiError && e.status === 404) setNotFound(true);
    }
  }, [groupId, direct, sameVisit]);

  const reloadHistory = useCallback(async () => {
    try {
      const h = await api.get<{ messages: MessageInfo[]; cursor: number; more?: boolean }>(`/api/groups/${groupId}/history`);
      setItems(h.messages.map((m) => ({ kind: 'message', m })));
      setHasOlder(h.more ?? h.messages.length === 50);
      cursor.current = h.cursor;
    } catch {
    }
  }, [groupId, setHasOlder]);

  const latestRoom = useCallback(async () => {
    const open = sameVisit();
    const noted = new Set(msgIds(itemsRef.current));
    try {
      const h = await api.get<{ messages: MessageInfo[]; cursor: number; more?: boolean }>(`/api/groups/${groupId}/history`);
      if (!open()) return;
      const plan = reconcilePlan(msgIds(itemsRef.current), noted, h.messages);
      if (plan.reload) return void reloadHistory();
      const drop = new Set(plan.drop), put = h.messages.filter((m) => plan.put.includes(m.id));
      if (drop.size || put.length) setItems((prev) => mergeItems(prev.filter((x) => !(x.kind === 'message' && drop.has(x.m.id))), put, false));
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
    if (!open()) return;
    try {
      const qs = [cursor.current === null ? '' : `after=${cursor.current}`, Date.now() - typedAt.current < 2500 ? 'typing=1' : '', document.visibilityState === 'visible' && document.hasFocus() ? 'seen=1' : ''].filter(Boolean).join('&');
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
      if (r.myState !== 'member') return;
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
      if (switched || roomEvent) (setRoomRev((n) => n + 1), void loadDetail());
      if (roomEvent && !direct) void latestRoom();
      setVote(r.vote);
      setEdit(r.edit);
      setBackground(r.background ?? null);
      setDeletion(r.deletion ?? null);
      setRequests(r.requests);
      setCounts({ members: r.members, online: r.online });
      setStatuses(new Map(r.statuses.map((s) => [s.id, s.status])));
      setSynced(true);
    } catch (e) {
      if (!open()) return;
      if (e instanceof ApiError && e.status === 0) {
        setOffline(true);
        live.current = false;
      }
      else if (e instanceof ApiError && e.status === 401) void refresh().catch(() => undefined);
      else if (e instanceof ApiError && e.status === 404) {
        setMyState('not_member');
        if (asking.current) (asking.current = false, setMyRequest(null), void loadDetail());
        else if (direct && !goneAsked.current) (goneAsked.current = true, void loadDetail());
      }
    }
  }, [groupId, direct, mergeMessages, applyEvents, refresh, loadDetail, latestRoom, sameVisit]);

  useEffect(() => {
    if (!meId) return;
    let stop = false;
    started.current = false;
    live.current = false;
    cursor.current = null;
    typedAt.current = 0;
    setTyping(false);
    setNotFound(false);
    setDetail(null);
    setMyState('loading');
    setCanJoin(false);
    setHasOlder(true);
    setItems([]);
    setReady(false);
    setSynced(false);
    setVote(null);
    setEdit(null);
    setBackground(null);
    setDeletion(null);
    setDeletedByVote(false);
    setStatuses(new Map());
    setCancelledRequests([]);
    void (async () => {
      await loadDetail();
      try {
        const h = await api.get<{ messages: MessageInfo[]; cursor: number; more?: boolean }>(`/api/groups/${groupId}/history`);
        if (stop) return;
        setItems(h.messages.map((m) => ({ kind: 'message', m })));
        setHasOlder(h.more ?? h.messages.length === 50);
        cursor.current = h.cursor;
      } catch {
      }
      if (stop) return;
      setReady(true);
      started.current = true;
      await sync();
    })();
    return () => {
      stop = true;
    };
  }, [groupId, meId, loadDetail, sync, setHasOlder]);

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

  const loadOlder = useCallback(async () => {
    const first = items.find((x) => x.kind === 'message' && x.m.id > 0);
    if (!first || first.kind !== 'message') return;
    const open = sameVisit();
    const h = await api.get<{ messages: MessageInfo[]; more?: boolean }>(`/api/groups/${groupId}/history?before=${first.m.id}`);
    if (!open()) return;
    setHasOlder(h.more ?? h.messages.length === 50);
    setItems((prev) => [...h.messages.map((m) => ({ kind: 'message' as const, m })), ...prev]);
  }, [groupId, items, setHasOlder, sameVisit]);

  const send = useCallback(
    async (d: Draft, me: { id: number; handle: string; avatar: string; avatarUrl: string | null }, retryClientId?: string) => {
      const clientId = retryClientId ?? uuid();
      typedAt.current = 0;
      const temp: MessageInfo = {
        id: -Date.now(),
        userId: me.id,
        handle: me.handle,
        avatar: me.avatar,
        avatarUrl: me.avatarUrl,
        body: d.body ?? null,
        replyTo: d.replyTo ? { id: d.replyTo.id, handle: d.replyTo.handle, body: d.replyTo.body, deleted: false, removedByStaff: false } : null,
        media: d.previewUrl ? { url: d.previewUrl, alt: d.gif?.alt ?? '', kind: 'gif', source: d.gif?.source, nudity: false } : null,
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
        const quoteGone = prev.some((x) => x.kind === 'message' && x.m.id === d.replyTo?.id && x.m.deleted);
        return [
          ...prev.filter((x) => !(x.kind === 'message' && x.clientId === clientId)),
          { kind: 'message', m: quoteGone ? quoteDeleted(temp) : temp, pending: 'sending', clientId },
        ];
      });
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
            .filter((x) => !(x.kind === 'message' && x.m.id === r.id))
            .map((x) => (x.kind === 'message' && x.clientId === clientId ? { kind: 'message', m: { ...x.m, id: r.id }, clientId } : x)),
        );
        void sync();
        return true;
      } catch (e) {
        if (e instanceof ApiError && e.code === 'already_replied') {
          setItems((prev) => prev.filter((x) => !(x.kind === 'message' && x.clientId === clientId)));
          void sync();
          return true;
        }
        const switched = e instanceof ApiError && e.code === 'speaking_changed';
        setItems((prev) => prev.map((x) => (x.kind === 'message' && x.clientId === clientId ? { ...x, pending: 'failed', switched, draft: d } : x)));
        return false;
      }
    },
    [groupId, sync],
  );

  return {
    detail, setDetail, notFound, items, ready, synced, vote, edit, background, deletion, deletedByVote, requests, counts, statuses, myState, myRemoval, canJoin, joinAs, retryAt, myRequest, offline, hasOlder,
    lastVoteResult, cancelledRequests, roomRev, sync, typing, noteTyping, stopTyping, loadOlder, send, reload: loadDetail, reloadHistory, quiet,
  };
}
