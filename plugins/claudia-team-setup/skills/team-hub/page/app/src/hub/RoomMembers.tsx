import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Link } from 'react-router';
import { MembersIcon } from '../components/icons';
import { Avatar, Sheet } from '../components/ui';
import { keepShut, panelShut } from '../features/entry/Shell';
import { roomMembers, type Contact } from './api';

const WIDE = '(min-width: 1280px)';
const SHUT = 'pc-members-shut';

function useEl(selector: string) {
  const [el, setEl] = useState<Element | null>(null);
  useEffect(() => {
    const find = () => setEl(document.querySelector(selector));
    find();
    const watch = new MutationObserver(find);
    watch.observe(document.body, { childList: true, subtree: true });
    return () => watch.disconnect();
  }, [selector]);
  return el;
}

export function RoomMembers({ id, onClose }: { id: number; onClose: () => void }) {
  const head = useEl('.pc-chat-header.pc-room-header');
  const layout = useEl('.pc-chat-layout');
  const [list, setList] = useState<Contact[] | null>();
  const [wide, setWide] = useState(() => matchMedia(WIDE).matches);
  const [shut, setShut] = useState(() => panelShut(SHUT));
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    let live = true;
    const read = () => void roomMembers(id).then((l) => live && setList(l), () => undefined);
    read();
    const timer = setInterval(read, 5000);
    const mq = matchMedia(WIDE);
    const change = () => (setWide(mq.matches), setOpen(false));
    mq.addEventListener('change', change);
    return () => ((live = false), clearInterval(timer), mq.removeEventListener('change', change));
  }, [id]);
  if (!head || list === undefined) return null;
  if (!list) return createPortal(<button type="button" className="icon-btn pc-hub-close" aria-label="Close" onClick={onClose}><span aria-hidden="true">✕</span></button>, head);
  const shutPanel = (next: boolean) => {
    setShut(next);
    keepShut(SHUT, next);
    if (next) button.current?.focus();
  };
  const rows = list.map((c) => (
    <Link key={c.key} className="pc-mine-row" to={`/dm/${c.id}`}>
      <Avatar emoji={c.other.avatar} imageUrl={c.other.avatarUrl} size={40} status={c.other.status} /> <span className="pc-mine-name">{c.other.handle}</span>
    </Link>
  ));
  return (
    <>
      {createPortal(
        <button ref={button} type="button" className="icon-btn pc-members-btn" aria-label="Members" aria-expanded={wide ? !shut : undefined} aria-haspopup={wide ? undefined : 'dialog'} onClick={() => (wide ? shutPanel(!shut) : setOpen(true))}>
          <MembersIcon />
        </button>,
        head,
      )}
      {wide && !shut && layout && createPortal(
        <aside className="pc-member-panel" aria-label="Members">
          <div className="pc-members-head">
            <h2>Members</h2>
            <button type="button" className="icon-btn pc-rail-close" aria-label="Close" onClick={() => shutPanel(true)}><span aria-hidden="true">✕</span></button>
          </div>
          <div>{rows}</div>
        </aside>,
        layout,
      )}
      <Sheet open={open} onClose={() => setOpen(false)} title="Members" variant="side" focusSelf>
        {rows}
      </Sheet>
    </>
  );
}
