
export const BOUNCE_MS = 800;

export function bounceSet(changed: () => void) {
  const on = new Map<number, object>();
  return {
    has: (id: number) => on.has(id),
    start(id: number) {
      if (on.has(id)) return;
      const mine = {};
      on.set(id, mine);
      const end = () => void (on.get(id) === mine && (on.delete(id), changed()));
      requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(end, BOUNCE_MS)));
    },
    clear: () => on.clear(),
  };
}
