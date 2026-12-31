import { useRef, useState } from 'react';
import { TARGET_REPLY_MAX } from '@app/shared';
import { IncognitoIcon } from '../../components/icons';
import { Sheet } from '../../components/ui';
import { api, ApiError } from '../../lib/api';
import { copy } from '../../copy';
import { useSession } from '../../lib/sessionContext';
import { AnonProfileSheet } from '../chat/AnonProfileSheet';
import '../chat/chat.css';

export function AskSheet({ groupId, code, title, noText, anon, onClose, onSent, onIn }: {
  groupId?: number;
  code?: string;
  title: string;
  noText: boolean;
  anon?: boolean;
  onClose: () => void;
  onSent: () => void;
  onIn: () => void;
}) {
  const [message, setMessage] = useState('');
  const [error, setError] = useState<string | null>(null);
  const busy = useRef(false);
  const [sending, setSending] = useState(false);
  const { me } = useSession();
  const [asAnon, setAsAnon] = useState(anon ?? false);
  const [creating, setCreating] = useState(false);
  const send = async () => {
    if (busy.current) return;
    busy.current = true;
    setSending(true);
    setError(null);
    try {
      await api.post(code ? `/api/invites/${code}/request` : `/api/groups/${groupId}/request`, { ...(noText ? {} : { message }), ...(code || asAnon || anon === false ? { anon: asAnon } : {}) });
      onSent();
    } catch (e) {
      const err = e instanceof ApiError ? e.code : '';
      if (err === 'let_in' || err === 'already_member' || (err === 'removed' && !code)) onIn();
      else if (code && (err === 'request_wait' || err === 'invite_not_found')) onIn();
      else if (err === 'request_already_open') onSent();
      else setError(err === 'parent_needed' ? copy.entry.parentNeeded : err === 'request_limit' ? copy.ask.limit : err === 'group_full' ? copy.list.full : copy.errors.generic);
    } finally {
      busy.current = false;
      setSending(false);
    }
  };
  const anonSwitch = me && !me.isGuest && (
    <button type="button" role="switch" aria-checked={asAnon} aria-label={copy.anon.switch} className="pc-switch-row pc-anon-switch" onClick={() => (!asAnon && !me.anon ? setCreating(true) : setAsAnon(!asAnon))}>
      <span>{copy.anon.switch}</span>
      <span className="pc-switch" aria-hidden="true"><IncognitoIcon size={22} /></span>
    </button>
  );
  const form = (
    <form className="stack" onSubmit={(e) => { e.preventDefault(); void send(); }}>
      {!noText && (
        <div className="field">
          <label htmlFor="ask-message">{copy.ask.label}</label>
          <textarea id="ask-message" maxLength={TARGET_REPLY_MAX} value={message} onChange={(e) => setMessage(e.target.value)} />
          <p className="counter">{message.length}/{TARGET_REPLY_MAX}</p>
        </div>
      )}
      {error && <p className="msg err" role="alert">{error}</p>}
      <button className="btn" disabled={sending} aria-busy={sending}>{copy.ask.send}</button>
      <button type="button" className="btn ghost" onClick={onClose}>{copy.ask.cancel}</button>
    </form>
  );
  return (
    <>
      {code ? (
        <section className="card pc-invite-card pc-ask-card">
          <div className="pc-invite-head">
            <h2>{title}</h2>
            {anonSwitch}
          </div>
          <p>{copy.confidential.intro}</p>
          {form}
        </section>
      ) : (
        <Sheet open onClose={onClose} title={title} headExtra={anonSwitch} noClose keepTyped={message.trim() !== ''}>{form}</Sheet>
      )}
      <AnonProfileSheet open={creating} saveLabel={copy.anon.save} onClose={() => setCreating(false)} onSaved={() => (setCreating(false), setAsAnon(true))} />
    </>
  );
}
