import { Loading, Pic } from '../../components/Loading';
import { useRef } from 'react';
import type { MessageInfo } from '@app/shared';
import { EyeOffIcon, FileIcon } from '../../components/icons';
import { formatBytes } from '../../lib/formatBytes';
import { copy, fill } from '../../copy';
import { canReply, shownUrl } from './bubbles';
import { time } from './parts';
import { useItemLook } from './reveal';
import { phoneWeb, useSwipeReply } from './swipeReply';

export type TileProps = {
  items: MessageInfo[];
  mine: boolean;
  teen: boolean;
  hold: boolean;
  onMenu?: (m: MessageInfo, anchor: HTMLElement) => void;
  onReply?: (m: MessageInfo) => void;
  onOpen: (ids: number[], id: number) => void;
};

export function Tiles({ items, ...shared }: TileProps) {
  const more = items.length - 4;
  const ids = items.map((m) => m.id);
  return (
    <div className={items.length === 3 ? 'pc-tiles pc-three' : 'pc-tiles'}>
      {items.slice(0, 4).map((m, i) => (
        <Tile key={m.id} m={m} ids={ids} rest={i === 3 && more > 0 ? items.slice(4) : []} {...shared} />
      ))}
    </div>
  );
}

function Tile({ m, ids, rest, mine, teen, hold, onMenu, onReply, onOpen }: Omit<TileProps, 'items'> & { m: MessageInfo; ids: number[]; rest: MessageInfo[] }) {
  const { look } = useItemLook(m, { teen, mine, hold });
  const media = m.media;
  const video = media?.kind === 'video' || Boolean(m.videoHidden);
  const file = look === 'ok' && media?.kind === 'file';
  const handle = m.handle ?? copy.chat.deletedMember;
  const alt = media?.alt || fill(video ? copy.chat.videoFrom : copy.chat.photoFrom, { handle });
  const src = video ? media?.posterUrl : media?.url;
  const covered =
    look === 'hidden' ? (video ? copy.teen.hiddenVideo : copy.teen.hidden)
    : look === 'held' ? fill(copy.direct.requestPhoto, { name: handle })
    : look === 'ok' ? null
    : video ? copy.teen.uncheckedVideo : copy.teen[look === 'flagged' ? 'nudity' : look];
  const press = useRef<ReturnType<typeof setTimeout> | null>(null);
  const touched = useRef(false);
  const stop = () => void (press.current && clearTimeout(press.current));
  const swipeReply = useSwipeReply();
  const swipe = swipeReply(onReply && phoneWeb() && canReply(m, false) ? () => onReply(m) : undefined);
  const top = [...m.reactions].sort((a, b) => b.count - a.count)[0];
  return (
    <button
      type="button"
      className={`pc-media pc-tile${covered ? ' pc-media-hidden' : file ? ' pc-tile-file' : ''}`}
      id={`m${m.id}`}
      title={time(m.createdAt)}
      aria-label={[covered ?? (file ? media.name : alt), rest.length ? fill(copy.chat.moreTiles, { n: rest.length }) : null].filter(Boolean).join(', ')}
      onClick={() => onOpen(ids, m.id)}
      onPointerDown={(e) => {
        touched.current = e.pointerType === 'touch';
        swipe.down(e);
      }}
      onPointerMove={swipe.move}
      onPointerUp={swipe.up}
      onPointerCancel={swipe.cancel}
      onClickCapture={swipe.click}
      onTouchStart={(e) => {
        const at = e.currentTarget;
        if (onMenu) press.current = setTimeout(() => onMenu(m, at), 500);
      }}
      onTouchEnd={stop}
      onTouchMove={stop}
      onContextMenu={(e) => {
        if (!onMenu) return;
        e.preventDefault();
        if (!touched.current) onMenu(m, e.currentTarget);
      }}
    >
      {look === 'checking' ? (
        <Loading over quiet size={ids.length === 3 && ids[0] !== m.id ? 36 : 56} />
      ) : covered ? (
        <EyeOffIcon size={24} />
      ) : file ? (
        <>
          <FileIcon size={28} />
          <span className="pc-tile-name"><bdi>{media.name}</bdi></span>
          <span className="pc-tile-size">{formatBytes(media.bytes ?? 0)}</span>
        </>
      ) : (
        <>
          {src && <Pic size={ids.length === 3 && ids[0] !== m.id ? 36 : 56} src={shownUrl(src, hold)} alt="" loading="lazy" />}
          {video && <span className="pc-tile-play" aria-hidden="true">{'▶︎'}</span>}
        </>
      )}
      {top && <span className="pc-tile-chip">{top.emoji} {m.reactions.reduce((n, r) => n + r.count, 0)}</span>}
      {rest.length > 0 && <span className="pc-tile-more"><span>{fill(copy.chat.moreTiles, { n: rest.length })}</span></span>}
      { }
      {rest.map((x) => <span key={x.id} className="pc-tile-anchor" id={`m${x.id}`} onClick={(e) => (e.stopPropagation(), onOpen(ids, x.id))} />)}
    </button>
  );
}
