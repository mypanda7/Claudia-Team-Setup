import { useEffect, useSyncExternalStore } from 'react';
import type { Folds } from './sideList';

const key = (id: number) => `pc-rail-${id}`;
const kept = new Map<number, Folds>();
const listeners = new Set<() => void>();
const NONE: Folds = {};

function read(id: number): Folds {
  let f = kept.get(id);
  if (!f) {
    try {
      f = (JSON.parse(localStorage.getItem(key(id)) ?? 'null') as Folds | null) ?? NONE;
    } catch {
      f = NONE;
    }
    kept.set(id, f);
  }
  return f;
}

export function saveFolds(id: number, f: Folds) {
  kept.set(id, f);
  try {
    localStorage.setItem(key(id), JSON.stringify(f));
  } catch {
  }
  listeners.forEach((l) => l());
}

const subscribe = (l: () => void) => (listeners.add(l), () => void listeners.delete(l));

export function useFolds(id: number | null, newest: string): Folds {
  const folds = useSyncExternalStore(subscribe, () => (id == null ? NONE : read(id)));
  useEffect(() => {
    if (id != null && folds.unread !== undefined && newest > folds.unread) saveFolds(id, { ...folds, unread: undefined });
  }, [id, folds, newest]);
  return folds;
}
