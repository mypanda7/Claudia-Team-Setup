import type { DeclineReason } from '@app/shared';
import { copy, fill } from '../../copy.ts';

export const waitLine = (name: string, days: number) => fill(days === 1 ? copy.chat.inviteWaitDay : copy.chat.inviteWaitDays, { name, days });

export const inviteError = (status?: number) => (status === 429 ? copy.chat.inviteTooMany : status === 400 ? copy.errors.email : copy.errors.generic);

export const declineLine = (reason?: DeclineReason, note?: string) => {
  if (!reason) return '';
  const n = (note ?? '').replace(/[\s\u3164\u2800\u115F\u1160\uFFA0\u17B4\u17B5]/g, '') ? note!.trim() : '';
  return fill(copy.direct.declineReasonLine, { pick: copy.direct.declineReasons[reason], note: n }).trim();
};

export const directName = (email: string | null | undefined, handle: string | null | undefined, gone: string) => email || handle || gone;

export const nameless = (d: { state: string; email?: string | null; other: { handle?: string | null }; invite?: boolean; emailInvite?: boolean }) =>
  d.state === 'declined' && !d.email && !d.other.handle ? (d.invite || d.emailInvite ? copy.direct.inviteTitleNoName : copy.direct.requestTitleNoName) : null;

export const acceptedKey = (payload: { invited?: unknown }) => (payload.invited ? 'inviteAccepted' : 'requestAccepted');
