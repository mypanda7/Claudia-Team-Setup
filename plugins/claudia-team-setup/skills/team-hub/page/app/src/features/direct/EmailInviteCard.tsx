import { RemoveSheet } from '../../components/RemoveSheet';
import { Loading } from '../../components/Loading';
import { useEffect, useId, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router';
import type { DeclineReason } from '@app/shared';
import { Avatar, Sheet, toast } from '../../components/ui';
import { api, ApiError, API_BASE, apiUrl } from '../../lib/api';
import { useSession } from '../../lib/sessionContext';
import { useTitle } from '../../lib/useTitle';
import { copy, fill } from '../../copy';
import { AppHeader } from '../entry/Shell';
import { ImageViewer } from '../chat/sheets';
import { DOORS, NOTE_MAX, afterAccept, declineBody, dropHeldIfOut, holdToken, reasonBody, takeHeld, tokenFromHash } from './emailInvite';
import '../chat/chat.css';

type Sender = { handle: string; avatar: string | null; photo: boolean };
type Room = { name: string; pictureUrl: string | null };

export function WhyNotSheet({ name, send, onClose, noNote }: { name: string; noNote?: boolean; send: (reason: DeclineReason, note: string) => Promise<unknown>; onClose: () => void }) {
  const [reason, setReason] = useState<DeclineReason | null>(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const seeId = useId();
  const submit = async () => {
    if (!reason) return;
    setBusy(true);
    await send(reason, note).catch(() => undefined);
    onClose();
  };
  return (
    <Sheet open onClose={busy ? () => undefined : onClose} closeDisabled={busy} title={copy.direct.whyNotTitle}>
      <form className="stack" onSubmit={(e) => (e.preventDefault(), void submit())}>
        <fieldset className="field">
          <legend className="visually-hidden">{copy.direct.whyNotTitle}</legend>
          {(Object.keys(copy.direct.declineReasons) as DeclineReason[]).map((r) => (
            <label key={r} className="pc-radio pc-reason">
              <input type="radio" name="why-not" checked={reason === r} onChange={() => setReason(r)} />
              <span>{copy.direct.declineReasons[r]}</span>
            </label>
          ))}
        </fieldset>
        <p className="note" id={seeId}>{fill(copy.direct.whyNotSee, { name })}</p>
        { }
        {!noNote && <textarea aria-labelledby={seeId} value={note} maxLength={NOTE_MAX} onChange={(e) => setNote(e.target.value)} />}
        <button className="btn block" disabled={!reason || busy} aria-busy={busy}>{copy.direct.whyNotSend}</button>
        <button type="button" className="btn ghost block" disabled={busy} onClick={onClose}>{copy.direct.whyNotSkip}</button>
      </form>
    </Sheet>
  );
}

export function EmailInviteCard() {
  const { ensure, acting } = useSession();
  const navigate = useNavigate();
  const asks = !acting;
  const link = useRef(tokenFromHash(location.hash)).current;
  const [sender, setSender] = useState<Sender | null>(null);
  const [room, setRoom] = useState<Room | null>(null);
  const [dead, setDead] = useState(!link);
  const [photo, setPhoto] = useState<string | null>(null);
  const [viewing, setViewing] = useState(false);
  const [blocking, setBlocking] = useState(false);
  const [why, setWhy] = useState(false);
  const [busy, setBusy] = useState(false);
  const [tries, setTries] = useState(0);
  useTitle(sender?.handle ?? '');

  useEffect(() => {
    if (location.hash) history.replaceState(history.state, '', location.pathname + location.search);
  }, []);

  useEffect(() => {
    if (!link) return;
    let on = true;
    void api.post<{ sender: Sender; room?: Room }>(DOORS.card, { token: link }).then((r) => on && (setSender(r.sender), setRoom(r.room ?? null)), () => on && setDead(true));
    return () => void (on = false);
  }, [link, tries]);

  useEffect(() => {
    if (!link || !sender?.photo) return;
    let url: string | null = null;
    let on = true;
    void (async () => {
      const res = await fetch(apiUrl(DOORS.photo), { method: 'POST', credentials: API_BASE ? 'include' : 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token: link }) });
      if (!res.ok) return;
      url = URL.createObjectURL(await res.blob());
      if (on) setPhoto(url);
      else URL.revokeObjectURL(url);
    })().catch(() => undefined);
    return () => {
      on = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [link, sender?.photo]);

  if (dead) return <Gone />;
  if (!sender || !link) return <><AppHeader /><Loading full again={() => setTries((n) => n + 1)} /></>;
  const name = sender.handle;
  const off = busy || !asks;

  const accept = async () => {
    if (!asks) return;
    setBusy(true);
    try {
      const kept = holdToken(localStorage, link);
      const m = await ensure({ title: copy.signIn.heading, accountOnly: true, next: '/' });
      if (!m) dropHeldIfOut((await api.get<{ me: { isGuest?: boolean } | null }>('/api/me').catch(() => null))?.me, localStorage);
      if (!m || m.isGuest) return;
      const t = takeHeld(localStorage) ?? (kept ? null : link);
      if (!t) return;
      const r = await api.post<{ id?: number; code?: string; groupId?: number }>(DOORS.accept, { token: t });
      navigate(afterAccept(r));
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setDead(true);
      else toast(copy.errors.generic);
    } finally {
      setBusy(false);
    }
  };

  const decline = async (block: boolean) => {
    if (!asks) return;
    setBusy(true);
    try {
      await api.post(DOORS.decline, declineBody(link, block));
      if (block) navigate('/', { replace: true });
      else setWhy(true);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setDead(true);
      else if (block) throw e;
      else toast(copy.errors.generic);
    } finally {
      setBusy(false);
    }
  };

  const shownPhoto = room?.pictureUrl ? apiUrl(room.pictureUrl) : photo;
  const avatar = <Avatar emoji={sender.avatar} imageUrl={shownPhoto} size={128} />;
  return (
    <>
      <AppHeader />
      <main className="pc-centered wrap" id="main" style={{ minHeight: 'calc(100dvh - 57px - var(--inset-top))' }}>
        <section className="card stack center" style={{ justifyItems: 'center' }}>
          {shownPhoto ? (
            <button type="button" className="pc-pop-photo" aria-label={fill(copy.direct.viewPicture, { name: room ? room.name : name })} onClick={() => setViewing(true)}>{avatar}</button>
          ) : (
            avatar
          )}
          <h1><bdi>{room ? fill(copy.direct.roomIncoming, { name, room: room.name }) : fill(copy.direct.incoming, { name })}</bdi></h1>
          <p>{room ? copy.direct.roomEmailInvite : copy.direct.emailInvite}</p>
          <div className="row wrap-row" style={{ justifyContent: 'center' }}>
            <button className="btn" disabled={off} onClick={() => void accept()}>{room ? copy.direct.roomContinue : copy.direct.accept}</button>
            <button className="btn ghost" disabled={off} onClick={() => void decline(false)}>{copy.direct.decline}</button>
            <button className="btn ghost" disabled={off} onClick={() => setBlocking(true)}>{copy.direct.block}</button>
          </div>
        </section>
      </main>
      <ImageViewer src={viewing ? shownPhoto : null} alt={fill(copy.direct.viewPicture, { name: room ? room.name : name })} onClose={() => setViewing(false)} />
      <RemoveSheet danger open={blocking} onCancel={() => setBlocking(false)} title={fill(copy.direct.blockTitle, { name })} text={copy.direct.blockBody} label={fill(copy.direct.blockConfirm, { name })} busy={busy}
        onConfirm={async () => (await decline(true), setBlocking(false))} />
      {why && asks && <WhyNotSheet name={name} send={(reason, note) => api.post(DOORS.reason, reasonBody({ token: link }, reason, note))} onClose={() => navigate('/', { replace: true })} />}
    </>
  );
}

function Gone() {
  useTitle(copy.teen.inviteDead);
  return (
    <>
      <AppHeader />
      <main className="pc-centered wrap" id="main" style={{ minHeight: 'calc(100dvh - 57px - var(--inset-top))' }}>
        <h1>{copy.teen.inviteDead}</h1>
        <Link className="btn" to="/">{copy.inactive.find}</Link>
      </main>
    </>
  );
}
