import { useGiveUp } from '../../components/useGiveUp';
import { Loading } from '../../components/Loading';
import { memo, useEffect, useRef, useState } from 'react';
import { copy } from '../../copy';

let current: HTMLVideoElement | null = null;
export const videoPlaying = () => current != null && current.isConnected && !current.paused;

const RETRY_MS = 10_000;

export const VideoPlayer = memo(function VideoPlayer({ url, label, poster }: { url: string; label: string; poster?: string }) {
  const box = useRef<HTMLDivElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const [near, setNear] = useState(false);
  const [started, setStarted] = useState(false);
  const [broken, setBroken] = useState(false);
  const [busy, setBusy] = useState(true);
  const [sized, setSized] = useState(false);
  const [small, setSmall] = useState(false);
  const playing = useRef(false);
  const retried = useRef(0);
  const late = useGiveUp(started && busy, url);
  const src = `${url}#t=0.1`;

  useEffect(() => {
    const el = box.current!;
    const root = el.closest('.pc-list');
    const close = new IntersectionObserver((e) => e.some((x) => x.isIntersecting) && setNear(true), { root, rootMargin: '100% 0px' });
    const seen = new IntersectionObserver((e) => !e[e.length - 1]!.isIntersecting && video.current?.pause(), { root });
    close.observe(el);
    seen.observe(el);
    return () => {
      close.disconnect();
      seen.disconnect();
    };
  }, []);

  useEffect(() => {
    if (!near || !poster) return;
    const i = new Image();
    const done = () => {
      if (!playing.current) setBusy(false);
    };
    i.onload = () => (setSized(true), done());
    i.onerror = done;
    i.src = poster;
  }, [near, poster]);

  const play = () => {
    const v = video.current;
    if (!v) return;
    v.muted = false;
    setStarted(true);
    setSmall((box.current?.clientWidth ?? 120) < 120);
    if (v.readyState < 3) setBusy(true);
    v.focus();
    void v.play().catch(() => setBusy(false));
  };
  const reload = () => {
    const v = video.current!;
    const at = v.currentTime;
    const resume = playing.current;
    v.addEventListener('loadedmetadata', () => {
      if (at) v.currentTime = at;
      if (resume) void v.play().catch(() => undefined);
    }, { once: true });
    v.src = src;
  };
  const failed = () => {
    if (Date.now() - retried.current < RETRY_MS) return setBroken(true);
    retried.current = Date.now();
    reload();
  };

  return (
    <div className={sized ? 'pc-video' : 'pc-video pc-unsized'} ref={box}>
      {near && (
        <video
          ref={video}
          src={src}
          poster={poster}
          preload={poster ? 'none' : 'metadata'}
          playsInline
          muted={!started}
          controls={started}
          aria-label={label}
          onError={() => (setBusy(false), failed())}
          onLoadedMetadata={() => (setSized(true), !playing.current && setBusy(false))}
          onSuspend={() => !poster && !playing.current && setBusy(false)}
          onWaiting={() => setBusy(true)}
          onPlaying={() => setBusy(false)}
          onPlay={(e) => {
            if (current && current !== e.currentTarget) current.pause();
            current = e.currentTarget;
            playing.current = true;
          }}
          onPause={() => ((playing.current = false), setBusy(false))}
        />
      )}
      {started && busy && !broken && <Loading over size={small ? 36 : 56} />}
      {broken || late ? (
        <button type="button" className="pc-video-over msg err" onClick={() => ((retried.current = Date.now()), setBroken(false), reload())}>
          {copy.errors.generic}
        </button>
      ) : (
        !started && (
          <button type="button" className="pc-video-over" aria-label={label} onClick={play}>
            <span className={busy ? 'pc-wait-ring' : undefined} aria-hidden="true">{'▶︎'}</span>
          </button>
        )
      )}
    </div>
  );
});
