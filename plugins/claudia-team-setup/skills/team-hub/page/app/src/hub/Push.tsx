import { useEffect, useState, type FormEvent } from 'react';
import { PasswordField, Sheet } from '../components/ui';
import { projectName } from './api';
import { askPush, chats, confirmAddress, freshChats, type Chats, type HubMessage, type PushAddresses, type PushDetail, type PushRelease, type PushRepo } from './chat';
import { Confirm, PinLocked, pinLocked } from './Confirm';
import { door, unlock } from './link';

export interface PushCard { n: string; piece: string }

export function pushState(push: Chats['push'], count: number) {
  const off = push?.on === false;
  if (push?.on) {
    if (push.state === 'waiting') return { label: 'Waiting for DevOps', enabled: false, note: '', still: true };
    if (push.state === 'waking') return { label: 'Waking DevOps…', enabled: false, note: '', busy: true };
    if (push.state === 'asked') return { label: 'Push asked', enabled: false, note: '', busy: true };
    if (!count) return { label: 'Push to Prod', enabled: false, note: '' };
  } else {
    if (!off && push?.state === 'asked') return { label: 'Push asked', enabled: false, note: '' };
    if (off || !push?.listening || !count) return { label: 'Push to Prod', enabled: false, note: push && !push.listening ? "DevOps isn't listening." : '' };
  }
  const lost = push.state === 'expired' || push.state === 'unanswered';
  return { label: lost ? 'Not delivered. Tap to send again.' : `Push to Prod (${count})`, enabled: true, note: '' };
}

const REFUSALS: Record<string, { text: string; push?: boolean; plain?: boolean }> = {
  changed: { text: 'The board changed since this list opened. Check the new list, then push.', push: true },
  asked: { text: 'A push is already waiting. No need to press again.', plain: true },
  off: { text: 'Push is switched off for this project.' },
  queue_full: { text: 'DevOps has too many messages waiting. Try again later.', push: true },
  too_many: { text: 'Too many messages in the last minute. Wait a minute, then push.', push: true },
  closing: { text: 'Claudia is shutting down. Try again in a minute.', push: true },
  unknown_row: { text: "Claudia doesn't know a DevOps session, so the push wasn't asked." },
  network: { text: "Can't reach Claudia, so the push may not have been asked. Tap Push again: it won't be asked twice.", push: true },
  bad_sig: { text: "This window can't push. Open Claudia again with /claudia-team-setup:team-hub." },
};

export function pushError(code: string, none = false) {
  if (code === 'changed' && none) return { text: 'The board changed. Nothing is ready to push now.', push: false, err: true };
  const r = Object.hasOwn(REFUSALS, code) ? REFUSALS[code] : { text: `Couldn't ask for the push (code: ${code}). Nothing was pushed.`, push: true };
  return { text: r.text, push: !!r.push, err: !r.plain };
}

const REPOS: PushRepo[] = ['project', 'team'];
const names = (project = 'This project'): Record<PushRepo, string> => ({ project, team: 'Team setup' });
const RESULT = /^Push [0-9a-f?]{1,32}, cards [^:]*: (.*)\.$/;

function parts(m: HubMessage) {
  const found = m.from === 'them' && m.hub === true ? RESULT.exec(m.text) : null;
  return found ? found[1]!.split('; ').map((p) => p.split(' ') as [PushRepo, string, string]) : null;
}

export function resultOf(lines: HubMessage[], release: PushRelease, seen: Set<string>) {
  for (let i = lines.length - 1; i >= 0; i--) {
    const got = !seen.has(lines[i]!.id) && parts(lines[i]!);
    if (got && got.every(([name, sha]) => release.repos[name] === sha)) return got;
  }
  return null;
}

export function lastResult(lines: HubMessage[], release: PushRelease | null | undefined) {
  for (let i = lines.length - 1; i >= 0; i--) {
    const got = parts(lines[i]!);
    if (!got) continue;
    if (release && !got.every(([name, sha]) => release.repos[name] === sha)) return null;
    return { got, at: lines[i]!.at, repos: Object.fromEntries(got.map(([name, sha]) => [name, sha])) };
  }
  return null;
}

const LAST = (got: [PushRepo, string, string][]) =>
  got.some(([, , s]) => s === 'unknown') ? "can't tell if it went through"
    : got.every(([, , s]) => s === 'pushed') ? 'pushed to main'
    : got.some(([, , s]) => s === 'pushed') ? 'only part of it went' : 'nothing was pushed';

export function directState(push: NonNullable<Chats['push']>, unknown: boolean, project?: string) {
  const off = (note: string) => ({ label: 'Push to Prod', enabled: false, note, busy: false });
  if (push.state === 'pushing') return { label: 'Pushing…', enabled: false, note: `${names(project).project} first, then team setup. You can leave this page.`, busy: true };
  if (push.blocked) return off('Your PIN changed, so Push is off for a day.');
  if (unknown) return off('DevOps is checking.');
  if (!push.release) return off("DevOps hasn't cleared a release yet.");
  const note = push.unlock?.left ? '' : 'Locked. Tap Push, then enter your PIN.';
  return { label: `Push to Prod (${push.release.cards.length})`, enabled: true, note, busy: false };
}

const AGAIN = "That push didn't start. Nothing was pushed, try again.";
const EXPIRED = 'Your unlock timed out ⏰ Pop your PIN in again.';
const DIRECT_REFUSALS: Record<string, string> = {
  changed: 'The release changed while you were looking 👀 Check the new list, then push.',
  asked: 'A push is already on its way 🚀 No need to tap again.',
  off: 'Push from Claudia is off for this project.',
  no_password: 'Set a PIN first, then hop back here.',
  capped: "Five pushes today, that's the max! Try again tomorrow.",
  blocked: 'Your PIN changed, so Push is off for a day.',
  used: 'This release already had its push. DevOps will line up a new one.',
  private: 'This release has a private word in it. DevOps needs to take a look.',
  window: "This window can't confirm it. Do it from your own Claudia window.",
  store: "That didn't save. Nothing was pushed, try again.",
  network: "Can't reach Claudia, so your push may not have started. Check the button before you tap again.",
};
const PIN_REFUSALS = { wrong: "That PIN doesn't match. Try again?", wait: 'Hang on a few seconds, then try again.', none: DIRECT_REFUSALS.no_password!, down: "That didn't go through. Give it another go?" };

const OUTCOME = {
  pushed: 'Pushed to main! 🎉 DevOps checks the live site next.',
  stopped: 'Nothing was pushed, all safe. DevOps knows.',
  unknown: "Can't tell if it went through",
};

function outcome(got: [PushRepo, string, string][], project?: string) {
  const pushed = got.filter(([, , s]) => s === 'pushed');
  if (got.some(([, , s]) => s === 'unknown')) return { head: OUTCOME.unknown, last: 'DevOps is checking, no need to press again.' };
  if (pushed.length === got.length) return { head: OUTCOME.pushed, last: '' };
  if (!pushed.length) return { head: OUTCOME.stopped, last: '' };
  return { head: pushed[0]![0] === 'project' ? `Only ${names(project).project} made it` : 'Only team setup made it', last: 'DevOps knows, and a new push needs a new release.' };
}

function progress(release: PushRelease, got: ReturnType<typeof resultOf>, project?: string) {
  const end = got && outcome(got, project);
  const word = (name: PushRepo) => {
    const state = got?.find(([n]) => n === name)?.[2];
    return !got ? 'Pushing…' : state === 'pushed' ? 'Pushed' : state === 'unknown' ? "Can't tell" : 'Not pushed';
  };
  return (
    <div role="status">
      {!end && <p>{`${names(project).project} first, then team setup. You can close this, we keep going.`}</p>}
      <ul className="pc-board-pushlist">
        {REPOS.filter((n) => release.repos[n]).map((n) => <li key={n}>{`${names(project)[n]} · ${release.repos[n]}: `}<strong>{word(n)}</strong></li>)}
      </ul>
      {end?.last && <p className="note">{end.last}</p>}
    </div>
  );
}

const commitList = (commits: { sha: string; subject: string }[]) => (
  <ul className="pc-board-pushlist">{commits.map((c) => <li key={c.sha}><code>{c.sha}</code> {c.subject}</li>)}</ul>
);

function contents(release: PushRelease, detail: PushDetail | undefined, project?: string) {
  return REPOS.filter((n) => release.repos[n]).map((name) => {
    const d = detail?.repos.find((r) => r.name === name);
    return (
      <section key={name} className="card">
        <h3>{names(project)[name]} <span className="pill">main</span></h3>
        {!d ? <p><code>{release.repos[name]}</code></p> : (
          <>
            <p className="note">{`${d.count} commit${d.count === 1 ? '' : 's'} · cards ${d.cards.map((n) => `#${n}`).join(', ')}`}</p>
            {d.word === 'too_many' && <p className="msg err">Too much to show here. DevOps needs to line up a smaller release.</p>}
            {d.risky.length > 0 && (
              <div className="card">
                <strong>Needs a look</strong>
                <p className="note">These change how the site is built or how this PC behaves.</p>
                <ul className="pc-board-pushlist">{d.risky.map((p) => <li key={p}>{p}</li>)}</ul>
              </div>
            )}
            {commitList(d.commits.slice(0, 3))}
            {d.commits.length > 3 && <details className="pc-board-move"><summary>{`Show all ${d.commits.length} commits`}</summary>{commitList(d.commits.slice(3))}</details>}
            <p className="note">{`Changed files (${d.paths.length + d.more})`}</p>
            <ul className="pc-board-pushlist">{d.paths.map((p) => <li key={p}>{p}</li>)}</ul>
            {d.more > 0 && <p className="note">{`And ${d.more} more.`}</p>}
            {name === 'team' && detail?.public?.check === 'ok' && <p className="msg ok">{`public repo: ${detail.public.commits} commit${detail.public.commits === 1 ? '' : 's'}, checked for private words`}</p>}
          </>
        )}
      </section>
    );
  });
}

interface Address { repos: PushAddresses; view?: string; until?: number }
const isMoved = (r: { now: string | null; was: string | null }) => !!r.was && !!r.now && r.was !== r.now;

function addressBody(a: Address, error: string | undefined, busy: boolean, confirm: () => void, notNow: () => void, project?: string) {
  const changed = REPOS.some((n) => a.repos[n] && isMoved(a.repos[n]!));
  const bad = REPOS.filter((n) => a.repos[n] && !a.repos[n]!.now);
  const ok = !!a.view && !bad.length;
  return (
    <>
      <p>{changed ? "It's not the one you confirmed. Didn't change it yourself? Don't confirm, and check with DevOps." : 'Claudia read these addresses straight from this computer. Look right?'}</p>
      {REPOS.map((n) => {
        const r = a.repos[n];
        return r && (
          <section key={n} className="card">
            <h3>{names(project)[n]} {r.now === r.was && r.now && <span className="pill">Confirmed</span>}</h3>
            {r.now && (isMoved(r)
              ? <><p>Was: <code>{r.was}</code></p><p>Now: <code>{r.now}</code></p></>
              : <p>Push goes to <code>{r.now}</code></p>)}
          </section>
        );
      })}
      {bad.map((n) => <p key={n} className="msg err" role="alert">{`Claudia can't read a clean address for ${names(project)[n]}, so nothing was pushed. Ask DevOps to check it.`}</p>)}
      {error && <p className="msg err" role="alert">{error}</p>}
      {ok && !changed && <button type="button" className="btn block" disabled={busy} aria-busy={busy} onClick={confirm}>Yes, confirm</button>}
      <button type="button" className={changed ? 'btn block' : 'btn ghost block'} onClick={notNow}>Not now</button>
      {ok && changed && <button type="button" className="btn ghost block" disabled={busy} aria-busy={busy} onClick={confirm}>Confirm new address</button>}
    </>
  );
}

interface Open {
  release: PushRelease; rev: string;
  sent?: Set<string>;
  line?: { text: string; err: boolean }; stale?: boolean;
  address?: Address; addressError?: string;
}

export function Push({ cards, rev, wide }: { cards: PushCard[]; rev: string; wide: boolean }) {
  const [push, setPush] = useState<Chats['push']>();
  const [asking, setAsking] = useState<{ cards: PushCard[]; rev: string }>();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [refused, setRefused] = useState<string>();
  const [lines, setLines] = useState<HubMessage[]>([]);
  const [open, setOpen] = useState<Open>();
  const [pin, setPin] = useState<{ value: string; error: string | null }>();
  const [locked, setLocked] = useState(false);
  const [project, setProject] = useState<string>();
  const read = () => (void projectName().then(setProject, () => undefined), chats()).then((c) => (setPush(c.push), setLines(c.convs?.devops ?? []), c.push?.confirm || setConfirming(false), c), () => (setPush(undefined), undefined));
  useEffect(() => {
    const load = () => void (document.visibilityState === 'visible' && read());
    load();
    const timer = setInterval(load, 5000);
    const unlocked = () => (freshChats(), void read());
    addEventListener('pc-hub-unlocked', unlocked);
    return () => (clearInterval(timer), removeEventListener('pc-hub-unlocked', unlocked));
  }, []);

  const direct = !!push?.direct;
  const last = direct && push!.state !== 'pushing' ? lastResult(lines, push!.release) : null;
  const unknown = !!last && !!push!.release && last.got.some(([, , s]) => s === 'unknown');
  const now = direct ? directState(push!, unknown, project) : pushState(push, cards.length);
  const left = push?.unlock?.left;
  const ending = direct && push!.release && left !== undefined && (
    <p className="visually-hidden" role="status">{left > 60 ? '' : left > 0 ? 'Unlock ends in 1 minute.' : 'Locked. Tap Push, then enter your PIN.'}</p>
  );
  const variant = wide ? 'side' : 'bottom';
  const patch = (p: Partial<Open>) => setOpen((o) => o && { ...o, ...p });
  const shut = () => (setOpen(undefined), setPin(undefined));
  const start = () => (push?.confirm ? setConfirming(true) : direct ? setOpen({ release: push!.release!, rev }) : setAsking({ cards, rev }));
  const stopped = async () => door() === 'phone' && (await pinLocked()) && (shut(), setLocked(true), true);
  const live = push?.release;
  const changed = !!open && !open.sent && (open.stale || (!!push && live?.digest !== open.release.digest));
  const detail = open && live?.digest === open.release.digest ? live : undefined;
  const got = open?.sent ? resultOf(lines, open.release, open.sent) : null;

  const refuse = async (e: unknown) => {
    const { code = 'network', data } = e as { code?: string; data?: Partial<Address> };
    if (code === 'confirm') return (shut(), setConfirming(true));
    if (code === 'pin') setPin({ value: '', error: Date.now() < (open?.address?.until ?? 0) ? null : EXPIRED });
    else if ((code === 'remote' || code === 'address' || code === 'changed') && data?.repos) {
      const before = open?.address?.repos;
      const repos = Object.fromEntries(REPOS.flatMap((n) => {
        const r = data.repos![n];
        return r ? [[n, { now: r.now, was: r.was ?? (before?.[n]?.now && before[n]!.now !== r.now ? before[n]!.now : null) }]] : [];
      }));
      patch({ address: { repos, view: data.view, until: left ? Date.now() + left * 1000 : open?.address?.until }, addressError: undefined, line: undefined });
    } else if (open?.address) patch({ addressError: (code !== 'network' && DIRECT_REFUSALS[code]) || DIRECT_REFUSALS.store });
    else patch({ line: { text: DIRECT_REFUSALS[code] ?? AGAIN, err: code !== 'asked' }, stale: code === 'changed' });
    await read();
  };

  const go = async () => {
    if (busy || !open) return;
    if (!push?.unlock?.left) {
      if (door() === 'phone' && (await stopped())) return;
      return setPin({ value: '', error: null });
    }
    const view = detail?.view;
    if (!view || !detail.view_detail) return;
    setBusy(true);
    patch({ line: undefined });
    try {
      const seen = new Set(lines.map((m) => m.id));
      await askPush(open.release.cards, open.rev, { digest: open.release.digest, view });
      patch({ sent: seen });
      await read();
    } catch (e) {
      await refuse(e);
    }
    setBusy(false);
  };

  const submitPin = async (e: FormEvent) => {
    e.preventDefault();
    if (busy || !pin) return;
    setBusy(true);
    const said = await unlock(pin.value);
    if (said === 'down' && (await stopped())) {
    } else if (said !== 'ok') {
      setPin({ value: '', error: PIN_REFUSALS[said] });
      document.getElementById('hub-push-pin')?.focus();
    }
    else {
      freshChats();
      const c = await read();
      if (c?.push?.unlock?.left) (setPin(undefined), open?.address || patch({ line: { text: 'Unlocked. Take a look, then tap Push.', err: false } }));
      else setPin({ value: '', error: 'Not quite unlocked yet. Enter your PIN once more, or open a fresh Claudia link.' });
    }
    setBusy(false);
  };

  const confirm = async () => {
    const view = open?.address?.view;
    if (busy || !view) return;
    setBusy(true);
    try {
      await confirmAddress(view);
      patch({ address: undefined, line: { text: "Address confirmed. Tap Push when you're ready.", err: false } });
      await read();
    } catch (e) {
      await refuse(e);
    }
    setBusy(false);
  };
  const notNow = () => patch({ address: undefined, line: undefined });
  const close = () => (setAsking(undefined), setRefused(undefined));
  const moved = refused === 'changed';
  const line = refused ? pushError(refused, rev !== asking?.rev && !cards.length) : undefined;
  const send = async () => {
    if (busy || !asking) return;
    setBusy(true);
    setRefused(undefined);
    try {
      await askPush(asking.cards.map((c) => c.n), asking.rev);
      await read();
      close();
    } catch (e) {
      if ((e as { code?: string }).code === 'confirm') (close(), setConfirming(true));
      else {
        setRefused((e as { code?: string }).code ?? 'server');
        await read();
      }
    }
    setBusy(false);
  };
  return (
    <>
      <button type="button" className="btn pc-board-push" disabled={!now.enabled} aria-busy={now.busy}
        onClick={() => (door() === 'phone' ? void stopped().then((no) => no || start()) : start())}>
        {(now.busy || 'still' in now) && <span className={'still' in now ? 'pc-working-dot still' : 'pc-working-dot'} aria-hidden />}{now.label}
      </button>
      {now.note && <p className="note">{now.note}</p>}
      {!open && ending}
      {last && (
        <>
          <p className="note">{`Last push, ${new Date(last.at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })}: ${LAST(last.got)}.`}</p>
          <button type="button" className="btn ghost small" onClick={() => setOpen({ release: { digest: '', cards: [], repos: last.repos }, rev, sent: new Set() })}>Details</button>
        </>
      )}
      <PinLocked open={locked} onClose={() => setLocked(false)} wide={wide} title="Push to production?" what="Push" />
      <Confirm open={confirming} onClose={() => setConfirming(false)} wide={wide} what="push" />
      <Sheet open={!!asking} onClose={close} title="Push to production?" variant={wide ? 'side' : 'bottom'} focusSelf>
        <ul className="pc-board-pushlist">
          {asking?.cards.map((c) => <li key={c.n}>{`#${c.n} ${c.piece}`}</li>)}
        </ul>
        <p className="note">DevOps checks them and pushes. Nothing goes live from here.</p>
        {line && <p className={line.err ? 'msg err' : 'msg'} role="alert">{line.text}</p>}
        {(!line || line.push) &&
          (moved ? (
            <button type="button" className="btn block" disabled={rev === asking?.rev} onClick={() => (setAsking({ cards, rev }), setRefused(undefined))}>Show new list</button>
          ) : (
            <button type="button" className="btn block" disabled={busy} aria-busy={busy} onClick={() => void send()}>Push</button>
          ))}
        <button type="button" className="btn ghost block" onClick={close}>{line && !line.push ? 'Close' : 'Cancel'}</button>
      </Sheet>
      <Sheet open={!!open && !open.address} onClose={shut} title={!open?.sent ? 'Ready to push this release?' : got ? outcome(got, project).head : 'Pushing…'} variant={variant} focusSelf>
        {open?.sent ? (
          <>
            {progress(open.release, got, project)}
            <button type="button" className="btn ghost block" onClick={shut}>Close</button>
          </>
        ) : open && (
          <>
            <p className="note">DevOps checked it. Here's exactly what's going out. After the push it lands on main and the site updates by itself.</p>
            {ending}
            {contents(open.release, detail?.view_detail, project)}
            {!detail?.view_detail && <p className="note">Unlock to see every change.</p>}
            {changed ? (
              <p className="msg err" role="alert">{DIRECT_REFUSALS.changed}</p>
            ) : open.line && <p className={open.line.err ? 'msg err' : 'msg ok'} role="alert">{open.line.text}</p>}
            {changed ? (
              <button type="button" className="btn block" disabled={!live} onClick={() => setOpen({ release: live!, rev })}>Show new list</button>
            ) : (
              <button type="button" className="btn block" disabled={busy || detail?.view_detail?.repos.some((r) => !!r.word)} aria-busy={busy} onClick={() => void go()}>Push</button>
            )}
            <button type="button" className="btn ghost block" onClick={shut}>Cancel</button>
          </>
        )}
      </Sheet>
      <Sheet open={!!open?.address} onClose={notNow} variant={variant} focusSelf
        title={open?.address && REPOS.some((n) => open.address!.repos[n] && isMoved(open.address!.repos[n]!)) ? 'Hold up, that address changed 👀' : "Quick check: where's it going? 📍"}>
        {open?.address && addressBody(open.address, open.addressError, busy, () => void confirm(), notNow, project)}
      </Sheet>
      <Sheet open={!!pin} onClose={() => setPin(undefined)} title="Quick PIN to confirm 🔐" variant={variant} focusSelf>
        {pin && (
          <>
            <form onSubmit={(e) => void submitPin(e)}>
              <PasswordField id="hub-push-pin" label="Your PIN" pin={4} value={pin.value} onChange={(value) => setPin((p) => p && { ...p, value })} isNew={false} error={pin.error} />
              <button type="submit" className="btn block" disabled={busy} aria-busy={busy}>Unlock</button>
            </form>
            <button type="button" className="btn ghost block" onClick={() => setPin(undefined)}>Cancel</button>
          </>
        )}
      </Sheet>
    </>
  );
}
