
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

