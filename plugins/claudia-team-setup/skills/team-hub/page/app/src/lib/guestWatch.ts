import { useEffect, useRef } from 'react';
import { api, ApiError } from './api';
import { apiUrl } from './native.ts';
import { PUBLIC_PAGE } from './publicPages.ts';


const KEY = 'pc_tabs';
const MINUTE = 60_000;
const STALE = 3 * 60 * MINUTE;
const tabId = crypto.randomUUID();

function readTabs(): Record<string, number> | null {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? '{}') as unknown;
    return v && typeof v === 'object' ? (v as Record<string, number>) : {};
  } catch {
    return null;
  }
}

function writeTabs(update: (t: Record<string, number>) => void) {
  const t = readTabs();
  if (!t) return;
  update(t);
  const now = Date.now();
  for (const [k, at] of Object.entries(t)) if (now - at > STALE) delete t[k];
  try {
    localStorage.setItem(KEY, JSON.stringify(t));
  } catch {
  }
}

function isLastWindow(): boolean {
  const t = readTabs();
  if (!t) return true;
  const now = Date.now();
  return !Object.entries(t).some(([k, at]) => k !== tabId && now - at <= STALE);
}

let leaving = false;
export function markLeaving() {
  leaving = true;
}
const onPurpose = (href: string) => {
  const path = new URL(href, location.href).pathname;
  return PUBLIC_PAGE.test(path) || path.startsWith('/api/auth/oauth/');
};

export function useGuestWatch(isGuest: boolean, onStayed: () => void, onDeleted: () => void, quiet?: boolean) {
  const cb = useRef({ onStayed, onDeleted, quiet });
  cb.current = { onStayed, onDeleted, quiet };

  useEffect(() => {
    const register = () => writeTabs((t) => (t[tabId] = Date.now()));
    register();
    const refresh = setInterval(register, MINUTE);
    const onClick = (e: MouseEvent) => {
      const a = (e.target as Element | null)?.closest?.('a[href]') as HTMLAnchorElement | null;
      if (a && !a.target && onPurpose(a.href)) leaving = true;
    };
    const onShow = () => ((leaving = false), register());
    const onHide = () => writeTabs((t) => delete t[tabId]);
    document.addEventListener('click', onClick, true);
    addEventListener('pageshow', onShow);
    addEventListener('pagehide', onHide);
    return () => {
      clearInterval(refresh);
      document.removeEventListener('click', onClick, true);
      removeEventListener('pageshow', onShow);
      removeEventListener('pagehide', onHide);
    };
  }, []);

  useEffect(() => {
    if (!isGuest) return;
    let pending = false;
    let lastPing = Date.now();
    const ping = () => {
      if (cb.current.quiet) return;
      const active = pending;
      pending = false;
      lastPing = Date.now();
      api.post('/api/guest/ping', { active }).catch((e: unknown) => {
        if (e instanceof ApiError && e.status === 401) cb.current.onDeleted();
      });
    };
    const onActivity = () => {
      pending = true;
      if (Date.now() - lastPing >= MINUTE) ping();
    };
    const onVisible = () => document.visibilityState === 'visible' && ping();
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      if (leaving || !isLastWindow()) return;
      e.preventDefault();
      e.returnValue = '';
      setTimeout(() => cb.current.onStayed(), 1000);
    };
    const onHide = () => !cb.current.quiet && !leaving && isLastWindow() && navigator.sendBeacon(apiUrl('/api/guest/left'));
    const onShow = (e: PageTransitionEvent) => e.persisted && ping();
    const opts = { capture: true, passive: true } as const;
    addEventListener('pointerdown', onActivity, opts);
    addEventListener('keydown', onActivity, opts);
    addEventListener('scroll', onActivity, opts);
    document.addEventListener('visibilitychange', onVisible);
    addEventListener('beforeunload', onBeforeUnload);
    addEventListener('pagehide', onHide);
    addEventListener('pageshow', onShow);
    const every = setInterval(ping, MINUTE);
    return () => {
      removeEventListener('pointerdown', onActivity, opts);
      removeEventListener('keydown', onActivity, opts);
      removeEventListener('scroll', onActivity, opts);
      document.removeEventListener('visibilitychange', onVisible);
      removeEventListener('beforeunload', onBeforeUnload);
      removeEventListener('pagehide', onHide);
      removeEventListener('pageshow', onShow);
      clearInterval(every);
    };
  }, [isGuest]);
}
