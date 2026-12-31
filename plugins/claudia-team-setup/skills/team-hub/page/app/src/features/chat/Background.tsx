import { MenuIcon } from '../../components/icons';
import { useEffect, useRef, useState, type CSSProperties } from 'react';
import type { RoomEditInfo } from '@app/shared';
import { Loading } from '../../components/Loading';
import { api, ApiError } from '../../lib/api';
import { useSession } from '../../lib/sessionContext';
import { imgCors } from '../../lib/native';
import { copy, fill } from '../../copy';
import { toast } from '../../components/ui';
import { usePhotoCheck } from './nudity';
import { backgroundJpeg } from './shrink';
import { CancelVote, EditCount, useCardHandover } from './parts';
import { useSpeakingAs } from './anonMessage';
import { useCardSeen } from '../entry/roomActivity';

function mainColour(img: HTMLImageElement): string | null {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 1;
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;
  ctx.drawImage(img, 0, 0, 1, 1);
  const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data;
  return `rgb(${r} ${g} ${b})`;
}

export function ChatBackground({ url, teen, hold }: { url: string | null | undefined; teen: boolean; hold: boolean }) {
  const check = usePhotoCheck(teen ? (url ?? null) : null);
  const show = url && check === 'ok' ? url : null;
  const [ready, setReady] = useState<{ url: string; tint: string | null } | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  useEffect(() => {
    if (!show) return;
    let live = true;
    const img = new Image();
    img.crossOrigin = imgCors(show);
    img.src = show;
    img.decode().then(() => live && setReady({ url: show, tint: mainColour(img) }), () => live && setFailed(show));
    return () => void (live = false);
  }, [show]);
  if (!show || ready?.url !== show) {
    const coming = url && !hold && (check === 'checking' || (show && failed !== show));
    return coming ? <div className="pc-bg-wait"><Loading over size={56} /></div> : null;
  }
  return (
    <div className="pc-bg" aria-hidden="true" style={{ '--bg-pic': `url("${show}")`, '--bg-tint': ready.tint ?? 'var(--bg)' } as CSSProperties} />
  );
}

const refusal = (e: unknown, direct: boolean): string => {
  const code = e instanceof ApiError ? e.code : '';
  if (code === 'photo_too_big') return copy.chat.photoTooBig;
  if (code === 'storage_full') return copy.chat.photoFull;
  if (code === 'photo_invalid' || code === 'picture_invalid') return copy.background.notPicture;
  if (code === 'vote_already_open') return direct ? copy.background.alreadyAsked : copy.vote.alreadyOpen;
  if (code === 'edit_wait') return fill(copy.waiting.turnedDownWait, { time: copy.background.waitTime });
  return copy.errors.generic;
};

export function BackgroundItems({ groupId, has, direct, close, onSent }: { groupId: number; has: boolean; direct?: boolean; close: () => void; onSent: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const as = useSpeakingAs();
  const look = useSession().acting?.mode === 'view';
  const ask = async (body: () => Promise<object>) => {
    try {
      await api.post(`/api/groups/${groupId}/background`, { ...(await body()), ...(direct ? {} : { as }) });
      onSent();
    } catch (e) {
      toast(refusal(e, Boolean(direct)));
    }
  };
  const send = (file: File) =>
    ask(async () => {
      const jpeg = await backgroundJpeg(file).catch(() => {
        throw new ApiError(415, 'photo_invalid');
      });
      const form = new FormData();
      form.append('file', jpeg, 'background.jpg');
      return api.post<{ uploadId: number }>('/api/backgrounds', form);
    });
  return (
    <>
      <button onClick={() => (close(), input.current?.click())}><MenuIcon name="photo" />{copy.background.pick}</button>
      {has && !look && <button onClick={() => (close(), void ask(async () => ({ remove: true })))}><MenuIcon name="trash" />{copy.background.remove}</button>}
      <input
        ref={input}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = '';
          if (file) void send(file);
        }}
      />
    </>
  );
}

export function Preview({ url, teen, onReport, alt = copy.background.preview, className = 'pc-bg-preview' }: { url: string; teen: boolean; onReport: (child: boolean) => void; alt?: string; className?: string }) {
  const check = usePhotoCheck(teen ? url : null);
  const [shown, setShown] = useState(false);
  if (check === 'ok' || shown) return <img className={className} src={url} alt={alt} />;
  return (
    <div className="pc-media-hidden">
      <p>{copy.teen[check === 'flagged' ? 'nudity' : check]}</p>
      {check === 'checking' && <Loading quiet size={56} />}
      {check !== 'checking' && (
        <div className="row wrap-row">
          <button type="button" className="btn ghost small" onClick={() => onReport(check === 'flagged')}>{check === 'flagged' ? copy.teen.reportChild : copy.chat.menu.report}</button>
          <button type="button" className="btn ghost small" onClick={() => setShown(true)}>{copy.chat.show}</button>
        </div>
      )}
    </div>
  );
}

export const backgroundTitle = (e: RoomEditInfo, direct: boolean) => {
  const t = copy.background[direct ? 'private' : 'room'];
  return fill(e.changes.background?.to ? t.set : t.remove, { name: e.byHandle ?? copy.background.someone });
};

export function BackgroundCard({ edit, directName, teen, drop, tally, onChanged, onReport }: { edit: RoomEditInfo; directName?: string; teen: boolean; drop?: boolean; tally?: Record<string, number>; onChanged: () => void; onReport: (child: boolean) => void }) {
  const [busy, setBusy] = useState(false);
  const direct = directName != null;
  const bg = edit.changes.background!;
  const url = bg.to ?? bg.from;
  const asked = direct && !edit.canVote;
  const card = useCardHandover();
  useCardSeen(card, `edit:${edit.id}`);
  const cast = async (choice: 'yes' | 'no') => {
    setBusy(true);
    await api.post(`/api/room-edits/${edit.id}/ballot`, { choice }).catch(() => toast(copy.errors.generic));
    setBusy(false);
    onChanged();
  };
  const words = copy.background[direct ? 'private' : 'room'];
  return (
    <section ref={card} className={drop ? 'pc-vote pc-drop' : 'pc-vote'} id="edit-card" aria-labelledby="edit-title" tabIndex={-1}>
      <h2 id="edit-title">{asked ? fill(copy.background.waiting, { name: directName }) : backgroundTitle(edit, direct)}</h2>
      {url && <Preview url={url} teen={teen && !asked} onReport={onReport} />}
      {!direct && <EditCount edit={edit} tally={tally} />}
      {edit.canVote && (
        <div className="row wrap-row pc-bg-vote">
          {(['yes', 'no'] as const).map((choice) => (
            <button key={choice} type="button" className={`btn ${edit.myChoice === choice ? '' : 'ghost'} pc-vote-btn`} aria-pressed={edit.myChoice === choice} disabled={busy} onClick={() => void cast(choice)}>
              {words[choice]}
              {edit.myChoice === choice && <span className="pc-yourvote"> · {copy.vote.yourVote}</span>}
            </button>
          ))}
        </div>
      )}
      {edit.mine && <CancelVote url={`/api/room-edits/${edit.id}/cancel`} label={direct ? copy.background.cancelRequest : undefined} onChanged={onChanged} />}
    </section>
  );
}
