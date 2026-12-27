import { useState, useSyncExternalStore } from 'react';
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

type Asked = { n: number; rev: string };
type Run = { busy: boolean; failed?: Asked };
let run: Run = { busy: false };
const watchers = new Set<() => void>();
const set = (next: Run) => {
  run = next;
  watchers.forEach((f) => f());
};
const watch = (f: () => void) => (watchers.add(f), () => void watchers.delete(f));
export const clearRunning = () => run;

export async function sendClear(asked: Asked) {
  if (run.busy) return;
  set({ busy: true });
  let status = 0;
  try {
    status = (await hubPost('/api/board/clear', clearBody(asked.n, asked.rev))).status;
  } catch {
  }
  const after = clearAfter(status, asked.n);
  if (after.toast) toast(after.toast);
  if (after.stay) {
    if (!watchers.size) toast(FAILED);
    set({ busy: false, failed: asked });
    void reloadBoard();
    return;
  }
  await reloadBoard();
  set({ busy: false });
}

export function Clear({ count, rev, wide }: { count: number; rev: string; wide: boolean }) {
  const [asking, setAsking] = useState<Asked>();
  const { busy, failed } = useSyncExternalStore(watch, clearRunning, clearRunning);
  const shown = asking ?? failed;
  const now = clearState(count);
  const close = () => {
    setAsking(undefined);
    if (failed) set({ busy, failed: undefined });
  };
  const send = () => {
    if (!shown) return;
    setAsking(undefined);
    void sendClear(shown);
  };
  const words = clearWords(shown?.n ?? count);
  return (
    <>
      <button type="button" className="btn ghost small" disabled={!now.enabled || busy} onClick={() => setAsking({ n: count, rev })}>{now.label}</button>
      <Sheet open={!!shown} onClose={close} title={words.title} variant={wide ? 'side' : 'bottom'} focusSelf>
        <p>{words.body}</p>
        <p className="note">The board is saved first. You can&apos;t undo this.</p>
        {!!failed && <p className="msg err" role="alert">{FAILED}</p>}
        <button type="button" className="btn ghost block pc-danger" onClick={send}>{words.button}</button>
        <button type="button" className="btn ghost block" onClick={close}>Cancel</button>
      </Sheet>
    </>
  );
}
