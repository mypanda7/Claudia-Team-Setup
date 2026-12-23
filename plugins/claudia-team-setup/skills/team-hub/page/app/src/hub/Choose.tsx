import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react';

export interface Entry { value: string; label: string; count: number;   short?: string }

export function Choose({ label, entries, value, onPick }: { label: string; entries: Entry[]; value: string; onPick: (value: string) => void }) {
  const [open, setOpen] = useState(false);
  const [at, setAt] = useState(0);
  const button = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const id = useId();
  const now = Math.max(0, entries.findIndex((e) => e.value === value));
  const shown = entries[now]!;
  useEffect(() => void (open && list.current?.focus()), [open]);
  const close = () => (setOpen(false), button.current?.focus());
  const choose = (i: number) => (onPick(entries[i]!.value), close());
  const key = (e: KeyboardEvent) => {
    const to = e.key === 'ArrowDown' ? (at + 1) % entries.length : e.key === 'ArrowUp' ? (at + entries.length - 1) % entries.length : e.key === 'Home' ? 0 : e.key === 'End' ? entries.length - 1 : -1;
    if (to >= 0) (e.preventDefault(), setAt(to));
    else if (e.key === 'Enter') (e.preventDefault(), choose(at));
    else if (e.key === 'Escape') (e.preventDefault(), close());
    else if (e.key === 'Tab') setOpen(false);
  };
  return (
    <div className="pc-choose">
      <button ref={button} type="button" className="pc-choose-btn" data-chosen={now > 0 || undefined} aria-haspopup="listbox" aria-expanded={open} aria-label={`${label}: ${shown.short ?? `${shown.label} · ${shown.count}`}`}
        onClick={() => (setAt(now), setOpen(!open))}>
        <span>{shown.short ?? `${shown.label} · ${shown.count}`}</span>
        <span aria-hidden="true">{open ? '▴' : '▾'}</span>
      </button>
      {open && (
        <ul ref={list} className="pc-choose-list" role="listbox" tabIndex={-1} aria-label={label} aria-activedescendant={`${id}-${at}`} onKeyDown={key}
          onBlur={(e) => void (e.relatedTarget !== button.current && !list.current?.contains(e.relatedTarget as Node | null) && setOpen(false))}>
          {entries.map((e, i) => (
            <li key={e.value} id={`${id}-${i}`} role="option" aria-selected={e.value === value} data-active={i === at || undefined} onMouseDown={(ev) => ev.preventDefault()} onClick={() => choose(i)}>
              <span>{e.label}</span>
              <span>{e.count}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
