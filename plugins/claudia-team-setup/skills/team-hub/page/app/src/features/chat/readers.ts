
export function placeReaders(
  list: readonly { id: number; send?: string }[],
  reads: ReadonlyMap<number, number>,
  muted: ReadonlySet<number>,
): Map<number, number[]> {
  const sent = list.filter((m) => m.id > 0);
  const out = new Map<number, number[]>();
  for (const [who, mark] of [...reads].sort((a, b) => a[0] - b[0])) {
    if (muted.has(who)) continue;
    let at = -1;
    for (let i = 0; i < sent.length && sent[i]!.id <= mark; i++) at = i;
    if (at < 0) continue;
    while (sent[at + 1]?.send && sent[at + 1]!.send === sent[at]!.send) at++;
    const key = sent[at]!.id;
    out.set(key, [...(out.get(key) ?? []), who]);
  }
  return out;
}

export const newestRead = (at: ReadonlyMap<number, unknown>): number | null => (at.size ? Math.max(...at.keys()) : null);
export const WORD = 44;
export const nearest = (centres: readonly number[], x: number) => centres.reduce((best, c, i) => (Math.abs(c - x) < Math.abs(centres[best]! - x) ? i : best), 0);

export function offRow(pic: { left: number; top: number; bottom: number }, w: number, h: number, vw: number, vh: number, ceiling: number) {
  const above = pic.top - 8 - ceiling;
  const below = vh - pic.bottom - 16;
  const up = h <= above || (h > below && above >= below);
  return { left: Math.max(8, Math.min(pic.left, vw - w - 8)), top: up ? null : pic.bottom + 8, bottom: up ? vh - pic.top + 8 : null, max: up ? above : below };
}
export function placeOffRow(el: HTMLElement, pic: DOMRect) {
  el.style.bottom = el.style.maxHeight = '';
  const at = offRow(pic, el.offsetWidth, el.offsetHeight, innerWidth, innerHeight, Math.max(8, document.querySelector('.pc-chat-header')?.getBoundingClientRect().bottom ?? 0));
  el.style.left = `${at.left}px`;
  el.style.top = at.top == null ? 'auto' : `${at.top}px`;
  el.style.bottom = at.bottom == null ? '' : `${at.bottom}px`;
  el.style.maxHeight = `${at.max}px`;
  el.style.transformOrigin = `${Math.max(0, pic.left + pic.width / 2 - at.left)}px ${at.bottom == null ? 'top' : 'bottom'}`;
}

export const PIC = 24;
export const STEP = 16;
export const CHIP = 36;

export function fitReaders(width: number, ids: readonly number[], typing: ReadonlySet<number> = new Set()): { shown: number[]; rest: number } {
  const n = ids.length;
  const fits = (k: number) => (k ? PIC + (k - 1) * STEP : 0);
  if (fits(n) <= width) return { shown: [...ids], rest: 0 };
  let k = 0;
  while (fits(k + 1) + CHIP <= width) k++;
  const typers = ids.filter((i) => typing.has(i)).slice(0, k);
  const others = ids.filter((i) => !typing.has(i)).slice(0, k - typers.length);
  const shown = [...others, ...typers];
  return { shown, rest: n - shown.length };
}

export type Person = { id: number; handle: string; avatar: string | null; avatarUrl?: string | null };
export function peopleOf(
  authors: readonly { userId: number | null; ai?: unknown; handle: string | null; avatar: string | null; avatarUrl?: string | null }[],
  members: readonly (Person & { ai?: unknown })[],
  other?: { id: number | null; handle: string | null; avatar: string | null; avatarUrl?: string | null } | null,
): Map<number, Person> {
  const out = new Map<number, Person>();
  for (const a of authors) if (a.userId != null && !a.ai && !out.has(a.userId)) out.set(a.userId, { id: a.userId, handle: a.handle ?? '', avatar: a.avatar, avatarUrl: a.avatarUrl });
  for (const x of members) if (!x.ai) out.set(x.id, { id: x.id, handle: x.handle, avatar: x.avatar, avatarUrl: x.avatarUrl });
  if (other?.id != null) out.set(other.id, { id: other.id, handle: other.handle ?? '', avatar: other.avatar, avatarUrl: other.avatarUrl });
  return out;
}

export const INDENT = 40;
export const rowWidth = (column: number, viewport: number, indent = 0) => Math.max(0, Math.min(viewport * 0.8, column) - indent);

