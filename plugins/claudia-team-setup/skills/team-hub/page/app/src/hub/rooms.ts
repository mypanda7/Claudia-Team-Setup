export const ROOMS = [
  { key: 'entire', name: 'Entire Team', id: 101 },
  { key: 'tech', name: 'Tech Team', id: 102 },
  { key: 'sales', name: 'Sales Team', id: 104 },
  { key: 'advisors', name: 'Advisors', id: 103 },
];

export const roomId = (key: string) => ROOMS.find((r) => r.key === key)!.id;

export function salesBelowTech<T extends { key: string; room?: true }>(list: T[]): T[] {
  const sales = list.find((c) => c.room && c.key === 'sales');
  if (!sales) return list;
  const out = list.filter((c) => c !== sales);
  out.splice(out.findIndex((c) => c.room && c.key === 'tech') + 1, 0, sales);
  return out;
}
