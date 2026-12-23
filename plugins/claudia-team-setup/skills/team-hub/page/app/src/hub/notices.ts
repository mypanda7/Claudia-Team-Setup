export interface Notices { seen(name: string): boolean; mark(name: string): void }
const PREFIX = 'hub-notice-seen:';

export function makeNotices(store: () => Pick<Storage, 'getItem' | 'setItem'> = () => localStorage): Notices {
  const memory = new Set<string>();
  return {
    seen(name) {
      if (memory.has(name)) return true;
      try {
        return store().getItem(PREFIX + name) === '1';
      } catch {
        return false;
      }
    },
    mark(name) {
      memory.add(name);
      try {
        store().setItem(PREFIX + name, '1');
      } catch {
      }
    },
  };
}

export const notices = makeNotices();
