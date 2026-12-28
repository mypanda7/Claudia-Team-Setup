import { useEffect, useState } from 'react';

const SIDE = 16;

export function looksSame(a: ArrayLike<number>, b: ArrayLike<number>): boolean {
  let off = 0;
  for (let i = 0; i < a.length; i++) off += Math.abs(a[i]! - b[i]!);
  return a.length === b.length && off / a.length < 4;
}

async function shrunk(photo: Blob | string) {
  const bmp = await createImageBitmap(typeof photo === 'string' ? await (await fetch(photo, { credentials: 'include' })).blob() : photo);
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = SIDE;
  const ctx = canvas.getContext('2d')!;
  ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(bmp, 0, 0, SIDE, SIDE);
  bmp.close();
  return ctx.getImageData(0, 0, SIDE, SIDE).data;
}

export function useSamePhoto(other: string | null | undefined, open: boolean, close: () => void) {
  const [same, setSame] = useState(false);
  useEffect(() => setSame(false), [open]);
  const picked = async (photo: Blob | string) => {
    const is = Boolean(other) && (await Promise.all([shrunk(photo), shrunk(other!)]).then(([a, b]) => looksSame(a, b), () => false));
    setSame(is);
    if (!is) close();
  };
  return { same, picked };
}
