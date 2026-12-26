import { useSyncExternalStore, type ReactNode } from 'react';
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

interface Choice { n: string; label: string }
export interface Question { block: Map<string, Choice[] | null>; picked?: string }
const questions = new Map<number, Question & { key: string }>();
const listeners = new Set<() => void>();
const subscribe = (f: () => void) => (listeners.add(f), () => void listeners.delete(f));
export function setQuestion(n: number, q: Question) {
  const key = JSON.stringify([[...q.block], q.picked]);
  if (questions.get(n)?.key === key) return;
  questions.set(n, { ...q, key });
  listeners.forEach((f) => f());
}

const ITEM = /^[ \t]*(?:-|\d+[.)])[ \t]+(?=\S)/;
export function HubBody({ n, text }: { n: number; text: string }) {
  const q = useSyncExternalStore(subscribe, () => questions.get(n), () => questions.get(n));
  const groups: { kind: 'text' | 'list' | 'chips'; lines: string[] }[] = [];
  for (const line of text.length > SCAN_MAX ? [] : text.split(/\r?\n/)) {
    const mark = q?.block.get(line.trim());
    const kind = mark ? 'chips' : mark === undefined && ITEM.test(line) ? 'list' : 'text';
    const last = groups.at(-1);
    if (last?.kind === kind) last.lines.push(line);
    else groups.push({ kind, lines: [line] });
  }
  if (groups.every((g) => g.kind === 'text')) return <p className="pc-text">{hubLinked(text)}</p>;
  return (
    <div className="pc-text">
      {groups.map(({ kind, lines }, i) => {
        if (kind === 'list') return <ul key={i} className="pc-hub-list">{lines.map((l, j) => <li key={j}>{hubLinked(l.replace(ITEM, ''))}</li>)}</ul>;
        if (kind === 'chips') {
          return (
            <div key={i}>
              {lines.flatMap((l) => q!.block.get(l.trim())!).map((c) => (
                <span key={c.n} className={c.n === q!.picked ? 'pc-hub-chip on' : 'pc-hub-chip'}>{c.n === q!.picked && '✓ '}{c.label}</span>
              ))}
            </div>
          );
        }
        const words = lines.join('\n').replace(/^\s*\n|\n\s*$/g, '');
        return words.trim() ? <p key={i}>{hubLinked(words)}</p> : null;
      })}
    </div>
  );
}
