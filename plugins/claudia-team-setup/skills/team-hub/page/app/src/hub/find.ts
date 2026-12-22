export const numberOf = (find: string) => /^#(\d+)$/.exec(find)?.[1];
export function found(n: string | null, text: string, find: string) {
  const num = numberOf(find);
  return num ? n === num : !find || text.toLowerCase().includes(find);
}
