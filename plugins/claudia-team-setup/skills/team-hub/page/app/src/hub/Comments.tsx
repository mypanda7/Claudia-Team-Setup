import { useCallback, useRef, useState, type FormEvent } from 'react';
import { reloadBoard, type Comment, type Row, type Target } from './Board';
import { hubPost, isRestarted } from './link';
import { HELD, useConfirmed } from './Confirm';

export function targetWords(t: Target | null | undefined) {
  if (!t) return '';
  const how = t.how === 'last' ? ' (last to post here)' : t.how === 'default' ? ' (nobody has posted here yet)' : '';
  return `Goes to ${t.name}${how}${t.running === false ? `. ${t.name} isn't running. It will get this when it starts.` : ''}`;
}
export const targetFor = (row: Row, to?: Comment): Target | null => (to ? to.reply_to : row.target) ?? null;
export const quoteLine = (text: string) => text.split(/\r?\n/, 1)[0]!.slice(0, 80);

const when = (at: string) => new Date(at).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
const typed = new Map<string, string>();

export function Comments({ row }: { row: Row }) {
  const n = row.n!;
  const [text, setText] = useState(typed.get(n) ?? '');
  const [to, setTo] = useState<Comment>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [held, setHeld] = useState(false);
  const clearHeld = useCallback(() => setHeld(false), []);
  useConfirmed(held, clearHeld);
  const box = useRef<HTMLTextAreaElement>(null);
  const comments = row.comments ?? [];
  const target = targetFor(row, to);
  const keep = (t: string) => (setText(t), t ? typed.set(n, t) : typed.delete(n));
  const send = async (e: FormEvent) => {
    e.preventDefault();
    const body = text.trim();
    if (!body || busy || !target) return;
    setBusy(true);
    setFailed(false);
    clearHeld();
    let ok = false;
    try {
      const r = await hubPost('/api/board/comment', { n, text: body, ...(to && { to: to.i }) });
      ok = r.status === 200;
      if (r.status === 403 && (r.body as { error?: unknown } | null)?.error === 'confirm') return void (setBusy(false), setHeld(true));
    } catch {
    }
    setBusy(false);
    if (!ok) return void setFailed(true);
    keep('');
    setTo(undefined);
    void reloadBoard();
  };
  return (
    <>
      <h3>Comments</h3>
      {comments.length > 0 && (
        <ul className="pc-comments">
          {comments.map((c) => (
            <li key={c.i} className={c.me ? 'pc-comment me' : 'pc-comment'}>
              <p className="note">{c.me ? 'You' : c.who} · {when(c.at)}</p>
              <p className="pc-comment-text">{c.text}</p>
              {!isRestarted() && <button type="button" className="text-btn" aria-label={`Reply to ${c.me ? 'your comment' : c.who}`} onClick={() => (setTo(c), box.current?.focus())}>Reply</button>}
            </li>
          ))}
        </ul>
      )}
      {!isRestarted() && (
        <form className="stack" onSubmit={(e) => void send(e)}>
          {to && (
            <div className="pc-replying">
              <span>{`Replying to ${to.me ? 'you' : to.who}: ${quoteLine(to.text)}`}</span>
              <button type="button" className="text-btn" onClick={() => (setTo(undefined), box.current?.focus())}>Cancel reply</button>
            </div>
          )}
          <label htmlFor="pc-comment-box" className="visually-hidden">Write a comment</label>
          <textarea id="pc-comment-box" ref={box} rows={3} maxLength={4000} placeholder="Write a comment" value={text} onChange={(e) => keep(e.target.value)} />
          {(failed || held) && <p className="msg err" role="status">{held ? HELD : "Couldn't send. Your text is still here. Try again."}</p>}
          <button type="submit" className="btn small" disabled={busy || !text.trim() || !target}>Send</button>
          <p className="note" role="status">{targetWords(target)}</p>
        </form>
      )}
    </>
  );
}
