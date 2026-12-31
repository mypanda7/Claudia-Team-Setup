const drafts = new Map<string, string>();
const PREFIX = 'pc-draft:';
const key = (chatId: number, meId: number) => `${PREFIX}${meId}:${chatId}`;
export function draftOf(chatId: number, meId = 0): string {
  const k = key(chatId, meId);
  try {
    return sessionStorage.getItem(k) ?? drafts.get(k) ?? '';
  } catch {
    return drafts.get(k) ?? '';
  }
}
export function keepDraft(chatId: number, text: string, meId = 0): void {
  const k = key(chatId, meId);
  if (text) drafts.set(k, text);
  else drafts.delete(k);
  try {
    if (text) sessionStorage.setItem(k, text);
    else sessionStorage.removeItem(k);
  } catch {   }
}
export function wipeDrafts(keep?: number): void {
  const gone = (k: string) => k.startsWith(PREFIX) && !(keep && k.startsWith(`${PREFIX}${keep}:`));
  for (const k of drafts.keys()) if (gone(k)) drafts.delete(k);
  try {
    for (const k of Object.keys(sessionStorage)) if (gone(k)) sessionStorage.removeItem(k);
  } catch {   }
}
