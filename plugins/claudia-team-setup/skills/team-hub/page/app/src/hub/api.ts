import type { DirectSummary, DirectView, SyncResponse, UserStatus } from '@app/shared';
import { ApiError } from '../lib/api';
import { toast } from '../components/ui';
import { bubbles, chats, hasOlder, isOpen, keep, kept, loadMedia, marks, newestPage, olderPage, options, react, read, quoteOf, removeMessage, send, showing, shownText, take, type Chats } from './chat';
import { publish, sendFailed, sendHeld } from './Line';
import { isHeld, untilUnlocked } from './Confirm';
import { hubGet } from './link';
import { face, picture, type Picture } from './picture';
import { ROOMS, roomId, salesBelowTech } from './rooms';
import { copy } from '../copy';

const reacted = new Map<number, string>();

export { API_BASE, ApiError, APP_BASE, apiUrl, refusedWhileActing, uuid } from '../lib/api';
export const setActId = (id: number) => void id;

interface Row extends Picture { key: string; name: string; status: string; link: unknown; start?: unknown; attach?: unknown }

const STATUS: Record<string, string> = { busy: 'active', idle: 'inactive', off: 'offline', waiting: 'waiting' };

const LINK = /^claude:\/\/claude\.ai\/epitaxy\/local_[0-9a-f-]{36}$/;

const isUp = (c: string) => c !== c.toLowerCase();
export function initials(name: string) {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length > 1 && words[0] === 'AI') words.shift();
  const first = Array.from(words[0] || '?');
  if (first.length > 1 && first.every(isUp)) return first.slice(0, 2).join('');
  const caps = first.filter(isUp);
  if (caps.length === 2) return caps.join('');
  if (words.length > 1) return words.slice(0, 2).map((w) => Array.from(w)[0]).join('');
  return first.slice(0, 2).join('');
}

export type Contact = DirectSummary & { place: number; key: string; session: string; link?: string; room?: true; canStart?: boolean; attach?: string; asking?: boolean };
const ATTACH = /^[0-9a-f][0-9a-f-]{5,35}$/;
const chatId = (key: string) => {
  let h = 2166136261;
  for (const ch of key) h = Math.imul(h ^ ch.codePointAt(0)!, 16777619);
  return 1000 + ((h >>> 0) % 999000);
};
export const contact = (row: Row, i: number, chat: Chats): Contact => {
  const asking = (chat.convs[row.key] ?? []).some((m, _, c) => isOpen(m, c));
  return {
  key: row.key,
  session: row.status,
  link: typeof row.link === 'string' && LINK.test(row.link) ? row.link : undefined,
  canStart: row.start === true,
  attach: typeof row.attach === 'string' && ATTACH.test(row.attach) ? row.attach : undefined,
  id: chatId(row.key),
  place: i + 1,
  other: { id: chatId(row.key), handle: row.name, ...picture(row, initials(row.name)), status: (STATUS[row.status] ?? null) as UserStatus | null, shoutOut: null, shortIntro: null },
  state: 'open',
  asking,
  unread: !!chat.unread[row.key] || asking,
  count: chat.unread[row.key],
  lastAt: chat.convs[row.key]?.findLast((m) => m.from === 'them')?.at ?? '',
  };
};

export { roomId };

interface Team { project?: string; rows: Row[]; rooms?: Record<string, string[] | undefined> }
let team: Promise<Team> | undefined;
let until = 0;
function rows() {
  if (performance.now() >= until) team = undefined;
  return (team ??= ((until = Infinity), hubGet<Team>('/api/team').then(
    (t) => ((until = performance.now() + 3000), t),
    (e: unknown) => {
      team = undefined;
      throw e;
    },
  )));
}
export const projectName = () => rows().then((t) => t.project);
export const staleTeam = () => void (until = 0);
export async function contacts() {
  const [{ rows: all }, chat] = await Promise.all([rows(), chats()]);
  const latest = (key: string) => chat.convs[key]?.at(-1)?.at ?? '';
  const rooms = ROOMS.map((r) => ({ ...contact({ ...r, status: 'room', link: null }, 0, chat), id: r.id, room: true as const }));
  return salesBelowTech([...all.map((row, i) => contact(row, i, chat)), ...rooms].sort((a, b) => latest(b.key).localeCompare(latest(a.key))));
}

export async function chatAt(place: number, name?: string): Promise<number | null> {
  const all = (await contacts()).filter((c) => !c.room);
  const found = name === undefined ? all.filter((c) => c.place === place) : all.filter((c) => c.other.handle === name);
  return found.length === 1 ? found[0]!.id : null;
}

export async function roomMembers(id: number): Promise<Contact[] | null> {
  const room = ROOMS.find((r) => r.id === id);
  const keys = room && (await rows()).rooms?.[room.key];
  return keys ? (await contacts()).filter((c) => !c.room && keys.includes(c.key)) : null;
}

async function senders(who: Contact) {
  const all = who.room ? await contacts() : [];
  return (m: { from: string; who?: string; key?: string }) => {
    if (!who.room || m.from !== 'them' || !m.who) return who.other;
    const found = face(all, m.key);
    return { ...who.other, handle: m.who, avatar: found?.avatar ?? initials(m.who), avatarUrl: found?.avatarUrl ?? null };
  };
}

async function one(id: string) {
  const found = (await contacts()).find((c) => c.id === Number(id));
  if (!found) throw new ApiError(404, 'not_found');
  return found;
}

const bodies = new Map<number, string | null>();

async function conversation(id: string, visit = false) {
  const who = await one(id);
  const chat = await chats();
  const conv = chat.convs[who.key] ?? [];
  showing(who.id, conv);
  const wake = chat.held?.[who.key];
  const newest = conv.at(-1);
  const last = ((wake?.standin || (wake?.lost && who.key === 'devops' && !(newest?.from === 'me' && newest.state === 'queued'))) && conv.find((m) => m.id === wake.id)) || newest;
  publish(who.id, { name: who.other.handle!, status: who.session, row: who.key, link: who.link, canStart: who.canStart, attach: who.attach, readable: chat.readable, last, history: chat.history, restoreFailed: chat.restoreFailed, signInOut: chat.signInOut, wake: wake?.id === last?.id ? wake : undefined, tellsHeld: !!chat.held, unconfirmed: chat.push?.confirm });
  await loadMedia(who.key, conv);
  const said = (m: (typeof conv)[number]) => {
    const asked = m.answers && conv.find((x) => x.ask === m.answers);
    const picked = asked ? options(asked.text).find((o) => o.n === m.text.trim()) : undefined;
    if (picked) return { ...m, text: picked.label };
    return { ...m, text: shownText(m, conv) };
  };
  const shownAs = (m: (typeof conv)[number]) => ({ ...m, text: shownText(m, [m]) });
  const sender = await senders(who);
  const messages = conv.flatMap((m) => bubbles(who.key, said(m), sender(m)));
  marks(who.key, conv, { name: who.other.handle!, link: who.link });
  let more = false;
  if (visit && chat.readable) {
    if (conv.length) more = await hasOlder(who.key, conv[0]!.id);
    else {
      const page = await newestPage(who.key, (m) => bubbles(who.key, shownAs(m), sender(m)));
      if (page) (messages.push(...page.messages), (more = page.more));
    }
  }
  return { who, chat, messages, more };
}

async function answer(method: string, path: string, body?: unknown): Promise<unknown> {
  const route = path.split('?')[0]!;
  if (method === 'GET') {
    if (route === '/api/direct') return contacts();
    if (route === '/api/groups/mine' || route === '/api/notices' || route === '/api/me/ai-notices') return [];
    if (route === '/api/groups/mine/activity') return { rooms: [] };
    const direct = /^\/api\/direct\/(\d+)$/.exec(route);
    if (direct) return { ...(await one(direct[1]!)), muted: false, accepted: false, opened: true } satisfies DirectView;
    const chat = /^\/api\/groups\/(\d+)\/(history|sync)$/.exec(route);
    if (chat) {
      const query = new URLSearchParams(path.split('?')[1]);
      if (query.has('before')) {
        const who = await one(chat[1]!);
        const sender = await senders(who);
        const page = await olderPage(who.key, Number(query.get('before')), (m) => bubbles(who.key, { ...m, text: shownText(m, [m]) }, sender(m)));
        for (const m of page.messages) (bodies.set(m.id, m.body), reacted.set(m.id, m.reactions[0]?.emoji ?? ''));
        return { messages: page.messages, cursor: 0, more: page.more };
      }
      const { who, chat: all, messages, more } = await conversation(chat[1]!, chat[2] === 'history');
      const last = Math.max(0, ...messages.map((m) => m.id));
      const reworded = new Set(messages.filter((m) => bodies.has(m.id) && bodies.get(m.id) !== m.body).map((m) => m.id));
      const reacts = new Set(messages.filter((m) => reacted.has(m.id) && reacted.get(m.id) !== (m.reactions[0]?.emoji ?? '')).map((m) => m.id));
      for (const m of messages) (bodies.set(m.id, m.body), reacted.set(m.id, m.reactions[0]?.emoji ?? ''));
      if (chat[2] === 'history') {
        sendFailed(who.id, false);
        return { messages, cursor: last, more };
      }
      if (query.has('seen')) await read(who.key, all);
      const after = Number(query.get('after') ?? 0);
      const { other } = who;
      return {
        events: [], messages: messages.filter((m) => m.id > after || reworded.has(m.id) || reacts.has(m.id)), lastEventId: Math.max(after, last), online: 0, members: 2,
        vote: null, edit: null, requests: [], statuses: other.status ? [{ id: other.id!, status: other.status }] : [],
        myState: 'member', myRequest: null,
      } satisfies SyncResponse;
    }
  }
  const rx = /^\/api\/messages\/(\d+)\/reactions$/.exec(route);
  if (method === 'POST' && rx) {
    const n = Number(rx[1]);
    const emoji = (body as { emoji: string }).emoji;
    try {
      await react(n, reacted.get(n) === emoji ? '' : emoji);
    } catch {
      toast(copy.errors.generic);
    }
    return {};
  }
  const del = /^\/api\/messages\/(\d+)$/.exec(route);
  if (method === 'DELETE' && del) {
    await removeMessage(Number(del[1]));
    return {};
  }
  const post = /^\/api\/groups\/(\d+)\/messages$/.exec(route);
  if (method === 'POST' && post) {
    const draft = body as { body?: string; clientId: string; files?: string[]; replyTo?: number };
    if (!kept(draft.clientId)) keep(draft.clientId, take(Number(post[1]), !!draft.replyTo));
    const { key, id } = await one(post[1]!);
    try {
      const sent = await send(key, draft.body ?? '', draft.clientId, draft.files, draft.replyTo ? quoteOf(draft.replyTo) : null);
      sendFailed(id, false);
      sendHeld(id, false);
      if (sent.notReached.length) {
        const names = await rows().then(({ rows: r }) => sent.notReached.map((k) => r.find((x) => x.key === k)?.name ?? k), () => sent.notReached);
        toast(`Not reached: ${names.join(', ')}.`);
      }
      return sent;
    } catch (e) {
      sendHeld(id, isHeld(e));
      if (isHeld(e) && await untilUnlocked(id)) return answer(method, path, body);
      sendFailed(id, !isHeld(e) && !!draft.body);
      throw e;
    }
  }
  console.error('Team Hub: no answer for', method, route);
  throw new ApiError(404, 'not_found');
}

const ask = <T>(method: string, path: string, body?: unknown) => answer(method, path, body) as Promise<T>;

export const api = {
  get: <T>(p: string) => ask<T>('GET', p),
  post: <T>(p: string, b?: unknown) => ask<T>('POST', p, b),
  patch: <T>(p: string) => ask<T>('PATCH', p),
  put: <T>(p: string) => ask<T>('PUT', p),
  del: <T>(p: string) => ask<T>('DELETE', p),
};
