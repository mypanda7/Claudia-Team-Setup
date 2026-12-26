import type { ChatEvent } from '@app/shared';

export const GAP_MS = 3000;
const KEY = 'pc-sounds';

export const gapOk = (now: number, last: number | null): boolean => last == null || now - last >= GAP_MS;

export const othersActivity = (events: Pick<ChatEvent, 'from'>[]): boolean => events.some((e) => e.from === 'other');

export function directStep<T extends { id: number; unread: boolean; lastAt: string; support?: { admin?: true } }>(before: T[], got: T[] | null, primed: boolean, listening: boolean, openId: number | null = null, since?: string) {
  if (!got) return { list: before, chime: false, fresh: [] as number[], primed: false };
  const old = (d: T) => d.support?.admin && (!since || Date.parse(d.lastAt) < Date.parse(since) - 3000);
  const fresh = primed ? got.filter((d) => d.id !== openId && d.unread && !old(d) && !before.some((b) => b.id === d.id && b.unread && b.lastAt === d.lastAt)).map((d) => d.id) : [];
  return { list: got, chime: fresh.length > 0, fresh, primed: listening };
}

export function soundsOn(): boolean {
  try {
    return localStorage.getItem(KEY) !== 'off';
  } catch {
    return true;
  }
}

let audio: HTMLAudioElement | null = null;
let last: number | null = null;
function play() {
  if (__HUB__) return;
  audio ??= new Audio(`${import.meta.env.BASE_URL}notify.mp3`);
  audio.currentTime = 0;
  audio.play().catch(() => undefined);
}

export function chime() {
  const now = Date.now();
  if (!soundsOn() || !gapOk(now, last)) return;
  last = now;
  play();
}

export function setSounds(on: boolean) {
  try {
    localStorage.setItem(KEY, on ? 'on' : 'off');
  } catch {
  }
  if (on) {
    last = Date.now();
    play();
  }
}
