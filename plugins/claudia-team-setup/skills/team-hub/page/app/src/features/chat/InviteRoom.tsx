import { useGiveUp } from '../../components/useGiveUp';
import { Loading } from '../../components/Loading';
import { ChatFrame } from './ChatLayout';
import { dropPage } from '../../lib/pageHistory';
import { useTitle } from '../../lib/useTitle';
import { Fragment, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { ROOM_CONSENT_VERSION, type MessageInfo } from '@app/shared';
import { useChatPage } from '../../lib/analytics';
import { useSession } from '../../lib/sessionContext';
import { api, ApiError } from '../../lib/api';
import { copy, fill } from '../../copy';
import { PolicyText, Sheet, RoomMark } from '../../components/ui';
import { AppHeader, Rail, ChatExpand } from '../entry/Shell';
import { Centered, renderItems } from './ChatScreen';
import { groupSends, newDays } from './bubbles';
import { DayLine, MessageBubble, SendBubble, useQuietLog } from './parts';
import { ReportSheet, type ReportTarget } from './sheets';
import { MediaViewer, type ViewerOpen } from './MediaViewer';
import { RevealContext, useRevealState } from './reveal';
import { mergeItems, type Item } from './useChat';
import { videoPlaying } from './VideoPlayer';
import { waitText } from './waitText';
import { isMine } from './status';
import { AnonProfileSheet } from './AnonProfileSheet';
import { AskSheet } from '../entry/AskSheet';
import { mineChanged } from '../entry/roomActivity';
import { IncognitoIcon } from '../../components/icons';
import { useHeaderVar } from '../../lib/useHeaderVar';
import { keepFocus } from '../../lib/keepFocus';
import { Frost } from './Frost';
import { ChatBackground } from './Background';
import { blockedCls, blockedProps, useBlocked } from './Decide';
import './chat.css';

type Invite = { groupId?: number; groupName: string; member?: boolean; ageNeeded?: boolean; rules?: string; removed?: boolean; retryAt?: string; confidential?: boolean; waiting?: boolean; forAnon?: boolean; peek?: boolean; parent?: 'waiting' | 'no' };
type Page = { messages: MessageInfo[]; muted: number[]; view?: 'room' | 'glass'; background?: string };

const toItems = (ms: MessageInfo[]): Item[] => ms.map((m) => ({ kind: 'message', m }));
const none = () => undefined;
const lastId = (items: Item[]) => {
  const x = items[items.length - 1];
  return x?.kind === 'message' ? x.m.id : 0;
};

export function InviteScreen({ address }: { address?: string } = {}) {
  useChatPage();
  const params = useParams();
  const code = address ?? params.code;
  const back = address ? `/g/${address}` : `/invite/${code}`;
  const { me, acting, loading, ensure, refresh } = useSession();
  const navigate = useNavigate();
  const [room, setRoom] = useState<Invite | null>(null);
  const [dead, setDead] = useState(false);
  const [again, setAgain] = useState(0);
  const asked = useRef(false);
  const [signing, setSigning] = useState(false);
  const wasIn = useRef(false);
  const [askAs, setAskAs] = useState<boolean | null>(null);
  const [report, setReport] = useState<ReportTarget | null>(null);
  const ready = Boolean(acting || (me?.accepted && me.ageAsked));
  const visit = useRef(0);
  const tapped = useRef(false);

  useEffect(() => {
    setRoom(null);
    setDead(false);
    setAskAs(null);
    if (loading) return;
    if (me) wasIn.current = true;
    else if (wasIn.current) return void dropPage().then(() => navigate('/', { replace: true }));
    let on = true;
    visit.current++;
    void (async () => {
      const i = await api.get<Invite>(`/api/invites/${code}`);
      if (!on) return;
      if (!me && i.peek) return setRoom(i);
      if (!ready) {
        if (asked.current) return;
        asked.current = true;
        const title = i.ageNeeded ? copy.signIn.heading : fill(copy.signIn.join, { group: i.groupName });
        setSigning(true);
        const m = await ensure({ title, next: back, guestFirst: true }).finally(() => setSigning(false));
        if (!m) navigate('/', { replace: true });
        return;
      }
      asked.current = false;
      if (i.ageNeeded) setDead(true);
      else if (i.member || i.waiting) navigate(`/g/${i.groupId}`, { replace: true });
      else setRoom({ ...i, peek: false });
    })().catch(() => on && setDead(true));
    return () => void ((on = false), visit.current++);
  }, [code, loading, me?.id, ready, me?.emailUnconfirmed, again]);


  const look = async () => {
    const at = visit.current;
    try {
      const i = await api.get<Invite>(`/api/invites/${code}`);
      if (visit.current !== at) return;
      keepFocus();
      if (i.member || i.waiting) return void navigate(`/g/${i.groupId}`, { replace: true });
      setRoom({ ...i, peek: false });
    } catch (e) {
      if (visit.current === at && e instanceof ApiError && e.status === 404) setDead(true);
    }
  };
  useEffect(() => {
    if (room?.parent !== 'waiting') return;
    const t = setInterval(() => !document.hidden && void look(), 10_000);
    return () => clearInterval(t);
  }, [room?.parent, code]);
  useEffect(() => {
    if (!tapped.current) return;
    tapped.current = false;
    document.querySelector<HTMLElement>('.pc-invite-card')?.focus();
  }, [room?.parent]);

  const gone = (status: number) => {
    if (status === 403) return setAgain((n) => n + 1);
    setDead(true);
    if (status !== 401) return;
    asked.current = false;
    void refresh().catch(() => undefined);
  };

  if (dead) return <Centered title={copy.teen.inviteDead} action={<Link className="btn" to="/">{copy.inactive.find}</Link>} />;
  if (!room || Boolean(room.peek) === ready) return <><AppHeader />{!signing && <Loading key={code} full again={() => setAgain((n) => n + 1)} />}</>;
  if (room.peek) {
    const enter = async () => {
      asked.current = true;
      const m = await ensure({ title: fill(copy.signIn.join, { group: room.groupName }), next: back, guestFirst: true });
      asked.current = false;
      if (m) return;
      if (wasIn.current) navigate('/', { replace: true });
      else setAgain((n) => n + 1);
    };
    const card = (
      <section className="card pc-invite-card pc-peek-card">
        <button type="button" className="btn block" onClick={() => void enter()}>{copy.teen.joinChat}</button>
        <button type="button" className="btn ghost block" onClick={() => setReport({ inviteCode: code })}>{copy.chat.reportRoom}</button>
      </section>
    );
    const closed = () => (setDead(true), void refresh().catch(() => undefined));
    return (
      <>
        <RoomReader key={code} name={room.groupName} groupId={room.groupId ?? 0} messages={`/api/invites/${code}/peek`} peek card={card} onGone={closed} />
        <ReportSheet target={report} onClose={() => setReport(null)} />
      </>
    );
  }
  if (room.retryAt) return <InviteWait name={room.groupName} retryAt={room.retryAt} />;
  if (room.confidential || askAs !== null) {
    const again = () => setAgain((n) => n + 1);
    const sent = () => (askAs !== null && room.groupId ? navigate(`/g/${room.groupId}`) : again());
    return (
      <NameOnly name={room.groupName}>
        <AskSheet code={code} title={fill(copy.ask.title, { room: room.groupName })} noText={Boolean(me?.isGuest && me.ageBand === 'teen')} anon={room.forAnon || (askAs ?? undefined)} onClose={() => navigate('/')} onSent={sent} onIn={again} />
      </NameOnly>
    );
  }
  const accept = async (body: object | undefined, anon: boolean) => {
    try {
      const r = await api.post<{ groupId: number; parent?: 'waiting' }>(`/api/invites/${code}/accept`, body);
      if (!r.parent) return void navigate(`/g/${r.groupId}`);
      mineChanged();
      tapped.current = true;
      setRoom({ ...room, parent: r.parent });
      await look();
    } catch (e) {
      if (!(e instanceof ApiError && e.code === 'request_required')) throw e;
      setAskAs(anon);
    }
  };
  const cancel = async () => {
    await api.del(`/api/groups/${room.groupId}/request`).then(() => (tapped.current = true)).catch(() => undefined);
    mineChanged();
    await look();
  };
  const waiting = room.parent === 'waiting' ? (
    <section className="card pc-invite-card" tabIndex={-1}>
      <h2>{fill(copy.teen.invitedTo, { group: room.groupName })}</h2>
      <p className="msg ok" role="status">{copy.family.askingParent}</p>
      <button type="button" className="btn ghost block" onClick={() => void cancel()}>{copy.list.cancelRequest}</button>
    </section>
  ) : undefined;
  return (
    <RoomReader
      key={code}
      card={waiting}
      note={room.parent === 'no' ? copy.family.askRefused : undefined}
      name={room.groupName}
      groupId={room.groupId!}
      messages={`/api/invites/${code}/messages`}
      rules={room.rules}
      title={fill(copy.teen.invitedTo, { group: room.groupName })}
      short={room.removed}
      joinAnon={me && !me.isGuest && !room.removed ? () => accept({ consent: ROOM_CONSENT_VERSION, anon: true }, true) : undefined}
      join={() => accept(room.removed ? undefined : { consent: ROOM_CONSENT_VERSION }, false)}
      onGone={gone}
    />
  );
}

export function NameOnly({ name, children }: { name: string; children: React.ReactNode }) {
  useTitle(name);
  const chatBox = useHeaderVar();
  return (
    <div className="pc-chat-layout pc-panel-off">
      <AppHeader room />
      <Rail />
      <main className="pc-chat" id="main" ref={chatBox}>
        <header className="pc-chat-header pc-room-header">
          <ChatExpand />
          <div className="pc-chat-title">
            <h1>{name}</h1>
          </div>
        </header>
        <div className="pc-list pc-wait-panda" aria-hidden="true"><span className="pc-panda">🐼</span></div>
        {children}
        <div className="pc-composer">
          <div className="pc-composer-row">
            <textarea rows={1} disabled aria-label={copy.chat.placeholder} placeholder={copy.chat.placeholder} />
          </div>
        </div>
      </main>
    </div>
  );
}

function InviteWait({ name, retryAt }: { name: string; retryAt: string }) {
  return (
    <NameOnly name={name}>
      <section className="card pc-invite-card">
        <h2>{fill(copy.teen.invitedTo, { group: name })}</h2>
        <p>{fill(copy.waiting.hangTight, { time: waitText(retryAt) })}</p>
        <Link className="btn ghost block" to="/">{copy.waiting.backHome}</Link>
      </section>
    </NameOnly>
  );
}

export function RoomReader({ name, groupId, messages, peek, rules, title, short, join, joinAnon, onGone, head, card, look, note }: {
  name: string;
  look?: { emoji: string; pictureUrl: string | null; description: string; topicLabel: string };
  groupId: number;
  messages: string;
  peek?: boolean;
  rules?: string;
  title?: string;
  short?: boolean;
  join?: () => Promise<void>;
  joinAnon?: () => Promise<void>;
  onGone: (status: number) => void;
  head?: React.ReactNode;
  card?: React.ReactNode;
  note?: string;
}) {
  const chatBox = useHeaderVar();
  const { me } = useSession();
  const blocked = useBlocked();
  useTitle(head ? undefined : name);
  const navigate = useNavigate();
  const [items, setItems] = useState<Item[] | null>(null);
  const [muted, setMuted] = useState<ReadonlySet<number>>(new Set());
  const [glass, setGlass] = useState(false);
  const [background, setBackground] = useState<string>();
  const [failed, setFailed] = useState(false);
  const late = useGiveUp(!items && !glass, messages);
  const [fresh, setFresh] = useState(false);
  const shownId = useRef(0);
  const [report, setReport] = useState<{ messageId: number; groupId: number; child: boolean } | null>(null);
  const [viewer, setViewer] = useState<ViewerOpen | null>(null);
  const reveal = useRevealState(groupId);
  const [showRules, setShowRules] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  const lastTop = useRef(0);
  const hasOlder = useRef(false);
  const loadingOlder = useRef(false);
  const olderFailed = useRef(false);
  const [olderBusy, setOlderBusy] = useState(false);
  const quietLog = useQuietLog(olderBusy);
  const fromBottom = useRef<number | null>(null);
  const held = useRef<{ id: string; top: number }[]>([]);
  const visit = useRef(0);

  const refused = (e: unknown) => {
    const status = e instanceof ApiError ? e.status : 0;
    if (status !== 404 && status !== 401 && !(e instanceof ApiError && e.code === 'invite_wait')) return false;
    visit.current++;
    setItems(null);
    setBackground(undefined);
    onGone(status);
    return true;
  };

  useEffect(() => {
    visit.current++;
    setItems(null);
    setBackground(undefined);
    setFailed(false);
    setFresh(false);
    stick.current = true;
    loadingOlder.current = false;
    olderFailed.current = false;
    setOlderBusy(false);
    const at = visit.current;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let busy = false;
    const read = async () => {
      clearTimeout(timer);
      if (busy || visit.current !== at || document.hidden) return;
      busy = true;
      try {
        const p = await api.get<Page>(messages);
        if (visit.current !== at) return;
        olderFailed.current = false;
        setGlass(p.view === 'glass');
        setBackground(p.background);
        if (p.view === 'glass') return setItems(null);
        setMuted(new Set(p.muted));
        const list = listRef.current;
        if (peek && list && !stick.current) {
          const top = list.getBoundingClientRect().top;
          held.current = [...list.querySelectorAll('[id^="m"]')].map((row) => ({ id: row.id, box: row.getBoundingClientRect() })).filter((r) => r.box.bottom > top).map((r) => ({ id: r.id, top: r.box.top }));
        }
        setItems((prev) => {
          if (peek) return toItems(p.messages);
          if (prev && !(p.messages.length === 50 && p.messages[0]!.id > lastId(prev))) return mergeItems(prev, p.messages, hasOlder.current);
          hasOlder.current = p.messages.length === 50;
          return toItems(p.messages);
        });
      } catch (e) {
        if (visit.current !== at || refused(e)) return;
        setFailed(true);
      } finally {
        busy = false;
      }
      if (visit.current === at) timer = setTimeout(() => void read(), 10_000);
    };
    const onVisible = () => void read();
    document.addEventListener('visibilitychange', onVisible);
    void read();
    return () => {
      visit.current++;
      clearTimeout(timer);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [messages]);

  useLayoutEffect(() => {
    const el = listRef.current;
    const newest = items ? lastId(items) : 0;
    const arrived = shownId.current > 0 && newest > shownId.current;
    shownId.current = newest;
    if (!el || !items) return;
    if (arrived && videoPlaying()) stick.current = false;
    if (fromBottom.current !== null) el.scrollTop = el.scrollHeight - fromBottom.current;
    else if (stick.current) el.scrollTop = el.scrollHeight;
    else
      for (const was of held.current) {
        const row = el.querySelector(`#${was.id}`);
        if (!row) continue;
        el.scrollTop += row.getBoundingClientRect().top - was.top;
        break;
      }
    held.current = [];
    fromBottom.current = null;
    lastTop.current = el.scrollTop;
    if (arrived && !stick.current) setFresh(true);
  }, [items]);

  useEffect(() => {
    const el = listRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => {
      if (stick.current) el.scrollTop = el.scrollHeight;
      lastTop.current = el.scrollTop;
    });
    ro.observe(el.firstElementChild!);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const onScroll = () => {
    const el = listRef.current!;
    if (el.scrollHeight - el.scrollTop - el.clientHeight < 80) {
      stick.current = true;
      setFresh(false);
    } else if (el.scrollTop < lastTop.current) stick.current = false;
    lastTop.current = el.scrollTop;
    askOlder();
  };
  const askOlder = () => {
    const el = listRef.current!;
    const first = items?.[0];
    if (peek || el.scrollTop >= 60 || !hasOlder.current || loadingOlder.current || olderFailed.current || first?.kind !== 'message') return;
    loadingOlder.current = true;
    setOlderBusy(true);
    const at = visit.current;
    api.get<Page>(`${messages}?before=${first.m.id}`).then(
      (p) => {
        if (visit.current !== at) return;
        loadingOlder.current = false;
        setOlderBusy(false);
        setItems((prev) => {
          if (prev?.[0]?.kind !== 'message' || prev[0].m.id !== first.m.id) return prev;
          hasOlder.current = p.messages.length === 50;
          fromBottom.current = el.scrollHeight - el.scrollTop;
          return [...toItems(p.messages), ...prev];
        });
      },
      (e) => {
        if (visit.current !== at) return;
        loadingOlder.current = false;
        olderFailed.current = true;
        setOlderBusy(false);
        refused(e);
      },
    );
  };

  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [creatingAnon, setCreatingAnon] = useState(false);
  const [anonOn, setAnonOn] = useState(false);
  const asAnon = Boolean(joinAnon) && (anonOn || !join);
  const tap = async (how = join) => {
    setSending(true);
    setError('');
    try {
      await how?.();
      setSending(false);
    } catch (e) {
      const c = e instanceof ApiError ? e.code : '';
      if (c === 'removed') navigate(`/g/${groupId}`);
      else if (c === 'invite_not_found' || c === 'invite_not_for_you' || c === 'group_deleted') navigate('/');
      else setError(c === 'group_full' ? copy.list.full : c === 'parent_needed' ? copy.entry.parentNeeded : c === 'request_limit' ? copy.ask.limit : copy.errors.generic);
      setSending(false);
    }
  };
  const decline = async () => {
    await api.post(`/api/groups/${groupId}/decline`).catch(() => undefined);
    navigate('/');
  };
  const bodyRef = useRef<HTMLDivElement>(null);
  const [scrolls, setScrolls] = useState(false);
  useEffect(() => {
    const el = bodyRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setScrolls(el.scrollHeight > el.clientHeight));
    ro.observe(el);
    return () => ro.disconnect();
  }, [Boolean(card)]);

  const rendered = useMemo(() => renderItems(items ?? []), [items]);
  const mutedOther = (m: MessageInfo) => m.userId != null && muted.has(m.userId) && !isMine(me, m.userId);
  const groups = groupSends(rendered, (r) => (r.item.kind === 'message' ? r.item.m : null), mutedOther);
  const startsDay = newDays();
  const jumpTo = (id: number) => {
    const row = document.getElementById(`m${id}`);
    row?.scrollIntoView({ block: 'center' });
    if (row?.classList.contains('pc-tile-anchor')) row.click();
  };
  const bubble = ({ item, first, last, showTime }: (typeof rendered)[number], shared?: { part: true; quoted?: number }) => {
    if (item.kind !== 'message') return null;
    const m = item.m;
    return (
      <MessageBubble
        {...shared}
        readOnly
        peek={peek}
        holdPhotos={Boolean(head) && me?.ageBand !== 'teen'}
        m={m}
        mine={isMine(me, m.userId)}
        first={first}
        last={last}
        showTime={showTime}
        muted={m.userId != null && muted.has(m.userId)}
        status={null}
        teenViewer={me?.ageBand === 'teen'}
        onMenu={none}
        onReact={none}
        onAccept={none}
        onOpenMedia={(messageId) => setViewer({ ids: [messageId], id: messageId })}
        onReport={(msg, child) => setReport({ messageId: msg.id, groupId, child })}
        onJumpTo={jumpTo}
      />
    );
  };

  return (
    <RevealContext.Provider value={reveal}>
    <ChatFrame kind={head ? 'pc-dm' : 'pc-panel-off'} room={!head}>
      <main className="pc-chat" id="main" ref={chatBox}>
        { }
        <ChatBackground url={background} teen hold={!items?.length} />
        {head ?? <header className="pc-chat-header pc-room-header">
          <ChatExpand />
          <div className="pc-chat-title pc-title-block">
            {look && <RoomMark emoji={look.emoji} url={look.pictureUrl} size={40} card={name} about={look.description} topic={look.topicLabel} />}
            <div className="pc-title-col">
              <h1>{name}</h1>
            </div>
          </div>
        </header>}
        {!items && !failed && !glass && <Loading over />}
        <div className={`pc-list${glass ? ' pc-peek-frost' : ''}`} aria-hidden={glass || undefined} ref={listRef} onScroll={onScroll} onWheel={askOlder} onTouchEnd={askOlder} onKeyUp={askOlder} style={peek ? { overflowAnchor: 'none' } : undefined}>
          <div className="pc-list-inner" role="log" aria-label={name} aria-live={quietLog}>
            {glass && <Frost />}
            {(failed || late) && !items && !glass && <p className="msg err" role="status">{copy.errors.generic}</p>}
            {olderBusy && <div className="pc-older"><Loading size={36} /></div>}
            {items?.length === 0 && <><span className="pc-panda" aria-hidden="true">🐼</span><p className="pc-system">{copy.chat.empty}</p></>}
            {groups.map((rows) => {
              const { item, first } = rows[0]!;
              if (item.kind !== 'message') return null;
              const m = item.m;
              const day = startsDay(m.createdAt) && <DayLine at={m.createdAt} />;
              if (!m.send || mutedOther(m)) return <Fragment key={m.id}>{day}{bubble(rows[0]!)}</Fragment>;
              return (
                <Fragment key={m.id}>
                {day}
                <SendBubble
                  ms={rows.flatMap((r) => (r.item.kind === 'message' ? [r.item.m] : []))}
                  mine={isMine(me, m.userId)}
                  first={first}
                  last={rows.at(-1)!.last}
                  showTime={rows.at(-1)!.showTime}
                  readOnly
                  peek={peek}
                  status={null}
                  onJumpTo={jumpTo}
                  part={(i, quoted) => bubble(rows[i]!, { part: true, quoted })}
                  tiles={{ teen: me?.ageBand === 'teen', hold: Boolean(head) && me?.ageBand !== 'teen', onOpen: (ids, id) => setViewer({ ids, id }) }}
                />
                </Fragment>
              );
            })}
          </div>
        </div>
        {glass && <p className="pc-peek-say">{copy.teen.membersOnly}</p>}
        {card ?? <section className="card pc-invite-card" tabIndex={-1}>
          {fresh && (
            <button className="pc-new-pill" aria-label={copy.chat.jump} onClick={() => (listRef.current?.scrollTo({ top: listRef.current.scrollHeight }), (stick.current = true), setFresh(false))}>
              {copy.chat.newMessages} ↓
            </button>
          )}
          <div className="pc-invite-head">
            <h2>{title}</h2>
            {joinAnon && join && (
              <button type="button" role="switch" aria-checked={anonOn} aria-label={copy.anon.switch} className={`pc-switch-row pc-anon-switch${blockedCls(blocked)}`} disabled={sending}
                onClick={() => (anonOn ? setAnonOn(false) : me?.anon ? setAnonOn(true) : setCreatingAnon(true))} {...blockedProps(blocked)}>
                <span>{copy.anon.switch}</span>
                <span className="pc-switch" aria-hidden="true"><IncognitoIcon size={22} /></span>
              </button>
            )}
          </div>
          {!short && (
            <div className="pc-invite-body" ref={bodyRef} tabIndex={scrolls ? 0 : undefined}>
              <p><PolicyText text={copy.consent.join} /></p>
              <p>{copy.chat.welcomeBody}</p>
              <button type="button" className="text-btn" onClick={() => setShowRules(true)}>{copy.chat.readRules}</button>
            </div>
          )}
          {note && <p className="msg" role="status">{note}</p>}
          {error && <p className="msg err" role="alert">{error}</p>}
          <button className={`btn block${asAnon ? ' pc-join-anon' : ''}${blockedCls(blocked)}`} disabled={sending} onClick={() => void tap(asAnon ? joinAnon : join)} {...blockedProps(blocked)}>
            {asAnon ? <><IncognitoIcon /> {copy.anon.join}</> : short ? copy.teen.join : copy.consent.agreeJoin}
          </button>
          <button className="btn ghost block" onClick={() => void decline()}>{copy.teen.decline}</button>
        </section>}
      </main>
      {joinAnon && <AnonProfileSheet open={creatingAnon} saveLabel={copy.anon.save} onClose={() => setCreatingAnon(false)} onSaved={() => (setCreatingAnon(false), setAnonOn(true))} />}
      <Sheet open={showRules} onClose={() => setShowRules(false)} title={copy.chat.rules}>
        <p style={{ whiteSpace: 'pre-wrap' }}>{rules || copy.chat.noRules}</p>
      </Sheet>
      <ReportSheet target={report} onClose={() => setReport(null)} />
      <MediaViewer
        open={viewer}
        setOpen={setViewer}
        messages={(items ?? []).flatMap((x) => (x.kind === 'message' ? [x.m] : []))}
        teen={me?.ageBand === 'teen'}
        isMine={(m) => isMine(me, m.userId)}
        hold={Boolean(head) && me?.ageBand !== 'teen'}
        reader
        onReport={(m, child) => setReport({ messageId: m.id, groupId, child })}
      />
    </ChatFrame>
    </RevealContext.Provider>
  );
}
