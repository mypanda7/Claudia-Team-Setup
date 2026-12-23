export interface Notices { seen(name: string): boolean; mark(name: string): void; adopt(names: string[]): void; onMark?: (name: string) => void }
const PREFIX = 'hub-notice-seen:';

export function makeNotices(store: () => Pick<Storage, 'getItem' | 'setItem'> = () => localStorage): Notices {
  const memory = new Set<string>();
  const put = (name: string) => {
    memory.add(name);
    try {
      store().setItem(PREFIX + name, '1');
    } catch {
    }
  };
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
      put(name);
      this.onMark?.(name);
    },
    adopt(names) {
      names.forEach(put);
    },
  };
}

export const notices = makeNotices();
