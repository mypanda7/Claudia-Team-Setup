import { useEffect } from 'react';
import type { MemberInfo } from '@app/shared';
import { Avatar } from '../../components/ui';
import { MembersIcon } from '../../components/icons';
import { copy } from '../../copy';

export function TagList({ id, rows, sel, onPick }: { id: string; rows: { name: string; member: MemberInfo | null }[]; sel: number; onPick: (name: string) => void }) {
  useEffect(() => {
    document.getElementById(`${id}-${sel}`)?.scrollIntoView({ block: 'nearest' });
  }, [id, sel]);
  return (
    <div id={id} className="card pc-at-list" role="listbox" aria-label={copy.chat.members} onPointerDown={(e) => e.preventDefault()}>
      {rows.map(({ name, member }, i) => (
        <button key={member?.id ?? 0} id={`${id}-${i}`} type="button" role="option" tabIndex={-1} aria-selected={i === sel} onClick={() => onPick(name)}>
          {member ? <Avatar emoji={member.avatar} imageUrl={member.avatarUrl} size={32} /> : <span className="pc-at-all" aria-hidden="true"><MembersIcon size={22} /></span>}
          <span>{name}</span>
          {!member && <small>{copy.chat.tagAll}</small>}
        </button>
      ))}
    </div>
  );
}
