import { useLayoutEffect, useRef } from 'react';

export function useHeaderVar() {
  const box = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const root = box.current;
    if (!root) return;
    let seen: Element | null = null;
    const ro = new ResizeObserver(() => seen && root.style.setProperty('--hdr', `${(seen as HTMLElement).offsetHeight}px`));
    const look = () => {
      const h = root.querySelector('.pc-chat-header');
      if (h === seen) return;
      if (seen) ro.unobserve(seen);
      seen = h;
      if (h) ro.observe(h);
    };
    look();
    const mo = new MutationObserver(look);
    mo.observe(root, { childList: true });
    return () => (ro.disconnect(), mo.disconnect());
  }, []);
  return box;
}
