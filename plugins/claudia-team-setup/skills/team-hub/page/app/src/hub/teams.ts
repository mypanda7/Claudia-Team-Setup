const SALES = ['AI Sales Manager', 'Lead Gen Specialist', 'Lead Manager', 'Lead Nurturer', 'Account Manager', 'Community Manager', 'Ads Manager'];
const ADVISORY = ['AI Advisory Committee', 'Legal Team', 'GTM', 'Researcher', 'The Council'];
type Chat = { other: { handle?: string | null } };

export const teams = {
  words: { sales: 'Sales Team', tech: 'Tech Team', advisory: 'Advisory Team' },
  icons: { sales: '💼', tech: '🛠️', advisory: '🧭' },
  of: (c: Chat) => (SALES.includes(c.other.handle ?? '') ? 'sales' : ADVISORY.includes(c.other.handle ?? '') ? 'advisory' : 'tech'),
  top: (c: Chat) => c.other.handle === SALES[0],
} as const;
