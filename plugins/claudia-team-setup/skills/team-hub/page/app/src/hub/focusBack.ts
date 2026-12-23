export function focusWhenThere(find: () => { focus(): void } | null, next: (f: () => void) => void = requestAnimationFrame, wait = 3, give = 30) {
  let frame = 0;
  const tick = () => {
    frame++;
    const el = frame > wait ? find() : null;
    if (el) return el.focus();
    if (frame < give) next(tick);
  };
  next(tick);
}
export const focusControl = (selector: string) => focusWhenThere(() => document.querySelector<HTMLElement>(selector));
