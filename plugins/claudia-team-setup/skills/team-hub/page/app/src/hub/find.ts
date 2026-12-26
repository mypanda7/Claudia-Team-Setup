export const numberOf = (find: string) => /^#?(\d+)$/.exec(find)?.[1];
export function found(n: string | null, text: string, find: string) {
  const num = numberOf(find);
  if (num && (n === num || find.startsWith('#'))) return n === num;
  return !find || text.toLowerCase().includes(find);
}
