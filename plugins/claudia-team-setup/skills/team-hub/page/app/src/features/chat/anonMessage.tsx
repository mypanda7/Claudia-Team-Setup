import { createContext, useContext, useEffect, useState } from 'react';
import type { NavigateFunction } from 'react-router';
import type { Me } from '@app/shared';
import { api } from '../../lib/api';
import { toast } from '../../components/ui';
import { IncognitoIcon } from '../../components/icons';
import { useSession } from '../../lib/sessionContext';
import { copy } from '../../copy';
import { AnonProfileSheet } from './AnonProfileSheet';
import { tapMissed } from './gone';

export const SpeakingAnon = createContext(false);
export const useSpeakingAs = () => (useContext(SpeakingAnon) ? 'anon' : 'real');

export async function openDirect(navigate: NavigateFunction, userId: number, as: 'real' | 'anon') {
  try {
    navigate(`/dm/${(await api.post<{ id: number }>('/api/direct', { userId, as })).id}`);
  } catch {
    tapMissed();
    toast(copy.errors.generic);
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
