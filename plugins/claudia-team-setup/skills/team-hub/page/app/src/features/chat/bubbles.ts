import type { MessageInfo } from '@app/shared';
import { signSize } from '../../components/signSize.ts';

export function photoBox(media: { kind: string; width?: number; height?: number }, hub = false) {
  const { width: w, height: h } = media;
  if (w && h) {
    const px = Math.round(Math.min(w, (320 * w) / h) * 100) / 100;
    return { className: 'pc-media sized', style: { width: px, aspectRatio: `${w} / ${h}` }, sign: signSize(px) };
  }
  return { className: !hub && media.kind === 'upload' ? 'pc-media contain' : 'pc-media', style: undefined, sign: 56 };
}

const SPAN_MS = 10 * 60_000;

export const sameDay = (a: string, b: string) => new Date(a).toDateString() === new Date(b).toDateString();

export const newDays = () => {
  let last = 0;
  return (at: string | undefined) => {
    const day = at ? new Date(at).setHours(0, 0, 0, 0) : 0;
    if (!(day > last)) return false;
    last = day;
    return true;
  };
};

export function groupSends<T>(rows: T[], msg: (row: T) => MessageInfo | null, apart: (m: MessageInfo) => boolean): T[][] {
  const out: T[][] = [];
  for (const row of rows) {
    const m = msg(row);
    const group = out.at(-1);
    const head = group && msg(group[0]!);
    const prev = group && msg(group.at(-1)!);
    if (
      m?.send && head && prev && m.send === prev.send && m.userId === prev.userId && !m.byStaff === !prev.byStaff &&
      !m.isVoteReply && !prev.isVoteReply && sameDay(m.createdAt, head.createdAt) && Math.abs(Date.parse(m.createdAt) - Date.parse(head.createdAt)) <= SPAN_MS && !apart(m)
    ) group.push(row);
    else out.push([row]);
  }
  return out;
}

export function groupUploads<T extends { sendId?: string }>(list: readonly T[]): T[][] {
  const out: T[][] = [];
  for (const u of list) {
    const group = out.at(-1);
    if (u.sendId && group?.[0]!.sendId === u.sendId) group.push(u);
    else out.push([u]);
  }
  return out;
}

export const uploadSlots = (groupTimes: readonly number[], ats: readonly (number | undefined)[]): number[] =>
  ats.map((at) => (at == null ? -1 : groupTimes.findIndex((t) => t > at)));

export const isPulled = (m: MessageInfo) => m.id > 0 && !m.deleted && !m.body && !m.media && !m.mediaHidden && !m.preview;

export const SWIPE_REPLY = 56;
export const swipeTo = (dragging: boolean, dx: number, dy: number): number | null | undefined => {
  if (!dragging) {
    if (Math.max(Math.abs(dx), Math.abs(dy)) < 10) return undefined;
    if (dx < Math.abs(dy)) return null;
  }
  return Math.min(Math.max(dx, 0), 72);
};
export const canReply = (m: MessageInfo, pending: boolean, readOnly?: boolean) => !readOnly && !pending && m.id > 0 && !m.deleted && !isPulled(m);

export function gridItems(ms: MessageInfo[]): MessageInfo[] {
  const all = ms.filter((m) => !m.deleted && !m.body && (m.media != null || m.mediaHidden));
  return all.length > 1 ? all : [];
}

export type ItemLook = 'ok' | 'flagged' | 'unchecked' | 'checking' | 'held' | 'hidden';

type Viewing = { teen: boolean; mine: boolean; hold: boolean; shown: boolean };

export const checkUrl = (m: MessageInfo, v: { teen: boolean; mine: boolean }): string | null =>
  v.teen && !v.mine && m.media && m.media.kind !== 'video' && m.media.kind !== 'file' && !m.media.nudity ? m.media.url : null;

export function itemLook(m: MessageInfo, v: Viewing, check: 'ok' | 'flagged' | 'unchecked' | 'checking'): ItemLook {
  if (m.mediaHidden || !m.media) return 'hidden';
  if (m.media.kind === 'file') return 'ok';
  if (v.shown) return 'ok';
  if (v.hold && !v.mine) return 'held';
  if (m.media.kind === 'video') return v.teen && !v.mine ? 'unchecked' : 'ok';
  return m.media.nudity ? 'flagged' : check;
}

export const shownUrl = (url: string, hold: boolean): string => (hold ? `${url}${url.includes('?') ? '&' : '?'}show=1` : url);

export function nextOpen(ids: number[], live: ReadonlySet<number>, id: number): number | null {
  if (live.has(id)) return id;
  const at = ids.indexOf(id);
  return ids.slice(at + 1).find((x) => live.has(x)) ?? ids.slice(0, Math.max(at, 0)).reverse().find((x) => live.has(x)) ?? null;
}

export const canDownload = (m: MessageInfo, look: ItemLook, reader: boolean): boolean =>
  !reader && !m.deleted && look === 'ok' && (m.media?.kind === 'upload' || m.media?.kind === 'video' || m.media?.kind === 'file');
