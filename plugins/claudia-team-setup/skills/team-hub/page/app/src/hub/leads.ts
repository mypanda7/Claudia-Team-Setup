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

export interface Lead {
  id: string; name: string; type: 'user' | 'partner'; origin: (typeof ORIGINS)[number][0];   source?: string; stage: Stage; dnc: boolean; added: string;
  country?: string; basis?: string; channel?: string; why?: string; campaign?: string; last?: string; next?: string; nextDate?: string;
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

export const matches = (l: Lead, find: string) => `${l.name} ${l.source ?? ''} ${l.next ?? ''} ${l.campaign ?? ''}`.toLowerCase().includes(find);
export const byNext = (a: Lead, b: Lead) => (a.nextDate || '9999').localeCompare(b.nextDate || '9999') || b.added.localeCompare(a.added);

export function flagOfLead(l: Lead) {
  return l.dnc ? { kind: 'hold', label: 'Do not contact' } : undefined;
}
