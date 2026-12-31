import { copy } from '../copy';
import { ApiError } from '../lib/api';
import { clearBanner, getDevice, putDevice, type Device } from './device';

export const door = () => (typeof document === 'undefined' ? undefined : document.documentElement?.dataset?.door);
const phone = door() === 'phone';
const port = phone ? '' : location.port;

const given = new URLSearchParams(location.hash.slice(1));
let key = (!phone && given.get('k')) || '';
const code = phone ? null : given.get('p');
const full = given.has('full');
try {
  if (key) sessionStorage.setItem('hk', key);
  else if (!phone) key = sessionStorage.getItem('hk') ?? '';
} catch {
}
if (given.has('k') || given.has('p')) history.replaceState(null, '', location.pathname);
else if (location.search) history.replaceState(null, '', location.pathname + location.hash);

const hex = (bytes: ArrayBuffer) => Array.from(new Uint8Array(bytes), (b) => b.toString(16).padStart(2, '0')).join('');
const utf8 = (text: string) => new TextEncoder().encode(text);
const sha = async (bytes: BufferSource) => hex(await crypto.subtle.digest('SHA-256', bytes));
const newNonce = () => hex(crypto.getRandomValues(new Uint8Array(16)).buffer);

const hmacKey = (bytes: BufferSource) => crypto.subtle.importKey('raw', bytes, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
const sign = async (hmac: CryptoKey, text: string) => hex(await crypto.subtle.sign('HMAC', hmac, utf8(text)));
const mac = async (text: string) => sign(await hmacKey(utf8(key)), text);

let device: Device | undefined;
const loaded = getDevice().then((d) => (device = d));
let adopted: Pairing | undefined;

let restarted = false;
export const isRestarted = () => restarted;
export const downWords = (offline: string) => (restarted ? 'Claudia restarted. Open it again with /claudia-team-setup:team-hub.' : offline);
const heard = (now: boolean) => {
  if (now === restarted) return;
  restarted = now;
  if (typeof document !== 'undefined') document.documentElement.toggleAttribute('data-hub-off', now);
  copy.chat.reconnecting = downWords("Can't reach Claudia. Statuses are out of date.");
  dispatchEvent(new Event('pc-hub-restarted'));
};

async function health(again = true): Promise<string> {
  const nonce = newNonce();
  const answer = await fetch('/api/health', {
    headers: { 'X-Hub-Nonce': nonce, 'X-Hub-Proof': await mac(`team-hub|c|${port}|${nonce}`) },
  });
  heard(answer.status === 403);
  if (answer.status === 403 && again && device && typeof (await login()) === 'object') return health(false);
  if (!answer.ok) return '';
  const got = (await answer.json()) as { app: string; version: string; proof: string };
  return got.app === 'team-hub' && got.proof === (await mac(`team-hub|s|${port}|${nonce}|${__HUB_PROJECT__ || document.documentElement.dataset.project}|${got.version}`)) ? got.version : '';
}

export const hubVersion = async () => (phone ? '' : health().catch(() => ''));

let proof: Promise<boolean> | undefined;
export function proven(): Promise<boolean> {
  if (phone) return Promise.resolve(true);
  return (proof ??= health()
    .then(Boolean)
    .catch(() => (heard(false), false))
    .then((ok) => (ok || (proof = undefined), ok)));
}

interface Pairing { id: string; seal: CryptoKey; seq: number }

const STORE = 'hp';
interface Saved { key: string; id: string; seal: string; seq: number }
let saved: Saved | undefined;
const keep = () => {
  try {
    if (saved) sessionStorage.setItem(STORE, JSON.stringify(saved));
  } catch {
  }
};
const forget = () => {
  saved = undefined;
  try {
    sessionStorage.removeItem(STORE);
  } catch {
  }
};
const seal = (text: string) => hmacKey(Uint8Array.from(text.match(/../g) ?? [], (h) => parseInt(h, 16)));

let goodbye: { id: string; headers: Record<string, string> } | undefined;
async function pairingOf(id: string, secret: string, seq: number): Promise<Pairing> {
  const own = await seal(secret);
  const nonce = newNonce();
  const sig = await sign(own, `team-hub-chat|POST|/api/chat/bye|${port}|${id}|0|${nonce}|${await sha(utf8(''))}`);
  goodbye = { id, headers: { 'Content-Type': 'application/json', 'X-Hub-Nonce': nonce, 'X-Hub-Pair': id, 'X-Hub-Sig': sig } };
  return { id, seal: own, seq };
}
globalThis.addEventListener?.('pagehide', (e) => {
  if (e.persisted || !device || !saved || goodbye?.id !== saved.id) return;
  void fetch('/api/chat/bye', { method: 'POST', keepalive: true, headers: { ...goodbye.headers, 'X-Hub-Seq': String(saved.seq) } }).catch(() => undefined);
});

let holding: string | undefined;
let wanting: string | undefined;
const turn = Math.random();
let taken = false;
const tabs = typeof BroadcastChannel === 'function' ? new BroadcastChannel('team-hub-pairing') : undefined;
(tabs as { unref?: () => void } | undefined)?.unref?.();
if (tabs)
  tabs.onmessage = ({ data }: MessageEvent<{ ask?: string; turn?: number; held?: string }>) => {
    if (data.ask && (data.ask === holding || (data.ask === wanting && turn < data.turn!))) tabs.postMessage({ held: data.ask });
    if (data.held && data.held === wanting) taken = true;
  };

async function resume(): Promise<Pairing | undefined> {
  let was: Saved;
  try {
    was = JSON.parse(sessionStorage.getItem(STORE) ?? '') as Saved;
  } catch {
    return undefined;
  }
  if (!was || was.key !== key || typeof was.id !== 'string' || typeof was.seal !== 'string' || !Number.isSafeInteger(was.seq)) return forget(), undefined;
  if (tabs) {
    wanting = was.id;
    tabs.postMessage({ ask: was.id, turn });
    await new Promise((done) => setTimeout(done, 250));
    wanting = undefined;
    if (taken) return forget(), undefined;
  }
  saved = was;
  holding = was.id;
  return pairingOf(was.id, was.seal, was.seq);
}
export interface Attached { kind: 'photo' | 'file'; name: string; bytes: ArrayBuffer }

async function send(method: 'GET' | 'POST', path: string, data?: object, paired?: Pairing, file?: Attached, raw?: boolean, extra?: Record<string, string>, bare?: boolean) {
  if (phone && !paired) throw new ApiError(0, 'network');
  const anon = !paired && (bare || !key);
  if (method === 'POST') proof = undefined;
  if (!anon && !(await proven())) throw new ApiError(0, 'network');
  let shut = false;
  try {
    const nonce = newNonce();
    const body = file ? file.bytes : data && JSON.stringify(data);
    const digest = await sha(typeof body === 'object' ? body : utf8(body ?? ''));
    const name = file && encodeURIComponent(file.name);
    const headers: Record<string, string> = { 'X-Hub-Nonce': nonce };
    if (!anon && !phone) headers['X-Hub-Proof'] = await mac(`team-hub|p|${port}|${method}|${path}|${nonce}|${digest}`);
    if (body) Object.assign(headers, { 'Content-Type': file ? 'application/octet-stream' : 'application/json', 'X-Hub-Hash': digest });
    if (file) Object.assign(headers, { 'X-Hub-Kind': file.kind, 'X-Hub-Name': name });
    if (extra) Object.assign(headers, extra);
    if (paired) {
      const seq = ++paired.seq;
      if (saved?.id === paired.id) (saved.seq = seq, keep());
      Object.assign(headers, {
        'X-Hub-Pair': paired.id,
        'X-Hub-Seq': String(seq),
        'X-Hub-Sig': await sign(paired.seal, `team-hub-chat|${method}|${path}|${port}|${paired.id}|${seq}|${nonce}|${digest}` + (file ? `|${file.kind}|${name}` : '')),
      });
    }
    const res = await fetch(path, { method, headers, body });
    shut = !!paired && res.status === (phone ? 404 : 403);
    const got = await res.arrayBuffer();
    const proved = `team-hub|r|${port}|${nonce}|${await sha(got)}`;
    if (!anon && res.headers.get('X-Hub-Body-Proof') !== (paired ? await sign(paired.seal, proved) : await mac(proved))) throw new Error('unproven');
    const body2 = raw && res.status === 200 ? new Blob([got], { type: res.headers.get('Content-Type') ?? '' }) : (JSON.parse(new TextDecoder().decode(got)) as unknown);
    if (method === 'POST' && res.status === 403 && (body2 as { error?: unknown }).error === 'confirm' && path !== '/api/board/push' && path !== '/api/update' && path !== '/api/notices' && path !== '/api/leads' && !(path === '/api/groups' && (data as { op?: string } | undefined)?.op === 'submit') && !(path === '/api/chat/send' && (data as { row?: string }).row === 'devops'))
      dispatchEvent(new Event('pc-hub-confirm'));
    return { status: res.status, body: body2 };
  } catch {
    if (shut && saved?.id === paired?.id) forget();
    proof = undefined;
    if (!anon) await proven();
    throw shut ? new ApiError(403, 'bad_sig') : new ApiError(0, 'network');
  }
}

export async function hubGet<T>(path: string): Promise<T> {
  const answer = await (phone ? signed('GET', path) : send('GET', path));
  if (answer.status !== 200) throw new ApiError(0, 'network');
  return answer.body as T;
}

const HEX = (n: number) => new RegExp(`^[0-9a-f]{${n}}$`);
type Login = { pairing: Pairing } | 'none' | 'removed' | 'down';
let signing: Promise<Login> | undefined;

async function claim(d: Device, path: string, nonce = newNonce()): Promise<RequestInit> {
  const stamp = String(Math.floor(Date.now() / 1000));
  const proof = await sign(d.key, `team-hub|m|${port}|POST|${path}|${stamp}|${nonce}|${d.id}`);
  return { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Hub-Phone': d.id, 'X-Hub-Time': stamp, 'X-Hub-Nonce': nonce, 'X-Hub-Phone-Proof': proof } };
}
async function isOut(): Promise<boolean> {
  try {
    const res = await fetch('/api/phone/state', await claim(device!, '/api/phone/state'));
    return res.status === 200 && ((await res.json()) as { state?: unknown }).state === 'out';
  } catch {
    return false;
  }
}
async function leave(): Promise<never> {
  device = undefined;
  forget();
  await putDevice(undefined as unknown as Device);
  location.replace('/');
  return new Promise(() => undefined);
}
const AGAIN = 30_000;
async function askAgain(): Promise<'down'> {
  try {
    if (Date.now() - Number(sessionStorage.getItem('sent-to-ask')) < AGAIN) return 'down';
    const res = await fetch('/api/phone/state', { method: 'POST', headers: { 'Content-Type': 'application/json' }, cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(15_000) });
    const { state } = (await res.json()) as { state?: unknown };
    if (res.status !== 200 || (state !== 'open' && state !== 'closed')) return 'down';
    sessionStorage.setItem('sent-to-ask', String(Date.now()));
  } catch {
    return 'down';
  }
  location.replace('/');
  return new Promise(() => undefined);
}
function login(): Promise<Login> {
  return (signing ??= (async (): Promise<Login> => {
    const d = device;
    if (!d) return 'none';
    try {
      const nonce = newNonce();
      const stamp = String(Math.floor(Date.now() / 1000));
      const res = phone ? await fetch('/api/phone/login', await claim(d, '/api/phone/login', nonce)) : await fetch('/api/device/login', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Hub-Nonce': nonce,
          'X-Hub-Time': stamp,
          'X-Hub-Device-Proof': await sign(d.key, `team-hub|d|${port}|POST|/api/device/login|${stamp}|${nonce}|${d.id}`),
        },
        body: JSON.stringify({ device: d.id }),
      });
      if (phone && res.status !== 200) return (await isOut()) ? leave() : 'down';
      if (res.status === 403) return 'removed';
      if (res.status === 404) return 'none';
      const got = await res.arrayBuffer();
      if (res.headers.get('X-Hub-Body-Proof') !== (await sign(d.key, `team-hub|r|${port}|${nonce}|${await sha(got)}`))) return 'down';
      const out = JSON.parse(new TextDecoder().decode(got)) as { key?: unknown; pair?: unknown; seal?: unknown };
      if (res.status !== 200 || (!phone && (typeof out.key !== 'string' || !out.key)) || typeof out.pair !== 'string' || typeof out.seal !== 'string' || !HEX(16).test(out.pair) || !HEX(64).test(out.seal)) return 'down';
      if (!phone) {
        key = out.key as string;
        try {
          sessionStorage.setItem('hk', key);
        } catch {
        }
      }
      saved = { key, id: out.pair, seal: out.seal, seq: 0 };
      keep();
      holding = out.pair;
      proof = undefined;
      return { pairing: (adopted = await pairingOf(out.pair, out.seal, 0)) };
    } catch {
      return 'down';
    }
  })().finally(() => void (signing = undefined)));
}

export async function unlock(password: string, unlocks = false): Promise<'ok' | 'wrong' | 'wait' | 'none' | 'down'> {
  await loaded;
  if (phone) return pressPin(password);
  try {
    const nonce = newNonce();
    const d = device;
    const headers: Record<string, string> = { 'Content-Type': 'application/json', 'X-Hub-Nonce': nonce };
    if (d) headers['X-Hub-Device-Proof'] = await sign(d.key, `team-hub|d|${port}|password|${nonce}|${d.id}`);
    const res = await fetch('/api/device/password', { method: 'POST', headers, body: JSON.stringify({ password, device: d?.id }) });
    if (res.status === 429) return 'wait';
    if (res.status === 409) return 'none';
    const got = (await res.json()) as { error?: unknown; device?: unknown; secret?: unknown };
    if (res.status !== 200) return got.error === 'wrong' ? 'wrong' : 'down';
    if (typeof got.device === 'string' && typeof got.secret === 'string' && HEX(16).test(got.device) && HEX(64).test(got.secret)) {
      device = { id: got.device, key: await seal(got.secret), banner: 'new' };
      await putDevice(device);
      if (unlocks) return unlock(password);
    }
    if (typeof (await login()) !== 'object') return 'down';
    dispatchEvent(new Event('pc-hub-remembered'));
    return 'ok';
  } catch {
    return 'down';
  }
}

const PIN_SAID: Record<string, 'ok' | 'wrong' | 'wait' | 'none'> = Object.fromEntries([['changed', 'ok'], ['wrong', 'wrong'], ['wait', 'wait'], ['no_password', 'none']]);
const pressPin = (pin: string) =>
  hubPost('/api/board/push', { rows: ['1'], rev: '', release: { digest: '', view: '' }, pin }).then(({ body }) => PIN_SAID[String((body as { error?: unknown }).error)] ?? 'down', () => 'down' as const);

async function pair(): Promise<Pairing | undefined> {
  const extra = device && code ? { 'X-Hub-Device': device.id, 'X-Hub-Device-Proof': await sign(device.key, `team-hub|d|${port}|pair|${code}|${device.id}`) } : undefined;
  const answer = await send('POST', '/api/chat/pair', { code }, undefined, undefined, undefined, extra);
  if (answer.status !== 200) return undefined;
  const got = answer.body as { pair: string; seal: string; device?: unknown; secret?: unknown };
  saved = { key, id: got.pair, seal: got.seal, seq: 0 };
  keep();
  holding = got.pair;
  if (typeof got.device === 'string' && typeof got.secret === 'string' && HEX(16).test(got.device) && HEX(64).test(got.secret)) {
    device = { id: got.device, key: await seal(got.secret), banner: 'new' };
    await putDevice(device);
  }
  return pairingOf(got.pair, got.seal, 0);
}

if (code) forget();
export type SignIn = 'ok' | 'down';
const entry = (async (): Promise<{ state: SignIn; pairing?: Pairing }> => {
  await loaded;
  if (phone) {
    if (!device) return { state: await askAgain() };
    const mine = await resume().catch(() => undefined);
    if (mine) return { state: 'ok', pairing: mine };
    const r = await login();
    return typeof r === 'object' ? { state: 'ok', pairing: r.pairing } : { state: 'down' };
  }
  if (code) return { pairing: await pair().catch(() => undefined), state: (await proven()) ? 'ok' : 'down' };
  if (key) {
    if (await proven()) return { state: 'ok', pairing: adopted ?? (await resume().catch(() => undefined)) };
    if (!restarted) return { state: 'down' };
    key = '';
    try {
      sessionStorage.removeItem('hk');
    } catch {
    }
    heard(false);
    return { state: 'ok' };
  }
  const r = await login();
  return typeof r === 'object' ? { state: 'ok', pairing: r.pairing } : { state: r === 'down' ? 'down' : 'ok' };
})();
export const signIn = () => entry.then((r) => r.state);
const pairing: Promise<Pairing | undefined> = entry.then((r) => adopted ?? r.pairing, () => undefined);
export const refused: Promise<boolean> = pairing.then((mine) => {
  const now = !mine && (full || !!code);
  try {
    if (mine) sessionStorage.removeItem('hub-refused');
    else if (now) sessionStorage.setItem('hub-refused', '1');
    return now || (!mine && sessionStorage.getItem('hub-refused') === '1');
  } catch {
    return now;
  }
});
export const remembered = () => entry.then(() => device?.banner, () => undefined);
export async function forgetBanner() {
  if (device) device = { id: device.id, key: device.key };
  await clearBanner();
}
let queue: Promise<unknown> = Promise.resolve();
function signed(method: 'GET' | 'POST', path: string, data?: object, file?: Attached, raw?: boolean) {
  const next = queue.then(async () => {
    const mine = adopted ?? (await pairing);
    try {
      return await send(method, path, data, mine, file, raw, undefined, true);
    } catch (e) {
      if (!(device && mine && e instanceof ApiError && e.code === 'bad_sig')) {
        if (phone && device && (await isOut())) await login();
        throw e;
      }
      const again = adopted && adopted !== mine ? { pairing: adopted } : await login();
      if (typeof again !== 'object') throw again === 'removed' ? new ApiError(e.status, e.code, again) : phone ? new ApiError(0, 'network') : e;
      return send(method, path, data, again.pairing, file, raw);
    }
  });
  queue = next.catch(() => undefined);
  return next;
}
const hello = () => hubGet('/api/chat/others').catch(() => undefined);
const beat = setInterval(() => void pairing.then((first) => adopted ?? first).then((mine) => (mine ? signed('GET', '/api/chat/windows').catch(phone ? () => undefined : hello) : key ? hello() : undefined)), 30_000);
(beat as unknown as { unref?: () => void }).unref?.();

export const hubPost = (path: string, data: object) => signed('POST', path, data);
export async function setPassword(password: string): Promise<'first' | 'changed' | 'link' | 'short' | 'down'> {
  try {
    const { status, body } = await hubPost('/api/device/password/set', { password });
    if (status !== 200) return status === 403 ? 'link' : status === 422 ? 'short' : 'down';
    const next = (body as { key?: unknown }).key;
    if (typeof next !== 'string' || !next) return 'first';
    key = next;
    try {
      sessionStorage.setItem('hk', key);
    } catch {
    }
    if (saved) (saved.key = key, keep());
    proof = undefined;
    return 'changed';
  } catch {
    return 'down';
  }
}
export const hubTask = (op: object) => signed('POST', '/api/tasks', op);
export const hubUpload = (file: Attached) => signed('POST', '/api/chat/file', undefined, file);

const SHOWN = new Set(['image/jpeg', 'image/png', 'image/gif', 'image/webp', 'video/mp4', 'video/quicktime']);
export async function hubMedia(op: { row: string; message: string; index: number }): Promise<Blob | undefined> {
  const { status, body } = await signed('POST', '/api/chat/media', op, undefined, true);
  return status === 200 && body instanceof Blob && SHOWN.has(body.type) ? body : undefined;
}

export async function hubSigned<T>(path: string): Promise<T> {
  const answer = await signed('GET', path);
  if (answer.status !== 200) throw new ApiError(answer.status === 403 ? 403 : 0, 'network');
  return answer.body as T;
}

export interface Pairings {
  count: number; made: number; max: number;
  list: { pair: string; at: string; revoked: boolean; closed?: boolean; self: boolean; device?: string }[];
  devices?: { device: string; made: string; last: string; self: boolean }[];
}
export async function hubWindows(): Promise<Pairings> {
  const answer = await signed('GET', '/api/chat/windows');
  if (answer.status !== 200) throw new ApiError(0, 'network');
  return (answer.body as { pairings: Pairings }).pairings;
}
