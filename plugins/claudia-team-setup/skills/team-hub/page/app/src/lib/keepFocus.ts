export function keepFocus(): void {
  const held = document.activeElement as HTMLElement | null;
  if (!held || held === document.body) return;
  let tries = 600;
  const back = () => {
    const at = document.activeElement;
    if (at && at !== document.body && at !== held) return;
    const next = at === held && held.isConnected ? null : (document.querySelector<HTMLElement>('#composer:not(:disabled)') ?? document.querySelector<HTMLElement>('.pc-invite-card') ?? document.querySelector<HTMLElement>('#main h1'));
    if (next) {
      if (!next.matches?.('textarea') && !next.hasAttribute?.('tabindex')) next.tabIndex = -1;
      return next.focus();
    }
    if (--tries) requestAnimationFrame(back);
  };
  requestAnimationFrame(back);
}
