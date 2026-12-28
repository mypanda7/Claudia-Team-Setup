import { createContext, useContext, useEffect, useLayoutEffect, useState, useSyncExternalStore } from 'react';
import type { NavigateFunction } from 'react-router';
import type { Me } from '@app/shared';
import { api, ApiError } from '../../lib/api';
import { toast } from '../../components/ui';
import { IncognitoIcon } from '../../components/icons';
import { useSession } from '../../lib/sessionContext';
import { copy } from '../../copy';
import { AnonProfileSheet } from './AnonProfileSheet';
import { tapMissed } from './gone';

export const SpeakingAnon = createContext(false);
export const useSpeakingAs = () => (useContext(SpeakingAnon) ? 'anon' : 'real');

let pillAnon: boolean | null = false;
const pillWatchers = new Set<() => void>();
const tellPill = (anon: boolean | null) => {
  pillAnon = anon;
  pillWatchers.forEach((f) => f());
};
const watchPill = (f: () => void) => {
  pillWatchers.add(f);
  return () => void pillWatchers.delete(f);
};
export const usePillAnon = () => useSyncExternalStore(watchPill, () => pillAnon);
export function useTellPill(anon: boolean | null) {
  useLayoutEffect(() => {
    tellPill(anon);
    return () => tellPill(false);
  }, [anon]);
}

export type ChatTo = { userId: number; ticket?: string; then?: () => void };
export const teenDoor: { send?: (to: ChatTo, as: 'real' | 'anon') => void } = {};

export async function openDirect(navigate: NavigateFunction, to: number | { handle: string }, as: 'real' | 'anon') {
  const page = typeof to === 'object';
  if (!page && teenDoor.send) return teenDoor.send({ userId: to }, as);
  try {
    navigate(`/dm/${(await api.post<{ id: number }>('/api/direct', { ...(page ? to : { userId: to }), as })).id}`);
  } catch (e) {
    tapMissed();
    toast(page && e instanceof ApiError && e.code === 'user_not_found' ? copy.publicProfile.notSent : copy.errors.generic);
  }
}

let create: ((then: () => void) => void) | null = null;
const messageAnonymously = (me: Me, navigate: NavigateFunction, userId: number) => {
  const go = () => void openDirect(navigate, userId, 'anon');
  if (me.anon) go();
  else create?.(go);
};

export function AnonProfileHost() {
  const [then, setThen] = useState<{ run: () => void } | null>(null);
  useEffect(() => {
    create = (run) => setThen({ run });
    return () => void (create = null);
  }, []);
  return <AnonProfileSheet open={then != null} saveLabel={copy.anon.save} onClose={() => setThen(null)} onSaved={() => (setThen(null), then?.run())} />;
}

export function MessageAnonButton({ userId, navigate, className, blocked, before }: { userId: number; navigate: NavigateFunction; className: string; blocked?: () => void; before?: () => void }) {
  const { me } = useSession();
  if (!me || me.isGuest) return null;
  return (
    <button type="button" className={`${className} pc-message-anon`} aria-disabled={blocked ? true : undefined} style={blocked ? { opacity: 0.6 } : undefined}
      onClick={() => (blocked ? blocked() : (before?.(), messageAnonymously(me, navigate, userId)))}>
      <IncognitoIcon size={20} /> {copy.anon.message}
    </button>
  );
}
