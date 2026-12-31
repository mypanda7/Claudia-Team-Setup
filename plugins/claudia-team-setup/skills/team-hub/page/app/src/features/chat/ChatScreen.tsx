import { Loading } from '../../components/Loading';
import { ChatFrame } from './ChatLayout';
import { showRoom } from '../entry/passed';
import { dropPage } from '../../lib/pageHistory';
import { useTitle } from '../../lib/useTitle';
import { markLeaving } from '../../lib/guestWatch';
import { flushSync } from 'react-dom';
import { Fragment, useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router';
import { still } from '../../lib/still';
import { burst, glow } from '../../lib/motion';
import { ROOM_ADDRESS, ROOM_CONSENT_VERSION, type ChildRequestCard as ChildRequestCardInfo, type GroupDetail, type MemberInfo, type MessageInfo, TAG_ALL } from '@app/shared';
import { useChatPage } from '../../lib/analytics';
import { useAskSession, useSession } from '../../lib/sessionContext';
import { refusedWhileActing, api, ApiError, APP_BASE } from '../../lib/api';
import { onKeyboard } from '../../lib/keyboard';
import { copy, fill } from '../../copy';
import { roomActions, type RoomAction } from '../../lib/roomActions';
import { Avatar, RoomMark, Sheet, toast } from '../../components/ui';
import { MenuIcon, InviteIcon, GearIcon, MembersIcon, SendIcon, UploadIcon, IncognitoIcon } from '../../components/icons';
import { AppHeader, ChatExpand, keepShut, panelShut, refreshDirect, useDirect } from '../entry/Shell';
import { AskSheet } from '../entry/AskSheet';
import { Waiting } from './Waiting';
import { waitText } from './waitText';
import { useChat, type Draft, type Item } from './useChat';
import { olderAt } from './older';
import { edges } from './edges';
import { neighbour } from './hides';
import { draftOf, keepDraft } from '../../hub/drafts';
import { rememberAddress, roomId } from '../../lib/roomId';

type MessageItem = Extract<Item, { kind: 'message' }>;
const enterSends = () => !('ontouchstart' in window) || matchMedia('(hover: hover) and (pointer: fine)').matches;
import { bumps, riseKeys, riseState } from './rise';
import { isMine, roomStars, statusFor } from './status';
import { tagAt, tagRows } from './tagAt';
import { TagList } from './TagList';
import { gone } from './gone';
import { AnonProfileSheet } from './AnonProfileSheet';
import { SpeakingAnon, useTellPill } from './anonMessage';
import { mineChanged, useOpenRoom } from '../entry/roomActivity';
import { RoomForm } from '../entry/RoomForm';
import { groupSends, groupUploads, uploadSlots, newDays, sameDay } from './bubbles';
import type { TagAt } from './LinkCard';
import { placeReaders, peopleOf, rowWidth, newestRead, INDENT, WORD } from './readers';
import { ChildRequestCard, DayLine, useQuietLog, EditVoteCard, editTitle, MessageBubble, ReadRow, type Reader, PendingPart, PendingUpload, RejoinCard, RequestBar, SendBubble, removedToast, SystemLine, useAnnouncer, useCountdown, VoteCard, VoteStrip } from './parts';
import { placeRecords, queueAt } from './requestQueue';
import { AttachMenu } from './AttachMenu';
import { useFileDrop } from './fileDrop';
import { HeldFiles } from './HeldFiles';
import { Leaving } from '../../lib/leaving';
import { BlockSheet, DeleteSheet, EmojiPanel, FilePickers, GifSheet, InviteSheet, MemberActions, MemberHoverCard, MemberPop, MembersList, MessageMenu, ReportSheet, type ReportTarget, type Pickers, type ProfileWho, StartVoteSheet, useMemberHover } from './sheets';
import { InviteScreen, NameOnly, RoomReader } from './InviteRoom';
import { videoPlaying } from './VideoPlayer';
import { dropUpload, MAX_PICK, retryText, startFile, startUpload, startVideo, uploads, watchUploads } from './uploads';
import { MediaViewer, type ViewerOpen } from './MediaViewer';
import { RevealContext, useRevealState } from './reveal';
import { useHeaderVar } from '../../lib/useHeaderVar';
import { useVoteFold } from './useVoteFold';
import { markSeen } from '../../lib/seen';
import { PushAsk } from '../entry/Pushes';
import { knownEmpty } from './knownEmpty';
import { BackgroundCard, BackgroundItems, backgroundTitle, ChatBackground, Preview } from './Background';
import { blockedCls, blockedProps, useBlocked } from './Decide';
import { AdStrip } from '../ads/AdPlaces';
import './chat.css';

function reload() {
  markLeaving();
  window.location.reload();
}

export function ChatScreen({ groupId: fixedId }: { groupId?: number } = {}) {
  useChatPage();
  const { id } = useParams();
  const [, found] = useState(0);
  const groupId = roomId(fixedId ?? id);
  if (groupId === null) return fixedId === undefined && id && ROOM_ADDRESS.test(id) ? <ByAddress key={id} address={id} onFound={() => found((n) => n + 1)} /> : <NoRoom />;
  return <Room key={groupId} groupId={groupId} fixedId={fixedId} />;
}

function ByAddress({ address, onFound }: { address: string; onFound: () => void }) {
  const { me, acting, ensure, loading } = useSession();
  const navigate = useNavigate();
  const [state, setState] = useState<'wait' | 'ask' | 'peek' | 'gone' | 'found' | 'stuck'>('wait');
  const [tries, setTries] = useState(0);
  const peeking = state === 'peek' && !acting && !(me?.accepted && me.ageAsked);
  useEffect(() => {
    if (loading || peeking) return;
    let live = true;
    if (!me) {
      const signIn = () => void (setState('ask'), ensure({ title: copy.signIn.heading, next: `/g/${address}`, guestFirst: true }).then((m) => !m && navigate('/', { replace: true })));
      api.get<{ peek?: boolean }>(`/api/invites/${address}`).then(
        (i) => live && (i.peek ? setState('peek') : signIn()),
        () => live && signIn(),
      );
      return () => void (live = false);
    }
    let timer: ReturnType<typeof setTimeout>;
    const look = () =>
      api.get<GroupDetail>(`/api/groups/${address}`).then(
        (d) => live && (rememberAddress(address, d.id), setState('found'), onFound()),
        (e: unknown) => {
          if (!live) return;
          if (e instanceof ApiError && e.status === 404) setState('gone');
          else {
            setState('stuck');
            timer = setTimeout(look, 3000);
          }
        },
      );
    void look();
    return () => { live = false; clearTimeout(timer); };
  }, [loading, me?.id, address, peeking, tries]);
  if (peeking) return <InviteScreen address={address} />;
  return state === 'gone' ? <NoRoom /> : <RoomWaits key={address} ring={state !== 'stuck' && (Boolean(me) || state !== 'ask')} again={() => setTries((n) => n + 1)} />;
}

function RoomWaits({ ring = true, again }: { ring?: boolean; again: () => unknown }) {
  useTellPill(null);
  return <><AppHeader />{ring && <Loading full again={again} />}</>;
}

const NoRoom = () => <Centered title={copy.list.notFound} action={<Link className="btn" to="/">{copy.inactive.find}</Link>} />;

function Room({ groupId, fixedId }: { groupId: number; fixedId?: number }) {
  const { me, ensure, loading } = useSession();
  const askSession = useAskSession();
  const navigate = useNavigate();
  const chat = useChat(groupId, me?.id);
  const loc = useLocation();
  useLayoutEffect(() => showRoom(groupId), [groupId]);

  const link = chat.detail?.id === groupId ? chat.detail.address : undefined;
  useEffect(() => {
    if (fixedId !== undefined || !link) return;
    const part = location.pathname.startsWith(`${APP_BASE}/g/`) ? location.pathname.slice(`${APP_BASE}/g/`.length) : '';
    if (!part || part === link || roomId(part) !== groupId) return;
    rememberAddress(link, groupId);
    history.replaceState(history.state, '', `${APP_BASE}/g/${link}${location.search}${location.hash}`);
  }, [link, loc.key, groupId, fixedId]);

  useEffect(() => {
    if (me) api.put('/api/me/last-group', { groupId }).catch(() => undefined);
  }, [me?.id, groupId]);

  const wasIn = useRef(false);
  useEffect(() => {
    if (me) wasIn.current = true;
    else if (wasIn.current) return void dropPage().then(() => navigate('/', { replace: true }));
    if (!loading && !me) void ensure({ title: copy.signIn.heading, next: `/g/${groupId}`, guestFirst: true }).then((m) => !m && navigate('/', { replace: true }));
  }, [loading, me, ensure, groupId, navigate]);

  const { canJoin, reload: reloadDetail } = chat;
  const nameOnly = Boolean(chat.detail && ('request' in chat.detail || 'joinAgain' in chat.detail));
  useEffect(() => {
    if (nameOnly && (canJoin || chat.myState === 'member')) void reloadDetail();
  }, [canJoin, chat.myState, nameOnly, reloadDetail]);

  const wasMember = useRef<number | null>(null);
  useEffect(() => {
    if (chat.myState === 'member') wasMember.current = groupId;
    else if (chat.myState === 'not_member' && wasMember.current === groupId && !fixedId) void dropPage().then(() => navigate('/', { replace: true }));
  }, [chat.myState, groupId, fixedId, navigate]);

  const waitedFor = useRef<number | null>(null);
  useEffect(() => {
    if (chat.joinAgain === 'waiting') waitedFor.current = groupId;
    else if (chat.myState === 'member' && waitedFor.current === groupId) {
      waitedFor.current = null;
      toast(copy.joinAgain.back);
    }
  }, [chat.joinAgain, chat.myState, groupId]);

  if (!me) return <><AppHeader />{loading && <Loading full again={askSession} />}</>;
  if (chat.notFound) return <NoRoom />;
  if (chat.myState === 'deleted' || chat.detail?.deleted)
    return (
      <Centered
        title={chat.deletedByVote || chat.detail?.deletedByVote ? copy.inactive.votedOut : copy.inactive.deleted}
        action={
          <div className="stack" style={{ width: '100%', maxWidth: 360 }}>
            <Link className="btn" to="/create">{copy.list.create}</Link>
            <Link className="btn ghost" to="/">{copy.inactive.find}</Link>
          </div>
        }
      />
    );
  if (chat.myState === 'not_member' && chat.joinAgain) {
    if (!chat.detail) return <><AppHeader />{!chat.detailFailed && <Loading key={groupId} full again={chat.again} />}</>;
    return <JoinAgainRoom key={groupId} groupId={groupId} name={chat.detail.name} state={chat.joinAgain} onChange={chat.sync} />;
  }
  if (chat.canJoin && (chat.myState === 'removed' || chat.myState === 'not_member')) {
    const d = chat.detail;
    if (!d || 'request' in d || 'joinAgain' in d) return <><AppHeader />{!chat.detailFailed && <Loading key={groupId} full again={chat.again} />}</>;
    return (
      <RoomReader
        key={groupId}
        name={d.name}
        look={d}
        groupId={groupId}
        messages={`/api/groups/${groupId}/preview`}
        rules={d.rules}
        title={fill(copy.chat.welcomeTitle, { group: d.name })}
        join={chat.joinAs === 'anon' ? undefined : async () => {
          await api.post(`/api/groups/${groupId}/join`, { consent: ROOM_CONSENT_VERSION });
          reload();
        }}
        joinAnon={me && !me.isGuest && chat.joinAs !== 'real' ? async () => {
          await api.post(`/api/groups/${groupId}/join`, { consent: ROOM_CONSENT_VERSION, anon: true });
          reload();
        } : undefined}
        onGone={() => void chat.sync()}
      />
    );
  }
  if (chat.myState === 'removed') return <RemovedScreen groupId={groupId} name={chat.detail?.name ?? ''} removal={chat.myRemoval} myRequest={chat.myRequest} retryAt={chat.retryAt} parentNeeded={chat.parentNeeded} onChange={chat.sync} />;
  const asked = chat.myRequest;
  if (chat.myState === 'not_member' && asked?.state === 'pending' && chat.detail?.joinMode === 'confidential') {
    return <ConfidentialWait key={groupId} groupId={groupId} name={chat.detail.name} request={asked} onChange={chat.sync} />;
  }
  if (chat.myState === 'not_member' && asked?.state === 'pending' && (asked.kind === 'ask_to_join' || asked.kind === 'ask_for_invite')) {
    if (!chat.detail) return <><AppHeader />{!chat.detailFailed && <Loading key={groupId} full again={chat.again} />}</>;
    return <PendingRoom key={groupId} groupId={groupId} room={chat.detail} request={asked} onChange={chat.sync} />;
  }
  if (chat.myState === 'not_member') return <NotMember groupId={groupId} name={chat.detail?.name ?? ''} myRequest={chat.myRequest} retryAt={chat.retryAt} parentNeeded={chat.parentNeeded} onChange={chat.sync} />;
  if (chat.myState === 'member' && nameOnly) return <RoomWaits key={groupId} ring={!knownEmpty.has(groupId) && !chat.detailFailed} again={chat.again} />;
  return <Conversation groupId={groupId} chat={chat} />;
}

export function placeUnderGear(gear: HTMLElement, menu: HTMLElement) {
  const r = gear.getBoundingClientRect();
  Object.assign(menu.style, { top: `${r.bottom + 4}px`, right: `${Math.max(8, document.documentElement.clientWidth - r.right)}px` });
}

export function Centered({ title, body, action }: { title: string; body?: React.ReactNode; action?: React.ReactNode }) {
  useTitle(title);
  return (
    <>
      <AppHeader />
      <main className="pc-centered wrap" id="main" style={{ minHeight: 'calc(100dvh - 57px - var(--inset-top))' }}>
        <h1>{title}</h1>
        {body}
        {action}
      </main>
    </>
  );
}

function RemovedScreen({ groupId, name, removal, myRequest, retryAt, parentNeeded, onChange }: { groupId: number; name: string; removal: ReturnType<typeof useChat>['myRemoval']; myRequest: ReturnType<typeof useChat>['myRequest']; retryAt: string | null; parentNeeded: boolean; onChange: () => Promise<void> }) {
  const [cancelled, setCancelled] = useState(false);
  const pending = myRequest?.state === 'pending' && !cancelled;
  const { me } = useSession();
  const [asking, setAsking] = useState(false);
  const againLabel = removal?.direct ? copy.removed.enter : copy.removed.ask;
  const asked = async () => {
    setAsking(false);
    setCancelled(false);
    await onChange();
  };
  const cancel = async () => {
    try {
      await api.del(`/api/groups/${groupId}/request`);
    } catch {
      toast(copy.errors.generic);
      return onChange();
    }
    setCancelled(true);
    await onChange();
  };
  return (
    <Centered
      title={fill(copy.removed.title, { group: name })}
      body={
        <>
          <p>{removal?.direct ? copy.removed.staffDirect : removal?.staff ? copy.removed.staff : [copy.removed.body, removal?.replied && copy.removed.replied, copy.removed.rejoin].filter(Boolean).join(' ')}</p>
          {pending && <p className="msg ok" role="status">{myRequest?.parent === 'waiting' ? copy.entry.asked : copy.list.requestSent}</p>}
          {pending && myRequest && <Waiting groupId={groupId} request={myRequest} onChange={onChange} />}
          {!pending && parentNeeded && <p className="msg" role="status">{copy.entry.parentNeeded}</p>}
          {!pending && myRequest?.parent === 'no' && <p className="msg" role="status">{copy.entry.parentNo}</p>}
          {!pending && <WaitLine declined={myRequest?.state === 'declined'} retryAt={retryAt} />}
          {cancelled && <p className="msg ok" role="status">{copy.removed.cancelled}</p>}
        </>
      }
      action={
        <div className="stack" style={{ width: '100%', maxWidth: 360 }}>
          {pending ? (
            <>
              {myRequest?.parent === 'waiting' && <button className="btn" disabled>{copy.entry.waiting}</button>}
              <button className="btn ghost" onClick={() => void cancel()}>{copy.removed.cancel}</button>
            </>
          ) : (
            <button className="btn" disabled={Boolean(retryAt) || parentNeeded} onClick={() => setAsking(true)}>{againLabel}</button>
          )}
          <Link className="btn ghost" to="/">{copy.removed.find}</Link>
          {asking && <AskSheet groupId={groupId} title={againLabel} noText={Boolean(me?.isGuest && me.ageBand === 'teen')} onClose={() => setAsking(false)} onSent={() => void asked()} onIn={() => void asked()} />}
        </div>
      }
    />
  );
}

const askedWords = (r: { invited?: true }) => (r.invited ? copy.family.askingParent : copy.entry.asked);
const refusedWords = (r: { invited?: true }) => (r.invited ? copy.family.askRefused : copy.entry.parentNo);

function WaitLine({ declined, retryAt }: { declined: boolean; retryAt: string | null }) {
  if (!declined && !retryAt) return null;
  const line = !retryAt ? copy.waiting.turnedDown : declined ? copy.waiting.turnedDownWait : copy.waiting.hangTight;
  return <p role="status">{fill(line, { time: retryAt ? waitText(retryAt) : '' })}</p>;
}

function NotMember({ groupId, name, myRequest, retryAt, parentNeeded, onChange }: { groupId: number; name: string; myRequest: ReturnType<typeof useChat>['myRequest']; retryAt: string | null; parentNeeded: boolean; onChange: () => Promise<void> }) {
  const { me } = useSession();
  const [asking, setAsking] = useState(false);
  const pending = myRequest?.state === 'pending';
  const teen = me?.ageBand === 'teen';
  const asked = async () => {
    setAsking(false);
    await onChange();
  };
  return (
    <Centered
      title={name}
      body={
        pending && myRequest ? (
          <>
            <p className="msg ok" role="status">{myRequest.parent === 'waiting' ? askedWords(myRequest) : copy.list.requestSent}</p>
            <Waiting groupId={groupId} request={myRequest} onChange={onChange} />
          </>
        ) : (
          <>
            {parentNeeded && <p className="msg" role="status">{copy.entry.parentNeeded}</p>}
            {myRequest?.parent === 'no' && <p className="msg" role="status">{refusedWords(myRequest)}</p>}
            <WaitLine declined={myRequest?.state === 'declined'} retryAt={retryAt} />
          </>
        )
      }
      action={
        <div className="stack" style={{ width: '100%', maxWidth: 360 }}>
          {pending ? (
            <>
              {myRequest?.parent === 'waiting' && <button className="btn" disabled>{copy.entry.waiting}</button>}
              <button className="btn ghost" onClick={() => void api.del(`/api/groups/${groupId}/request`).then(onChange)}>{copy.list.cancelRequest}</button>
            </>
          ) : (
            <button className="btn" disabled={Boolean(retryAt) || parentNeeded} onClick={() => setAsking(true)}>{teen ? copy.list.askForInvite : copy.list.askToJoin}</button>
          )}
          <Link className="btn ghost" to="/">{copy.inactive.find}</Link>
          {asking && <AskSheet groupId={groupId} title={teen ? copy.list.askForInvite : fill(copy.ask.title, { room: name })} noText={Boolean(teen && me?.isGuest)} onClose={() => setAsking(false)} onSent={() => void asked()} onIn={() => void asked()} />}
        </div>
      }
    />
  );
}

function JoinAgainRoom({ groupId, name, state, onChange }: { groupId: number; name: string; state: NonNullable<ReturnType<typeof useChat>['joinAgain']>; onChange: () => Promise<void> }) {
  const { acting } = useSession();
  const [busy, setBusy] = useState(false);
  const ask = async () => {
    setBusy(true);
    try {
      await api.post(`/api/groups/${groupId}/join-again`, { consent: ROOM_CONSENT_VERSION });
      mineChanged();
      await onChange();
    } catch {
      toast(copy.errors.generic);
    } finally {
      setBusy(false);
    }
  };
  const words = copy.joinAgain;
  const waiting = state === 'waiting';
  return (
    <NameOnly name={name}>
      <section className="card pc-invite-card">
        <div className="pc-invite-body">
          <p>{words.page}</p>
          {waiting && <p className="msg ok" role="status">{words.sent}</p>}
          {state === 'no' && <p className="msg" role="status">{words.notNow}</p>}
          {state === 'no_parent' && <p className="msg">{words.noParent}</p>}
        </div>
        <button className="btn block" disabled={busy || acting?.mode === 'view' || waiting || state === 'no_parent'} onClick={() => void ask()}>{waiting ? words.waiting : words.enter}</button>
        <Link className="btn ghost block" to="/">{copy.waiting.backHome}</Link>
      </section>
    </NameOnly>
  );
}

function ConfidentialWait({ groupId, name, request, onChange }: { groupId: number; name: string; request: NonNullable<ReturnType<typeof useChat>['myRequest']>; onChange: () => Promise<void> }) {
  const navigate = useNavigate();
  const cancel = async () => {
    await api.del(`/api/groups/${groupId}/request`).catch(() => undefined);
    mineChanged();
    navigate('/');
  };
  return (
    <NameOnly name={name}>
      <section className="card pc-invite-card">
        <div className="pc-invite-body">
          <p className="msg ok" role="status">{request.parent === 'waiting' ? askedWords(request) : copy.confidential.sent}</p>
          <Waiting groupId={groupId} request={request} onChange={onChange} />
        </div>
        {request.parent === 'waiting' && <button className="btn block" disabled>{copy.entry.waiting}</button>}
        <button className="btn ghost block" onClick={() => void cancel()}>{copy.list.cancelRequest}</button>
        <Link className="btn ghost block" to="/">{copy.waiting.backHome}</Link>
      </section>
    </NameOnly>
  );
}

function PendingRoom({ groupId, room, request, onChange }: { groupId: number; room: NonNullable<ReturnType<typeof useChat>['detail']>; request: NonNullable<ReturnType<typeof useChat>['myRequest']>; onChange: () => Promise<void> }) {
  useTitle(room.name);
  const chatBox = useHeaderVar();
  const gearMenu = useRef<HTMLDivElement>(null);
  const gearMenuId = useId();
  const [more, setMore] = useState(false);
  const cancel = async () => {
    gearMenu.current?.hidePopover?.();
    await api.del(`/api/groups/${groupId}/request`).catch(() => undefined);
    await onChange();
    mineChanged();
  };
  return (
    <ChatFrame kind="pc-panel-off" currentId={groupId}>
      <main className="pc-chat" id="main" ref={chatBox}>
        <header className="pc-chat-header pc-room-header">
          <ChatExpand />
          <div className="pc-chat-title pc-title-block">
            <RoomMark emoji={room.emoji} url={room.pictureUrl} size={40} card={room.name} about={room.description} topic={room.topicLabel} />
            <div className="pc-title-col">
              <h1>{room.name}</h1>
            </div>
          </div>
          <button className="icon-btn" aria-label={copy.chat.more} aria-expanded={more} popoverTarget={gearMenuId} onClick={(e) => placeUnderGear(e.currentTarget, gearMenu.current!)}><GearIcon /></button>
        </header>
        <div className="pc-list pc-stand" aria-hidden="true">
          <div className="pc-list-inner">
            {[62, 44, 70, 38, 56, 66, 48].map((w, i) => <span key={w} className={i % 3 === 2 ? 'mine' : undefined} style={{ width: `${w}%` }} />)}
          </div>
        </div>
        <section className="card pc-invite-card pc-pending-card">
          <div className="pc-invite-body">
            <p className="msg ok" role="status">{request.parent === 'waiting' ? askedWords(request) : copy.list.requestSent}</p>
            <Waiting groupId={groupId} request={request} onChange={onChange} />
          </div>
          {request.parent === 'waiting' && <button className="btn block" disabled>{copy.entry.waiting}</button>}
          <button className="btn ghost block" onClick={() => void cancel()}>{copy.list.cancelRequest}</button>
        </section>
      </main>
      <div ref={gearMenu} id={gearMenuId} popover="auto" className="pc-room-menu" onToggle={(e) => {
        const open = e.newState === 'open';
        setMore(open);
        if (open) e.currentTarget.querySelector('button')?.focus();
      }}>
        <div className="pc-menu">
          <button onClick={() => void cancel()}><MenuIcon name="leave" />{copy.list.cancelRequest}</button>
        </div>
      </div>
    </ChatFrame>
  );
}

export interface DirectBits {
  head: React.ReactNode;
  foot: React.ReactNode | null;
  note?: React.ReactNode;
  sheets: React.ReactNode;
  empty?: React.ReactNode;
  declined?: boolean;
  noAttach?: string;
  mutedIds: number[];
  other?: { id: number | null; handle: string | null; avatar: string | null; avatarUrl: string | null };
  starterId?: number | null;
  shoutOut?: string | null;
  stars?: number;
  anon?: true;
  name: string;
  reload: () => Promise<void>;
}

const keyOf = (x: Item) => (x.kind === 'system' ? x.id : x.clientId ?? x.m.id);

export function Conversation({ groupId, chat, direct }: { groupId: number; chat: ReturnType<typeof useChat>; direct?: DirectBits }) {
  useOpenRoom(direct ? null : groupId);
  const { me, acting } = useSession();
  const actBlock = useBlocked();
  const navigate = useNavigate();
  const listRef = useRef<HTMLDivElement>(null);
  const [atBottom, setAtBottom] = useState(true);
  const [unreadFrom, setUnreadFrom] = useState<number | null>(null);
  const [text, setText0] = useState(() => (me ? draftOf(groupId, me.id) : ''));
  const setText = (t: string) => (setText0(t), me && editId.current == null && keepDraft(groupId, t, me.id));
  const [far, setFar] = useState(false);
  const [replyTo, setReplyTo] = useState<MessageInfo | null>(null);
  const [caret, setCaret] = useState(-1);
  const [tagSel, setTagSel] = useState(0);
  const [tagShut, setTagShut] = useState<number | null>(null);
  const readCaret = (el: HTMLTextAreaElement) => setCaret(el.selectionStart === el.selectionEnd ? el.selectionStart : -1);
  const [menu, setMenu] = useState<MessageInfo | null>(null);
  const [editMsg, setEditMsg] = useState<{ m: MessageInfo; saved: string; busy: boolean; failed: boolean } | null>(null);
  const editId = useRef<number | null>(null);
  editId.current = editMsg?.m.id ?? null;
  const menuAnchor = useRef<HTMLElement | null>(null);
  const [deleting, setDeleting] = useState<MessageInfo | null>(null);
  const focusRow = useRef<number | null>(null);
  const [report, setReport] = useState<ReportTarget | null>(null);
  const [more, setMore] = useState(false);
  const gearMenu = useRef<HTMLDivElement>(null);
  const gearMenuId = useId();
  const [inviting, setInviting] = useState<number | null>(null);
  const [editing, setEditing] = useState<number | null>(null);
  const [leaving, setLeaving] = useState<number | null>(null);
  const stay = useRef<HTMLButtonElement>(null);
  useEffect(() => stay.current?.focus(), [leaving]);
  const [rules, setRules] = useState(false);
  const [membersOpen, setMembersOpen] = useState(false);
  const [panelOff, setPanelOff] = useState(() => panelShut('pc-members-shut'));
  const membersBtn = useRef<HTMLButtonElement>(null);
  const membersClose = useRef<HTMLButtonElement>(null);
  const shutMembers = (next: boolean) => {
    keepShut('pc-members-shut', next);
    flushSync(() => setPanelOff(next));
    (next ? membersBtn : membersClose).current?.focus();
  };
  const wideQuery = '(min-width: 1280px)';
  const [wide, setWide] = useState(() => matchMedia(wideQuery).matches);
  useEffect(() => {
    const mq = matchMedia(wideQuery);
    const onChange = () => setWide(mq.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);
  const [voteTarget, setVoteTarget] = useState<{ userId: number; handle: string } | null>(null);
  const [gifOpen, setGifOpen] = useState(false);
  const [emojiOpen, setEmojiOpen] = useState<false | 'pointer' | 'key'>(false);
  const chatBox = useHeaderVar();
  useLayoutEffect(() => {
    if (still()) return;
    const from = matchMedia('(min-width: 768px)').matches ? { opacity: 0 } : { opacity: 0, translate: '16px 0' };
    chatBox.current?.animate?.([from, {}], { duration: 220, easing: 'cubic-bezier(.2,.8,.2,1)' });
  }, [groupId]);
  const closeEmoji = useCallback(() => setEmojiOpen(false), []);
  const pickers = useRef<Pickers>(null);
  const composer = useRef<HTMLTextAreaElement>(null);
  const [pasted, setPasted] = useState<{ chat: number; files: File[] }>({ chat: groupId, files: [] });
  const held = pasted.chat === groupId && !direct?.noAttach ? pasted.files : [];
  const hold = (files: File[]) => {
    if (direct?.foot || !files.length || editId.current != null) return;
    if (direct?.noAttach) return void toast(direct.noAttach);
    const all = [...held, ...files];
    if (all.length > MAX_PICK) toast(copy.chat.fileMax);
    setPasted({ chat: groupId, files: all.slice(0, MAX_PICK) });
    if (enterSends()) composer.current?.focus();
  };
  const dragging = useFileDrop(hold, !direct?.foot && !direct?.noAttach && !editMsg);
  const [viewer, setViewer] = useState<ViewerOpen | null>(null);
  const reveal = useRevealState(groupId);
  const [profile, setProfile] = useState<ProfileWho | null>(null);
  const canView = !__HUB__ && Boolean(me && !me.isGuest);
  const [blocking, setBlocking] = useState<ProfileWho | null>(null);
  const [mutes, setMutes] = useState<Set<number>>(new Set());
  const [blocked, setBlocked] = useState<Set<number>>(new Set());
  const [bannerHidden, setBannerHidden] = useState(false);
  const [membersKey, setMembersKey] = useState(0);
  const [members, setMembers] = useState<MemberInfo[]>([]);
  const [here, setHere] = useState<ReadonlySet<number> | null>(null);
  const hover = useMemberHover(groupId);
  useEffect(() => {
    if (!__HUB__) return;
    const drop = () => setReplyTo(null);
    addEventListener('pc-hub-answer', drop);
    return () => removeEventListener('pc-hub-answer', drop);
  }, []);
  const [shownId, setShownId] = useState(groupId);
  if (shownId !== groupId) {
    setShownId(groupId);
    setText0(me ? draftOf(groupId, me.id) : '');
    setReplyTo(null);
    setEditMsg(null);
    setMembers([]);
    setHere(null);
    setMutes(new Set());
  }
  useLayoutEffect(() => {
    const el = composer.current;
    if (!el || CSS.supports('field-sizing', 'content')) return;
    el.style.height = 'auto';
    el.style.height = `${el.scrollHeight}px`;
  }, [text, held.length, groupId, editMsg?.m.id]);
  const at = __HUB__ || direct ? null : tagAt(text, caret);
  const tags = at && at.start !== tagShut && !emojiOpen ? tagRows(members, at.q, (id) => isMine(me, id)) : [];
  const sel = tagSel < tags.length ? tagSel : 0;
  const pickTag = (name: string) => {
    const el = composer.current;
    const next = `${text.slice(0, at!.start)}@${name} ${text.slice(caret)}`;
    if (next.length > 4000) return;
    const end = at!.start + name.length + 2;
    setText(next);
    setCaret(end);
    requestAnimationFrame(() => el?.setSelectionRange(end, end));
  };
  const stick = chat.atEnd;
  const lastTop = useRef(0);
  const anchor = useRef<{ node: Element; off: number; bottom: number } | null>(null);
  const firstKey = useRef<string | number | null>(null);
  const lastKey = useRef<string | number | null>(null);

  const d = chat.detail;
  const asAnon = Boolean(direct ? direct.anon : d?.anon);
  const self = me && (asAnon && me.anon ? { ...me.anon } : me);
  const [switching, setSwitching] = useState<{ room: number; on: boolean } | null>(null);
  const [switchFailed, setSwitchFailed] = useState<number | null>(null);
  const [creatingAnon, setCreatingAnon] = useState(false);
  const [askingSwitch, setAskingSwitch] = useState<number | null>(null);
  const askWaiting = chat.requests.some((r) => r.mine);
  const wasWaiting = useRef(false);
  const reloadRoom = chat.reload;
  useEffect(() => {
    if (wasWaiting.current && !askWaiting) void reloadRoom();
    wasWaiting.current = askWaiting;
  }, [askWaiting, reloadRoom]);
  const anonOn = switching?.room === groupId ? switching.on : Boolean(d?.anon);
  const speakAs = (direct ? asAnon : anonOn) ? ('anon' as const) : ('real' as const);
  useTellPill(direct || d ? speakAs === 'anon' : null);
  const setAnon = async (on: boolean) => {
    setSwitching({ room: groupId, on });
    setSwitchFailed(null);
    try {
      await api.put(`/api/groups/${groupId}/anon`, { on });
      chat.stopTyping();
      mineChanged();
      await chat.reload();
      setMembersKey((k) => k + 1);
    } catch (e) {
      if (e instanceof ApiError && e.code === 'request_required') (void chat.reload(), setAskingSwitch(groupId));
      else setSwitchFailed(groupId);
    }
    setSwitching(null);
  };
  const anonSwitch = me && !me.isGuest && d && chat.myState === 'member' && (
    <button type="button" role="switch" aria-checked={anonOn} aria-label={copy.anon.switch} className={`pc-switch-row pc-anon-switch${blockedCls(actBlock)}`} disabled={switching != null || askWaiting}
      onClick={() => (!anonOn && !me.anon ? setCreatingAnon(true) : d.otherProfile?.needsYes ? setAskingSwitch(groupId) : void setAnon(!anonOn))} {...blockedProps(actBlock)}>
      <span>{copy.anon.switch}</span>
      <span className="pc-switch" aria-hidden="true"><IncognitoIcon size={22} /></span>
    </button>
  );
  const cancelSwitch = async () => {
    await api.del(`/api/groups/${groupId}/request`).catch(() => setSwitchFailed(groupId));
    await chat.sync();
  };
  const switchError = (
    <>
      {switchFailed === groupId && <p className="msg err" role="alert">{copy.errors.generic}</p>}
      {askWaiting && anonSwitch && (
        <div className="stack">
          <p className="note" role="status">{anonOn ? copy.anon.waitingMain : copy.anon.waiting}</p>
          <button type="button" className="btn ghost" onClick={() => void cancelSwitch()}>{copy.list.cancelRequest}</button>
        </div>
      )}
    </>
  );
  const isTarget = isMine(me, chat.vote?.targetUserId);
  const left = useCountdown(chat.vote?.endsAt ?? null);
  const announcement = useAnnouncer(chat.vote, left, Boolean(isTarget));
  const editName = chat.edit && (!chat.edit.changes.background ? editTitle(chat.edit) : direct && !chat.edit.canVote ? fill(copy.background.waiting, { name: direct.name }) : backgroundTitle(chat.edit, Boolean(direct)));
  const myVote = chat.vote?.mine ? `vote:${chat.vote.id}` : chat.edit?.mine ? `edit:${chat.edit.id}` : null;
  useEffect(() => {
    if (!myVote) return;
    return () => void dispatchEvent(new Event('pc-vote-closed'));
  }, [myVote]);
  const fold = useVoteFold(chat.vote ? `vote:${chat.vote.id}` : chat.edit ? `edit:${chat.edit.id}` : null, listRef, stick);

  const directMuted = direct?.mutedIds.join();
  const isStarter = (id: number) => (direct ? id === direct.starterId : members.find((x) => x.id === id)?.seeded);
  const shoutOf = (id: number) => (direct ? (isMine(me, id) ? null : direct.shoutOut ?? null) : members.find((x) => x.id === id)?.shoutOut ?? null);
  const starsOf = (id: number) => (blocked.has(id) ? undefined : direct ? (id === direct.other?.id ? direct.stars : undefined) : roomStars(chat.statuses, isMine(me, id), members.find((x) => x.id === id)));
  const hovered = members.find((x) => x.id === hover.shown?.m.id) ?? hover.shown?.m;
  useEffect(() => {
    if (hover.shown && !members.some((x) => x.id === hover.shown!.m.id)) hover.close();
  }, [members]);
  useEffect(() => {
    if (direct) return setMutes(new Set(direct.mutedIds));
    let stale = false;
    api
      .get<MemberInfo[]>(`/api/groups/${groupId}/members`)
      .then((ms) => !stale && (setMembers(ms), setHere(new Set(ms.map((m) => m.id))), setMutes(new Set(ms.filter((m) => m.muted).map((m) => m.id)))), () => void (!stale && setHere(null)));
    return () => {
      stale = true;
    };
  }, [groupId, membersKey, chat.roomRev, directMuted]);
  useEffect(() => {
    const again = () => setMembersKey((k) => k + 1);
    addEventListener('pc-gone-tap', again);
    return () => removeEventListener('pc-gone-tap', again);
  }, []);
  const isGone = (userId: number | null, ai?: unknown) => gone({ userId, ai }, isMine(me, userId), __HUB__ || direct ? null : here);
  const goneKey = useDirect().filter((d) => d.other.status === null).map((d) => d.other.id).join();
  useEffect(() => {
    if (goneKey) setMembersKey((k) => k + 1);
  }, [goneKey]);

  const keepAnchor = (el: HTMLElement) => {
    const top = el.getBoundingClientRect().top;
    for (const node of Array.from(el.firstElementChild?.children ?? [])) {
      if (node.matches('.pc-inactive, .pc-older')) continue;
      const r = node.getBoundingClientRect();
      if (r.bottom <= top) continue;
      const held = node.querySelector('.pc-bubble-line') ?? node;
      return void (anchor.current = { node: held, off: held.getBoundingClientRect().top - top, bottom: el.scrollHeight - el.scrollTop });
    }
  };

  useLayoutEffect(() => {
    const el = listRef.current;
    if (!el) return;
    const items = chat.items;
    const prevFirst = firstKey.current;
    const prevLast = lastKey.current;
    firstKey.current = items.length ? keyOf(items[0]) : null;
    lastKey.current = items.length ? keyOf(items[items.length - 1]) : null;
    const a = anchor.current;
    if (prevFirst != null && firstKey.current !== prevFirst && items.some((x) => keyOf(x) === prevFirst) && a) {
      el.scrollTop = stick.current ? el.scrollHeight : a.node.isConnected ? el.scrollTop + a.node.getBoundingClientRect().top - el.getBoundingClientRect().top - a.off : el.scrollHeight - a.bottom;
      lastTop.current = el.scrollTop;
    }
    if (lastKey.current === prevLast) return;
    const newest = items[items.length - 1];
    if (prevLast != null && videoPlaying() && !(newest?.kind === 'message' && isMine(me, newest.m.userId))) {
      stick.current = false;
      setAtBottom(false);
    }
    if (prevLast == null || stick.current) {
      el.scrollTop = el.scrollHeight;
      lastTop.current = el.scrollTop;
    } else if (unreadFrom == null) {
      const firstNew = items[items.findIndex((x) => keyOf(x) === prevLast) + 1];
      setUnreadFrom(firstNew?.kind === 'message' ? firstNew.m.id : -1);
    }
  }, [chat.items]);

  useEffect(() => {
    const el = listRef.current;
    const inner = el?.firstElementChild;
    if (!el || !inner) return;
    const ro = new ResizeObserver(() => {
      if (stick.current) {
        el.scrollTop = el.scrollHeight;
        lastTop.current = el.scrollTop;
      } else keepAnchor(el);
    });
    ro.observe(inner);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const measure = useRef(() => {});
  useEffect(() => {
    const list = listRef.current;
    const box = chatBox.current;
    if (!list || !box) return;
    const root = document.documentElement;
    measure.current = () => {
      const e = edges(list, box, root.clientHeight);
      root.style.setProperty('--box-h', `${e.box}px`);
      root.style.setProperty('--pill-h', `${e.pill}px`);
      root.style.setProperty('--edge-h', `${e.edge}px`);
    };
    const ro = new ResizeObserver(() => measure.current());
    ro.observe(list);
    ro.observe(box);
    const mo = new MutationObserver(() => {
      const card = box.querySelector(':scope > .pc-push-ask');
      if (card) ro.observe(card);
      measure.current();
    });
    mo.observe(box, { childList: true });
    return () => {
      ro.disconnect();
      mo.disconnect();
      measure.current = () => {};
      root.style.removeProperty('--box-h');
      root.style.removeProperty('--pill-h');
      root.style.removeProperty('--edge-h');
    };
  }, []);

  useEffect(() => {
    const el = chatBox.current?.parentElement;
    if (!el) return;
    let was = false;
    const fit = (seen: Parameters<Parameters<typeof onKeyboard>[0]>[0]) => {
      el.style.position = seen ? 'relative' : '';
      el.style.overflowY = seen ? 'clip' : '';
      el.style.setProperty('--seen', seen ? `${seen.height}px` : null);
      el.style.top = seen ? `${Math.max(0, seen.pageTop)}px` : '';
      if (was && !seen && window.visualViewport!.scale < 1.01) window.scrollTo(0, 0);
      was = Boolean(seen);
      measure.current();
    };
    const stop = onKeyboard(fit);
    return () => (stop(), fit(null));
  }, []);

  useEffect(() => {
    const gone = (m: MessageInfo | null) => m != null && !m.deleted && chat.items.some((x) => x.kind === 'message' && x.m.id === m.id && x.m.deleted);
    if (gone(menu)) setMenu(null);
    if (gone(deleting)) {
      focusRow.current = deleting!.id;
      setDeleting(null);
    }
  }, [chat.items, menu, deleting]);

  useEffect(() => {
    if (deleting || focusRow.current == null) return;
    document.getElementById(`m${focusRow.current}`)?.focus();
    focusRow.current = null;
  }, [deleting]);

  const hide = async (m: MessageInfo) => {
    try {
      await api.put(`/api/messages/${m.id}/hidden`, { on: true });
    } catch {
      return toast(copy.errors.generic);
    }
    const next = neighbour(chat.items, m.id);
    chat.hide((s) => new Set(s).add(m.id));
    if (replyTo?.id === m.id) setReplyTo(null);
    if (next != null) requestAnimationFrame(() => document.getElementById(`m${next}`)?.focus());
    toast(copy.chat.hidden, {
      label: copy.chat.undo,
      run: (byKey) => void api.put(`/api/messages/${m.id}/hidden`, { on: false }).then(
        () => (chat.hide((s) => new Set([...s].filter((x) => x !== m.id))), void Promise.resolve(chat.reloadHistory()).then(() => { let tries = 0; const back = () => { const row = document.getElementById(`m${m.id}`); if (row) { const at = document.activeElement; if (at === document.body || (byKey && at?.closest('.pc-toast'))) row.focus(); } else if (++tries < 30) requestAnimationFrame(back); }; requestAnimationFrame(back); })),
        () => toast(copy.errors.generic),
      ),
    }, false, 6000);
  };

  const afterDelete = async (id: number) => {
    await chat.sync();
    focusRow.current = id;
    setDeleting(null);
  };

  const onScroll = () => {
    const el = listRef.current;
    if (!el) return;
    const bottom = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
    setAtBottom(bottom);
    if (bottom) stick.current = true;
    else if (el.scrollTop < lastTop.current) stick.current = false;
    lastTop.current = el.scrollTop;
    setFar(!stick.current && el.scrollHeight - el.scrollTop - el.clientHeight > 200);
    fold.onScroll();
    keepAnchor(el);
    if (bottom) setUnreadFrom(null);
    askOlder();
  };

  const askOlder = () => {
    const el = listRef.current;
    if (!el?.clientHeight || !chat.ready || !chat.hasOlder || jump) return;
    const id = __HUB__ ? undefined : olderAt(chat.items.flatMap((x) => (x.kind === 'message' && x.m.id > 0 ? [x.m.id] : [])), chat.asked.current);
    const row = id === undefined ? null : document.getElementById(`m${id}`);
    if (el.scrollTop < 60 || (row && row.getBoundingClientRect().bottom > el.getBoundingClientRect().top)) void chat.loadOlder();
  };
  const jumpToUnread = () => {
    const el = document.querySelector('.pc-unread');
    const list = listRef.current;
    const behavior = list && !still() && list.scrollHeight - list.scrollTop - list.clientHeight <= list.clientHeight ? 'smooth' : 'instant';
    if (el) el.scrollIntoView({ block: 'start', behavior });
    else list?.scrollTo({ top: list.scrollHeight, behavior });
    setUnreadFrom(null);
  };

  const sendDraft = async (draft: Draft) => {
    if (!self) return false;
    const ok = await chat.send({ ...draft, as: speakAs }, self);
    if (ok) {
      setAtBottom(true);
      stick.current = true;
    }
    return ok;
  };
  const uploadStarted = () => {
    setReplyTo(null);
    setAtBottom(true);
    stick.current = true;
  };
  const startEdit = (m: MessageInfo) => {
    setEditMsg((e) => ({ m, saved: e ? e.saved : text, busy: false, failed: false }));
    setText0(m.body ?? '');
    requestAnimationFrame(() => composer.current?.focus());
  };
  const stopEdit = () => {
    if (editMsg) setText(editMsg.saved);
    setEditMsg(null);
    requestAnimationFrame(() => composer.current?.focus());
  };
  const saveEdit = async () => {
    const body = text.trim();
    if (!editMsg || editMsg.busy || !body || body === editMsg.m.body) return;
    const id = editMsg.m.id;
    setEditMsg({ ...editMsg, busy: true, failed: false });
    try {
      await api.patch(`/api/messages/${id}`, { body });
    } catch (e) {
      if (editId.current !== id) return;
      if (e instanceof ApiError && e.status === 404) return void (stopEdit(), toast(copy.chat.messageGone));
      return setEditMsg((x) => x && { ...x, busy: false, failed: true });
    }
    await chat.sync();
    if (editId.current === id) stopEdit();
  };
  useEffect(() => {
    if (!editMsg || !chat.ready) return;
    const now = chat.items.find((x) => x.kind === 'message' && x.m.id === editMsg.m.id);
    if (now && now.kind === 'message' && !now.m.deleted) return;
    stopEdit();
    toast(copy.chat.messageGone);
  }, [chat.items, chat.ready, editMsg?.m.id]);
  const editsCaption = editMsg != null && chat.items.some((x) => x.kind === 'message' && x.m.media && (x.m.id === editMsg.m.id || (editMsg.m.send != null && x.m.send === editMsg.m.send)));
  const submit = async () => {
    if (editMsg) return void saveEdit();
    const body = text.trim();
    if (!body && !held.length) return;
    const r = replyTo;
    setReplyTo(null);
    if (body) setText('');
    if (held.length) {
      setPasted({ chat: groupId, files: [] });
      pickers.current?.send(held, body || __HUB__ ? { groupId, body, replyTo: r?.id, as: speakAs } : undefined);
      return;
    }
    await sendDraft({ body, replyTo: r });
  };

  const reacting = useRef(new Set<string>());
  const react = async (m: MessageInfo, emoji: string) => {
    const key = `${m.id} ${emoji}`;
    if (reacting.current.has(key)) return;
    reacting.current.add(key);
    const add = !m.reactions.some((r) => r.emoji === emoji && r.mine);
    if (add) {
      chat.markMine(m.id, emoji, true);
      requestAnimationFrame(() => burst(document.querySelector(`#m${m.id} .pc-reaction.mine[aria-label^="${emoji} "]`)));
    }
    await api.post(`/api/messages/${m.id}/reactions`, { emoji }).catch((e: unknown) => {
      if (add) chat.markMine(m.id, emoji, false);
      if (e instanceof ApiError && e.code === 'message_not_found') setMembersKey((k) => k + 1);
      else if (!refusedWhileActing(e)) toast(copy.errors.generic);
    });
    await chat.sync();
    reacting.current.delete(key);
  };
  const cancelReply = (strip: HTMLElement) => {
    const was = replyTo;
    if (!still()) strip.animate({ opacity: 0, translate: '0 8px' }, 160);
    setTimeout(() => setReplyTo((r) => (r === was ? null : r)), still() ? 0 : 160);
  };
  const mute = async (userId: number, handle: string) => {
    try {
      await api.post(`/api/mutes/${userId}`, { as: asAnon ? 'anon' : 'real' });
    } catch {
      return toast(copy.errors.generic);
    }
    setMutes(new Set([...mutes, userId]));
    void direct?.reload();
    toast(fill(copy.chat.muted, { handle }), {
      label: copy.chat.undo,
      run: () => void api.del(`/api/mutes/${userId}`).then(() => (setMembersKey((k) => k + 1), void direct?.reload()), () => toast(copy.errors.generic)),
    });
  };
  const loadBlocked = () => api.get<{ userId: number; anon?: true }[]>('/api/blocks').then((l) => setBlocked(new Set(l.filter((b) => Boolean(b.anon) === asAnon).map((b) => b.userId))), () => undefined);
  useEffect(() => {
    if (canView && !direct) void loadBlocked();
  }, [canView, direct]);
  const setBlock = async (who: ProfileWho, on: boolean) => {
    try {
      const res = await (on ? api.post<{ asked?: true }>(`/api/blocks/${who.id}`, { as: asAnon ? 'anon' : 'real' }) : api.del<{ asked?: true }>(`/api/blocks/${who.id}?as=${asAnon ? 'anon' : 'real'}&askParent=1`));
      if (res?.asked) return toast(copy.family.askingParent);
    } catch (e) {
      if (on) throw e;
      return toast(copy.errors.generic);
    }
    if (on) toast(fill(copy.direct.blocked, { name: who.handle }));
    if (on && direct) {
      setProfile(null);
      refreshDirect();
      if (location.pathname.endsWith(`/dm/${groupId}`)) navigate('/', { replace: true });
      return;
    }
    await loadBlocked();
    setMembersKey((k) => k + 1);
    await chat.reloadHistory();
  };
  const accept = async (userId: number, undo = false) => {
    await (undo ? api.del(`/api/accepts/${userId}`) : api.post(`/api/accepts/${userId}`));
    void chat.sync().then(reload);
  };
  const [leaveSending, setLeaveSending] = useState(false);
  const [leaveFailed, setLeaveFailed] = useState(false);
  const leaveAs = async (profiles?: 'real' | 'anon' | 'both') => {
    setLeaveSending(true);
    setLeaveFailed(false);
    try {
      await api.post(`/api/groups/${groupId}/leave`, profiles && { profiles });
    } catch {
      setLeaveSending(false);
      return setLeaveFailed(true);
    }
    if (!profiles || profiles === 'both') navigate('/');
    else {
      mineChanged();
      await chat.reload();
      setMembersKey((k) => k + 1);
    }
    setLeaving(null);
    setLeaveSending(false);
  };
  const roomAction = (a: RoomAction) => {
    gearMenu.current?.hidePopover?.();
    if (a === 'leave') (setLeaveFailed(false), setLeaving(groupId), void chat.reload());
    else if (a === 'rules') setRules(true);
    else if (a === 'invite') setInviting(groupId);
    else if (a === 'edit') setEditing(groupId);
    else setReport({ groupId });
  };
  const toggleMute = async () => {
    gearMenu.current?.hidePopover?.();
    const on = !d?.muted;
    try {
      await api.put(`/api/groups/${groupId}/mute`, { on });
    } catch {
      return toast(copy.errors.generic);
    }
    toast(on ? copy.chat.roomMuted : copy.chat.roomUnmuted);
    mineChanged();
    void chat.reload();
  };
  const loc = useLocation();
  const asked = (loc.state as { roomAction?: RoomAction } | null)?.roomAction;
  const loaded = chat.detail?.id === groupId;
  useEffect(() => {
    if (!asked || direct || !loaded) return;
    navigate(loc.pathname, { replace: true, state: null });
    roomAction(asked);
  }, [asked, loc.key, loaded]);

  const rendered = useMemo(() => renderItems(chat.items), [chat.items]);
  const allUploads = useSyncExternalStore(useCallback((changed: () => void) => watchUploads(groupId, changed), [groupId]), uploads);
  const pending = useMemo(() => allUploads.filter((u) => u.groupId === groupId), [allUploads, groupId]);
  useEffect(() => {
    for (const u of pending) {
      if (u.sentId == null) continue;
      if (!chat.items.some((x) => x.kind === 'message' && x.m.id === u.sentId)) void chat.sync();
      else dropUpload(u.key);
    }
  }, [pending, chat.items]);
  const rise = useRef(riseState());
  const risen = riseKeys(chat.items, rise.current, chat.ready, chat.synced, [
    ...(chat.vote ? [`vote:${chat.vote.id}`] : []),
    ...(chat.edit ? [`edit:${chat.edit.id}`] : []),
    ...chat.requests.map((r) => `req:${r.id}`),
    ...chat.cancelledRequests.map((_, i) => `cancel:${i}`),
  ]);
  const teenGroup = Boolean(d?.teen);
  const toggleBlock = canView ? (w: ProfileWho) => (blocked.has(w.id) ? void setBlock(w, false) : setBlocking(w)) : undefined;
  const startsDay = newDays();
  const quietLog = useQuietLog(chat.olderBusy);
  useTitle(direct ? undefined : d?.name);
  const mutedOther = (m: MessageInfo) => m.userId != null && mutes.has(m.userId) && !isMine(me, m.userId);
  const groups = groupSends(rendered, (r) => (r.item.kind === 'message' ? r.item.m : null), (m) => m.id === unreadFrom || mutedOther(m));
  const asks = chat.childRequests.filter((c) => c.link != null && c.state === 'asked' && c.mine == null);
  const childOpen = chat.childRequests.filter((c) => c.link == null && c.state === 'asked');
  const [, askTick] = useState(0);
  const askNow = useRef<{ id: number | null; at: number }>({ id: null, at: 0 });
  const askAt = queueAt(asks.map((c) => c.id), askNow.current.id, askNow.current.at);
  const shownAsk = asks[askAt];
  const queueKeys = direct ? asks.map((c) => `kid:${c.id}:${Date.parse(c.askedAt)}`).join() : '';
  useEffect(() => {
    const mark = () => void (me && queueKeys && !document.hidden && markSeen(me.id, queueKeys.split(',')));
    mark();
    document.addEventListener('visibilitychange', mark);
    return () => document.removeEventListener('visibilitychange', mark);
  }, [me, queueKeys]);
  useEffect(() => { askNow.current = { id: shownAsk?.id ?? null, at: Math.max(askAt, 0) }; });
  useEffect(() => { askNow.current = { id: null, at: 0 }; }, [groupId]);
  const moveAsk = (to: number) => ((askNow.current = { id: asks[to]!.id, at: to }), askTick((n) => n + 1));
  const recordCard = (c: ChildRequestCardInfo) => <ChildRequestCard key={`ask${c.id}`} card={c} onChanged={() => void chat.sync()} />;
  const records = (() => {
    const done = chat.childRequests.filter((c) => !asks.includes(c) && !childOpen.includes(c) && c.answeredAt);
    let last = 0;
    const times = groups.map((rows) => (last = rows[0]!.item.kind === 'message' ? Date.parse(rows[0]!.item.m.createdAt) : last));
    const at = placeRecords(times, done.map((c) => Date.parse(c.answeredAt!)));
    const after = new Map<number, ChildRequestCardInfo[]>();
    const before: ChildRequestCardInfo[] = [];
    done.forEach((c, i) => (at[i]! >= 0 ? after.set(at[i]!, [...(after.get(at[i]!) ?? []), c]) : !chat.hasOlder && before.push(c)));
    return { after, before };
  })();
  const uploading = groupUploads(pending);
  const tailMark = (groups.at(-1)?.at(-1)?.item as MessageItem | undefined)?.m?.send;
  const joining = tailMark && uploading[0]?.[0]!.send === tailMark ? uploading[0] : [];
  const waiting = joining.length ? uploading.slice(1) : uploading;
  const groupTimes = groups.map((rows) => (rows[0]!.item.kind === 'message' ? Date.parse(rows[0]!.item.m.createdAt) : NaN));
  const slots = uploadSlots(groupTimes, waiting.map((us) => us[0]!.at));
  const pendingUpload = (us: (typeof waiting)[number]) => <PendingUpload key={us[0]!.key} us={us} onCancel={dropUpload} onRetry={retryText} />;
  const [rowW, setRowW] = useState(300);
  useEffect(() => {
    const el = listRef.current;
    if (!el) return;
    const inner = el.querySelector<HTMLElement>('.pc-list-inner');
    const size = () => {
      const pad = inner ? parseFloat(getComputedStyle(inner).paddingLeft) + parseFloat(getComputedStyle(inner).paddingRight) : 32;
      setRowW(rowWidth((inner ?? el).clientWidth - pad, innerWidth));
    };
    size();
    const ro = new ResizeObserver(size);
    ro.observe(el);
    if (inner) ro.observe(inner);
    return () => ro.disconnect();
  }, [chat.synced]);
  const people = peopleOf(chat.items.flatMap((i) => (i.kind === 'message' ? [i.m] : [])), members, direct?.other);
  const readersAt = placeReaders(groups.flatMap((rows) => rows.flatMap((r) => (r.item.kind === 'message' ? [{ id: r.item.m.id, send: r.item.m.send }] : []))), new Map([...chat.reads].filter(([id]) => people.has(id))), mutes);
  const newest = newestRead(readersAt);
  const inList = (id: number) => members.find((x) => x.id === id && !isMine(me, id));
  const readCard = direct
    ? { can: (id: number) => id === direct.other?.id, open: (_: number, el: HTMLElement, held: boolean) => void el.querySelector('[data-card]')?.dispatchEvent(new CustomEvent('pc-card-open', { bubbles: true, detail: { held, from: el } })), card: (p: Reader) => ({ card: p.handle, person: { id: p.id, chat: groupId } }) }
    : { can: (id: number) => Boolean(inList(id)), open: (id: number, el: HTMLElement, held: boolean) => inList(id) && hover.pin(inList(id)!, el, held), hover: (id: number) => hover.trigger(() => inList(id), true) };
  const readRow = (rows: typeof rendered) => {
    const ids = rows.flatMap((r) => (r.item.kind === 'message' ? (readersAt.get(r.item.m.id) ?? []) : []));
    const other = rows[0]!.item.kind === 'message' && !isMine(me, rows[0]!.item.m.userId);
    const viewed = rows.some((r) => r.item.kind === 'message' && r.item.m.id === newest);
    return ids.length ? <ReadRow people={ids.map((id): Reader => ({ ...people.get(id)!, status: statusFor(chat.statuses, self?.id, id, null) }))} typing={chat.typers} width={rowW - (viewed ? WORD : other ? INDENT : 0)} indent={other} viewed={viewed} {...readCard} /> : null;
  };
  const jumpTo = (mid: number) => {
    const row = document.getElementById(`m${mid}`);
    const first = chat.items.find((x) => x.kind === 'message' && x.m.id > 0);
    if (!__HUB__ && !row && chat.hasOlder && first?.kind === 'message' && mid < first.m.id) return void navigate(loc.pathname, { replace: true, state: { jump: mid } });
    row?.scrollIntoView({ block: 'center' });
    if (row?.classList.contains('pc-tile-anchor')) row.click();
    glow(row?.querySelector('.pc-bubble') ?? row);
  };
  const jump = (loc.state as { jump?: number } | null)?.jump;
  const jumpTries = useRef(0);
  const jumpBusy = useRef(false);
  useEffect(() => {
    if (!jump || !chat.ready || (!direct && chat.detail?.id !== groupId) || jumpBusy.current) return;
    const done = () => ((jumpTries.current = 0), navigate(loc.pathname, { replace: true, state: null }));
    if (chat.items.some((x) => x.kind === 'message' && x.m.id === jump)) {
      stick.current = false;
      requestAnimationFrame(() => jumpTo(jump));
      done();
      return;
    }
    if (jumpTries.current >= 10 || !chat.hasOlder) {
      done();
      return;
    }
    jumpTries.current += 1;
    jumpBusy.current = true;
    void chat.loadOlder(50).finally(() => (jumpBusy.current = false));
  }, [jump, chat.ready, chat.items, chat.hasOlder, chat.olderRound]);
  useEffect(() => {
    if (!__HUB__ && chat.ready) askOlder();
  }, [chat.ready, chat.items, chat.hasOlder, chat.olderRound, chat.olderBusy, jump]);
  const author = (m: MessageInfo) => ({
    status: statusFor(chat.statuses, self?.id, m.userId, m.ai),
    avatarHover: { ...hover.trigger(() => members.find((x) => x.id === m.userId && !isMine(me, x.id))), onClick: hover.close },
    onProfile: canView && m.userId != null && !isMine(me, m.userId) && m.handle ? () => setProfile({ id: m.userId!, handle: m.handle!, avatar: m.avatar, avatarUrl: m.avatarUrl, ai: m.ai }) : undefined,
  });
  const replyWith = (m: MessageInfo) => (setReplyTo(m), document.getElementById('composer')?.focus());
  const bubble = ({ item, first, last, showTime }: (typeof rendered)[number], shared?: { part: true; quoted?: number; fresh: boolean }) => {
    const it = item as MessageItem;
    const m = it.m;
    const left = isGone(m.userId, m.ai);
    const tags: TagAt[] = (m.tags ?? []).flatMap((t) => {
      if (t.id === TAG_ALL) return [{ pos: t.pos, len: t.len }];
      const who = members.find((x) => x.id === t.id);
      return who ? [{ pos: t.pos, len: t.len, open: canView && !isMine(me, who.id) ? () => setProfile({ id: who.id, handle: who.handle, avatar: who.avatar, avatarUrl: who.avatarUrl, ai: who.ai }) : undefined }] : [];
    });
    return (
      <MessageBubble
        {...shared}
        tags={tags}
        tagsMe={!isMine(me, m.userId) && (m.tags ?? []).some((t) => t.id === TAG_ALL || isMine(me, t.id))}
        m={m}
        mine={isMine(me, m.userId)}
        first={first}
        last={last}
        showTime={showTime}
        muted={m.userId != null && mutes.has(m.userId)}
        teenViewer={me?.ageBand === 'teen'}
        pending={it.pending}
        switched={it.switched}
        why={it.why}
        onRemove={it.clientId ? (byKey) => removedToast(chat.removeFailed(it.clientId!), byKey) : undefined}
        onMenu={(anchor) => ((menuAnchor.current = anchor), setMenu(m))}
        onReply={left ? undefined : () => replyWith(m)}
        onRetry={() => {
          const who = it.draft?.as === 'anon' ? me?.anon : it.draft?.as === 'real' ? me : self;
          if (who && it.draft) void chat.send(it.draft, who, it.clientId);
        }}
        onReact={left ? undefined : (e) => void react(m, e)}
        onOpenMedia={(messageId) => setViewer({ ids: [messageId], id: messageId })}
        onAccept={(uid) => void accept(uid)}
        onReport={(msg, child) => setReport({ messageId: msg.id, groupId, child })}
        onJumpTo={jumpTo}
        pops={bumps(rise.current, m.id, Object.fromEntries(m.reactions.map((r) => [r.emoji, r.count])), chat.quiet.current.has(`m${m.id}`))}
        {...author(m)}
      />
    );
  };

  return (
    <SpeakingAnon.Provider value={asAnon}>
    <RevealContext.Provider value={reveal}>
    <ChatFrame kind={direct ? 'pc-dm' : panelOff ? 'pc-panel-off' : ''} currentId={direct ? undefined : groupId}>
      <main className="pc-chat" id="main" ref={chatBox}>
        <ChatBackground url={chat.background} teen={me?.ageBand === 'teen'} hold={!chat.ready || chat.items.length === 0} />
        {dragging && <div className="pc-dropzone" aria-hidden="true"><UploadIcon size={32} />{copy.chat.dropToSend}</div>}
        {direct?.head}
        {!direct && <header className="pc-chat-header pc-room-header">
          <ChatExpand />
          <div className="pc-chat-title pc-title-block">
            <RoomMark emoji={d?.emoji} url={d?.pictureUrl} size={40} card={d?.name} about={d?.description} topic={d?.topicLabel} room={chat.myState === 'member' ? groupId : undefined} />
            <div className="pc-title-col">
              <h1>{d?.name}</h1>
              <p>
                {!chat.synced ? '\u00a0' : teenGroup ? fill(copy.chat.countsTeen, { online: chat.counts.online }) : fill(chat.counts.members === 1 ? copy.chat.countsOne : copy.chat.counts, chat.counts)}
                {teenGroup && <span className="pill pc-teen-chip">{copy.list.teenChip}</span>}
              </p>
            </div>
          </div>
          {!__HUB__ && chat.myState === 'member' && d && <button className="icon-btn pc-invite-btn" aria-label={copy.chat.invite} title={copy.chat.invite} onClick={() => roomAction('invite')}><InviteIcon /><span>{copy.chat.invite}</span></button>}
          <button className="icon-btn" aria-label={copy.chat.more} aria-expanded={more} popoverTarget={gearMenuId} onClick={(e) => {
            placeUnderGear(e.currentTarget, gearMenu.current!);
            if (!more) void chat.reload();
          }}><GearIcon /></button>
          <button
            ref={membersBtn}
            className="icon-btn pc-members-btn"
            aria-label={copy.chat.members}
            aria-expanded={wide ? !panelOff : undefined}
            aria-haspopup={wide ? undefined : 'dialog'}
            onClick={() => (matchMedia(wideQuery).matches ? shutMembers(!panelOff) : setMembersOpen(true))}
          >
            <MembersIcon />
          </button>
        </header>}
        { }
        <div className="pc-strips">
        {chat.offline && <p className="pc-banner" role="status">{copy.chat.reconnecting}</p>}
        {chat.deletion && <p className="pc-banner pc-deleting" role="status">{copy.deleteRoom.pending}</p>}
        {fold.folded && chat.vote && <VoteStrip title={isTarget ? copy.vote.targetTitle : fill(copy.vote.cardTitle, { handle: chat.vote.targetHandle })} endsAt={chat.vote.endsAt} onOpen={fold.open} />}
        {fold.folded && !chat.vote && chat.edit && <VoteStrip title={editName!} endsAt={direct && chat.edit.changes.background ? null : chat.edit.endsAt} onOpen={fold.open} />}
        </div>
        <p className="visually-hidden" aria-live="polite">{announcement}</p>
        { }
        <p className="visually-hidden" aria-live="polite">{chat.edit && (chat.edit.changes.background ? backgroundTitle(chat.edit, Boolean(direct)) : editTitle(chat.edit))}</p>

        {!chat.ready && chat.items.length === 0 && !knownEmpty.has(groupId) && <Loading key={`wait:${groupId}`} over again={chat.again} />}
        <div className={chat.vote || chat.edit ? 'pc-list pc-voting' : 'pc-list'} ref={listRef} onScroll={onScroll} onWheel={askOlder} onTouchEnd={askOlder} onKeyUp={askOlder} data-older={__HUB__ ? undefined : 'float'}>
          <div className="pc-list-inner" role="log" aria-label={d?.name ?? 'Messages'} aria-live={quietLog}>
            { }
            {d?.daysLeft != null && !bannerHidden && !chat.deletion && (
              <div className="pc-inactive" role="status">
                <p>{d.daysLeft <= 3 ? fill(copy.inactive.daysLeft, { days: d.daysLeft }) : copy.inactive.day10}</p>
                <button className="icon-btn" aria-label={copy.inactive.dismiss} onClick={() => setBannerHidden(true)}><span aria-hidden="true">✕</span></button>
              </div>
            )}
            {chat.olderBusy && <div className="pc-older"><Loading size={36} /></div>}
            {chat.items.length === 0 && (chat.ready || knownEmpty.has(groupId)) && !direct?.declined && (!__HUB__ || direct?.empty) && <><span className="pc-panda" aria-hidden="true">🐼</span><p className="pc-system">{__HUB__ ? direct?.empty : direct ? copy.direct.empty : copy.chat.empty}</p></>}
            {records.before.map(recordCard)}
            {groups.flatMap((rows, g) => [(() => {
              const { item, first } = rows[0]!;
              const at = item.kind === 'message' ? item.m.createdAt : item.at;
              const day = startsDay(at) && <DayLine at={at!} />;
              if (item.kind === 'system') return <Fragment key={item.id}>{day}<SystemLine flash={risen.has(item.id) && !item.quiet} {...(/^(parentSaidYes|headsUp)/.test(item.key) ? { text: copy.system[item.key] ?? '', vars: item.vars } : { text: fill(copy.system[item.key] ?? '', item.vars) })} /></Fragment>;
              const m = item.m;
              const newRow = (i: Item) => i.kind === 'message' && risen.has(i.clientId ?? i.m.id);
              return (
                <Fragment key={item.clientId ?? m.id}>
                {day}
                {waiting.filter((_, i) => slots[i] === g).map(pendingUpload)}
                <div className={newRow(item) ? 'pc-new' : undefined}>
                  {unreadFrom != null && unreadFrom === m.id && <p className="pc-unread">{copy.chat.newMessages}</p>}
                  {m.send && !mutedOther(m) ? (
                    <SendBubble
                      ms={rows.map((r) => (r.item as MessageItem).m)}
                      mine={isMine(me, m.userId)}
                      first={first}
                      last={rows.at(-1)!.last}
                      showTime={rows.at(-1)!.showTime}
                      onJumpTo={jumpTo}
                      {...author(m)}
                      part={(i, quoted) => bubble(rows[i]!, { part: true, quoted, fresh: i > 0 && newRow(rows[i]!.item) })}
                      tiles={{ teen: me?.ageBand === 'teen', hold: false, onMenu: (x, anchor) => ((menuAnchor.current = anchor), setMenu(x)), onReply: isGone(m.userId, m.ai) ? undefined : replyWith, onOpen: (ids, id) => setViewer({ ids, id }) }}
                    >
                      {g === groups.length - 1 && joining.map((u) => <PendingPart key={u.key} u={u} onCancel={dropUpload} onRetry={retryText} />)}
                    </SendBubble>
                  ) : bubble(rows[0]!)}
                  {readRow(rows)}
                </div>
                </Fragment>
              );
            })(), ...(records.after.get(g) ?? []).map(recordCard)])}
            {waiting.filter((_, i) => slots[i] < 0).map(pendingUpload)}
            {chat.requests.map((r) => <RejoinCard key={r.id} r={r} drop={risen.has(`req:${r.id}`)} tally={bumps(rise.current, `req:${r.id}`, { x: r.yes, y: r.no }, chat.quiet.current.has(`req:${r.id}`))} onChanged={() => void chat.sync()} myHandle={me?.handle} onReport={(part, id) => setReport({ join: { part, id } })} />)}
            {chat.cancelledRequests.map((c, i) => <SystemLine key={`c${i}`} flash={risen.has(`cancel:${i}`)} text={fill(copy.rejoin.cancelledBy, { handle: c.handle })} />)}
            { }
            {(chat.vote || chat.edit) && <div hidden={fold.folded}>
            {chat.edit?.changes.background && (
              <BackgroundCard
                key={chat.edit.id}
                edit={chat.edit}
                directName={direct?.name}
                teen={me?.ageBand === 'teen'}
                drop={risen.has(`edit:${chat.edit.id}`)}
                tally={bumps(rise.current, `edit:${chat.edit.id}`, { x: chat.edit.yes }, chat.quiet.current.has(`edit:${chat.edit.id}`))}
                onChanged={() => void chat.sync()}
                onReport={(child) => setReport({ groupId, background: true, editId: chat.edit?.changes.background?.to ? chat.edit.id : undefined, child })}
              />
            )}
            {chat.edit && !chat.edit.changes.background && (
              <EditVoteCard
                key={chat.edit.id}
                edit={chat.edit}
                picture={chat.edit.changes.look?.to.pictureUrl && <Preview url={chat.edit.changes.look.to.pictureUrl} teen={me?.ageBand === 'teen'} alt={copy.chat.roomPicture} className="pc-look-preview" onReport={(child) => setReport({ groupId, child })} />}
                drop={risen.has(`edit:${chat.edit.id}`)}
                tally={bumps(rise.current, `edit:${chat.edit.id}`, { x: chat.edit.yes }, chat.quiet.current.has(`edit:${chat.edit.id}`))}
                onChanged={() => void chat.sync()}
              />
            )}
            {chat.vote && (
              <VoteCard
                key={chat.vote.id}
                vote={chat.vote}
                drop={risen.has(`vote:${chat.vote.id}`)}
                tally={bumps(rise.current, `vote:${chat.vote.id}`, { x: chat.vote.removeCount, y: chat.vote.keepCount }, chat.quiet.current.has(`vote:${chat.vote.id}`))}
                isTarget={isTarget}
                onChanged={() => void chat.sync()}
                onReply={(t) => sendDraft({ body: t, voteReply: true })}
              />
            )}
            </div>}
            {shownAsk && <ChildRequestCard key={shownAsk.id} card={shownAsk} drop={risen.has(`ask:${shownAsk.id}`)} onChanged={() => void chat.sync()} />}
            {asks.length > 1 && <RequestBar index={askAt} total={asks.length} onMove={moveAsk} />}
            {childOpen.map((c) => <ChildRequestCard key={c.id} card={c} drop={risen.has(`ask:${c.id}`)} onChanged={() => void chat.sync()} />)}
          </div>
          {__ADS__ && <AdStrip key={groupId} inList />}
        </div>
        { }
        {!direct && me && chat.myState === 'member' && <PushAsk id={me.id} />}
        {!atBottom && (unreadFrom != null || far) && (
          <button className={unreadFrom != null ? 'pc-new-pill' : 'pc-new-pill pc-arrow'} aria-label={unreadFrom != null ? copy.chat.jump : copy.chat.jumpNewest} onClick={jumpToUnread}>{unreadFrom != null && `${copy.chat.newMessages} `}↓</button>
        )}

        {!direct?.foot && direct?.note}
        {acting?.viewOnly ? <p className="note pc-composer" role="status">{copy.admin.act.viewOnlyNote}</p> : direct?.foot ?? <form className="pc-composer" onSubmit={(e) => (e.preventDefault(), void submit())}>
          {!__HUB__ && <div className={chat.typing ? 'pc-typing pc-on' : 'pc-typing'} aria-hidden="true"><span /><span /><span /></div>}
          {editMsg && (
            <div className="pc-replying pc-editing">
              <span><strong>{editsCaption ? copy.chat.editingCaption : copy.chat.editingMessage}</strong><small>{editMsg.m.body}</small></span>
              <button type="button" className="icon-btn" aria-label={copy.chat.stopEditing} onClick={stopEdit}><span aria-hidden="true">✕</span></button>
            </div>
          )}
          {replyTo && !editMsg && (
            <div className="pc-replying">
              <span>{fill(copy.chat.replyingTo, { handle: replyTo.handle ?? copy.chat.deletedMember })}</span>
              <button type="button" className="text-btn" onClick={(e) => cancelReply(e.currentTarget.parentElement!)}>{copy.chat.cancelReply}</button>
            </div>
          )}
          <Leaving>{emojiOpen && (
            <EmojiPanel
              byKey={emojiOpen === 'key'}
              onClose={closeEmoji}
              onPick={(e) => {
                const el = composer.current;
                const [from, to] = el ? [el.selectionStart, el.selectionEnd] : [text.length, text.length];
                if (text.length - (to - from) + e.length > 4000) return;
                setText(text.slice(0, from) + e + text.slice(to));
                requestAnimationFrame(() => el?.setSelectionRange(from + e.length, from + e.length));
              }}
            />
          )}</Leaving>
          {tags.length > 0 && <TagList id="pc-at-list" rows={tags} sel={sel} onPick={pickTag} />}
          <div className="pc-composer-row">
            {!editMsg && <AttachMenu blocked={direct?.noAttach} onPhotos={() => pickers.current?.photos()} onFiles={() => pickers.current?.attach()} onEmoji={(byKey) => setEmojiOpen(byKey ? 'key' : 'pointer')} onGif={() => setGifOpen(true)} />}
            <label htmlFor="composer" className="visually-hidden">{copy.chat.placeholder}</label>
            <div className="pc-composer-scroll">
              {held.length > 0 && !editMsg && <HeldFiles files={held} onRemove={(f) => setPasted({ chat: groupId, files: held.filter((x) => x !== f) })} />}
              <textarea
                id="composer"
                dir="auto"
                ref={composer}
                rows={1}
                placeholder={copy.chat.placeholder}
                value={text}
                maxLength={4000}
                aria-autocomplete={__HUB__ || direct ? undefined : 'list'}
                aria-controls={tags.length ? 'pc-at-list' : undefined}
                aria-activedescendant={tags.length ? `pc-at-list-${sel}` : undefined}
                onSelect={(e) => readCaret(e.currentTarget)}
                onPaste={(e) => {
                  const el = e.currentTarget;
                  const added = e.clipboardData.getData('text').replace(/\r\n/g, '\n');
                  if (el.value.length - (el.selectionEnd - el.selectionStart) + added.length > 4000) toast(copy.chat.longPaste);
                }}
                onBlur={() => setCaret(-1)}
                onChange={(e) => (setText(e.target.value), readCaret(e.target), setTagSel(0), setTagShut(at && at.start === tagShut && tagAt(e.target.value, e.target.selectionStart)?.start === tagShut ? tagShut : null), e.target.value.trim() && !editMsg && chat.noteTyping())}
                onKeyDown={(e) => {
                  if (e.nativeEvent.isComposing || e.keyCode === 229) return;
                  if (tags.length) {
                    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') return void (e.preventDefault(), setTagSel((sel + (e.key === 'ArrowDown' ? 1 : tags.length - 1)) % tags.length));
                    if (e.key === 'Enter' && !e.shiftKey) return void (e.preventDefault(), pickTag(tags[sel]!.name));
                    if (e.key === 'Escape') return void (e.preventDefault(), e.stopPropagation(), setTagShut(at!.start));
                  }
                  if (e.key === 'Escape' && editMsg) return void (e.preventDefault(), stopEdit());
                  if (e.key === 'Enter' && !e.shiftKey && enterSends()) {
                    e.preventDefault();
                    void submit();
                  }
                }}
              />
            </div>
            <button className={`btn pc-send${editMsg ? ' pc-send-save' : ''}`} aria-label={editMsg ? copy.chat.save : asAnon ? copy.anon.send : copy.chat.send} disabled={editMsg ? editMsg.busy || !text.trim() || text.trim() === editMsg.m.body : !text.trim() && !held.length}>{editMsg ? <span aria-hidden="true">{copy.chat.save}</span> : <SendIcon size={20} />}<span className="pc-send-anon" hidden={!asAnon || Boolean(editMsg)}><IncognitoIcon size={20} /></span></button>
          </div>
          {editMsg?.failed && <p className="msg err" role="alert">{copy.chat.editFailed}</p>}
        </form>}
        {__ADS__ && <AdStrip key={groupId} />}
      </main>

      {!direct && <Leaving>{!panelOff && (
        <aside className="pc-member-panel" aria-label={copy.chat.members}>
          <div className="pc-members-head">
            <h2>{copy.chat.members}</h2>{anonSwitch}
            <button ref={membersClose} type="button" className="icon-btn pc-rail-close" aria-label="Close" onClick={() => shutMembers(true)}><span aria-hidden="true">✕</span></button>
          </div>
          {switchError}
          {me && <MembersList live={chat.statuses} blocked={blocked} onToggleBlock={toggleBlock} groupId={groupId} meId={self!.id} teenGroup={teenGroup} refreshKey={membersKey + chat.roomRev} onChanged={() => setMembersKey((k) => k + 1)} onVote={(u, h) => setVoteTarget({ userId: u, handle: h })} onReport={(u) => setReport({ userId: u, groupId })} onProfile={canView ? setProfile : undefined} />}
        </aside>
      )}</Leaving>}
      {direct?.sheets}

      <MemberHoverCard groupId={groupId} hover={hover} side="right" live={chat.statuses} meId={self?.id} member={hovered && { ...hovered, seeded: isStarter(hovered.id), shoutOut: shoutOf(hovered.id), stars: starsOf(hovered.id) }}>
        {(m) =>
          me && (
            <MemberActions
              m={m}
              meId={self!.id}
              blocked={blocked.has(m.id)}
              onBlock={toggleBlock && (() => toggleBlock(m))}
              teenGroup={teenGroup}
              onProfile={canView ? setProfile : undefined}
              onMute={(x) => (x.muted ? api.del(`/api/mutes/${x.id}`) : mute(x.id, x.handle)).then(() => setMembersKey((k) => k + 1), () => toast(copy.errors.generic))}
              onAccept={(x) => accept(x.id, x.accepted)}
              onReport={(u) => setReport({ userId: u, groupId })}
              onVote={(u, h) => setVoteTarget({ userId: u, handle: h })}
            />
          )
        }
      </MemberHoverCard>
      <MessageMenu
        teen={me?.ageBand === 'teen'}
        m={menu}
        anchor={menuAnchor.current}
        mine={isMine(me, menu?.userId)}
        gone={menu != null && isGone(menu.userId, menu.ai)}
        onClose={() => setMenu(null)}
        onReply={replyWith}
        onReact={(m, e) => void react(m, e)}
        onMute={(u, h) => void mute(u, h)}
        onReport={(m) => setReport({ messageId: m.id, groupId })}
        onVote={direct ? undefined : (u, h) => setVoteTarget({ userId: u, handle: h })}
        onDelete={(m) => ((focusRow.current = null), setDeleting(m))}
        onHide={acting?.mode === 'view' ? undefined : (m) => void hide(m)}
        onEdit={acting?.mode === 'view' || direct?.foot ? undefined : startEdit}
      />
      <DeleteSheet target={deleting} onClose={() => setDeleting(null)} onDeleted={afterDelete} />
      <AnonProfileSheet open={creatingAnon} saveLabel={copy.anon.save} onClose={() => setCreatingAnon(false)} onSaved={() => (setCreatingAnon(false), void setAnon(true))} />
      <ReportSheet target={report} onClose={() => setReport(null)} />
      <BlockSheet name={blocking?.handle ?? null} onClose={() => setBlocking(null)} onConfirm={() => setBlock(blocking!, true)} />
      {me && <MemberPop teenGroup={teenGroup} accepted={members.find((x) => x.id === profile?.id)?.accepted} onAccept={() => void accept(profile!.id, members.find((x) => x.id === profile!.id)?.accepted).then(() => setMembersKey((k) => k + 1), () => toast(copy.errors.generic))} onVote={direct ? undefined : (u, h) => (setProfile(null), setMembersOpen(false), setVoteTarget({ userId: u, handle: h }))} gone={profile != null && isGone(profile.id, profile.ai)} groupId={groupId} who={profile && { status: members.find((x) => x.id === profile.id)?.status, ...profile, seeded: isStarter(profile.id), shoutOut: shoutOf(profile.id), stars: starsOf(profile.id) }} meId={self!.id} status={profile && statusFor(chat.statuses, me.id, profile.id, profile.ai)} muted={Boolean(profile && mutes.has(profile.id))} blocked={Boolean(profile && blocked.has(profile.id))} onClose={() => setProfile(null)} onReport={(u) => (setProfile(null), setMembersOpen(false), setReport({ userId: u, groupId }))} onMute={(w) => (mutes.has(w.id) ? api.del(`/api/mutes/${w.id}`).then(() => setMutes(new Set([...mutes].filter((x) => x !== w.id))), () => toast(copy.errors.generic)) : mute(w.id, w.handle))} onBlock={setBlock} />}
      <StartVoteSheet target={voteTarget} groupId={groupId} onClose={() => setVoteTarget(null)} onStarted={() => void chat.sync()} />
      <Sheet open={rules} onClose={() => setRules(false)} title={copy.chat.rules}>
        <p style={{ whiteSpace: 'pre-wrap' }}>{d?.rules || copy.chat.noRules}</p>
      </Sheet>
      <Sheet open={membersOpen} onClose={() => setMembersOpen(false)} title={copy.chat.members} variant="side" headExtra={anonSwitch} focusSelf>
        {switchError}
        {me && <MembersList live={chat.statuses} blocked={blocked} onToggleBlock={toggleBlock && ((m) => (setMembersOpen(false), toggleBlock(m)))} groupId={groupId} meId={self!.id} teenGroup={teenGroup} refreshKey={membersKey + chat.roomRev} onChanged={() => setMembersKey((k) => k + 1)} onVote={(u, h) => (setMembersOpen(false), setVoteTarget({ userId: u, handle: h }))} onReport={(u) => (setMembersOpen(false), setReport({ userId: u, groupId }))} onProfile={canView ? setProfile : undefined} />}
      </Sheet>
      {askingSwitch === groupId && d && <AskSheet groupId={groupId} title={fill(copy.ask.title, { room: d.name })} noText={false} anon={!anonOn} onClose={() => setAskingSwitch(null)} onSent={() => (setAskingSwitch(null), void chat.sync())} onIn={() => (setAskingSwitch(null), void chat.reload())} />}
      { }
      {!__HUB__ && <div ref={gearMenu} id={gearMenuId} popover="auto" className="pc-room-menu" onToggle={(e) => {
        const open = e.newState === 'open';
        setMore(open);
        if (open) e.currentTarget.querySelector('button')?.focus();
      }}>
        <div className="pc-menu">
          { }
          {chat.myState === 'member' && <BackgroundItems key={groupId} groupId={groupId} has={Boolean(chat.background)} close={() => gearMenu.current?.hidePopover?.()} onSent={() => void chat.sync()} />}
          {roomActions.filter(([a]) => a !== 'invite' && (a !== 'edit' || (chat.myState === 'member' && d)) && !(acting?.mode === 'view' && (a === 'edit' || a === 'leave'))).map(([a, label]) => <button key={a} onClick={() => roomAction(a)}><MenuIcon name={a} />{label}</button>)}
          {!direct && acting?.mode !== 'view' && chat.myState === 'member' && d && <button onClick={() => void toggleMute()}><MenuIcon name={d.muted ? 'unmute' : 'mute'} />{d.muted ? copy.chat.unmute : copy.chat.menu.muteShort}</button>}
          {chat.background && <button onClick={() => (gearMenu.current?.hidePopover?.(), setReport({ groupId, background: true }))}><MenuIcon name="report" />{copy.background.report}</button>}
        </div>
      </div>}
      <Sheet open={leaving === groupId} onClose={() => !leaveSending && setLeaving(null)} title={fill(copy.chat.leaveTitle, { name: d?.name ?? '' })}>
        <p>{d?.profiles && me?.anon ? copy.chat.leaveWho : copy.chat.leaveBody}</p>
        <button ref={stay} className="btn block" disabled={leaveSending} onClick={() => setLeaving(null)}>{copy.chat.deleteCancel}</button>
        {d?.profiles && me?.anon ? (
          <>
            {([['real', me.avatar], ['anon', me.anon.avatar]] as const).map(([who, emoji]) => (
              <button key={who} className="btn ghost block pc-leave-who" disabled={leaveSending} onClick={() => void leaveAs(who)}>
                <Avatar emoji={emoji} imageUrl={d.profiles![who].avatarUrl} size={24} />
                <span>{fill(copy.chat.leaveJust, { name: d.profiles![who].handle })}</span>
              </button>
            ))}
            <button className="btn ghost pc-danger block" disabled={leaveSending} aria-busy={leaveSending} onClick={() => void leaveAs('both')}>{copy.chat.leaveBoth}</button>
          </>
        ) : (
          <button className="btn ghost pc-danger block" disabled={leaveSending} aria-busy={leaveSending} onClick={() => void leaveAs()}>{copy.chat.leave}</button>
        )}
        {leaveFailed && <p className="msg err" role="alert">{copy.errors.generic}</p>}
      </Sheet>
      <InviteSheet open={inviting === groupId} groupId={groupId} confidential={chat.detail?.joinMode === 'confidential'} onClose={() => setInviting(null)} />
      {editing === groupId && d && <RoomForm key={groupId} room={d} alone={chat.counts.members <= 1} onClose={() => setEditing(null)} onSaved={() => void chat.sync()} />}
      <FilePickers
        onHold={hold}
        ref={pickers}
        onPhoto={(key, file, full) => {
          startUpload(key, groupId, file, replyTo?.id, full, speakAs);
          uploadStarted();
        }}
        onVideo={async (key, file, shrinker) => {
          const refused = await startVideo(key, groupId, file, replyTo?.id, shrinker, speakAs);
          if (!refused) uploadStarted();
          return refused;
        }}
        onFile={(key, file, settled) => {
          const refused = startFile(key, groupId, file, replyTo?.id, settled, speakAs);
          if (!refused) uploadStarted();
          return refused;
        }}
      />
      {!__HUB__ && <GifSheet open={gifOpen} chatId={groupId} onClose={() => setGifOpen(false)} onGif={(g) => void sendDraft({ gif: { url: g.url, source: g.source, alt: g.alt }, previewUrl: g.preview, previewSize: { width: g.width, height: g.height }, replyTo })} />}
      <MediaViewer
        open={viewer}
        setOpen={setViewer}
        messages={chat.items.flatMap((x) => (x.kind === 'message' ? [x.m] : []))}
        teen={me?.ageBand === 'teen'}
        isMine={(m) => isMine(me, m.userId)}
        gone={(m) => isGone(m.userId, m.ai)}
        hold={false}
        reader={false}
        onMore={(m) => {
          setViewer(null);
          setTimeout(() => {
            const row = document.getElementById(`m${m.id}`);
            menuAnchor.current = row?.querySelector<HTMLElement>('.pc-bubble') ?? row;
            setMenu(m);
          });
        }}
        onReact={(m, emoji) => void react(m, emoji)}
        onAccept={(uid) => void accept(uid)}
        onReport={(m, child) => setReport({ messageId: m.id, groupId, child })}
      />
    </ChatFrame>
    </RevealContext.Provider>
    </SpeakingAnon.Provider>
  );
}

export function renderItems(items: Item[]): { item: Item; first: boolean; last: boolean; showTime: boolean }[] {
  const out: { item: Item; first: boolean; last: boolean; showTime: boolean }[] = [];
  let prev: Item | null = null;
  for (const item of items) {
    let first = true;
    if (item.kind === 'message' && prev?.kind === 'message') {
      const sameUser = prev.m.userId === item.m.userId;
      const close = new Date(item.m.createdAt).getTime() - new Date(prev.m.createdAt).getTime() < 5 * 60_000 && sameDay(prev.m.createdAt, item.m.createdAt);
      first = !(sameUser && close);
    }
    if (!first && item.kind === 'message') {
      const before = out[out.length - 1];
      before.last = false;
      before.showTime = before.item.kind === 'message' && Math.floor(Date.parse(before.item.m.createdAt) / 60_000) !== Math.floor(Date.parse(item.m.createdAt) / 60_000);
    }
    out.push({ item, first, last: true, showTime: true });
    prev = item;
  }
  return out;
}
