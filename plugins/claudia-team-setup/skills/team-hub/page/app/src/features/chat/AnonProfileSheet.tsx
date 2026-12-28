import { useEffect, useState } from 'react';
import { AVATAR_EMOJIS, type Me } from '@app/shared';
import { AvatarButton, AvatarPicker, FormField, Sheet, avatarForm, toAvatarJpeg } from '../../components/ui';
import { api, ApiError } from '../../lib/api';
import { useSession } from '../../lib/sessionContext';
import { useSamePhoto } from '../../lib/samePhoto';
import { copy } from '../../copy';

const HANDLE_ERRORS: Record<string, string> = {
  handle_taken: copy.handle.taken,
  handle_blocked: copy.handle.blocked,
  handle_monthly: copy.handle.monthly,
  handle_format: copy.handle.format,
};

export function AnonProfileSheet({ open, saveLabel, onClose, onSaved }: { open: boolean; saveLabel: string; onClose: () => void; onSaved: () => void }) {
  const { me, setMe } = useSession();
  const [emoji, setEmoji] = useState<string>(() => AVATAR_EMOJIS[Math.floor(Math.random() * AVATAR_EMOJIS.length)]!);
  const [handle, setHandle] = useState('');
  const [photo, setPhoto] = useState<{ blob: Blob; url: string } | null>(null);
  const [picking, setPicking] = useState(false);
  const [photoError, setPhotoError] = useState<string | null>(null);
  const { same, picked } = useSamePhoto(me?.avatarUrl, picking, () => setPicking(false));
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [invited, setInvited] = useState(false);
  const unlinkedTeen = me?.ageBand === 'teen' && !me.isGuest && me.searchAsk === undefined;

  useEffect(() => {
    if (!open) return;
    api.get<{ handle: string }>('/api/handle/suggest').then((r) => setHandle((h) => h || r.handle), () => undefined);
  }, [open]);
  useEffect(() => {
    if (!open || !unlinkedTeen) return;
    api.get<{ sent: { state: string; refused?: true }[] }>('/api/family/parent-invites').then((r) => setInvited(r.sent.some((i) => i.state === 'waiting' && !i.refused)), () => undefined);
  }, [open, unlinkedTeen]);
  useEffect(() => () => void (photo && URL.revokeObjectURL(photo.url)), [photo]);

  const upload = async (file: File) => {
    setPhotoError(null);
    try {
      const blob = await toAvatarJpeg(file);
      setPhoto({ blob, url: URL.createObjectURL(blob) });
      await picked(blob);
    } catch {
      setPhotoError(copy.avatar.photoError);
    }
  };

  const save = async () => {
    setBusy(true);
    setError('');
    try {
      setMe((await api.put<{ me: Me }>('/api/me/anon', { handle: handle.trim(), avatar: emoji })).me);
      if (photo) {
        try {
          setMe((await api.post<{ me: Me }>('/api/me/avatar?anon=1', avatarForm(photo.blob))).me);
        } catch {
          return setError(copy.avatar.photoError);
        }
      }
      onSaved();
    } catch (e) {
      setError((e instanceof ApiError && HANDLE_ERRORS[e.code]) || copy.errors.generic);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <Sheet open={open} title={copy.anon.title} onClose={onClose}>
        <form className="stack" onSubmit={(e) => (e.preventDefault(), void save())}>
          <p>{copy.anon.line}</p>
          <div className="row">
            <AvatarButton emoji={emoji} imageUrl={photo?.url} onClick={() => (setPhotoError(null), setPicking(true))} />
            <div style={{ flex: 1, minWidth: 0 }}>
              <FormField id="anon-handle" label={copy.age.name} hint={copy.handle.hint}>
                <input id="anon-handle" autoCapitalize="none" autoCorrect="off" spellCheck={false} autoComplete="off" value={handle} onChange={(e) => setHandle(e.target.value)} aria-describedby="anon-handle-hint" />
              </FormField>
            </div>
          </div>
          {error && <p className="msg err" role="alert">{error}</p>}
          { }
          {(me?.searchAsk !== undefined || (unlinkedTeen && invited)) && <p className="note">{copy.family.anonShared}</p>}
          <button className="btn block" disabled={busy || !handle.trim()} aria-busy={busy}>{saveLabel}</button>
          <button type="button" className="btn ghost block" onClick={onClose}>{copy.anon.back}</button>
          <p className="note">{copy.anon.note}</p>
        </form>
      </Sheet>
      <AvatarPicker
        open={open && picking}
        current={photo ? '' : emoji}
        onPick={(e) => (setEmoji(e), setPhoto(null), setPicking(false))}
        onClose={() => setPicking(false)}
        onUpload={(f) => void upload(f)}
        uploadError={photoError}
        samePhoto={same}
      />
    </>
  );
}
