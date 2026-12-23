import { useEffect, useRef, useState } from 'react';
import { Asking, FlagPill, boardRow, colName, flagOf, nextOf, pill, tagsOf, type Row } from './Board';

const assigned = (r: Row) => /Assigned:\s*([^|]+?)\s*(?:\.|$)/.exec(r.next ?? '')?.[1];

const when = (at: string) => new Date(at).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

export function CardHover() {
  const [shown, setShown] = useState<{ row: Row; rect: DOMRect; held: boolean; at?: { x: number; y: number } }>();
  const ref = useRef<HTMLDivElement>(null);
  const dismiss = useRef(() => {});
  useEffect(() => {
    let opening: number | undefined;
    let closing: number | undefined;
    let holding: number | undefined;
    let over: Element | null = null;
    let next: Element | null = null;
    let mx = 0;
    let my = 0;
    let held = false;
    let x = 0;
    let y = 0;
    const lift = () => clearTimeout(holding);
    const close = () => (clearTimeout(opening), clearTimeout(closing), lift(), (over = next = null), (held = false), setShown(undefined));
    dismiss.current = close;
    const cardAt = (e: Event) => (e.target as Element).closest?.('.pc-board-open[data-card]') ?? null;
    const inside = (e: Event) => Boolean(ref.current?.contains(e.target as Node));
    const show = (el: Element, byHold: boolean, at?: { x: number; y: number }) => {
      const row = el.isConnected ? boardRow((el as HTMLElement).dataset.card!) : undefined;
      held = byHold;
      over = el;
      if (row) setShown({ row, rect: el.getBoundingClientRect(), held: byHold, at });
    };
    const move = (e: PointerEvent) => {
      if (Math.hypot(e.clientX - x, e.clientY - y) > 10) lift();
      if (e.pointerType === 'mouse') (mx = e.clientX), (my = e.clientY);
      if (e.type !== 'pointerover' || e.pointerType !== 'mouse' || held) return;
      const el = cardAt(e);
      if (inside(e) || (el && el === over)) return void (clearTimeout(closing), clearTimeout(opening), (next = null));
      if (el && el === next) return;
      clearTimeout(opening);
      clearTimeout(closing);
      next = el;
      if (over) closing = window.setTimeout(() => ((over = null), setShown(undefined)), 200);
      if (el) opening = window.setTimeout(() => (clearTimeout(closing), (next = null), show(el, false, { x: mx, y: my })), 300);
    };
    let lifted = false;
    const down = (e: PointerEvent) => {
      lift();
      lifted = false;
      if (!inside(e)) close();
      const el = cardAt(e);
      if (e.pointerType !== 'touch' || !e.isPrimary || !el) return;
      x = e.clientX;
      y = e.clientY;
      holding = window.setTimeout(() => ((lifted = true), show(el, true)), 400);
    };
    const click = (e: MouseEvent) => {
      if (lifted) (e.preventDefault(), e.stopImmediatePropagation(), (lifted = false));
      else if (cardAt(e)) close();
    };
    const menu = (e: Event) => void (lifted && e.preventDefault());
    const focus = (e: FocusEvent) => {
      const el = cardAt(e);
      if (el?.matches(':focus-visible')) show(el, false);
    };
    const blur = (e: FocusEvent) => void (cardAt(e) && !held && !ref.current?.contains(e.relatedTarget as Node) && close());
    const esc = (e: KeyboardEvent) => void (e.key === 'Escape' && ref.current?.matches(':popover-open') && (e.preventDefault(), close()));
    const scroll = (e: Event) => void (!inside(e) && close());
    const on = [['pointerover', move], ['pointermove', move], ['pointerdown', down], ['pointerup', lift], ['pointercancel', lift], ['dragstart', close], ['click', click], ['contextmenu', menu], ['focusin', focus], ['focusout', blur], ['keydown', esc], ['scroll', scroll]] as [string, EventListener][];
    on.forEach(([type, f]) => document.addEventListener(type, f, true));
    addEventListener('popstate', close);
    return () => {
      close();
      on.forEach(([type, f]) => document.removeEventListener(type, f, true));
      removeEventListener('popstate', close);
    };
  }, []);
  useEffect(() => {
    const el = ref.current;
    if (!el || !shown) return;
    if (!el.matches(':popover-open')) el.showPopover?.();
    if (shown.held) return;
    const edge = document.querySelector('.pc-card-side')?.getBoundingClientRect().left ?? innerWidth;
    const { rect, at } = shown;
    const right = at ? at.x + 12 : rect.right + 8;
    const left = right + el.offsetWidth > edge - 8 ? (at ? at.x - 12 : rect.left - 8) - el.offsetWidth : right;
    const top = !at ? rect.top : at.y + el.offsetHeight > innerHeight - 8 ? at.y - el.offsetHeight : at.y;
    el.style.left = `${Math.max(8, left)}px`;
    el.style.top = `${Math.max(8, Math.min(top, innerHeight - el.offsetHeight - 8))}px`;
  }, [shown]);
  if (!shown) return null;
  const { row } = shown;
  const who = row.col === 'done' ? '' : [...new Set([...(row.working ?? []), ...(row.assigned ?? [])])].join(', ') || assigned(row);
  const waiting = row.col === 'done' ? null : row.waiting;
  const next = nextOf(row);
  const subs = row.subtasks ?? [];
  const updates = (row.updates ?? []).slice(-2).reverse();
  const facts: [string, string | false | null | undefined][] = [
    ['Stage', colName(row.col)],
    ['Group', row.group],
    ['Assigned', who],
    ['Waiting for', waiting && [waiting.who, waiting.what].filter(Boolean).join(' — ')],
    ['Outside', row.col !== 'done' && row.outside],
    ['Next', next],
    ['Subtasks', subs.length > 0 && `${subs.filter((s) => s.done).length} of ${subs.length} done`],
  ];
  return (
    <div key={`${row.n}${shown.rect.top}`} ref={ref} popover="manual" data-flag={flagOf(row)?.kind} className={`pc-hover-card pc-board-hover${shown.held ? ' is-held-open' : ''}`}>
      <FlagPill row={row} />
      <Asking row={row} go={() => dismiss.current()} />
      <div>
        <p className="row wrap-row">{row.n && <span className="pc-board-meta">#{row.n}</span>}{tagsOf(row).map(pill)}</p>
        <p className="pc-hover-name">{row.piece}</p>
      </div>
      <dl>
        {facts.map(([label, value]) => value && [<dt key={label}>{label}</dt>, <dd key={`${label}:`}>{value}</dd>])}
      </dl>
      {updates.length > 0 && (
        <div className="pc-board-news">
          {updates.map((u) => (
            <div key={`${u.at}${u.text}`}>
              <p className="pc-board-meta">{u.who} · {when(u.at)}</p>
              <p>{u.text}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
