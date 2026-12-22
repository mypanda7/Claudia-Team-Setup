export interface Picture { avatar?: unknown; avatarUrl?: unknown }

export const face = <T>(all: { key: string; room?: true; other: T }[], key: string | undefined): T | undefined => all.find((c) => !c.room && c.key === key)?.other;

const EMOJI = /[\p{Extended_Pictographic}\p{Regional_Indicator}\u20E3]/u;

export function picture(row: Picture, initials: string): { avatar: string; avatarUrl: string | null } {
  const { avatar, avatarUrl } = row;
  return {
    avatar: typeof avatar === 'string' && avatar.length <= 16 && EMOJI.test(avatar) && !/[A-Za-z]/.test(avatar) ? avatar : initials,
    avatarUrl: typeof avatarUrl === 'string' && /^data:image\/svg\+xml(;base64)?,/.test(avatarUrl) ? avatarUrl : null,
  };
}
