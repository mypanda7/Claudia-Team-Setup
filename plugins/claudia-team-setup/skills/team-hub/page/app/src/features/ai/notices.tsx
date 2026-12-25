import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router';
import type { AiNotice } from '@app/shared';
import { api } from '../../lib/api';
import { chime } from '../../lib/sound';
import { useSession } from '../../lib/sessionContext';
import { copy, fill } from '../../copy';

let list: AiNotice[] = [];
let primed = false;
const listeners = new Set<() => void>();
const changed = () => listeners.forEach((f) => f());

export function useAiNotices(): AiNotice[] {
  const { me } = useSession();
  const loc = useLocation();
  const [, rerender] = useState(0);
  const adult = Boolean(me && !me.isGuest && me.ageBand === 'adult' && me.aiMembers);
  useEffect(() => {
    if (!adult) return;
    const f = () => rerender((n) => n + 1);
    listeners.add(f);
    return () => {
      listeners.delete(f);
      if (!listeners.size) (list = []), (primed = false);
    };
  }, [me?.id, adult]);
  useEffect(() => {
    if (adult)
      api.get<AiNotice[]>('/api/me/ai-notices').then(
        (l) => {
          if (primed && l.some((x) => !list.some((y) => y.id === x.id))) chime();
          primed = true;
          list = l;
          changed();
        },
        () => undefined,
      );
  }, [me?.id, adult, loc.pathname]);
  return adult ? list : [];
}

function seen(id: number) {
  list = list.filter((n) => n.id !== id);
  changed();
  void api.post(`/api/me/ai-notices/${id}/seen`).catch(() => undefined);
}

export function AiNoticeCards() {
  const notices = useAiNotices();
  const navigate = useNavigate();
  const box = useRef<HTMLDivElement>(null);
  const gone = useRef(false);
  useEffect(() => {
    if (!gone.current) return;
    gone.current = false;
    (box.current?.querySelector<HTMLElement>('button') ?? box.current)?.focus();
  }, [notices.length]);
  return (
    <div className="stack" role="status" ref={box} tabIndex={-1} style={notices.length ? { outline: 'none' } : { position: 'absolute', outline: 'none' }}>
      {notices.map((n) => (
        <div key={n.id} className="card stack" style={{ gap: 8 }}>
          <p style={{ overflowWrap: 'anywhere' }}>{fill(n.state === 'waiting' ? copy.ais.noticeAsked : copy.ais.noticeJoined, { name: n.ai, room: n.room })}</p>
          <div className="row wrap-row">
            <button className="btn small" onClick={() => (seen(n.id), navigate('/me/ais'))}>{copy.ais.checkIt}</button>
            <button className="btn ghost small" onClick={() => ((gone.current = true), seen(n.id))}>{copy.ais.gotIt}</button>
          </div>
        </div>
      ))}
    </div>
  );
}
