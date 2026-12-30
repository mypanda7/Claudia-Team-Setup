import { nearest } from './readers.ts';

export function holdRead(el: HTMLElement, open: (id: number, pic: HTMLElement) => void): () => void {
  let timer: ReturnType<typeof setTimeout> | undefined;
  let start: HTMLElement | null = null;
  let on: HTMLElement | null = null;
  let held = false;
  const holds = new WeakSet<EventTarget>();
  let x = 0;
  let y = 0;
  const take = (pic: HTMLElement) => {
    if (pic === on) return;
    on?.removeAttribute('data-held');
    on = pic;
    pic.setAttribute('data-held', '');
    open(Number(pic.dataset.id), pic);
  };
  let landed: EventTarget | null = null;
  const hold = () => {
    clearTimeout(timer);
    if (!start || start.isConnected === false) return;
    held = true;
    holds.add(landed!);
    take(start);
  };
  const end = () => {
    clearTimeout(timer);
    on?.removeAttribute('data-held');
    start = on = null;
    held = false;
  };
  const follow = () => [['touchmove', move as EventListener], ['touchend', up], ['touchcancel', over]] as const;
  const down = (e: TouchEvent) => {
    end();
    start = e.touches.length === 1 ? (e.target as Element).closest<HTMLElement>('button.pc-read-pic') : null;
    if (!start) return;
    landed = e.target;
    follow().forEach(([type, f]) => e.target!.addEventListener(type, f, { passive: false }));
    x = e.touches[0]!.clientX;
    y = e.touches[0]!.clientY;
    const chip = el.querySelector('.pc-read-more');
    if (chip && x > chip.getBoundingClientRect().left + 8) return void (start = null);
    timer = setTimeout(hold, 400);
  };
  const move = (e: TouchEvent) => {
    const t = e.touches[0]!;
    if (!held) {
      if (Math.hypot(t.clientX - x, t.clientY - y) > 10) end();
      return;
    }
    if (e.cancelable) e.preventDefault();
    const r = el.getBoundingClientRect();
    if (t.clientX < r.left || t.clientX > r.right || t.clientY < r.top || t.clientY > r.bottom) return;
    const pics = [...el.querySelectorAll<HTMLElement>('button.pc-read-pic')];
    take(pics[nearest(pics.map((p) => p.getBoundingClientRect()).map((b) => b.left + b.width / 2), t.clientX)]!);
  };
  const over = (e: Event) => {
    follow().forEach(([type, f]) => e.target!.removeEventListener(type, f));
    holds.delete(e.target!);
    end();
  };
  const up = (e: Event) => {
    if ((holds.delete(e.target!) || (e.target as Node).isConnected === false) && e.cancelable) e.preventDefault();
    over(e);
  };
  const menu = (e: Event) => {
    if (!start) return;
    e.preventDefault();
    if (!held) hold();
  };
  const rowOn: [string, EventListener][] = [['touchstart', down as EventListener], ['touchmove', move as EventListener], ['contextmenu', menu]];
  rowOn.forEach(([type, f]) => el.addEventListener(type, f, { passive: false }));
  return () => {
    clearTimeout(timer);
    rowOn.forEach(([type, f]) => el.removeEventListener(type, f));
  };
}
