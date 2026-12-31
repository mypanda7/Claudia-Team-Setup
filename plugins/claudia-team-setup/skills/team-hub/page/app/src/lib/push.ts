import { api } from './api';
import { nativeEnd, nativeOff, nativeOn, nativePush, nativeState, nativeSync, wants } from './pushNative';

export type PushState = 'unsupported' | 'ios-install' | 'blocked' | 'off' | 'on';

const onKey = (id: number) => `pc_push_on_${id}`;
const wanted = (id: number) => wants(localStorage.getItem(onKey(id)));
const needsInstall = () =>
  (/iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)) && !matchMedia('(display-mode: standalone)').matches;
const capable = () => 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;

export interface PushCalls {
  key: () => Promise<string>;
  subscribe: (sub: PushSubscriptionJSON & { again?: true }) => Promise<unknown>;
  unsubscribe: (endpoint: string) => Promise<unknown>;
}
const APP: PushCalls = {
  key: () => api.get<{ key: string }>('/api/push/key').then((r) => r.key),
  subscribe: (sub) => api.post('/api/push/subscribe', sub),
  unsubscribe: (endpoint) => api.post('/api/push/unsubscribe', { endpoint }),
};

let key: Promise<string | null> | null = null;
const serverKey = (calls: PushCalls) => (key ??= calls.key().catch(() => (key = null)));

const current = async () => (await (await navigator.serviceWorker.getRegistration())?.pushManager.getSubscription()) ?? null;

export async function pushState(id: number, calls = APP): Promise<PushState> {
  const app = nativePush();
  if (app) return nativeState(id, app);
  const install = needsInstall();
  if ((!install && !capable()) || !(await serverKey(calls))) return 'unsupported';
  if (install) return 'ios-install';
  if (Notification.permission === 'denied') return 'blocked';
  return wanted(id) && Notification.permission === 'granted' && (await current()) ? 'on' : 'off';
}

async function subscribe(calls: PushCalls, again?: true): Promise<void> {
  const applicationServerKey = await serverKey(calls);
  if (!applicationServerKey) throw new Error('push_off');
  await navigator.serviceWorker.register('/sw.js');
  const { pushManager } = await navigator.serviceWorker.ready;
  const sub = (await pushManager.getSubscription()) ?? (await pushManager.subscribe({ userVisibleOnly: true, applicationServerKey }));
  await calls.subscribe({ ...sub.toJSON(), again });
}

export async function turnOn(id: number, calls = APP): Promise<void> {
  const app = nativePush();
  if (app) return nativeOn(id, app);
  if ((await Notification.requestPermission()) !== 'granted') return;
  await subscribe(calls);
  localStorage.setItem(onKey(id), '1');
}

export async function turnOff(id: number, calls = APP): Promise<void> {
  const app = nativePush();
  if (app) return nativeOff(id, app);
  localStorage.setItem(onKey(id), '0');
  const sub = await current();
  if (!sub) return;
  await calls.unsubscribe(sub.endpoint).catch(() => undefined);
  await sub.unsubscribe();
}

export async function syncPush(id: number, calls = APP): Promise<void> {
  const app = nativePush();
  if (app) return nativeSync(id, app);
  if (!capable()) return;
  try {
    if (wanted(id) && Notification.permission === 'granted') await subscribe(calls, true);
    else await (await current())?.unsubscribe();
    dispatchEvent(new Event('pc-push'));
  } catch {
  }
}

export async function endPush(): Promise<void> {
  const app = nativePush();
  if (app) return nativeEnd(app);
  if (!capable()) return;
  try {
    await (await current())?.unsubscribe();
  } catch {
  }
}
