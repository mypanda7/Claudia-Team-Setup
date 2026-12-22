import { useEffect, useRef, type PointerEvent, type ReactNode } from 'react';

export function Scroller({ children }: { children: ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  const thumb = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = box.current!;
    const bar = thumb.current!;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const size = () => {
      const { scrollHeight: all, clientHeight: seen, scrollTop: at } = el;
      bar.hidden = all <= seen;
      if (bar.hidden) return;
      const tall = Math.max(32, (seen * seen) / all);
      bar.style.height = `${tall}px`;
      bar.style.top = `${el.offsetTop + ((seen - tall) * at) / (all - seen)}px`;
    };
    const scrolled = () => {
      size();
      bar.classList.add('on');
      clearTimeout(timer);
      timer = setTimeout(() => bar.classList.remove('on'), 800);
    };
    el.addEventListener('scroll', scrolled, { passive: true });
    const resized = new ResizeObserver(size);
    resized.observe(el);
    const changed = new MutationObserver(size);
    changed.observe(el, { childList: true, subtree: true });
    size();
    return () => {
      el.removeEventListener('scroll', scrolled);
      resized.disconnect();
      changed.disconnect();
      clearTimeout(timer);
    };
  }, []);
  const drag = (e: PointerEvent<HTMLDivElement>) => {
    const el = box.current!;
    const bar = e.currentTarget;
    const from = e.clientY;
    const start = el.scrollTop;
    const per = (el.scrollHeight - el.clientHeight) / (el.clientHeight - bar.offsetHeight || 1);
    const move = (m: globalThis.PointerEvent) => void (el.scrollTop = start + (m.clientY - from) * per);
    bar.setPointerCapture(e.pointerId);
    bar.addEventListener('pointermove', move);
    bar.addEventListener('lostpointercapture', () => bar.removeEventListener('pointermove', move), { once: true });
    e.preventDefault();
  };
  return (
    <>
      <div ref={box} className="pc-board-cards">{children}</div>
      <div ref={thumb} className="pc-board-thumb" aria-hidden="true" onPointerDown={drag} />
    </>
  );
}
