export const FIELDS = [['stage', 'Stage'], ['assigned', 'Assigned'], ['label', 'Label'], ['number', 'Task number'], ['text', 'Task text'], ['next', 'Next step'], ['group', 'Group']] as const;
export type Field = (typeof FIELDS)[number][0];
export interface Rule { field: Field; value: string }
export const NO_GROUP = 'No group';
export const UNASSIGNED = 'Unassigned';
const KEY = 'hub-board-filters';

interface Card { priority?: { on: boolean; why: string }; n: string | null; col: string; tags: string[]; heldForPush?: boolean; assigned?: string[]; working?: string[]; group?: string | null; piece: string; next: string | null }
const has = (text: string, value: string) => text.toLowerCase().includes(value.trim().toLowerCase());

function match(r: Card, { field, value }: Rule) {
  const names = [...(r.assigned ?? []), ...(r.working ?? [])];
  switch (field) {
    case 'stage': return r.col === value;
    case 'assigned': return value === UNASSIGNED ? names.length === 0 : names.includes(value);
    case 'label': return value === 'held' ? isHeld(r) : r.tags.includes(value);
    case 'number': return r.n === value.trim().replace(/^#/, '');
    case 'text': return has(r.piece, value);
    case 'next': return !!r.next && !/^(none|-)$/i.test(r.next) && has(r.next, value);
    case 'group': return value === NO_GROUP ? !r.group : r.group === value;
  }
}

const live = (rules: Rule[]) => rules.filter((x) => x.value.trim() !== '');
export const countRules = (rules: Rule[]) => live(rules).length;

export const passes = (r: Card, rules: Rule[]) => live(rules).every((x) => match(r, x));

export function readRules(text: string | null): Rule[] {
  try {
    const got: unknown = JSON.parse(text ?? '[]');
    if (!Array.isArray(got)) return [];
    return got.filter((x): x is Rule => !!x && typeof x === 'object' && FIELDS.some(([f]) => f === x.field) && typeof x.value === 'string');
  } catch {
    return [];
  }
}
export const loadRules = () => {
  try {
    return readRules(localStorage.getItem(KEY));
  } catch {
    return [];
  }
};
export const saveRules = (rules: Rule[]) => {
  try {
    localStorage.setItem(KEY, JSON.stringify(rules));
  } catch {
  }
};

export const CHOICES = [['priority', '\u2605 Priority tasks'], ['held', 'Held'], ['security', 'Security'], ['legal', 'Legal'], ['fixes', 'Fixes']] as const;
export type Choice = (typeof CHOICES)[number][0];
export const isPriority = (r: Pick<Card, 'priority' | 'col'>) => !!r.priority?.on && r.col !== 'done';
export const isHeld = (r: { tags: string[]; heldForPush?: boolean }) => r.tags.includes('held') || !!r.heldForPush;
export const inChoice = (r: Card, choice?: Choice) => !choice || (choice === 'priority' ? isPriority(r) : choice === 'held' ? isHeld(r) : r.tags.includes(choice));
export const choiceCount = (rows: Card[], choice?: Choice) => rows.filter((r) => r.col !== 'done' && inChoice(r, choice)).length;
