
export function fitSide(w: number, h: number, limit: number, by: 'long' | 'short'): { w: number; h: number } {
  const side = by === 'long' ? Math.max(w, h) : Math.min(w, h);
  const to = (n: number) => {
    const x = side > limit ? Math.round((n * limit) / side) : n;
    return Math.max(2, x - (x % 2));
  };
  return { w: to(w), h: to(h) };
}

export const viewerSrc = (media: { url: string; fullUrl?: string }, guarded: boolean, check: string): string =>
  media.fullUrl && (!guarded || check === 'ok') ? media.fullUrl : media.url;

const encode = (canvas: HTMLCanvasElement, type: string, quality: number) =>
  new Promise<Blob>((done, fail) => canvas.toBlob((b) => (b ? done(b) : fail(new Error('encode'))), type, quality));

async function copyAt(picture: ImageBitmap, limit: number): Promise<Blob> {
  const { w, h } = fitSide(picture.width, picture.height, limit, 'long');
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d')!;
  ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(picture, 0, 0, w, h);
  const webp = await encode(canvas, 'image/webp', 0.8);
  if (webp.type === 'image/webp') return webp;
  ctx.globalCompositeOperation = 'destination-over';
  ctx.fillStyle = 'white';
  ctx.fillRect(0, 0, w, h);
  return encode(canvas, 'image/jpeg', 0.85);
}

export async function backgroundJpeg(file: Blob): Promise<Blob> {
  const picture = await createImageBitmap(file, { imageOrientation: 'from-image' });
  try {
    const { w, h } = fitSide(picture.width, picture.height, 2048, 'long');
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d')!;
    ctx.fillStyle = 'white';
    ctx.fillRect(0, 0, w, h);
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(picture, 0, 0, w, h);
    return await encode(canvas, 'image/jpeg', 0.85);
  } finally {
    picture.close();
  }
}

export async function videoPoster(clip: Blob): Promise<Blob | null> {
  let url = '';
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    url = URL.createObjectURL(clip);
    const video = document.createElement('video');
    video.muted = true;
    video.playsInline = true;
    video.preload = 'auto';
    const next = (event: string) =>
      new Promise((done, fail) => {
        video.addEventListener(event, done, { once: true });
        video.addEventListener('error', fail, { once: true });
      });
    const grab = async () => {
      const loaded = next('loadeddata');
      video.src = url;
      await loaded;
      const seeked = next('seeked');
      video.currentTime = 0.1;
      await seeked;
      const picture = await createImageBitmap(video);
      try {
        return await copyAt(picture, 480);
      } finally {
        picture.close();
      }
    };
    return await Promise.race([grab(), new Promise<null>((done) => (timer = setTimeout(done, 5000, null)))]);
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
    if (url) URL.revokeObjectURL(url);
  }
}

export async function shrinkPhoto(file: Blob): Promise<{ thumb: Blob; full: Blob | null }> {
  const picture = await createImageBitmap(file, { imageOrientation: 'from-image' });
  try {
    const thumb = await copyAt(picture, 480);
    return { thumb, full: Math.max(picture.width, picture.height) > 480 ? await copyAt(picture, 2048) : null };
  } finally {
    picture.close();
  }
}
