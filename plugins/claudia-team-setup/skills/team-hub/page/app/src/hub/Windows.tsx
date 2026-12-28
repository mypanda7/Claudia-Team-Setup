import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Sheet } from '../components/ui';
import { RemoveSheet } from '../features/admin/RemoveSheet';
import { fromOther } from './chat';
import { hubGet, hubPost, hubWindows, refused, type Pairings } from './link';

const lastUsed = (at: string) => `last used ${new Date(at).getDate()} ${new Date(at).toLocaleString('en-US', { month: 'short' })}`;
const FAILED = "Couldn't remove that. Try again.";

function dayTime(at: string) {
  const d = new Date(at);
  return `${d.getDate()} ${d.toLocaleString('en-US', { month: 'short' })}, ${d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}`;
}

function poll(load: () => unknown) {
  const seen = () => void (document.visibilityState === 'visible' && load());
  void load();
  const timer = setInterval(seen, 5000);
  document.addEventListener('visibilitychange', seen);
  return () => {
    clearInterval(timer);
    document.removeEventListener('visibilitychange', seen);
  };
}

export function Unpaired() {
  const [show, setShow] = useState(false);
  useEffect(() => {
    let stop: (() => void) | undefined;
    let gone = false;
    void refused.then((no) => {
      if (!no || gone) return;
      stop = poll(() => hubGet<{ others: boolean }>('/api/chat/others').then((got) => setShow(got.others), () => undefined));
    });
    return () => {
      gone = true;
      stop?.();
    };
  }, []);
  const banner = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    const el = banner.current;
    if (!el) return;
    const size = new ResizeObserver(() => document.body.style.setProperty('--hub-banner', `${el.offsetHeight}px`));
    size.observe(el);
    return () => (size.disconnect(), void document.body.style.removeProperty('--hub-banner'));
  }, [show]);
  return show ? (
    <p ref={banner} className="pc-banner pc-hub-unpaired" role="alert">
      {"This window couldn't pair. Other windows are paired and can send messages as you. If you didn't open them, restart Claudia."}
    </p>
  ) : null;
}

export function FromOther({ onOpen }: { onOpen: () => void }) {
  const [at, setAt] = useState<HTMLElement[]>([]);
  useEffect(() => {
    const find = () => {
      const now = [...fromOther].flatMap((n) => document.querySelector<HTMLElement>(`#m${n} .pc-bubble-wrap`) ?? []);
      setAt((was) => (was.length === now.length && was.every((el, i) => el === now[i]) ? was : now));
    };
    find();
    const watch = new MutationObserver(find);
    watch.observe(document.body, { childList: true, subtree: true });
    return () => watch.disconnect();
  }, []);
  return at.map((el) =>
    createPortal(<button type="button" className="note pc-hub-from" onClick={onOpen}>Sent from another window</button>, el, el.parentElement!.id),
  );
}

export function useFootBoxes() {
  const [at, setAt] = useState<HTMLElement[]>([]);
  useEffect(() => {
    const find = () => {
      const now = [...document.querySelectorAll('.pc-rail, .pc-rail-col > .pc-leftbar')].map((bar) => {
        const box = bar.querySelector<HTMLElement>(':scope > .pc-hub-windows-box')
          ?? Object.assign(document.createElement('div'), { className: 'pc-hub-windows-box' });
        if (bar.lastElementChild !== box) bar.append(box);
        return box;
      });
      setAt((was) => (was.length === now.length && was.every((el, i) => el === now[i]) ? was : now));
    };
    find();
    const watch = new MutationObserver(find);
    watch.observe(document.body, { childList: true, subtree: true });
    return () => {
      watch.disconnect();
      document.querySelectorAll('.pc-hub-windows-box').forEach((el) => el.remove());
    };
  }, []);
  return at;
}

function WindowsLine({ count, at, onOpen }: { count: number; at: HTMLElement[]; onOpen: () => void }) {
  const words = count === 1 ? '1 chat window' : `${count} chat windows`;
  return at.map((el) =>
    createPortal(
      el.parentElement?.classList.contains('pc-leftbar') ? (
        <button type="button" className="icon-btn pc-hub-windows-icon" aria-label={words} aria-haspopup="dialog" onClick={onOpen}>
          {WINDOWS_ICON}
        </button>
      ) : (
        <button type="button" className="note pc-hub-windows" aria-haspopup="dialog" onClick={onOpen}>{words}</button>
      ),
      el,
      el.parentElement?.className,
    ),
  );
}

const WINDOWS_ICON = (
  <svg width={22} height={22} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
    <rect x="9" y="9" width="11" height="11" rx="2" /><path d="M5 15H4V4h11v1" />
  </svg>
);

export function useWindows(boxes: HTMLElement[]) {
  const [all, setAll] = useState<Pairings>();
  const [open, setOpen] = useState(false);
  const [asking, setAsking] = useState<{ pair: string } | { device: string }>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const removed = useRef(0);

  const load = useCallback(async () => {
    const before = removed.current;
    try {
      const got = await hubWindows();
      if (before === removed.current) setAll(got);
    } catch (e) {
      if ((e as { data?: unknown }).data === 'removed') setAll((was) => was && { ...was, count: 0 });
    }
  }, []);
  useEffect(() => poll(load), [load]);

  const cut = !!all?.list.find((w) => w.self)?.revoked;
  useEffect(() => {
    if (cut) setOpen(true);
  }, [cut]);

  const remove = async (who: { pair: string } | { device: string }) => {
    if (busy) return false;
    setBusy(true);
    setError(undefined);
    try {
      const got = await hubPost('/api/chat/revoke', who);
      if (got.status !== 200) throw new Error('refused');
      removed.current++;
      setAll((got.body as { pairings: Pairings }).pairings);
      return true;
    } catch {
      setError(FAILED);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const close = () => {
    setOpen(false);
    setError(undefined);
  };

  const show = useCallback(() => (setOpen(true), void load()), [load]);
  const line = all && (all.count > 1 || (cut && all.count > 0)) && <WindowsLine at={boxes} count={all.count} onOpen={show} />;
  const live = (w: Pairings['list'][number]) => !w.revoked && !w.closed;
  const sheets = all && (
    <>
      <Sheet open={open} onClose={close} title="Chat windows" variant={matchMedia('(min-width: 768px)').matches ? 'side' : 'bottom'}>
        <p>{"These windows can send messages as you. Remove any you don't recognise."}</p>
        <ul className="pc-windows">
          {all.devices?.map((d) => (
            <li key={d.device} className="row spread" tabIndex={-1}>
              <div>
                Remembered browser<span className="note">{` · Added ${dayTime(d.made)} · ${lastUsed(d.last)}`}</span>
                {all.list.filter((w) => w.device === d.device && live(w)).map((w) => (
                  <div key={w.pair}>
                    Opened {dayTime(w.at)}
                    {w.self && <div className="note">This window</div>}
                  </div>
                ))}
                {!all.list.some((w) => w.device === d.device && live(w)) && <div className="note">No windows open right now</div>}
              </div>
              <button
                type="button"
                className="btn ghost small"
                aria-busy={busy}
                onClick={(e) => {
                  const row = e.currentTarget.closest('li');
                  if (d.self) {
                    setError(undefined);
                    setAsking({ device: d.device });
                  } else void remove({ device: d.device }).then((ok) => ok && row?.focus());
                }}
              >
                Remove
              </button>
            </li>
          ))}
          {all.list.filter((w) => !w.device || (live(w) && !all.devices?.some((d) => d.device === w.device))).reverse().map((w) => (
            <li key={w.pair} className="row spread" tabIndex={-1}>
              <div>
                Opened {dayTime(w.at)}
                {w.self && <div className="note">This window</div>}
              </div>
              {w.revoked || w.closed ? <span className="note">{w.revoked ? 'Removed' : 'Closed'}</span> : (
                <button
                  type="button"
                  className="btn ghost small"
                  aria-busy={busy}
                  onClick={(e) => {
                    const row = e.currentTarget.closest('li');
                    if (w.self) {
                      setError(undefined);
                      setAsking({ pair: w.pair });
                    } else void remove({ pair: w.pair }).then((ok) => ok && row?.focus());
                  }}
                >
                  Remove
                </button>
              )}
            </li>
          ))}
        </ul>
        {all.made >= all.max && <p className="note">No more windows can be added until Claudia restarts.</p>}
        {error && !asking && <p className="msg err" role="alert">{error}</p>}
      </Sheet>
      {asking && (
        <RemoveSheet
          title="Remove this window?"
          text="You'll need /claudia-team-setup:team-hub to chat here again."
          label="Remove"
          error={error ?? null}
          busy={busy}
          onCancel={() => (setAsking(undefined), setError(undefined))}
          onConfirm={() => void remove(asking).then((ok) => ok && setAsking(undefined))}
        />
      )}
    </>
  );
  return { line, sheets, show };
}
