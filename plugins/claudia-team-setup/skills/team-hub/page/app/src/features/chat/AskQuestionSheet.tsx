import { useRef, useState } from 'react';
import { TARGET_REPLY_MAX } from '@app/shared';
import { Sheet } from '../../components/ui';
import { api } from '../../lib/api';
import { useSpeakingAs } from './anonMessage';
import { copy, fill } from '../../copy';

export function AskQuestionSheet({ requestId, handle, onClose, onSent }: { requestId: number; handle: string; onClose: () => void; onSent: () => void }) {
  const [text, setText] = useState('');
  const [failed, setFailed] = useState(false);
  const busy = useRef(false);
  const as = useSpeakingAs();
  const title = fill(copy.rejoin.askTitle, { handle });
  const send = async () => {
    if (busy.current || !text.trim()) return;
    busy.current = true;
    setFailed(false);
    try {
      await api.post(`/api/requests/${requestId}/questions`, { text, as });
      onSent();
    } catch {
      setFailed(true);
    } finally {
      busy.current = false;
    }
  };
  return (
    <Sheet open onClose={onClose} title={title}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); void send(); }}>
        <div className="field">
          <textarea aria-label={title} maxLength={TARGET_REPLY_MAX} value={text} onChange={(e) => setText(e.target.value)} />
          <p className="counter">{text.length}/{TARGET_REPLY_MAX}</p>
        </div>
        {failed && <p className="msg err" role="alert">{copy.errors.generic}</p>}
        <button className="btn">{copy.rejoin.askSend}</button>
        <button type="button" className="btn ghost" onClick={onClose}>{copy.ask.cancel}</button>
      </form>
    </Sheet>
  );
}
