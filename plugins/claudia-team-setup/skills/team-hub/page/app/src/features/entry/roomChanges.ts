type JoinMode = 'public' | 'invite' | 'hidden' | 'confidential';

export interface RoomValues {
  name: string;
  emoji: string;
  pictureUrl: string | null;
  topic: string;
  description: string;
  rules: string;
  joinMode: JoinMode;
}

export interface TypedValues {
  name: string;
  emoji: string;
  picture: { url: string; blob?: unknown } | null;
  topic: { slug: string } | { newTopic: string } | null;
  description: string;
  rules: string;
  joinMode: JoinMode;
}

export function roomChanges(saved: RoomValues, typed: TypedValues): { body: Record<string, string>; picture: boolean } {
  const body: Record<string, string> = {};
  for (const k of ['name', 'description', 'rules'] as const) if (typed[k].trim() !== saved[k]) body[k] = typed[k].trim();
  if (typed.joinMode !== saved.joinMode) body.joinMode = typed.joinMode;
  if (!typed.picture && (saved.pictureUrl !== null || typed.emoji !== saved.emoji)) body.emoji = typed.emoji;
  if (!typed.topic) body.topic = '';
  else if ('newTopic' in typed.topic) body.newTopic = typed.topic.newTopic;
  else if (typed.topic.slug !== saved.topic) body.topic = typed.topic.slug;
  return { body, picture: typed.picture?.blob !== undefined };
}

export function saveRefusal(status: number, code: string): 'topicLimit' | 'saveLimit' | null {
  if (status !== 429) return null;
  return code === 'topic_limit' ? 'topicLimit' : 'saveLimit';
}
