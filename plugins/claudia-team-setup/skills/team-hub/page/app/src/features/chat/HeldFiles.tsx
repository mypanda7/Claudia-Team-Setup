import { useEffect, useState } from 'react';
import { CloseIcon, FileTextIcon } from '../../components/icons';
import { copy } from '../../copy';
import { ImageViewer } from './sheets';

export function HeldFiles({ files, onRemove }: { files: File[]; onRemove: (f: File) => void }) {
  return (
    <ul className="pc-held">
      {files.map((f, i) => <Held key={`${i} ${f.name} ${f.size}`} file={f} onRemove={() => onRemove(f)} />)}
    </ul>
  );
}

function Held({ file, onRemove }: { file: File; onRemove: () => void }) {
  const [url, setUrl] = useState('');
  const [viewing, setViewing] = useState(false);
  useEffect(() => {
    const u = file.type.startsWith('image/') ? URL.createObjectURL(file) : '';
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [file]);
  return (
    <li>
      {url ? <button type="button" className="pc-held-view" aria-label={file.name} onClick={() => setViewing(true)}><img src={url} alt="" /></button> : <span className="pc-held-file"><FileTextIcon size={20} /><span>{file.name}</span></span>}
      <button type="button" className="pc-held-x" aria-label={`${copy.chat.heldRemove} ${file.name}`} onClick={onRemove}><span><CloseIcon size={14} /></span></button>
      {viewing && <ImageViewer src={url} alt={file.name} onClose={() => setViewing(false)} />}
    </li>
  );
}
