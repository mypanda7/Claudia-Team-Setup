import { copy } from '../copy.ts';
import { plugin } from './oauthApp.ts';

type P = Record<string, (...a: unknown[]) => Promise<unknown> | unknown>;
export const CHANNEL = { id: 'popups_notify', name: 'Push notifications', importance: 4, sound: 'notify' };
const KEY = (id: number) => `pc_push_on_${id}`;
const TOKEN = 'pc_push_token';
const OWNER = 'pc_push_token_for';

export const blockedLine = (app: boolean) => (app ? copy.push.blockedApp : copy.push.blocked);

const os = (g: unknown = globalThis) => {
  const p = (g as { Capacitor?: { getPlatform?: () => string } }).Capacitor?.getPlatform?.();
  return p === 'android' || p === 'ios' ? p : null;
};

export const nativePush = (g: unknown = globalThis) => (os(g) ? (plugin('PushNotifications', g) as P | undefined) : undefined);

export function pushPath(d: unknown): string {
  const { g, dm, to, c } = (d ?? {}) as Record<string, unknown>;
  const id = Number(g);
  if (to === 'ais') return '/me/ais';
  if (to === 'support') return '/support';
  if (to === 'invite' && typeof c === 'string' && /^[A-Za-z0-9_-]{1,22}$/.test(String(c))) return `/invite/${c}`;
  if (to === 'family' && typeof c === 'string' && /^[1-9]\d{0,14}$/.test(c)) return `/dm/-${c}`;
  return Number.isInteger(id) && id > 0 ? `/${dm === '1' || dm === 1 || dm === true ? 'dm' : 'g'}/${id}` : '/';
}

let on: Promise<boolean> | null = null;
const serverOn = async () => {
  const { api } = await import('./api');
  return (on ??= api.get<{ android?: boolean; ios?: boolean }>('/api/push/key').then((r) => r[os() ?? 'android'] === true, () => {
      on = null;
      return false;
    }));
};

const granted = async (p: P, ask: boolean) => {
  const r = (await (ask ? p.requestPermissions() : p.checkPermissions())) as { receive?: string };
  return r.receive === 'granted';
};

async function register(p: P, id: number, again?: true): Promise<void> {
  const { api } = await import('./api');
  const phone = os() ?? 'android';
  if (phone === 'android') await p.createChannel?.(CHANNEL);
  const token = await registered(p);
  await api.post('/api/push/subscribe', { platform: phone, token, again });
  localStorage.setItem(TOKEN, token);
  localStorage.setItem(OWNER, String(id));
}

export async function registered(p: P): Promise<string> {
  const listening: unknown[] = [];
  try {
    return await new Promise<string>((done, fail) => {
      void (async () => {
        listening.push(
          await p.addListener('registration', (t: unknown) => {
            const token = (t as { value?: string }).value;
            if (token) done(token);
            else fail(new Error('no_token'));
          }),
          await p.addListener('registrationError', () => fail(new Error('registration_error'))),
        );
        await p.register();
      })().catch(fail);
    });
  } finally {
    for (const h of listening) void (h as { remove?: () => unknown } | undefined)?.remove?.();
  }
}

export const wants = (flag: string | null) => flag === '1';

export const readState = (permission: string | undefined, flag: string | null, token: string | null): 'blocked' | 'off' | 'on' => {
  if (permission === 'denied') return 'blocked';
  return wants(flag) && permission === 'granted' && token ? 'on' : 'off';
};

export const tokenOf = (id: number, s: Pick<Storage, 'getItem'> = localStorage) => (s.getItem(OWNER) === String(id) ? s.getItem(TOKEN) : null);

export async function nativeState(id: number, p: P): Promise<'unsupported' | 'blocked' | 'off' | 'on'> {
  if (!(await serverOn())) return 'unsupported';
  const r = ((await p.checkPermissions()) as { receive?: string }).receive;
  return readState(r, localStorage.getItem(KEY(id)), tokenOf(id));
}

export async function nativeOn(id: number, p: P): Promise<void> {
  if (!(await granted(p, true))) return;
  await register(p, id);
  localStorage.setItem(KEY(id), '1');
}

async function drop(p: P): Promise<void> {
  const token = localStorage.getItem(TOKEN);
  localStorage.removeItem(TOKEN);
  if (token) await (await import('./api')).api.post('/api/push/unsubscribe', { token }).catch(() => undefined);
  await p.unregister?.();
}

export async function nativeOff(id: number, p: P): Promise<void> {
  localStorage.setItem(KEY(id), '0');
  await drop(p);
}

export async function nativeSync(id: number, p: P): Promise<void> {
  try {
    if (wants(localStorage.getItem(KEY(id))) && (await granted(p, false))) await register(p, id, true);
    else await drop(p);
    dispatchEvent(new Event('pc-push'));
  } catch {
  }
}

export async function nativeEnd(p: P): Promise<void> {
  try {
    await drop(p);
  } catch {
  }
}

export function listenTaps(p: P, go: (path: string) => void): () => void {
  const h = Promise.resolve(p.addListener('pushNotificationActionPerformed', (a: unknown) => go(pushPath((a as { notification?: { data?: unknown } }).notification?.data))));
  return () => void h.then((x) => (x as { remove?: () => void } | undefined)?.remove?.());
}
