interface Flaggable { col: string; asking?: unknown; waiting?: { who: string } | null; tags: string[] }
export function flagOf(r: Flaggable) {
  if (r.col === 'done') return undefined;
  if (r.asking || /(^|,)\s*owner\b/i.test(r.waiting?.who ?? '')) return { kind: 'you', label: 'Waiting for you' };
  if (r.tags.includes('held')) return { kind: 'wait', label: 'Paused' };
  return r.waiting ? { kind: 'wait', label: 'Waiting' } : undefined;
}
