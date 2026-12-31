import { useLayoutEffect, useRef } from 'react';
import { copy } from '../copy';

export function RetryButton({ onClick }: { onClick: () => void }) {
  const ref = useRef<HTMLButtonElement>(null);
  const had = useRef(new Set<Element>());
  useLayoutEffect(() => {
    const button = ref.current!;
    const area = button.closest('.pc-rail, main');
    return () => {
      if (document.activeElement !== button || !area) return;
      setTimeout(() => {
        const card = [...area.querySelectorAll('.pc-group-card')].find((c) => !had.current.has(c));
        const at = (s: string) => area.querySelector<HTMLElement>(s);
        const name = card?.querySelector<HTMLElement>('h3 a, h3 button') ?? card?.querySelector<HTMLElement>('h3');
        (name ?? at('a.pc-mine-row') ?? at('.pc-fold button') ?? at('input[type=search]') ?? at('h1, h2'))?.focus();
      });
    };
  }, []);
  return (
    <button ref={ref} type="button" className="btn ghost small" onClick={() => {
      had.current = new Set(ref.current?.closest('.pc-rail, main')?.querySelectorAll('.pc-group-card'));
      onClick();
    }}>{copy.list.rail.retry}</button>
  );
}
