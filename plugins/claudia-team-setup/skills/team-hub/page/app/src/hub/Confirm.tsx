import { useEffect, useState, type FormEvent } from 'react';
import { PasswordField, Sheet, toast } from '../components/ui';
import { chats, freshChats, phoneList } from './chat';
import { CopyCommand } from './CopyCommand';
import { door, setPassword, unlock } from './link';

const PIN = 4;
const PIN_SHAPE = new RegExp(`^[0-9]{${PIN}}$`);

export const HELD = 'Held until you confirm. Your text is still here.';
export const isHeld = (e: unknown) => (e as { code?: string } | null)?.code === 'confirm';

const here = new Set<number>();
let waiting: { chatId: number; done: (go: boolean) => void }[] = [];
let unlocking = false;
export const canHold = (chatId: number) => (here.add(chatId), () => (here.delete(chatId), void endHold(false, chatId)));
export const untilUnlocked = (chatId: number) => new Promise<boolean>((done) => (here.has(chatId) ? waiting.push({ chatId, done }) : done(false)));
export function endHold(go: boolean, chatId?: number) {
  const ended = waiting.filter((w) => chatId === undefined || w.chatId === chatId);
  waiting = waiting.filter((w) => !ended.includes(w));
  ended.forEach((w) => w.done(go));
  return ended.length > 0;
}

export function useConfirmed(on: boolean, clear: () => void) {
  useEffect(() => {
    if (!on) return;
    const check = () => void chats().then((c) => c.push?.confirm || unlocking || clear(),() => undefined);
    const t = setInterval(() => void (document.visibilityState === 'visible' && check()), 5000);
    const now = () => (freshChats(), check());
    addEventListener('pc-hub-unlocked', now);
    return () => (clearInterval(t), removeEventListener('pc-hub-unlocked', now));
  }, [on, clear]);
}

const DOWN = "That didn't go through. Try again.";
const REFUSED = { wrong: "That's not the PIN.", wait: "Can't check it yet. Try again, or use a fresh link.", down: DOWN };
const variant = (wide: boolean) => (wide ? 'side' : 'bottom');
const focus = (id: string) => document.getElementById(id)?.focus();

export const pinLocked = () => phoneList().then((l) => l.trusted.some((d) => d.self && d.locked), () => false);
export function PinLocked({ open, onClose, wide, title, what }: { open: boolean; onClose: () => void; wide: boolean; title: string; what: 'Push' | 'Update Claudia' }) {
  return (
    <Sheet open={open} onClose={onClose} title={title} variant={variant(wide)} focusSelf>
      <p>{`Too many wrong PINs on this phone. ${what} from your computer. You can unlock this phone's PIN there too.`}</p>
      <button type="button" className="btn ghost block" onClick={onClose}>Close</button>
    </Sheet>
  );
}

export function UnlockForm({ onClose, unlocked, bare, intro, update, onLocked }: { onClose: () => void; unlocked: string; bare?: boolean; intro?: string; update?: boolean; onLocked?: () => void }) {
  const [pw, setPw] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [none, setNone] = useState(false);
  useEffect(() => void chats().then((c) => c.noPassword && setNone(true), () => undefined), []);
  const send = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    unlocking = true;
    const got = await unlock(pw, update);
    unlocking = false;
    if (got === 'down' && onLocked && door() === 'phone' && (await pinLocked())) return onLocked();
    setBusy(false);
    setPw('');
    if (got === 'none') return setNone(true);
    if (got !== 'ok') return (setError(REFUSED[got]), focus('hub-unlock'));
    const sends = endHold(true);
    onClose();
    toast(sends ? 'Unlocked.' : unlocked);
    dispatchEvent(new Event('pc-hub-unlocked'));
  };
  const notNow = bare ? null : <button type="button" className="btn ghost block" onClick={onClose}>Not now</button>;
  if (none)
    return (
      <>
        <p>No PIN is set yet. Run this in your session, open the link it gives, and set one there.</p>
        <CopyCommand />
        {notNow}
      </>
    );
  return (
    <>
      <p>{intro ?? 'Enter your PIN to approve from this browser'}</p>
      <form onSubmit={(e) => void send(e)}>
        <PasswordField id="hub-unlock" label="PIN" pin={PIN} value={pw} onChange={setPw} isNew={false} error={error} />
        <button type="submit" className="btn block" disabled={busy} aria-busy={busy}>Unlock</button>
      </form>
      {notNow}
      {update ? (
        <p className="note">Heads up: this swaps out the program behind these buttons 🔧</p>
      ) : (
        <>
          <p className="note">Or run this in your session and open the link it gives.</p>
          <CopyCommand />
        </>
      )}
    </>
  );
}

function Unlock({ open, onClose, wide, unlocked, update, onLocked }: { open: boolean; onClose: () => void; wide: boolean; unlocked: string; update?: boolean; onLocked?: () => void }) {
  return (
    <Sheet open={open} onClose={onClose} title="Confirm it's you" variant={variant(wide)} focusSelf>
      <UnlockForm onClose={onClose} unlocked={unlocked} update={update} onLocked={onLocked} />
    </Sheet>
  );
}

export function HowToConfirm() {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const show = () => setOpen(true);
    addEventListener('pc-hub-confirm', show);
    return () => removeEventListener('pc-hub-confirm', show);
  }, []);
  return <Unlock open={open} onClose={() => setOpen(false)} wide={matchMedia('(min-width: 768px)').matches} unlocked="Unlocked. Try that again." />;
}

export function Confirm({ open, onClose, wide, what, onLocked }: { open: boolean; onClose: () => void; wide: boolean; what: 'push' | 'send to DevOps' | 'submit' | 'again' | 'update'; onLocked?: () => void }) {
  return <Unlock open={open} onClose={onClose} wide={wide} onLocked={onLocked} update={what === 'update'} unlocked={what === 'again' ? 'Unlocked. Try that again.' : `Unlocked. Press ${what === 'push' ? 'Push' : what === 'submit' ? 'Submit' : what === 'update' ? 'Update' : 'Send'} again.`} />;
}

function NewPassword({ change, onClose }: { change: boolean; onClose: () => void }) {
  const [pw, setPw] = useState('');
  const [again, setAgain] = useState('');
  const [busy, setBusy] = useState(false);
  const [short, setShort] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const tooShort = () => (setShort(`Use ${PIN} digits.`), focus('hub-new'));
  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setShort(null);
    setError(null);
    if (!PIN_SHAPE.test(pw)) return tooShort();
    if (pw !== again) return (setError("The two PINs don't match."), focus('hub-again'));
    setBusy(true);
    const got = await setPassword(pw);
    setBusy(false);
    if (got === 'short') return tooShort();
    if (got === 'link' || got === 'down') return setError(got === 'link' ? 'Open a fresh link to set the PIN.' : DOWN);
    onClose();
    toast(got === 'changed' || change ? 'PIN saved. Other remembered browsers need to type it once.' : 'PIN saved.');
  };
  return (
    <>
      <p>Use it to unlock Claudia in other browsers.</p>
      <form noValidate onSubmit={(e) => void save(e)}>
        <PasswordField id="hub-new" label="New PIN" pin={PIN} value={pw} onChange={setPw} isNew error={short} hint={short ? undefined : `Use ${PIN} digits.`} />
        <PasswordField id="hub-again" label="New PIN again" pin={PIN} value={again} onChange={setAgain} isNew error={error} />
        <button type="submit" className="btn block" disabled={busy} aria-busy={busy}>Save PIN</button>
      </form>
      <button type="button" className="btn ghost block" onClick={onClose}>Not now</button>
    </>
  );
}

export function SetPassword({ open, onClose, change }: { open: boolean; onClose: () => void; change: boolean }) {
  return (
    <Sheet open={open} onClose={onClose} title={change ? 'Change PIN' : 'Set PIN'} variant={variant(matchMedia('(min-width: 768px)').matches)} focusSelf>
      <NewPassword change={change} onClose={onClose} />
    </Sheet>
  );
}
