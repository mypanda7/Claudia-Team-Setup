import { useEffect, useState } from 'react';
import { Sheet } from '../components/ui';
import { askPush, chats, freshChats, type Chats } from './chat';
import { Confirm } from './Confirm';

export interface PushCard { n: string; piece: string }

export function pushState(push: Chats['push'], count: number) {
  const off = push?.on === false;
  if (push?.on) {
    if (push.state === 'waiting') return { label: 'Waiting for DevOps', enabled: false, note: '', still: true };
    if (push.state === 'waking') return { label: 'Waking DevOps…', enabled: false, note: '', busy: true };
    if (push.state === 'asked') return { label: 'Push asked', enabled: false, note: '', busy: true };
    if (!count) return { label: 'Push to Prod', enabled: false, note: '' };
  } else {
    if (!off && push?.state === 'asked') return { label: 'Push asked', enabled: false, note: '' };
    if (off || !push?.listening || !count) return { label: 'Push to Prod', enabled: false, note: push && !push.listening ? "DevOps isn't listening." : '' };
  }
  const lost = push.state === 'expired' || push.state === 'unanswered';
  return { label: lost ? 'Not delivered. Tap to send again.' : `Push to Prod (${count})`, enabled: true, note: '' };
}

const REFUSALS: Record<string, { text: string; push?: boolean; plain?: boolean }> = {
  changed: { text: 'The board changed since this list opened. Check the new list, then push.', push: true },
  asked: { text: 'A push is already waiting. No need to press again.', plain: true },
  off: { text: 'Push is switched off for this project.' },
  queue_full: { text: 'DevOps has too many messages waiting. Try again later.', push: true },
  too_many: { text: 'Too many messages in the last minute. Wait a minute, then push.', push: true },
  closing: { text: 'Claudia is shutting down. Try again in a minute.', push: true },
  unknown_row: { text: "Claudia doesn't know a DevOps session, so the push wasn't asked." },
  network: { text: "Can't reach Claudia, so the push may not have been asked. Tap Push again: it won't be asked twice.", push: true },
  bad_sig: { text: "This window can't push. Open Claudia again with /claudia-team-setup:team-hub." },
};

export function pushError(code: string, none = false) {
  if (code === 'changed' && none) return { text: 'The board changed. Nothing is ready to push now.', push: false, err: true };
  const r = Object.hasOwn(REFUSALS, code) ? REFUSALS[code] : { text: `Couldn't ask for the push (code: ${code}). Nothing was pushed.`, push: true };
  return { text: r.text, push: !!r.push, err: !r.plain };
}

export function Push({ cards, rev, wide }: { cards: PushCard[]; rev: string; wide: boolean }) {
  const [push, setPush] = useState<Chats['push']>();
  const [asking, setAsking] = useState<{ cards: PushCard[]; rev: string }>();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [refused, setRefused] = useState<string>();
  const read = () => chats().then((c) => (setPush(c.push), c.push?.confirm || setConfirming(false)), () => setPush(undefined));
  useEffect(() => {
    const load = () => void (document.visibilityState === 'visible' && read());
    load();
    const timer = setInterval(load, 5000);
    const unlocked = () => (freshChats(), void read());
    addEventListener('pc-hub-unlocked', unlocked);
    return () => (clearInterval(timer), removeEventListener('pc-hub-unlocked', unlocked));
  }, []);

  const now = pushState(push, cards.length);
  const close = () => (setAsking(undefined), setRefused(undefined));
  const moved = refused === 'changed';
  const line = refused ? pushError(refused, rev !== asking?.rev && !cards.length) : undefined;
  const send = async () => {
    if (busy || !asking) return;
    setBusy(true);
    setRefused(undefined);
    try {
      await askPush(asking.cards.map((c) => c.n), asking.rev);
      await read();
      close();
    } catch (e) {
      if ((e as { code?: string }).code === 'confirm') (close(), setConfirming(true));
      else {
        setRefused((e as { code?: string }).code ?? 'server');
        await read();
      }
    }
    setBusy(false);
  };
  return (
    <>
      <button type="button" className="btn pc-board-push" disabled={!now.enabled} aria-busy={now.busy} onClick={() => (push?.confirm ? setConfirming(true) : setAsking({ cards, rev }))}>
        {(now.busy || now.still) && <span className={now.still ? 'pc-working-dot still' : 'pc-working-dot'} aria-hidden />}{now.label}
      </button>
      {now.note && <p className="note">{now.note}</p>}
      <Confirm open={confirming} onClose={() => setConfirming(false)} wide={wide} what="push" />
      <Sheet open={!!asking} onClose={close} title="Push to production?" variant={wide ? 'side' : 'bottom'} focusSelf>
        <ul className="pc-board-pushlist">
          {asking?.cards.map((c) => <li key={c.n}>{`#${c.n} ${c.piece}`}</li>)}
        </ul>
        <p className="note">DevOps checks them and pushes. Nothing goes live from here.</p>
        {line && <p className={line.err ? 'msg err' : 'msg'} role="alert">{line.text}</p>}
        {(!line || line.push) &&
          (moved ? (
            <button type="button" className="btn block" disabled={rev === asking?.rev} onClick={() => (setAsking({ cards, rev }), setRefused(undefined))}>Show new list</button>
          ) : (
            <button type="button" className="btn block" disabled={busy} aria-busy={busy} onClick={() => void send()}>Push</button>
          ))}
        <button type="button" className="btn ghost block" onClick={close}>{line && !line.push ? 'Close' : 'Cancel'}</button>
      </Sheet>
    </>
  );
}
