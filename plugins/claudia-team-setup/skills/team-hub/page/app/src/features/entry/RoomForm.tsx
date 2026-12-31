import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react';
import { useNavigate } from 'react-router';
import { AVATAR_NAMES, GROUP_DESC_MAX, GROUP_NAME_MAX, GROUP_NAME_MIN, GROUP_RULES_MAX, ROOM_CONSENT_VERSION, type AgeBand, type GroupDetail, type Interest, type StaffRoom } from '@app/shared';
import { AvatarButton, AvatarPicker, FormField, PolicyText, Sheet, toAvatarJpeg, toast } from '../../components/ui';
import { knownEmpty } from '../chat/knownEmpty';
import { api, ApiError, APP_BASE } from '../../lib/api';
import { Leaving } from '../../lib/leaving';
import { useSession } from '../../lib/sessionContext';
import { copy, fill } from '../../copy';
import { InviteLinkRow } from '../chat/sheets';
import { useSpeakingAs } from '../chat/anonMessage';
import { roomChanges, saveRefusal } from './roomChanges';
import { readTopic, TopicBox } from './TopicBox';
import { publicBase } from '../../lib/native.ts';
import { tooManyLine } from '../../lib/tooMany';
import './entry.css';

export function RoomForm(props: { room?: Omit<StaffRoom, 'ageBand'>; staffBand?: AgeBand; onClose: () => void; onSaved?: () => void; alone?: boolean }) {
  const { staffBand } = props;
  const { me, ensure } = useSession();
  const navigate = useNavigate();
  const [room] = useState(props.room);
  const goBack = props.onClose;
  const [topics, setTopics] = useState<Interest[]>([]);
  const [name, setName] = useState(room?.name ?? '');
  const [emoji, setEmoji] = useState(room?.emoji ?? '💬');
  const [topicText, setTopicText] = useState<string>(room?.topicLabel ?? copy.create.topicDefault);
  const [topicOpen, setTopicOpen] = useState(false);
  const [newTopic, setNewTopic] = useState<string | null>(null);
  const [asking, setAsking] = useState<string | null>(null);
  const afterAsk = useRef<'again' | 'made' | null>(null);
  useEffect(() => {
    const after = afterAsk.current;
    if (asking !== null || !after) return;
    afterAsk.current = null;
    const box = document.getElementById('g-topic') as HTMLInputElement | null;
    box?.focus();
    if (after === 'again') box?.select();
    setTopicOpen(after === 'again');
  }, [asking]);
  const [description, setDescription] = useState(room?.description ?? '');
  const [rules, setRules] = useState(room?.rules ?? '');
  const [joinMode, setJoinMode] = useState<JoinMode>(room?.joinMode ?? 'public');
  const [more, setMore] = useState(false);
  const [errors, setErrors] = useState<{ name?: string; topic?: string; form?: string; limit?: boolean }>({});
  const [busy, setBusy] = useState(false);
  const as = useSpeakingAs();
  const [picking, setPicking] = useState(false);
  const oldPicture = room?.pictureUrl ? { url: room.pictureUrl } : null;
  const [picture, setPicture] = useState<{ blob?: Blob; url: string } | null>(oldPicture);
  const [renewing, setRenewing] = useState(false);
  const [linkVote, setLinkVote] = useState(true);
  const [renewBusy, setRenewBusy] = useState(false);
  const [renewError, setRenewError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const keepRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (deleting) keepRef.current?.focus();
  }, [deleting]);
  const [linkKey, setLinkKey] = useState(0);
  const uploaded = useRef<{ blob: Blob; id: number } | null>(null);
  const [pictureError, setPictureError] = useState<string | null>(null);
  useEffect(() => () => void (picture && URL.revokeObjectURL(picture.url)), [picture]);
  const [leaving, setLeaving] = useState(false);
  const stayRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (leaving) stayRef.current?.focus();
  }, [leaving]);

  useEffect(() => {
    api.get<Interest[]>(staffBand ? `/api/interests?band=${staffBand}` : '/api/interests').then(setTopics, () => undefined);
  }, [staffBand]);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => void (alive.current = false);
  }, []);
  useEffect(() => {
    document.getElementById('g-name')?.focus();
  }, []);

  if (!me) return null;
  const upgrade = () => void ensure({ title: copy.signIn.heading, accountOnly: true, direct: true, next: '/create' }).then((m) => {
    if (m) setTimeout(() => alive.current && document.activeElement === document.body && document.getElementById('g-name')?.focus(), 60);
  });
  const audience = me.ageBand;
  const ready = fill(copy.create.readyName, { handle: me.handle });

  const own = room ? { slug: room.topic, label: room.topicLabel } : { slug: 'just-chatting', label: copy.create.topicDefault };
  const known = !topics.length ? [own] : room && !topics.some((t) => t.slug === room.topic) ? [own, ...topics] : topics;
  const read = readTopic(topicText, known);
  const diff = room
    ? roomChanges(room, { name, emoji, picture, topic: 'slug' in read ? { slug: read.slug } : 'unknown' in read ? { newTopic: read.unknown } : null, description, rules, joinMode })
    : null;
  const changed = diff
    ? diff.picture || Object.keys(diff.body).length > 0
    : [name, description, rules, picture].some(Boolean) || topicText !== copy.create.topicDefault || emoji !== '💬' || joinMode !== 'public';
  const confirmed = 'unknown' in read && read.unknown === newTopic;
  const askTopic = () => {
    if ('unknown' in read && !confirmed && !busy && !leaving) setAsking(read.unknown);
  };
  const closeAsk = () => ((afterAsk.current = 'again'), setAsking(null));
  const makeTopic = () => {
    afterAsk.current = 'made';
    setNewTopic(asking);
    setTopicText(asking!);
    setErrors((e) => ({ ...e, topic: undefined }));
    setAsking(null);
  };
  const [askBefore, askAfter] = (me.isGuest ? copy.create.topicNewGuest : copy.create.topicNewBody).split('[name]');
  const leave = () => {
    if (busy) return;
    if (changed) setLeaving(true);
    else goBack();
  };

  const choosePicture = async (file: File) => {
    setPictureError(null);
    try {
      const blob = await toAvatarJpeg(file);
      if (!alive.current) return;
      setPicture({ blob, url: URL.createObjectURL(blob) });
      setPicking(false);
    } catch {
      setPictureError(copy.avatar.photoError);
    }
  };

  const uploadPicture = async (blob: Blob) => {
    if (uploaded.current?.blob !== blob) {
      const fd = new FormData();
      fd.append('file', blob, 'room.jpg');
      const id = await api.post<{ uploadId: number }>('/api/room-pictures', fd).then((r) => r.uploadId, () => undefined);
      if (!id) return undefined;
      uploaded.current = { blob, id };
    }
    return uploaded.current.id;
  };

  const submit = async () => {
    const e: typeof errors = {};
    const roomName = name.trim() || (room ? '' : ready);
    if (roomName.length < GROUP_NAME_MIN || roomName.length > GROUP_NAME_MAX) e.name = copy.create.length;
    if ('empty' in read) e.topic = copy.create.topicMissing;
    setErrors(e);
    if (Object.keys(e).length) {
      document.getElementById(e.name ? 'g-name' : 'g-topic')?.focus();
      return;
    }
    if ('unknown' in read && !confirmed) return setAsking(read.unknown);
    const topic = 'slug' in read ? { topic: read.slug } : { newTopic };
    setBusy(true);
    try {
      if (room && diff) {
        let pictureUploadId: number | undefined;
        if (diff.picture) {
          pictureUploadId = await uploadPicture(picture!.blob!);
          if (!pictureUploadId) return setErrors({ form: copy.avatar.photoError });
        }
        await api.post(staffBand ? `/api/admin/groups/${room.id}` : `/api/groups/${room.id}/edits`, { ...diff.body, pictureUploadId, ...(staffBand ? {} : { as }) });
        props.onSaved?.();
        goBack();
        return;
      }
      const pictureUploadId = picture ? await uploadPicture(picture.blob!) : undefined;
      const r = await api.post<{ id: number }>('/api/groups', { name: roomName, emoji, ...topic, description: description.trim() || copy.create.readyDescription, rules: rules.trim() || copy.create.readyRules, audience, joinMode, pictureUploadId, consent: ROOM_CONSENT_VERSION });
      toast(picture && !pictureUploadId ? copy.avatar.photoError : copy.create.ready);
      knownEmpty.add(r.id);
      navigate(`/g/${r.id}`, { replace: alive.current });
    } catch (err) {
      const code = err instanceof ApiError ? err.code : '';
      const limit = room && !staffBand && err instanceof ApiError ? saveRefusal(err.status, code) : null;
      if (code === 'name_taken') setErrors({ name: copy.create.taken });
      else if (code === 'name_blocked') setErrors({ name: copy.create.blocked });
      else if (code === 'topic_required') setErrors({ topic: copy.create.topicMissing });
      else if (code === 'topic_blocked') setErrors({ topic: copy.create.topicBlocked });
      else if (code === 'topic_account_only' && 'unknown' in read) setAsking(read.unknown);
      else if (code === 'guest_group_limit') setErrors({ form: copy.create.guestLimit, limit: true });
      else if (code === 'vote_already_open') setErrors({ form: copy.edit.alreadyOpen });
      else if (code === 'edit_wait') setErrors({ form: copy.edit.wait });
      else if (code === 'confirm_link') setErrors({ form: copy.edit.confirmLink });
      else if (code === 'text_blocked') setErrors({ form: copy.edit.textBlocked });
      else if (code === 'topic_limit') setErrors({ form: copy.edit.topicLimit });
      else if (limit) setErrors({ form: copy.edit[limit] });
      else if (code === 'picture_invalid') (uploaded.current = null), setErrors({ form: copy.avatar.photoError });
      else setErrors({ form: copy.errors.generic });
      if (code === 'name_taken' || code === 'name_blocked') document.getElementById('g-name')?.focus();
      if (code === 'topic_blocked' || code === 'topic_required') (document.getElementById('g-topic')?.focus(), setTopicOpen(false));
    } finally {
      setBusy(false);
    }
  };

  const askNewLink = async () => {
    try {
      setLinkVote((await api.get<GroupDetail>(`/api/groups/${room!.id}`)).linkVote !== false);
      setRenewError(null);
      setRenewing(true);
    } catch {
      toast(copy.errors.generic);
    }
  };

  const renewLink = async () => {
    setRenewBusy(true);
    setRenewError(null);
    let changed = false;
    try {
      const r = await api.post<{ applied: boolean }>(`/api/groups/${room!.id}/new-link`, { as });
      if (!r.applied) return void (props.onSaved?.(), goBack());
      changed = true;
      setRenewing(false);
      setLinkKey((k) => k + 1);
      const { path } = await api.post<{ path: string }>(`/api/groups/${room!.id}/invites`, {});
      await navigator.clipboard.writeText(`${publicBase()}${APP_BASE}${path}`).catch(() => undefined);
      toast(copy.chat.newLinkCopied);
    } catch (e) {
      const code = e instanceof ApiError ? e.code : '';
      const line = code === 'vote_already_open' ? copy.edit.alreadyOpen
        : code === 'edit_wait' ? copy.edit.wait
        : e instanceof ApiError && e.status === 429 ? copy.chat.newLinkTooMany
        : copy.errors.generic;
      if (changed) toast(line);
      else setRenewError(line);
    } finally {
      setRenewBusy(false);
    }
  };

  const deleteRoom = async () => {
    setDeleteBusy(true);
    try {
      const r = await api.post<{ state: 'asked' | 'voting' | 'left' }>(`/api/groups/${room!.id}/delete`, {});
      if (r.state === 'voting') (props.onSaved?.(), goBack());
      else navigate('/');
    } catch (err) {
      const code = err instanceof ApiError ? err.code : '';
      setDeleteError(
        code === 'vote_already_open' ? copy.edit.alreadyOpen
        : code === 'edit_wait' ? copy.edit.wait
        : code === 'delete_limit' ? copy.deleteRoom.limit
        : err instanceof ApiError && err.status === 429 ? tooManyLine(err)
        : copy.errors.generic,
      );
    } finally {
      setDeleteBusy(false);
    }
  };

  return (
    <>
      <Sheet open title={staffBand ? copy.admin.editRoom : room ? copy.edit.title : copy.create.heading} onClose={leave} closeDisabled={busy}>
        <form className="stack pc-create" onSubmit={(e) => (e.preventDefault(), void submit())} noValidate>
          {me.isGuest && !room && (
            <div className="stack pc-guest-banner">
              <p className="note">{copy.create.guestNotice}</p>
              <button type="button" className="btn ghost small" onClick={upgrade}>{copy.signIn.signIn}</button>
            </div>
          )}
          <FormField id="g-name" label={copy.create.name} error={errors.name}>
            <div className="pc-name-row">
              <AvatarButton
                emoji={emoji}
                imageUrl={picture?.url}
                label={picture ? copy.create.pictureChange : fill(copy.create.emojiChange, { name: AVATAR_NAMES[emoji] ?? copy.create.emojiDefault })}
                onClick={() => (setPictureError(null), setPicking(true))}
              />
              <input id="g-name" value={name} placeholder={room ? undefined : ready} maxLength={GROUP_NAME_MAX} onChange={(e) => setName(e.target.value)} aria-describedby="g-name-err" aria-invalid={Boolean(errors.name)} />
              <JoinPicker value={joinMode} onChange={setJoinMode} />
            </div>
          </FormField>
          <FormField id="g-topic" label={copy.create.topic} error={errors.topic}>
            <TopicBox
              id="g-topic"
              value={topicText}
              onChange={(v) => (setTopicText(v), setErrors((e) => ({ ...e, topic: undefined })))}
              topics={known}
              open={topicOpen}
              setOpen={setTopicOpen}
              invalid={Boolean(errors.topic)}
              onLeft={askTopic}
            />
          </FormField>
          <button type="button" className="text-btn pc-more-btn" aria-expanded={more} aria-controls="g-more" onClick={() => setMore(!more)}>
            {more ? copy.create.showLess : copy.create.showMore}
          </button>
          { }
          <div id="g-more" className="stack" hidden={!more}>
            <FormField id="g-desc" label={copy.create.description}>
              <textarea id="g-desc" value={description} maxLength={GROUP_DESC_MAX} onChange={(e) => setDescription(e.target.value)} placeholder={room ? undefined : copy.create.readyDescription} rows={2} />
            </FormField>
            <p className="counter note" style={{ textAlign: 'right', marginTop: -12 }}>{description.length}/{GROUP_DESC_MAX}</p>
            <FormField id="g-rules" label={copy.create.rules} hint={copy.create.rulesHint}>
              <textarea id="g-rules" value={rules} maxLength={GROUP_RULES_MAX} onChange={(e) => setRules(e.target.value)} placeholder={room ? undefined : copy.create.readyRules} rows={7} aria-describedby="g-rules-hint" />
            </FormField>
            <p className="counter note" style={{ textAlign: 'right', marginTop: -12 }}>{rules.length}/{GROUP_RULES_MAX}</p>
          </div>
          {room && !staffBand && (
            <div className="stack">
              <InviteLinkRow key={linkKey} groupId={room.id} />
              <button type="button" className="btn ghost block" onClick={() => void askNewLink()}>{copy.chat.newInviteLink}</button>
            </div>
          )}
          {errors.form && <p className="msg err" role="status">{errors.form}</p>}
          {errors.limit && <button type="button" className="btn ghost small" onClick={upgrade}>{copy.signIn.signIn}</button>}
          {!room && !staffBand && <p className="note" id="create-consent"><PolicyText text={copy.consent.create} /></p>}
          <div className="pc-create-actions">
            <button type="button" className="btn ghost" data-leave disabled={busy} onClick={leave}>{copy.create.cancel}</button>
            <button className="btn" disabled={busy || (Boolean(room) && !changed)} aria-busy={busy} aria-describedby={!room && !staffBand ? 'create-consent' : undefined}>{staffBand ? copy.admin.saveChanges : room ? copy.edit.save : copy.create.submit}</button>
          </div>
          {!staffBand && <p className="note center">{room ? copy.edit.voteLine : copy.create.note}</p>}
          {room && !staffBand && (
            <div className="stack pc-delete-room">
              <button type="button" className="btn ghost block" disabled={busy} onClick={() => (setDeleteError(null), setDeleting(true))}>{copy.deleteRoom.button}</button>
            </div>
          )}
        </form>
      </Sheet>
      { }
      <Sheet open={asking !== null} title={copy.create.topicNewTitle} onClose={closeAsk}>
        <p>{askBefore}<bdi>{asking}</bdi>{askAfter}</p>
        {!me.isGuest && <button type="button" className="btn block" onClick={makeTopic}>{copy.create.topicCreate}</button>}
        <button type="button" className="btn ghost block" onClick={closeAsk}>{copy.create.topicPickAnother}</button>
      </Sheet>
      <AvatarPicker
        open={picking}
        current={picture ? '' : emoji}
        photo={picture || oldPicture ? { url: (picture ?? oldPicture!).url, label: copy.create.pictureUse, pressed: Boolean(picture), onPick: () => (setPicture(picture ?? oldPicture), setPicking(false)) } : null}
        uploadLabel={copy.create.pictureUpload}
        onUpload={(f) => void choosePicture(f)}
        uploadError={pictureError}
        title={copy.create.emojiChoose}
        first={{ emoji: '💬', name: copy.create.emojiDefault }}
        onPick={(e) => (setEmoji(e), setPicture(null), setPicking(false))}
        onClose={() => setPicking(false)}
      />
      { }
      <Sheet open={leaving} title={room ? copy.create.leaveBody : copy.create.leaveTitle} onClose={() => setLeaving(false)}>
        {!room && <p>{copy.create.leaveBody}</p>}
        <button type="button" className="btn block" ref={stayRef} onClick={() => setLeaving(false)}>{copy.create.leaveStay}</button>
        <button type="button" className="btn ghost block pc-danger" onClick={goBack}>{copy.create.leaveConfirm}</button>
      </Sheet>
      <Sheet open={deleting} onClose={() => setDeleting(false)} title={fill(copy.deleteRoom.title, { name: room?.name ?? '' })}>
        <p>{props.alone ? copy.deleteRoom.aloneBody : copy.deleteRoom.body}</p>
        <button type="button" className="btn block" ref={keepRef} onClick={() => setDeleting(false)}>{copy.deleteRoom.cancel}</button>
        <button type="button" className="btn ghost pc-danger block" disabled={deleteBusy} aria-busy={deleteBusy} onClick={() => (setDeleteError(null), void deleteRoom())}>{props.alone ? copy.deleteRoom.button : copy.deleteRoom.start}</button>
        {deleteError && <p className="msg err" role="alert">{deleteError}</p>}
      </Sheet>
      <Sheet open={renewing} onClose={() => setRenewing(false)} title={copy.chat.newLinkTitle}>
        <p>{linkVote ? copy.newLink.body : copy.chat.newLinkBody}</p>
        <button type="button" className="btn block" onClick={() => setRenewing(false)}>{copy.chat.newLinkCancel}</button>
        <button type="button" className="btn ghost block pc-danger" disabled={renewBusy} aria-busy={renewBusy} onClick={() => void renewLink()}>{linkVote ? copy.newLink.start : copy.chat.newLinkConfirm}</button>
        {renewError && <p className="msg err" role="status">{renewError}</p>}
      </Sheet>
    </>
  );
}

type JoinMode = 'public' | 'invite' | 'hidden' | 'confidential';
const JOIN_OPTIONS: { value: JoinMode; icon: string; word: string; line: string }[] = [
  { value: 'public', icon: '🌐', word: copy.create.public, line: copy.create.publicLine },
  { value: 'invite', icon: '🔒', word: copy.create.private, line: copy.create.privateLine },
  { value: 'hidden', icon: '🫥', word: copy.create.hidden, line: copy.create.hiddenLine },
  { value: 'confidential', icon: '🤫', word: copy.create.confidential, line: copy.create.confidentialLine },
];

function JoinPicker({ value, onChange }: { value: JoinMode; onChange: (v: JoinMode) => void }) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const btn = useRef<HTMLButtonElement>(null);
  const current = JOIN_OPTIONS.find((o) => o.value === value) ?? JOIN_OPTIONS[0];
  const listId = useId();
  const options = () => [...(wrap.current?.querySelectorAll<HTMLElement>('[role="option"]') ?? [])];
  useEffect(() => {
    if (!open) return;
    options()[JOIN_OPTIONS.indexOf(current)]?.focus();
    const outside = (e: PointerEvent) => !wrap.current?.contains(e.target as Node) && setOpen(false);
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [open]);
  const pick = (v: JoinMode) => (onChange(v), setOpen(false), btn.current?.focus());
  const onKey = (e: KeyboardEvent) => {
    const list = options();
    const i = list.indexOf(document.activeElement as HTMLElement);
    if (e.key === 'Escape') {
      e.stopPropagation();
      setOpen(false);
      btn.current?.focus();
    } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      list[(i + (e.key === 'ArrowDown' ? 1 : list.length - 1)) % list.length]?.focus();
    } else if (e.key === 'Home' || e.key === 'End') {
      e.preventDefault();
      list[e.key === 'Home' ? 0 : list.length - 1]?.focus();
    } else if ((e.key === 'Enter' || e.key === ' ') && i >= 0) {
      e.preventDefault();
      pick(JOIN_OPTIONS[i].value);
    } else if (e.key === 'Tab') {
      btn.current?.focus();
      setOpen(false);
    }
  };
  return (
    <div className="pc-join" ref={wrap}>
      <button
        type="button"
        ref={btn}
        className="pc-join-btn"
        aria-label={`${copy.create.joinTitle}: ${current.word}`}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        onClick={() => setOpen(!open)}
        onKeyDown={(e) => e.key === 'ArrowDown' && (e.preventDefault(), setOpen(true))}
      >
        <span aria-hidden="true">{current.icon}</span>
      </button>
      <Leaving>{open && (
        <ul id={listId} className="pc-join-list" role="listbox" aria-label={copy.create.joinTitle} onKeyDown={onKey}>
          {JOIN_OPTIONS.map((o) => (
            <li key={o.value} role="option" aria-selected={o.value === value} tabIndex={-1} onClick={() => pick(o.value)}>
              <span aria-hidden="true">{o.icon}</span>
              <b>{o.word}</b>
              <small>{o.line}</small>
            </li>
          ))}
        </ul>
      )}</Leaving>
    </div>
  );
}
