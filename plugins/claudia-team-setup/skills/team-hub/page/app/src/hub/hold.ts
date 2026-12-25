import type { Row } from './Board';

const HOLD = /(?<![`'"\w])Hold:\s*(?:(owner)|session(?:\s+([^.(;|]+?))?|outside(?:\s+([^.(;|]+?))?)(?:\s*\(([^)]*)\))?(?=\s*(?:[.;|]|Needs you:|Assigned:|Waiting for:|$))/gi;
const lastTag = (text: string | null | undefined) => (text ? [...text.matchAll(HOLD)].at(-1) : undefined);
export function withHold(r: Row): Row {
  const inNext = lastTag(r.next);
  const m = lastTag(r.stage?.split(/ was: /i)[0]) ?? inNext;
  if (!m) return r;
  const next = inNext && m === inNext ? r.next!.replace(m[0], '').replace(/(\s*[|;]){2,}/g, ';').replace(/^[\s|;]+|[\s|;]+$/g, '') : r.next;
  const base = { ...r, next: next || null };
  const reason = m[4]?.trim() ?? '';
  if (m[1]) return { ...base, waiting: { who: 'owner', what: reason }, ...(/push word/i.test(reason) ? {} : { heldForPush: true }) };
  if (/^hold:\s*session/i.test(m[0])) return { ...base, waiting: { who: m[2]?.trim() || 'a session', what: reason }, tags: base.tags.filter((t) => t !== 'held'), heldForPush: true };
  return { ...base, outside: [m[3]?.trim(), reason].filter(Boolean).join(' ') || 'outside', tags: base.tags.includes('held') ? base.tags : [...base.tags, 'held'] };
}
export const pushable = (r: Row) => !r.tags.includes('held') && !r.heldForPush;
