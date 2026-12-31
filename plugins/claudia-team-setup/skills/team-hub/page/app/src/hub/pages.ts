export const pages = { tech: 'Tech Team', sales: 'Sales Team', community: 'Community' } as const;
export type Page = 'chat' | 'settings' | 'trusted' | keyof typeof pages;

export function pageOf(hash: string): Page {
  const at = hash.slice(1);
  const named = at === 'tech-dashboard' ? 'tech' : at === 'sales-dashboard' ? 'sales' : at === 'community-dashboard' ? 'community' : at;
  return named === 'tech' || named === 'sales' || named === 'community' || named === 'settings' || named === 'trusted' ? named : 'chat';
}
export const pageIcons = { tech: '🛠️', sales: '💼', community: '💬' } as const;
