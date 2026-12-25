import { isAndroidApp, plugin } from './oauthApp.ts';

export function onKeyboard(fit: (seen: VisualViewport | null) => void): () => void {
  const vv = window.visualViewport;
  if (!vv) return () => undefined;
  const check = () => {
    const full = Math.max(window.innerHeight, document.documentElement.clientHeight);
    const up = Math.abs(vv.scale - 1) < 0.01 && full - vv.height > 100;
    fit(up ? vv : null);
  };
  check();
  vv.addEventListener('resize', check);
  vv.addEventListener('scroll', check);
  window.addEventListener('scroll', check);
  return () => {
    vv.removeEventListener('resize', check);
    vv.removeEventListener('scroll', check);
    window.removeEventListener('scroll', check);
  };
}

if (typeof window !== 'undefined' && isAndroidApp()) {
  const keep = () => {
    void Promise.resolve(plugin('PandaScreen')?.fullHeight())
      .then((r) => r && document.documentElement.style.setProperty('--full-h', `${(r as { height: number }).height}px`))
      .catch(() => {});
  };
  keep();
  window.addEventListener('resize', keep);
}
