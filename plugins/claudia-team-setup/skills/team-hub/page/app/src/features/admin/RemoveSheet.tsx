import { Sheet } from '../../components/ui';
import { copy } from '../../copy';

export function RemoveSheet({ title, text, error, busy, danger, label = copy.admin.confirm, onCancel, onConfirm }: { title: string; text: string; error: string | null; busy?: boolean; danger?: boolean; label?: string; onCancel: () => void; onConfirm: () => void }) {
  return (
    <Sheet open onClose={onCancel} title={title}>
      <p>{text}</p>
      <div className="row">
        <button className="btn ghost" onClick={onCancel}>{copy.admin.cancel}</button>
        <button className={danger ? 'btn ghost pc-danger' : 'btn'} disabled={busy} aria-busy={busy} onClick={onConfirm}>{label}</button>
      </div>
      {error && <p className="msg err" role="status">{error}</p>}
    </Sheet>
  );
}
