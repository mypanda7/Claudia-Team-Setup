import { Pic } from '../../components/Loading';
import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import type { MessageInfo } from '@app/shared';
import { REACTIONS } from '@app/shared';
import { BackIcon, CloseIcon, DownloadIcon, EyeOffIcon, FileIcon, MoreIcon, SmileIcon } from '../../components/icons';
import { formatBytes } from '../../lib/formatBytes';
import { still } from '../../lib/still';
import { useSession } from '../../lib/sessionContext';
import { copy, fill } from '../../copy';
import { nextOpen, shownUrl } from './bubbles';
import { useBlocked } from './Decide';
import { Covered } from './parts';
import { useDownload, useItemLook, useMediaSrc, type Viewing } from './reveal';
import { usePhotoSave } from './usePhotoSave';
import { leaveViewer, ViewerShell } from './sheets';
import { VideoPlayer } from './VideoPlayer';

export type ViewerOpen = { ids: number[]; id: number };

type Props = {
  open: ViewerOpen | null;
  messages: MessageInfo[];
  setOpen: (open: ViewerOpen | null) => void;
  teen: boolean;
  isMine: (m: MessageInfo) => boolean;
  gone?: (m: MessageInfo) => boolean;
  hold: boolean;
  reader: boolean;
  onMore?: (m: MessageInfo) => void;
  onReact?: (m: MessageInfo, emoji: string) => void;
  onAccept?: (userId: number, handle: string) => void;
  onReport: (m: MessageInfo, child: boolean) => void;
};

const handleOf = (m: MessageInfo) => m.handle ?? copy.chat.deletedMember;
const altOf = (m: MessageInfo) =>
  m.media?.alt || fill(m.media?.kind === 'video' || m.videoHidden ? copy.chat.videoFrom : copy.chat.photoFrom, { handle: handleOf(m) });

export function MediaViewer(props: Props) {
  const { open, setOpen } = props;
  const byId = new Map(props.messages.map((m) => [m.id, m]));
  const there = new Set(open?.ids.filter((id) => {
    const m = byId.get(id);
    return m && !m.deleted && (m.media || m.mediaHidden);
  }));
  const id = open ? nextOpen(open.ids, there, open.id) : null;
  const last = useRef<{ items: MessageInfo[]; id: number; ids: number[] } | null>(null);
  if (open && id != null) last.current = { items: open.ids.filter((x) => there.has(x)).map((x) => byId.get(x)!), id, ids: open.ids };
  const shown = open && last.current?.ids === open.ids ? last.current : null;
  useEffect(() => {
    if (open && id !== open.id && (id != null || !shown)) setOpen(id == null ? null : { ids: open.ids, id });
  }, [open, id, shown, setOpen]);
  if (!shown) return null;
  return <Slides {...props} {...shown} leaving={id == null} />;
}

function Slides({ items, ids, id, leaving, ...props }: Props & { items: MessageInfo[]; ids: number[]; id: number; leaving: boolean }) {
  const track = useRef<HTMLDivElement>(null);
  const thumbs = useRef<HTMLDivElement>(null);
  const [picking, setPicking] = useState(false);
  const blocked = useBlocked();
  const at = items.findIndex((m) => m.id === id);
  const m = items[at]!;
  const many = items.length > 1;
  const view = (x: MessageInfo): Viewing => ({ teen: props.teen, mine: props.isMine(x), hold: props.hold });
  const download = useDownload(m, view(m), props.reader);
  const photo = usePhotoSave();
  const left = Boolean(props.gone?.(m));
  const onReact = left ? undefined : props.onReact;
  const looking = useSession().acting?.mode === 'view';
  const close = () => leaveViewer(track.current, () => props.setOpen(null));
  const slide = (i: number) => track.current?.children[i] as HTMLElement | undefined;
  const go = (i: number) => slide(i)?.scrollIntoView({ inline: 'center', block: 'nearest', behavior: still() ? 'instant' : 'smooth' });
  const list = items.map((x) => x.id).join();
  useEffect(() => {
    if (leaving) leaveViewer(track.current, () => props.setOpen(null));
  }, [leaving]);

  useEffect(() => {
    slide(at)?.scrollIntoView({ inline: 'center', block: 'nearest', behavior: 'instant' });
    const seen = new IntersectionObserver(
      (entries) => {
        const shown = entries.find((e) => e.isIntersecting && e.intersectionRatio >= 0.6);
        if (shown) props.setOpen({ ids, id: Number((shown.target as HTMLElement).dataset.id) });
      },
      { root: track.current, threshold: 0.6 },
    );
    for (const el of track.current!.children) seen.observe(el);
    return () => seen.disconnect();
  }, [list]);
  useEffect(() => {
    setPicking(false);
    thumbs.current?.children[at]?.scrollIntoView({ inline: 'nearest', block: 'nearest' });
  }, [at]);

  const keys = (e: KeyboardEvent) => {
    if ((e.target as Element).tagName === 'VIDEO') return;
    const to = { ArrowLeft: at - 1, ArrowRight: at + 1, Home: 0, End: items.length - 1 }[e.key];
    if (to == null) return;
    e.preventDefault();
    go(to);
  };
  const empty = (e: React.MouseEvent) => e.target === e.currentTarget && close();
  const tapTrack = (e: React.MouseEvent) => {
    if (e.target !== e.currentTarget) return;
    const i = items.findIndex((_, k) => {
      const r = slide(k)!.getBoundingClientRect();
      return e.clientX >= r.left && e.clientX <= r.right;
    });
    if (i >= 0 && i !== at) go(i);
    else close();
  };
  const place = (i: number) => `${i + 1} / ${items.length}`;

  return (
    <ViewerShell className="pc-viewer pc-carousel" label={altOf(m)} onClose={close} onKeyDown={keys}>
      <div className="pc-car-top" onClick={empty}>
        {props.onMore && m.id > 0 && !(left && looking && !m.body && !download) && (
          <button type="button" className="pc-car-btn" aria-label={fill(copy.chat.menu.more, { handle: handleOf(m) })} onClick={() => leaveViewer(track.current, () => props.onMore!(m))}>
            <MoreIcon size={20} />
          </button>
        )}
        {many && <span className="pc-car-count">{place(at)}</span>}
        <span className="pc-car-end">
          {download && (
            <a className="pc-car-btn" href={download.href} download={download.name} aria-label={copy.chat.download} aria-busy={download.photo && photo.busy ? true : undefined} onClick={download.photo ? (e) => photo.save(e, download.href, download.name) : undefined}><DownloadIcon size={20} /></a>
          )}
          <button type="button" className="pc-car-btn" aria-label={copy.chat.close} onClick={close}><CloseIcon size={20} /></button>
        </span>
      </div>
      <div className="pc-car-middle">
        <div className="pc-car-track" ref={track} onClick={tapTrack}>
          {items.map((x, i) => (
            <Slide key={x.id} m={x} v={view(x)} current={i === at} near={Math.abs(i - at) <= 1} {...props} onEmpty={empty}
              onReport={(x, child) => leaveViewer(track.current, () => (props.setOpen(null), setTimeout(() => props.onReport(x, child))))} />
          ))}
        </div>
        {at > 0 && <button type="button" className="pc-car-btn pc-car-arrow pc-prev" aria-label={place(at - 1)} onClick={() => go(at - 1)}><BackIcon size={20} /></button>}
        {at < items.length - 1 && <button type="button" className="pc-car-btn pc-car-arrow pc-next" aria-label={place(at + 1)} onClick={() => go(at + 1)}><BackIcon size={20} /></button>}
      </div>
      <div className="pc-car-bottom" onClick={empty}>
        <div className="pc-car-reactions">
          {m.reactions.map((r) =>
            onReact ? (
              <button key={r.emoji} type="button" className={`pc-reaction${r.mine ? ' mine' : ''}${blocked ? ' pc-blocked' : ''}`} aria-pressed={r.mine} aria-disabled={blocked ? true : undefined} aria-label={`${r.emoji} ${r.count}`} onClick={blocked ?? (() => onReact(m, r.emoji))}>
                {r.emoji} {r.count}
              </button>
            ) : (
              <span key={r.emoji} className={`pc-reaction${r.mine ? ' mine' : ''}`}>{r.emoji} {r.count}</span>
            ),
          )}
          {onReact && m.id > 0 && (
            <button type="button" className={`pc-car-btn${blocked ? ' pc-blocked' : ''}`} aria-label={copy.chat.menu.react} aria-expanded={picking} aria-disabled={blocked ? true : undefined} onClick={blocked ?? (() => setPicking(!picking))}>
              <SmileIcon size={20} />
            </button>
          )}
        </div>
        {picking && onReact && (
          <div className="pc-react-row" role="group" aria-label={copy.chat.menu.react}>
            {REACTIONS.map((e) => (
              <button key={e} type="button" className="pc-react-pick" aria-label={`${copy.chat.menu.react} ${e}`} onClick={() => (onReact(m, e), setPicking(false))}>{e}</button>
            ))}
          </div>
        )}
        {many && (
          <div className="pc-car-thumbs" ref={thumbs}>
            {items.map((x, i) => (
              <Thumb key={x.id} m={x} v={view(x)} current={i === at} label={`${altOf(x)}, ${place(i)}`} onClick={() => go(i)} />
            ))}
          </div>
        )}
      </div>
    </ViewerShell>
  );
}

function Slide({ m, v, current, near, reader, onAccept, onReport, onEmpty }: Props & { m: MessageInfo; v: Viewing; current: boolean; near: boolean; onEmpty: (e: React.MouseEvent) => void }) {
  const { look, show } = useItemLook(m, v);
  const media = m.media;
  const src = useMediaSrc(media, v.teen && !v.mine, near && look === 'ok');
  let body;
  if (look !== 'ok' || !media) {
    body = (
      <Covered
        m={m}
        look={look}
        onShow={show}
        onReport={(child) => onReport(m, child)}
        onAccept={reader ? undefined : onAccept}
      />
    );
  } else if (media.kind === 'file') {
    body = (
      <div className="pc-car-file">
        <FileIcon size={48} />
        <p className="pc-car-name"><bdi>{media.name}</bdi></p>
        <p className="note">{formatBytes(media.bytes ?? 0)}</p>
        <p className="note">{copy.chat.fileWarning}</p>
        {!reader && <a className="btn" href={shownUrl(media.url, v.hold)} download={media.name}>{copy.chat.download}</a>}
      </div>
    );
  } else if (media.kind === 'video') {
    const poster = media.posterUrl && shownUrl(media.posterUrl, v.hold);
    body = current ? <VideoPlayer url={shownUrl(media.url, v.hold)} label={altOf(m)} poster={poster} /> : near && poster ? <Pic src={poster} alt={altOf(m)} /> : null;
  } else if (near) {
    const small = shownUrl(media.url, v.hold);
    body = <Pic src={shownUrl(src, v.hold)} alt={altOf(m)} onError={(e) => e.currentTarget.getAttribute('src') !== small && (e.currentTarget.src = small)} />;
  }
  return (
    <div className="pc-slide" data-id={m.id} inert={!current} onClick={onEmpty}>
      {body}
    </div>
  );
}

function Thumb({ m, v, current, label, onClick }: { m: MessageInfo; v: Viewing; current: boolean; label: string; onClick: () => void }) {
  const { look } = useItemLook(m, v);
  const media = m.media;
  const video = media?.kind === 'video';
  const src = video ? media.posterUrl : media?.url;
  return (
    <button type="button" className="pc-thumb" aria-label={label} aria-current={current || undefined} onClick={onClick}>
      {look !== 'ok' || !media ? (
        <EyeOffIcon size={20} />
      ) : media.kind === 'file' ? (
        <FileIcon size={20} />
      ) : (
        <>
          {src && <Pic size={28} src={shownUrl(src, v.hold)} alt="" loading="lazy" />}
          {video && <span aria-hidden="true">{'▶︎'}</span>}
        </>
      )}
    </button>
  );
}
