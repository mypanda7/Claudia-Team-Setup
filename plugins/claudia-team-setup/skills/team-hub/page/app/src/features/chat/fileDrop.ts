import { useEffect, useRef, useState } from 'react';

const hasFiles = (d: DataTransfer | null) => !!d?.types.includes('Files');
const popUp = () => document.querySelector('[aria-modal="true"], dialog[open]');

export function useFileDrop(take: (files: File[]) => void, canShow: boolean) {
  const [over, setOver] = useState(false);
  const latest = useRef(take);
  latest.current = take;
  useEffect(() => {
    const drag = (e: DragEvent) => {
      if (!hasFiles(e.dataTransfer)) return;
      e.preventDefault();
      setOver(!popUp());
    };
    const leave = (e: DragEvent) => void (e.relatedTarget || setOver(false));
    const drop = (e: DragEvent) => {
      if (!hasFiles(e.dataTransfer)) return;
      e.preventDefault();
      setOver(false);
      if (!popUp()) latest.current([...e.dataTransfer!.files]);
    };
    const paste = (e: ClipboardEvent) => {
      const d = e.clipboardData;
      if (!d?.files.length || d.getData('text/plain') || popUp()) return;
      e.preventDefault();
      latest.current([...d.files]);
    };
    const escape = (e: KeyboardEvent) => void (e.key === 'Escape' && setOver(false));
    const all = { dragenter: drag, dragover: drag, dragleave: leave, drop, paste, keydown: escape } as unknown as Record<string, EventListener>;
    for (const [name, fn] of Object.entries(all)) addEventListener(name, fn);
    return () => {
      for (const [name, fn] of Object.entries(all)) removeEventListener(name, fn);
    };
  }, []);
  return over && canShow;
}
