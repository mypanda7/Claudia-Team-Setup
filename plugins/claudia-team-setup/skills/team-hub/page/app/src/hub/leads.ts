export const STAGES = [
  ['new', 'New'], ['contacted', 'Contacted'], ['discovery', 'Discovery'], ['proposal', 'Proposal Sent'], ['closing', 'Closing'],
  ['won', 'Won'], ['nurture', 'Nurture'], ['lost', 'Lost'], ['invalid', 'Not Valid'],
] as const;
export type Stage = (typeof STAGES)[number][0];
export const stageName = (s: Stage) => STAGES.find(([id]) => id === s)![1];

export const ORIGINS = [
  ['website', 'Website'], ['linkedin', 'LinkedIn'], ['facebook', 'Facebook'], ['viber', 'Viber'],
  ['whatsapp', 'WhatsApp'], ['telegram', 'Telegram'], ['call', 'Call'], ['sms', 'SMS'],
] as const;
export const originName = (o?: string) => ORIGINS.find(([id]) => id === o)?.[1];

export const TYPES = [['user', 'User'], ['partner', 'Partner'], ['community', 'Community']] as const;
export const typeName = (t: Lead['type']) => TYPES.find(([id]) => id === t)![1];
export const HOLDERS = [['lead-gen', 'Lead Gen'], ['lead-manager', 'Lead Manager'], ['lead-nurturer', 'Nurturer'], ['account-manager', 'Account Manager']] as const;
export const holderName = (h?: string) => HOLDERS.find(([id]) => id === h)?.[1];

export interface Lead {
  id: string; name: string; type: (typeof TYPES)[number][0]; origin: (typeof ORIGINS)[number][0];   source?: string; stage: Stage; dnc: boolean; added: string;
  country?: string; basis?: string; channel?: string; why?: string; campaign?: string; last?: string; next?: string; nextDate?: string;
  holder?: (typeof HOLDERS)[number][0]; vetted?: boolean;   fit?: string;
    rec?: string; msg?: string; okd?: string;
  notes: { at: string; who: string; text: string }[];
}

export function postHref(source: string) {
  try {
    const url = new URL(source);
    return url.protocol === 'http:' || url.protocol === 'https:' ? url.href : undefined;
  } catch {
    return undefined;
  }
}

export const matches = (l: Lead, find: string) => `${l.name} ${l.source ?? ''} ${l.next ?? ''} ${l.campaign ?? ''} ${holderName(l.holder) ?? ''}`.toLowerCase().includes(find);
export const byNext = (a: Lead, b: Lead) => (a.nextDate || '9999').localeCompare(b.nextDate || '9999') || b.added.localeCompare(a.added);

export function flagOfLead(l: Lead) {
  return l.dnc ? { kind: 'hold', label: 'Do not contact' } : undefined;
}

export const FIELDS = ['name', 'type', 'origin', 'source', 'country', 'why', 'campaign', 'next', 'nextDate', 'fit', 'holder'] as const;
export type Fields = Record<(typeof FIELDS)[number], string>;
export const fieldsOf = (l?: Lead): Fields => ({ name: '', type: 'user', origin: 'website', source: '', country: '', why: '', campaign: '', next: '', nextDate: '', fit: '', holder: 'lead-gen', ...Object.fromEntries(FIELDS.flatMap((k) => (l?.[k] ? [[k, l[k]]] : []))) });
export const changed = (was: Partial<Fields>, now: Fields): Partial<Fields> => Object.fromEntries(FIELDS.filter((k) => now[k].trim() !== was[k]).map((k) => [k, now[k].trim()]));
export const BAD_LINK = "That link doesn't look right. Use one starting with https://";
export const problem = (part: Partial<Fields>) => (part.name === '' ? 'Add a name for the lead.' : part.source && !postHref(part.source) ? BAD_LINK : '');

export type Act = 'send' | 'comment' | readonly [label: string, to: Stage];
const ACTS: Record<Stage, readonly Act[]> = {
  new: [['Mark as Valid', 'contacted'], ['Mark as Invalid', 'invalid'], 'comment', 'send'],
  contacted: ['send', 'comment', ['Move to Discovery', 'discovery'], ['Mark as Invalid', 'invalid']],
  discovery: ['send', 'comment', ['Send a proposal', 'proposal'], ['Move to Nurture', 'nurture']],
  proposal: ['send', 'comment', ['Move to Closing', 'closing'], ['Move to Lost', 'lost']],
  closing: ['send', 'comment', ['Mark as Won', 'won'], ['Mark as Lost', 'lost']],
  won: ['comment', ['Move to Nurture', 'nurture']],
  nurture: ['send', 'comment', ['Move to Contacted', 'contacted'], ['Mark as Lost', 'lost']],
  lost: ['comment', ['Reopen', 'new']],
  invalid: ['comment', ['Mark as Valid', 'new']],
};
export const messaging = (l: Lead) => !l.dnc && !!l.msg && ACTS[l.stage].includes('send');
export const actsOf = (l: Lead) => ACTS[l.stage].filter((a) => a !== 'send' || (messaging(l) && !l.okd));
