import { useEffect, useRef } from 'react';
import { useNavigate } from 'react-router';
import mp3 from '../../public/notify.mp3?url&no-inline';
import { refreshDirect } from '../features/entry/Shell';
import { gapOk, soundsOn } from '../lib/sound';
import { contacts } from './api';
import { chats } from './chat';
import { door } from './link';
import Tick from './tick?worker';

let audio: HTMLAudioElement | undefined;
let last: number | null = null;
export function ring(now = Date.now()) {
  if (!soundsOn() || !gapOk(now, last)) return;
  last = now;
  audio ??= new Audio(mp3);
  audio.currentTime = 0;
  audio.play().catch(() => undefined);
}
const POPUPS = 'hub-popups';
export const popupsOn = () => {
  try {
    return door() !== 'phone' && localStorage.getItem(POPUPS) === 'on' && typeof Notification !== 'undefined' && Notification.permission === 'granted';
  } catch {
    return false;
  }
};
export const setPopups = (on: boolean) => {
  try {
    localStorage.setItem(POPUPS, on ? 'on' : 'off');
  } catch {
  }
};

export function Notify() {
  const navigate = useNavigate();
  const go = useRef(navigate);
  go.current = navigate;
  useEffect(() => {
    let speaks = false;
    let leave: (() => void) | undefined;
    const join = () => {
      if (leave) return;
      if (!navigator.locks) return void (speaks = true);
      const quit = new AbortController();
      let done: (() => void) | undefined;
      leave = () => (quit.abort(), done?.(), (speaks = false), (leave = undefined));
      navigator.locks.request('pc-hub-notify', { signal: quit.signal }, () => new Promise<void>((end) => ((done = end), (speaks = !quit.signal.aborted)))).catch(() => undefined);
    };
    let seen: Set<string> | undefined;
    const look = async () => {
      const got = await chats().catch(() => undefined);
      if (!got) return;
      if (!got.readable) return void leave?.();
      join();
      const added = Object.entries(got.convs).flatMap(([row, conv]) => conv.filter((m) => !seen?.has(m.id)).map((m) => ({ row, id: m.id, from: m.from })));
      const first = !seen;
      seen ??= new Set();
      for (const m of added) seen.add(m.id);
      if (!first && added.length) refreshDirect();
      const fresh = added.filter((m) => m.from === 'them');
      if (first || !speaks || !fresh.length) return;
      ring();
      if (!document.hidden || !popupsOn()) return;
      const all = await contacts().catch(() => []);
      for (const m of fresh) {
        const who = all.find((c) => c.key === m.row);
        if (!who) continue;
        const popup = new Notification(who.other.handle!, { body: 'Sent you a message.', tag: m.id });
        popup.onclick = () => (window.focus(), popup.close(), go.current(`/dm/${who.id}`));
      }
    };
    void look();
    const tick = new Tick();
    tick.onmessage = () => void look();
    return () => (tick.terminate(), leave?.());
  }, []);
  return null;
}
