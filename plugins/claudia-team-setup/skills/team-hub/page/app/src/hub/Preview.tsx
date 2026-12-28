import { useEffect, useState, useSyncExternalStore } from 'react';
import { Sheet } from '../components/ui';
import { onAnswering, under } from './chat';
import { showCard } from './CardPanel';
import { door } from './link';

export function previewUrl(s: string, hubPort: string): string | null {
  const m = /^http:\/\/(localhost|127\.0\.0\.1):(\d{1,5})(\/[\x21-\x5b\x5d-\x7e]*)?$/.exec(s);
  if (!m) return null;
  const port = Number(m[2]);
  if (port < 1024 || port > 65535 || String(port) !== m[2] || m[2] === hubPort) return null;
  return `http://${m[1]}:${port}${m[3] ?? '/'}`;
}

let open: { n: number; url: string; name: string } | undefined;
const watchers = new Set<() => void>();
const draw = () => watchers.forEach((f) => f());
export function closePreview() {
  if (open) ((open = undefined), draw());
}
export const shownPreview = () => open;
export const watchPreview = (f: () => void) => (watchers.add(f), () => void watchers.delete(f));
export function showPreview(n: number) {
  const p = under.get(n)?.preview;
  if (!p) return;
  showCard(undefined);
  open = { n, url: p.url, name: p.name };
  draw();
}

const W_KEY = 'hub-preview-w';
function setWidth(w: number | null) {
  const root = document.documentElement.style;
  if (w === null) root.removeProperty('--pc-preview-w');
  else root.setProperty('--pc-preview-w', `${w}px`);
}
function keepWidth(w: number | null) {
  setWidth(w);
  try {
    if (w === null) localStorage.removeItem(W_KEY);
    else localStorage.setItem(W_KEY, String(w));
  } catch {
  }
}
const storedW = () => {
  try {
    return Number(localStorage.getItem(W_KEY)) || null;
  } catch {
    return null;
  }
};
const maxW = () => innerWidth - taken('.pc-rail-col, .pc-rail') - taken('.pc-member-panel') - CHAT_MIN;
const clampW = (w: number) => Math.round(Math.max(320, Math.min(w, maxW())));

function Grip() {
  const [now, setNow] = useState<number>();
  const width = () => document.querySelector<HTMLElement>('.pc-preview-side')!.offsetWidth;
  useEffect(() => {
    const fit = () => {
      const w = storedW() ?? Math.min(innerWidth * 0.4, 640);
      setWidth(w > maxW() ? clampW(w) : storedW());
      setNow(width());
    };
    fit();
    let frame = 0;
    const watch = new MutationObserver(() => (cancelAnimationFrame(frame), (frame = requestAnimationFrame(fit))));
    watch.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['class', 'hidden'] });
    addEventListener('resize', fit);
    return () => (watch.disconnect(), cancelAnimationFrame(frame), removeEventListener('resize', fit));
  }, []);
  const size = (w: number | null) => (keepWidth(w === null ? null : clampW(w)), setNow(width()));
  const drag = (on: boolean) => document.body.classList.toggle('pc-preview-drag', on);
  useEffect(() => () => void drag(false), []);
  return (
    <div
      className="pc-preview-grip" role="separator" tabIndex={0} aria-orientation="vertical" aria-label="Preview width" aria-valuemin={320} aria-valuemax={maxW()} aria-valuenow={now}
      onPointerDown={(e) => { if (e.button === 0) (e.preventDefault(), e.currentTarget.setPointerCapture(e.pointerId), drag(true)); }}
      onPointerMove={(e) => { if (e.currentTarget.hasPointerCapture(e.pointerId)) size(innerWidth - e.clientX); }}
      onLostPointerCapture={() => drag(false)}
      onDoubleClick={() => size(null)}
      onKeyDown={(e) => { const d = e.key === 'ArrowLeft' ? 24 : e.key === 'ArrowRight' ? -24 : 0; if (d) (e.preventDefault(), size(width() + d)); }}
    />
  );
}

const CHAT_MIN = 420;
const taken = (sel: string) => document.querySelector<HTMLElement>(sel)?.offsetWidth ?? 0;
const fits = () => matchMedia('(min-width: 1180px)').matches
  && innerWidth - taken('.pc-rail-col, .pc-rail') - taken('.pc-member-panel') - Math.min(innerWidth * 0.4, 640) >= CHAT_MIN;
function useRoom(on: boolean) {
  const [room, setRoom] = useState(fits);
  useEffect(() => {
    if (!on) return;
    const check = () => setRoom(fits());
    const later = setTimeout(check);
    addEventListener('resize', check);
    return () => (clearTimeout(later), removeEventListener('resize', check));
  }, [on]);
  return room;
}

export function PreviewPanel() {
  const shown = useSyncExternalStore((f) => (watchers.add(f), () => void watchers.delete(f)), () => open);
  const wide = useRoom(!!shown);
  const v = useSyncExternalStore(onAnswering, () => (shown && under.get(shown.n)?.preview?.url === shown.url ? under.get(shown.n)!.preview!.v : 0));
  useEffect(() => {
    if (!shown || !wide) return;
    document.body.classList.add('pc-preview-open');
    const esc = (e: KeyboardEvent) => void (e.key === 'Escape' && !e.defaultPrevented && !document.querySelector('[role="dialog"]') && closePreview());
    addEventListener('keydown', esc);
    return () => (removeEventListener('keydown', esc), document.body.classList.remove('pc-preview-open'));
  }, [shown, wide]);
  if (!shown) return null;
  const url = door() === 'phone' ? null : previewUrl(shown.url, location.port);
  const body = url ? (
    <iframe key={v} className="pc-preview-frame" src={url} title={shown.name} sandbox="allow-scripts allow-same-origin allow-forms" referrerPolicy="no-referrer" />
  ) : (
    <p className="note">This preview can't be shown here.</p>
  );
  const head = (
    <div className="row pc-preview-head">
      <h2 id="pc-preview-title">{shown.name}</h2>
      {url && <span className="note pc-preview-url" title={url}>{url}</span>}
      {url && <a className="btn ghost small" href={url} target="_blank" rel="noopener noreferrer">Open in browser</a>}
      <button type="button" className="icon-btn" aria-label="Close" onClick={closePreview}><span aria-hidden="true">✕</span></button>
    </div>
  );
  if (!wide) {
    return <Sheet open onClose={closePreview} title={shown.name} variant="full" noHead focusSelf>{head}{body}</Sheet>;
  }
  return (
    <aside className="pc-card-side pc-preview-side" aria-labelledby="pc-preview-title">
      <Grip />
      {head}
      {body}
    </aside>
  );
}
