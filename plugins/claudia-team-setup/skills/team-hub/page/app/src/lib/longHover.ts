const HOLD_MS = 400;
const HOVERABLE =
  '.btn, .icon-btn, .pc-attach, .pc-new-pill, .pc-provider, .pc-chip, .pc-reaction, .pc-react-pick, .pc-emoji, [role="tab"], .pc-rail a, .pc-mine-row, .pc-member, .pc-fold button, .pc-menu button, .pc-room-menu button, .pc-me-panel a, .pc-me-panel button, .pc-hover-menu button, .pc-attach-row, .pc-join-list li, .pc-topic-opts li, .pc-pick-list label, .pc-group-card[data-tap], .pc-linkcard, .pc-vote-strip, .pc-av-btn, .pc-avatar-btn, .pc-pop-photo, .pc-leftbar a, .pc-media, .pc-gif, .pc-video-over, .pc-top-about, .pc-legal-link, .pc-policy-link, .pc-link, .text-btn, footer a, .pc-quote, input, textarea, select, .pc-switch-row, .pc-radio';
const OWN_HOLD = '.pc-bubble :is(.pc-media, .pc-gif, .pc-video, .pc-video-over)';
const NATIVE = 'a[href], input, textarea, select';

let el: HTMLElement | null = null;
let origin: Element | null = null;
let timer: ReturnType<typeof setTimeout> | undefined;
let held = false;
let moved = false;
let x = 0;
let y = 0;

function drop() {
  clearTimeout(timer);
  el?.classList.remove('is-held');
  el = null;
  held = false;
}
function cancel() {
  moved ||= held;
  drop();
}

addEventListener('pointerdown', (e) => {
  drop();
  moved = false;
  if (e.pointerType !== 'touch' || !e.isPrimary) return;
  const target = e.target as Element;
  const t = target.closest<HTMLElement>(HOVERABLE);
  const own = !!target.closest(OWN_HOLD);
  if (!t || (own && !t.matches('.pc-media, .pc-gif')) || t.matches(':disabled, [aria-disabled="true"], [aria-busy="true"]')) return;
  el = t;
  origin = target;
  x = e.clientX;
  y = e.clientY;
  timer = setTimeout(() => {
    held = !own;
    t.classList.add('is-held');
  }, HOLD_MS);
}, true);
addEventListener('pointermove', (e) => {
  if (el && Math.hypot(e.clientX - x, e.clientY - y) > 10) cancel();
}, true);
addEventListener('pointercancel', drop, true);
addEventListener('scroll', cancel, true);
addEventListener('touchend', (e) => {
  const t = el;
  const from = origin;
  const wasHeld = held;
  const swallow = moved;
  drop();
  moved = false;
  if (swallow && e.cancelable) e.preventDefault();
  if (!wasHeld || !t || !from || t.matches(NATIVE) || !e.cancelable) return;
  e.preventDefault();
  from.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
}, { capture: true, passive: false });
addEventListener('contextmenu', (e) => {
  if (held && el && !el.matches(NATIVE)) e.preventDefault();
}, true);
