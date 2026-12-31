import type { MessageInfo } from '@app/shared';
import { ApiError } from '../lib/api';
import { hubMedia, hubPost, hubSigned, hubUpload } from './link';
import { setQuestion } from './links';
import { draftOf } from './drafts';
import { session } from './session';
import type { UploadError } from '../features/chat/uploads';

export const plain = (t: string) => t.replace(/[\u{E0000}-\u{E007F}\u202A-\u202E\u2066-\u2069\u200E\u200F\u061C]/gu, '');

export interface HubMessage {
  id: string; from: 'me' | 'them'; text: string; at: string; state: string; files: { name: string }[];
  ask?: string; answers?: string; dropped?: boolean;
  typed?: true;
  closed?: boolean;
  who?: string;
  key?: string;
  other?: boolean;
  unconfirmed?: true;
  restored?: boolean;
  quote?: string;
  reaction?: string;
  run?: string;
  preview?: { name: string; url: string; v: number };
  hub?: true;
}
export interface Chats {
  readable: boolean; convs: Record<string, HubMessage[]>; unread: Record<string, number>;
  push?: {
    on?: boolean; listening: boolean; confirm?: boolean; state: 'waiting' | 'waking' | 'asked' | 'expired' | 'unanswered' | 'pushing' | null;
    direct?: boolean; blocked?: boolean; unlock?: { left: number }; release?: PushRelease | null;
  };
  held?: Record<string, { id: string; state?: string; restored?: true; unconfirmed?: true; skipped?: true; limit?: true; standin?: true; lost?: true }>;
  history?: 'aside' | 'blocked' | 'full' | 'write_failed';
  restoreFailed?: true;
  signInOut?: true;
  password?: boolean;
  noPassword?: boolean;
  update?: { state: null | 'running' | 'updated' | 'latest' | 'failed' | 'page'; version: string };
  phones?: { asking: number; events: PhoneEvent[] };
}

export interface PhoneEvent { id: string | number; kind: 'in' | 'wrong' | 'locked'; name: string }
export interface PhoneList {
  accept: { on: boolean; until?: string | null };
  waiting: { id: string; name: string; at: string }[];
  trusted: { id: string; name: string; last: string; self?: boolean; locked?: boolean; let?: string[] }[];
  push: { key: string } | null;
}
export type PhoneOp =
  | { op: 'switch'; on: boolean }
  | { op: 'approve'; id: string; pin: string }
  | { op: 'block' | 'unlock'; id: string }
  | { op: 'remove'; id: string; also?: true }
  | { op: 'rename'; id: string; name: string };

export interface PushRelease { digest: string; cards: string[]; repos: Partial<Record<PushRepo, string>>; view?: string; view_detail?: PushDetail }
export type PushRepo = 'project' | 'team';
export interface PushDetail {
  repos: { name: PushRepo; count: number; commits: { sha: string; subject: string }[]; paths: string[]; more: number; risky: string[]; cards: string[]; word?: string }[];
  public?: { commits: number; check: string };
}
export type PushAddresses = Partial<Record<PushRepo, { now: string | null; was: string | null }>>;

let cache: Promise<Chats> | undefined;
let until = 0;
export const freshChats = () => void (until = 0);
export function chats(): Promise<Chats> {
  if (performance.now() >= until) cache = undefined;
  return (cache ??= ((until = Infinity), hubSigned<Omit<Chats, 'readable'>>('/api/chat').then(
    (c) => ((until = performance.now() + 1000), { ...c, readable: true }),
    (e: unknown) => {
      cache = undefined;
      if (e instanceof ApiError && e.status === 403) return { readable: false, convs: {}, unread: {} };
      throw e;
    },
  )));
}

const numbers = new Map<string, number>();
const ids = new Map<number, string>();
let next = 1_000_000;
let before = 999_999;
let paging = false;
const num = (id: string) => {
  let n = numbers.get(id);
  if (n === undefined) numbers.set(id, (n = paging ? before-- : next++)), ids.set(n, id);
  return n;
};

export async function olderPage(row: string, first: number, mine: (m: HubMessage) => MessageInfo[]) {
  const at = ids.get(first)?.split(':')[0];
  if (!at) return { messages: [], more: false };
  try {
    const { status, body } = await hubPost('/api/chat/history', { row, before: at });
    const page = body as { msgs: HubMessage[]; more: boolean };
    if (status !== 200) return { messages: [], more: false };
    return { messages: bubblesOf(page.msgs, mine), more: page.more };
  } catch {
    return { messages: [], more: false };
  }
}

export function bubblesOf(msgs: HubMessage[], one: (m: HubMessage) => MessageInfo[]) {
  paging = true;
  try {
    return [...msgs].reverse().map(one).reverse().flat();
  } finally {
    paging = false;
  }
}

export async function hasOlder(row: string, first: string | undefined) {
  if (!first) return false;
  try {
    const { status, body } = await hubPost('/api/chat/history', { row, before: first });
    return status === 200 && (body as { msgs: unknown[] }).msgs.length > 0;
  } catch {
    return false;
  }
}

export async function newestPage(row: string, mine: (m: HubMessage) => MessageInfo[]) {
  try {
    const { status, body } = await hubPost('/api/chat/history', { row });
    const page = body as { msgs: HubMessage[]; more: boolean };
    return status === 200 ? { messages: bubblesOf(page.msgs, mine), more: page.more } : null;
  } catch {
    return null;
  }
}

export function clearedWords({ messages, files }: { messages?: number; files?: number }) {
  const part = (n: number | undefined, one: string) => (n ? [`${n} ${one}${n === 1 ? '' : 's'}`] : []);
  const parts = [...part(messages, 'message'), ...part(files, 'file')];
  return parts.length ? `Cleared ${parts.join(' and ')}.` : 'Cleared.';
}

export async function clearAll(row: string) {
  const { status, body } = await hubPost('/api/chat/clear', { row });
  if (status !== 200) throw new ApiError(status, 'server');
  cache = undefined;
  const fresh = await chats();
  const kept = new Set(Object.values(fresh.convs).flat().map((m) => m.id));
  for (const [id, n] of numbers) if (!kept.has(id.split(':')[0]!) && rowOf.get(n) === row) gone(n);
  return clearedWords(body as { messages?: number; files?: number });
}

export const fromOther = new Set<number>();

const PICTURE = /\.(png|jpe?g|gif|webp)$/i;
const VIDEO = /\.(mp4|m4v|mov)$/i;
const media = new Map<string, string | undefined>();
const failed = new Map<string, number>();

export async function loadMedia(row: string, conv: HubMessage[]) {
  const wanted = new Set<string>();
  for (const m of conv)
    for (const [index, f] of m.files.entries()) {
      if (!PICTURE.test(f.name) && !VIDEO.test(f.name)) continue;
      const at = `${row} ${m.id} ${index}`;
      wanted.add(at);
      if (media.has(at)) continue;
      try {
        const got = await hubMedia({ row, message: m.id, index });
        media.set(at, got && URL.createObjectURL(got));
      } catch {
        const tries = (failed.get(at) ?? 0) + 1;
        failed.set(at, tries);
        if (tries >= 3) media.set(at, undefined);
      }
    }
  for (const [at, url] of media)
    if (at.startsWith(`${row} `) && !wanted.has(at)) {
      if (url) URL.revokeObjectURL(url);
      media.delete(at);
    }
}

const said = new Map<number, { row: string; text: string; handle: string | null; at: string }>();
export const quoteOf = (n: number) => said.get(n)?.text ?? null;
const flat = (t: string) => t.replace(/\s+/g, ' ').trim();
function quoted(row: string, quote: string, reply: MessageInfo): MessageInfo['replyTo'] {
  const want = flat(quote), cut = want.endsWith('…');
  let best: [number, { handle: string | null; at: string }] | undefined;
  for (const [id, x] of said)
    if (id !== reply.id && x.row === row && x.at <= reply.createdAt && (!best || x.at >= best[1].at)
      && (cut ? flat(x.text).startsWith(want.slice(0, -1)) : flat(x.text) === want)) best = [id, x];
  return best ? { id: best[0], handle: best[1].handle, body: quote, deleted: false, removedByStaff: false } : null;
}
type Sender = { id: number | null; handle: string | null; avatar: string | null; avatarUrl?: string | null };

const rowOf = new Map<number, string>();
const runs = new Map<string, Set<number>>();
export function bubbles(row: string, m: HubMessage, them: Sender): MessageInfo[] {
  const out = bubbles0(row, m, them);
  if (m.run) {
    const all = runs.get(m.run) ?? new Set<number>();
    runs.set(m.run, all.add(out[0]!.id));
    Object.assign(out[0]!, { replaces: [...all].filter((n) => n < out[0]!.id) });
  }
  if (m.quote) out[0] = { ...out[0]!, replyTo: quoted(row, m.quote, out[0]!) ?? { id: 0, handle: them.handle, body: m.quote, deleted: false, removedByStaff: false } };
  for (const b of out) {
    rowOf.set(b.id, row);
    const text = b.body || b.media?.alt;
    if (text) said.set(b.id, { row, text, handle: b.handle, at: m.at });
  }
  return out;
}
function bubbles0(row: string, m: HubMessage, them: Sender): MessageInfo[] {
  const shown = m.files.flatMap((f, index) => {
    const url = media.get(`${row} ${m.id} ${index}`);
    return url ? [{ url, name: f.name, index }] : [];
  });
  const named = m.files.filter((_, index) => !shown.some((x) => x.index === index)).map((f) => f.name);
  const first = message({ ...m, files: named.map((name) => ({ name })) }, them);
  if (!shown.length) return [first];
  return shown.map((x, i) => ({
    ...(i ? { ...first, id: num(`${m.id}:${x.index}`), body: null } : first),
    media: { url: x.url, alt: x.name, kind: VIDEO.test(x.name) ? ('video' as const) : ('upload' as const), nudity: false },
    ...(shown.length > 1 && { send: m.id }),
  }));
}

export const message = (m: HubMessage, them: Sender): MessageInfo => ({
  id: m.other ? (fromOther.add(num(m.id)), num(m.id)) : num(m.id),
  ...(m.from === 'me' ? { userId: 1, handle: 'You', avatar: '👤' } : { userId: them.id, handle: them.handle, avatar: them.avatar }),
  avatarUrl: m.from === 'me' ? null : (them.avatarUrl ?? null),
  body: [plain(m.text), ...m.files.map((f) => f.name)].filter(Boolean).join('\n'),
  replyTo: null,
  media: null,
  mediaHidden: false,
  isVoteReply: false,
  reactions: m.reaction ? [{ emoji: m.reaction, count: 1, mine: true }] : [],
  createdAt: m.at,
  deleted: false,
  reportable: false,
  removedByStaff: false,
  removal: null,
  ai: null,
});

export interface Mark { row: string; again?: string; drop?: string; restored?: boolean; discard?: string; options?: Option[]; preview?: HubMessage['preview']; show?: number; typed?: Asker }
export interface Asker { name: string; link?: string }

export interface Option { n: string; label: string }
const MARKER = /(?:^[ \t]*(\d)(?:[ \t]*=[ \t]*|[.)][ \t]+)|(?<=[ \t(:,;])(\d)(?:[ \t]*=[ \t]*|\)[ \t]+))(?=\S)/g;
function inLine(line: string): { found: Option[]; whole: boolean; starts?: boolean } {
  const at = [...line.matchAll(MARKER)];
  const first = at[0];
  if (!first || (at.length === 1 && first.index)) return { found: [], whole: false };
  let rest = '';
  const found = at.map((m, i) => {
    let label = line.slice(m.index + m[0].length, at[i + 1]?.index).trim();
    if (i === at.length - 1 && at.length > 1) {
      const end = /[.?!](?=\s|$)/.exec(label);
      if (end) (rest = label.slice(end.index + 1).trim()), (label = label.slice(0, end.index));
    }
    if (at.length > 1) label = label.replace(/(?:[\s,;/.]|\bor)+$/, '');
    if (label.split(')').length > label.split('(').length) label = label.replace(/\)$/, '');
    return { n: (m[1] ?? m[2])!, label };
  });
  return { found, whole: !first.index && !rest, starts: !first.index };
}
function answerBlock(text: string) {
  const lines = text.split(/\r?\n/);
  const end = lines.findIndex((l) => /^\s*(?:More info|Preview):/.test(l));
  const head = end < 0 ? lines : lines.slice(0, end);
  const run: number[] = [];
  for (let i = head.length - 1; i >= 0; i--) {
    if (inLine(head[i]!).starts) run.unshift(i);
    else if (run.length && head[i]!.trim()) break;
  }
  const inline = head.filter((l) => (l.match(/(?:^\s*|[ \t(:,;])\d[ \t]*=/g)?.length ?? 0) > 1);
  const facts = inline.length > 0 && !run.some((i) => /^\s*\d\s*=/.test(head[i]!));
  if (facts) run.length = 0;
  const found = (facts ? inline : run.length ? run.map((i) => head[i]!) : head).flatMap((l) => inLine(l).found);
  const unique = found.filter((o, i) => found.findIndex((x) => x.n === o.n) === i);
  return { lines, run, choices: run.length && unique.length < found.length ? [] : unique };
}
export const options = (text: string): Option[] => answerBlock(text).choices;
export const previewName = (text: string) => /^[ \t]*Preview:[ \t]*(\S.*?)[ \t]*$/i.exec(text.trimEnd().split(/\r?\n/).pop()!)?.[1];
export const isTaken = (q: string) => taken.has(q);
export const isOpen = (m: HubMessage, conv: HubMessage[]) => !!m.ask && !m.dropped && !m.closed && !conv.some((a) => a.answers === m.ask);
export function shownText(m: HubMessage, conv: HubMessage[]) {
  const text = plain(m.text);
  const q = m.ask;
  if (!q) return text;
  const open = isOpen(m, conv) && !taken.has(q);
  const { lines, run, choices } = answerBlock(text);
  const whole = new Set(choices.length ? run.filter((i) => inLine(lines[i]!).whole) : []);
  setQuestion(num(m.id), {
    block: new Map(run.map((i) => [lines[i]!.trim(), !open && whole.has(i) ? inLine(lines[i]!).found : null])),
    picked: conv.find((a) => a.answers === q)?.text?.trim() ?? (taken.has(q) && !unsentPicks.has(q) ? tried.get(q)?.n : undefined),
  });
  if (!open) return text;
  const named = previewName(text) ? text.trimEnd().split(/\r?\n/).length - 1 : -1;
  return lines.filter((_, i) => (m.typed || !whole.has(i)) && i !== named).join('\n').trim() || text;
}
const tried = new Map<string, { row: string; n: string; clientId: string }>();
const unsentPicks = new Set<string>();
export const missed = (q: string) => (unsentPicks.has(q) ? tried.get(q) : undefined);
const dropReply = () => void (typeof dispatchEvent === 'function' && dispatchEvent(new Event('pc-hub-answer')));
export async function answerWith(row: string, q: string, n: string) {
  if (taken.has(q) || (typeof document !== 'undefined' && document.documentElement.hasAttribute('data-hub-off'))) return;
  dropReply();
  const last = tried.get(q);
  const clientId = last?.n === n ? last.clientId : crypto.randomUUID();
  tried.set(q, { row, n, clientId });
  unsentPicks.delete(q);
  keep(clientId, q);
  const sending = send(row, n, clientId);
  changed();
  await sending.catch((e: unknown) => {
    unsentPicks.add(q);
    if ((e as ApiError).code === 'confirm') dispatchEvent(new Event('pc-hub-confirm'));
  });
  changed();
}
export const under = new Map<number, Mark>();

let hidden: CSSStyleSheet | undefined;
function gone(n: number) {
  under.delete(n);
  if (typeof document === 'undefined' || !document.adoptedStyleSheets) return;
  if (!hidden) document.adoptedStyleSheets = [...document.adoptedStyleSheets, (hidden = new CSSStyleSheet())];
  hidden.insertRule(`#m${n} { display: none !important; }`);
}

function target(q: HubMessage, conv: HubMessage[]) {
  const name = previewName(q.text);
  return name ? conv.findLast((x) => x.preview?.name === name) : undefined;
}

export function marks(row: string, conv: HubMessage[], who?: Asker) {
  for (const [n, mark] of under) if (mark.row === row && mark.discard && !conv.some((m) => m.id === mark.discard)) gone(n);
  let moved = false;
  for (const m of conv) {
    const lost = m.from === 'me' && m.state === 'expired' && m.text && !m.files.length
      && !conv.some((x) => x !== m && x.from === 'me' && x.state !== 'expired' && x.text === m.text && x.at >= m.at);
    const open = isOpen(m, conv);
    const choices = open ? options(m.text) : [];
    const mark: Mark = {
      row,
      ...(lost && { again: m.text }),
      ...(open && { drop: m.ask }),
      ...(choices.length && { options: choices }),
      ...(open && m.typed && who && { typed: who }),
      ...(m.restored && (m.from === 'me' || open) && { restored: true }),
      ...(m.restored && m.from === 'me' && m.state === 'queued' && { discard: m.id }),
      ...(m.preview && { preview: m.preview }),
      ...(open && target(m, conv) && { show: num(target(m, conv)!.id) }),
    };
    if (m.preview && under.get(num(m.id))?.preview?.v !== m.preview.v) moved = true;
    if (Object.keys(mark).length > 1) under.set(num(m.id), mark);
    else under.delete(num(m.id));
  }
  if (moved) changed();
}

async function act(path: string, op: object) {
  const { status, body } = await hubPost(path, op);
  cache = undefined;
  if (status !== 200) throw new ApiError(status, (body as { error?: unknown } | null)?.error === 'confirm' ? 'confirm' : 'server');
}
export async function react(n: number, emoji: string) {
  const row = rowOf.get(n);
  const id = ids.get(n)?.split(':')[0];
  if (!row || !id) throw new ApiError(404, 'unknown_message');
  await act('/api/chat/react', { row, id, emoji });
}
export async function removeMessage(n: number) {
  const row = rowOf.get(n);
  const id = ids.get(n)?.split(':')[0];
  if (!row || !id) throw new ApiError(404, 'unknown_message');
  await act('/api/chat/delete', { row, id });
  for (const [k, v] of ids) if (v.split(':')[0] === id) gone(k);
}
export const sendAgain = (row: string, text: string) => act('/api/chat/send', { row, text: plain(text), clientId: crypto.randomUUID() });
async function pushPost(path: string, data: object) {
  const { status, body } = await hubPost(path, data);
  cache = undefined;
  const error = (body as { error?: unknown } | null)?.error;
  if (status !== 200) throw new ApiError(status, typeof error === 'string' ? error : 'server', body);
  return body;
}
export const askPush = (rows: string[], rev: string, release?: { digest: string; view: string }) =>
  pushPost('/api/board/push', release ? { rows, rev, release, pin: '' } : { rows, rev });
export const confirmAddress = (view: string) => pushPost('/api/board/push/confirm', { view });
export { hubVersion } from './link';
export const phoneList = () => hubSigned<PhoneList>('/api/phones');
export const phoneOp = (op: PhoneOp) => pushPost('/api/phones', op) as Promise<{ removed?: number }>;
export const askUpdate = () => pushPost('/api/update', {});
export const dismiss = (q: string) => act('/api/chat/drop', { q });
export const discard = async (id: string) => (await act('/api/chat/discard', { id }), gone(num(id)));
export const retry = (id: string) => act('/api/chat/retry', { id });
export const signInAgain = () => act('/api/chat/retry', { signIn: true });

interface Question { q: string; line: string }
const asks = new Map<number, { shown?: Question; cancelled?: string; all?: Question[]; picked?: string }>();
const taken = new Set<string>();
const written = new Map<string, string | undefined>(askedBefore());
function askedBefore(): [string, string | undefined][] {
  try {
    return JSON.parse(sessionStorage.getItem('pc-hub-asked') ?? '[]') as [string, string | undefined][];
  } catch {
    return [];
  }
}
const listeners = new Set<() => void>();
const changed = () => listeners.forEach((f) => f());
export const onAnswering = (f: () => void) => (listeners.add(f), () => void listeners.delete(f));

export function answering(chatId: number): Question | undefined {
  const a = asks.get(chatId);
  const q = a?.shown?.q;
  return q && a!.all!.some((x) => x.q === q) && q !== a!.cancelled && !taken.has(q) ? a!.shown : undefined;
}

const drafting = () => Boolean((document.getElementById('composer') as HTMLTextAreaElement | null)?.value || document.querySelector('.pc-composer .pc-held'));

const LINE = 'pc-hub-line:';
function keepLine(chatId: number, q?: string): void {
  try {
    if (q) sessionStorage.setItem(LINE + chatId, q);
    else sessionStorage.removeItem(LINE + chatId);
  } catch {   }
}
function keptLine(chatId: number): string | null {
  try {
    return sessionStorage.getItem(LINE + chatId);
  } catch {
    return null;
  }
}

export function showing(chatId: number, conv: HubMessage[]) {
  const a = asks.get(chatId) ?? {};
  asks.set(chatId, a);
  a.all = conv.filter((x) => isOpen(x, conv) && !x.typed)
    .map((x) => ({ q: x.ask!, line: x.text.trim().split('\n')[0]! }));
  const draft = draftOf(chatId, session.me!.id);
  const back = draft && !a.shown && a.all.find((x) => x.q === keptLine(chatId));
  if (back) a.shown = back;
  if (!document.hidden && !draft && !drafting()) a.shown = a.all.find((x) => x.q === a.picked) ?? a.all.at(-1);
  const q = a.shown?.q;
  if (q && q !== a.cancelled && !taken.has(q)) keepLine(chatId, q);
  changed();
}

export function pickAnswer(q: string) {
  for (const [chatId, a] of asks) {
    const found = a.all?.find((x) => x.q === q);
    if (found) (a.picked = q), (a.shown = found), (a.cancelled = undefined), keepLine(chatId, q);
  }
  dropReply();
  changed();
}

export function cancelAnswer(chatId: number) {
  const a = asks.get(chatId);
  if (a) (a.cancelled = a.shown?.q), (a.picked = undefined);
  keepLine(chatId);
  changed();
}

export function take(chatId: number, replying = false) {
  const q = replying ? undefined : answering(chatId)?.q;
  if (q) taken.add(q);
  const a = asks.get(chatId);
  if (a) {
    a.cancelled = a.picked = undefined;
    if (a.shown?.q !== a.all?.at(-1)?.q) a.shown = undefined;
  }
  keepLine(chatId);
  changed();
  return q;
}
export function release(q: string | undefined) {
  if (q && taken.delete(q)) changed();
}
export const kept = (clientId: string) => written.has(clientId);
export function keep(clientId: string, q: string | undefined): void {
  written.set(clientId, q);
  try {
    sessionStorage.setItem('pc-hub-asked', JSON.stringify([...written]));
  } catch {   }
}
export const unsent = (clientId: string) => release(written.get(clientId));

export async function send(row: string, text: string, clientId: string, files: string[] = [], quote?: string | null) {
  const q = written.get(clientId);
  if (q) taken.add(q);
  let answered = false;
  try {
    const answer = await hubPost('/api/chat/send', { row, text: plain(text), clientId, ...(q && { q }), ...(files.length && { files }), ...(quote?.trim() && { quote: quote.slice(0, 200) }) });
    const got = answer.body as { msg: HubMessage; error?: string; notReached?: string[] };
    if (answer.status !== 200) throw new ApiError(answer.status, got?.error ?? 'server');
    answered = got.msg.answers === q;
    cache = undefined;
    return { id: num(got.msg.id), notReached: got.notReached ?? [] };
  } finally {
    if (!answered) release(q);
  }
}

const PHOTO = /^(image\/(png|jpeg|gif|webp)|video\/(mp4|x-m4v|quicktime))$/;

export async function upload(file: File): Promise<{ id: string } | { error: UploadError }> {
  const kind = PHOTO.test(file.type) || (!file.type && VIDEO.test(file.name)) ? 'photo' : 'file';
  try {
    const name = Array.from(file.name).slice(-200).join('') || 'file';
    const { status, body } = await hubUpload({ kind, name, bytes: await file.arrayBuffer() });
    if (status === 200) return { id: (body as { file: string }).file };
    const why: Record<number, UploadError> = { 413: 'too_big', 415: kind === 'photo' ? 'type' : 'blocked', 429: 'limit', 507: 'full' };
    return { error: why[status] ?? 'other' };
  } catch {
    return { error: 'other' };
  }
}

export async function read(row: string, from: Chats) {
  const upTo = from.convs[row]?.at(-1)?.id;
  if (!upTo || !from.unread[row]) return;
  await hubPost('/api/chat/read', { row, upTo }).catch(() => undefined);
  cache = undefined;
}
