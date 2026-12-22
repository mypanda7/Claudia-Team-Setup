const PROVIDERS = ['google', 'apple', 'facebook', 'microsoft'];
const SAVED = 'pc_oauth_provider';
export const APP_RETURN = 'https://example.com/app-oauth';

type Plugin = Record<string, (...a: unknown[]) => unknown>;
type Caps = { Capacitor?: { getPlatform?: () => string; Plugins?: Record<string, Plugin | undefined>; registerPlugin?: (n: string) => Plugin } };
export const isAndroidApp = (g: unknown = globalThis) => (g as Caps).Capacitor?.getPlatform?.() === 'android';
export const isIosApp = (g: unknown = globalThis) => (g as Caps).Capacitor?.getPlatform?.() === 'ios';

export type Return = { code: string } | { error: 'provider_failed' | 'provider_cancelled'; provider: string };

export const plugin = (name: string, g: unknown = globalThis): Plugin | undefined => {
  const c = (g as Caps).Capacitor;
  return c?.Plugins?.[name] ?? c?.registerPlugin?.(name);
};

export function parseReturn(href: unknown, ios = false): Return | null {
  let u: URL;
  try {
    u = new URL(String(href));
  } catch {
    return null;
  }
  const https = u.origin === 'https://example.com' && u.pathname === '/app-oauth';
  const custom = ios && u.protocol === 'claudia:' && u.host === 'app-oauth' && u.pathname === '' && u.search === '' && !u.username && !u.password;
  if (!https && !custom) return null;
  const q = new URLSearchParams(u.hash.slice(1));
  const code = q.get('code');
  if (code && /^[A-Za-z0-9_-]{43}$/.test(code)) return { code };
  const error = q.get('error');
  const provider = q.get('provider') ?? '';
  if ((error === 'provider_failed' || error === 'provider_cancelled') && PROVIDERS.includes(provider)) return { error, provider };
  return null;
}

export async function startProvider(p: string, next: string) {
  if (!isAndroidApp() && !isIosApp()) return location.assign(`/api/auth/oauth/${p}/start?next=${encodeURIComponent(next)}`);
  const { api } = await import('./api');
  try {
    localStorage.setItem(SAVED, p);
  } catch {
  }
  let url: string;
  try {
    ({ url } = await api.post<{ url: string }>(`/api/auth/oauth/${p}/app-start`, { next, ...(isIosApp() ? { platform: 'ios' } : {}) }));
  } catch {
    return location.replace(`/?auth=provider_failed&provider=${p}`);
  }
  const browser = plugin('Browser');
  if (browser?.open) await browser.open({ url });
  else location.assign(url);
}

async function handle(href: unknown, ios = false) {
  const r = parseReturn(href, ios);
  if (!r) return;
  if (ios) {
    try {
      await plugin('Browser')?.close?.();
    } catch {
    }
  }
  if ('error' in r) return location.replace(`/?auth=${r.error}&provider=${r.provider}`);
  const { api } = await import('./api');
  let saved = 'google';
  try {
    const s = localStorage.getItem(SAVED);
    if (s && PROVIDERS.includes(s)) saved = s;
  } catch {
  }
  try {
    const { to } = await api.post<{ to: string }>('/api/auth/oauth/app-finish', { code: r.code });
    location.replace(to.startsWith('/') && !to.startsWith('//') ? to : '/');
  } catch {
    location.replace(`/?auth=provider_failed&provider=${saved}`);
  } finally {
    try {
      localStorage.removeItem(SAVED);
    } catch {
    }
  }
}

export function firstLaunch(href: unknown, store: Pick<Storage, 'getItem' | 'setItem'> | undefined, ios = false): boolean {
  if (!parseReturn(href, ios)) return false;
  let h = 2166136261;
  for (const c of String(href)) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  const mark = String(h >>> 0);
  try {
    if (store?.getItem('pc_oauth_launch') === mark) return false;
    store?.setItem('pc_oauth_launch', mark);
  } catch {
  }
  return true;
}

export function listenForReturn(g: unknown = globalThis) {
  const ios = isIosApp(g);
  if (!isAndroidApp(g) && !ios) return;
  const app = plugin('App', g);
  app?.addListener?.('appUrlOpen', (e: unknown) => void handle((e as { url?: unknown } | null)?.url, ios));
  if (!ios)
    app?.addListener?.('backButton', (e: unknown) => {
      if ((e as { canGoBack?: boolean } | null)?.canGoBack) (g as { history?: History }).history?.back();
      else void app.minimizeApp?.();
    });
  void Promise.resolve(app?.getLaunchUrl?.()).then((e) => {
    const url = (e as { url?: unknown } | null | undefined)?.url;
    if (firstLaunch(url, (g as { sessionStorage?: Storage }).sessionStorage, ios)) void handle(url, ios);
  });
}
