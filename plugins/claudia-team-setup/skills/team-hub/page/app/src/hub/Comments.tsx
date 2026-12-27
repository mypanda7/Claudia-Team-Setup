import { useCallback, useRef, useSyncExternalStore, type FormEvent } from 'react';
import { toast } from '../components/ui';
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
const FAILED = "Couldn't send. Your text is still here. Try again.";
interface Box { text: string; to?: Comment; busy?: boolean; failed?: boolean; held?: boolean }
const EMPTY: Box = { text: '' };
const boxes = new Map<string, Box>();
const watchers = new Map<() => void, string>();
export const boxOf = (n: string) => boxes.get(n) ?? EMPTY;
export const typeComment = (n: string, part: Partial<Box>) => {
  boxes.set(n, { ...boxOf(n), ...part });
  watchers.forEach((_, f) => f());
};

export async function sendComment(n: string) {
  const { text, to, busy } = boxOf(n);
  const body = text.trim();
  if (!body || busy) return;
  typeComment(n, { text: '', to: undefined, busy: true, failed: false, held: false });
  let ok = false;
  let held = false;
  try {
    const r = await hubPost('/api/board/comment', { n, text: body, ...(to && { to: to.i }) });
    ok = r.status === 200;
    held = r.status === 403 && (r.body as { error?: unknown } | null)?.error === 'confirm';
  } catch {
  }
  if (ok) {
    typeComment(n, { busy: false });
    void reloadBoard();
    return;
  }
  const since = boxOf(n);
  typeComment(n, { text: since.text ? `${text}\n${since.text}` : text, to: to ?? since.to, busy: false, failed: !held, held });
  if (![...watchers.values()].includes(n) || isRestarted()) toast(held ? HELD : FAILED);
}

export function Comments({ row }: { row: Row }) {
  const n = row.n!;
  const watch = useCallback((f: () => void) => (watchers.set(f, n), () => void watchers.delete(f)), [n]);
  const read = () => boxOf(n);
  const { text, to, busy, failed, held } = useSyncExternalStore(watch, read, read);
  const clearHeld = useCallback(() => typeComment(n, { held: false }), [n]);
  useConfirmed(!!held, clearHeld);
  const box = useRef<HTMLTextAreaElement>(null);
  const comments = row.comments ?? [];
  const target = targetFor(row, to);
  const setTo = (c?: Comment) => typeComment(n, { to: c });
  const send = (e: FormEvent) => {
    e.preventDefault();
    if (target) void sendComment(n);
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
        <form className="stack" onSubmit={send}>
          {to && (
            <div className="pc-replying">
              <span>{`Replying to ${to.me ? 'you' : to.who}: ${quoteLine(to.text)}`}</span>
              <button type="button" className="text-btn" onClick={() => (setTo(undefined), box.current?.focus())}>Cancel reply</button>
            </div>
          )}
          <label htmlFor="pc-comment-box" className="visually-hidden">Write a comment</label>
          <textarea id="pc-comment-box" ref={box} rows={3} maxLength={4000} placeholder="Write a comment" value={text} onChange={(e) => typeComment(n, { text: e.target.value })} />
          {(failed || held) && <p className="msg err" role="status">{held ? HELD : FAILED}</p>}
          <button type="submit" className="btn small" disabled={busy || !text.trim() || !target}>Send</button>
          <p className="note" role="status">{targetWords(target)}</p>
        </form>
      )}
    </>
  );
}
