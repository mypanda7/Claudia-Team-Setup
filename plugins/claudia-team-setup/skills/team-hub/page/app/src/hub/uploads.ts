import { BLOCKED_FILE_EXTENSIONS, MAX_FILE_BYTES } from '@app/shared';
import { toast } from '../components/ui';
import { shrinkPhoto } from '../features/chat/shrink';
import { copy } from '../copy';
import type { BoxText, Upload, UploadError } from '../features/chat/uploads';
import { api } from './api';
import { keep, release, take, unsent, upload } from './chat';

export const MAX_PICK = 10;

const WORDS = 'pc-hub-words';
let list: readonly Upload[] = keptWords();
function keptWords(): Upload[] {
  try {
    return (JSON.parse(sessionStorage.getItem(WORDS) ?? '[]') as Upload[]).map((u) => ({ ...u, error: 'other' }));
  } catch {
    return [];
  }
}
const subs = new Set<() => void>();
const watching = new Map<number, number>();
const PHOTO_MAX = 5 * 1024 * 1024;
const ids = new Map<string, string>();
const words = new Map<string, string>(list.map((u) => [u.sendId!, u.key]));
let queue: Promise<unknown> = Promise.resolve();

const emit = (next: readonly Upload[]) => {
  list = next;
  try {
    const kept = list.filter((u) => u.text != null && u.sentId == null)
      .map((u) => (list.some((f) => f.sendId === u.sendId && f.text == null) ? { ...u, why: 'lost' } : u));
    sessionStorage.setItem(WORDS, JSON.stringify(kept));
  } catch {   }
  subs.forEach((f) => f());
};
const has = (key: string) => list.some((u) => u.key === key);
const set = (key: string, patch: Partial<Upload>) => emit(list.map((u) => (u.key === key ? { ...u, ...patch } : u)));

export const uploads = () => list;

export function watchUploads(chatId: number, changed: () => void): () => void {
  subs.add(changed);
  watching.set(chatId, (watching.get(chatId) ?? 0) + 1);
  return () => {
    subs.delete(changed);
    watching.set(chatId, watching.get(chatId)! - 1);
    for (const u of list) if (u.groupId === chatId && u.sentId != null && !watching.get(chatId)) dropUpload(u.key);
  };
}

export function dropUpload(key: string) {
  ids.delete(key);
  emit(list.filter((u) => u.key !== key));
}

export function clearUnsent(chatId: number): void {
  for (const u of list) if (u.groupId === chatId && u.error) dropUpload(u.key);
}

export function removeText(key: string): (() => void) | undefined {
  const i = list.findIndex((x) => x.key === key);
  const u = list[i];
  if (!u || u.text == null || !u.error) return;
  dropUpload(key);
  return () => {
    if (!has(key)) emit([...list.slice(0, i), u, ...list.slice(i)]);
  };
}

async function post(sendId: string) {
  const mine = list.filter((u) => u.sendId === sendId);
  const text = mine.find((u) => u.text != null);
  const files = mine.filter((u) => ids.has(u.key));
  if (!text && !files.length) return unsent(words.get(sendId)!);
  for (const u of files) set(u.key, { error: undefined, progress: 100, sending: true });
  const clientId = words.get(sendId)!;
  try {
    const chatId = mine[0]!.groupId;
    const sent = await api.post<{ id: number }>(`/api/groups/${chatId}/messages`, { body: text?.text, clientId, files: files.map((u) => ids.get(u.key)!) });
    for (const u of [...files, ...(text ? [text] : [])]) {
      ids.delete(u.key);
      if (watching.get(chatId)) set(u.key, { sending: false, sentId: sent.id });
      else dropUpload(u.key);
    }
  } catch {
    for (const u of files) set(u.key, { sending: false, error: 'other' });
    if (text) set(text.key, { error: 'other' });
  }
}

async function prepare(file: File): Promise<File | null> {
  let out = file;
  const photo = ['image/jpeg', 'image/png', 'image/webp'].includes(file.type);
  if (photo) {
    const copies = await shrinkPhoto(file).catch(() => null);
    if (!copies) return toast(copy.chat.fileType), null;
    const small = copies.full ?? copies.thumb;
    out = new File([small], file.name, { type: small.type });
  }
  if (photo || file.type === 'image/gif') return out.size > PHOTO_MAX ? (toast(copy.chat.photoTooBig), null) : out;
  const blocked = BLOCKED_FILE_EXTENSIONS.includes(/\.([^.]+)$/.exec(file.name.trim())?.[1]?.toLowerCase() ?? '');
  if (file.size <= MAX_FILE_BYTES && !blocked) return out;
  toast(`${file.name}: ${blocked ? copy.chat.fileBlocked : copy.chat.fileTooBig}`);
  return null;
}

export async function sendInOrder(files: File[], _one: unknown, newKey: () => string, text?: BoxText) {
  if (!text) return;
  const q = take(text.groupId, !!text.replyTo);
  queue = queue.then(() => deliver(files.slice(0, MAX_PICK), newKey, text, q));
  await queue;
}

async function deliver(files: File[], newKey: () => string, text: BoxText, q: string | undefined) {
  const taken: { key: string; file: File }[] = [];
  for (const picked of files) {
    const file = await prepare(picked);
    if (file) taken.push({ key: newKey(), file });
  }
  const said = text.body;
  if (!said && !taken.length) return release(q);
  const sendId = newKey();
  const clientId = newKey();
  words.set(sendId, clientId);
  keep(clientId, q);
  const base = { groupId: text.groupId, preview: '', progress: 0, sendId };
  emit([...list, ...taken.map(({ key, file }) => ({ ...base, key, name: file.name })), ...(said ? [{ ...base, key: clientId, text: said }] : [])]);
  for (const { key, file } of taken) {
    if (!has(key)) continue;
    const got = await upload(file);
    if (!has(key)) continue;
    if ('error' in got) set(key, { error: got.error });
    else {
      ids.set(key, got.id);
      set(key, { progress: 100 });
    }
  }
  await post(sendId);
}

export function retryText(key: string) {
  const u = list.find((x) => x.key === key);
  if (!u?.error || !u.sendId) return;
  set(key, { error: undefined });
  queue = queue.then(() => post(u.sendId!));
}

export const startFile = (): UploadError | null => 'other';
export const startUpload = (): void => undefined;
export const startVideo = async (): Promise<UploadError | null> => 'other';
