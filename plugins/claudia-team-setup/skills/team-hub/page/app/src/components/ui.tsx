import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { Pic } from './Loading';
import { signSize } from './signSize';
import { createPortal } from 'react-dom';
import { AVATAR_EMOJIS, AVATAR_NAMES, PASSWORD_MIN, type UserStatus } from '@app/shared';
import { copy } from '../copy';
import { EyeIcon, EyeOffIcon } from './icons';
import { AppHeader } from '../features/entry/Shell';
import { onKeyboard } from '../lib/keyboard';
import { still } from '../lib/still';
import { useTitle } from '../lib/useTitle';
import { apiUrl } from '../lib/native.ts';
import './ui.css';

let pressed: { el: Element | null; at: number } = { el: null, at: 0 };
document.addEventListener('click', (e) => (pressed = { el: (e.target as Element).closest?.('a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])') ?? null, at: e.timeStamp }), true);

function findOpener() {
  const active = document.activeElement;
  const recent = pressed.el?.isConnected && performance.now() - pressed.at < 1000 ? pressed.el : null;
  return !active || active === document.body || active.matches('[role="dialog"]') ? recent ?? active : active;
}

function layerSheets() {
  const all = [...document.querySelectorAll('.pc-sheet-backdrop:not([data-closing]), .pc-page')];
  const top = all[all.length - 1];
  all.forEach((b) => {
    const below = !b.contains(top!);
    b.toggleAttribute('inert', below);
    if (below) b.setAttribute('aria-hidden', 'true');
    else b.removeAttribute('aria-hidden');
  });
}

export function PolicyText({ text }: { text: string }) {
  const [before, after] = text.split('Privacy Policy');
  return <>{before}<a className="pc-policy-link" href={apiUrl('/privacy.html')} target="_blank" rel="noopener">Privacy Policy</a>{after}</>;
}

export function ShoutLine({ text }: { text?: string | null }) {
  return text ? <p className="pc-shout"><bdi>{text}</bdi></p> : null;
}

export function ShoutCloud({ text }: { text?: string | null }) {
  return text ? (
    <div className="pc-cloud">
      <ShoutLine text={text} />
      <span className="pc-spark" aria-hidden="true">✨</span>
    </div>
  ) : null;
}

export const CHAT_EMOJIS = ['😀', '😂', '🥹', '😍', '😎', '🤔', '😭', '😮', '😴', '🙄', '😅', '🥰', '👍', '👎', '👏', '🙏', '💪', '🙌', '❤️', '💔', '🔥', '✨', '🎉', '💯', '🐼', '🎋', '🌈', '☀️', '🌙', '⭐', '🍕', '☕', '🎵', '🎮', '📚', '✅'];

export function Sheet(props: {
  open: boolean;
  onClose: () => void;
  title: string;
  labelledBy?: string;
  noHead?: boolean;
  variant?: 'bottom' | 'side' | 'full' | 'left';
  focusSelf?: boolean;
  closeDisabled?: boolean;
  headExtra?: ReactNode;
  noClose?: boolean;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const close = useRef(props.onClose);
  close.current = props.onClose;
  const titleId = useId();
  const opener = useRef<Element | null>(null);
  const [closing, setClosing] = useState(false);
  const [wasOpen, setWasOpen] = useState(props.open);
  if (wasOpen !== props.open) {
    setWasOpen(props.open);
    setClosing(wasOpen && props.variant !== 'left' && !still());
  }
  useEffect(() => {
    if (!closing) return;
    const h = setTimeout(() => setClosing(false), 160);
    return () => clearTimeout(h);
  }, [closing]);
  useEffect(() => {
    if (!props.open) return;
    opener.current = findOpener();
    const el = ref.current;
    layerSheets();
    if (!el?.parentElement?.hasAttribute('inert')) {
      const first = props.variant === 'left' || props.focusSelf ? null : (props.noClose ? el?.querySelector('.pc-sheet-body') : el)?.querySelector<HTMLElement>('input, textarea, select, button:not([data-close]), [href], [tabindex]:not([tabindex="-1"])');
      (first ?? el)?.focus();
    }
    const onKey = (e: KeyboardEvent) => {
      if (el?.parentElement?.hasAttribute('inert') || document.querySelector('dialog:modal')) return;
      if (e.key === 'Escape') (e.preventDefault(), close.current());
      if (e.key !== 'Tab' || !el) return;
      const items = [...el.querySelectorAll<HTMLElement>('a[href], button:not([disabled]), input, textarea, select, [tabindex]')].filter(
        (x) => x.tabIndex >= 0 && !(x instanceof HTMLInputElement && x.type === 'radio' && !x.checked && el.querySelector(`input[name="${x.name}"]:checked`)),
      );
      if (!items.length) {
        e.preventDefault();
        el.focus();
        return;
      }
      const i = items.indexOf(document.activeElement as HTMLElement);
      if (e.shiftKey ? i <= 0 : i === -1 || i === items.length - 1) {
        e.preventDefault();
        items[e.shiftKey ? items.length - 1 : 0]?.focus();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      layerSheets();
      if (props.variant === 'left' && document.activeElement?.closest('.pc-app-header')) return;
      (opener.current as HTMLElement | null)?.focus?.();
    };
  }, [props.open]);
  if (!props.open && !closing) return null;
  const sheet = (
    <div className="pc-sheet-backdrop" data-closing={props.open ? undefined : ''} inert={props.open ? undefined : true} onMouseDown={(e) => e.target === e.currentTarget && e.preventDefault()} onClick={props.onClose}>
      <div
        ref={ref}
        className={`pc-sheet pc-sheet-${props.variant ?? 'bottom'}`}
        role="dialog"
        aria-modal="true"
        aria-label={props.noHead ? props.title : undefined}
        aria-labelledby={props.noHead ? undefined : props.labelledBy ?? titleId}
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
      >
        {props.variant === 'left' && [14, 9, 5, 2].map((n) => <i key={n} className={`pc-gb pc-gb-${n}`} aria-hidden="true" />)}
        {!props.noHead && (
          <div className="pc-sheet-head">
            {props.labelledBy ? <span /> : <h2 id={titleId}>{props.title}</h2>}
            {props.headExtra}
            {!props.noClose && (
              <button type="button" className="icon-btn" data-close onClick={props.onClose} aria-label="Close" disabled={props.closeDisabled} style={props.closeDisabled ? { opacity: 0.6, cursor: 'not-allowed' } : undefined}>
                <span aria-hidden="true">✕</span>
              </button>
            )}
          </div>
        )}
        <div className="pc-sheet-body">{props.children}</div>
      </div>
    </div>
  );
  return props.variant === 'left' ? sheet : createPortal(sheet, document.body);
}

export function FullPage({ title, step, onLeave, onSignIn, signedIn, mark, className = 'wrap stack', children }: {
  title: string;
  step?: string;
  onLeave?: () => void;
  onSignIn?: () => void;
  signedIn?: { name: string; logo: ReactNode };
  mark?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  useTitle(title);
  const heading = useRef<HTMLHeadingElement>(null);
  const page = useRef<HTMLDivElement>(null);
  const opener = useRef<Element | null>(null);
  useEffect(() => {
    const el = page.current!;
    let top = 0;
    return onKeyboard((seen) => {
      const to = seen ? Math.max(0, seen.offsetTop) : 0;
      el.style.top = seen ? `${to}px` : '';
      el.style.bottom = seen ? 'auto' : '';
      el.style.height = seen ? `${seen.height}px` : '';
      if (to !== top) el.scrollTop += to - top;
      top = to;
    });
  }, []);
  useLayoutEffect(() => void (opener.current = findOpener()), []);
  useEffect(() => {
    layerSheets();
    return () => {
      layerSheets();
      (opener.current as HTMLElement | null)?.focus?.();
    };
  }, []);
  useEffect(() => heading.current?.focus(), [step]);
  return createPortal(
    <div ref={page} className="pc-page">
      <AppHeader page="full" leave={onLeave} onSignIn={onSignIn} signedIn={signedIn} />
      <main className={className}>
        {mark}
        <h1 ref={heading} tabIndex={-1}>{title}</h1>
        {children}
      </main>
    </div>,
    document.body,
  );
}

export interface PhotoTile {
  url: string;
  label: string;
  pressed: boolean;
  onPick: () => void;
}

export function AvatarPicker(props: {
  open: boolean;
  current: string;
  onPick: (e: string) => void;
  onClose: () => void;
  photo?: PhotoTile | null;
  onUpload?: (file: File) => void;
  uploadError?: string | null;
  uploadLabel?: string;
  samePhoto?: boolean;
  busy?: boolean;
  title?: string;
  first?: { emoji: string; name: string };
}) {
  const { open, current, onPick, onClose, photo, onUpload, first } = props;
  const tiles = [...(first ? [first] : []), ...AVATAR_EMOJIS.map((e) => ({ emoji: e, name: AVATAR_NAMES[e] }))];
  const fileRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (open) document.querySelector<HTMLElement>('.pc-emoji[aria-pressed="true"]')?.focus();
  }, [open]);
  const onKey = (e: React.KeyboardEvent, i: number) => {
    const move = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: 6, ArrowUp: -6 }[e.key];
    if (!move) return;
    e.preventDefault();
    document.getElementById(`emoji-${(i + move + tiles.length) % tiles.length}`)?.focus();
  };
  return (
    <Sheet open={open} title={props.title ?? copy.avatar.choose} onClose={onClose}>
      <div className="pc-emoji-grid">
        {photo && (
          <button id="emoji-photo" type="button" className="pc-emoji pc-emoji-photo" aria-pressed={photo.pressed} aria-label={photo.label} onClick={photo.onPick}>
            <Pic size={28} className="pc-avatar-img" src={photo.url} alt="" />
          </button>
        )}
        {tiles.map(({ emoji: e, name }, i) => (
          <button key={e} id={`emoji-${i}`} type="button" className="pc-emoji" aria-pressed={e === current} aria-label={name} onClick={() => onPick(e)} onKeyDown={(ev) => onKey(ev, i)}>
            {e}
          </button>
        ))}
      </div>
      {onUpload && (
        <>
          <input
            ref={fileRef}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            hidden
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = '';
              if (f) onUpload(f);
            }}
          />
          <button type="button" className="btn ghost block" disabled={props.busy} onClick={() => fileRef.current?.click()}>
            {props.uploadLabel ?? copy.avatar.upload}
          </button>
          {props.uploadError && <p className="msg err" role="alert">{props.uploadError}</p>}
          {props.samePhoto && <p className="note" role="status">{copy.avatar.samePhoto}</p>}
        </>
      )}
    </Sheet>
  );
}

const ringClass = (s?: UserStatus | null) => (s ? ` pc-st pc-st-${s}` : '');
const withStatus = (s: UserStatus | null | undefined, picture: ReactNode) => (
  <>
    {picture}
    {s && <span className="visually-hidden">{s}</span>}
  </>
);

export function AvatarButton({ emoji, imageUrl, large, edit, label, status, onClick }: { emoji: string; imageUrl?: string | null; large?: boolean; edit?: boolean; label?: string; status?: UserStatus | null; onClick: () => void }) {
  const [failed, setFailed] = useState<string | null>(null);
  const photo = imageUrl && failed !== imageUrl ? imageUrl : null;
  const name = photo ? undefined : AVATAR_NAMES[emoji];
  const first = useRef(photo ?? emoji);
  const picked = (photo ?? emoji) !== first.current;
  return withStatus(status,
    <button type="button" className={`${edit ? 'pc-avatar-btn edit' : large ? 'pc-avatar-btn large' : 'pc-avatar-btn'}${ringClass(status)}`} aria-label={label ?? (name ? copy.avatar.changeNamed.replace('[name]', name) : copy.avatar.change)} aria-haspopup="dialog" onClick={onClick}>
      {photo ? <Pic key={photo} size={signSize(edit ? 96 : large ? 64 : 48)} className={picked ? 'pc-avatar-img pc-picked' : 'pc-avatar-img'} src={photo} alt="" onError={() => setFailed(photo)} /> : <span key={emoji} className={picked ? 'pc-picked' : undefined} aria-hidden="true">{emoji}</span>}
    </button>,
  );
}

const EMOJI_FILL = 0.72;

export function Avatar({ emoji, imageUrl, size = 32, label, status, card, person }: { emoji: string | null; imageUrl?: string | null; size?: 24 | 32 | 40 | 48 | 64 | 88 | 128; label?: string; status?: UserStatus | null; card?: string; person?: { id: number | null; chat?: number } }) {
  const who = card ? { 'data-card': card, 'data-user': person?.id ?? undefined, 'data-chat': person?.chat } : undefined;
  const [failed, setFailed] = useState<string | null>(null);
  const e = emoji ?? '👤';
  if (imageUrl && failed !== imageUrl) {
    return withStatus(status,
      <Pic
        key={imageUrl}
        boxed
        size={signSize(size)}
        className={`pc-avatar${ringClass(status)}`}
        src={imageUrl}
        width={size}
        height={size}
        alt={label ?? ''}
        aria-hidden={label ? undefined : true}
        onError={() => setFailed(imageUrl)}
        {...who}
        data-emoji={card ? e : undefined}
        data-url={card ? imageUrl : undefined}
      />,
    );
  }
  return withStatus(status,
    <span
      className={`pc-avatar${ringClass(status)}`}
      style={{ width: size, height: size, fontSize: size * EMOJI_FILL }}
      role={label ? 'img' : undefined}
      aria-label={label ? (AVATAR_NAMES[e] ?? label) : undefined}
      aria-hidden={label ? undefined : true}
      {...who}
      data-emoji={card ? e : undefined}
      data-pic={__HUB__ && /[\p{Extended_Pictographic}\p{Regional_Indicator}]/u.test(e) ? '' : undefined}
    >
      {e}
    </span>,
  );
}

export function RoomMark({ emoji, url, size, card, about, topic, room, pending }: { emoji?: string; url?: string | null; size: 32 | 40 | 44 | 52; card?: string; about?: string; topic?: string; room?: number; pending?: number }) {
  const [failed, setFailed] = useState<string | null>(null);
  const hover = card ? { 'data-card': card, 'data-room': '', 'data-emoji': emoji, 'data-about': about?.trim() || undefined, 'data-topic': topic || undefined, 'data-id': room, 'data-pending': pending } : undefined;
  if (url && failed !== url) {
    return <Pic boxed size={signSize(size)} className="pc-avatar" src={url} width={size} height={size} alt="" aria-hidden onError={() => setFailed(url)} {...hover} data-url={card ? url : undefined} />;
  }
  return <span className="pc-avatar" aria-hidden="true" style={{ width: size, height: size, fontSize: size * EMOJI_FILL }} {...hover}>{emoji}</span>;
}

export function Chip(props: { pressed: boolean; onToggle: () => void; children: ReactNode; disabled?: boolean }) {
  return (
    <button
      type="button"
      className="pc-chip"
      aria-pressed={props.pressed}
      aria-disabled={props.disabled || undefined}
      onClick={props.onToggle}
    >
      {props.children}
    </button>
  );
}

export function FormField(props: { id: string; label: ReactNode; hint?: string; error?: string | null; inline?: boolean; action?: ReactNode; children: ReactNode }) {
  return (
    <div className={props.inline ? 'field pc-inline' : 'field'}>
      {props.action}
      <label htmlFor={props.id}>{props.label}</label>
      {props.children}
      {props.hint && (
        <p className="hint" id={`${props.id}-hint`}>
          {props.hint}
        </p>
      )}
      <p className="msg err" id={`${props.id}-err`} role="status" aria-live="polite">
        {props.error ?? ''}
      </p>
    </div>
  );
}

export function RetryButton({ onClick }: { onClick: () => void }) {
  const ref = useRef<HTMLButtonElement>(null);
  const had = useRef(new Set<Element>());
  useLayoutEffect(() => {
    const button = ref.current!;
    const area = button.closest('.pc-rail, main');
    return () => {
      if (document.activeElement !== button || !area) return;
      setTimeout(() => {
        const card = [...area.querySelectorAll('.pc-group-card')].find((c) => !had.current.has(c));
        const at = (s: string) => area.querySelector<HTMLElement>(s);
        const name = card?.querySelector<HTMLElement>('h3 a, h3 button') ?? card?.querySelector<HTMLElement>('h3');
        (name ?? at('a.pc-mine-row') ?? at('.pc-fold button') ?? at('input[type=search]') ?? at('h1, h2'))?.focus();
      });
    };
  }, []);
  return (
    <button ref={ref} type="button" className="btn ghost small" onClick={() => {
      had.current = new Set(ref.current?.closest('.pc-rail, main')?.querySelectorAll('.pc-group-card'));
      onClick();
    }}>{copy.list.rail.retry}</button>
  );
}

let toastListener: ((t: { text: string; action?: { label: string; run: (byKey?: boolean) => void }; middle?: boolean; ms?: number }) => void) | null = null;
export function PasswordField({ id, label, value, onChange, isNew, error, hint, pin }: { id: string; label: string; value: string; onChange: (v: string) => void; isNew: boolean; error: string | null; hint?: string; pin?: number }) {
  const [show, setShow] = useState(false);
  return (
    <FormField id={id} label={label} hint={hint} error={error}>
      <div className="pc-password">
        <input id={id} type={show ? 'text' : 'password'} autoComplete={isNew ? 'new-password' : 'current-password'} value={value} onChange={(e) => onChange(e.target.value)} minLength={isNew ? pin ?? PASSWORD_MIN : undefined} maxLength={pin} inputMode={pin ? 'numeric' : undefined} required aria-describedby={`${id}-hint ${id}-err`} />
        <button type="button" className="pc-eye" aria-pressed={show} aria-label={pin ? 'Show PIN' : copy.signIn.showPassword} onClick={() => setShow((s) => !s)}>
          {show ? <EyeOffIcon size={20} /> : <EyeIcon size={20} />}
        </button>
      </div>
    </FormField>
  );
}

let quietUntil = 0;
export function refusalToast(text: string) {
  toast(text);
  quietUntil = Date.now() + 500;
}

export function toast(text: string, action?: { label: string; run: (byKey?: boolean) => void }, middle?: boolean, ms?: number) {
  if (!action && Date.now() < quietUntil) return;
  toastListener?.({ text, action, middle, ms });
}

export function ToastHost() {
  const [t, setT] = useState<{ id: number; text: string; action?: { label: string; run: (byKey?: boolean) => void }; middle?: boolean; ms?: number } | null>(null);
  const [leaving, setLeaving] = useState(false);
  const count = useRef(0);
  const [host, setHost] = useState<Element | null>(null);
  const leave = () => (still() ? setT(null) : setLeaving(true));
  useEffect(() => {
    toastListener = (next) => (setHost(document.querySelector('dialog:modal')), setLeaving(false), setT({ ...next, id: ++count.current }));
    return () => {
      toastListener = null;
    };
  }, []);
  useEffect(() => {
    if (!t) return;
    const h = setTimeout(leaving ? () => setT(null) : leave, leaving ? 160 : t.ms ?? 4000);
    return () => clearTimeout(h);
  }, [t, leaving]);
  const region = (
    <div className={t?.middle ? 'pc-toast-region pc-toast-middle' : 'pc-toast-region'} role="status" aria-live="polite">
      {t && (
        <div key={t.id} className={['pc-toast', leaving && 'pc-leaving', t.action && 'pc-undo'].filter(Boolean).join(' ')}>
          <span>{t.text}</span>
          {t.action && (
            <button
              type="button"
              className="text-btn"
              onMouseDown={(e) => e.preventDefault()}
              onClick={(e) => {
                if (leaving) return;
                leave();
                t.action?.run(e.detail === 0);
              }}
            >
              {t.action.label}
            </button>
          )}
          <button type="button" className="icon-btn" aria-label="Dismiss" onClick={leave}>
            <span aria-hidden="true">✕</span>
          </button>
        </div>
      )}
    </div>
  );
  return host?.isConnected ? createPortal(region, host) : region;
}

export async function toAvatarJpeg(file: File): Promise<Blob & { full?: Blob }> {
  const bmp = await createImageBitmap(file);
  try {
    const side = Math.min(bmp.width, bmp.height);
    const crop = async (size: number, quality: number) => {
      const canvas = document.createElement('canvas');
      canvas.width = canvas.height = size;
      const ctx = canvas.getContext('2d');
      if (!ctx) throw new Error('no canvas');
      ctx.drawImage(bmp, (bmp.width - side) / 2, (bmp.height - side) / 2, side, side, 0, 0, size, size);
      const blob = await new Promise<Blob | null>((ok) => canvas.toBlob(ok, 'image/jpeg', quality));
      if (!blob) throw new Error('no blob');
      return blob;
    };
    const thumb: Blob & { full?: Blob } = await crop(256, 0.85);
    thumb.full = await crop(Math.min(side, 2048), 0.85).catch(() => undefined);
    return thumb;
  } finally {
    bmp.close();
  }
}

export function avatarForm(blob: Blob): FormData {
  const fd = new FormData();
  fd.append('file', blob, 'avatar.jpg');
  const full = (blob as { full?: Blob }).full;
  if (full) fd.append('full', full, 'full.jpg');
  return fd;
}
