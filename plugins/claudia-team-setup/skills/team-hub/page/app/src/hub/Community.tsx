import { useLocation } from 'react-router';
import { useCallback, useEffect, useRef, useState, type DragEvent, type FormEvent } from 'react';
import { ExpandIcon, GearIcon } from '../components/icons';
import { Dashboard, countBy, daysAgo, type Tile } from './Dashboard';
import { Loading } from '../components/Loading';
import { Chip, RetryButton, Sheet, toast } from '../components/ui';
import { ApiError } from './api';
import { FlagTag, Working, useWide } from './Board';
import { showCard } from './CardPanel';
import { Confirm, HELD, UnlockForm } from './Confirm';
import { EVERY, SEARCH_MS, STAGES, byNewest, byedName, draftFor, flagOfGroup, matches, platformName, searchState, stageName, title, unanswered, wantsBox, type Ask, type Every, type Group, type GroupDoc, type Stage } from './groups';
import { postHref } from './leads';
import { downWords, hubPost, hubSigned, isRestarted } from './link';
import { closePreview } from './Preview';
import { Scroller } from './Scroller';
import { PostLink } from './Sales';

const OUT_OF_DATE = "Can't reach Claudia. The groups are out of date.";
const SHUT: readonly Stage[] = ['joined', 'invalid'];
const TURNED_KEY = 'hub-community-turned';
function readTurned(): ReadonlySet<Stage> {
  try {
    const got: unknown = JSON.parse(localStorage.getItem(TURNED_KEY) ?? '[]');
    return new Set(Array.isArray(got) ? STAGES.map(([s]) => s).filter((s) => s !== 'attention' && got.includes(s)) : []);
  } catch {
    return new Set();
  }
}

type Op =
  | { op: 'move'; id: string; to: Stage }
  | { op: 'note'; id: string; text: string }
  | { op: 'delete'; id: string }
  | { op: 'submit'; id: string; ask: string; answers: string[] }
  | { op: 'search'; platform: string; keywords: string; every: Every | '' }
  | { op: 'every'; id: string; every: Every }
  | { op: 'unsave'; id: string }
  | { op: 'add'; group: { platform: string; name: string; url: string; members: string } };

function useGroups(hold: { current: boolean }) {
  const [doc, setDoc] = useState<GroupDoc>();
  const [down, setDown] = useState('');
  const [locked, setLocked] = useState(false);
  const changes = useRef(0);
  const load = useCallback(async () => {
    if (hold.current) return;
    const before = changes.current;
    try {
      const got = await hubSigned<GroupDoc>('/api/groups');
      if (before !== changes.current) return;
      setDoc(got);
      setDown('');
      setLocked(false);
    } catch (e) {
      if (hold.current || before !== changes.current) return;
      if (e instanceof ApiError && e.status === 403) (setDoc(undefined), setLocked(true));
      else setDown(downWords(OUT_OF_DATE));
    }
  }, [hold]);
  useEffect(() => {
    const seen = () => void (document.visibilityState === 'visible' && load());
    const unlocked = () => void load();
    void load();
    const timer = setInterval(seen, 5000);
    document.addEventListener('visibilitychange', seen);
    addEventListener('pc-hub-unlocked', unlocked);
    return () => (clearInterval(timer), document.removeEventListener('visibilitychange', seen), removeEventListener('pc-hub-unlocked', unlocked));
  }, [load]);
  const change = async (op: Op): Promise<{ ok: boolean; error?: string }> => {
    changes.current++;
    let status = 0;
    let body: unknown;
    try {
      ({ status, body } = await hubPost('/api/groups', op));
    } catch (e) {
      if (e instanceof ApiError && e.status === 403) status = 403;
    }
    changes.current++;
    if (status === 200) return (setDoc(body as GroupDoc), { ok: true });
    const error = (body as { error?: unknown } | undefined)?.error;
    const held = status === 403 && error === 'confirm';
    if (held) return (op.op === 'note' && toast(HELD), { ok: false, error: 'confirm' });
    if (status === 409 && error === 'duplicate') return { ok: false, error: 'duplicate' };
    toast(status === 403 ? "This window can't change groups. Open Claudia again with /claudia-team-setup:team-hub."
      : status === 404 ? 'That group is gone.'
      : "Couldn't save that. Try again.");
    if (status === 404 || error === 'changed' || error === 'busy') void load();
    return { ok: false, error: String(error ?? status) };
  };
  return { doc, down, locked, load, change };
}

const platformPill = (doc: GroupDoc, g: Group) => <span className="pill">{platformName(doc, g.platform)}</span>;
const byPill = (g: Group) => <span className="pill">{byedName(g)}</span>;
const readable = (iso: string) => {
  const d = /^\d{4}-\d{2}-\d{2}$/.test(iso) ? new Date(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8)) : new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
};
const movable = (g: Group) => g.stage !== 'attention';

function communityTiles(doc: GroupDoc, now: number): Tile[] {
  const rows = doc.rows;
  const n = (s: Stage) => rows.filter((g) => g.stage === s).length;
  const rejected = rows.filter((g) => g.stage === 'attention' && g.ask?.rejected).length;
  const state = searchState(doc.search, now);
  const saved = doc.saved?.length ?? 0;
  return [
    { title: 'Total groups', number: rows.length },
    { title: 'New this week', number: rows.filter((g) => g.added >= daysAgo(7)).length },
    { title: 'Waiting for approval', number: n('waiting') },
    { title: 'Needs Attention', number: n('attention'), note: rejected ? `${rejected} rejected` : undefined },
    { title: 'Joined', number: n('joined') },
    { title: 'No Valid', number: n('invalid') },
    { title: 'Groups per stage', bars: rows.length ? STAGES.map(([s, name]) => [name, n(s)]) : [], empty: 'No groups yet.' },
    { title: 'By platform', rows: countBy(rows, (g) => platformName(doc, g.platform)).map(([label, value]) => ({ label, value })), empty: 'No groups yet.' },
    { title: 'Found by', rows: countBy(rows, (g) => (g.by === 'you' ? 'You' : 'Community Manager')).map(([label, value]) => ({ label, value })), empty: 'No groups yet.' },
    { title: 'Search', note: `${saved} saved · ${state === 'running' ? 'Searching' : state === 'late' ? 'The last search did not finish' : state === 'cannot' ? "Can't search that platform" : 'No search running'}` },
  ];
}

export function Community() {
  const hold = useRef(false);
  const { doc, down, locked, load, change } = useGroups(hold);
  const wide = useWide();
  const dashboard = useLocation().hash === '#community-dashboard';
  const [openId, setOpenId] = useState<string>();
  const [picked, setPicked] = useState<Stage>();
  const [turned, setTurned] = useState(readTurned);
  const isShut = (s: Stage) => s !== 'attention' && SHUT.includes(s) !== turned.has(s);
  const [shown, setShown] = useState<Partial<Record<Stage, number>>>({});
  const [q, setQ] = useState('');
  const [adding, setAdding] = useState(false);
  const [searching, setSearching] = useState(false);
  const [now, setNow] = useState(Date.now);
  const asked = doc?.search?.state === 'running' ? Date.parse(doc.search.at) : NaN;
  useEffect(() => {
    if (Number.isNaN(asked)) return;
    const t = setTimeout(() => setNow(Date.now()), Math.max(0, asked + SEARCH_MS - Date.now()) + 50);
    return () => clearTimeout(t);
  }, [asked]);
  const [drafts, setDrafts] = useState<Record<string, string[]>>({});
  const typed = useRef<Record<string, { q: string; a: string }[]>>({});
  const [confirming, setConfirming] = useState(false);
  const wanted = (g: Group & { ask: Ask }) => drafts[g.ask.id] ?? draftFor(g.ask, typed.current[g.id]);
  const type = (g: Group & { ask: Ask }, answers: string[]) => {
    typed.current[g.id] = g.ask.questions.map((x, i) => ({ q: x.q, a: answers[i] ?? '' }));
    setDrafts((d) => ({ ...d, [g.ask.id]: answers }));
  };
  const submit = async (g: Group & { ask: Ask }, answers: string[]) => {
    const got = await change({ op: 'submit', id: g.id, ask: g.ask.id, answers });
    if (got.ok) {
      delete typed.current[g.id];
      setDrafts((d) => Object.fromEntries(Object.entries(d).filter(([id]) => id !== g.ask.id)));
    } else if (got.error === 'confirm') (hold.current = true, setConfirming(true));
  };
  const unhold = () => (hold.current = false, setConfirming(false));
  const dragged = useRef<Group>(undefined);
  const refocus = useRef<string>(undefined);
  useEffect(() => {
    if (!refocus.current) return;
    document.querySelector<HTMLElement>(refocus.current)?.focus();
    refocus.current = undefined;
  });
  const fold = (s: Stage) => setTurned((was) => {
    const now = new Set(was);
    if (!now.delete(s)) now.add(s);
    try {
      localStorage.setItem(TURNED_KEY, JSON.stringify([...now]));
    } catch {
    }
    refocus.current = SHUT.includes(s) !== now.has(s) ? `.pc-board-rail[data-stage="${s}"]` : `[data-fold="${s}"]`;
    return now;
  });
  const show = (id: string) => (showCard(undefined), closePreview(), setOpenId(id));
  const close = () => {
    const id = openId;
    setOpenId(undefined);
    setTimeout(() => (document.querySelector<HTMLElement>(`[data-group="${CSS.escape(id ?? '')}"]`) ?? document.getElementById('community-q'))?.focus());
  };

  if (locked) {
    return (
      <>
        <div className="pc-board-bar"><a className="icon-btn" href="#community-dashboard" aria-label="Community dashboard"><GearIcon /></a></div>
        <div className="pc-pin-lock">
          <UnlockForm bare onClose={() => undefined} unlocked="Unlocked." intro="Enter your PIN to open the groups" />
        </div>
      </>
    );
  }
  const banner = down && (
    <div className="pc-banner row spread wrap-row" role="alert">
      <span>{down}</span>
      {!isRestarted() && <RetryButton onClick={() => void load()} />}
    </div>
  );
  if (!doc) return banner || <Loading />;

  const rows = doc.rows;
  if (dashboard) {
    return (
      <>
        {banner}
        <Dashboard label="Community dashboard" back="#community" tiles={communityTiles(doc, now)} />
      </>
    );
  }
  const find = q.trim().toLowerCase();
  const inStage = (s: Stage) => rows.filter((g) => g.stage === s);
  const at = picked ?? STAGES.find(([s]) => inStage(s).length)?.[0] ?? 'for-review';
  const open = rows.find((g) => g.id === openId);
  const state = searchState(doc.search, now);
  const running = state === 'running';
  const searchNote = state === 'late' ? 'The search did not finish. Try again.' : state === 'cannot' ? "Can't search that platform. Add its groups by hand." : '';
  const drop = (to: Stage) =>
    to === 'attention'
      ? {}
      : {
          onDragOver: (e: DragEvent) => void (dragged.current && e.preventDefault()),
          onDrop: (e: DragEvent) => {
            e.preventDefault();
            const group = dragged.current;
            dragged.current = undefined;
            if (group && group.stage !== to) void change({ op: 'move', id: group.id, to });
          },
        };
  return (
    <>
      {banner}
      {rows.length === 0 && <p className="note">No groups yet.</p>}
      <div className="pc-board-bar">
        <div className="pc-search">
          <label htmlFor="community-q" className="visually-hidden">Search groups</label>
          <input id="community-q" type="search" autoCapitalize="none" autoCorrect="off" spellCheck={false} placeholder="Search groups" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        {!isRestarted() && <button type="button" className="btn small" aria-haspopup="dialog" onClick={() => setAdding(true)}>Add group</button>}
        {!isRestarted() && doc.search !== undefined && (
          <button type="button" className={`btn ghost small${running ? ' pc-searching' : ''}`} aria-haspopup="dialog" disabled={running} aria-busy={running} onClick={() => setSearching(true)}>{running ? 'Searching...' : 'Search groups'}</button>
        )}
        <a className="icon-btn" href="#community-dashboard" aria-label="Community dashboard"><GearIcon /></a>
      </div>
      <p className="visually-hidden" role="status">{running ? 'Searching' : ''}</p>
      {searchNote && <p className="note">{searchNote}</p>}
      {doc.saved && doc.saved.length > 0 && <SavedSearches doc={doc} change={change} />}
      <div className="pc-board-picker">
        {STAGES.map(([s, name]) => <Chip key={s} pressed={at === s} onToggle={() => setPicked(s)}>{`${name} ${inStage(s).filter((g) => matches(g, find, doc.platforms)).length}`}</Chip>)}
      </div>
      <div className="pc-board" role="region" aria-label="Community board" tabIndex={0}>
        {STAGES.map(([s, name]) => {
          const list = inStage(s).filter((g) => matches(g, find, doc.platforms)).sort(byNewest);
          const count = find ? `${list.length} / ${inStage(s).length}` : `${list.length}`;
          if (wide && isShut(s)) {
            return <button key={s} type="button" className="pc-board-rail" data-stage={s} aria-expanded={false} onClick={() => fold(s)} {...drop(s)}><span>{`${name} · ${count}`}</span></button>;
          }
          const upTo = shown[s] ?? 10;
          return (
            <section key={s} className="card pc-board-col" data-picked={at === s || undefined} {...drop(s)}>
              {wide && s !== 'attention' ? (
                <h2 className="pc-fold">
                  <button type="button" data-fold={s} aria-expanded onClick={() => fold(s)}>
                    <span>{name} <span className="note">{count}</span></span>
                    <span className="pc-fold-chevron" aria-hidden="true"><ExpandIcon size={16} stroke={3} /></span>
                  </button>
                </h2>
              ) : (
                <h2><span>{name} <span className="note">{count}</span></span></h2>
              )}
              <Scroller>
                {list.length === 0 ? <p className="note">Nothing here</p> : (
                  <ul>
                    {list.slice(0, upTo).map((g) => (
                      <li
                        key={g.id}
                        className="card pc-board-card"
                        data-flag={flagOfGroup(g)?.kind}
                        data-working={g.working ? '' : undefined}
                        draggable={!isRestarted() && movable(g)}
                        onDragStart={(e) => (e.dataTransfer.setData('text/plain', title(g)), (dragged.current = g))}
                        onDragEnd={() => (dragged.current = undefined)}
                      >
                        <button type="button" className="pc-board-open" data-group={g.id} aria-haspopup="dialog" onClick={() => show(g.id)}>
                          <FlagTag flag={flagOfGroup(g)} />
                          {g.working && <Working />}
                          <span className="pc-board-piece">{title(g)}</span>
                          <span>{platformPill(doc, g)}</span>
                          {g.members && <span className="note pc-board-one">{g.members}</span>}
                          <span>{byPill(g)}</span>
                        </button>
                        { }
                        <PostLink source={g.url}>{postHref(g.url) ? 'Open group' : undefined}</PostLink>
                      </li>
                    ))}
                  </ul>
                )}
                {list.length > upTo && <button type="button" className="btn ghost small" onClick={() => setShown((n) => ({ ...n, [s]: upTo + 10 }))}>Show 10 more</button>}
              </Scroller>
            </section>
          );
        })}
      </div>
      {open && <GroupPanel key={open.id} doc={doc} group={open} wide={wide} close={close} change={change} answers={open.ask ? wanted({ ...open, ask: open.ask }) : undefined} type={type} submit={submit} />}
      <Confirm open={confirming} onClose={unhold} wide={wide} what="submit" />
      {searching && <SearchGroups doc={doc} wide={wide} close={() => setSearching(false)} change={change} />}
      {adding && <AddGroup doc={doc} wide={wide} close={() => setAdding(false)} change={change} landed={() => setPicked('for-review')} />}
    </>
  );
}

function AddGroup({ doc, wide, close, change, landed }: { doc: GroupDoc; wide: boolean; close: () => void; change: ReturnType<typeof useGroups>['change']; landed: () => void }) {
  const [platform, setPlatform] = useState(doc.platforms[0]?.[0] ?? '');
  const [name, setName] = useState('');
  const [url, setUrl] = useState('');
  const [members, setMembers] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const send = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError('');
    const got = await change({ op: 'add', group: { platform, name: name.trim(), url: url.trim(), members: members.trim() } });
    setBusy(false);
    if (got.ok) return (landed(), close());
    if (got.error === 'duplicate') setError('That group is already on the board.');
    else if (got.error === 'confirm') toast(HELD);
  };
  return (
    <Sheet open onClose={close} title="Add group" variant={wide ? 'side' : 'bottom'} focusSelf>
      <form className="stack" onSubmit={(e) => void send(e)}>
        <div className="field">
          <label htmlFor="grp-platform">Platform</label>
          <select id="grp-platform" value={platform} onChange={(e) => setPlatform(e.target.value)}>
            {doc.platforms.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="grp-name">Group Name</label>
          <input id="grp-name" maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="grp-url">URL</label>
          <input id="grp-url" type="url" required pattern="https?://.+" maxLength={2000} inputMode="url" autoCapitalize="none" autoCorrect="off" spellCheck={false} value={url} onChange={(e) => (setUrl(e.target.value), setError(''))} />
        </div>
        <div className="field">
          <label htmlFor="grp-members">Members</label>
          <input id="grp-members" maxLength={100} value={members} onChange={(e) => setMembers(e.target.value)} />
        </div>
        {error && <p className="msg err" role="alert">{error}</p>}
        <button type="submit" className="btn block" disabled={busy} aria-busy={busy}>Add group</button>
      </form>
    </Sheet>
  );
}

type WithAsk = Group & { ask: Ask };
function GroupPanel({ doc, group, wide, close, change, answers, type, submit }: { doc: GroupDoc; group: Group; wide: boolean; close: () => void; change: ReturnType<typeof useGroups>['change']; answers?: string[]; type: (g: WithAsk, a: string[]) => void; submit: (g: WithAsk, a: string[]) => Promise<void> }) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
  const box = useRef<HTMLElement>(null);
  const latest = useRef(close);
  latest.current = close;
  useEffect(() => {
    if (!wide) return;
    box.current?.focus();
    const esc = (e: KeyboardEvent) => void (e.key === 'Escape' && !e.defaultPrevented && !document.querySelector('[role="dialog"]') && latest.current());
    addEventListener('keydown', esc);
    document.body.classList.add('pc-card-open');
    return () => (removeEventListener('keydown', esc), document.body.classList.remove('pc-card-open'));
  }, [wide]);
  const run = async (op: Op) => {
    if (busy) return false;
    setBusy(true);
    const got = await change(op);
    setBusy(false);
    return got.ok;
  };
  const addNote = async (e: FormEvent) => {
    e.preventDefault();
    if (text.trim() && (await run({ op: 'note', id: group.id, text: text.trim() }))) setText('');
  };
  const fields: [string, string | undefined][] = [['Platform', platformName(doc, group.platform)], ['Members', group.members], ['Stage', stageName(group.stage)], ['Added by', group.by === 'you' ? 'You' : 'Community Manager'], ['Date added', readable(group.added)]];
  const body = (
    <div className="pc-board-panel">
      <FlagTag flag={flagOfGroup(group)} />
      {group.ask && answers && <AnswerForm group={{ ...group, ask: group.ask }} answers={answers} type={type} submit={submit} />}
      <dl className="pc-lead-fields">
        <dt>Group Name</dt><dd>{group.name || '—'}</dd>
        <dt>URL</dt><dd><PostLink source={group.url} /></dd>
        {fields.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value || '—'}</dd></div>)}
      </dl>
      {!isRestarted() && movable(group) && (
        <details className="pc-board-move">
          <summary>Move to: {stageName(group.stage)}</summary>
          <div className="pc-menu">
            {STAGES.filter(([s]) => s !== group.stage && s !== 'attention').map(([s, name]) => (
              <button
                key={s}
                type="button"
                disabled={busy}
                onClick={(e) => {
                  const menu = e.currentTarget.closest('details')!;
                  menu.open = false;
                  menu.querySelector('summary')!.focus();
                  void run({ op: 'move', id: group.id, to: s });
                }}
              >
                {name}
              </button>
            ))}
          </div>
        </details>
      )}
      <h3>Notes</h3>
      {group.notes.length > 0 && (
        <ul className="pc-comments">
          {group.notes.map((n, i) => (
            <li key={i} className="pc-comment">
              <p className="note">{n.who} · {new Date(n.at).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}</p>
              <p className="pc-comment-text">{n.text}</p>
            </li>
          ))}
        </ul>
      )}
      {!isRestarted() && (
        <>
          <form className="stack" onSubmit={(e) => void addNote(e)}>
            <label htmlFor="pc-group-note" className="visually-hidden">Write a note</label>
            <textarea id="pc-group-note" rows={3} maxLength={4000} placeholder="Write a note" value={text} onChange={(e) => setText(e.target.value)} />
            <button type="submit" className="btn small" disabled={busy || !text.trim()}>Add note</button>
          </form>
          {asking ? (
            <div className="stack">
              <p>Delete this group and its notes for good?</p>
              <button type="button" className="btn ghost block pc-danger" disabled={busy} onClick={() => void run({ op: 'delete', id: group.id }).then((ok) => ok && close())}>Delete group</button>
              <button type="button" className="btn ghost block" autoFocus onClick={() => setAsking(false)}>Cancel</button>
            </div>
          ) : (
            <button type="button" className="btn ghost small pc-danger" onClick={() => setAsking(true)}>Delete group</button>
          )}
        </>
      )}
    </div>
  );
  if (!wide) return <Sheet open onClose={close} title={title(group)} variant="bottom" focusSelf>{body}</Sheet>;
  return (
    <aside ref={box} className="pc-card-side" tabIndex={-1} aria-labelledby="pc-group-title">
      <div className="row spread">
        <h2 id="pc-group-title">{title(group)}</h2>
        <button type="button" className="icon-btn" aria-label="Close" onClick={close}><span aria-hidden="true">✕</span></button>
      </div>
      {body}
    </aside>
  );
}

function AnswerForm({ group, answers, type, submit }: { group: WithAsk; answers: string[]; type: (g: WithAsk, a: string[]) => void; submit: (g: WithAsk, a: string[]) => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const { ask } = group;
  const send = async (e: FormEvent) => {
    e.preventDefault();
    if (busy || unanswered(ask, answers)) return;
    setBusy(true);
    await submit(group, answers);
    setBusy(false);
  };
  return (
    <form className="stack" onSubmit={(e) => void send(e)}>
      <h3>Why it needs you</h3>
      <p className="pc-comment-text">{ask.why}</p>
      {ask.questions.map((x, i) => {
        const id = `pc-ask-${i}`;
        const set = (v: string) => type(group, answers.map((a, j) => (j === i ? v : a)));
        return (
          <div className="field" key={i}>
            <label htmlFor={id}>{x.optional ? `${x.q} (optional)` : x.q}</label>
            {wantsBox(x.q, ask.answers[i] ?? '')
              ? <textarea id={id} rows={4} maxLength={1000} required={!x.optional} value={answers[i] ?? ''} onChange={(e) => set(e.target.value)} />
              : <input id={id} maxLength={1000} required={!x.optional} value={answers[i] ?? ''} onChange={(e) => set(e.target.value)} />}
          </div>
        );
      })}
      <button type="submit" className="btn block" disabled={busy || unanswered(ask, answers)} aria-busy={busy}>Submit answers</button>
    </form>
  );
}

function SearchGroups({ doc, wide, close, change }: { doc: GroupDoc; wide: boolean; close: () => void; change: ReturnType<typeof useGroups>['change'] }) {
  const [platform, setPlatform] = useState(doc.platforms[0]?.[0] ?? '');
  const [keywords, setKeywords] = useState('');
  const [repeat, setRepeat] = useState(false);
  const [every, setEvery] = useState<Every>('daily');
  const [busy, setBusy] = useState(false);
  const send = async (e: FormEvent) => {
    e.preventDefault();
    if (busy || !keywords.trim()) return;
    setBusy(true);
    const got = await change({ op: 'search', platform, keywords: keywords.trim(), every: repeat ? every : '' });
    setBusy(false);
    if (got.ok) close();
    else if (got.error === 'confirm') toast(HELD);
  };
  return (
    <Sheet open onClose={close} title="Search groups" variant={wide ? 'side' : 'bottom'} focusSelf>
      <form className="stack" onSubmit={(e) => void send(e)}>
        <div className="field">
          <label htmlFor="grp-s-platform">Platform</label>
          <select id="grp-s-platform" value={platform} onChange={(e) => setPlatform(e.target.value)}>
            {doc.platforms.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="grp-s-keywords">Keywords</label>
          <input id="grp-s-keywords" required maxLength={300} value={keywords} onChange={(e) => setKeywords(e.target.value)} />
        </div>
        <button type="button" role="switch" aria-checked={repeat} className="btn ghost small pc-switch-row" onClick={() => setRepeat((r) => !r)}><span>Repeat this search</span><span className="pc-switch" aria-hidden="true" /></button>
        {repeat && (
          <div className="field">
            <label htmlFor="grp-s-every">How often</label>
            <select id="grp-s-every" value={every} onChange={(e) => setEvery(e.target.value as Every)}>
              {EVERY.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select>
          </div>
        )}
        <button type="submit" className="btn block" disabled={busy || !keywords.trim()} aria-busy={busy}>Search groups</button>
      </form>
    </Sheet>
  );
}

function SavedSearches({ doc, change }: { doc: GroupDoc; change: ReturnType<typeof useGroups>['change'] }) {
  const saved = doc.saved ?? [];
  return (
    <details className="pc-saved">
      <summary>{`${saved.length} saved ${saved.length === 1 ? 'search' : 'searches'}`}</summary>
      <ul>
        {saved.map((s) => (
          <li key={s.id} className="row spread wrap-row">
            <span>{platformName(doc, s.platform)}: {s.keywords}</span>
            <span className="row">
              <label className="visually-hidden" htmlFor={`every-${s.id}`}>How often</label>
              <select id={`every-${s.id}`} className="pill" value={s.every} onChange={(e) => void change({ op: 'every', id: s.id, every: e.target.value as Every })}>
                {EVERY.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
              </select>
              <button type="button" className="btn ghost small" onClick={() => void change({ op: 'unsave', id: s.id })}>Remove</button>
            </span>
          </li>
        ))}
      </ul>
    </details>
  );
}
