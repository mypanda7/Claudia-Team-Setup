export const refusedWhileActing = (e: unknown) => e instanceof ApiError && e.code === 'not_while_acting';

export class ApiError extends Error {
  status: number;
  code: string;
  data: unknown;
  constructor(status: number, code: string, data: unknown = null) {
    super(code);
    this.data = data;
    this.status = status;
    this.code = code;
  }
}

import { accepted, isAction } from './held.ts';
import { askWho, holdSaved } from './savedChats.ts';
import { atDoor, whyFull } from './door.ts';
import { adUrls, API_BASE, apiUrl, nativeUrls } from './native.ts';

export { API_BASE, apiUrl };

let adPage = false;
const adHeader = (): Record<string, string> => (adPage ? { 'x-pc-ads': '1' } : {});

let actId = 0;
export const setActId = (id: number) => void (actId = id);

const waiting = new Map<string, Promise<unknown>>();

const LIMIT_MS = 30_000;

async function request<T>(method: string, path: string, body?: unknown, again = false): Promise<T> {
  const init: RequestInit = { method, credentials: API_BASE ? 'include' : 'same-origin', headers: adHeader() };
  if (body instanceof FormData) init.body = body;
  else if (body !== undefined) {
    init.body = JSON.stringify(body);
    (init.headers as Record<string, string>)['Content-Type'] = 'application/json';
  } else if (method !== 'GET') {
    (init.headers as Record<string, string>)['Content-Type'] = 'application/json';
  }
  if (actId && method !== 'GET') (init.headers as Record<string, string>)['x-pc-act'] = String(actId);
  const whoMayChange = method !== 'GET' && /^\/api\/(auth\/|acting\/|me\/delete$|admin\/people\/\d+\/act$)/.test(path);
  if (whoMayChange) await holdSaved();
  if (!(body instanceof FormData)) init.signal = AbortSignal.timeout?.(LIMIT_MS);
  let res: Response;
  let text: string;
  try {
    res = await fetch(apiUrl(path), init);
    text = await res.text();
  } catch {
    throw new ApiError(0, 'network');
  } finally {
    if (whoMayChange) await holdSaved();
  }
  const data = text ? (JSON.parse(text, API_BASE ? nativeUrls(API_BASE) : adPage ? adUrls : undefined) as unknown) : null;
  if (res.status === 403 && (data as { error?: string } | null)?.error === 'not_while_acting') dispatchEvent(new Event('pc-not-while-acting'));
  if (res.headers.get('x-act-consent')) dispatchEvent(new Event('pc-act-consent'));
  const code = (data as { error?: string } | null)?.error;
  if (code === 'act_ended') dispatchEvent(new Event('pc-act-ended'));
  if ((data as { ads?: { load?: boolean } } | null)?.ads?.load) adPage = true;
  if (res.status === 409 && code === 'ads_reload') {
    location.reload();
    return new Promise<T>(() => undefined);
  }
  if (code === 'signups_paused') dispatchEvent(new Event('pc-signups-paused'));
  const why = whyFull(code);
  if (why && path !== '/api/here') {
    const same = method === 'GET' ? waiting.get(path) : undefined;
    if (same) return same as Promise<T>;
    const held = atDoor(path, why).then((yes) => {
      waiting.delete(path);
      if (!yes) throw new ApiError(res.status, code!, data);
      return request<T>(method, path, body, again);
    });
    if (method === 'GET') waiting.set(path, held);
    return held;
  }
  if (!again && isAction(method, path) && (await accepted(res.status, code))) return request(method, path, body, true);
  if (!res.ok) throw new ApiError(res.status, code ?? 'server', data);
  if (method !== 'GET') globalThis.dispatchEvent?.(new CustomEvent('pc-did', { detail: `${method} ${path}` }));
  return data as T;
}

export const api = {
  get: <T>(p: string) => (p === '/api/me' && !(typeof __HUB__ !== 'undefined' && __HUB__) ? (askWho(() => request('GET', p)) as Promise<T>) : request<T>('GET', p)),
  post: <T>(p: string, b?: unknown) => request<T>('POST', p, b),
  patch: <T>(p: string, b?: unknown) => request<T>('PATCH', p, b),
  put: <T>(p: string, b?: unknown) => request<T>('PUT', p, b),
  del: <T>(p: string) => request<T>('DELETE', p),
};

export const APP_BASE = import.meta.env.BASE_URL.replace(/\/$/, '');

export function uuid(): string {
  return crypto.randomUUID();
}
