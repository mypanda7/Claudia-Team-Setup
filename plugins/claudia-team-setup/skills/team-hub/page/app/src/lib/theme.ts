import { MODES, type Mode } from '@app/shared';
import { zoneLight } from './sun';
import { isAndroidApp, isIosApp, plugin } from './oauthApp';

const KEY = 'pc_mode';
type Look = 'light' | 'dark';
let stop: (() => void) | null = null;

export function storedMode(): Mode {
  try {
    const v = localStorage.getItem(KEY);
    return (MODES as readonly string[]).includes(v ?? '') ? (v as Mode) : 'system';
  } catch {
    return 'system';
  }
}

function lookOf(mode: Mode): Look | null {
  if (mode === 'day') return 'light';
  if (mode === 'night') return 'dark';
  if (mode === 'timezone') {
    const light = zoneLight(Intl.DateTimeFormat().resolvedOptions().timeZone, new Date());
    return light === null ? null : light ? 'light' : 'dark';
  }
  return null;
}

function setLook(look: Look | null) {
  const root = document.documentElement;
  if (look) root.dataset.theme = look;
  else delete root.dataset.theme;
  const bg = look ? getComputedStyle(root).getPropertyValue('--bg').trim() : '';
  for (const meta of document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]')) {
    if (meta.dataset.own === undefined) meta.dataset.own = meta.content;
    meta.content = look ? bg : meta.dataset.own;
  }
  if (isAndroidApp() || isIosApp()) {
    const style = look === 'dark' ? 'DARK' : look === 'light' ? 'LIGHT' : 'DEFAULT';
    try {
      void Promise.resolve(plugin('SystemBars')?.setStyle({ style })).catch(() => {});
    } catch {
    }
  }
}

export function applyMode(mode: Mode): void {
  stop?.();
  stop = null;
  setLook(lookOf(mode));
  if (mode !== 'timezone') return;
  const recheck = () => setLook(lookOf('timezone'));
  const timer = setInterval(recheck, 60_000);
  document.addEventListener('visibilitychange', recheck);
  stop = () => {
    clearInterval(timer);
    document.removeEventListener('visibilitychange', recheck);
  };
}

export function rememberMode(mode: Mode): void {
  applyMode(mode);
  try {
    localStorage.setItem(KEY, mode);
  } catch {
  }
}

export function forgetMode(): void {
  try {
    localStorage.removeItem(KEY);
  } catch {
  }
  applyMode('system');
}

export function currentLook(): Look | null {
  const t = document.documentElement.dataset.theme;
  return t === 'light' || t === 'dark' ? t : null;
}

export function darkMedia(): string {
  const look = currentLook();
  return look === 'dark' ? 'all' : look === 'light' ? 'not all' : '(prefers-color-scheme: dark)';
}
