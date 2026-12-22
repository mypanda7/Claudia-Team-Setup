import { useRef, useState } from 'react';

export const HUB_COMMAND = '/claudia-team-setup:team-hub';

export function CopyCommand({ command = HUB_COMMAND }: { command?: string }) {
  const [copied, setCopied] = useState(false);
  const [note, setNote] = useState('');
  const text = useRef<HTMLElement>(null);
  const copy = () => {
    setNote('');
    const failed = () => {
      setNote('Select and copy the text above');
      if (text.current) getSelection()?.selectAllChildren(text.current);
    };
    if (!navigator.clipboard?.writeText) return failed();
    navigator.clipboard.writeText(command).then(() => (setCopied(true), void setTimeout(() => setCopied(false), 2000)), failed);
  };
  return (
    <>
      <div className="row spread wrap-row">
        <code ref={text}>{command}</code>
        <button type="button" className="btn ghost small" onClick={copy}>{copied ? 'Copied' : 'Copy'}</button>
      </div>
      {note && <p className="note" role="status">{note}</p>}
    </>
  );
}
