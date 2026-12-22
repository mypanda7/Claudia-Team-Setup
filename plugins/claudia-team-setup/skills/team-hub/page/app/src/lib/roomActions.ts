import { copy } from '../copy';

export const roomActions = [
  ['rules', copy.chat.rules],
  ['invite', copy.chat.invite],
  ['edit', copy.edit.title],
  ['leave', copy.chat.leave],
  ['report', copy.chat.reportRoom],
] as const;
export type RoomAction = (typeof roomActions)[number][0];
