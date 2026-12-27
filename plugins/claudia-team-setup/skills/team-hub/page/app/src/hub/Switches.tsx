import { useCallback, useEffect, useId, useRef, useState, useSyncExternalStore } from 'react';
import { toast } from '../components/ui';
import { copy } from '../copy';
import { setSounds, soundsOn } from '../lib/sound';
import { askUpdate, chats, hubVersion, type Chats } from './chat';
import { Confirm, SetPassword, useConfirmed } from './Confirm';
import { popupsOn, ring, setPopups } from './Notify';

export function SwitchRows() {
  const [, redraw] = useState(0);
  const changed = () => redraw((n) => n + 1);
  const blocked = typeof Notification !== 'undefined' && Notification.permission === 'denied';
  const popups = popupsOn();
  const flipPopups = async () => {
    if (popups) setPopups(false);
    else if ((await Notification.requestPermission()) === 'granted') setPopups(true);
    changed();
  };
  const row = (words: string, on: boolean, flip: () => void, off?: boolean) => (
    <button type="button" role="switch" aria-checked={on} className="pc-switch-row" disabled={off} aria-describedby={off ? 'pc-hub-popups-why' : undefined} onClick={flip}>
      {words}
      <span className="pc-switch" aria-hidden="true" />
    </button>
  );
  return (
    <>
      {row(copy.header.sounds, soundsOn(), () => (setSounds(!soundsOn()), ring(), changed()))}
      {typeof Notification !== 'undefined' && row(copy.popups.switch, popups, () => void flipPopups(), blocked)}
      {blocked && <p className="note" id="pc-hub-popups-why">{copy.popups.blocked}</p>}
    </>
  );
}

const FAILED = "Couldn't update. Try again.";
const SILENT = 240_000;

async function updateStep({ readable, update }: Chats, from?: string) {
  if (!readable) return 'gone';
  if (!update) return from !== undefined && ((await hubVersion()) || from) !== from ? 'done' : 'gone';
  if (update.state === 'page' || (from !== undefined && update.version !== from)) return 'done';
  if (update.state === 'running' || update.state === 'updated') return 'busy';
  return update.state === 'latest' ? 'latest' : 'failed';
}

let going = false;
const watchers = new Set<() => void>();
const subscribe = (f: () => void) => (watchers.add(f), () => void watchers.delete(f));
const isGoing = () => going;
const busy = (on: boolean) => ((going = on), watchers.forEach((f) => f()));

const watch = (from: string | undefined, heard = Date.now()) =>
  void setTimeout(async () => {
    let step: Awaited<ReturnType<typeof updateStep>> = 'busy';
    try {
      step = await updateStep(await chats(), from);
      heard = Date.now();
    } catch {
      if (Date.now() - heard > SILENT) step = 'gone';
    }
    if (step === 'busy') return watch(from, heard);
    busy(false);
    if (step === 'done') toast('Claudia is updated. Reload to use it.', { label: 'Reload', run: () => location.reload() });
    else if (step === 'latest') toast('Claudia is already up to date.');
    else if (step === 'failed') toast(FAILED);
  }, 3000);

let offered = false;

export function PandaMenu() {
  const menu = useRef<HTMLDivElement>(null);
  const menuId = useId();
  const [open, setOpen] = useState(false);
  const [has, setHas] = useState<boolean>();
  const [setting, setSetting] = useState<{ change: boolean }>();
  const [sheet, setSheet] = useState(false);
  const updating = useSyncExternalStore(subscribe, isGoing, isGoing);
  const [confirming, setConfirming] = useState<'confirm' | 'pin'>();
  const closeConfirm = useCallback(() => setConfirming(undefined), []);
  useConfirmed(confirming === 'confirm', closeConfirm);
  const askConfirm = (why: 'confirm' | 'pin') => (busy(false), menu.current?.hidePopover(), setConfirming(why));
  const update = async () => {
    if (going) return;
    busy(true);
    let from: string | undefined;
    try {
      const c = await chats();
      if (c.push?.confirm) return void askConfirm('confirm');
      from = c.update?.version;
      await askUpdate();
    } catch (e) {
      const { code } = e as { code?: string };
      if (code === 'confirm' || code === 'pin') return void askConfirm(code);
      if (code === 'blocked') return void (busy(false), toast('New PIN, so Update is taking a day off 😴'));
      const state = code === 'busy' ? (await chats().catch(() => undefined))?.update?.state : undefined;
      if (state !== 'running' && state !== 'updated') return void (busy(false), toast(FAILED));
    }
    watch(from);
  };
  const show = (change: boolean) => (setSetting({ change }), setSheet(true));
  const ask = () =>
    chats().then((c) => {
      setHas(c.password);
      if (c.update?.state === 'running' && !going) (busy(true), watch(c.update.version));
      if (c.password === false && !offered) (offered = true, show(false));
    }, () => undefined);
  useEffect(() => void ask(), []);
  const place = (btn: HTMLElement) => {
    const r = btn.getBoundingClientRect();
    Object.assign(menu.current!.style, { top: `${r.bottom + 4}px`, right: `${Math.max(8, document.documentElement.clientWidth - r.right)}px` });
  };
  return (
    <>
      <button type="button" className="icon-btn pc-panda-btn" aria-label="Settings and switches" aria-expanded={open} popoverTarget={menuId} onClick={(e) => place(e.currentTarget)}>
        <span aria-hidden="true">🐼</span>
      </button>
      <div ref={menu} id={menuId} popover="auto" className="pc-room-menu" onToggle={(e) => {
        const o = e.newState === 'open';
        setOpen(o);
        if (o) (e.currentTarget.querySelector('button')?.focus(), void ask());
      }}>
        <div className="pc-menu">
          <SwitchRows />
          <button type="button" className="btn ghost block pc-hub-update" disabled={updating} aria-busy={updating} onClick={() => void update()}>{updating ? 'Updating...' : 'Update Claudia'}</button>
          {has !== undefined && (
            <button type="button" className="pc-switch-row" onClick={() => (menu.current!.hidePopover(), show(has))}>
              {has ? 'Change PIN' : 'Set PIN'}
            </button>
          )}
        </div>
      </div>
      <Confirm open={!!confirming} onClose={closeConfirm} wide={matchMedia('(min-width: 768px)').matches} what="update" />
      <SetPassword open={sheet} onClose={() => (setSheet(false), void ask())} change={!!setting?.change} />
    </>
  );
}
