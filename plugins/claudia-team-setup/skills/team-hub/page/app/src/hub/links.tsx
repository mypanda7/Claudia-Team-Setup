import type { ReactNode } from 'react';
import { findLinks } from '@app/shared';

export const LINK_MAX = 2048;
export const SCAN_MAX = 20000;
const OUT = { target: '_blank', rel: 'noopener noreferrer nofollow' } as const;

export function hubLinked(text: string): ReactNode[] {
  const head = text.slice(0, SCAN_MAX);
  const out: ReactNode[] = [];
  let at = 0;
  for (const l of findLinks(head)) {
    if (l.end - l.start > LINK_MAX) continue;
    out.push(head.slice(at, l.start), <a key={l.start} className="pc-link" href={l.href} {...OUT}>{head.slice(l.start, l.end)}</a>);
    at = l.end;
  }
  out.push(head.slice(at), text.slice(SCAN_MAX));
  return out;
}
