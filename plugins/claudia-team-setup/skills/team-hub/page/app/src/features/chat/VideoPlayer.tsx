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
  const playing = useRef(false);
  const retried = useRef(0);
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

  const play = () => {
    const v = video.current;
    if (!v) return;
    v.muted = false;
    setStarted(true);
    v.focus();
    void v.play().catch(() => undefined);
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
    <div className="pc-video" ref={box}>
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
          onError={failed}
          onPlay={(e) => {
            if (current && current !== e.currentTarget) current.pause();
            current = e.currentTarget;
            playing.current = true;
          }}
          onPause={() => (playing.current = false)}
        />
      )}
      {broken ? (
        <button type="button" className="pc-video-over msg err" onClick={() => ((retried.current = Date.now()), setBroken(false), reload())}>
          {copy.errors.generic}
        </button>
      ) : (
        !started && (
          <button type="button" className="pc-video-over" aria-label={label} onClick={play}>
            <span aria-hidden="true">{'▶︎'}</span>
          </button>
        )
      )}
    </div>
  );
});
