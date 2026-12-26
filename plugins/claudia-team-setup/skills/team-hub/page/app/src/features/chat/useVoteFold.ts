import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react';

const KEEPS_OPEN = '#vote-card, #edit-card, .pc-vote-strip, .pc-sheet-backdrop, .pc-starpop-card, dialog';

export function useVoteFold(key: string | null, list: RefObject<HTMLDivElement | null>, stick: RefObject<boolean>) {
  const [foldedKey, setFoldedKey] = useState<string | null>(null);
  const folded = key != null && foldedKey === key;
  const opening = useRef(false);
  const card = () => list.current?.querySelector<HTMLElement>('#vote-card') ?? list.current?.querySelector<HTMLElement>('#edit-card') ?? null;

  useEffect(() => {
    if (key && !stick.current) setFoldedKey(key);
  }, [key, stick]);

  useEffect(() => {
    if (!key || folded) return;
    const outside = (t: EventTarget | null) => t instanceof Element && !t.closest(KEEPS_OPEN);
    const onClick = (e: Event) => {
      if (outside(e.target)) setTimeout(() => setFoldedKey(key));
    };
    const onKeyUp = (e: KeyboardEvent) => {
      if (e.key === 'Tab' && outside(document.activeElement)) setFoldedKey(key);
    };
    document.addEventListener('click', onClick, true);
    document.addEventListener('keyup', onKeyUp);
    return () => {
      document.removeEventListener('click', onClick, true);
      document.removeEventListener('keyup', onKeyUp);
    };
  }, [key, folded]);

  useLayoutEffect(() => {
    if (folded || !opening.current) return;
    opening.current = false;
    const c = card();
    c?.scrollIntoView({ block: 'nearest' });
    c?.focus({ preventScroll: true });
  }, [folded]);

  return {
    folded,
    open: () => {
      opening.current = true;
      setFoldedKey(null);
    },
    onScroll: () => {
      const box = list.current?.getBoundingClientRect();
      const c = card()?.getBoundingClientRect();
      if (key && !folded && !stick.current && box && c && (c.top >= box.bottom || c.bottom <= box.top)) setFoldedKey(key);
    },
  };
}
