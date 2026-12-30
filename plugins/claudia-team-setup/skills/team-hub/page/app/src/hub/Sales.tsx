import { useLocation } from 'react-router';
import { useCallback, useEffect, useRef, useState, type DragEvent, type FormEvent } from 'react';
import { ExpandIcon, GearIcon } from '../components/icons';
import { Dashboard, countBy, daysAgo, today, type Tile } from './Dashboard';
import { Loading } from '../components/Loading';
import { Chip, RetryButton, Sheet, toast } from '../components/ui';
import { ApiError } from './api';
import { FlagTag, useWide } from './Board';
import { showCard } from './CardPanel';
import { Confirm, HELD, UnlockForm } from './Confirm';
import {
  BAD_LINK, HOLDERS, ORIGINS, STAGES, TYPES, actsOf, byNext, changed, fieldsOf, flagOfLead, holderName, matches, messaging, originName, postHref, problem,
  stageName, typeName, type Fields, type Lead, type Stage,
} from './leads';
import { downWords, hubPost, hubSigned, isRestarted } from './link';
import { closePreview } from './Preview';
import { Scroller } from './Scroller';

const OUT_OF_DATE = "Can't reach Claudia. The leads are out of date.";
const SHUT: readonly Stage[] = ['won', 'nurture', 'lost', 'invalid'];
const TURNED_KEY = 'hub-sales-turned';
function readTurned(): ReadonlySet<Stage> {
  try {
    const got: unknown = JSON.parse(localStorage.getItem(TURNED_KEY) ?? '[]');
    return new Set(Array.isArray(got) ? STAGES.map(([s]) => s).filter((s) => got.includes(s)) : []);
  } catch {
    return new Set();
  }
}

type Op =
  | { op: 'move'; id: string; to: Stage } | { op: 'note' | 'send'; id: string; text: string } | { op: 'delete'; id: string }
  | { op: 'add'; lead: Partial<Fields> } | { op: 'edit'; id: string; lead: Partial<Fields> | { vetted: boolean } };
type Done = { ok: boolean; error?: string; field?: string; id?: string };
type Form = { id?: string; was: Partial<Fields>; now: Fields };

function useLeads() {
  const [rows, setRows] = useState<Lead[]>();
  const [down, setDown] = useState('');
  const [locked, setLocked] = useState(false);
  const changes = useRef(0);
  const hold = useRef(false);
  const [confirming, setConfirming] = useState(false);
  const unhold = useCallback(() => ((hold.current = false), setConfirming(false)), []);
  const load = useCallback(async () => {
    if (hold.current) return;
    const before = changes.current;
    try {
      const got = await hubSigned<{ rows: Lead[] }>('/api/leads');
      if (before !== changes.current) return;
      setRows(got.rows);
      setDown('');
      setLocked(false);
    } catch (e) {
      if (hold.current || before !== changes.current) return;
      if (e instanceof ApiError && e.status === 403) (setRows(undefined), setLocked(true));
      else setDown(downWords(OUT_OF_DATE));
    }
  }, []);
  useEffect(() => {
    const seen = () => void (document.visibilityState === 'visible' && load());
    const unlocked = () => void load();
    void load();
    const timer = setInterval(seen, 5000);
    document.addEventListener('visibilitychange', seen);
    addEventListener('pc-hub-unlocked', unlocked);
    return () => (clearInterval(timer), document.removeEventListener('visibilitychange', seen), removeEventListener('pc-hub-unlocked', unlocked));
  }, [load]);
  const change = async (op: Op, inSheet = false): Promise<Done> => {
    changes.current++;
    let status = 0;
    let body: unknown;
    try {
      ({ status, body } = await hubPost('/api/leads', op));
    } catch (e) {
      if (e instanceof ApiError && e.status === 403) status = 403;
    }
    changes.current++;
    if (status === 200) return (setRows((body as { rows: Lead[] }).rows), { ok: true });
    const got = (body ?? {}) as { error?: string; field?: string; id?: string };
    if (status === 403 && got.error === 'confirm') {
      hold.current = true;
      setConfirming(true);
      if (op.op !== 'move' && op.op !== 'delete') toast(HELD);
      return { ok: false, error: 'confirm' };
    }
    if (status === 404) toast('That lead is gone.');
    else if (!inSheet) toast(status === 403 ? "This window can't change leads. Open Claudia again with /claudia-team-setup:team-hub." : "Couldn't save that. Try again.");
    if (status === 404 || status === 409) void load();
    return { ok: false, error: status === 404 ? 'gone' : got.error, field: got.field, id: got.id };
  };
  return { rows, down, locked, load, change, confirming, unhold };
}

function Pills({ lead }: { lead: Lead }) {
  const all = [typeName(lead.type), lead.vetted && 'Vetted', lead.holder && `With ${holderName(lead.holder)}`, lead.fit && `Fit ${lead.fit}/5`].filter(Boolean) as string[];
  return <span className="row wrap-row">{all.map((p) => <span key={p} className="pill">{p}</span>)}</span>;
}
const nextStep = (l: Lead) => [l.next, l.nextDate].filter(Boolean).join(' · ');

export function PostLink({ source, children }: { source: string; children?: string }) {
  const href = postHref(source);
  if (!href) return <span className="pc-post-link">{source}</span>;
  return <a className="pc-post-link" href={href} target="_blank" rel="noopener noreferrer" draggable={false}>{children ?? source}</a>;
}

function salesTiles(rows: Lead[], open: (id: string) => void): Tile[] {
  const week = daysAgo(7);
  const due = rows.filter((l) => l.nextDate && l.nextDate <= today()).sort(byNext);
  return [
    { title: 'Total leads', number: rows.length },
    { title: 'New this week', number: rows.filter((l) => l.added >= week).length },
    { title: 'Contacted', number: rows.filter((l) => l.stage === 'contacted').length },
    { title: 'Not Valid', number: rows.filter((l) => l.stage === 'invalid').length },
    { title: 'Leads per stage', bars: rows.length ? STAGES.map(([s, name]) => [name, rows.filter((l) => l.stage === s).length]) : [], empty: 'No leads yet.' },
    { title: 'By source', rows: countBy(rows, (l) => originName(l.origin) ?? 'Unknown').map(([label, value]) => ({ label, value })), empty: 'No leads yet.' },
    { title: 'Next steps due', rows: due.map((l) => ({ label: l.name, value: l.nextDate, go: () => open(l.id) })), empty: 'Nothing due.' },
  ];
}

export function Sales() {
  const { rows, down, locked, load, change, confirming, unhold } = useLeads();
  const [form, setForm] = useState<Form>();
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const wide = useWide();
  const dashboard = useLocation().hash === '#sales-dashboard';
  const [openId, setOpenId] = useState<string>();
  const [picked, setPicked] = useState<Stage>();
  const [turned, setTurned] = useState(readTurned);
  const isShut = (s: Stage) => SHUT.includes(s) !== turned.has(s);
  const [shown, setShown] = useState<Partial<Record<Stage, number>>>({});
  const [q, setQ] = useState('');
  const dragged = useRef<Lead>(undefined);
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
    setTimeout(() => (document.querySelector<HTMLElement>(`[data-lead="${CSS.escape(id ?? '')}"]`) ?? document.getElementById('sales-q'))?.focus());
  };

  if (locked) {
    return (
      <>
        <div className="pc-board-bar"><a className="icon-btn" href="#sales-dashboard" aria-label="CRM dashboard"><GearIcon /></a></div>
        <div className="pc-pin-lock">
          <UnlockForm bare onClose={() => undefined} unlocked="Unlocked." intro="Enter your PIN to open the leads" />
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
  if (!rows) return banner || <Loading />;

  if (dashboard) {
    return (
      <>
        {banner}
        <Dashboard label="CRM dashboard" back="#sales" tiles={salesTiles(rows, (id) => (location.hash = '#sales', show(id)))} />
      </>
    );
  }
  const find = q.trim().toLowerCase();
  const inStage = (s: Stage) => rows.filter((l) => l.stage === s);
  const at = picked ?? STAGES.find(([s]) => inStage(s).length)?.[0] ?? 'new';
  const open = rows.find((l) => l.id === openId);
  const drop = (to: Stage) => ({
    onDragOver: (e: DragEvent) => void (dragged.current && e.preventDefault()),
    onDrop: (e: DragEvent) => {
      e.preventDefault();
      const lead = dragged.current;
      dragged.current = undefined;
      if (lead && lead.stage !== to) void change({ op: 'move', id: lead.id, to });
    },
  });
  return (
    <>
      {banner}
      {rows.length === 0 && <p className="note">No leads yet.</p>}
      <div className="pc-board-bar">
        <div className="pc-search">
          <label htmlFor="sales-q" className="visually-hidden">Search leads</label>
          <input id="sales-q" type="search" autoCapitalize="none" autoCorrect="off" spellCheck={false} placeholder="Search leads" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        {!isRestarted() && <button type="button" className="btn" onClick={() => setForm({ was: {}, now: fieldsOf() })}>Add lead</button>}
        <a className="icon-btn" href="#sales-dashboard" aria-label="CRM dashboard"><GearIcon /></a>
      </div>
      <div className="pc-board-picker">
        {STAGES.map(([s, name]) => <Chip key={s} pressed={at === s} onToggle={() => setPicked(s)}>{`${name} ${inStage(s).filter((l) => matches(l, find)).length}`}</Chip>)}
      </div>
      <div className="pc-board" role="region" aria-label="Sales board" tabIndex={0}>
        {STAGES.map(([s, name]) => {
          const list = inStage(s).filter((l) => matches(l, find)).sort(byNext);
          const count = find ? `${list.length} / ${inStage(s).length}` : `${list.length}`;
          if (wide && isShut(s)) {
            return <button key={s} type="button" className="pc-board-rail" data-stage={s} aria-expanded={false} onClick={() => fold(s)} {...drop(s)}><span>{`${name} · ${count}`}</span></button>;
          }
          const upTo = shown[s] ?? 10;
          return (
            <section key={s} className="card pc-board-col" data-picked={at === s || undefined} {...drop(s)}>
              {wide ? (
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
                    {list.slice(0, upTo).map((l) => (
                      <li
                        key={l.id}
                        className="card pc-board-card"
                        data-flag={flagOfLead(l)?.kind}
                        draggable={!isRestarted()}
                        onDragStart={(e) => (e.dataTransfer.setData('text/plain', l.name), (dragged.current = l))}
                        onDragEnd={() => (dragged.current = undefined)}
                      >
                        <button type="button" className="pc-board-open" data-lead={l.id} aria-haspopup="dialog" onClick={() => show(l.id)}>
                          <FlagTag flag={flagOfLead(l)} />
                          <span className="pc-board-piece">{l.name}</span>
                          <Pills lead={l} />
                          {nextStep(l) && <span className="note pc-board-one">Next: {nextStep(l)}</span>}
                        </button>
                        { }
                        {l.source && <PostLink source={l.source}>{postHref(l.source) ? 'Post link' : undefined}</PostLink>}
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
      {open && (
        <LeadPanel
          key={open.id} lead={open} wide={wide} close={close} change={change}
          edit={() => setForm({ id: open.id, was: fieldsOf(open), now: fieldsOf(open) })}
          draft={drafts[open.id]}
          setDraft={(text) => setDrafts((d) => (text === undefined ? Object.fromEntries(Object.entries(d).filter(([id]) => id !== open.id)) : { ...d, [open.id]: text }))}
        />
      )}
      {form && (
        <LeadForm
          form={form} setForm={setForm} wide={wide} change={change}
          added={() => setPicked('new')}
          found={(id) => void load().then(() => id && show(id))}
        />
      )}
      <Confirm open={confirming} onClose={unhold} wide={wide} what="again" />
    </>
  );
}

const LABELS: Record<keyof Fields, string> = {
  name: 'Name', type: 'Type', origin: 'Source', source: 'Post link', country: 'Country', why: 'Why', campaign: 'Campaign', next: 'Next step', nextDate: 'Next step date', fit: 'Fit', holder: 'With',
};
const CHOICES: Partial<Record<keyof Fields, readonly (readonly [string, string])[]>> = {
  type: TYPES, origin: ORIGINS, holder: HOLDERS, fit: [['', 'Not set'], ['1', '1'], ['2', '2'], ['3', '3'], ['4', '4'], ['5', '5']],
};
const MAX: Partial<Record<keyof Fields, number>> = { name: 200, source: 2000, country: 100, why: 1000, campaign: 200, next: 500 };

function LeadForm({ form, setForm, wide, change, added, found }: { form: Form; setForm: (f: Form | undefined) => void; wide: boolean; change: ReturnType<typeof useLeads>['change']; added: () => void; found: (id?: string) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const close = () => setForm(undefined);
  const set = (k: keyof Fields, v: string) => (setError(''), setForm({ ...form, now: { ...form.now, [k]: v } }));
  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    const part = changed(form.was, form.now);
    const wrong = problem(part);
    if (wrong) return setError(wrong);
    if (form.id && !Object.keys(part).length) return close();
    setBusy(true);
    setError('');
    const got = await change(form.id ? { op: 'edit', id: form.id, lead: part } : { op: 'add', lead: part }, true);
    setBusy(false);
    if (got.ok) return (form.id || added(), close());
    if (got.error === 'duplicate') return (close(), toast('That lead is already on the board.'), found(got.id));
    if (got.error === 'gone') return close();
    if (got.error !== 'confirm') setError(got.error === 'bad_value' && got.field === 'source' ? BAD_LINK : "That didn't go through. Try again.");
  };
  const control = (k: keyof Fields) => {
    const props = { id: `lead-${k}`, value: form.now[k], maxLength: MAX[k] };
    const choices = CHOICES[k];
    if (choices) return <select {...props} onChange={(e) => set(k, e.target.value)}>{choices.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select>;
    if (k === 'why') return <textarea {...props} rows={3} onChange={(e) => set(k, e.target.value)} />;
    return (
      <input
        {...props} type={k === 'nextDate' ? 'date' : k === 'source' ? 'url' : 'text'}
        {...(k === 'source' ? { inputMode: 'url' as const, autoCapitalize: 'none', autoCorrect: 'off', spellCheck: false } : {})}
        onChange={(e) => set(k, e.target.value)}
      />
    );
  };
  return (
    <Sheet open onClose={close} title={form.id ? 'Edit lead' : 'Add lead'} variant={wide ? 'side' : 'bottom'} focusSelf>
      <form className="stack" noValidate onSubmit={(e) => void save(e)}>
        {(Object.keys(LABELS) as (keyof Fields)[]).filter((k) => form.id || k !== 'holder').map((k) => (
          <div className="field" key={k}>
            <label htmlFor={`lead-${k}`}>{LABELS[k]}</label>
            {control(k)}
          </div>
        ))}
        {error && <p className="msg err" role="alert">{error}</p>}
        <button type="submit" className="btn block" disabled={busy} aria-busy={busy}>{form.id ? 'Save' : 'Add lead'}</button>
      </form>
    </Sheet>
  );
}

type PanelProps = {
  lead: Lead; wide: boolean; close: () => void; change: ReturnType<typeof useLeads>['change']; edit: () => void;
    draft?: string; setDraft: (text?: string) => void;
};
function LeadPanel({ lead, wide, close, change, edit, draft, setDraft }: PanelProps) {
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
    const { ok } = await change(op);
    setBusy(false);
    return ok;
  };
  const addNote = async (e: FormEvent) => {
    e.preventDefault();
    if (text.trim() && (await run({ op: 'note', id: lead.id, text: text.trim() }))) setText('');
  };
  const last = lead.last ? new Date(`${lead.last}T00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) : 'Not contacted yet';
  const message = draft ?? lead.msg ?? '';
  const fields: [string, string | undefined][] = [
    ['Type', typeName(lead.type)], ['Stage', stageName(lead.stage)], ['Do not contact', lead.dnc ? 'Yes' : 'No'],
    ['Date added', lead.added], ['Country', lead.country], ['Consent or other basis', lead.basis], ['Contact channel', lead.channel],
    ['Why a fit', lead.why], ['Campaign', lead.campaign], ['Last contacted', last], ['Next step', lead.next], ['Next step date', lead.nextDate],
  ];
  const body = (
    <div className="pc-board-panel">
      <FlagTag flag={flagOfLead(lead)} />
      <Pills lead={lead} />
      <h3>Recommended next step</h3>
      <p>{lead.dnc ? 'Do not contact' : (lead.rec ?? 'No recommendation yet.')}</p>
      {messaging(lead) && (
        <>
          <div className="field">
            <label htmlFor="pc-lead-msg">Suggested message</label>
            <textarea id="pc-lead-msg" rows={4} maxLength={4000} readOnly={draft === undefined || !!lead.okd} value={lead.okd ? lead.msg : message} onChange={(e) => setDraft(e.target.value)} />
          </div>
          {lead.okd ? <p className="note">Sent to {holderName(lead.holder) ?? 'Lead Gen'} to send</p>
            : draft === undefined && !isRestarted() && <button type="button" className="btn ghost" aria-label="Edit message" onClick={() => setDraft(lead.msg)}>Edit</button>}
        </>
      )}
      {!isRestarted() && (
        <div className="row wrap-row">
          {actsOf(lead).map((act, i) => {
            const kind = i ? 'btn ghost' : 'btn';
            if (act === 'comment') return <button key={act} type="button" className={kind} onClick={() => document.getElementById('pc-lead-note')?.focus()}>Comment</button>;
            if (act === 'send') {
              return <button key={act} type="button" className={kind} disabled={busy || !message.trim()} onClick={() => void run({ op: 'send', id: lead.id, text: message.trim() }).then((ok) => ok && setDraft())}>Send</button>;
            }
            return <button key={act[0]} type="button" className={kind} disabled={busy} onClick={() => void run({ op: 'move', id: lead.id, to: act[1] })}>{act[0]}</button>;
          })}
        </div>
      )}
      <dl className="pc-lead-fields">
        <dt>Name</dt><dd>{lead.name}</dd>
        <dt>Source</dt><dd>{originName(lead.origin) ?? '—'}</dd>
        <dt>Post link</dt><dd>{lead.source ? <PostLink source={lead.source} /> : '—'}</dd>
        {fields.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value || '—'}</dd></div>)}
      </dl>
      {!isRestarted() && (
        <div className="row wrap-row">
          <button type="button" className="btn ghost" aria-label="Edit lead" onClick={edit}>Edit</button>
          <button type="button" className="btn ghost" disabled={busy} onClick={() => void run({ op: 'edit', id: lead.id, lead: { vetted: !lead.vetted } })}>
            {lead.vetted ? 'Remove vetted mark' : 'Mark as vetted'}
          </button>
        </div>
      )}
      {!isRestarted() && (
        <details className="pc-board-move">
          <summary>Move to: {stageName(lead.stage)}</summary>
          <div className="pc-menu">
            {STAGES.filter(([s]) => s !== lead.stage).map(([s, name]) => (
              <button
                key={s}
                type="button"
                disabled={busy}
                onClick={(e) => {
                  const menu = e.currentTarget.closest('details')!;
                  menu.open = false;
                  menu.querySelector('summary')!.focus();
                  void run({ op: 'move', id: lead.id, to: s });
                }}
              >
                {name}
              </button>
            ))}
          </div>
        </details>
      )}
      <h3>Notes</h3>
      {lead.notes.length > 0 && (
        <ul className="pc-comments">
          {lead.notes.map((n, i) => (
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
            <label htmlFor="pc-lead-note" className="visually-hidden">Write a note</label>
            <textarea id="pc-lead-note" rows={3} maxLength={4000} placeholder="Write a note" value={text} onChange={(e) => setText(e.target.value)} />
            <button type="submit" className="btn small" disabled={busy || !text.trim()}>Add note</button>
          </form>
          {asking ? (
            <div className="stack">
              <p>Delete this lead and its notes for good?</p>
              <button type="button" className="btn ghost block pc-danger" disabled={busy} onClick={() => void run({ op: 'delete', id: lead.id }).then((ok) => ok && close())}>Delete lead</button>
              <button type="button" className="btn ghost block" autoFocus onClick={() => setAsking(false)}>Cancel</button>
            </div>
          ) : (
            <button type="button" className="btn ghost small pc-danger" onClick={() => setAsking(true)}>Delete lead</button>
          )}
        </>
      )}
    </div>
  );
  if (!wide) return <Sheet open onClose={close} title={lead.name} variant="bottom" focusSelf>{body}</Sheet>;
  return (
    <aside ref={box} className="pc-card-side" tabIndex={-1} aria-labelledby="pc-lead-title">
      <div className="row spread">
        <h2 id="pc-lead-title">{lead.name}</h2>
        <button type="button" className="icon-btn" aria-label="Close" onClick={close}><span aria-hidden="true">✕</span></button>
      </div>
      {body}
    </aside>
  );
}
