import { useEffect, useId, useRef, useState, useSyncExternalStore, type ReactNode } from 'react';
import { copy } from '../copy';
import { Sheet, toast } from '../components/ui';
import { GearIcon, MenuIcon } from '../components/icons';
import { roomId, staleTeam } from './api';
import { CopyCommand } from './CopyCommand';
import { hubPost, isRestarted } from './link';
import { canHold, Confirm, endHold, HELD, useConfirmed } from './Confirm';
import { notices } from './notices';
import { session } from './session';
import { clearUnsent } from './uploads';
import { wipeChat } from '../features/chat/unsentStore';
import { answering, cancelAnswer, clearAll, onAnswering, retry, signInAgain, type Chats, type HubMessage } from './chat';

interface State {
  name: string; status: string; link?: string; readable: boolean; row?: string; canStart?: boolean; attach?: string;
  last?: Pick<HubMessage, 'id' | 'from' | 'state' | 'unconfirmed'>; history?: Chats['history']; restoreFailed?: true; signInOut?: true;
  wake?: { state?: string; restored?: true; skipped?: true; limit?: true; standin?: true; lost?: true };
  tellsHeld?: boolean;
  unconfirmed?: boolean;
}
const states = new Map<number, State>();
export const stateOf = (chatId: number) => states.get(chatId);
const failed = new Set<number>();
const held = new Set<number>();
const sheet = new Set<number>();
const listeners = new Set<() => void>();
const changed = () => listeners.forEach((f) => f());
const subscribe = (f: () => void) => (listeners.add(f), () => void listeners.delete(f));

export const publish = (chatId: number, state: State) => {
  const r = retries.get(chatId);
  if (r?.phase === 'sent' || (r?.phase === 'refused' && !(queued(state.last) && state.last?.id === r.id && state.wake?.state === r.state))) retries.delete(chatId);
  states.set(chatId, state);
  changed();
};
export const sendHeld = (chatId: number, yes: boolean) => ((yes ? (held.add(chatId), sheet.add(chatId)) : (held.delete(chatId), sheet.delete(chatId))), changed());
export const sendFailed = (chatId: number, yes: boolean) => ((yes ? failed.add(chatId) : failed.delete(chatId)), changed());

const queued = (last: State['last']) => last?.from === 'me' && last.state === 'queued';

export function words({ name, status, readable, last, tellsHeld }: State, notSent: boolean, onHold = false) {
  if (isRestarted()) return '';
  if (status === 'waiting') return `${name} needs you in Claude.`;
  if (!readable) return 'Open Claudia again with /claudia-team-setup:team-hub to see messages.';
  if (onHold) return HELD;
  if (notSent) return "Couldn't send. Your text is still here. Try again.";
  if (!last) return '';
  if (last.from !== 'me' || last.state === 'expired') return '';
  if (last.state === 'queued' && status === 'off') return `${name} is not running. Your message waits.`;
  if (last.state === 'queued' && status === 'busy') return `Sent. ${name} is busy and will read it next.`;
  if (last.state !== 'queued' || status !== 'idle') return 'Sent.';
  return last.unconfirmed || !tellsHeld ? `Not read yet. If ${name} doesn't answer, send it again.` : `Not read yet. Your message still waits for ${name}.`;
}

export interface Press { phase: 'starting' | 'silent' | 'busy' | 'limit' | 'running' | 'untrusted' | 'failed'; id?: string; last?: HubMessage['id']; up?: true }
const presses = new Map<number, Press>();
export const pressOf = (chatId: number) => presses.get(chatId);
const SILENT_AFTER = 60_000;
const FULL_FOR = 30_000;
export const REFUSED: Record<string, Press['phase']> = { busy: 'busy', too_many: 'limit', running: 'running', untrusted: 'untrusted' };
const FULL = '3 sessions Claudia started are still on, the most allowed.';

export interface Retry { phase: 'out' | 'sent' | 'refused'; id: string; state?: string }
const retries = new Map<number, Retry>();
export const retryOf = (chatId: number) => retries.get(chatId);
export async function tryAgain(chatId: number, id: string) {
  if (retries.get(chatId)?.phase === 'out') return;
  const set = (phase: Retry['phase']) => (retries.set(chatId, { phase, id, state: states.get(chatId)?.wake?.state }), changed());
  set('out');
  try {
    await retry(id);
    set('sent');
  } catch {
    if (states.get(chatId)?.last?.id === id) set('refused');
    else (retries.delete(chatId), changed());
  }
}

let signingIn = false;
export async function signInTry() {
  if (signingIn) return;
  signingIn = true;
  changed();
  await signInAgain().catch(() => undefined);
  signingIn = false;
  changed();
}

interface Offer { text: string; control?: 'start' | 'starting' | 'retry' | 'retrying'; dot?: 'pulse' | 'still'; command?: string }
function wakeLine({ name, row, wake, unconfirmed }: State, r?: Retry): Offer | null {
  const again = unconfirmed || r?.phase === 'sent' ? {} : { control: r?.phase === 'out' ? ('retrying' as const) : ('retry' as const) };
  if (wake?.state === 'waking') return { text: `Waking ${name}… Your message arrives by itself.`, dot: 'pulse' };
  if (wake?.state !== 'waiting' && wake?.state !== 'undelivered') return null;
  if (r?.phase === 'refused') return { text: "Couldn't try again just now. Your message still waits.", ...again };
  const devops = row === 'devops' ? 'DevOps never wakes on its own. Say hi in its Claude chat and your message goes through.' : '';
  if (devops && wake.lost) return { text: `Not read yet. Your message still waits for ${name}.`, ...again };
  if (devops && wake.state === 'undelivered') return { text: devops, dot: 'still', ...again };
  if (wake.state === 'undelivered') return { text: `${name} hasn't woken up. Your message still waits.`, ...again };
  const text = devops ? devops
    : wake.limit ? `${FULL} Your message waits. Say hi in ${name}'s Claude chat to get it moving.`
    : `Nobody can wake ${name} right now. Your message waits, no need to send it again.`;
  return { text, dot: 'still', ...(wake.restored && again) };
}

const isUp = (status: string) => status === 'idle' || status === 'busy' || status === 'waiting';
export function startLine(state: State, press?: Press, r?: Retry): Offer | null {
  const { name, status, readable, canStart, attach, last, tellsHeld } = state;
  if (isRestarted() || !readable) return null;
  if (status === 'waiting' && attach) return { text: `${name} asks for a permission. Claudia can't answer it. In a terminal, run:`, command: `claude attach ${attach}` };
  const starting = { text: `Starting ${name}. This can take a minute.`, control: 'starting' as const };
  const waits = queued(last);
  if (status !== 'off') {
    if (waits && !last?.unconfirmed && isUp(status)) {
      if (status === 'waiting') return null;
      if (state.row === 'devops' && state.wake?.lost) return wakeLine(state, r);
      if (tellsHeld && state.wake?.standin) return { text: `Not read yet. Your message still waits for ${name}.` };
      const pressed = (press?.phase === 'starting' || press?.phase === 'silent') && press.last === last?.id;
      if (tellsHeld) return (pressed || attach) && (!state.wake?.state || state.wake.skipped) ? { text: `${name} is running.` } : null;
      return pressed && !state.wake?.state ? { text: `${name} is running. Send your message again.` } : null;
    }
    if (press?.phase !== 'starting' && press?.phase !== 'silent') return null;
    if (isUp(status)) return last?.id !== press.last ? null : { text: waits ? `${name} is running. Send your message again.` : `${name} is running.` };
    return press.phase === 'starting' ? starting : { text: `${name} was started but hasn't answered. In a terminal, run:`, command: `claude attach ${press.id}` };
  }
  const phase = press?.up ? undefined : press?.phase;
  if (phase === 'starting') return starting;
  const wake = waits && !last?.unconfirmed ? wakeLine(state, r) : null;
  if (wake) return wake;
  if (!canStart) return null;
  switch (phase) {
    case 'busy': return { text: 'Another session is starting. Press Start again in a moment.', control: 'start' };
    case 'limit': return { text: '6 starts in the last hour, the most allowed. Try again later.' };
    case 'running': return { text: `${FULL} Say hi in ${name}'s Claude chat instead.`, control: 'start' };
    case 'untrusted': return { text: "Claude doesn't trust this project folder yet. Run claude in that folder, answer yes, then press Start.", control: 'start' };
    case 'silent':
    case 'failed': return { text: `Couldn't start ${name}. Try again.`, control: 'start' };
  }
  if (waits && last?.unconfirmed) return { text: `This message came from a browser that isn't confirmed, so it can't wake ${name}. Start it, then send again.`, control: 'start' };
  return { text: waits ? `${name} is not running. Your message waits.` : `${name} is not running.`, control: 'start' };
}

export async function start(chatId: number, row: string, last?: HubMessage['id']) {
  if (presses.get(chatId)?.phase === 'starting') return;
  const mine: Press = { phase: 'starting', last };
  const set = (p?: Press) => ((p ? presses.set(chatId, p) : presses.delete(chatId)), changed());
  set(mine);
  try {
    const { status, body } = await hubPost('/api/session/start', { row });
    const got = body as { id?: unknown; error?: unknown } | null;
    staleTeam();
    if (status === 200) {
      if (typeof got?.id !== 'string' || !/^[0-9a-f][0-9a-f-]{5,35}$/.test(got.id)) return;
      const started: Press = { ...mine, id: got.id };
      set(started);
      setTimeout(() => presses.get(chatId) === started && set({ ...started, phase: 'silent' }), SILENT_AFTER);
    } else if (got?.error === 'live') set();
    else {
      const refused: Press = { phase: REFUSED[String(got?.error)] ?? 'failed' };
      set(refused);
      if (refused.phase === 'running') setTimeout(() => presses.get(chatId) === refused && set(), FULL_FOR);
    }
  } catch {
    set({ phase: 'failed' });
  }
}

function useConfirm(chatId: number) {
  const [form, setForm] = useState<HTMLFormElement | null>(null);
  const yes = useRef(false);
  useEffect(() => {
    if (chatId !== roomId('entire')) return;
    const ask = (e: Event, f: HTMLFormElement | null) => {
      if (yes.current || !f) return;
      e.preventDefault();
      e.stopPropagation();
      setForm(f);
    };
    const onSubmit = (e: Event) => (e.target as Element).matches('.pc-composer') && ask(e, e.target as HTMLFormElement);
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as Element;
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && t.id === 'composer') ask(e, t.closest('form'));
    };
    document.addEventListener('submit', onSubmit, true);
    document.addEventListener('keydown', onKey, true);
    return () => (document.removeEventListener('submit', onSubmit, true), document.removeEventListener('keydown', onKey, true));
  }, [chatId]);
  const close = () => (setForm(null), void document.getElementById('composer')?.focus());
  return {
    open: !!form,
    close,
    send: () => {
      yes.current = true;
      form?.requestSubmit();
      yes.current = false;
      setForm(null);
    },
  };
}

let asideDismissed = false;
let restoreDismissed = false;
const savingDismissed = { write_failed: false, blocked: false };
const KEEP_WORDS = {
  write_failed: "Messages aren't being saved right now. They stay here until you close this page.",
  blocked: "Messages aren't kept on this PC. They stay here until you close this page.",
};
function Banner({ words, dismiss, role = 'status', action }: { words: ReactNode; dismiss?: () => void; role?: 'status' | 'alert'; action?: ReactNode }) {
  return (
    <div className="pc-banner row spread wrap-row" role={role}>
      <span>{words}</span>
      {action}
      {dismiss && <button type="button" className="text-btn" onClick={dismiss}>Dismiss</button>}
    </div>
  );
}

export function bannersFor(history: Chats['history'], readable: boolean, gone: { aside: boolean; notSaved: boolean; first: boolean; restore: boolean }, restoreFailed?: boolean) {
  const notSaved = history === 'write_failed' || history === 'blocked';
  return { full: history === 'full', aside: history === 'aside' && !gone.aside, notSaved: notSaved && !gone.notSaved, first: readable && !notSaved && !gone.first, restore: !!restoreFailed && !gone.restore };
}

function useFull(on: boolean) {
  useEffect(() => {
    if (!on) return;
    const box = document.getElementById('composer') as HTMLTextAreaElement | null;
    if (box) box.disabled = true;
    const hold = (e: Event) => ((e.target as Element).matches('.pc-composer') && (e.preventDefault(), e.stopPropagation()));
    document.addEventListener('submit', hold, true);
    return () => {
      document.removeEventListener('submit', hold, true);
      if (box) box.disabled = false;
    };
  }, [on]);
}

export function Strips({ chatId }: { chatId: number }) {
  const read = () => JSON.stringify(states.get(chatId) ?? null);
  const state = useSyncExternalStore(subscribe, read, read);
  const trying = useSyncExternalStore(subscribe, () => signingIn, () => signingIn);
  const now = JSON.parse(state) as State | null;
  useFull(now?.history === 'full');
  const [, again] = useState(0);
  const dismiss = (f: () => void) => () => (f(), again((n) => n + 1));
  const notSaved = now?.history === 'write_failed' || now?.history === 'blocked' ? now.history : null;
  const banners = bannersFor(now?.history, !!now?.readable, { aside: asideDismissed, notSaved: !!notSaved && savingDismissed[notSaved], first: notices.seen('kept-here'), restore: restoreDismissed }, now?.restoreFailed);
  return (
    <>
      { }
      {now?.signInOut && (
        <Banner role="alert"
          words={<>I can&apos;t wake the team right now 🐼 My sign-in on this PC ran out. Open a terminal here, type <strong>claude</strong>, then <strong>/login</strong>. Your message is safe with me and goes out once I&apos;m back in.</>}
          action={!now.unconfirmed && (
            <button type="button" className="btn ghost small" disabled={trying} aria-busy={trying} onClick={(e) => {
              if (!e.detail) document.getElementById('composer')?.focus();
              void signInTry();
            }}>Try again</button>
          )} />
      )}
      {banners.restore && (
        <Banner words="Messages waiting before the restart couldn't be restored. Send them again." dismiss={dismiss(() => (restoreDismissed = true))} />
      )}
      {banners.full && <Banner words="This conversation is full. Clear it to send more." />}
      {banners.aside && (
        <Banner words="Saved conversations couldn't be read, so this starts empty. The old file is kept aside on this PC for 7 days, then deleted." dismiss={dismiss(() => (asideDismissed = true))} />
      )}
      {banners.notSaved && <Banner words={KEEP_WORDS[notSaved!]} dismiss={dismiss(() => (savingDismissed[notSaved!] = true))} />}
      {banners.first && (
        <Banner words="Messages are kept on this PC until you clear them. Clear them from the gear." dismiss={dismiss(() => notices.mark('kept-here'))} />
      )}
    </>
  );
}

export function Line({ chatId }: { chatId: number }) {
  const confirm = useConfirm(chatId);
  const state = useSyncExternalStore(subscribe, () => JSON.stringify(states.get(chatId) ?? null));
  const notSent = useSyncExternalStore(subscribe, () => failed.has(chatId));
  const onHold = useSyncExternalStore(subscribe, () => held.has(chatId));
  const sheetOpen = useSyncExternalStore(subscribe, () => sheet.has(chatId));
  useEffect(() => canHold(chatId), [chatId]);
  useConfirmed(onHold, () => (endHold(false, chatId), sendHeld(chatId, false)));
  const asked = useSyncExternalStore(onAnswering, () => answering(chatId)?.line);
  const now = JSON.parse(state) as State | null;
  const press = useSyncExternalStore(subscribe, () => presses.get(chatId));
  const again = useSyncExternalStore(subscribe, () => retryOf(chatId));
  const offer = now && !notSent && !onHold ? startLine(now, press, again?.id === now.last?.id ? again : undefined) : null;
  const note = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (!now || !isUp(now.status) || !press) return;
    if (now.last?.id !== press.last || (press.phase !== 'starting' && press.phase !== 'silent')) presses.delete(chatId);
    else if (!press.up) presses.set(chatId, { phase: 'starting', last: press.last, up: true });
    else return;
    changed();
  }, [chatId, now?.status, now?.last?.id, press]);
  return (
    <>
      <div className={offer?.control || offer?.command ? 'pc-hub-line pc-start' : 'pc-hub-line'}>
        <p className="note" role="status" tabIndex={-1} ref={note}>
          {offer?.dot && <span className={offer.dot === 'still' ? 'pc-working-dot still' : 'pc-working-dot'} aria-hidden="true" />}
          {offer ? offer.text : now ? words(now, notSent, onHold) : ''}
        </p>
        {(offer?.control === 'retry' || offer?.control === 'retrying') && (
          <button type="button" className="btn ghost small" disabled={offer.control === 'retrying'} aria-busy={offer.control === 'retrying'}
            onClick={() => (note.current?.focus(), void tryAgain(chatId, now!.last!.id))}>Try again</button>
        )}
        {(offer?.control === 'start' || offer?.control === 'starting') && (
          <button type="button" className="btn ghost small" disabled={offer.control === 'starting'} aria-busy={offer.control === 'starting'}
            onClick={() => (note.current?.focus(), void start(chatId, now!.row!, now!.last?.id))}>{offer.control === 'starting' ? 'Starting...' : 'Start'}</button>
        )}
        {offer?.command && <div><CopyCommand command={offer.command} /></div>}
      </div>
      { }
      {asked != null && !isRestarted() && (
        <div className="pc-replying pc-answering">
          <span>Answering: {asked}</span>
          <button type="button" className="text-btn" onClick={(e) => {
            cancelAnswer(chatId);
            if (!e.detail) document.getElementById('composer')?.focus();
          }}>{copy.chat.cancelReply}</button>
        </div>
      )}
      <Confirm open={sheetOpen} onClose={() => (endHold(false, chatId), sheet.delete(chatId), changed())} wide={matchMedia('(min-width: 768px)').matches} what="send to DevOps" />
      <Sheet open={confirm.open} onClose={confirm.close} title="Send to everyone?" variant={matchMedia('(min-width: 768px)').matches ? 'side' : 'bottom'} focusSelf>
        <p>Every session in Entire Team gets this message.</p>
        <button type="button" className="btn block" onClick={confirm.send}>Send</button>
        <button type="button" className="btn ghost block" onClick={confirm.close}>Cancel</button>
      </Sheet>
    </>
  );
}

const inState = (chatId: number) => JSON.parse(useSyncExternalStore(subscribe, () => JSON.stringify(states.get(chatId) ?? null))) as State | null;

export function Empty({ chatId }: { chatId: number }) {
  const now = inState(chatId);
  if (chatId === roomId('entire')) return <>Every session gets what you write here, and may answer.</>;
  if (now?.status === 'room') return <>{`No messages yet. Everyone in ${now.name} gets what you write here, and may answer.`}</>;
  return <>{now ? `No messages yet. ${now.name} acts on what you write; approvals are given in Claude.` : null}</>;
}

function placeUnderGear(gear: HTMLElement, menu: HTMLElement) {
  const r = gear.getBoundingClientRect();
  Object.assign(menu.style, { top: `${r.bottom + 4}px`, right: `${Math.max(8, document.documentElement.clientWidth - r.right)}px` });
}

const clears = new Map<number, 'busy' | 'failed'>();
const profiles = new Set<number>();
export const chatClearOf = (chatId: number) => clears.get(chatId);
export async function sendChatClear(chatId: number, row: string | undefined) {
  if (clears.get(chatId) === 'busy') return;
  clears.set(chatId, 'busy');
  changed();
  try {
    if (!row) throw new Error('no row');
    toast(await clearAll(row));
    wipeChat(session.me!.id, chatId);
    clearUnsent(chatId);
    clears.delete(chatId);
  } catch {
    clears.set(chatId, 'failed');
    if (!profiles.has(chatId)) toast(copy.errors.generic);
  }
  changed();
}

export function Profile({ chatId }: { chatId: number; avatar: string | null; name: string }) {
  const now = inState(chatId);
  const menu = useRef<HTMLDivElement>(null);
  const menuId = useId();
  const [open, setOpen] = useState(false);
  const [clearing, setClearing] = useState(false);
  const run = useSyncExternalStore(subscribe, () => chatClearOf(chatId));
  const busy = run === 'busy';
  const failed = run === 'failed';
  useEffect(() => (profiles.add(chatId), () => void profiles.delete(chatId)), [chatId]);
  const cancel = useRef<HTMLButtonElement>(null);
  useEffect(() => void ((clearing || failed) && cancel.current?.focus()), [clearing, failed]);
  const wide = matchMedia('(min-width: 768px)').matches;
  const clear = () => {
    setClearing(false);
    void sendChatClear(chatId, now?.row);
  };
  const stay = () => {
    setClearing(false);
    if (failed) (clears.delete(chatId), changed());
  };
  return (
    <>
      <button type="button" className="icon-btn" aria-label={copy.chat.more} aria-expanded={open} popoverTarget={menuId} onClick={(e) => placeUnderGear(e.currentTarget, menu.current!)}><GearIcon /></button>
      <div ref={menu} id={menuId} popover="auto" className="pc-room-menu" onToggle={(e) => {
        const o = e.newState === 'open';
        setOpen(o);
        if (o) e.currentTarget.querySelector('button')?.focus();
      }}>
        <div className="pc-menu">
          {now?.link && <button type="button" onClick={() => (menu.current?.hidePopover(), location.assign(now.link!))}><MenuIcon name="link" />Open in Claude</button>}
          <button type="button" className="pc-danger" disabled={busy} onClick={() => (menu.current?.hidePopover(), setClearing(true))}><MenuIcon name="trash" />Clear conversation</button>
        </div>
      </div>
      <Sheet open={clearing || failed} onClose={stay} title="Clear this conversation?" variant={wide ? 'side' : 'bottom'}>
        <p>This removes every message here from this PC, with its pictures and files. Waiting questions stay. You can&apos;t undo this.</p>
        {failed && <p className="msg err" role="status">{copy.errors.generic}</p>}
        <button type="button" className="btn ghost block pc-danger" onClick={clear}>Clear</button>
        <button type="button" className="btn ghost block" ref={cancel} onClick={stay}>Cancel</button>
      </Sheet>
    </>
  );
}
