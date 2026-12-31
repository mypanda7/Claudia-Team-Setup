import type { MessageInfo } from '@app/shared';

export function setMine(list: MessageInfo['reactions'], emoji: string, on: boolean): MessageInfo['reactions'] {
  const at = list.find((r) => r.emoji === emoji);
  if (Boolean(at?.mine) === on) return list;
  if (!at) return [...list, { emoji, count: 1, mine: true }];
  return list.map((r) => (r === at ? { ...r, mine: on, count: r.count + (on ? 1 : -1) } : r)).filter((r) => r.count > 0);
}
