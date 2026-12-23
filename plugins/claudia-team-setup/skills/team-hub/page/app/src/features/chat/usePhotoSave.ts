import { useRef, useState } from 'react';
import { toast } from '../../components/ui';
import { copy } from '../../copy';
import { savePhoto } from './photoSave';

export function usePhotoSave(): { busy: boolean; save: (e: { preventDefault: () => void }, href: string, name: string) => void } {
  const [busy, setBusy] = useState(false);
  const going = useRef(false);
  return {
    busy,
    save: (e, href, name) => {
      e.preventDefault();
      if (going.current) return;
      going.current = true;
      setBusy(true);
      savePhoto(href, name)
        .catch(() => toast(copy.errors.generic))
        .finally(() => {
          going.current = false;
          setBusy(false);
        });
    },
  };
}
