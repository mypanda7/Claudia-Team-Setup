import { useEffect, useState } from 'react';

export const GIVE_UP_MS = 30_000;
const NONE = Symbol();

export function useGiveUp(waiting: boolean, key?: unknown) {
  const [over, setOver] = useState<unknown>(NONE);
  useEffect(() => {
    setOver(NONE);
    if (!waiting) return;
    const t = setTimeout(() => setOver(() => key), GIVE_UP_MS);
    return () => clearTimeout(t);
  }, [waiting, key]);
  return waiting && over === key;
}
