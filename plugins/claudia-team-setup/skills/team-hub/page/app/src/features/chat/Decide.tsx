import { useSession } from '../../lib/sessionContext';
import { toast } from '../../components/ui';
import { copy } from '../../copy';

export function useBlocked(): (() => void) | null {
  const { acting } = useSession();
  return acting && acting.mode !== 'act' ? () => toast(copy.admin.act.blocked) : null;
}

export const blockedProps = (b: (() => void) | null) => (b ? { 'aria-disabled': true as const, onClick: (e: { preventDefault: () => void }) => (e.preventDefault(), b()) } : {});
export const blockedCls = (b: (() => void) | null) => (b ? ' pc-blocked' : '');
