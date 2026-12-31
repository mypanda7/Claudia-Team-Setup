export function fadeOut(node: HTMLElement) {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const opacity = Number(getComputedStyle(node).opacity);
  const at = node.getBoundingClientRect();
  if (!opacity || !at.width) return;
  const ghost = node.cloneNode(true) as HTMLElement;
  ghost.removeAttribute('role');
  ghost.setAttribute('aria-hidden', 'true');
  const put = { position: 'fixed', left: `${at.left}px`, top: `${at.top}px`, width: `${at.width}px`, height: `${at.height}px`, minHeight: '0', margin: '0', animation: 'none', zIndex: '100' };
  Object.assign(ghost.style, put);
  const ring = node.firstElementChild?.getBoundingClientRect().width;
  if (ring) ghost.style.setProperty('--size', `${ring}px`);
  (node.closest<HTMLElement>('dialog, [popover]') ?? document.body).append(ghost);
  const now = ghost.getBoundingClientRect();
  Object.assign(ghost.style, { left: `${2 * at.left - now.left}px`, top: `${2 * at.top - now.top}px` });
  ghost.animate([{ opacity }, { opacity: 0 }], 160).onfinish = () => ghost.remove();
  setTimeout(() => ghost.remove(), 1000);
}
