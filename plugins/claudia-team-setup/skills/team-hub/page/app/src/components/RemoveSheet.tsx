import { useState, type ReactNode } from 'react';
import { Sheet } from '../components/ui';
import { copy } from '../copy';

export function RemoveSheet({ open = true, title, text, error, busy, danger, label = copy.admin.confirm, onCancel, onConfirm, children }: { open?: boolean; title: string; text?: string; error?: string | null; busy?: boolean; danger?: boolean; label?: string; onCancel: () => void; onConfirm: () => void | Promise<unknown>; children?: ReactNode }) {
  const [sending, setSending] = useState(false);
  const [failed, setFailed] = useState(false);
  const off = busy || sending;
  const cancel = () => (setFailed(false), onCancel());
  const confirm = () => {
    setFailed(false);
    const done = onConfirm();
    if (!done) return;
    setSending(true);
    void done.then(() => setSending(false), () => (setSending(false), setFailed(true)));
  };
  const line = error ?? (failed ? copy.errors.generic : null);
  const act = <button type="button" className={danger ? 'btn ghost block pc-danger' : 'btn'} disabled={off} aria-busy={off} onClick={confirm}>{label}</button>;
  const back = <button type="button" className={danger ? 'btn block' : 'btn ghost'} disabled={danger && off} onClick={cancel}>{copy.admin.cancel}</button>;
  return (
    <Sheet open={open} onClose={danger && off ? () => undefined : cancel} closeDisabled={danger && off} title={title}>
      {text && <p>{text}</p>}
      {children}
      {danger ? <>{back}{act}</> : <div className="row">{back}{act}</div>}
      {line && <p className="msg err" role="status">{line}</p>}
    </Sheet>
  );
}
