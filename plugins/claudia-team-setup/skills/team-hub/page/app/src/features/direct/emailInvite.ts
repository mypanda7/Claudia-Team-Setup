import type { DeclineReason } from '@app/shared';

export const tokenFromHash = (hash: string): string | null => /^#([A-Za-z0-9_-]{1,64})$/.exec(hash)?.[1] ?? null;

export const DOORS = {
  card: '/api/email-invite/card',
  photo: '/api/email-invite/photo',
  decline: '/api/email-invite/decline',
  reason: '/api/email-invite/reason',
  accept: '/api/email-invite/accept',
} as const;

export const NOTE_MAX = 300;

export const afterAccept = (r: { id?: number; code?: string; groupId?: number }) => (r.code ? `/invite/${r.code}` : r.groupId ? `/g/${r.groupId}` : `/dm/${r.id}`);

export const declineBody = (token: string, block?: boolean) => (block ? { token, block: true } : { token });

export const reasonBody = (who: { token: string } | { chatId: number }, reason: DeclineReason, note: string) => {
  const n = note.trim().slice(0, NOTE_MAX);
  return { ...who, reason, ...(n ? { note: n } : {}) };
};

export const HELD_KEY = 'pc_email_invite';
export const HELD_MS = 60 * 60_000;
type Store = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;

export function holdToken(store: Store, token: string, now = Date.now()): boolean {
  try {
    store.setItem(HELD_KEY, JSON.stringify({ token, until: now + HELD_MS }));
    return true;
  } catch {
    return false;
  }
}

export function takeHeld(store: Store, now = Date.now()): string | null {
  try {
    const raw = store.getItem(HELD_KEY);
    store.removeItem(HELD_KEY);
    const v = raw ? (JSON.parse(raw) as { token?: unknown; until?: unknown }) : null;
    return v && typeof v.token === 'string' && typeof v.until === 'number' && v.until > now && tokenFromHash(`#${v.token}`) ? v.token : null;
  } catch {
    return null;
  }
}

export function dropHeldIfOut(who: { isGuest?: boolean } | null | undefined, store: Store): void {
  if (!who || who.isGuest) takeHeld(store);
}
