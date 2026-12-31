import { imgCors } from '../../lib/native.ts';
import { isAndroidApp, plugin } from '../../lib/oauthApp.ts';

export type SaveType = 'image/jpeg' | 'image/png' | 'image/gif';

export const saveType = (transparent: boolean): SaveType => (transparent ? 'image/png' : 'image/jpeg');

export function saveName(name: string, type: SaveType): string {
  const base = name.trim().replace(/\.[A-Za-z0-9]{1,5}$/, '') || 'photo';
  return `${base}${type === 'image/png' ? '.png' : type === 'image/gif' ? '.gif' : '.jpg'}`;
}

export function hasAlpha(data: Uint8ClampedArray): boolean {
  for (let i = 3; i < data.length; i += 4) if (data[i]! < 255) return true;
  return false;
}

const encode = (canvas: HTMLCanvasElement, type: string, quality?: number) =>
  new Promise<Blob>((done, fail) => canvas.toBlob((b) => (b ? done(b) : fail(new Error('encode'))), type, quality));

export const isGif = (head: Uint8Array): boolean => head.length >= 4 && head[0] === 0x47 && head[1] === 0x49 && head[2] === 0x46 && head[3] === 0x38;

export async function convertPhoto(href: string, name: string): Promise<{ blob: Blob; name: string }> {
  const res = await fetch(href, { credentials: imgCors(href) === 'use-credentials' ? 'include' : 'same-origin' });
  if (!res.ok) throw new Error('fetch');
  const original = await res.blob();
  if (isGif(new Uint8Array(await original.slice(0, 4).arrayBuffer()))) return { blob: original, name: saveName(name, 'image/gif') };
  const picture = await createImageBitmap(original, { imageOrientation: 'from-image' });
  try {
    const canvas = document.createElement('canvas');
    canvas.width = picture.width;
    canvas.height = picture.height;
    const ctx = canvas.getContext('2d', { willReadFrequently: true })!;
    ctx.drawImage(picture, 0, 0);
    const type = saveType(hasAlpha(ctx.getImageData(0, 0, canvas.width, canvas.height).data));
    if (type === 'image/jpeg') {
      ctx.globalCompositeOperation = 'destination-over';
      ctx.fillStyle = 'white';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
    }
    const blob = await encode(canvas, type, type === 'image/jpeg' ? 0.92 : undefined);
    if (blob.type !== type) throw new Error('encode');
    return { blob, name: saveName(name, type) };
  } finally {
    picture.close();
  }
}

async function handToPhone(blob: Blob, name: string): Promise<void> {
  const files = plugin('Filesystem');
  const sheet = plugin('Share');
  if (!files || !sheet) throw new Error('plugin');
  await Promise.resolve(files.rmdir!({ path: 'handoff', directory: 'CACHE', recursive: true })).catch(() => {});
  const data = await new Promise<string>((done, fail) => {
    const reader = new FileReader();
    reader.onload = () => done(String(reader.result).split(',')[1] ?? '');
    reader.onerror = () => fail(new Error('read'));
    reader.readAsDataURL(blob);
  });
  const path = `handoff/${name.replace(/[\\/:*?"<>|#%]/g, '_').replace(/^(.{50}).*(\.\w+)$/u, '$1$2')}`;
  const { uri } = (await files.writeFile!({ path, data, directory: 'CACHE', recursive: true })) as { uri: string };
  try {
    await sheet.share!({ files: [uri] });
  } catch (e) {
    if ((e as Error | undefined)?.message !== 'Share canceled') throw e;
  }
}

export async function savePhoto(href: string, name: string): Promise<void> {
  const { blob, name: out } = await convertPhoto(href, name);
  if (isAndroidApp()) return handToPhone(blob, out);
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = out;
  a.rel = 'noopener';
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
