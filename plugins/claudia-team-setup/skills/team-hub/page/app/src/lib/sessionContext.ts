import { createContext, useContext } from 'react';
import type { ActingInfo, AdsState, AgeBand, Me } from '@app/shared';

export interface EntryRequest {
  title: string;
  note?: string;
  direct?: boolean;
  accountOnly?: boolean;
  guestFirst?: boolean;
  ageOnly?: boolean;
  forLink?: boolean;
  choose?: boolean;
  linkEmail?: string;
  next?: string;
  google?: GooglePending;
  again?: boolean;
  dialog?: boolean;
  fromDoor?: boolean;
}

export interface GooglePending {
  provider: 'google' | 'facebook' | 'apple';
  handle: string | null;
  appleHandle: string | null;
  age: number | null;
  hasPhoto: boolean;
  fromGoogle: boolean;
  earlier: { handle: string | null; avatar: string | null };
}

export interface SessionValue {
  me: Me | null;
  acting: ActingInfo | null;
  termsAsk?: boolean;
  ageBand: AgeBand | null;
  ads: AdsState | null;
  setAds: (ads: AdsState | null) => void;
  adsLine?: boolean;
  statsHere?: boolean;
  accepted: boolean;
  setAccepted: (v: boolean) => void;
  loading: boolean;
  refresh: () => Promise<void>;
  setMe: (me: Me | null) => void;
  setAgeBand: (b: AgeBand) => void;
  ensure: (req: EntryRequest) => Promise<Me | null>;
  logout: (forget?: boolean) => Promise<void>;
  chooseAccount: () => void;
}

export const SessionContext = createContext<SessionValue | null>(null);

export function useSession(): SessionValue {
  const v = useContext(SessionContext);
  if (!v) throw new Error('useSession outside SessionProvider');
  return v;
}

export function useAskSession() {
  const { refresh } = useSession();
  return () => void refresh().catch(() => undefined);
}
