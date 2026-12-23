export const STAGES = [
  ['for-review', 'For Review'], ['joining', 'Joining'], ['attention', 'Needs Attention'], ['waiting', 'Waiting for approval'], ['joined', 'Joined'], ['invalid', 'No Valid'],
] as const;
export type Stage = (typeof STAGES)[number][0];
export const stageName = (s: Stage) => STAGES.find(([id]) => id === s)![1];

export interface Group {
  id: string; platform: string; name: string; url: string; members: string; stage: Stage; by: 'you' | 'community-manager'; added: string;
  working?: boolean;
  notes: { at: string; who: string; text: string }[];
  ask?: { id: string; why: string; rejected: boolean; questions: { q: string; optional: boolean }[]; answers: string[] };
}
export type Ask = NonNullable<Group['ask']>;
export const draftFor = (ask: Ask, typed?: { q: string; a: string }[]) => ask.questions.map((x, i) => typed?.find((t) => t.q === x.q)?.a ?? ask.answers[i] ?? '');
export const unanswered = (ask: Ask, answers: string[]) => ask.questions.some((x, i) => !x.optional && !(answers[i] ?? '').trim());
export const wantsBox = (question: string, answer: string) => question.length > 80 || answer.length > 80 || answer.includes('\n');

export const EVERY = [['6h', 'Every 6 hours'], ['daily', 'Daily'], ['weekly', 'Weekly']] as const;
export type Every = (typeof EVERY)[number][0];
export interface Saved { id: string; platform: string; keywords: string; every: Every }
export interface Search { state: 'running' | 'late' | 'cannot' | 'done'; at: string }
export interface GroupDoc { rows: Group[]; platforms: [string, string][]; saved?: Saved[]; search?: Search | null }

export const SEARCH_MS = 30 * 60_000;
export function searchState(search: Search | null | undefined, now: number): 'running' | 'late' | 'cannot' | 'idle' {
  if (!search) return 'idle';
  if (search.state === 'cannot') return 'cannot';
  if (search.state === 'late') return 'late';
  if (search.state !== 'running') return 'idle';
  return now - Date.parse(search.at) >= SEARCH_MS ? 'late' : 'running';
}

export const title = (g: Group) => g.name || g.url;
export const byedName = (g: Group) => (g.by === 'you' ? 'Added by you' : 'Added by the Community Manager');
export const platformName = (doc: Pick<GroupDoc, 'platforms'> | undefined, id: string) => doc?.platforms.find(([p]) => p === id)?.[1] ?? id;

export const matches = (g: Group, find: string, platforms?: [string, string][]) =>
  [platformName({ platforms: platforms ?? [] }, g.platform), g.name, g.url, g.members, byedName(g), g.ask?.why ?? '', ...g.notes.map((n) => n.text)].join(' ').toLowerCase().includes(find);
export const byNewest = (a: Group, b: Group) => b.added.localeCompare(a.added);

export const flagOfGroup = (g: Group) => (g.stage === 'attention' ? { kind: 'you', label: 'Needs your answers' } : g.stage === 'waiting' ? { kind: 'wait', label: 'Waiting for approval' } : undefined);
