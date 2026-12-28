import { useEffect, useId, useState } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { copy } from '../../copy';
import { useSession } from '../../lib/sessionContext';
import { blockedLine, listenTaps, nativePush } from '../../lib/pushNative';
import { pushState, syncPush, turnOff, turnOn, type PushState } from '../../lib/push';
import { setPopups, usePopups } from '../../lib/popups';
import { maySee, screenName, setStats, tagStarted, track, useStats } from '../../lib/analytics';

export function PushLink() {
  const { me, acting } = useSession();
  const navigate = useNavigate();
  useEffect(() => {
    if (me?.id && !acting) void syncPush(me.id);
  }, [me?.id, acting]);
  useEffect(() => {
    const app = nativePush();
    return app ? listenTaps(app, navigate) : undefined;
  }, [navigate]);
  useEffect(() => {
    const sw = navigator.serviceWorker;
    if (!sw) return;
    const open = (e: MessageEvent) => {
      const path = (e.data as { open?: unknown } | null)?.open;
      if (typeof path === 'string' && /^\/(g\/\d+|dm\/-?\d+|me\/ais|support|invite\/[A-Za-z0-9_-]{1,22})?$/.test(path)) navigate(path);
    };
    sw.addEventListener('message', open);
    sw.startMessages();
    return () => sw.removeEventListener('message', open);
  }, [navigate]);
  return null;
}

export function PushAsk({ id }: { id: number }) {
  const [state, setState] = useState<PushState | null>(null);
  useEffect(() => {
    const asked = `pc_push_ask_${id}`;
    if (localStorage.getItem(asked)) return;
    void pushState(id).then((s) => {
      if (s !== 'off' && s !== 'ios-install') return;
      localStorage.setItem(asked, '1');
      setState(s);
    });
  }, [id]);
  if (!state) return null;
  const done = () => setState(null);
  return (
    <section className="pc-vote" aria-labelledby="pc-push-ask">
      <h2 id="pc-push-ask">{copy.push.askTitle}</h2>
      <p>{state === 'ios-install' ? copy.push.install : copy.push.askText}</p>
      {state === 'off' && <button type="button" className="btn block" onClick={() => void turnOn(id).catch(() => undefined).finally(done)}>{copy.push.turnOn}</button>}
      <button type="button" className="btn ghost block" onClick={done}>{copy.push.notNow}</button>
    </section>
  );
}

export function PushSwitch({ id }: { id: number }) {
  const [state, setState] = useState<PushState | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const read = () => void pushState(id).then(setState);
    read();
    addEventListener('pc-push', read);
    return () => removeEventListener('pc-push', read);
  }, [id]);
  if (!state || state === 'unsupported') return null;
  const flip = async () => {
    setBusy(true);
    await (state === 'on' ? turnOff(id) : turnOn(id)).catch(() => undefined);
    setState(await pushState(id));
    setBusy(false);
  };
  const stuck = state === 'blocked' ? blockedLine(nativePush() != null) : state === 'ios-install' ? copy.push.install : null;
  return (
    <div className="stack">
      <button type="button" role="switch" aria-checked={state === 'on'} className="btn ghost block pc-switch-row pc-push-switch" disabled={busy || stuck != null} aria-describedby={stuck ? 'pc-push-why' : undefined} onClick={() => void flip()}>
        {copy.push.switch}
        <span className="pc-switch" aria-hidden="true" />
      </button>
      {stuck && <p className="note" id="pc-push-why">{stuck}</p>}
    </div>
  );
}

export function PopupsSwitch() {
  const on = usePopups();
  return (
    <button type="button" role="switch" aria-checked={on} className="btn ghost block pc-switch-row pc-push-switch" onClick={() => setPopups(!on)}>
      {copy.popups.switch}
      <span className="pc-switch" aria-hidden="true" />
    </button>
  );
}

export function StatsLink() {
  const { me, acting, statsHere, loading } = useSession();
  const { pathname } = useLocation();
  const may = maySee(me, acting);
  const on = useStats(me?.id, statsHere) && may;
  useEffect(() => {
    track(loading ? 'pause' : on ? ((screenName(pathname) as `/${string}` | null) ?? 'pause') : 'off');
  }, [loading, on, pathname]);
  useEffect(() => {
    if (loading || may || !tagStarted()) return;
    const t = setInterval(() => document.querySelector('[role="dialog"], .pc-page') || location.reload(), 1000);
    return () => clearInterval(t);
  }, [loading, may]);
  return null;
}

export function AnalyticsSwitch({ id }: { id: number }) {
  const { statsHere } = useSession();
  const on = useStats(id, statsHere);
  const note = useId();
  return (
    <div className="stack" style={{ gap: 8 }}>
      <button type="button" role="switch" aria-checked={on} aria-describedby={note} className="btn ghost block pc-switch-row pc-push-switch" onClick={() => setStats(id, !on)}>
        {copy.stats.switch}
        <span className="pc-switch" aria-hidden="true" />
      </button>
      <p className="note" id={note}>{copy.stats.note}</p>
    </div>
  );
}
