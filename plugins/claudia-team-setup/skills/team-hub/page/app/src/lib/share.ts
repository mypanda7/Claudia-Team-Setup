import { isAndroidApp, isIosApp, plugin } from './oauthApp.ts';

const inApp = () => isAndroidApp() || isIosApp();
export const canShare = () => inApp() || (typeof navigator.share === 'function' && matchMedia('(pointer: coarse)').matches);

export async function shareLink(url: string): Promise<boolean> {
  try {
    if (inApp()) await plugin('Share')!.share!({ url });
    else await navigator.share({ url });
    return true;
  } catch (e) {
    const { name, message } = (e ?? {}) as Error;
    return name === 'AbortError' || message === 'Share canceled';
  }
}
