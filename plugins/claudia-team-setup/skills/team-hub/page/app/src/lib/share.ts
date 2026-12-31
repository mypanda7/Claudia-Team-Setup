export const canShare = () => typeof navigator.share === 'function' && matchMedia('(pointer: coarse)').matches;

export async function shareLink(url: string): Promise<boolean> {
  try {
    await navigator.share({ url });
    return true;
  } catch (e) {
    return (e as Error | undefined)?.name === 'AbortError';
  }
}
