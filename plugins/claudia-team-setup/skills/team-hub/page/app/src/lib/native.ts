export const nativeBase = (g: unknown = globalThis) =>
  (g as { Capacitor?: { isNativePlatform?: () => boolean } }).Capacitor?.isNativePlatform?.() ? 'https://example.com' : '';

export const API_BASE = nativeBase();

export const withBase = (base: string, p: string) => (base && p.startsWith('/') && !p.startsWith('//') ? base + p : p);
export const apiUrl = (p: string) => withBase(API_BASE, p);
export const publicBase = (base = API_BASE) => base || location.origin;

export const imgCors = (url: string, base = API_BASE) => (base && url.startsWith(`${base}/`) ? 'use-credentials' : 'anonymous');

const isAddress = (k: string, v: unknown): v is string =>
  typeof v === 'string' && v.startsWith('/api/') && (/url$/i.test(k) || k === 'picture' || k === 'background' || ((k === 'from' || k === 'to') && /^\/api\/groups\/\d+\//.test(v)));

export const nativeUrls = (base: string) => (k: string, v: unknown) => (base && isAddress(k, v) ? base + v : v);

export const adUrls = (k: string, v: unknown) => (isAddress(k, v) ? `${v}${v.includes('?') ? '&' : '?'}ads=1` : v);
