import { Loading, Pic } from '../../components/Loading';
import { Fragment, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import type { ChildRequestCard as RequestInfo, JoinRequestInfo, MessageInfo, RoomEditInfo, UserStatus, VoteInfo } from '@app/shared';
import { AVATAR_NAMES, TARGET_REPLY_MAX } from '@app/shared';
import { Avatar, RoomMark, toast } from '../../components/ui';
import { MenuIcon, MoreIcon } from '../../components/icons';
import { api, ApiError } from '../../lib/api';
import { keepFocus } from '../../lib/keepFocus';
import { formatBytes } from '../../lib/formatBytes';
import { copy, fill, removalReason } from '../../copy';
import { fitReaders } from './readers';
import { holdRead } from './readHold';
import { canDownload, canReply, gridItems, isPulled, shownUrl, photoBox, type ItemLook } from './bubbles';
import { phoneWeb, useSwipeReply } from './swipeReply';
import { useItemLook } from './reveal';
import { Tiles, type TileProps } from './Tiles';
import { LinkCard, linked, type TagAt } from './LinkCard';
import { HubBody } from '../../hub/links';
import type { Upload } from './uploads';
import { useCardSeen } from '../entry/roomActivity';
import { VideoPlayer } from './VideoPlayer';
import { AskQuestionSheet } from './AskQuestionSheet';
import { useBlocked } from './Decide';
import { useSession } from '../../lib/sessionContext';
import { shortDate } from '../../lib/shortDate';
import { quoteLook } from './edits';
import { EditsSheet } from './sheets';
import { removeText } from './uploads';
import type { SendWhy } from './unsentStore';

export const time = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });

export function DayLine({ at }: { at: string }) {
  const d = new Date(at);
  const now = new Date();
  const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
  const text = d.toDateString() === now.toDateString() ? copy.chat.today
    : d.toDateString() === yesterday.toDateString() ? copy.chat.yesterday
    : d.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long', ...(d.getFullYear() === now.getFullYear() ? {} : { year: 'numeric' }) });
  return <h2 className="pc-day">{text}</h2>;
}

export function useQuietLog(loading: boolean): 'off' | undefined {
  const [quiet, setQuiet] = useState(false);
  useEffect(() => {
    if (loading) {
      setQuiet(true);
      return;
    }
    const t = setTimeout(() => setQuiet(false), 500);
    return () => clearTimeout(t);
  }, [loading]);
  return quiet ? 'off' : undefined;
}

export function SystemLine({ text, vars, flash }: { text: string; vars?: Record<string, string>; flash?: boolean }) {
  const line = vars ? text.split(/\[(\w+)\]/).map((t, i) => (i % 2 ? <bdi key={i} style={{ overflowWrap: 'anywhere' }}>{vars[t] ?? `[${t}]`}</bdi> : t)) : text;
  return <p className={flash ? 'pc-system pc-flash' : 'pc-system'}>{line}</p>;
}

function fillBumps(s: string, v: Record<string, number>, bump: Record<string, number> = {}) {
  return s.split(/\[(\w+)\]/).map((t, i) => (i % 2 ? <span key={i} className={bump[t] ? `pc-bump${bump[t]}` : undefined}>{v[t]}</span> : t));
}

const onMedia = (t: EventTarget) => (t as Element).closest('.pc-media, .pc-video, .pc-media-hidden');

function Quote({ of, onJumpTo }: { of: NonNullable<MessageInfo['replyTo']>; onJumpTo: (id: number) => void }) {
  const look = quoteLook(of);
  if (look === 'hidden') return <div className="pc-quote"><span>{copy.chat.messageYouDeleted}</span></div>;
  const handle = of.handle ?? copy.chat.deletedMember;
  const words = of.body || (of.kind ? { upload: copy.chat.quotePhoto, video: copy.chat.quoteVideo, gif: copy.chat.menuGif }[of.kind] : '');
  return (
    <button className="pc-quote" onClick={() => onJumpTo(of.id)} aria-label={look === 'before' ? fill(copy.chat.replyingToBefore, { handle, text: words }) : undefined}>
      <strong>{handle}</strong>
      {look === 'staff' ? <span>{copy.chat.removedByStaff}</span> : look === 'gone' ? <span className="pc-quote-gone">{copy.chat.messageGone}</span> : <span>{words}</span>}
      {look === 'before' && <span className="pc-quote-before">{copy.chat.beforeEdit}</span>}
    </button>
  );
}

function Meta({ at, edited, open, className }: { at: ReactNode; edited?: { id: number } | null; open: boolean; className: string }) {
  return (
    <p className={className}>
      {at}
      {edited && <> · {open ? <EditedButton id={edited.id} /> : <span className="pc-edited-text">{copy.chat.edited}</span>}</>}
    </p>
  );
}

function EditedButton({ id }: { id: number }) {
  const [sheet, setSheet] = useState(false);
  return (
    <>
      <button type="button" className="pc-edited" onClick={() => setSheet(true)}>{copy.chat.edited}</button>
      <EditsSheet messageId={sheet ? id : null} onClose={() => setSheet(false)} />
    </>
  );
}

type AvatarProps = { status: UserStatus | null; onProfile?: () => void; avatarHover?: React.HTMLAttributes<HTMLDivElement> };

function RunAvatar({ m, status, onProfile, avatarHover }: { m: MessageInfo } & AvatarProps) {
  const handle = m.handle ?? copy.chat.deletedMember;
  return (
    <div className="pc-av pc-av-end" {...avatarHover}>
      {onProfile ? (
        <button type="button" className="pc-av-btn" aria-label={[copy.profile.viewProfile, handle, status].filter(Boolean).join(', ')} aria-haspopup="dialog" onClick={onProfile}>
          <Avatar emoji={m.avatar} imageUrl={m.avatarUrl} size={32} status={status} />
        </button>
      ) : (
        <Avatar emoji={m.avatar} imageUrl={m.avatarUrl} size={32} status={status} />
      )}
    </div>
  );
}

export function SendBubble({ ms, mine, first, last, showTime, readOnly, peek, onJumpTo, part, tiles, children, ...avatar }: {
  ms: MessageInfo[];
  mine: boolean;
  first: boolean;
  last: boolean;
  showTime: boolean;
  readOnly?: boolean;
  peek?: boolean;
  onJumpTo: (id: number) => void;
  part: (i: number, quoted: number | undefined) => React.ReactNode;
  tiles: Omit<TileProps, 'items' | 'mine'>;
  children?: React.ReactNode;
} & AvatarProps) {
  const head = ms[0]!;
  const { me } = useSession();
  const anon = mine && head.userId === me?.anon?.id;
  const grid = peek ? [] : gridItems(ms);
  const tail = ms.at(-1)!;
  const quote = ms.find((m) => !m.deleted && m.replyTo)?.replyTo;
  const editedPart = ms.find((m) => m.editedAt && !m.deleted) ?? null;
  const gridSwipes = Boolean(tiles.onReply) && phoneWeb() && grid.some((m) => canReply(m, false));
  const only = ms.length === 1 && !children ? head : null;
  const look = ms.every((m) => m.deleted || isPulled(m)) && !children ? 'deleted' : only && only.body && !only.media && !only.mediaHidden && !only.preview && !only.replyTo ? 'text' : '';
  return (
    <div className={`pc-row pc-group ${mine ? 'mine' : ''} ${first ? 'first' : ''} ${last ? 'last' : ''}`}>
      {!mine && <div className="pc-av" />}
      <div className="pc-bubble-wrap">
        {head.byStaff && <span className="pc-staff-pill">{copy.admin.title}</span>}
        {!mine && first && <p className="pc-handle">{head.handle ?? copy.chat.deletedMember}{head.ai && ' '}<AiPill ai={head.ai} /></p>}
        <div className="pc-bubble-line">
          {!mine && last && <RunAvatar m={tail} {...avatar} />}
          <div className={`pc-bubble ${mine ? 'mine' : ''} ${anon ? 'anon' : ''} ${look}`}>
            {gridSwipes && <span className="pc-swipe-icon" aria-hidden="true"><MenuIcon name="reply" /></span>}
            {quote && <Quote of={quote} onJumpTo={onJumpTo} />}
            {ms.map((m, i) => (
              <Fragment key={m.id}>{!grid.includes(m) ? part(i, quote?.id) : m === grid[0] && <Tiles items={grid} mine={mine} {...tiles} />}</Fragment>
            ))}
            {children}
            <Meta className={`pc-meta ${showTime || editedPart ? '' : 'visually-hidden'}`} at={time(tail.createdAt)} edited={editedPart} open={!readOnly && editedPart?.userId != null} />
          </div>
        </div>
      </div>
      <span className="pc-side-space" />
    </div>
  );
}

export function Covered({ m, look, onShow, onReport, onAccept }: {
  m: MessageInfo;
  look: ItemLook;
  onShow: () => void;
  onReport: (child: boolean) => void;
  onAccept?: (userId: number, handle: string) => void;
}) {
  const viewing = useSession().acting?.mode === 'view';
  const handle = m.handle ?? copy.chat.deletedMember;
  const video = m.media?.kind === 'video';
  if (look === 'ok') return null;
  if (look === 'hidden') {
    return (
      <div className="pc-media-hidden">
        <p>{m.videoHidden ? copy.teen.hiddenVideo : copy.teen.hidden}</p>
        <div className="row wrap-row">
          {!viewing && m.userId && onAccept && <button className="btn ghost small" onClick={() => onAccept(m.userId!, handle)}>{fill(copy.teen.accept, { handle })}</button>}
          <button className="btn ghost small" onClick={() => onReport(false)}>{copy.chat.menu.report}</button>
        </div>
      </div>
    );
  }
  if (look === 'held') {
    return (
      <div className="pc-media-hidden">
        <p>{fill(copy.direct.requestPhoto, { name: handle })}</p>
        <div className="row wrap-row">
          <button className="btn ghost small" onClick={onShow}>{copy.chat.show}</button>
          <button className="btn ghost small" onClick={() => onReport(false)}>{copy.chat.menu.report}</button>
        </div>
      </div>
    );
  }
  const box = look === 'checking' && m.media ? photoBox(m.media, __HUB__) : undefined;
  return (
    <div className={box?.style ? 'pc-media-hidden sized' : 'pc-media-hidden'} style={box?.style}>
      <p>{video ? copy.teen.uncheckedVideo : copy.teen[look === 'flagged' ? 'nudity' : look]}</p>
      {look === 'checking' && <Loading quiet size={box?.sign ?? 56} />}
      {look !== 'checking' && (
        <div className="row wrap-row">
          <button className="btn ghost small" onClick={() => onReport(look === 'flagged')}>
            {look === 'flagged' ? copy.teen.reportChild : copy.chat.menu.report}
          </button>
          <button className="btn ghost small" onClick={onShow}>{copy.chat.show}</button>
        </div>
      )}
    </div>
  );
}

export function MessageBubble(props: {
  m: MessageInfo;
  mine: boolean;
  first: boolean;
  last: boolean;
  showTime: boolean;
  muted: boolean;
  status: UserStatus | null;
  teenViewer: boolean;
  pending?: 'sending' | 'failed';
  switched?: boolean;
  why?: SendWhy;
  onRemove?: (byKey: boolean) => void;
  onMenu: (anchor: HTMLElement) => void;
  onReply?: () => void;
  onRetry?: () => void;
  onReact?: (emoji: string) => void;
  onOpenMedia: (messageId: number, alt: string) => void;
  onAccept: (userId: number, handle: string) => void;
  onReport: (m: MessageInfo, child: boolean) => void;
  onJumpTo: (id: number) => void;
  onProfile?: () => void;
  avatarHover?: React.HTMLAttributes<HTMLDivElement>;
  pops?: Record<string, number>;
  readOnly?: boolean;
  peek?: boolean;
  holdPhotos?: boolean;
  part?: boolean;
  quoted?: number;
  fresh?: boolean;
  tags?: TagAt[];
  tagsMe?: boolean;
}) {
  const { m, mine } = props;
  const blocked = useBlocked();
  const { me, acting } = useSession();
  const looking = acting?.mode === 'view';
  const anon = mine && m.userId === me?.anon?.id;
  const [showMuted, setShowMuted] = useState(false);
  const wasLive = useRef(!m.deleted);
  const handle = m.handle ?? copy.chat.deletedMember;
  const pressTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const tap = useRef({ touch: false, at: -Infinity });
  const [shown, setShown] = useState(false);
  useEffect(() => {
    if (!shown) return;
    const own = `#m${m.id} .pc-bubble, #m${m.id} .pc-edge, #m${m.id}.pc-part`;
    const hide = (e: Event) => !document.querySelector('dialog[open]') && (e.type === 'scroll' || !(e.target as Element).closest(own)) && setShown(false);
    document.addEventListener('pointerdown', hide, true);
    document.addEventListener('scroll', hide, true);
    return () => {
      document.removeEventListener('pointerdown', hide, true);
      document.removeEventListener('scroll', hide, true);
    };
  }, [shown, m.id]);
  const swipeReply = useSwipeReply();
  const collapsed = props.muted && !showMuted && !mine;
  const video = m.media?.kind === 'video';
  const file = m.media?.kind === 'file';
  const { look, show } = useItemLook(m, { teen: props.teenViewer, mine, hold: Boolean(props.holdPhotos) }, collapsed || props.peek);
  if (collapsed) {
    return (
      <div className="pc-row">
        <p className="pc-muted-collapse">
          {copy.chat.mutedCollapse}{' '}
          <button className="text-btn" onClick={() => setShowMuted(true)}>{copy.chat.show}</button>
        </p>
      </div>
    );
  }
  const alt = m.media?.alt || fill(video ? copy.chat.videoFrom : copy.chat.photoFrom, { handle });
  const peekAlt = m.media?.kind === 'gif' ? copy.chat.menuGif : file ? copy.chat.menuFiles : alt;
  const ok = Boolean(m.media) && look === 'ok';
  const mediaUrl = m.media ? shownUrl(m.media.url, Boolean(props.holdPhotos)) : '';
  const empty = !props.onReact && looking && !m.body && !canDownload(m, look, false);
  const hasMenu = !props.readOnly && !isPulled(m) && !empty && (!m.deleted || (!mine && m.reportable && !looking));
  const swipes = phoneWeb() && Boolean(props.onReply) && canReply(m, Boolean(props.pending), props.readOnly);
  const swipe = swipeReply(swipes ? props.onReply : undefined);
  const press = {
    title: time(m.createdAt),
    onPointerDown: (e: React.PointerEvent<HTMLElement>) => {
      tap.current.touch = e.pointerType === 'touch';
      swipe.down(e);
    },
    onPointerMove: (e: React.PointerEvent<HTMLElement>) => {
      if (swipe.move(e)) tap.current.at = -Infinity;
    },
    onPointerUp: swipe.up,
    onPointerCancel: (e: React.PointerEvent<HTMLElement>) => {
      tap.current.at = -Infinity;
      swipe.cancel(e);
    },
    onClickCapture: swipe.click,
    onContextMenu: (e: React.MouseEvent) => tap.current.touch && hasMenu && onMedia(e.target) && e.preventDefault(),
    onClick: (e: React.MouseEvent<HTMLElement>) => {
      const t = tap.current;
      const own = (e.target as Element).closest('button, a, input, video, .pc-video');
      if (t.touch && own && onMedia(e.target)) setShown(true);
      if (!t.touch || own || m.id <= 0 || !hasMenu) return void (t.at = -Infinity);
      if (e.timeStamp - t.at > 300) {
        t.at = e.timeStamp;
        setShown((on) => !on);
        return;
      }
      t.at = -Infinity;
      setShown(false);
      window.getSelection()?.removeAllRanges();
      setTimeout(() => window.getSelection()?.removeAllRanges());
      props.onMenu(e.currentTarget);
    },
  };
  const touch = {
    onTouchStart: (e: React.TouchEvent<HTMLElement>) => {
      if (!onMedia(e.target)) return;
      const at = props.part ? e.currentTarget : e.currentTarget.querySelector<HTMLElement>('.pc-bubble');
      if (hasMenu && at) pressTimer.current = setTimeout(() => props.onMenu(at), 500);
    },
    onTouchEnd: () => void (pressTimer.current && clearTimeout(pressTimer.current)),
    onTouchMove: () => void (pressTimer.current && clearTimeout(pressTimer.current)),
  };
  const content = (
    <>
      {isPulled(m) ? (
        <p className="pc-text pc-deleted">{copy.chat.removedByStaff}</p>
      ) : m.deleted ? (
        <>
          <p className="pc-text pc-deleted">{m.removedByStaff ? copy.chat.removedByStaff : copy.chat.messageDeleted}</p>
          {m.removal && <p className="note">{fill(copy.chat.why, { reason: removalReason(m.removal.reason) })}</p>}
          {m.removal?.note && <p className="note">{m.removal.note}</p>}
        </>
      ) : (
        <>
          {m.replyTo && m.replyTo.id !== props.quoted && <Quote of={m.replyTo} onJumpTo={props.onJumpTo} />}
          {props.peek ? (m.media || m.mediaHidden) && <div className="pc-media-hidden pc-peek-media" role="img" aria-label={peekAlt} /> : (
            <>
              {(m.mediaHidden || (m.media && look !== 'ok')) && (
                <Covered
                  m={m}
                  look={m.mediaHidden ? 'hidden' : look}
                  onShow={show}
                  onReport={(child) => props.onReport(m, child)}
                  onAccept={props.readOnly ? undefined : props.onAccept}
                />
              )}
              {m.media && file && (
                <div className="pc-media-hidden pc-file">
                  <p><bdi>{m.media.name}</bdi> ({formatBytes(m.media.bytes ?? 0)})</p>
                  <p className="note">{copy.chat.fileWarning}</p>
                  <div className="row wrap-row">
                    <a className="btn ghost small" href={mediaUrl} download={m.media.name}>{copy.chat.download}</a>
                  </div>
                </div>
              )}
              {m.media && ok && video && <VideoPlayer url={mediaUrl} label={alt} poster={m.media.posterUrl && shownUrl(m.media.posterUrl, Boolean(props.holdPhotos))} />}
              {m.media && ok && !file && !video && (
                <button className={photoBox(m.media, __HUB__).className} style={photoBox(m.media, __HUB__).style} onClick={() => props.onOpenMedia(m.id, alt)}>
                  <Pic size={photoBox(m.media, __HUB__).sign} src={mediaUrl} alt={alt} loading="lazy" />
                </button>
              )}
            </>
          )}
          {m.body && (__HUB__ ? <HubBody n={m.id} text={m.body} /> : <p className="pc-text" dir="auto">{linked(m.body, props.tags)}</p>)}
          {!__HUB__ && m.preview && <LinkCard preview={m.preview} check={props.teenViewer && !mine} />}
        </>
      )}
    </>
  );
  const under = (
    <>
      {props.pending === 'failed' && (
        <Unsent line={failedLine(props.why, props.switched)} onRetry={props.onRetry} onRemove={props.onRemove} />
      )}
      {!m.deleted && !isPulled(m) && m.reactions.length > 0 && (
        <div className="pc-reactions">
          {m.reactions.map((r) => {
            const chip = `pc-reaction ${r.mine ? 'mine' : ''} ${props.pops?.[r.emoji] ? `pc-pop${props.pops[r.emoji]}` : ''}`;
            return props.onReact ? (
              <button key={r.emoji} className={`${chip}${blocked ? ' pc-blocked' : ''}`} aria-pressed={r.mine} aria-disabled={blocked ? true : undefined} onClick={blocked ?? (() => props.onReact!(r.emoji))} aria-label={`${r.emoji} ${r.count}`}>
                {r.emoji} {r.count}
              </button>
            ) : (
              <span key={r.emoji} className={chip}>{r.emoji} {r.count}</span>
            );
          })}
        </div>
      )}
    </>
  );
  const more = m.id > 0 && hasMenu && (
  <button className={`icon-btn pc-more pc-edge${shown ? ' on' : ''}`} aria-label={fill(copy.chat.menu.more, { handle })} aria-haspopup="dialog" onClick={(e) => props.onMenu(e.currentTarget)}>
    <MoreIcon size={20} />
  </button>
);
  if (props.part) {
    return (
      <div className={`${props.fresh ? 'pc-part pc-new' : 'pc-part'}${props.tagsMe ? ' pc-tags-me' : ''}`} id={`m${m.id}`} tabIndex={-1} {...touch} {...press}>
        {swipes && <span className="pc-swipe-icon" aria-hidden="true"><MenuIcon name="reply" /></span>}
        {content}
        {under}
        {more}
      </div>
    );
  }
  return (
    <div
      className={`pc-row ${mine ? 'mine' : ''} ${props.first ? 'first' : ''} ${props.last ? 'last' : ''}`}
      id={`m${m.id}`}
      tabIndex={-1}
      {...touch}
    >
      {!mine && <div className="pc-av" />}
      <div className="pc-bubble-wrap">
        {m.byStaff && <span className="pc-staff-pill">{copy.admin.title}</span>}
        {!mine && props.first && <p className="pc-handle">{handle}{m.ai && ' '}<AiPill ai={m.ai} /></p>}
        <div className="pc-bubble-line">
          {!mine && props.last && <RunAvatar m={m} status={props.status} onProfile={props.onProfile} avatarHover={props.avatarHover} />}
          <div
            className={`pc-bubble ${mine ? 'mine' : ''} ${anon ? 'anon' : ''} ${props.tagsMe ? 'pc-tags-me' : ''} ${m.isVoteReply ? 'vote-reply' : ''} ${isPulled(m) ? 'deleted' : m.deleted ? (wasLive.current ? 'deleted pc-softens' : 'deleted') : m.body && !m.media && !m.mediaHidden && !m.preview && !m.replyTo ? 'text' : ''}`}
            {...press}
          >
            {swipes && <span className="pc-swipe-icon" aria-hidden="true"><MenuIcon name="reply" /></span>}
            {content}
            { }
            <Meta
              className={`pc-meta ${props.showTime || props.pending || m.editedAt ? '' : 'visually-hidden'}`}
              at={props.pending === 'sending' ? copy.chat.sending : time(m.createdAt)}
              edited={m.editedAt && !m.deleted && !props.pending ? m : null}
              open={!props.readOnly && m.userId != null}
            />
          </div>
          {more}
        </div>
        {under}
      </div>
    </div>
  );
}

export function useCountdown(endsAt: string | null): string {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!endsAt) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [endsAt]);
  if (!endsAt) return '';
  const left = Math.max(0, Math.round((new Date(endsAt).getTime() - now) / 1000));
  return `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`;
}

export function useAnnouncer(vote: VoteInfo | null, left: string, isTarget: boolean): string {
  const [msg, setMsg] = useState('');
  const lastCount = useRef(0);
  const announced = useRef(new Set<string>());
  useEffect(() => {
    if (!vote) {
      announced.current.clear();
      return;
    }
    const key = `${vote.id}:${left}`;
    if (!announced.current.has(`${vote.id}:start`)) {
      announced.current.add(`${vote.id}:start`);
      setMsg(isTarget ? copy.vote.targetTitle : fill(copy.vote.cardTitle, { handle: vote.targetHandle }));
    } else if ((left === '1:00' || left === '0:10') && !announced.current.has(key)) {
      announced.current.add(key);
      setMsg(fill(copy.vote.left, { time: left }));
    }
  }, [vote, left, isTarget]);
  useEffect(() => {
    if (!vote) return;
    if (Date.now() - lastCount.current < 5000) return;
    lastCount.current = Date.now();
    setMsg(`${fill(copy.vote.counts, { x: vote.removeCount, y: vote.keepCount })}. ${fill(copy.vote.needed, { z: vote.needed })}`);
  }, [vote?.removeCount, vote?.keepCount, vote?.needed]);
  return msg;
}

export function CancelVote({ url, label = copy.vote.cancelVote, onChanged }: { url: string; label?: string; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const cancel = async () => {
    setBusy(true);
    await api.post(url).catch(voteFailed);
    setBusy(false);
    onChanged();
  };
  return <button type="button" className="btn ghost" disabled={busy} onClick={() => void cancel()}>{label}</button>;
}

let handover = false;
export function useCardHandover() {
  const ref = useRef<HTMLElement>(null);
  useLayoutEffect(() => {
    const card = ref.current!;
    if (handover) card.focus();
    handover = false;
    return () => {
      if (!card.contains(document.activeElement)) return;
      handover = true;
      setTimeout(() => (handover = false));
    };
  }, []);
  return ref;
}

export function VoteCard({ vote, isTarget, onChanged, onReply, drop, tally }: { vote: VoteInfo; isTarget: boolean; onChanged: () => void; onReply: (text: string) => Promise<boolean>; drop?: boolean; tally?: Record<string, number> }) {
  const left = useCountdown(vote.endsAt);
  const [busy, setBusy] = useState(false);
  const [reply, setReply] = useState('');
  const [sentFor, setSentFor] = useState<number | null>(null);
  const replySent = vote.targetReplied || sentFor === vote.id;
  const blocked = useBlocked();
  const cast = async (choice: 'remove' | 'keep') => {
    setBusy(true);
    await api.post(`/api/votes/${vote.id}/ballot`, { choice }).catch(voteFailed);
    setBusy(false);
    onChanged();
  };
  const total = Math.max(vote.needed, 1);
  const card = useCardHandover();
  useCardSeen(card, `vote:${vote.id}`);
  return (
    <section ref={card} className={drop ? 'pc-vote pc-drop' : 'pc-vote'} id="vote-card" aria-labelledby="vote-title" tabIndex={-1}>
      <h2 id="vote-title">{isTarget ? copy.vote.targetTitle : fill(copy.vote.cardTitle, { handle: vote.targetHandle })}</h2>
      {vote.reason && <p className="note">{fill(copy.vote.reasonLabel, { reason: vote.reason })}</p>}
      <p className="pc-timer" aria-live="off">{fill(copy.vote.left, { time: left })}</p>
      <p>{fillBumps(copy.vote.counts, { x: vote.removeCount, y: vote.keepCount }, tally)}</p>
      <div className="pc-progress" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={Math.min(vote.removeCount, total)} aria-label={fill(copy.vote.needed, { z: vote.needed })}>
        <span style={{ width: `${Math.min(100, (vote.removeCount / total) * 100)}%` }} />
      </div>
      {!isTarget && <p className="note">{fill(copy.vote.needed, { z: vote.needed })}</p>}
      {isTarget ? (
        <>
          <p>{copy.vote.targetBody}</p>
          {replySent ? (
            <p className="msg ok" role="status">{copy.vote.replySent}</p>
          ) : (
            <form
              className="stack"
              onSubmit={async (e) => {
                e.preventDefault();
                if (!reply.trim()) return;
                if (await onReply(reply.trim())) setSentFor(vote.id);
              }}
            >
              <div className="field">
                <label htmlFor="target-reply">{copy.vote.yourReply}</label>
                <textarea id="target-reply" maxLength={TARGET_REPLY_MAX} value={reply} onChange={(e) => setReply(e.target.value)} />
                <p className="counter">{reply.length}/{TARGET_REPLY_MAX}</p>
              </div>
              <button className="btn">{copy.vote.sendReply}</button>
            </form>
          )}
        </>
      ) : (
        <>
          {vote.canVote !== false && <div className="row">
            {(['remove', 'keep'] as const).map((c) => (
              <button key={c} className={`btn ${vote.myChoice === c ? '' : 'ghost'} pc-vote-btn${blocked ? ' pc-blocked' : ''}`} aria-pressed={vote.myChoice === c} aria-disabled={blocked ? true : undefined} disabled={busy} onClick={blocked ?? (() => void cast(c))}>
                {c === 'remove' ? copy.vote.remove : copy.vote.keep}
                {vote.myChoice === c && <span className="pc-yourvote"> · {copy.vote.yourVote}</span>}
              </button>
            ))}
          </div>}
          {vote.canVote === false && <p className="note">{copy.vote.teensOnly}</p>}
          {vote.myChoice && <p className="note">{fill(copy.vote.voted, { choice: vote.myChoice })}</p>}
        </>
      )}
      {vote.mine && <CancelVote url={`/api/votes/${vote.id}/cancel`} onChanged={onChanged} />}
    </section>
  );
}

const editCopy = (c: RoomEditInfo['changes']) => (c.delete ? copy.deleteRoom : c.newLink ? copy.newLink : copy.edit);

export const editTitle = (e: RoomEditInfo) => {
  const t = editCopy(e.changes);
  return e.byHandle == null ? t.someone : fill(t.cardTitle, { handle: e.byHandle });
};

const Look = ({ emoji, pictureUrl }: { emoji: string; pictureUrl: string | null }) => (
  <span className="pc-edit-look" role="img" aria-label={pictureUrl ? copy.chat.roomPicture : (AVATAR_NAMES[emoji] ?? copy.create.emojiDefault)}>
    <RoomMark emoji={emoji} url={pictureUrl} size={40} />
  </span>
);

export function EditCount({ edit, tally }: { edit: RoomEditInfo; tally?: Record<string, number> }) {
  const left = useCountdown(edit.endsAt);
  return (
    <>
      <p className="pc-timer" aria-live="off">{fill(copy.vote.left, { time: left })}</p>
      <p>{fillBumps(copy.rejoin.said, { x: edit.yes }, tally)}</p>
      <p className="note">{fill(copy.rejoin.needed, { z: edit.needed })}</p>
    </>
  );
}

export function EditVoteCard({ edit, picture, onChanged, drop, tally }: { edit: RoomEditInfo; picture?: ReactNode; onChanged: () => void; drop?: boolean; tally?: Record<string, number> }) {
  const [busy, setBusy] = useState(false);
  const blocked = useBlocked();
  const cast = async (choice: 'yes' | 'no') => {
    setBusy(true);
    await api.post(`/api/room-edits/${edit.id}/ballot`, { choice }).catch(voteFailed);
    setBusy(false);
    onChanged();
  };
  const c = edit.changes;
  const card = useCardHandover();
  useCardSeen(card, `edit:${edit.id}`);
  const join = { public: copy.create.public, invite: copy.create.private, hidden: copy.create.hidden, confidential: copy.create.confidential };
  const rows: [string, ReactNode, ReactNode][] = [];
  if (c.name) rows.push([copy.create.name, c.name.from, c.name.to]);
  if (c.look) rows.push([copy.chat.roomPicture, <Look {...c.look.from} />, <Look {...c.look.to} />]);
  if (c.topic) rows.push([copy.create.topic, c.topic.from, c.topic.to]);
  if (c.description) rows.push([copy.create.description, c.description.from, c.description.to || '—']);
  if (c.rules) rows.push([copy.chat.rules, c.rules.from, c.rules.to || '—']);
  if (c.joinMode) rows.push([copy.create.joinTitle, join[c.joinMode.from], join[c.joinMode.to]]);
  return (
    <section ref={card} className={drop ? 'pc-vote pc-drop' : 'pc-vote'} id="edit-card" aria-labelledby="edit-title" tabIndex={-1}>
      <h2 id="edit-title">{editTitle(edit)}</h2>
      {c.delete && <p>{copy.deleteRoom.cardBody}</p>}
      {c.newLink ? (
        <p>{copy.newLink.cardBody}</p>
      ) : (
        <dl className="pc-edit-changes">
          {rows.map(([label, from, to]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>
                <del><bdi>{from}</bdi></del> → <ins><bdi>{to}</bdi></ins>
              </dd>
            </div>
          ))}
        </dl>
      )}
      {picture}
      <EditCount edit={edit} tally={tally} />
      {edit.canVote && (
        <div className="row">
          {(['yes', 'no'] as const).map((choice) => (
            <button key={choice} type="button" className={`btn ${edit.myChoice === choice ? '' : 'ghost'} pc-vote-btn${blocked ? ' pc-blocked' : ''}`} aria-pressed={edit.myChoice === choice} aria-disabled={blocked ? true : undefined} disabled={busy} onClick={blocked ?? (() => void cast(choice))}>
              {editCopy(c)[choice]}
            </button>
          ))}
        </div>
      )}
      {edit.mine && <CancelVote url={`/api/room-edits/${edit.id}/cancel`} onChanged={onChanged} />}
    </section>
  );
}

export function VoteStrip({ title, endsAt, onOpen }: { title: string; endsAt: string | null; onOpen: () => void }) {
  const left = useCountdown(endsAt);
  return (
    <button type="button" className="pc-vote-strip" onClick={onOpen}>
      <strong>{title}</strong>
      {endsAt && <span>{fill(copy.vote.left, { time: left })}</span>}
    </button>
  );
}

export function StarterPill({ seeded }: { seeded?: boolean }) {
  return seeded ? <span className="pill">{copy.chat.starter}</span> : null;
}

export function AiPill({ ai }: { ai?: { owner: string | null } | null }) {
  if (!ai) return null;
  return <span className="pill">{ai.owner ? fill(copy.ais.label, { owner: ai.owner }) : copy.ais.pill}</span>;
}

type JoinPart = 'message' | 'question' | 'answer';

function JoinText({ text, label, onReport }: { text: string; label?: string; onReport?: () => void }) {
  if (!text) return <p className="note">{copy.chat.removedByStaff}</p>;
  return (
    <>
      <p className="pc-join-text">{text}</p>
      {onReport && <button type="button" className="text-btn pc-join-report" aria-label={label} onClick={onReport}>{copy.chat.menu.report}</button>}
    </>
  );
}

export function RejoinCard({ r, onChanged, drop, tally, myHandle, onReport }: { r: JoinRequestInfo; onChanged: () => void; drop?: boolean; tally?: Record<string, number>; myHandle?: string; onReport?: (part: JoinPart, id: number) => void }) {
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
  const blocked = useBlocked();
  const ai = r.kind === 'ai_invite';
  const card = useRef<HTMLElement>(null);
  useCardSeen(card, `ask:${r.id}`);
  const title = fill(r.kind === 'rejoin' ? copy.rejoin.asks : r.kind === 'ask_to_join' ? copy.rejoin.asksJoin : ai ? copy.rejoin.asksAi : copy.rejoin.asksInvite, { handle: r.handle, owner: r.proposer ?? '' });
  const toggle = async (side: 'yes' | 'no' = 'yes') => {
    setBusy(true);
    await api.post(`/api/requests/${r.id}/${side}`, { [side]: !(side === 'yes' ? r.iSaidYes : r.iSaidNo) }).catch(voteFailed);
    setBusy(false);
    onChanged();
  };
  const report = (part: JoinPart, id: number) => onReport && (() => onReport(part, id));
  if (!ai) {
    const mine = <span className="pc-yourvote"> · {copy.vote.yourVote}</span>;
    return (
      <section ref={card} className={drop ? 'pc-vote pc-drop' : 'pc-vote'} aria-label={title}>
        <h2>{title}</h2>
        {r.message !== null && (
          <div className="pc-join-msg">
            <div className="pc-join-box"><JoinText text={r.message} /></div>
            {r.message && !r.mine && <button type="button" className="text-btn pc-join-report" aria-label={fill(copy.rejoin.reportMessage, { handle: r.handle })} onClick={report('message', r.id)}>{copy.chat.menu.report}</button>}
          </div>
        )}
        {r.questions.map((q) => (
          <div key={q.id} className="pc-join-box">
            <p className="note">{fill(copy.rejoin.asked, { handle: q.handle })}</p>
            <div className="pc-join-q"><JoinText text={q.question} label={fill(copy.rejoin.reportQuestion, { handle: q.handle })} onReport={r.mine || q.handle === myHandle ? undefined : report('question', q.id)} /></div>
            <hr />
            {q.answer === null ? (
              <p className="note">{copy.rejoin.noAnswer}</p>
            ) : (
              <>
                <p className="note">{fill(copy.rejoin.answered, { handle: r.handle })}</p>
                <JoinText text={q.answer} label={fill(copy.rejoin.reportAnswer, { handle: r.handle })} onReport={r.mine ? undefined : report('answer', q.id)} />
              </>
            )}
          </div>
        ))}
        <p>{fillBumps(copy.rejoin.saidBoth, { x: r.yes, y: r.no }, tally)}</p>
        <p className="note">{fill(copy.rejoin.neededEither, { z: r.needed })}</p>
        { }
        {r.mine ? null : (
          <>
            <button type="button" className={`btn ${r.iSaidNo ? 'ghost' : ''}${blocked ? ' pc-blocked' : ''}`} aria-pressed={r.iSaidYes} aria-disabled={blocked ? true : undefined} disabled={busy} onClick={blocked ?? (() => void toggle('yes'))}>
              {r.kind === 'rejoin' ? copy.rejoin.letBack : copy.rejoin.letIn}
              {r.iSaidYes && mine}
            </button>
            <button type="button" className={`btn ${r.iSaidNo ? '' : 'ghost'}${blocked ? ' pc-blocked' : ''}`} aria-pressed={r.iSaidNo} aria-disabled={blocked ? true : undefined} disabled={busy} onClick={blocked ?? (() => void toggle('no'))}>
              {copy.rejoin.notThisTime}
              {r.iSaidNo && mine}
            </button>
          </>
        )}
        {!r.mine && <button type="button" className="btn ghost" onClick={() => setAsking(true)}>{copy.rejoin.ask}</button>}
        {asking && <AskQuestionSheet requestId={r.id} handle={r.handle} onClose={() => setAsking(false)} onSent={() => (setAsking(false), onChanged())} />}
      </section>
    );
  }
  return (
    <section ref={card} className={drop ? 'pc-vote pc-drop' : 'pc-vote'} aria-label={title}>
      <h2>{title}</h2>
      <p>{fillBumps(copy.rejoin.said, { x: r.yes }, tally)}</p>
      <p className="note">{fill(copy.rejoin.needed, { z: r.needed })}</p>
      {ai && <p className="note">{copy.rejoin.aiNote}</p>}
      {(
        <button className={`btn ${r.iSaidYes ? 'ghost' : ''}${blocked ? ' pc-blocked' : ''}`} aria-pressed={r.iSaidYes} aria-disabled={blocked ? true : undefined} disabled={busy} onClick={blocked ?? (() => void toggle())}>
          {r.iSaidYes ? copy.rejoin.saidYes : copy.rejoin.letItIn}
        </button>
      )}
    </section>
  );
}

const failedLine = (why?: SendWhy, switched?: boolean) => (switched ? copy.chat.notSentSwitched : why === 'offline' ? copy.chat.notSentOffline : why === 'fast' ? copy.chat.notSentFast : why === 'lost' ? copy.chat.notSentLost : copy.chat.notSent);

function Unsent({ line, onRetry, onRemove }: { line: string; onRetry?: () => void; onRemove?: (byKey: boolean) => void }) {
  return (
    <div className="row pc-unsent">
      <button type="button" className="pc-failed" onClick={onRetry}>{line}</button>
      {onRemove && <button type="button" className="btn ghost small" onClick={(e) => onRemove(e.detail === 0)}>{copy.chat.heldRemove}</button>}
    </div>
  );
}

export function removedToast(undo: (() => void) | undefined, byKey: boolean) {
  if (!undo) return;
  const box = (by: boolean | undefined) => by && requestAnimationFrame(() => document.getElementById('composer')?.focus());
  box(byKey);
  toast(copy.chat.removedUnsent, { label: copy.chat.undo, run: (k) => (undo(), void box(k)) }, false, 6000);
}

const voteFailed = (e: unknown) => (e instanceof ApiError && ['vote_closed', 'vote_not_found', 'request_not_found', 'request_closed'].includes(e.code) ? undefined : toast(copy.errors.generic));

type PendingProps = { onCancel: (key: string) => void; onRetry: (key: string) => void };

function PendingContent({ u, onRetry }: { u: Upload; onRetry: PendingProps['onRetry'] }) {
  const error = u.error === 'blocked' ? copy.chat.fileBlocked : u.error === 'too_big' ? (u.name ? copy.chat.fileTooBig : copy.chat.photoTooBig) : u.error === 'full' ? copy.chat.photoFull : u.error === 'limit' ? copy.chat.uploadLimit : u.error === 'type' ? copy.chat.fileType : u.error === 'shrink' ? copy.chat.cantShrink : u.error && copy.errors.generic;
  return (
    <>
      {u.text != null || u.name ? <p className="pc-text">{u.text ?? u.name}</p> : <div className="pc-media">{u.video ? <video src={`${u.preview}#t=0.1`} preload="metadata" muted playsInline /> : <img src={u.preview} alt="" />}</div>}
      {u.text != null || u.error === 'reply' ? (
        u.error ? <Unsent line={failedLine(u.why)} onRetry={() => onRetry(u.key)} onRemove={u.text != null ? (byKey) => removedToast(removeText(u.key), byKey) : undefined} /> : <p className="note" role="status">{copy.chat.sending}</p>
      ) : error ? (
        <p className="msg err" role="status">{error}</p>
      ) : (
        <>
          {u.converting && <p className="note" role="status">{copy.chat.videoReady}</p>}
          <div className="pc-progress" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={u.progress} aria-label={u.converting ? copy.chat.videoReady : copy.chat.upload}>
            <span style={{ width: `${u.progress}%` }} />
          </div>
        </>
      )}
    </>
  );
}

const cancellable = (u: Upload) => u.text == null && !u.sending && u.sentId == null;
const Cancel = ({ u, side, onCancel }: { u: Upload; side?: boolean; onCancel: PendingProps['onCancel'] }) =>
  cancellable(u) && <button className={side ? 'icon-btn pc-part-side' : 'icon-btn'} aria-label={copy.chat.cancelUpload} onClick={() => onCancel(u.key)}><span aria-hidden="true">✕</span></button>;

export function PendingPart({ u, onCancel, onRetry }: { u: Upload } & PendingProps) {
  return (
    <div className="pc-part pc-uploading">
      <PendingContent u={u} onRetry={onRetry} />
      <Cancel u={u} side onCancel={onCancel} />
    </div>
  );
}

export function PendingUpload({ us, onCancel, onRetry }: { us: Upload[] } & PendingProps) {
  const one = us.length === 1 ? us[0]! : null;
  const anon = us[0]!.as === 'anon';
  return (
    <div className={`pc-row mine first last pc-uploading ${one ? '' : 'pc-group'}`}>
      <div className="pc-bubble-wrap">
        <div className={`pc-bubble mine ${anon ? 'anon' : ''}`}>
          {one ? <PendingContent u={one} onRetry={onRetry} /> : us.map((u) => <PendingPart key={u.key} u={u} onCancel={onCancel} onRetry={onRetry} />)}
        </div>
      </div>
      {one ? <Cancel u={one} onCancel={onCancel} /> : <span className="pc-side-space" />}
    </div>
  );
}

export type Reader = { id: number; handle: string; avatar: string | null; avatarUrl?: string | null; status: UserStatus | null };
export function ReadRow({ people, typing, width, indent, viewed, can, open, hover, card }: {
  people: Reader[];
  typing: ReadonlySet<number>;
  width: number;
  indent?: boolean;
  viewed?: boolean;
  can: (id: number) => boolean;
  open: (id: number, el: HTMLElement, held: boolean) => void;
  hover?: (id: number) => React.HTMLAttributes<HTMLElement>;
  card?: (p: Reader) => Pick<React.ComponentProps<typeof Avatar>, 'card' | 'person'>;
}) {
  const { shown, rest } = fitReaders(width, people.map((p) => p.id), typing);
  const by = new Map(people.map((p) => [p.id, p]));
  const names = people.slice(0, 3).map((p) => p.handle).join(', ');
  const label = people.length > 3 ? fill(copy.chat.readByMore, { names, n: people.length - 3 }) : fill(copy.chat.readBy, { names });
  const row = useRef<HTMLDivElement>(null);
  const opener = useRef(open);
  opener.current = open;
  useEffect(() => holdRead(row.current!, (id, pic) => opener.current(id, pic, true)), []);
  return (
    <div ref={row} className={indent && !viewed ? 'pc-read-row other' : 'pc-read-row'} role="group" aria-label={label}>
      {viewed && <span className="pc-read-word" aria-hidden="true">{copy.chat.viewed}</span>}
      {shown.map((id) => {
        const p = by.get(id)!;
        const t = typing.has(id);
        const pic = <Avatar emoji={p.avatar} imageUrl={p.avatarUrl} size={24} status={t ? null : p.status} {...card?.(p)} />;
        const mark = { className: 'pc-read-pic', 'data-typing': t ? '' : undefined };
        if (!can(id)) return <span key={id} {...mark} aria-hidden="true">{pic}</span>;
        return (
          <button key={id} type="button" {...mark} data-id={id} aria-label={p.handle} aria-haspopup="dialog" {...hover?.(id)} onClick={(e) => e.detail === 0 && open(id, e.currentTarget, false)}>
            {pic}
          </button>
        );
      })}
      {rest > 0 && <span className="pc-read-more" aria-hidden="true">+{rest}</span>}
    </div>
  );
}


const ago = (iso: string) => {
  const s = Math.round((Date.parse(iso) - Date.now()) / 1000);
  const [n, unit] = Math.abs(s) < 60 ? [0, 'second' as const] : Math.abs(s) < 3600 ? [Math.round(s / 60), 'minute' as const] : Math.abs(s) < 86400 ? [Math.round(s / 3600), 'hour' as const] : [Math.round(s / 86400), 'day' as const];
  return new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' }).format(n, unit);
};

export function ChildRequestCard({ card, onChanged, drop }: { card: RequestInfo; onChanged: () => void; drop?: boolean }) {
  const t = copy.childRequest;
  const { acting } = useSession();
  const handover = useCardHandover();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [full, setFull] = useState(false);
  const entry = card.kind === 'entry';
  const parent = card.link != null;
  const answer = async (approve: boolean) => {
    keepFocus();
    setBusy(true);
    setFailed(false);
    setFull(false);
    try {
      await api.post(`/api/family/${card.link}/join-again`, { roomId: card.roomId, approve });
      onChanged();
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) onChanged();
      setFull(e instanceof ApiError && e.code === 'group_full');
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };
  const soon = acting?.mode === 'act' ? null : card.from ? fill(copy.family.ageAskSoon, { date: shortDate(card.from) }) : card.undated ? fill(copy.family.ageAskUndated, { name: card.child }) : null;
  const open = card.state === 'asked' && card.mine == null;
  const line = parent
    ? card.state === 'yes' ? (card.mine === 'yes' || !card.by ? (entry ? t.youSaidYes : t.approved) : fill(t.answeredBy, { name: card.by }))
      : card.state === 'no' ? t.youSaidNo
      : open ? null : card.canStill?.length ? fill(t.youSaidNoOthers, { names: card.canStill.join(', ') }) : t.youSaidNo
    : card.state === 'yes' ? (entry ? (card.room_vote === 'in' ? t.voteIn : card.room_vote === 'no' ? t.voteNo : card.room_vote === 'cancelled' ? t.voteCancelled : card.room_vote === 'ended' ? t.voteEnded : t.parentYes) : t.backIn) : card.state === 'no' ? (card.invited ? copy.family.askRefused : (card.parents ?? 1) > 1 ? t.childNoAll : t.childNo) : null;
  return (
    <section ref={handover} className={drop ? 'pc-vote pc-drop' : 'pc-vote'} aria-labelledby={`req-${card.id}`} tabIndex={-1}>
      <p className="pc-vote-label">{parent ? fill(t.labelParent, { name: card.child }) : t.labelChild}</p>
      <h2 id={`req-${card.id}`}>{parent ? fill(entry ? t.titleEntry : t.titleAgain, { name: card.child, room: card.room }) : fill(entry ? t.childTitleEntry : t.childTitleAgain, { room: card.room })}</h2>
      {open && parent && <p className="note">{fill(entry ? t.noteEntry : t.noteAgain, { name: card.child })}</p>}
      {card.state === 'asked' && <p className="note">{fill(t.asked, { time: ago(card.askedAt) })}</p>}
      {open && parent && !entry && <p className="msg err">{fill(t.warningAgain, { name: card.child })}</p>}
      {open && parent && soon && <p className="note">{soon}</p>}
      {open && parent && acting?.mode !== 'view' && (
        <div className="row wrap-row">
          <button type="button" className="btn pc-vote-btn" disabled={busy || Boolean(soon)} onClick={() => void answer(true)}>{t.approve}</button>
          <button type="button" className="btn ghost pc-vote-btn" disabled={busy} onClick={() => void answer(false)}>{t.notNow}</button>
        </div>
      )}
      {failed && <p className="msg err" role="status">{full ? copy.list.full : copy.errors.generic}</p>}
      {!parent && card.state === 'asked' && (card.invited
        ? <p role="status"><strong>{copy.family.askingParent}</strong></p>
        : <p role="status"><strong>{entry ? t.waitingEntry : t.waiting}</strong> {entry ? t.waitingEntryNote : t.waitingAgain}</p>)}
      {line && <p role="status">{line}</p>}
      {parent && entry && card.state === 'yes' && (card.mine === 'yes' || !card.by) && (card.room_vote == null || card.room_vote === 'waiting') && <p className="note">{t.youSaidYesNote}</p>}
      {!parent && entry && card.state === 'yes' && (card.room_vote == null || card.room_vote === 'waiting') && <p className="note">{t.voting}</p>}
    </section>
  );
}

export function RequestBar({ index, total, onMove }: { index: number; total: number; onMove: (to: number) => void }) {
  const t = copy.childRequest;
  const prev = useRef<HTMLButtonElement>(null);
  const next = useRef<HTMLButtonElement>(null);
  const went = useRef<'prev' | 'next' | null>(null);
  useEffect(() => {
    if (went.current === 'prev' && !prev.current) next.current?.focus();
    if (went.current === 'next' && !next.current) prev.current?.focus();
    went.current = null;
  }, [index, total]);
  return (
    <nav className="pc-reqbar" aria-label={t.barLabel}>
      <span className="pc-reqbar-n" aria-hidden="true">{total}</span>
      <span className="pc-reqbar-t" role="status">{index + 1} {fill(t.bar, { total: String(total) })}</span>
      {index > 0 && <button ref={prev} type="button" className="text-btn" onClick={() => (void (went.current = 'prev'), onMove(index - 1))}>{t.previous}</button>}
      {index < total - 1 && <button ref={next} type="button" className="text-btn" onClick={() => (void (went.current = 'next'), onMove(index + 1))}>{t.next}</button>}
    </nav>
  );
}
