import { RemoveSheet } from '../../components/RemoveSheet';
import { useGiveUp } from '../../components/useGiveUp';
import { Loading, Pic } from '../../components/Loading';
import { placeOffRow } from './readers';
import { DownloadIcon, MenuIcon } from '../../components/icons';
import { useDownload } from './reveal';
import { usePhotoSave } from './usePhotoSave';
import { forwardRef, useEffect, useId, useImperativeHandle, useLayoutEffect, useRef, useState, type KeyboardEvent as ReactKeyEvent } from 'react';
import { useNavigate, type NavigateFunction } from 'react-router';
import type { InviteFound, InviteLookup, MemberInfo, RoomEmailInviteView, MessageInfo, ReportReason, UserStatus } from '@app/shared';
import { REACTIONS } from '@app/shared';
import { Avatar, FormField, Sheet, toast, ShoutCloud, CHAT_EMOJIS } from '../../components/ui';
import { Star } from '../../components/Star';
import { TheirStars } from '../../components/TheirStars';
import { onPageBack, pushPage, releasePage } from '../../lib/pageHistory';
import { Leaving, LEAVE } from '../../lib/leaving';
import { api, ApiError, APP_BASE, refusedWhileActing, uuid } from '../../lib/api';
import { copy, fill } from '../../copy';
import { useSession } from '../../lib/sessionContext';
import { AiPill, StarterPill, time } from './parts';
import { isMine, roomStars, statusFor } from './status';
import { canEdit, canHide } from './hides';
import { tapMissed } from './gone';
import { MessageAnonButton, openDirect, teenDoor, useSpeakingAs } from './anonMessage';
import { refreshDirect, useDirect } from '../entry/Shell';
import { declineLine, inviteError, waitLine } from './inviteText';
import { sendInOrder, type BoxText, type UploadError } from './uploads';
import { shrinkPhoto } from './shrink';
import { still } from '../../lib/still';
import { type Shrinker, videoShrinker } from './videoShrink';
import { publicBase } from '../../lib/native.ts';
import { canShare, shareLink } from '../../lib/share.ts';
import { darkMedia } from '../../lib/theme';
import giphyDay from '../../assets/giphy/Poweredby_640px-White_HorizText.png';
import giphyNight from '../../assets/giphy/Poweredby_640px-Black_HorizText.png';

function MenuCard({ anchor, mine, label, onClose, children, 'data-closing': closing, inert }: { anchor: HTMLElement; mine: boolean; label: string; onClose: () => void; children: React.ReactNode; 'data-closing'?: string; inert?: boolean }) {
  const layer = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLDivElement>(null);
  const pressed = useRef(false);
  const close = useRef(onClose);
  close.current = onClose;
  const place = () => {
    const el = card.current;
    if (!el || !layer.current) return;
    if (!anchor.isConnected) return close.current();
    if (layer.current.showPopover && !layer.current.matches(':popover-open')) layer.current.showPopover();
    const v = window.visualViewport!;
    el.style.maxHeight = `${v.height - 16}px`;
    const r = anchor.getBoundingClientRect();
    const w = el.offsetWidth;
    const h = el.offsetHeight;
    const min = v.offsetTop + 8;
    const max = v.offsetTop + v.height - 8 - h;
    let y = r.bottom + 4;
    if (y > max && r.top - 4 - h >= min) y = r.top - 4 - h;
    el.style.top = `${Math.max(min, Math.min(y, max))}px`;
    el.style.left = `${Math.max(8, Math.min(mine ? r.right - w : r.left, innerWidth - w - 8))}px`;
    el.style.transformOrigin = `${mine ? 'right' : 'left'} ${y < r.top ? 'bottom' : 'top'}`;
  };
  const at = useRef(place);
  at.current = place;
  useLayoutEffect(() => at.current());
  useEffect(() => {
    if (closing != null) return;
    const fine = matchMedia('(hover: hover) and (pointer: fine)').matches;
    const width = innerWidth;
    const move = () => at.current();
    const resize = () => (fine || innerWidth !== width ? close.current() : move());
    const key = (e: KeyboardEvent) => {
      const items = [...card.current!.querySelectorAll('button')];
      const leaving = e.key === 'Tab' && document.activeElement === items.at(e.shiftKey ? 0 : -1);
      if (e.key !== 'Escape' && !leaving) return;
      e.preventDefault();
      e.stopPropagation();
      close.current();
    };
    const more = anchor.closest('.pc-part, .pc-row')?.querySelector<HTMLElement>('.pc-more');
    const byKeyboard = document.activeElement?.matches(':focus-visible:not(textarea, input)');
    card.current!.querySelector('button')?.focus({ preventScroll: true });
    window.addEventListener('keydown', key, true);
    window.addEventListener('resize', resize);
    document.addEventListener('scroll', move, true);
    window.visualViewport!.addEventListener('resize', move);
    window.visualViewport!.addEventListener('scroll', move);
    return () => {
      window.removeEventListener('keydown', key, true);
      window.removeEventListener('resize', resize);
      document.removeEventListener('scroll', move, true);
      window.visualViewport!.removeEventListener('resize', move);
      window.visualViewport!.removeEventListener('scroll', move);
      if (layer.current?.contains(document.activeElement)) (document.activeElement as HTMLElement).blur();
      if (byKeyboard && (!document.activeElement || document.activeElement === document.body)) more?.focus({ preventScroll: true });
    };
  }, [anchor, closing]);
  const outside = (e: { target: EventTarget; currentTarget: EventTarget }) => e.target === e.currentTarget;
  return (
    <div
      ref={layer}
      popover="manual"
      className="pc-msg-layer"
      data-closing={closing}
      inert={inert}
      onPointerDown={() => (pressed.current = true)}
      onMouseDown={(e) => outside(e) && e.preventDefault()}
      onClickCapture={(e) => {
        if (!e.detail || pressed.current) return;
        e.preventDefault();
        e.stopPropagation();
      }}
      onClick={(e) => outside(e) && onClose()}
      onWheel={(e) => outside(e) && onClose()}
      onTouchMove={(e) => outside(e) && onClose()}
      onContextMenu={(e) => e.preventDefault()}
    >
      <div ref={card} className="pc-msg-card" role="dialog" aria-label={label}>
        {children}
      </div>
    </div>
  );
}

export function MessageMenu(props: {
  m: MessageInfo | null;
  teen: boolean;
  anchor: HTMLElement | null;
  mine: boolean;
  gone?: boolean;
  onClose: () => void;
  onReply: (m: MessageInfo) => void;
  onReact: (m: MessageInfo, emoji: string) => void;
  onMute: (userId: number, handle: string) => void;
  onReport: (m: MessageInfo) => void;
  onVote?: (userId: number, handle: string) => void;
  onDelete: (m: MessageInfo) => void;
  onHide?: (m: MessageInfo) => void;
  onEdit?: (m: MessageInfo) => void;
}) {
  const look = useSession().acting?.mode === 'view';
  const m = props.m;
  const download = useDownload(m, { teen: props.teen, mine: props.mine, hold: false });
  const photo = usePhotoSave();
  const shown = menu();
  const close = useRef(props.onClose);
  close.current = props.onClose;
  useEffect(() => {
    if (!shown) return;
    pushPage();
    const off = onPageBack(() => close.current());
    return () => {
      off();
      releasePage();
    };
  }, [!shown]);
  return <Leaving>{shown}</Leaving>;
  function menu() {
    if (!m || !props.anchor) return null;
    const card = { key: m.id, anchor: props.anchor, mine: props.mine, label: m.handle ?? copy.chat.deletedMember, onClose: props.onClose };
    const handle = m.handle ?? copy.chat.deletedMember;
    const run = (fn: () => void) => () => {
      fn();
      props.onClose();
    };
    if (m.deleted && look) return null;
    if (m.deleted) {
      return (
        <MenuCard {...card}>
          <div className="pc-menu">
            <button onClick={run(() => props.onReport(m))}><MenuIcon name="report" />{copy.chat.menu.report}</button>
          </div>
        </MenuCard>
      );
    }
    if (props.gone && look && !m.body && !download) return null;
    return (
      <MenuCard {...card}>
        {!props.gone && (!__HUB__ || (!props.mine && m.id > 0)) && <div className="pc-react-row" role="group" aria-label={copy.chat.menu.react}>
          {REACTIONS.map((e) => (
            <button key={e} className="pc-react-pick" onClick={run(() => props.onReact(m, e))} aria-label={`${copy.chat.menu.react} ${e}`}>
              {e}
            </button>
          ))}
        </div>}
        <div className="pc-menu">
          {!props.gone && <button onClick={run(() => props.onReply(m))}><MenuIcon name="reply" />{copy.chat.menu.reply}</button>}
          {m.body && (
            <button onClick={run(() => void navigator.clipboard.writeText(m.body ?? '').then(() => toast(copy.chat.copied), () => toast(copy.errors.generic)))}><MenuIcon name="copy" />{copy.chat.menu.copy}</button>
          )}
          {!__HUB__ && download && (
            <a href={download.href} download={download.name} aria-busy={download.photo && photo.busy ? true : undefined} onClick={(e) => { if (download.photo) photo.save(e, download.href, download.name); setTimeout(props.onClose); }}><DownloadIcon size={20} />{copy.chat.download}</a>
          )}
          {canEdit(m, { hub: __HUB__, mine: props.mine, can: Boolean(props.onEdit) }) && (
            <button onClick={run(() => props.onEdit?.(m))}><MenuIcon name="edit" />{copy.chat.menu.edit}</button>
          )}
          {!__HUB__ && !props.mine && m.userId && !look && (
            <>
              <button aria-label={fill(copy.chat.menu.mute, { handle })} onClick={run(() => props.onMute(m.userId!, handle))}><MenuIcon name="mute" />{copy.chat.menu.muteShort}</button>
              <button onClick={run(() => props.onReport(m))}><MenuIcon name="report" />{copy.chat.menu.report}</button>
              {props.onVote && !props.gone && <button onClick={run(() => props.onVote?.(m.userId!, handle))}><MenuIcon name="vote" />{fill(copy.chat.menu.vote, { handle })}</button>}
            </>
          )}
          {props.mine && m.id > 0 && !look && (
            <button className="pc-danger" onClick={run(() => props.onDelete(m))}><MenuIcon name="trash" />{copy.chat.menu.delete}</button>
          )}
          {canHide(m, { hub: __HUB__, mine: props.mine, can: Boolean(props.onHide) }) && (
            <button onClick={run(() => props.onHide?.(m))}><MenuIcon name="trash" />{copy.chat.menu.hide}</button>
          )}
        </div>
      </MenuCard>
    );
  }
}

export function EditsSheet({ messageId, onClose }: { messageId: number | null; onClose: () => void }) {
  const [rows, setRows] = useState<{ text: string; at: string }[] | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (messageId == null) return;
    let live = true;
    setRows(null);
    setFailed(false);
    api.get<{ edits: { text: string; at: string }[] }>(`/api/messages/${messageId}/edits`).then(
      (r) => live && setRows(r.edits),
      (e: unknown) => {
        if (!live) return;
        if (e instanceof ApiError && e.status === 404) { onClose(); toast(copy.chat.messageGone); } else setFailed(true);
      },
    );
    return () => { live = false; };
  }, [messageId]);
  const late = useGiveUp(messageId != null && !rows, messageId);
  return (
    <Sheet open={messageId != null} onClose={onClose} title={copy.chat.editsTitle}>
      {(failed || late) && <p className="msg err" role="status">{copy.errors.generic}</p>}
      {!rows && !failed && <Loading size={56} />}
      {rows && (
        <ul className="pc-vers">
          {rows.map((v, i) => (
            <li key={i} className="pc-ver">{v.text}<small>{fill(i ? copy.chat.changed : copy.chat.firstSent, { time: time(v.at) })}</small></li>
          ))}
        </ul>
      )}
    </Sheet>
  );
}

export function DeleteSheet({ target, onClose, onDeleted }: { target: MessageInfo | null; onClose: () => void; onDeleted: (id: number) => Promise<void> }) {
  const [state, setState] = useState<'idle' | 'busy' | 'failed'>('idle');
  const cancel = useRef<HTMLButtonElement>(null);
  const del = useRef<HTMLButtonElement>(null);
  const id = target?.id;
  const current = useRef(id);
  current.current = id;
  useEffect(() => {
    setState('idle');
    cancel.current?.focus();
  }, [id]);
  useEffect(() => {
    if (state === 'failed') del.current?.focus();
  }, [state]);
  if (!target) return null;
  const send = async () => {
    const sent = target.id;
    del.current?.closest<HTMLElement>('[role="dialog"]')?.focus();
    setState('busy');
    try {
      await api.del(`/api/messages/${sent}`);
    } catch {
      if (current.current === sent) setState('failed');
      return;
    }
    if (current.current === sent) await onDeleted(sent);
  };
  const busy = state === 'busy';
  return (
    <Sheet open onClose={busy ? () => undefined : onClose} closeDisabled={busy} title={copy.chat.deleteTitle}>
      <p>{copy.chat.deleteBody}</p>
      {state === 'failed' && <p className="msg err" role="status">{copy.errors.generic}</p>}
      <button ref={cancel} className="btn block" disabled={busy} onClick={onClose}>{copy.chat.deleteCancel}</button>
      <button ref={del} className="btn ghost block pc-danger" disabled={busy} aria-busy={busy} onClick={() => void send()}>{copy.chat.deleteConfirm}</button>
      <span className="visually-hidden" role="status">{busy ? copy.chat.sending : ''}</span>
    </Sheet>
  );
}

const REASONS: ReportReason[] = ['child_safety', 'threats', 'sexual', 'illegal', 'spam', 'other'];

export type ReportTarget = { messageId?: number; userId?: number; handle?: string; groupId?: number; child?: boolean; background?: boolean; editId?: number; familyInviteId?: number; parentInviteId?: number; inviteCode?: string; join?: { part: 'message' | 'question' | 'answer'; id: number } };

export function ReportSheet({ target, onClose }: { target: ReportTarget | null; onClose: () => void }) {
  const [reason, setReason] = useState<ReportReason | null>(target?.child ? 'child_safety' : null);
  const [note, setNote] = useState('');
  const [state, setState] = useState<'idle' | 'busy' | 'done' | 'failed' | 'slow'>('idle');
  useEffect(() => {
    setReason(target?.child ? 'child_safety' : null);
    setState('idle');
    setNote('');
  }, [target]);
  if (!target) return null;
  const title = target.background ? copy.background.report : target.messageId ? copy.report.title : target.userId || target.handle || target.join || target.familyInviteId || target.parentInviteId ? copy.report.titlePerson : copy.chat.reportRoom;
  const send = async () => {
    if (!reason) return;
    setState('busy');
    try {
      if (target.inviteCode) await api.post(`/api/invites/${target.inviteCode}/report`, { reason, note: note || undefined });
      else await api.post('/api/reports', { reason, groupId: target.groupId, messageId: target.messageId, userId: target.userId, handle: target.handle, join: target.join, background: target.background, editId: target.editId, familyInviteId: target.familyInviteId, parentInviteId: target.parentInviteId, note: note || undefined });
      setState('done');
    } catch (e) {
      setState(refusedWhileActing(e) ? 'idle' : e instanceof ApiError && e.status === 429 ? 'slow' : 'failed');
    }
  };
  return (
    <Sheet open onClose={onClose} title={title} keepTyped={state !== 'done' && note.trim() !== ''}>
      {state === 'done' ? (
        <>
          <p role="status">{copy.report.done}</p>
          <button className="btn block" onClick={onClose}>{copy.chat.gotIt}</button>
        </>
      ) : (
        <form className="stack" onSubmit={(e) => (e.preventDefault(), void send())}>
          <fieldset className="field">
            <legend className="visually-hidden">{title}</legend>
            {REASONS.map((r) => (
              <label key={r} className="pc-radio pc-reason">
                <input type="radio" name="reason" checked={reason === r} onChange={() => setReason(r)} />
                <span>
                  {copy.report.reasons[r]}
                  {r === 'child_safety' && <span className="note" style={{ display: 'block' }}>{copy.report.childLine}</span>}
                </span>
              </label>
            ))}
          </fieldset>
          <FormField id="report-note" label={copy.report.note}>
            <textarea id="report-note" value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} />
          </FormField>
          {(state === 'failed' || state === 'slow') && <p className="msg err" role="status">{state === 'slow' ? copy.ads.slow : copy.report.failed}</p>}
          <button className="btn block" disabled={!reason || state === 'busy'} aria-busy={state === 'busy'}>{copy.report.send}</button>
        </form>
      )}
    </Sheet>
  );
}

export function StartVoteSheet({ target, groupId, onClose, onStarted }: { target: { userId: number; handle: string } | null; groupId: number; onClose: () => void; onStarted: () => void }) {
  const [reason, setReason] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [forWhom, setForWhom] = useState(target);
  if (forWhom !== target) {
    setForWhom(target);
    setReason('');
    setError(null);
  }
  if (!target) return null;
  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/api/groups/${groupId}/votes`, { targetUserId: target.userId, reason: reason || undefined });
      onStarted();
      onClose();
    } catch (e) {
      tapMissed();
      setError(e instanceof ApiError && e.code === 'vote_already_open' ? copy.vote.alreadyOpen : copy.errors.generic);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Sheet open onClose={onClose} title={fill(copy.vote.startTitle, { handle: target.handle })} keepTyped={reason.trim() !== ''}>
      <p>{fill(copy.vote.startBody, { handle: target.handle })}</p>
      <FormField id="vote-reason" label={fill(copy.vote.reason, { handle: target.handle })} error={error}>
        <textarea id="vote-reason" maxLength={200} value={reason} onChange={(e) => setReason(e.target.value)} aria-describedby="vote-reason-err" />
      </FormField>
      <button className="btn block" onClick={onClose}>{copy.vote.cancel}</button>
      <button className="btn ghost block pc-danger" onClick={() => void start()} disabled={busy} aria-busy={busy}>{copy.vote.start}</button>
    </Sheet>
  );
}

export function MembersList(props: {
  blocked: ReadonlySet<number>;
  onToggleBlock?: (m: MemberInfo) => void;
  groupId: number;
  meId: number;
  teenGroup: boolean;
  refreshKey: number;
  live: ReadonlyMap<number, UserStatus>;
  onChanged: () => void;
  onVote: (userId: number, handle: string) => void;
  onReport: (userId: number) => void;
  onProfile?: (m: MemberInfo) => void;
}) {
  const { acting } = useSession();
  const as = useSpeakingAs();
  const [members, setMembers] = useState<MemberInfo[]>([]);
  const [q, setQ] = useState('');
  const [invited, setInvited] = useState<RoomEmailInviteView[]>([]);
  const [got, setGot] = useState({ members: false, invited: Boolean(acting) });
  const load = () => api.get<MemberInfo[]>(`/api/groups/${props.groupId}/members`).then(setMembers, () => undefined).finally(() => setGot((g) => ({ ...g, members: true })));
  const loadInvited = () => (acting ? undefined : api.get<RoomEmailInviteView[]>(`/api/groups/${props.groupId}/email-invites`).then(setInvited, () => undefined).finally(() => setGot((g) => ({ ...g, invited: true }))));
  useEffect(() => {
    void load();
    void loadInvited();
  }, [props.groupId, props.refreshKey]);
  useEffect(() => {
    const again = (e: Event) => (e as CustomEvent).detail === props.groupId && void loadInvited();
    window.addEventListener(ROOM_INVITES, again);
    return () => window.removeEventListener(ROOM_INVITES, again);
  }, [props.groupId]);
  const cancelInvite = async (id: number) => {
    const gone = await api.del(`/api/groups/${props.groupId}/email-invites/${id}`).then(() => true, () => false);
    if (gone) setInvited((rows) => rows.filter((r) => r.id !== id));
    window.dispatchEvent(new CustomEvent(ROOM_INVITES, { detail: props.groupId }));
  };
  const toggleMute = async (m: MemberInfo) => {
    if (m.muted) await api.del(`/api/mutes/${m.id}`);
    else await api.post(`/api/mutes/${m.id}`, { as });
    props.onChanged();
  };
  const toggleAccept = async (m: MemberInfo) => {
    if (m.accepted) await api.del(`/api/accepts/${m.id}`);
    else await api.post(`/api/accepts/${m.id}`);
    props.onChanged();
  };
  const { me } = useSession();
  const own = (id: number) => id === props.meId || isMine(me, id);
  const gated = (m: MemberInfo) => ({ ...m, stars: roomStars(props.live, own(m.id), m) });
  const shown = members.map(gated).filter((m) => m.handle.toLowerCase().includes(q.toLowerCase()));
  const dms = useDirect();
  const sentMe = new Set(dms.filter((d) => d.unread && d.other.id != null).map((d) => d.other.id));
  const hover = useMemberHover(props.groupId);
  const carded = members.find((x) => x.id === hover.shown?.m.id) ?? hover.shown?.m;
  const actions = (m: MemberInfo) => (
    <MemberActions m={m} meId={props.meId} blocked={props.blocked.has(m.id)} teenGroup={props.teenGroup} onProfile={props.onProfile} onMute={toggleMute} onAccept={toggleAccept} onReport={props.onReport} onVote={props.onVote} onBlock={props.onToggleBlock && (() => props.onToggleBlock!(m))} />
  );
  return (
    <div className="stack">
      <label htmlFor="member-search" className="visually-hidden">Search members</label>
      <input id="member-search" className="pc-member-search" type="search" enterKeyHint="search" autoCapitalize="none" autoCorrect="off" spellCheck={false} placeholder="Search members" value={q} onChange={(e) => setQ(e.target.value)} />
      {members.length > 0 && !shown.length && <p className="note" role="status">{copy.chat.noMember}</p>}
      <ul className="pc-members">
        {shown.map((m) => (
          <li key={m.id}>
            <button
              className={`pc-member${sentMe.has(m.id) ? ' pc-dm-new' : ''}`}
              {...(!own(m.id) ? { 'aria-haspopup': 'dialog' as const, 'aria-expanded': hover.shown?.pinned === true && hover.shown.m.id === m.id } : props.onProfile ? { 'aria-haspopup': 'dialog' as const } : {})}
              onClick={(e) => (!own(m.id) ? hover.pin(m, e.currentTarget) : (hover.close(), props.onProfile?.(m)))}
              {...hover.trigger(() => (own(m.id) ? null : m))}
            >
              <Avatar emoji={m.avatar} imageUrl={m.avatarUrl} size={32} status={statusFor(props.live, props.meId, m.id, m.ai, m.status)} />
              <span className="pc-member-name">{m.handle}{m.ai && ' '}<AiPill ai={m.ai} /></span>
              {Boolean(m.stars) && <span className="pc-stars-ro"><span aria-hidden="true">{m.stars} <Star /></span><span className="visually-hidden">{m.stars === 1 ? copy.stars.one : fill(copy.stars.count, { n: String(m.stars) })}</span></span>}
              {sentMe.has(m.id) && <span className="visually-hidden">{copy.chat.newMessages}</span>}
            </button>
          </li>
        ))}
      </ul>
      {!(got.members && got.invited) && <Loading key={props.groupId} size={56} again={() => (void load(), void loadInvited())} />}
      {invited.length > 0 && (
        <section aria-label={copy.chat.invitedGroup}>
          <h3>{copy.chat.invitedGroup}</h3>
          <ul className="pc-members pc-invited">
            {invited.map((v) => (
              <li key={v.id}>
                {v.email ? <bdi>{v.email}</bdi> : <span className="note">{copy.direct.emailRemoved}</span>}
                <p className="note">{v.state === 'declined' ? [v.email ? fill(copy.direct.inviteRejected, { name: v.email }) : copy.direct.inviteRejectedNoName, declineLine(v.reason, v.note)].filter(Boolean).join(' ') : copy.direct.waitingEmailShort}</p>
                <button type="button" className="btn ghost small" onClick={() => void cancelInvite(v.id)}>{v.state === 'declined' ? copy.chat.removeInvite : copy.chat.cancelInvite}</button>
              </li>
            ))}
          </ul>
        </section>
      )}
      { }
      <MemberHoverCard groupId={props.groupId} hover={hover} side="left" live={props.live} meId={props.meId} member={carded && gated(carded)}>
        {(m) => actions(m)}
      </MemberHoverCard>
    </div>
  );
}

function personActions(p: {
  who: { id: number; handle: string; ai?: unknown };
  status: UserStatus | null | undefined;
  big?: boolean;
  gone?: boolean;
  blocked: boolean;
  muted: boolean;
  look: boolean;
  teenGroup?: boolean;
  accepted?: boolean;
  navigate: NavigateFunction;
  as: ReturnType<typeof useSpeakingAs>;
  before?: () => void;
  onProfile?: () => void;
  onMute: () => void;
  onReport: () => void;
  onBlock?: () => void;
  onVote?: () => void;
  onAccept?: () => void;
}) {
  const { id, handle: name, ai } = p.who;
  const cls = p.big ? 'btn ghost' : 'btn ghost small';
  const only = !p.gone && p.status === null && !ai && !p.blocked;
  const report = !p.look && <button className={cls} style={only && p.big ? { gridColumn: '1 / -1' } : undefined} onClick={p.onReport}>{copy.chat.menu.report}</button>;
  const profile = p.onProfile && <button className={cls} onClick={p.onProfile}>{copy.profile.viewProfile}</button>;
  if (only) return <>{profile}{report}</>;
  const refuse = () => toast(fill(copy.direct.blockedMessage, { name }));
  const message = async () => {
    if (p.blocked) return refuse();
    p.before?.();
    await openDirect(p.navigate, id, p.as);
  };
  return (
    <>
      {!p.gone && (ai ? p.big && <span /> : <button className={cls} aria-disabled={p.blocked || undefined} style={p.blocked ? { opacity: 0.6 } : undefined} onClick={() => void message()}>{copy.direct.message}</button>)}
      {!p.gone && !ai && <MessageAnonButton userId={id} navigate={p.navigate} className={cls} before={p.before} blocked={p.blocked ? refuse : undefined} />}
      {profile}
      {!p.look && <button className={cls} disabled={p.blocked} aria-label={p.blocked || p.muted ? undefined : `${copy.chat.cardMute} ${name}`} onClick={p.onMute}>{p.blocked ? copy.direct.muted : p.muted ? copy.chat.unmute : copy.chat.cardMute}</button>}
      {report}
      {!p.look && p.onBlock && <button className={cls} onClick={p.onBlock}>{p.blocked ? copy.direct.unblock : copy.direct.block}</button>}
      {!p.look && !p.gone && p.onVote && <button className={cls} aria-label={`${copy.chat.cardVote} ${name}`} onClick={p.onVote}>{copy.chat.cardVote}</button>}
      {!p.look && !p.gone && p.teenGroup && p.onAccept && p.accepted !== undefined && (
        <button className={cls} onClick={p.onAccept}>{p.accepted ? `Remove ${name} from accepted` : fill(copy.teen.accept, { handle: name })}</button>
      )}
    </>
  );
}

export function MemberActions({ m, meId, blocked, teenGroup, onProfile, onMute, onAccept, onReport, onVote, onBlock }: {
  m: MemberInfo;
  meId: number;
  blocked: boolean;
  teenGroup: boolean;
  onProfile?: (m: MemberInfo) => void;
  onMute: (m: MemberInfo) => void | Promise<void>;
  onAccept: (m: MemberInfo) => void | Promise<void>;
  onReport: (userId: number) => void;
  onVote: (userId: number, handle: string) => void;
  onBlock?: () => void;
}) {
  const look = useSession().acting?.mode === 'view';
  const navigate = useNavigate();
  const { me } = useSession();
  const as = useSpeakingAs();
  if (m.id === meId || isMine(me, m.id)) return null;
  const mute = async () => {
    try {
      await onMute(m);
    } catch {
      toast(copy.errors.generic);
    }
  };
  return personActions({
    who: m, status: __HUB__ ? undefined : m.status, blocked, muted: m.muted, look, teenGroup, accepted: m.accepted, navigate, as,
    onProfile: onProfile && (() => onProfile(m)),
    onMute: () => void mute(),
    onReport: () => onReport(m.id),
    onBlock,
    onVote: () => onVote(m.id, m.handle),
    onAccept: () => void onAccept(m),
  });
}

let closeOpenCard: (() => void) | null = null;
let cardPinned = false;

export function useMemberHover(resetKey: unknown) {
  const { me } = useSession();
  const [shown, setShown] = useState<{ m: MemberInfo; rect: DOMRect; pinned?: boolean; held?: boolean; off?: boolean; from?: HTMLElement } | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const from = useRef<HTMLElement | null>(null);
  const close = () => {
    clearTimeout(timer.current);
    const el = from.current;
    from.current = null;
    if (el) {
      cardPinned = false;
      if (el.isConnected && document.activeElement?.closest('.pc-hover-card')) el.focus();
    }
    setShown(null);
  };
  const pin = (m: MemberInfo, el: HTMLElement, held?: boolean) => {
    clearTimeout(timer.current);
    closeOpenCard?.();
    closeOpenCard = close;
    from.current = el;
    cardPinned = true;
    setShown({ m, rect: el.getBoundingClientRect(), pinned: true, held });
  };
  const later = (run: () => void, ms: number) => {
    clearTimeout(timer.current);
    timer.current = setTimeout(run, ms);
  };
  useEffect(() => close, [resetKey]);
  const leave = (e: React.PointerEvent) => e.pointerType === 'mouse' && !from.current && later(close, 200);
  return {
    shown,
    close,
    pin,
    leave,
    stay: (e: React.PointerEvent) => e.pointerType === 'mouse' && clearTimeout(timer.current),
    trigger: (get: () => MemberInfo | null | undefined, off?: boolean) => ({
      onPointerEnter: (e: React.PointerEvent<HTMLElement>) => {
        if (e.pointerType !== 'mouse' || !matchMedia('(hover: hover) and (pointer: fine)').matches) return;
        const el = e.currentTarget;
        later(() => {
          const m = get();
          if (cardPinned || !m || isMine(me, m.id) || !el.isConnected) return;
          if (closeOpenCard !== close) closeOpenCard?.();
          closeOpenCard = close;
          setShown({ m, rect: el.getBoundingClientRect(), off, from: off ? el : undefined });
        }, off && shown?.off ? 0 : 300);
      },
      onPointerLeave: leave,
    }),
  };
}

export function MemberHoverCard({ hover, side, member, groupId, live, meId, children }: {
  groupId: number;
  hover: ReturnType<typeof useMemberHover>;
  side: 'left' | 'right';
  member: MemberInfo | undefined;
  live: ReadonlyMap<number, UserStatus>;
  meId: number | undefined;
  children: (m: MemberInfo) => React.ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const rect = hover.shown?.rect;
  const pinned = Boolean(hover.shown?.pinned);
  const held = Boolean(hover.shown?.held);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || !rect) return;
    if (el.showPopover && !el.matches(':popover-open')) el.showPopover();
    el.style.bottom = el.style.maxHeight = '';
    if (held) return void (el.style.left = el.style.top = el.style.transformOrigin = '');
    if (hover.shown?.off) return placeOffRow(el, rect);
    const w = el.offsetWidth;
    const h = el.offsetHeight;
    const x = side === 'left' ? rect.left - 8 - w : rect.right + 8;
    el.style.left = `${Math.max(8, Math.min(x, innerWidth - w - 8))}px`;
    el.style.top = `${Math.max(8, Math.min(rect.top, innerHeight - h - 8))}px`;
    el.style.transformOrigin = `${side === 'left' ? 'right' : 'left'} ${Math.max(0, rect.top + rect.height / 2 - parseFloat(el.style.top))}px`;
    if (pinned) (el.querySelector<HTMLElement>('button:not(.pc-stars-btn)') ?? el.querySelector<HTMLElement>('button'))?.focus();
  }, [rect, side]);
  useEffect(() => {
    if (!rect) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      e.stopPropagation();
      hover.close();
    };
    const onScroll = (e: Event) => !pinned && !ref.current?.contains(e.target as Node) && hover.close();
    const onOutside = (e: MouseEvent) => {
      const t = e.target as Element;
      const r = held && t === ref.current ? ref.current.getBoundingClientRect() : null;
      const dim = r && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom);
      if (!pinned || (!dim && ref.current?.contains(t))) return;
      hover.close();
      if (held || (ref.current?.closest('.pc-sheet-backdrop') && !t.closest('.pc-member'))) {
        e.stopPropagation();
        e.preventDefault();
      }
    };
    window.addEventListener('keydown', onKey, true);
    window.addEventListener('click', onOutside, true);
    document.addEventListener('scroll', onScroll, true);
    return () => {
      window.removeEventListener('keydown', onKey, true);
      window.removeEventListener('click', onOutside, true);
      document.removeEventListener('scroll', onScroll, true);
    };
  }, [rect]);
  useEffect(() => {
    if (hover.shown?.from?.isConnected === false && !ref.current?.matches(':hover')) hover.close();
  });
  return (
    <Leaving>{member && rect ? <div
      ref={ref}
      popover="manual"
      className={held ? 'pc-hover-card is-held-open' : 'pc-hover-card'}
      role={pinned ? 'dialog' : undefined}
      aria-label={pinned ? member.handle : undefined}
      onPointerEnter={hover.stay}
      onPointerLeave={hover.leave}
      onClick={(e) => (e.target as Element).closest('button') && hover.close()}
    >
      <ShoutCloud text={member.shoutOut} />
      <Avatar emoji={member.avatar} imageUrl={member.avatarUrl} size={128} status={statusFor(live, meId, member.id, member.ai, member.status)} />
      <p className="pc-hover-name">{member.handle}</p>
      <TheirStars userId={member.id} groupId={groupId} name={member.handle} stars={member.stars} />
      <AiPill ai={member.ai} />
      <StarterPill seeded={member.seeded} />
      {children(member)}
    </div> : null}</Leaving>
  );
}

export interface ProfileWho { id: number; handle: string; avatar: string | null; avatarUrl: string | null; status?: UserStatus | null; ai?: { owner: string | null } | null; seeded?: boolean; shoutOut?: string | null; stars?: number }

export function BlockSheet({ name, onClose, onConfirm }: { name: string | null; onClose: () => void; onConfirm: () => Promise<unknown> }) {
  return <RemoveSheet danger open={name != null} onCancel={onClose} title={fill(copy.direct.blockTitle, { name: name ?? '' })} text={copy.direct.blockBody} label={fill(copy.direct.blockConfirm, { name: name ?? '' })} onConfirm={() => onConfirm().then(onClose)} />;
}

export function MemberPop({ who, gone, groupId, meId, status, muted, blocked, teenGroup, accepted, onClose, onReport, onMute, onBlock, onVote, onAccept }: {
  who: ProfileWho | null;
  gone?: boolean;
  groupId: number;
  meId: number;
  status: UserStatus | null;
  muted: boolean;
  blocked: boolean;
  onClose: () => void;
  onReport: (userId: number) => void;
  onMute: (who: ProfileWho) => void | Promise<void>;
  onBlock: (who: ProfileWho, on: boolean) => unknown;
  teenGroup?: boolean;
  accepted?: boolean;
  onVote?: (userId: number, handle: string) => void;
  onAccept?: () => void;
}) {
  const look = useSession().acting?.mode === 'view';
  const nameId = useId();
  const { me } = useSession();
  const as = useSpeakingAs();
  const navigate = useNavigate();
  const reportOnly = Boolean(who) && !gone && who!.status === null && !who!.ai && !blocked;
  const [viewing, setViewing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [broken, setBroken] = useState<string | null>(null);
  const url = who?.avatarUrl ?? null;
  useEffect(() => {
    setViewing(false);
    setConfirming(false);
  }, [who?.id]);
  useEffect(() => {
    if (!url) return;
    const probe = new Image();
    probe.onerror = () => setBroken(url);
    probe.src = url;
    return () => {
      probe.onerror = null;
    };
  }, [url]);
  if (!who) return null;
  const name = who.handle;
  const avatar = <Avatar emoji={who.avatar} imageUrl={who.avatarUrl} size={128} status={status} />;
  const own = who.id === meId || isMine(me, who.id);
  return (
    <>
      <Sheet open onClose={viewing || confirming ? () => undefined : onClose} title={name} labelledBy={nameId}>
        <div className="stack center" style={{ justifyItems: 'center' }}>
          <ShoutCloud text={who.shoutOut} />
          {url && broken !== url ? (
            <button type="button" className="pc-pop-photo" aria-label={fill(copy.direct.viewPicture, { name })} onClick={() => setViewing(true)}>{avatar}</button>
          ) : (
            avatar
          )}
          <h2 id={nameId}>{name}</h2>
          <TheirStars userId={who.id} groupId={groupId} name={name} stars={blocked || reportOnly ? undefined : who.stars} onOpen={onClose} />
          <AiPill ai={who.ai} />
          <StarterPill seeded={who.seeded} />
          {!own && !(gone && look) && (
            <div className="pc-pop-grid">
              {personActions({
                who, status: who.status, big: true, gone, blocked, muted, look, teenGroup, accepted, navigate, as, before: onClose,
                onMute: () => void onMute(who),
                onReport: () => onReport(who.id),
                onBlock: () => (blocked ? void onBlock(who, false) : setConfirming(true)),
                onVote: onVote && (() => onVote(who.id, name)),
                onAccept,
              })}
            </div>
          )}
        </div>
      </Sheet>
      <BlockSheet name={confirming ? name : null} onClose={() => setConfirming(false)} onConfirm={async () => void (await onBlock(who, true))} />
      <ImageViewer src={viewing && url ? url.replace(/\?|$/, '/full$&') : null} fallback={url ?? undefined} alt={fill(copy.direct.viewPicture, { name })} onClose={() => setViewing(false)} />
    </>
  );
}

interface Gif { id: string; url: string; preview: string; still?: string; alt: string; source: 'giphy' | 'tenor'; width?: number; height?: number   }

function videoMeta(f: File): Promise<{ seconds: number; side: number }> {
  return new Promise((resolve) => {
    const video = document.createElement('video');
    const url = URL.createObjectURL(f);
    const done = (seconds: number, side: number) => {
      URL.revokeObjectURL(url);
      resolve({ seconds, side });
    };
    video.preload = 'metadata';
    video.onloadedmetadata = () => done(video.duration, Math.min(video.videoWidth, video.videoHeight));
    video.onerror = () => done(0, 0);
    setTimeout(() => done(0, 0), 5000);
    video.src = url;
  });
}

export interface Pickers { attach: () => void; photos: () => void; send: (files: File[], text?: BoxText) => void }
export const FilePickers = forwardRef<Pickers, { onHold: (files: File[]) => void; onPhoto: (key: string, f: Blob, full?: Blob) => void; onVideo: (key: string, f: File, shrinker?: Shrinker) => Promise<UploadError | null>; onFile: (key: string, f: File, settled: () => void) => UploadError | null }>(function FilePickers({ onHold, onPhoto, onVideo, onFile }, ref) {
  const inputRef = useRef<HTMLInputElement>(null);
  const photoRef = useRef<HTMLInputElement>(null);
  useImperativeHandle(ref, () => ({ attach: () => inputRef.current?.click(), photos: () => photoRef.current?.click(), send: (files, text) => void sendInOrder(files, pick, uuid, text) }));
  const say = (e: UploadError) => toast(e === 'too_big' ? copy.chat.tooBig : e === 'type' ? copy.chat.fileType : e === 'limit' ? copy.chat.uploadLimit : e === 'full' ? copy.chat.photoFull : copy.errors.generic);
  const pickVideo = async (f: File, key: string) => {
    const { seconds, side } = await videoMeta(f);
    const refused = seconds > 30 * 60 ? 'too_big' : await onVideo(key, f, side && side <= 720 ? undefined : videoShrinker());
    if (refused) say(refused);
  };
  const send = (key: string, f: Blob, full?: Blob) => (Math.max(f.size, full?.size ?? 0) > 5 * 1024 * 1024 ? toast(copy.chat.photoTooBig) : onPhoto(key, f, full));
  const pickPhoto = async (f: File, key: string) => {
    const copies = await shrinkPhoto(f).catch(() => null);
    if (!copies) return toast(copy.chat.fileType);
    send(key, copies.thumb, copies.full ?? undefined);
  };
  const pick = async (f: File, key: string): Promise<void> => {
    if (['video/mp4', 'video/quicktime'].includes(f.type) || (!f.type && /\.(mp4|mov)$/i.test(f.name))) return pickVideo(f, key);
    if (f.type === 'image/gif') return void send(key, f);
    if (['image/jpeg', 'image/png', 'image/webp'].includes(f.type)) return void (await pickPhoto(f, key));
    const refused = await new Promise<UploadError | null>((resolve) => {
      const r = onFile(key, f, () => resolve(null));
      if (r) resolve(r);
    });
    if (refused) toast(`${f.name}: ${refused === 'blocked' ? copy.chat.fileBlocked : refused === 'too_big' ? copy.chat.fileTooBig : copy.errors.generic}`);
  };
  const pickAll = async (list: FileList | File[] | null) => {
    const files = [...(list ?? [])];
    if (inputRef.current) inputRef.current.value = '';
    if (photoRef.current) photoRef.current.value = '';
    onHold(files);
  };
  return (
    <>
      <input ref={inputRef} type="file" multiple hidden onChange={(e) => void pickAll(e.target.files)} />
      { }
      <input ref={photoRef} type="file" accept="image/*,video/*" multiple hidden onChange={(e) => void pickAll(e.target.files)} />
    </>
  );
});

export function GifSheet({ open, chatId, onClose, onGif }: { open: boolean; chatId?: number; onClose: () => void; onGif: (g: Gif) => void }) {
  const [q, setQ] = useState('');
  const [found, setFound] = useState<{ trend: boolean; list: Gif[] } | null>(null);
  const [sources, setSources] = useState<{ giphy: boolean; tenor: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const typed = q.trim();
  useEffect(() => {
    if (!open) {
      setFound(null);
      setError(null);
      return;
    }
    let cancelled = false;
    const t = setTimeout(async () => {
      try {
        const r = await api.get<{ results: Gif[]; sources: { giphy: boolean; tenor: boolean } }>(`/api/gifs?${[typed ? `q=${encodeURIComponent(typed)}` : '', chatId != null ? `chat=${chatId}` : ''].filter(Boolean).join('&')}`);
        if (cancelled) return;
        setFound({ trend: !typed, list: r.results });
        setSources(r.sources);
        setError(null);
      } catch {
        if (!cancelled) setError(copy.chat.gifsFailed);
      }
    }, typed ? 350 : 0);
    return () => {
      cancelled = true;
      clearTimeout(t);
    };
  }, [typed, open, chatId]);
  const results = found && found.trend === !typed ? found.list : null;
  const late = useGiveUp(open && !results, typed);
  return (
    <Sheet open={open} onClose={onClose} title={copy.chat.searchGifs}>
      <label htmlFor="gif-q" className="visually-hidden">{copy.chat.searchGifs}</label>
      <input id="gif-q" className="pc-member-search" type="search" enterKeyHint="search" autoCapitalize="none" autoCorrect="off" spellCheck={false} placeholder={copy.chat.searchGifs} value={q} onChange={(e) => setQ(e.target.value)} />
      { }
      {sources?.giphy && (
        <p className="note pc-giphy">
          <picture>
            <source srcSet={giphyNight} media={darkMedia()} />
            <img src={giphyDay} alt={copy.chat.poweredGiphy} height={16} />
          </picture>
        </p>
      )}
      {(error || late) && <p className="msg err" role="status">{error ?? copy.chat.gifsFailed}</p>}
      {sources && !sources.giphy && <p className="muted">{copy.chat.gifsNotSetUp}</p>}
      {results && results.length === 0 && !error && sources?.giphy && <p className="muted">{copy.chat.noGifs}</p>}
      {!typed && results && results.length > 0 && <p className="note">{copy.chat.gifsTrending}</p>}
      {!results && !error && <Loading size={56} />}
      <div className="pc-gif-grid">
        {results?.map((g) => (
          <button key={g.id} className="pc-gif" onClick={() => (onGif(g), onClose())} aria-label={g.alt}>
            <Pic size={56} src={still() && g.still ? g.still : g.preview} alt="" loading="lazy" />
          </button>
        ))}
      </div>
    </Sheet>
  );
}

export function EmojiPanel({ onClose, onPick, byKey, 'data-closing': closing, inert }: { onClose: () => void; onPick: (e: string) => void; byKey: boolean; 'data-closing'?: string; inert?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (closing != null) return;
    if (byKey) ref.current?.querySelector('button')?.focus();
    const out = (e: Event) => !ref.current?.contains(e.target as Node) && onClose();
    const esc = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      onClose();
      ref.current?.closest('.pc-composer')?.querySelector<HTMLElement>('.pc-attach')?.focus();
    };
    document.addEventListener('pointerdown', out);
    document.addEventListener('keydown', esc);
    return () => {
      document.removeEventListener('pointerdown', out);
      document.removeEventListener('keydown', esc);
    };
  }, [byKey, onClose, closing]);
  return (
    <div ref={ref} data-closing={closing} inert={inert} className="pc-emoji-panel" role="group" aria-label={copy.chat.menuEmoji} onPointerDown={(e) => e.preventDefault()}>
      <div className="pc-emoji-grid">
        {CHAT_EMOJIS.map((e) => (
          <button key={e} type="button" className="pc-emoji" aria-label={e} onClick={() => onPick(e)}>{e}</button>
        ))}
      </div>
    </div>
  );
}

export function leaveViewer(from: Element | null | undefined, done: () => void) {
  const el = from?.closest?.('dialog');
  if (!el?.animate) return done();
  if (el.inert) return el.dataset.left != null ? done() : undefined;
  el.inert = true;
  const timing: KeyframeAnimationOptions = { duration: LEAVE, easing: 'ease-out', fill: 'forwards' };
  if (!still()) for (const n of el.querySelectorAll('img, video')) n.animate({ scale: '.92' }, timing);
  el.animate({ opacity: 0 }, timing).onfinish = () => ((el.dataset.left = ''), done());
}

export function ViewerShell({ className, label, onClose, onKeyDown, children }: {
  className: string;
  label: string;
  onClose: () => void;
  onKeyDown?: (e: ReactKeyEvent) => void;
  children: React.ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const el = ref.current!;
    const opener = document.activeElement as HTMLElement | null;
    el.showModal();
    pushPage();
    const off = onPageBack(() => leaveViewer(ref.current, () => close.current()));
    return () => {
      off();
      el.close();
      opener?.focus({ preventScroll: true });
      releasePage();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={className}
      aria-label={label}
      onKeyDown={onKeyDown}
      onCancel={(e) => (e.preventDefault(), leaveViewer(e.currentTarget, onClose))}
      onClose={(e) => void (e.currentTarget.open || onClose())}
    >
      {children}
    </dialog>
  );
}

export function ImageViewer({ src, fallback, alt, onClose }: { src: string | null; fallback?: string; alt: string; onClose: () => void }) {
  if (!src) return null;
  return (
    <ViewerShell className="pc-viewer" label={alt} onClose={onClose}>
      <button type="button" className="btn ghost pc-viewer-close" onClick={(e) => leaveViewer(e.currentTarget, onClose)}>{copy.chat.close}</button>
      <Pic src={src} alt={alt} onError={(e) => fallback && e.currentTarget.getAttribute('src') !== fallback && (e.currentTarget.src = fallback)} />
    </ViewerShell>
  );
}

export function InviteSheet({ open, groupId, confidential, onClose }: { open: boolean; groupId: number; confidential?: boolean; onClose: () => void }) {
  return (
    <Sheet open={open} onClose={onClose} title={copy.chat.inviteTitle}>
      <InviteBody groupId={groupId} confidential={confidential} onClose={onClose} />
    </Sheet>
  );
}

type Invitable = { id: number; handle: string; avatar: string; avatarUrl: string | null };

export function InviteLinkRow({ groupId }: { groupId: number }) {
  const [link, setLink] = useState<string | null>(null);
  const [linkErr, setLinkErr] = useState<'refused' | 'failed' | null>(null);

  useEffect(() => {
    api.post<{ path: string }>(`/api/groups/${groupId}/invites`, {})
      .then(({ path }) => setLink(`${publicBase()}${APP_BASE}${path}`))
      .catch((e) => setLinkErr(refusedWhileActing(e) ? 'refused' : 'failed'));
  }, [groupId]);

  if (linkErr === 'refused') return null;
  if (linkErr) return <p className="msg err" role="status">{copy.errors.generic}</p>;
  return <LinkRow link={link} />;
}

function LinkRow({ link, label }: { link: string | null; label?: string }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const id = useId();

  useEffect(() => {
    if (link && document.activeElement === inputRef.current) {
      inputRef.current?.select();
    }
  }, [link]);

  const handleCopy = async () => {
    if (!link) return;
    try {
      await navigator.clipboard.writeText(link);
      toast(copy.chat.inviteLink);
    } catch {
      inputRef.current?.focus();
      inputRef.current?.select();
    }
  };

  return (
    <div>
      <label className={label ? 'pc-invite-label' : 'visually-hidden'} htmlFor={`${id}-link`}>{label ?? copy.chat.inviteLinkLabel}</label>
      <div className="pc-invite-link">
      <input
        id={`${id}-link`}
        ref={inputRef}
        readOnly
        value={link || ''}
        onFocus={e => e.target.select()}
      />
      <button type="button" className="btn" disabled={!link} onClick={handleCopy}>
        {copy.chat.copyLink}
      </button>
      {canShare() && (
        <button type="button" className="btn ghost" disabled={!link} onClick={() => link && void shareLink(link).then((ok) => ok || toast(copy.errors.generic))}>
          {copy.chat.share}
        </button>
      )}
      </div>
    </div>
  );
}

export function InviteFriends({ onClose }: { onClose: () => void }) {
  const { me } = useSession();
  return (
    <Sheet open onClose={onClose} title={copy.chat.inviteTitle}>
      { }
      <LinkRow link={me?.inviteUrl ?? 'https://example.com'} label={copy.chat.shareYourLink} />
      {me && !me.isGuest && (
        <>
          <p className="pc-or">{copy.chat.or}</p>
          <InviteByEmail onClose={onClose} />
        </>
      )}
    </Sheet>
  );
}

const ROOM_INVITES = 'pc-room-invites';

function InviteByEmail({ onClose, groupId }: { onClose: () => void; groupId?: number }) {
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<InviteLookup | null>(null);
  const id = useId();
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  const fail = (e: unknown) => toast(inviteError(e instanceof ApiError ? e.status : undefined));
  const invite = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setResult(null);
    try {
      const r = await api.post<InviteLookup>(groupId == null ? '/api/invite' : `/api/groups/${groupId}/email-invites`, { email: email.trim() });
      if (groupId == null && ('sent' in r || 'pending' in r) && r.chatId != null) {
        refreshDirect();
        toast('sent' in r ? copy.chat.inviteSent : copy.chat.invitePending, undefined, true);
        if (!mounted.current) return;
        onClose();
        navigate(`/dm/${r.chatId}`, { state: { focusHead: true } });
        return;
      }
      setResult(r);
      if (groupId != null) window.dispatchEvent(new CustomEvent(ROOM_INVITES, { detail: groupId }));
      else if ('sent' in r) refreshDirect();
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  };
  const ask = async (found: InviteFound) => {
    if (teenDoor.send) return (onClose(), teenDoor.send({ userId: found.found.id, ticket: found.ticket, then: refreshDirect }, 'real'));
    setBusy(true);
    try {
      const chat = await api.post<{ id: number }>('/api/invite/request', { ticket: found.ticket });
      refreshDirect();
      onClose();
      navigate(`/dm/${chat.id}`);
    } catch (err) {
      fail(err);
      setBusy(false);
    }
  };

  const line = !result ? '' : 'sent' in result ? copy.chat.inviteSent : 'pending' in result ? copy.chat.invitePending : 'wait' in result ? waitLine(result.wait.handle, result.wait.days) : result.contact ? copy.chat.alreadyContacts : copy.chat.inviteFound;
  return (
    <>
      <form onSubmit={(e) => void invite(e)}>
        <label className="pc-invite-label" htmlFor={`${id}-email`}>{copy.chat.inviteByEmail}</label>
        <div className="pc-invite-link pc-invite-email">
          <input id={`${id}-email`} type="email" required maxLength={254} placeholder={copy.chat.emailExample} value={email} onChange={(e) => (setEmail(e.target.value), setResult(null))} />
          <button type="submit" className="btn block" disabled={busy}>{copy.chat.sendInvite}</button>
        </div>
      </form>
      { }
      <div className="stack" role="status">
        {result && 'found' in result && (
          <div className="row">
            <Avatar emoji={result.found.avatar} imageUrl={result.found.avatarUrl} size={40} />
            <strong><bdi>{result.found.handle}</bdi></strong>
          </div>
        )}
        {line && <p>{line}</p>}
      </div>
      {result && 'found' in result && <button type="button" className="btn block" disabled={busy} onClick={() => void ask(result)}>{result.contact ? copy.chat.sendMessage : copy.chat.sendChatRequest}</button>}
    </>
  );
}

function InviteBody({ groupId, confidential, onClose }: { groupId: number; confidential?: boolean; onClose: () => void }) {
  const { me } = useSession();
  const [people, setPeople] = useState<Invitable[] | null>(null);
  const [peopleErr, setPeopleErr] = useState(false);
  const late = useGiveUp(!people);
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [open, setOpen] = useState(false);
  const [sending, setSending] = useState(false);
  const [sendErr, setSendErr] = useState(false);

  const btnRef = useRef<HTMLButtonElement>(null);
  const mounted = useRef(true);
  const id = useId();

  useEffect(() => {
    mounted.current = true;
    api.get<Invitable[]>(`/api/groups/${groupId}/invitable`)
      .then(setPeople)
      .catch(() => setPeopleErr(true));

    return () => { mounted.current = false; };
  }, [groupId]);

  const handleKeyDown = (e: ReactKeyEvent) => {
    if (open && e.key === 'Escape') {
      e.stopPropagation();
      setOpen(false);
      btnRef.current?.focus();
    }
  };

  const handleSend = async () => {
    setSending(true);
    setSendErr(false);
    const list = Array.from(ticked);
    const res = await Promise.allSettled(list.map(handle => api.post(`/api/groups/${groupId}/invites`, { handle })));
    if (!mounted.current) return;

    const failed = list.filter((_, i) => res[i]!.status === 'rejected');
    if (!failed.length) {
      toast(copy.chat.invitesSent);
      onClose();
    } else {
      setTicked(new Set(failed));
      setSendErr(!res.every((r) => r.status === 'fulfilled' || refusedWhileActing(r.reason)));
      setSending(false);
    }
  };

  return (
    <div className="stack">
      <InviteLinkRow groupId={groupId} />
      {me && !me.isGuest && !confidential && (
        <>
          <p className="pc-or">{copy.chat.or}</p>
          <InviteByEmail onClose={onClose} groupId={groupId} />
          <p className="pc-or">{copy.chat.or}</p>
        </>
      )}

      {(peopleErr || late) && <p className="msg err" role="status">{copy.errors.generic}</p>}

      {!people && !peopleErr && <Loading size={56} />}
      {people && people.length === 0 && <p className="note">{copy.chat.noContacts}</p>}

      {people && people.length > 0 && (
        <>
          <div className="stack" onKeyDown={handleKeyDown}>
            <button
              ref={btnRef}
              type="button"
              className="btn ghost block"
              aria-expanded={open}
              aria-controls={open ? `${id}-list` : undefined}
              onClick={() => setOpen(v => !v)}
            >
              {ticked.size ? fill(copy.chat.picked, { n: ticked.size }) : copy.chat.pickContacts}
              <span aria-hidden="true">▾</span>
            </button>
            {open && (
              <ul className="pc-pick-list" id={`${id}-list`}>
                {people.map(p => (
                  <li key={p.id}>
                    <label>
                      <input
                        type="checkbox"
                        checked={ticked.has(p.handle)}
                        onChange={() => {
                          const next = new Set(ticked);
                          if (!next.delete(p.handle)) next.add(p.handle);
                          setTicked(next);
                        }}
                      />
                      <Avatar emoji={p.avatar} imageUrl={p.avatarUrl} size={32} card={p.handle} />
                      {p.handle}
                    </label>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <button
            type="button"
            className="btn block"
            disabled={!ticked.size || sending}
            aria-busy={sending}
            onClick={handleSend}
          >
            {copy.chat.sendInvites}
          </button>

          {sendErr && <p className="msg err" role="status">{copy.errors.generic}</p>}
        </>
      )}
    </div>
  );
}
