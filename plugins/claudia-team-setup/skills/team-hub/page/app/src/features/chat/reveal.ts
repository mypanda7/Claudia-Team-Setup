import { createContext, useContext, useMemo, useState } from 'react';
import type { MessageInfo } from '@app/shared';
import { canDownload, checkUrl, itemLook, shownUrl, type ItemLook } from './bubbles';
import { usePhotoCheck } from './nudity';
import { viewerSrc } from './shrink';

type Reveal = { has: (id: number) => boolean; add: (id: number) => void };

export const RevealContext = createContext<Reveal>({ has: () => false, add: () => undefined });

export function useRevealState(room: number): Reveal {
  const [state, setState] = useState({ room, ids: new Set<number>() });
  return useMemo(
    () => ({
      has: (id) => state.room === room && state.ids.has(id),
      add: (id) => setState((s) => ({ room, ids: new Set(s.room === room ? s.ids : []).add(id) })),
    }),
    [state, room],
  );
}

export type Viewing = { teen: boolean; mine: boolean; hold: boolean };

export function useItemLook(m: MessageInfo | null, v: Viewing, skip = false): { look: ItemLook; show: () => void } {
  const reveal = useContext(RevealContext);
  const check = usePhotoCheck(m && !skip ? checkUrl(m, v) : null);
  const look = m ? itemLook(m, { ...v, shown: reveal.has(m.id) }, check) : 'hidden';
  return { look, show: () => m && reveal.add(m.id) };
}

export function useMediaSrc(media: { url: string; fullUrl?: string } | null | undefined, guarded: boolean, near: boolean): string {
  const fullCheck = usePhotoCheck(guarded && near ? (media?.fullUrl ?? null) : null);
  if (!media) return '';
  return near ? viewerSrc(media, guarded, fullCheck) : media.url;
}

export function useDownload(m: MessageInfo | null, v: Viewing, reader = false, near = true): { href: string; name: string; photo: boolean } | null {
  const { look } = useItemLook(m, v);
  const src = useMediaSrc(m?.media, v.teen && !v.mine, near && look === 'ok');
  if (!m || !canDownload(m, look, reader)) return null;
  const href = shownUrl(src, v.hold);
  return { href: m.media!.kind === 'video' ? `${href}${href.includes('?') ? '&' : '?'}download=1` : href, name: m.media!.name ?? '', photo: m.media!.kind === 'upload' };
}
