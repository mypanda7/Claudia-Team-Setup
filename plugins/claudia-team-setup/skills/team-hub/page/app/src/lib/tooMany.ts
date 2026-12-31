import { copy } from '../copy.ts';

export function tooManyLine(e: unknown) {
  const wait = Number((e as { data?: { wait?: unknown } | null } | null)?.data?.wait);
  if (!(wait > 0 && wait <= 3600)) return copy.signIn.tooManyUnknown;
  const n = Math.ceil(wait / 60);
  return copy.signIn.tooMany.replace('[time]', n <= 1 ? copy.signIn.waitMinute : n < 60 ? copy.signIn.waitMinutes.replace('[n]', String(n)) : copy.signIn.waitHour);
}
