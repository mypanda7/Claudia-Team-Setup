import { ChatFrame } from '../chat/ChatLayout';
import { useTitle } from '../../lib/useTitle';
import { useCallback, useContext, useEffect, useId, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router';
import type { DirectSummary, DirectView, FamilyView, UserStatus } from '@app/shared';
import { useSession } from '../../lib/sessionContext';
import { api, ApiError } from '../../lib/api';
import { copy, fill } from '../../copy';
import { declineLine, directName, nameless } from '../chat/inviteText';
import { cancelledOnScreen } from './gone';
import { WhyNotSheet } from './EmailInviteCard';
import { DOORS, reasonBody } from './emailInvite';
import { Avatar, Sheet, toast } from '../../components/ui';
import { MenuIcon, GearIcon } from '../../components/icons';
import { markSeen } from '../../lib/seen';
import { AppHeader, ChatExpand, HubHead, markRequestOpened, refreshDirect, useDirect } from '../entry/Shell';
import { RoomReader } from '../chat/InviteRoom';
import { Centered, Conversation, placeUnderGear } from '../chat/ChatScreen';
import { useChat } from '../chat/useChat';
import { ReportSheet, type ReportTarget } from '../chat/sheets';
import { BackgroundItems } from '../chat/Background';
import '../chat/chat.css';

const POLL_MS = 5000;

export function DirectScreen() {
  const chatId = Number(useParams().id);
  return <DirectPerson key={chatId} chatId={chatId} />;
}

function DirectPerson({ chatId }: { chatId: number }) {
  const { me, ensure, loading, ageBand } = useSession();
  const navigate = useNavigate();
  const [view, setView] = useState<DirectView | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [why, setWhy] = useState<string | null>(null);
  const shown = useRef(false);
  const whyOpen = useRef(false);
  whyOpen.current = why != null;

  const home = () => (shown.current = false, refreshDirect(), void navigate('/', { replace: true }));
  const load = useCallback(async () => {
    try {
      if (chatId < 0) {
        const list = await api.get<DirectSummary[]>('/api/direct');
        const shared = list.find((d) => d.familyAsk === -chatId);
        if (shared) return void navigate(`/dm/${shared.id}`, { replace: true });
        const fam = await api.get<FamilyView>('/api/family');
        const r = fam.parents.find((p) => p.id === -chatId && p.state === 'incoming');
        if (!r) {
          return setNotFound(true);
        }
        const other = { id: null, handle: r.handle, avatar: r.avatar, avatarUrl: null, status: null, shoutOut: null, shortIntro: null };
        return setView({ id: chatId, family: r.id, familyKey: list.find((d) => d.family === r.id)?.familyKey, other, state: 'incoming', unread: true, lastAt: '', muted: false, accepted: false, opened: false });
      }
      const v = await api.get<DirectView>(`/api/direct/${chatId}`);
      if (cancelledOnScreen(v.state, shown.current, whyOpen.current)) return home();
      setView(v);
      shown.current = v.state !== 'none';
    } catch (e) {
      if (!(e instanceof ApiError && (e.status === 400 || e.status === 404 || e.status === 422))) return;
      if (shown.current && !whyOpen.current) return home();
      setNotFound(true);
    }
  }, [chatId, navigate]);

  const wasIn = useRef(false);
  useEffect(() => {
    if (me) wasIn.current = true;
    else if (wasIn.current) return void navigate('/', { replace: true });
    if (!loading && !me) void ensure({ title: copy.signIn.heading, next: `/dm/${chatId}`, guestFirst: true }).then((m) => !m && navigate('/', { replace: true }));
  }, [loading, me, ensure, chatId, navigate]);

  useEffect(() => {
    setView(null);
    setNotFound(false);
    if (me) void load();
  }, [me?.id, load]);

  useEffect(() => {
    const f = () => void load();
    addEventListener('pc-direct', f);
    return () => removeEventListener('pc-direct', f);
  }, [load]);

  const listed = useDirect().find((d) => d.id === chatId)?.familyAsk;
  const wasListed = useRef(false);
  useEffect(() => {
    if (me && (listed != null || wasListed.current)) void load();
    wasListed.current = listed != null;
  }, [listed]);

  const pending = view?.state === 'waiting' || view?.state === 'incoming';
  useEffect(() => {
    if (!pending) return;
    const t = setInterval(() => !document.hidden && void load(), POLL_MS);
    return () => clearInterval(t);
  }, [pending, load]);

  if (!me) return <AppHeader />;
  const sheet = why != null && <WhyNotSheet name={why} noNote={ageBand === 'teen'} send={(reason, note) => api.post(DOORS.reason, reasonBody({ chatId }, reason, note))} onClose={() => (setWhy(null), navigate('/', { replace: true }))} />;
  if (notFound) return <><Centered title={copy.list.notFound} action={<Link className="btn" to="/">{copy.inactive.find}</Link>} />{sheet}</>;
  return <><DirectChat view={view} chatId={chatId} reload={load} askWhy={setWhy} />{sheet}</>;
}

function OpenChat({ chatId, reload, head, otherId, sheets, ...bits }: { chatId: number; reload: () => Promise<void>; head: (status: UserStatus | null) => React.ReactNode; otherId: number | null; foot: React.ReactNode | null; note?: React.ReactNode; noAttach?: string; sheets: (chat: ReturnType<typeof useChat>) => React.ReactNode; empty?: React.ReactNode; declined?: boolean; mutedIds: number[]; other?: { id: number | null; handle: string | null; avatar: string | null; avatarUrl: string | null }; starterId: number | null; shoutOut: string | null; stars?: number; name: string; anon?: true }) {
  const { me } = useSession();
  const chat = useChat(chatId, me?.id, reload);
  const status = (otherId != null && chat.statuses.get(otherId)) || null;
  return <Conversation groupId={chatId} chat={chat} direct={{ ...bits, sheets: sheets(chat), head: head(status), reload }} />;
}

const waitParts = (email: string) => { const [a = '', b = ''] = copy.direct.waitingEmail.split('[email]'); return <>{a}<bdi>{email}</bdi>{b}</>; };

function DirectChat({ view, chatId, reload, askWhy }: { view: DirectView | null; chatId: number; reload: () => Promise<void>; askWhy: (name: string) => void }) {
  const navigate = useNavigate();
  const [more, setMore] = useState(false);
  const gearMenu = useRef<HTMLDivElement>(null);
  const gearMenuId = useId();
  const pick = (run: () => void) => () => (gearMenu.current?.hidePopover(), run());
  const [blocking, setBlocking] = useState<false | 'chat' | 'family'>(false);
  const [deleting, setDeleting] = useState(false);
  const [report, setReport] = useState<ReportTarget | null>(null);
  const [busy, setBusy] = useState(false);
  const { me, acting, refresh } = useSession();
  const stateRef = useRef<HTMLDivElement>(null);
  const moveFocus = useRef(false);
  const focusHead = useRef((useLocation().state as { focusHead?: true } | null)?.focusHead === true);
  useEffect(() => {
    if (!focusHead.current || !view) return;
    focusHead.current = false;
    document.querySelector<HTMLElement>('.pc-chat-header h1')?.focus();
  }, [view]);
  const noName = Boolean(view && nameless(view));
  const name = view ? (nameless(view) ?? directName(view.email, view.other.handle, copy.chat.deletedMember)) : '';
  useTitle(name);
  const otherId = view?.other.id ?? null;
  const hubLine = __HUB__ ? useContext(HubHead)?.line?.(chatId) : undefined;
  const hubEmpty = __HUB__ ? useContext(HubHead)?.empty?.(chatId) : undefined;
  const hubStrips = __HUB__ ? useContext(HubHead)?.strips : undefined;
  const hubProfile = __HUB__ ? useContext(HubHead)?.profile : undefined;
  const state = view?.state;

  useEffect(() => {
    if (state === 'incoming') markRequestOpened(chatId);
  }, [state, chatId]);

  useEffect(() => {
    if (!moveFocus.current) return;
    moveFocus.current = false;
    (document.getElementById('composer') ?? stateRef.current)?.focus();
  }, [state]);

  const act = async (run: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await run();
      moveFocus.current = true;
      await reload();
    } catch {
      moveFocus.current = false;
      toast(copy.errors.generic);
    } finally {
      setBusy(false);
    }
  };
  const base = `/api/direct/${chatId}`;
  const ask = () => act(() => api.post('/api/direct', { userId: otherId, as: view?.anon ? 'anon' : 'real' }));
  const cancel = () => act(() => api.del(`${base}/request`));
  const accept = () => act(() => api.post(`${base}/accept`));
  const unblock = () => act(() => api.del(`${base}/block`));
  const mute = () => act(() => (view?.muted ? api.del(`/api/mutes/${otherId}`) : api.post(`/api/mutes/${otherId}`)));
  const leave = async (what: 'decline' | 'block') => {
    setBusy(true);
    try {
      await api.post(`${base}/${what}`);
      if (what === 'decline' && !acting) return askWhy(name);
      navigate('/', { replace: what === 'block' });
    } catch {
      toast(copy.errors.generic);
      setBusy(false);
    }
  };

  const remove = async () => {
    setBusy(true);
    try {
      await api.del(base);
      refreshDirect();
      navigate('/', { replace: true });
    } catch {
      toast(copy.errors.generic);
      setBusy(false);
    }
  };

  const family = view?.family;
  const pinned = view?.familyAsk;
  const familyKey = view?.familyKey;
  useEffect(() => {
    if (me && familyKey) markSeen(me.id, [familyKey]);
  }, [me, familyKey]);
  const answerFamily = async (what: 'accept' | 'decline' | 'block') => {
    setBusy(true);
    try {
      const r = await api.post<{ chatId?: number }>(`/api/family/${family ?? pinned}/${what}`);
      refreshDirect();
      void refresh().catch(() => undefined);
      if (pinned != null) return void (await reload(), setBusy(false));
      navigate(what === 'accept' && r.chatId ? `/dm/${r.chatId}` : '/', { replace: true });
    } catch {
      toast(copy.errors.generic);
      setBusy(false);
    }
  };

  const line =
    state === 'waiting' ? (view?.email ? fill(copy.direct.waitingEmail, { email: name }) : fill(copy.direct.waiting, { name }))
    : state === 'incoming' ? (family ? fill(copy.family.incoming, { username: name }) : fill(copy.direct.incoming, { name }))
    : state === 'declined' ? (view && noName ? (view.invite || view.emailInvite ? copy.direct.inviteRejectedNoName : copy.direct.requestRejectedNoName) : fill(view?.invite ? copy.direct.inviteRejected : copy.direct.requestRejected, { name }))
    : state === 'blocked_by_me' ? fill(copy.direct.blocked, { name })
    : state === 'blocked_me' ? fill(copy.direct.blockedMe, { name })
    : state === 'open' ? copy.direct.empty
    : '';

  const head = (status: UserStatus | null) => (
    <>
      { }
      <p className="visually-hidden" role="status">{state === 'open' && view?.opened ? '' : line}</p>
      <header className="pc-chat-header pc-room-header">
        <ChatExpand />
        <div className="pc-chat-title pc-title-av">
          {view && <Avatar emoji={view.other.avatar} imageUrl={view.other.avatarUrl} size={40} status={status} card={family ? undefined : (view.other.handle ?? undefined)} person={family ? undefined : { id: view.other.id, chat: chatId }} />}
          {view && (view.other.shoutOut || view.other.shortIntro) ? (
            <div className="pc-title-col">
              <h1 tabIndex={-1}>{view?.email ? <bdi>{name}</bdi> : name}</h1>
              <p className="pc-title-intro"><bdi>{view.other.shoutOut || view.other.shortIntro}</bdi></p>
            </div>
          ) : (
            <h1 tabIndex={-1}>{view?.email ? <bdi>{name}</bdi> : name}</h1>
          )}
        </div>
        {__HUB__ ? (
          <>
            {view && hubProfile?.(chatId, { avatar: view.other.avatar, name })}
          </>
        ) : view && !family && acting?.mode !== 'view' && <button className="icon-btn" aria-label={copy.chat.more} aria-expanded={more} popoverTarget={gearMenuId} onClick={(e) => placeUnderGear(e.currentTarget, gearMenu.current!)}><GearIcon /></button>}
      </header>
      {hubStrips?.(chatId)}
    </>
  );
  const familyCard = (id: number, text: string, warning: string) => (
    <section className="card stack">
      <p>{text}</p>
      <p className="msg err">{warning}</p>
      {acting?.mode !== 'view' && (
        <div className="row wrap-row">
          <button className="btn small" disabled={busy} onClick={() => void answerFamily('accept')}>{copy.family.accept}</button>
          <button className="btn ghost small" disabled={busy} onClick={() => void answerFamily('decline')}>{copy.family.decline}</button>
          <button className="btn ghost small" disabled={busy} onClick={() => setBlocking('family')}>{copy.direct.block}</button>
          <button className="btn ghost small" disabled={busy} onClick={() => setReport({ familyInviteId: id })}>{copy.family.report}</button>
        </div>
      )}
      {acting?.mode !== 'view' && <p className="note">{copy.family.declineHeadsUp}</p>}
    </section>
  );
  const stateBlock = (
    <div ref={stateRef} tabIndex={-1} className="stack pc-dm-state">
      {state === 'incoming' && family ? (
        familyCard(family, line, copy.family.warning)
      ) : state === 'incoming' ? (
        <section className="card stack">
          <p>{line}</p>
          {view?.emailInvite && <p>{copy.direct.emailInvite}</p>}
          {acting?.mode !== 'view' && <div className="row wrap-row">
            <button className="btn small" disabled={busy} onClick={() => void accept()}>{copy.direct.accept}</button>
            <button className="btn ghost small" disabled={busy} onClick={() => void leave('decline')}>{copy.direct.decline}</button>
            <button className="btn ghost small" disabled={busy} onClick={() => setBlocking('chat')}>{copy.direct.block}</button>
          </div>}
        </section>
      ) : (
        line && <p className={state === 'waiting' && view?.email ? 'pc-wait-email' : undefined}>{state === 'waiting' && view?.email ? waitParts(name) : line}</p>
      )}
      {state === 'declined' && declineLine(view?.reason, view?.note) && (
        <>
          <p><bdi>{declineLine(view?.reason, view?.note)}</bdi></p>
          { }
          {acting?.mode !== 'view' && <button className="btn ghost small" onClick={() => setReport(otherId != null ? { userId: otherId, groupId: chatId } : { groupId: chatId })}>{copy.chat.menu.report}</button>}
        </>
      )}
      {state === 'declined' && <p>{copy.direct.closed}</p>}
      {state === 'waiting' && <button className="btn ghost small" disabled={busy} onClick={() => void cancel()}>{copy.direct.cancelRequest}</button>}
      {state === 'blocked_by_me' && <button className="btn ghost small" disabled={busy} onClick={() => void unblock()}>{copy.direct.unblock}</button>}
      {state === 'none' && otherId != null && <button className="btn small" disabled={busy} onClick={() => void ask()}>{copy.direct.message}</button>}
    </div>
  );
  const sheets = (chat?: ReturnType<typeof useChat>) => __HUB__ ? null : (
    <>
      { }
      <div ref={gearMenu} id={gearMenuId} popover="auto" className="pc-room-menu" onToggle={(e) => {
        const open = e.newState === 'open';
        setMore(open);
        if (open) e.currentTarget.querySelector('button')?.focus();
      }}>
        <div className="pc-menu">
          {chat && state === 'open' && <BackgroundItems groupId={chatId} direct has={Boolean(chat.background)} close={() => gearMenu.current?.hidePopover()} onSent={() => void chat.sync()} />}
          { }
          {otherId != null && (
            <>
              {state === 'blocked_by_me' ? (
                <button onClick={pick(() => void unblock())}><MenuIcon name="unblock" />{copy.direct.unblock}</button>
              ) : (
                <button onClick={pick(() => setBlocking('chat'))}><MenuIcon name="block" />{copy.direct.block}</button>
              )}
              <button onClick={pick(() => setReport({ userId: otherId, groupId: chatId }))}><MenuIcon name="report" />{copy.chat.menu.report}</button>
              <button aria-label={view?.muted ? undefined : fill(copy.chat.menu.mute, { handle: name })} onClick={pick(() => void mute())}><MenuIcon name={view?.muted ? 'unmute' : 'mute'} />{view?.muted ? copy.chat.unmute : copy.chat.menu.muteShort}</button>
            </>
          )}
          {chat?.background && <button onClick={pick(() => setReport({ groupId: chatId, background: true }))}><MenuIcon name="report" />{copy.background.report}</button>}
          {acting?.mode !== 'view' && <button className="pc-danger" onClick={pick(() => setDeleting(true))}><MenuIcon name="trash" />{copy.chat.menu.delete}</button>}
        </div>
      </div>
      <Sheet open={blocking !== false} onClose={() => setBlocking(false)} title={fill(copy.direct.blockTitle, { name })}>
        <p>{blocking === 'family' ? copy.family.chatBlockBody : copy.direct.blockBody}</p>
        <button className="btn block" disabled={busy} onClick={() => (setBlocking(false), void (blocking === 'family' ? answerFamily('block') : leave('block')))}>{copy.direct.block}</button>
        <button className="btn ghost block" onClick={() => setBlocking(false)}>{copy.direct.cancel}</button>
      </Sheet>
      <Sheet open={deleting} onClose={busy ? () => undefined : () => setDeleting(false)} closeDisabled={busy} title={copy.direct.deleteTitle}>
        <button className="btn ghost pc-danger block" disabled={busy} aria-busy={busy} onClick={() => void remove()}>{copy.chat.menu.delete}</button>
        <button className="btn ghost block" disabled={busy} onClick={() => setDeleting(false)}>{copy.direct.cancel}</button>
      </Sheet>
      <ReportSheet target={report} onClose={() => setReport(null)} />
    </>
  );

  const threaded = view?.opened || state === 'waiting' || state === 'declined';
  if (view && state === 'incoming' && !view.family)
    return (
      <>
        <RoomReader
          name={name}
          groupId={chatId}
          messages={`/api/direct/${chatId}/messages`}
          onGone={() => void reload()}
          head={head(view.other.status)}
          card={<div className="pc-composer">{stateBlock}</div>}
        />
        {sheets()}
      </>
    );
  if (view && threaded)
    return (
      <OpenChat
        chatId={chatId}
        reload={reload}
        head={head}
        otherId={otherId}
        foot={state === 'open' || state === 'waiting' ? null : <div className="pc-composer">{stateBlock}</div>}
        noAttach={state === 'waiting' ? fill(copy.direct.requestNoAttach, { name }) : __HUB__ && (view as { room?: boolean }).room ? 'Files cannot go to a room.' : undefined}
        empty={hubEmpty}
        declined={state === 'declined'}
        note={__HUB__ ? hubLine : state === 'waiting' ? <div className="pc-composer pc-dm-note">{stateBlock}</div>
          : state === 'open' && pinned != null ? <div className="pc-composer pc-dm-note">{familyCard(pinned, fill(copy.family.incoming, { username: name }), copy.family.warningHere)}</div> : undefined}
        sheets={sheets}
        name={name}
        mutedIds={view.muted && otherId != null ? [otherId] : []}
        other={view.other}
        starterId={view.other.seeded ? otherId : null}
        anon={view.anon}
        shoutOut={view.other.shoutOut}
        stars={view.other.stars}
      />
    );
  return (
    <ChatFrame kind="pc-dm">
      <main className="pc-chat" id="main">
        {head(view?.other.status ?? null)}
        { }
        {family ? <><div className="pc-list" /><div className="pc-composer">{stateBlock}</div></> : <div className="pc-list">{stateBlock}</div>}
      </main>
      {sheets()}
    </ChatFrame>
  );
}
