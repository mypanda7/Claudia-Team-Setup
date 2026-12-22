import { useRef } from 'react';
import { API_BASE } from '../../lib/native';
import { SWIPE_REPLY, swipeTo } from './bubbles';

export const phoneWeb = () => !API_BASE && window.matchMedia('not all and (hover: hover) and (pointer: fine)').matches;

const moving = (at: HTMLElement) => at.closest<HTMLElement>('.pc-bubble') ?? at;

export function useSwipeReply() {
  const swipe = useRef<{ id: number; x: number; y: number; dx: number; on: boolean } | null>(null);
  const swiped = useRef(false);
  const holder = (at: HTMLElement) => (at.matches('.pc-tile') ? moving(at) : at);
  const end = (at: HTMLElement) => {
    swipe.current = null;
    const b = moving(at);
    delete b.dataset.drag;
    delete holder(at).dataset.swipe;
    b.style.translate = '';
    b.style.removeProperty('--swipe');
  };
  return (onReply: (() => void) | undefined) => ({
    down: (e: React.PointerEvent<HTMLElement>) => {
      swiped.current = false;
      const free = !(e.target as Element).closest('input, video, .pc-video');
      swipe.current = onReply && e.pointerType === 'touch' && e.isPrimary && free ? { id: e.pointerId, x: e.clientX, y: e.clientY, dx: 0, on: false } : null;
    },
    move: (e: React.PointerEvent<HTMLElement>) => {
      const s = swipe.current;
      if (!s || s.id !== e.pointerId) return false;
      const dx = swipeTo(s.on, e.clientX - s.x, e.clientY - s.y);
      if (dx === null) swipe.current = null;
      if (dx === null || dx === undefined) return false;
      s.on = swiped.current = true;
      s.dx = dx;
      const b = moving(e.currentTarget);
      b.dataset.drag = '';
      holder(e.currentTarget).dataset.swipe = '';
      b.style.translate = `${dx}px`;
      b.style.setProperty('--swipe', String(Math.min(dx / SWIPE_REPLY, 1)));
      return true;
    },
    up: (e: React.PointerEvent<HTMLElement>) => {
      const s = swipe.current;
      if (!s?.on || s.id !== e.pointerId) return;
      end(e.currentTarget);
      if (s.dx >= SWIPE_REPLY) onReply?.();
    },
    cancel: (e: React.PointerEvent<HTMLElement>) => {
      if (swipe.current) end(e.currentTarget);
    },
    click: (e: React.MouseEvent) => {
      if (!swiped.current || !e.detail) return;
      swiped.current = false;
      e.preventDefault();
      e.stopPropagation();
    },
  });
}
