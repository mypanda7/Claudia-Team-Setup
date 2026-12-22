import { useState } from 'react';
import { Sheet, toast } from '../components/ui';
import { reloadBoard } from './Board';
import { hubPost } from './link';

export const clearRows = (rows: { col: string; move: boolean }[]) => rows.filter((r) => r.col === 'done' && r.move).length;
export const clearState = (n: number) => ({ label: n ? `Clear (${n})` : 'Clear', enabled: n > 0 });
const tasks = (n: number) => `${n} ${n === 1 ? 'task' : 'tasks'}`;
export const clearWords = (n: number) => ({ title: 'Clear Live / Done?', body: `This removes ${tasks(n)} from the board for good.`, button: `Clear ${tasks(n)}`, done: `Cleared ${tasks(n)}.` });
const FAILED = "Couldn't clear. Nothing was removed.";
export const clearAfter = (status: number, n: number) =>
  status === 200 ? { close: true, toast: clearWords(n).done, stay: false }
    : status === 409 ? { close: true, toast: FAILED, stay: false }
      : { close: false, toast: '', stay: true };
export const clearBody = (count: number, rev: string) => ({ count, rev });

export function Clear({ count, rev, wide }: { count: number; rev: string; wide: boolean }) {
  const [asking, setAsking] = useState<{ n: number; rev: string }>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const now = clearState(count);
  const close = () => (setAsking(undefined), setFailed(false));
  const send = async () => {
    if (busy || !asking) return;
    setBusy(true);
    setFailed(false);
    let status = 0;
    try {
      status = (await hubPost('/api/board/clear', clearBody(asking.n, asking.rev))).status;
    } catch {
    }
    setBusy(false);
    const after = clearAfter(status, asking.n);
    if (after.close) close();
    if (after.toast) toast(after.toast);
    if (after.stay) setFailed(true);
    void reloadBoard();
  };
  const words = clearWords(asking?.n ?? count);
  return (
    <>
      <button type="button" className="btn ghost small" disabled={!now.enabled} onClick={() => setAsking({ n: count, rev })}>{now.label}</button>
      <Sheet open={!!asking} onClose={close} title={words.title} variant={wide ? 'side' : 'bottom'} focusSelf>
        <p>{words.body}</p>
        <p className="note">The board is saved first. You can&apos;t undo this.</p>
        {failed && <p className="msg err" role="alert">{FAILED}</p>}
        <button type="button" className="btn ghost block pc-danger" disabled={busy} aria-busy={busy} onClick={() => void send()}>{words.button}</button>
        <button type="button" className="btn ghost block" onClick={close}>Cancel</button>
      </Sheet>
    </>
  );
}
