export function gone(w: { userId: number | null; ai?: unknown }, mine: boolean, here: ReadonlySet<number> | null): boolean {
  return here != null && !mine && !w.ai && (w.userId == null || !here.has(w.userId));
}

export const tapMissed = () => globalThis.dispatchEvent?.(new Event('pc-gone-tap'));
