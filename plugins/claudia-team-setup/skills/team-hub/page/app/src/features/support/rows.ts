import type { DirectSummary, SupportMine, SupportRow } from '@app/shared';

export interface SupportAnswer { at?: string; mine: SupportMine | null; chats?: SupportRow[]; waiting?: number; more?: boolean }
export type SideChat = DirectSummary & { support?: { path: string; name: string; preview?: string; admin?: true } };

export const MY_SUPPORT = 0;
const rowId = (chatId: number) => -1e12 - chatId;

const row = (id: number, emoji: string, lastAt: string, unread: boolean, support: SideChat['support'], count?: number): SideChat => ({
  id, support, unread, count, lastAt, state: 'open',
  other: { id: null, handle: null, avatar: emoji, avatarUrl: null, status: null, shoutOut: null, shortIntro: null },
});

export const supportRows = (a: SupportAnswer, title: string, gone = ''): SideChat[] => [
  ...(a.mine ? [row(MY_SUPPORT, '🐼', a.mine.lastAt, a.mine.unread > 0, { path: '/support', name: title }, a.mine.unread || undefined)] : []),
  ...(a.chats ?? []).map((c) => (c.nameless ? { ...c, name: gone } : c)).map((c) => row(rowId(c.id), '🎧', c.lastAt, c.unanswered, { path: `/support/${c.id}`, name: c.unanswered ? `${title} · ${c.name}` : c.name, preview: c.preview, admin: true }, c.count)),
];

export const unsent = (box: string, sent: string, replaced = false): string => {
  const rest = box.trimStart().slice(sent.length);
  return !replaced && box.trimStart().startsWith(sent) && /^(\s|$)/.test(rest) ? rest.trimStart() : box;
};

export const age = (iso: string, now = Date.now(), lang?: string): string => {
  const min = Math.floor((now - Date.parse(iso)) / 60_000);
  if (min < 1) return new Intl.RelativeTimeFormat(lang, { numeric: 'auto' }).format(0, 'second');
  const [n, unit] = min < 60 ? [min, 'minute'] : min < 1440 ? [Math.floor(min / 60), 'hour'] : [Math.floor(min / 1440), 'day'];
  return new Intl.NumberFormat(lang, { style: 'unit', unit, unitDisplay: 'narrow' }).format(n);
};

export const pathOf = (d: SideChat): string => d.support?.path ?? `/dm/${d.id}`;
