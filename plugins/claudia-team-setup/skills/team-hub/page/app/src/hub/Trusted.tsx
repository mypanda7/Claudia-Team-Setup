import { useCallback, useEffect, useRef, useState, useSyncExternalStore, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router';
import { BackIcon } from '../components/icons';
import { Loading } from '../components/Loading';
import { FormField, PasswordField, RetryButton, Sheet, toast } from '../components/ui';
import { useGiveUp } from '../components/useGiveUp';
import { copy } from '../copy';
import { RemoveSheet } from '../components/RemoveSheet';
import { chats, freshChats, phoneList, phoneOp, type Chats, type PhoneEvent, type PhoneList, type PhoneOp } from './chat';
import { focusControl, focusWhenThere } from './focusBack';

let phones: Chats['phones'];
const watchers = new Set<() => void>();
const subscribe = (f: () => void) => (watchers.add(f), () => void watchers.delete(f));
const told = () => phones;
export const usePhones = () => useSyncExternalStore(subscribe, told, told);

const TOLD: Record<PhoneEvent['kind'], (name: string) => string> = {
  in: (name) => `${name} is in. 🎉`,
  wrong: (name) => `Wrong PIN tried on ${name}.`,
  locked: (name) => `${name}'s PIN is locked.`,
};
const LAST = 'hub-phone-event';
let last: string | null = null;
const mine = new Set<string>();
const lines: string[] = [];
let until = 0;
function sayNext() {
  const sheet = document.querySelector('.pc-sheet-backdrop');
  const up = document.querySelector<HTMLElement>('.pc-toast');
  if (until && Date.now() >= until) (lines.shift(), (until = 0));
  else if (until && sheet && up?.textContent?.startsWith(lines[0]!)) ((up.style.visibility = 'hidden'), (until = 0));
  if (!until && lines.length && !sheet && !up && document.visibilityState === 'visible') (toast(lines[0]!), (until = Date.now() + 4200));
  if (lines.length) setTimeout(sayNext, 100);
}

function tell(events: PhoneEvent[]) {
  try {
    last = localStorage.getItem(LAST);
  } catch {
  }
  const was = last;
  last = String(events.at(-1)?.id ?? '');
  if (last === was) return;
  try {
    localStorage.setItem(LAST, last);
  } catch {
  }
  if (was === null) return;
  const fresh = events.slice(events.findIndex((e) => String(e.id) === was) + 1).filter((e) => TOLD[e.kind] && !(e.kind === 'in' && mine.delete(e.name)));
  if (onPhone()) {
    const resting = !lines.length;
    for (const e of fresh) if (!lines.includes(TOLD[e.kind](e.name))) lines.push(TOLD[e.kind](e.name));
    return void (resting && lines.length && sayNext());
  }
  fresh.forEach((e, i) => setTimeout(() => toast(TOLD[e.kind](e.name)), i * 4200));
}

async function look() {
  const got = (await chats()).phones;
  phones = got;
  watchers.forEach((f) => f());
  if (got && document.visibilityState === 'visible') tell(got.events);
}

function poll(load: () => unknown) {
  const seen = () => void (document.visibilityState === 'visible' && load());
  const now = () => (freshChats(), load());
  void load();
  const timer = setInterval(seen, 5000);
  document.addEventListener('visibilitychange', seen);
  addEventListener('pc-hub-unlocked', now);
  return () => (clearInterval(timer), document.removeEventListener('visibilitychange', seen), removeEventListener('pc-hub-unlocked', now));
}

export function PhoneNews() {
  useEffect(() => poll(() => look().catch(() => undefined)), []);
  return null;
}

const onPhone = () => document.documentElement.dataset.door === 'phone';
const inBrowser = () => !(navigator as { standalone?: boolean }).standalone && !matchMedia('(display-mode: standalone)').matches;

const lastUsed = (at: string) => `last used ${new Date(at).getDate()} ${new Date(at).toLocaleString('en-US', { month: 'short' })}`;
const asked = (at: string) => `Asked ${Math.max(1, Math.round((Date.now() - Date.parse(at)) / 60_000))} min ago`;
const list = (names: string[]) => new Intl.ListFormat('en-GB', { type: 'conjunction' }).format(names);

const FAILED = "Couldn't do that. Try again.";
const SHORT = 'Give it a short name.';
const STOPS: Record<string, string> = {
  locked: "Too many wrong PINs on this phone. Approve on your computer. You can unlock this phone's PIN there too.",
  no_pin: "Can't check a PIN from here right now. Approve on your computer.",
  gone: "That request isn't waiting anymore.",
};

interface Pressed { op: 'approve' | 'block' | 'rename' | 'unlock' | 'remove'; id: string; name: string; self?: boolean; also?: string }

export function Trusted({ back }: { back: string }) {
  const navigate = useNavigate();
  const [all, setAll] = useState<PhoneList>();
  const [down, setDown] = useState(false);
  const [sheet, setSheet] = useState<Pressed>();
  const [value, setValue] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [stop, setStop] = useState<string>();
  const [busy, setBusy] = useState<string>();
  const [switchError, setSwitchError] = useState(false);
  const reads = useRef(0);
  const turn = useRef(0);

  const load = useCallback(async () => {
    const read = ++reads.current;
    const leave = () => void navigate({ hash: '' }, { replace: true });
    try {
      await look();
      if (!phones) return leave();
      const got = await phoneList();
      if (read === reads.current) (setAll(got), setDown(false));
    } catch (e) {
      if ((e as { status?: number }).status === 403) return leave();
      if (read === reads.current) setDown(true);
    }
  }, [navigate]);
  useEffect(() => poll(load), [load]);
  const late = useGiveUp(!all);

  useEffect(() => void (sheet?.also && document.getElementById('hub-cancel')?.focus()), [sheet]);

  const open = (next?: Pressed, stopped?: string) => {
    turn.current++;
    setSheet(next);
    setValue(next?.op === 'rename' ? next.name : '');
    setError(null);
    setStop(stopped);
    setBusy(undefined);
  };
  const toHeading = () => focusWhenThere(() => (document.activeElement === document.body ? document.querySelector<HTMLElement>('main h1') : null));
  const close = () => (open(), toHeading());

  const send = async (op: PhoneOp, button: string, words: (got: { removed?: number }) => string) => {
    if (busy) return;
    const now = turn.current;
    const name = sheet!.name;
    setBusy(button);
    setError(null);
    if (op.op === 'approve') (mine.add(name), setValue(''));
    try {
      const got = await phoneOp(op);
      await load();
      if (now === turn.current) open();
      toast(words(got));
      toHeading();
    } catch (e) {
      if (now !== turn.current) return;
      setBusy(undefined);
      const { code = '' } = e as { code?: string };
      if (code === 'confirm') return close();
      if (op.op === 'approve' && STOPS[code]) return (setStop(STOPS[code]), void load());
      setError(op.op === 'approve' && code === 'wrong' ? "That PIN didn't match. Try again." : code === 'name' ? SHORT : FAILED);
      document.getElementById('hub-device')?.focus();
    } finally {
      mine.delete(name);
    }
  };
  const flip = async () => {
    if (busy || !all) return;
    setBusy('switch');
    setSwitchError(false);
    try {
      await phoneOp({ op: 'switch', on: !all.accept.on });
      await load();
    } catch {
      setSwitchError(true);
    }
    setBusy((was) => (was === 'switch' ? undefined : was));
  };

  const phone = onPhone();
  const lockedHere = phone && all?.trusted.some((d) => d.self && d.locked);
  const button = (words: string, pressed: Pressed, look = 'btn ghost', stopped?: string) => (
    <button type="button" className={look} aria-describedby={`device-${pressed.id}`} onClick={() => open(pressed, stopped)}>{words}</button>
  );
  const cancel = <button type="button" id="hub-cancel" className="btn ghost block" onClick={close}>Cancel</button>;
  const submit = (words: string) => <button type="submit" className="btn block" disabled={!!busy} aria-busy={!!busy}>{words}</button>;
  const remove = (also?: true) =>
    void send({ op: 'remove', id: sheet!.id, ...(also && { also }) }, also ? 'all' : 'one', ({ removed = 1 }) => (also && removed > 1 ? `${sheet!.name} and ${removed - 1} more removed.` : `${sheet!.name} removed.`));

  return (
    <div className="pc-trusted">
      <div className="row">
        <Link className="icon-btn" to={back} aria-label="Back" onClick={() => focusControl('.pc-panda-btn')}><BackIcon size={20} /></Link>
        <h1 tabIndex={-1}>Trusted devices</h1>
      </div>
      <p className="note">These devices can open Claudia from anywhere and do everything you can do here. Keep the list short.</p>
      {(down || late) && (
        <div className="pc-banner row spread wrap-row" role="alert">
          <span>{copy.chat.reconnecting}</span>
          {!document.documentElement.hasAttribute('data-hub-off') && <RetryButton onClick={() => void load()} />}
        </div>
      )}
      {!all && !down && <Loading mid />}
      {all && (
        <>
          {!phone ? (
            <section className="card">
              <button type="button" role="switch" aria-checked={all.accept.on} aria-busy={busy === 'switch'} aria-describedby="hub-accept-note" className="pc-switch-row" onClick={() => void flip()}>
                Accept new devices
                <span className="pc-switch" aria-hidden="true" />
              </button>
              <p className="note" id="hub-accept-note">Switch it on while you add a device. It switches itself off again once the device is in.</p>
              {switchError && <p className="msg err" role="alert">{FAILED}</p>}
            </section>
          ) : !all.accept.on && <p className="note">New devices can only ask while this is switched on at your computer.</p>}
          {all.waiting.length > 0 && (
            <>
              <h2 className="note">Asking to join</h2>
              <ul className="pc-devices">
                {all.waiting.map((d) => (
                  <li key={d.id} className="card">
                    <div>
                      <div className="pc-device-name" id={`device-${d.id}`}>{d.name}</div>
                      <div className="note">{asked(d.at)}</div>
                    </div>
                    <div className="pc-device-acts">
                      {button('Approve', { op: 'approve', id: d.id, name: d.name }, 'btn', lockedHere ? STOPS.locked : undefined)}
                      {button('Block', { op: 'block', id: d.id, name: d.name }, 'btn ghost pc-danger')}
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}
          {all.trusted.length > 0 && (
            <>
              <h2 className="note">Trusted</h2>
              <ul className="pc-devices">
                {all.trusted.map((d) => (
                  <li key={d.id} className="card">
                    <div>
                      <div className="pc-device-name">
                        <span id={`device-${d.id}`}>{d.name}</span>
                        {d.self && <span className="pill">This device</span>}
                        {!phone && d.locked && <span className="pill pc-danger">PIN locked</span>}
                      </div>
                      <div className="note">{lastUsed(d.last)}</div>
                    </div>
                    <div className="pc-device-acts">
                      {button('Rename', { op: 'rename', id: d.id, name: d.name })}
                      {!phone && d.locked && button('Unlock PIN', { op: 'unlock', id: d.id, name: d.name })}
                      {button('Remove', { op: 'remove', id: d.id, name: d.name, self: d.self, also: list(all.trusted.filter((x) => d.let?.includes(x.id)).map((x) => x.name)) }, 'btn ghost pc-danger')}
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}
          {!all.waiting.length && !all.trusted.length && (
            <p>{'No trusted devices yet. Switch on "Accept new devices", open your Claudia address on your phone and tap "Ask to join".'}</p>
          )}
          {phone && all.push && /iPhone/.test(navigator.userAgent) && inBrowser() && (
            <p className="note">{'Want pings? Tap Share, then "Add to Home Screen", and open Claudia from there.'}</p>
          )}
        </>
      )}
      {sheet?.op === 'approve' && (
        <Sheet key={stop ? 'stop' : 'pin'} open onClose={close} title="Let this device in?">
          {stop ? (
            <>
              <p>{stop}</p>
              <button type="button" className="btn ghost block" onClick={close}>Close</button>
            </>
          ) : (
            <>
              <p>{sheet.name} will be able to do everything you can do here, until you remove it.</p>
              <form onSubmit={(e: FormEvent) => (e.preventDefault(), void send({ op: 'approve', id: sheet.id, pin: value }, 'approve', () => TOLD.in(sheet.name)))}>
                <PasswordField id="hub-device" label="PIN" pin={4} value={value} onChange={setValue} isNew={false} error={error} />
                {submit('Approve')}
              </form>
              {cancel}
            </>
          )}
        </Sheet>
      )}
      {sheet?.op === 'rename' && (
        <Sheet open onClose={close} title="Name this device">
          <p>Claudia named it from its browser. Call it whatever helps you spot it.</p>
          <form noValidate onSubmit={(e: FormEvent) => {
            e.preventDefault();
            const name = value.trim();
            if (!name || [...name].length > 40) return (setError(SHORT), document.getElementById('hub-device')?.focus());
            void send({ op: 'rename', id: sheet.id, name }, 'rename', () => 'Renamed.');
          }}>
            <FormField id="hub-device" label="Name" error={error}>
              <input id="hub-device" value={value} autoComplete="off" onChange={(e) => setValue(e.target.value)} aria-invalid={!!error} aria-describedby="hub-device-err" />
            </FormField>
            {submit('Save')}
          </form>
          {cancel}
        </Sheet>
      )}
      {sheet?.op === 'block' && (
        <RemoveSheet title="Block this request?" text="It gets a no, and that browser can't ask again." label="Block" danger error={error} busy={!!busy} onCancel={close}
          onConfirm={() => void send({ op: 'block', id: sheet.id }, 'block', () => 'Blocked.')} />
      )}
      {sheet?.op === 'unlock' && (
        <RemoveSheet title="Unlock this phone's PIN?" text="It can approve devices with your PIN again." label="Unlock" error={error} busy={!!busy} onCancel={close}
          onConfirm={() => void send({ op: 'unlock', id: sheet.id }, 'unlock', () => 'PIN unlocked.')} />
      )}
      {sheet?.op === 'remove' && !sheet.also && (
        <RemoveSheet title={removeTitle(sheet)} text={removeText(sheet)} label="Remove" danger error={error} busy={!!busy} onCancel={close} onConfirm={() => remove()} />
      )}
      {sheet?.op === 'remove' && sheet.also && (
        <Sheet open onClose={close} title={removeTitle(sheet)}>
          <p>{removeText(sheet)}</p>
          <p>{sheet.name} let {sheet.also} in. Remove them too?</p>
          <div className="stack">
            <button type="button" className="btn ghost pc-danger block" aria-busy={busy === 'all'} onClick={() => remove(true)}>Remove all</button>
            <button type="button" className="btn ghost block" aria-busy={busy === 'one'} onClick={() => remove()}>Just {sheet.name}</button>
            {cancel}
          </div>
          {error && <p className="msg err" role="status">{error}</p>}
        </Sheet>
      )}
    </div>
  );
}

const removeTitle = (d: Pressed) => (d.self ? 'Remove this device?' : `Remove ${d.name}?`);
const removeText = (d: Pressed) => (d.self ? "You'll be signed out here right away." : "It's signed out right away. To come back it has to ask again.");
