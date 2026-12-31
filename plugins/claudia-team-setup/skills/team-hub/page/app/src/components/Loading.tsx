import { createElement, useLayoutEffect, useRef, useState, type CSSProperties, type ImgHTMLAttributes } from 'react';
import { copy } from '../copy';
import { fadeOut } from './fadeOut';
import { RetryButton } from './RetryButton';
import { GIVE_UP_MS } from './useGiveUp';
import './loading.css';

export function Loading({ size = 84, over, full, mid, quiet, again, stay }: { size?: number; over?: boolean; full?: boolean; mid?: boolean; quiet?: boolean; again?: () => unknown; stay?: boolean }) {
  const word = copy.app.loading;
  const el = useRef<HTMLSpanElement>(null);
  const [gaveUp, setGaveUp] = useState(false);
  useLayoutEffect(() => {
    if (gaveUp || stay) return;
    const node = el.current!;
    const late = setTimeout(() => (fadeOut(node), setGaveUp(true)), GIVE_UP_MS);
    return () => (clearTimeout(late), fadeOut(node));
  }, [gaveUp, stay]);
  const place = `${over ? ' over' : ''}${full ? ' full' : ''}${mid ? ' mid' : ''}`;
  if (gaveUp)
    return again ? (
      <span className={`pc-late${place}`}>
        <span role="status">{copy.app.slow}</span>
        <RetryButton onClick={() => (setGaveUp(false), void again())} />
      </span>
    ) : null;
  return (
    <span ref={el} className={`pc-loading${place}`} style={{ '--size': `${size}px` } as CSSProperties} role={quiet ? undefined : 'status'} aria-hidden={quiet || undefined}>
      <span className="pc-loading-ring" aria-hidden="true">
        { }
        <svg viewBox="-1 6 102 102">
          <circle cx="22" cy="35" r="14" fill="#211C25" />
          <circle cx="78" cy="35" r="14" fill="#211C25" />
          <ellipse cx="50" cy="68" rx="42" ry="39" fill="#F8FFF0" />
          <ellipse cx="31" cy="61" rx="11.5" ry="14" fill="#211C25" transform="rotate(35 31 61)" />
          <ellipse cx="69" cy="61" rx="11.5" ry="14" fill="#211C25" transform="rotate(-35 69 61)" />
          <path d="M27 64 Q33 55 39 64" fill="none" stroke="#F8FFF0" strokeWidth="4" strokeLinecap="round" />
          <path d="M61 64 Q67 55 73 64" fill="none" stroke="#F8FFF0" strokeWidth="4" strokeLinecap="round" />
          <ellipse cx="21" cy="76" rx="6" ry="3.5" fill="#FF9DAE" />
          <ellipse cx="79" cy="76" rx="6" ry="3.5" fill="#FF9DAE" />
          <ellipse cx="50" cy="71.5" rx="4" ry="2.8" fill="#211C25" />
          <path d="M41 77 Q50 79.5 59 77 Q57.5 90 50 90 Q42.5 90 41 77 Z" fill="#211C25" stroke="#211C25" strokeWidth="2" strokeLinejoin="round" />
          <path d="M44.8 85.8 Q50 81 55.2 85.8 Q53.3 89.3 50 89.3 Q46.7 89.3 44.8 85.8 Z" fill="#FF9DAE" />
          <ellipse cx="22" cy="99" rx="13" ry="10" fill="#211C25" />
          <ellipse cx="78" cy="99" rx="13" ry="10" fill="#211C25" />
        </svg>
        <i />
      </span>
      {size === 56 && !quiet && (
        <span className="pc-loading-text" aria-hidden="true">
          <span className="a">{word.slice(0, 4)}</span>
          <span className="z">{word.slice(4)}<i>.</i><i>.</i><i>.</i></span>
        </span>
      )}
      {!quiet && <span className="visually-hidden">{word}</span>}
    </span>
  );
}

export function Pic({ size = 56, src, boxed, onError, ...img }: ImgHTMLAttributes<HTMLImageElement> & { src: string; size?: number; boxed?: boolean }) {
  const [done, setDone] = useState<string>();
  const wait = done !== src;
  const body = (
    <>
      <img
        src={src}
        {...img}
        onLoad={() => setDone(src)}
        onError={(e) => {
          const was = e.currentTarget.getAttribute('src');
          onError?.(e);
          if (e.currentTarget.getAttribute('src') === was) setDone(src);
        }}
      />
      {wait && <Loading over size={size} />}
    </>
  );
  return boxed ? createElement('pc-pic', { 'data-wait': wait ? '' : undefined, 'aria-hidden': img['aria-hidden'] }, body) : body;
}
