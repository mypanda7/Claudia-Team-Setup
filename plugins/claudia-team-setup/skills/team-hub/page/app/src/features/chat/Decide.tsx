import { useState } from 'react';
import { api } from '../../lib/api';
import { useSession } from '../../lib/sessionContext';
import { Sheet, toast } from '../../components/ui';
import { copy } from '../../copy';

export function useBlocked(): (() => void) | null {
  const { acting } = useSession();
  return acting ? () => toast(copy.admin.act.blocked) : null;
}

export const blockedProps = (b: (() => void) | null) => (b ? { 'aria-disabled': true as const, onClick: (e: { preventDefault: () => void }) => (e.preventDefault(), b()) } : {});
export const blockedCls = (b: (() => void) | null) => (b ? ' pc-blocked' : '');

export function useDeciding(): boolean {
  const { acting } = useSession();
  return __ACT_AS__ && Boolean(acting && !acting.viewOnly);
}

export function DecideButtons({ url, onChanged, yesOnly }: { url: string; onChanged: () => void; yesOnly?: boolean }) {
  const { acting } = useSession();
  const [asking, setAsking] = useState<'yes' | 'no' | null>(null);
  const [busy, setBusy] = useState(false);
  if (!__ACT_AS__ || !acting || acting.viewOnly) return null;
  const go = async () => {
    setBusy(true);
    await api.post(url, { result: asking }).catch(() => toast(copy.errors.generic));
    setBusy(false);
    setAsking(null);
    onChanged();
  };
  return (
    <>
      <div className="row">
        <button type="button" className="btn" onClick={() => setAsking('yes')}>{copy.admin.act.decideYes}</button>
        {!yesOnly && <button type="button" className="btn ghost" onClick={() => setAsking('no')}>{copy.admin.act.decideNo}</button>}
      </div>
      {asking && (
        <Sheet open onClose={() => setAsking(null)} title={copy.admin.act.decideTitle}>
          <p>{copy.admin.act.decideBody}</p>
          <div className="row">
            <button type="button" className="btn ghost" onClick={() => setAsking(null)}>{copy.admin.act.cancel}</button>
            <button type="button" className="btn" disabled={busy} onClick={() => void go()}>{copy.admin.act.decide}</button>
          </div>
        </Sheet>
      )}
    </>
  );
}
