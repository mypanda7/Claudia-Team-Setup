import { still } from './still';

const SPRING = 'cubic-bezier(.3, 1.8, .5, 1)';

export function burst(el: Element | null) {
  if (!el || still()) return;
  el.animate({ translate: ['0 0', '0 -6px', '0 0'], easing: SPRING }, 400);
  el.animate({ boxShadow: ['0 0 0 0 var(--accent)', '0 0 0 8px transparent'] }, 400);
}

export function glow(el: Element | null | undefined) {
  if (!el || still()) return;
  el.animate({ boxShadow: ['0 0 0 0 transparent', '0 0 0 3px var(--accent), 0 0 18px 4px var(--accent)', '0 0 0 0 transparent'], offset: [0, 0.3, 1] }, 900);
}

document.addEventListener('load', (e) => {
  const img = e.target;
  if (img instanceof HTMLImageElement && img.closest('.pc-media, .pc-gif') && !still()) img.animate({ opacity: 0, filter: 'blur(8px)', offset: 0 }, 250);
}, true);
