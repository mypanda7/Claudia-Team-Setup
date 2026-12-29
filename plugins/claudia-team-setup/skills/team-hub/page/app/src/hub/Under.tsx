import { useEffect, useState, useSyncExternalStore } from 'react';
import { createPortal } from 'react-dom';
import { toast } from '../components/ui';
import { copy } from '../copy';
import { shownPreview, showPreview, watchPreview } from './Preview';
import { answerWith, discard, dismiss, isTaken, missed, onAnswering, pickAnswer, sendAgain, under } from './chat';
import { door } from './link';

export function Under() {
  const [at, setAt] = useState<{ n: number; el: HTMLElement }[]>([]);
  const [busy, setBusy] = useState<number>();
  const opened = useSyncExternalStore(watchPreview, shownPreview);
  const [, redraw] = useState(0);
  useEffect(() => {
    const find = () => {
      const now = [...under.keys()].flatMap((n) => {
        const el = document.querySelector<HTMLElement>(`#m${n} .pc-bubble-wrap`);
        return el ? [{ n, el }] : [];
      });
      setAt((was) => (was.length === now.length && was.every((w, i) => w.n === now[i]!.n && w.el === now[i]!.el) ? was : now));
    };
    find();
    const watch = new MutationObserver(find);
    watch.observe(document.body, { childList: true, subtree: true });
    const stop = onAnswering(() => (find(), redraw((n) => n + 1)));
    return () => (watch.disconnect(), stop());
  }, []);
  const run = async (n: number, act: () => Promise<void>) => {
    setBusy(n);
    await act().catch(() => toast(copy.errors.generic));
    setBusy(undefined);
  };
  return at.map(({ n, el }) => {
    const mark = under.get(n);
    if (!mark) return null;
    const press = (words: string, cls: string, what: () => Promise<void>) => (
      <button type="button" className={cls} disabled={busy === n} onClick={() => void run(n, what)}>{words}</button>
    );
    const { row, again, drop, restored, discard: waiting, options, preview, show, typed } = mark;
    const framed = door() !== 'phone';
    const shows = show === undefined ? undefined : under.get(show)?.preview;
    const pick = (n: string, label: string) => {
      if (/\bsay (how|which)\b/i.test(label)) return void (pickAnswer(drop!), document.getElementById('composer')?.focus());
      void answerWith(row, drop!, n);
    };
    return createPortal(
      <>
        {framed && preview && <button type="button" className="btn ghost small pc-hub-dismiss" onClick={() => showPreview(n)}>Show me here</button>}
        {framed && shows && drop && !isTaken(drop) && (
          <button type="button" className={typed ? 'btn ghost small pc-hub-dismiss pc-hub-option' : 'btn pc-hub-option'} onClick={() => showPreview(show!)}>{opened?.n === show ? `Showing: ${shows.name}` : 'Show me here'}</button>
        )}
        {restored && <span className="note pc-hub-restored">Restored after restart</span>}
        {waiting && press('Discard', 'btn ghost small pc-hub-dismiss', () => discard(waiting))}
        {again && press('Not delivered. Tap to send again.', 'note pc-hub-from', () => sendAgain(row, again))}
        {drop && !isTaken(drop) && (
          <button type="button" className="btn ghost small pc-hub-dismiss" onClick={() => (pickAnswer(drop), document.getElementById('composer')?.focus())}>{copy.chat.menu.reply}</button>
        )}
        {typed && (
          <>
            <button type="button" className="btn pc-hub-option" disabled={!typed.link} onClick={() => location.assign(typed.link!)}>Answer in {typed.name}</button>
            <p className="note">{typed.link ? 'This one needs your typed yes. Hop over and type 1 or 0 there 🐼' : `This one needs your typed yes. Open the ${typed.name} session in Claude and type 1 or 0 there 🐼`}</p>
          </>
        )}
        {options && !typed && drop && !isTaken(drop) && options.map((o) => (
          <button key={o.n} type="button" className="btn ghost small pc-hub-dismiss pc-hub-option" onClick={() => pick(o.n, o.label)}>{o.label}</button>
        ))}
        {options && !typed && drop && !isTaken(drop) && missed(drop) && (
          <button type="button" className="note pc-hub-from" onClick={() => void answerWith(row, drop, missed(drop)!.n)}>{copy.chat.notSent}</button>
        )}
        {drop && !options && !typed && press('Dismiss', 'btn ghost small pc-hub-dismiss', () => dismiss(drop))}
      </>,
      el,
      `under-${n}`,
    );
  });
}
