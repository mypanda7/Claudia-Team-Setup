import { cloneElement, useEffect, useReducer, useRef, type ReactElement } from 'react';

export const LEAVE = 160;

export function Leaving({ children }: { children: ReactElement<object> | null | false | '' }) {
  const last = useRef<ReactElement<object> | null>(null);
  const [, drop] = useReducer((n: number) => n + 1, 0);
  if (children) last.current = children;
  useEffect(() => {
    if (children || !last.current) return;
    const h = setTimeout(() => ((last.current = null), drop()), LEAVE);
    return () => clearTimeout(h);
  }, [!children]);
  if (children) return children;
  return last.current && cloneElement(last.current, { 'data-closing': '', inert: true } as object);
}
