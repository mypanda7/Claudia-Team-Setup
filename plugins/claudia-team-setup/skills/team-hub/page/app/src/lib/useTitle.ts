import { useEffect } from 'react';
import { copy } from '../copy';

const up: { page: string }[] = [];
let partner = false;
export const hasPartnerCode = () => partner;
export const partnerCodeRuns = () => ((partner = true), show());

const show = () => {
  const top = partner ? undefined : up[up.length - 1];
  document.title = top ? `${top.page} · ${copy.app.title}` : copy.app.title;
};

export function useTitle(page: string | undefined) {
  useEffect(() => {
    if (!page) return;
    const mine = { page };
    up.push(mine);
    show();
    return () => {
      up.splice(up.indexOf(mine), 1);
      show();
    };
  }, [page]);
}
