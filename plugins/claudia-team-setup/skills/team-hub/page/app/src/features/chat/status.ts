import type { Me, UserStatus } from '@app/shared';

export const isMine = (me: Me | null | undefined, id: number | null | undefined) => id != null && (id === me?.id || id === me?.anon?.id);

export const statusFor = (live: ReadonlyMap<number, UserStatus>, meId: number | undefined, id: number | null, ai: unknown, loaded: UserStatus | null = null): UserStatus | null =>
  ai || id == null ? null : id === meId ? 'active' : live.size ? (live.get(id) ?? null) : loaded;

export const roomStars = (live: ReadonlyMap<number, UserStatus>, mine: boolean, m: { id: number; stars?: number } | undefined): number | undefined =>
  m && (mine || live.has(m.id)) ? m.stars : undefined;
