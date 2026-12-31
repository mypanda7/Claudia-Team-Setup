import type React from 'react';
import { useEffect, useId, useRef, useState } from 'react';
import { FileTextIcon, GifIcon, PhotoIcon, PlusIcon, SmileIcon } from '../../components/icons';
import { toast } from '../../components/ui';
import { Leaving } from '../../lib/leaving';
import { copy } from '../../copy';

export function AttachMenu({ blocked, onPhotos, onFiles, onEmoji, onGif }: { blocked?: string; onPhotos: () => void; onFiles: () => void; onEmoji: (byKey: boolean) => void; onGif: () => void }) {
  const [open, setOpen] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  const id = useId();
  const [spin, setSpin] = useState(0);
  const first = useRef(true);
  useEffect(() => {
    if (first.current) return void (first.current = false);
    setSpin((s) => s + (open ? 135 : 225));
  }, [open]);
  useEffect(() => {
    if (!open) return;
    const row = toggle.current?.closest('.pc-composer-row');
    if (!row) return;
    const inside = (n: Node | null) => !!n && !!(toggle.current?.contains(n) || document.getElementById(id)?.contains(n));
    const out = (e: Event) => !inside(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && (setOpen(false), toggle.current?.focus());
    const blur = (e: FocusEvent) => !inside(e.relatedTarget as Node | null) && setOpen(false);
    document.addEventListener('pointerdown', out);
    document.addEventListener('keydown', esc);
    row.addEventListener('focusout', blur as EventListener);
    return () => {
      document.removeEventListener('pointerdown', out);
      document.removeEventListener('keydown', esc);
      row.removeEventListener('focusout', blur as EventListener);
    };
  }, [open, id]);
  const keepFocus = (e: React.PointerEvent) => e.preventDefault();
  const rows = [
    [copy.chat.menuPhotos, <PhotoIcon size={20} />, () => onPhotos()],
    [copy.chat.menuFiles, <FileTextIcon size={20} />, () => onFiles()],
    [copy.chat.menuEmoji, <SmileIcon size={20} />, (byKey: boolean) => onEmoji(byKey)],
    [copy.chat.menuGif, <GifIcon size={20} />, () => onGif()],
  ] as [string, React.ReactElement, (byKey: boolean) => void][];
  return (
    <>
      <button
        ref={toggle}
        type="button"
        className={blocked ? 'pc-attach pc-tool-off' : 'pc-attach'}
        aria-label={open ? copy.chat.attachClose : copy.chat.attachAny}
        aria-expanded={blocked ? undefined : open}
        aria-controls={id}
        aria-disabled={blocked ? true : undefined}
        onPointerDown={keepFocus}
        onClick={() => (blocked ? toast(blocked) : setOpen(!open))}
      ><span className="pc-attach-glyph" style={{ transform: `rotate(${spin}deg)` }}><PlusIcon size={20} /></span></button>
      <Leaving>{open && (
        <div id={id} className="pc-attach-menu" onPointerDown={keepFocus}>
          <svg className="pc-attach-outline" viewBox={__HUB__ ? '0 0 208 196' : '0 0 208 240'} aria-hidden="true"><defs><linearGradient id="pc-attach-edge" x1="0" y1="0" x2="1" y2="1"><stop offset="0" /><stop offset=".5" /><stop offset="1" /></linearGradient></defs><path id="pc-attach-path" d={__HUB__ ? 'M20 0H188Q208 0 208 20V124Q208 144 188 144H72Q52 144 52 164V170A26 26 0 0 1 0 170V20Q0 0 20 0Z' : 'M20 0H188Q208 0 208 20V168Q208 188 188 188H72Q52 188 52 208V214A26 26 0 0 1 0 214V20Q0 0 20 0Z'} /><use href="#pc-attach-path" className="pc-attach-shine" /></svg>
          <div className="pc-attach-rows">
            {(__HUB__ ? rows.slice(0, 3) : rows).map(([label, icon, run]) => (
              <button key={label} type="button" className="pc-attach-row" onClick={(e) => (setOpen(false), run(e.detail === 0))}>
                <span className="pc-attach-ic" aria-hidden="true">{icon}</span>{label}
              </button>
            ))}
          </div>
        </div>
      )}</Leaving>
    </>
  );
}
