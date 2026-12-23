import { pageOf } from './HubNav';
import { useEffect, useRef, useSyncExternalStore } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { Sheet } from '../components/ui';
import { Asking, COLUMNS, FlagPill, PriorityPill, Who, colName, nextOf, tagsOf, pill, useBoard, useWide, withIds, type Col } from './Board';
import { Comments } from './Comments';
import { assign } from './Home';
import { isPriority } from './filters';
import { isRestarted } from './link';
import { openLines } from './marks';
import { keepOpener } from './opener';
import { closePreview } from './Preview';

let openId: string | undefined;
let opener: HTMLElement | null = null;
const listeners = new Set<() => void>();
export function showCard(id: string | undefined) {
  if (id) opener = keepOpener(opener, document.activeElement instanceof HTMLElement && document.activeElement !== document.body ? document.activeElement : null, !!document.querySelector('.pc-card-side')?.contains(document.activeElement));
  openId = id;
  if (id) closePreview();
  listeners.forEach((f) => f());
}

function focusBack(id: string, col: Col) {
  setTimeout(() => {
    const button = document.querySelector<HTMLElement>(`[data-card="${CSS.escape(id)}"]`);
    (button?.offsetParent ? button
      : opener?.isConnected && opener.offsetParent ? opener
      : document.querySelector<HTMLElement>(`.pc-board-rail[data-col="${col}"]`) ?? document.querySelector<HTMLElement>('.pc-board-picker [aria-pressed="true"]'))?.focus();
  });
}

const CHAT_MIN = 360;

export function CardPanel() {
  const id = useSyncExternalStore((f) => (listeners.add(f), () => void listeners.delete(f)), () => openId);
  return id ? <Panel id={id} /> : null;
}

function Panel({ id }: { id: string }) {
  const { doc, move } = useBoard();
  const navigate = useNavigate();
  const { pathname, hash } = useLocation();
  const chat = pathname.startsWith('/dm/') && pageOf(hash) === 'chat';
  const wide = useWide();
  const box = useRef<HTMLElement>(null);
  const card = doc ? withIds(doc.rows).find((c) => c.id === id) : undefined;
  const close = () => {
    showCard(undefined);
    if (card) focusBack(card.id, card.row.col);
  };
  const latest = useRef(close);
  latest.current = close;

  useEffect(() => {
    if (!wide) return;
    box.current?.focus();
    const esc = (e: KeyboardEvent) => void (e.key === 'Escape' && !e.defaultPrevented && !document.querySelector('[role="dialog"]') && latest.current());
    addEventListener('keydown', esc);
    document.body.classList.add('pc-card-open');
    return () => {
      removeEventListener('keydown', esc);
      document.body.classList.remove('pc-card-open');
    };
  }, [wide, id]);
  useEffect(() => {
    if (!wide || !chat) return;
    const fit = () => {
      const side = document.querySelector<HTMLElement>('.pc-rail-col, .pc-rail')?.offsetWidth ?? 0;
      if (innerWidth - side - (box.current?.offsetWidth ?? 0) < CHAT_MIN) showCard(undefined);
    };
    const later = setTimeout(fit);
    addEventListener('resize', fit);
    return () => (clearTimeout(later), removeEventListener('resize', fit));
  }, [wide, chat, pathname]);

  if (!card || !doc) return null;
  const { row } = card;
  const title = `${row.n ? `#${row.n} · ` : ''}${colName(row.col)}`;
  const movable = row.move && doc.rev && !isRestarted();
  const next = nextOf(row);
  const body = (
    <div className="pc-board-panel">
      <FlagPill row={row} />
      <PriorityPill row={row} />
      {isPriority(row) && <p className="note">{row.priority!.why}</p>}
      <Who row={row} all />
      <Asking row={row} go={() => showCard(undefined)} />
      <p>{row.piece}</p>
      {tagsOf(row).length > 0 && <p className="row wrap-row">{tagsOf(row).map(pill)}</p>}
      {openLines(row).length > 0 && <ul className="pc-times">{openLines(row).map((t) => <li key={t} className="note">{t}</li>)}</ul>}
      {row.col !== 'done' && row.waiting && <p className="note">Waiting for: {[row.waiting.who, row.waiting.what].filter(Boolean).join(' — ')}</p>}
      {row.col !== 'done' && row.outside && <p className="note">Outside: {row.outside}</p>}
      {next && <p className="note">Next: {next}</p>}
      {movable && (
        <details className="pc-board-move">
          <summary>Move to: {colName(row.col)}</summary>
          <div className="pc-menu">
            {COLUMNS.filter(([c]) => c !== row.col).map(([c, name]) => (
              <button
                key={c}
                type="button"
                onClick={(e) => {
                  const drop = e.currentTarget.closest('details')!;
                  drop.open = false;
                  drop.querySelector('summary')!.focus();
                  void move({ id: card.id, row, rev: doc.rev! }, c);
                }}
              >
                {name}
              </button>
            ))}
          </div>
        </details>
      )}
      {row.col !== 'done' && (
        <button type="button" className="btn ghost small" onClick={() => (assign(row.piece), showCard(undefined), navigate('/'))}>Assign</button>
      )}
      {row.subtasks && row.subtasks.length > 0 && (
        <>
          <h3>Subtasks</h3>
          <ul className="pc-subtasks">
            {row.subtasks.map((t, i) => <li key={i}><span>{t.name}</span><span className="note">{t.done ? 'Done' : 'Open'}</span></li>)}
          </ul>
        </>
      )}
      {row.n && <Comments key={row.n} row={row} />}
      {row.stage && (
        <>
          <h3>History</h3>
          <p className="note pc-board-hist">{row.stage.split(';').map((s) => s.trim()).filter(Boolean).join('\n')}</p>
        </>
      )}
    </div>
  );
  if (!wide) return <Sheet open onClose={close} title={title} variant="bottom" focusSelf>{body}</Sheet>;
  return (
    <aside ref={box} className="pc-card-side" tabIndex={-1} aria-labelledby="pc-card-title">
      <div className="row spread">
        <h2 id="pc-card-title">{title}</h2>
        <button type="button" className="icon-btn" aria-label="Close" onClick={close}><span aria-hidden="true">✕</span></button>
      </div>
      {body}
    </aside>
  );
}
