import { useEffect, useId, useRef, useState } from 'react';
import { copy } from '../copy';
import { setSounds, soundsOn } from '../lib/sound';
import { chats } from './chat';
import { SetPassword } from './Confirm';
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

let offered = false;

export function PandaMenu() {
  const menu = useRef<HTMLDivElement>(null);
  const menuId = useId();
  const [open, setOpen] = useState(false);
  const [has, setHas] = useState<boolean>();
  const [setting, setSetting] = useState<{ change: boolean }>();
  const [sheet, setSheet] = useState(false);
  const show = (change: boolean) => (setSetting({ change }), setSheet(true));
  const ask = () =>
    chats().then((c) => {
      setHas(c.password);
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
          {has !== undefined && (
            <button type="button" className="pc-switch-row" onClick={() => (menu.current!.hidePopover(), show(has))}>
              {has ? 'Change PIN' : 'Set PIN'}
            </button>
          )}
        </div>
      </div>
      <SetPassword open={sheet} onClose={() => (setSheet(false), void ask())} change={!!setting?.change} />
    </>
  );
}
