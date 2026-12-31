import { RemoveSheet } from '../../components/RemoveSheet';
import { useReload } from '../../lib/pullRefresh';
import { useGiveUp } from '../../components/useGiveUp';
import { Loading } from '../../components/Loading';
import { useCallback, useEffect, useRef, useState, type ReactNode, Fragment } from 'react';
import { useNavigate } from 'react-router';
import { FAMILY_CONTROL_LABELS, FAMILY_CONTROLS, type FamilyRow, type FamilyView, type Me, type ParentInvitesView } from '@app/shared';
import { Avatar, FormField, RetryButton, Sheet, toast } from '../../components/ui';
import { PageHeader } from '../../components/PageHeader';
import { api, ApiError } from '../../lib/api';
import { useAskSession, useSession } from '../../lib/sessionContext';
import { useTitle } from '../../lib/useTitle';
import { copy, fill } from '../../copy';
import { shortDate } from '../../lib/shortDate';
import { ReportSheet, type ReportTarget } from '../chat/sheets';
import { markSeen } from '../../lib/seen';
import { AppHeader } from './Shell';

const Person = ({ avatar, avatarUrl, name, tag, children }: { avatar: string | null; avatarUrl?: string | null; name: ReactNode; tag?: string; children: ReactNode }) => (
  <div className="row wrap-row">
    { }
    {avatar && <Avatar emoji={avatar} imageUrl={avatarUrl} size={40} />}
    <div style={{ flex: '1 1 8rem', minWidth: 0, overflowWrap: 'anywhere' }}>{name}</div>
    {tag && <bdi className="pc-tag">{tag}</bdi>}
    <div className="row wrap-row" style={{ marginLeft: 'auto' }}>{children}</div>
  </div>
);

const Card = ({ id, title, children }: { id: string; title: string; children: ReactNode }) => (
  <section className="stack card" aria-labelledby={id}>
    <h2 id={id} tabIndex={-1} style={{ fontSize: '1.1rem' }}>{title}</h2>
    {children}
  </section>
);

export const ownAsk = (a: object) => !('ask' in a && a.ask === 'adult');

const typedName = (s: string) => <bdi style={{ overflowWrap: 'anywhere' }}>{s}</bdi>;

export const noParentYet = (me: Me | null) => me?.ageBand === 'teen' && me.searchAsk === undefined;

export function inviteWords(me: Me | null, today: string, username: string) {
  return (
    <>
      {me?.ageBand === 'teen' && me.anon && <p className="note">{copy.family.anonShared}</p>}
      {me?.ageBand === 'teen' && <p className="note">{copy.family.safetyTeam}</p>}
      {noParentYet(me)
        ? [copy.family.childAsk, copy.family.childPrivately, copy.family.childStranger].map((l) => <p key={l}>{l}</p>)
        : <p className="msg err">{today}</p>}
      {me?.ageBand === 'adult' && <p className="note">{fill(copy.family.safetyTeamInvite, { username })}</p>}
    </>
  );
}

export function ParentAsk({ id, text, name, wait, asks, busy, answer, anon, warning, typed }: { id: string; text: string; name: string; wait: { from?: string; undated?: true }; asks: boolean; busy: boolean; answer: (approve: boolean) => void; anon?: { name: string; tag: string }; warning?: string; typed?: string }) {
  const { acting } = useSession();
  const why = acting?.mode === 'act' ? null : wait.from ? fill(copy.family.ageAskSoon, { date: shortDate(wait.from) }) : wait.undated ? fill(copy.family.ageAskUndated, { name }) : null;
  return (
    <div className="stack">
      {anon && <p>{anon.name} <bdi className="pc-tag">{anon.tag}</bdi></p>}
      <p className="note">{typed ? <>{text.split('[name]')[0]}{typedName(typed)}{text.split('[name]')[1]}</> : text}</p>
      {asks && warning && <p className="msg err">{warning}</p>}
      {asks && (
        <div className="row wrap-row">
          <button type="button" className="btn" disabled={busy || !!why} aria-describedby={why ? id : undefined} onClick={() => answer(true)}>{copy.family.approve}</button>
          <button type="button" className="btn ghost" disabled={busy} onClick={() => answer(false)}>{copy.family.decline}</button>
        </div>
      )}
      {asks && why && <p className="note" id={id}>{why}</p>}
    </div>
  );
}

export function FamilyPage() {
  useTitle(copy.family.title);
  const { me, loading, acting, ensure, refresh } = useSession();
  const askSession = useAskSession();
  const navigate = useNavigate();
  const asks = acting?.mode !== 'view';
  const [view, setView] = useState<FamilyView | null>(null);
  const [invites, setInvites] = useState<ParentInvitesView | null>(null);
  const [failed, setFailed] = useState(false);
  const [adding, setAdding] = useState(false);
  const [email, setEmail] = useState('');
  const [emailError, setEmailError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [removing, setRemoving] = useState<(FamilyRow & { isChild: boolean }) | null>(null);
  const [blocking, setBlocking] = useState<{ door: string; id: number; handle: string | null } | null>(null);
  const [parentEmail, setParentEmail] = useState('');
  const [parentError, setParentError] = useState<string | null>(null);
  const [report, setReport] = useState<ReportTarget | null>(null);
  const [stepped, setStepped] = useState<{ id: number; control: NonNullable<FamilyRow['control']> } | null>(null);
  const stepping = useRef(false);
  const account = me && !me.isGuest ? me.id : null;
  const late = useGiveUp(Boolean(account) && !view, account);
  useEffect(() => {
    if (account != null) void refresh().catch(() => undefined);
  }, [account]);
  useEffect(() => {
    if (me && view) markSeen(me.id, me.familyAskKeys ?? []);
  }, [me, view]);

  const load = useCallback(async () => {
    try {
      setView(await api.get<FamilyView>('/api/family'));
      setInvites(await api.get<ParentInvitesView>('/api/family/parent-invites'));
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => {
    setView(null);
    setInvites(null);
    if (account) void load().then(() => refresh().catch(() => undefined));
  }, [account, load, refresh]);
  useReload(async () => {
    if (!account) return;
    setView(await api.get<FamilyView>('/api/family'));
    setInvites(await api.get<ParentInvitesView>('/api/family/parent-invites'));
    setFailed(false);
  });

  const had = useRef(false);
  const ensureNow = useRef(ensure);
  ensureNow.current = ensure;
  useEffect(() => {
    if (loading) return;
    if (me) had.current = true;
    if (me?.isGuest || (!me && had.current)) navigate('/', { replace: true });
    else if (!me) void ensureNow.current({ title: copy.signIn.heading, direct: true, next: '/family' }).then((m) => m || navigate('/', { replace: true }));
  }, [loading, me, navigate]);

  if (!account) return loading ? <><AppHeader /><Loading full again={askSession} /></> : null;

  const act = async (run: () => Promise<unknown>, refocus = true, inSheet = false) => {
    setBusy(true);
    let failed: { e: unknown } | undefined;
    try {
      await run();
    } catch (e) {
      if (inSheet) failed = { e };
      else toast(copy.errors.generic);
    }
    await load();
    await refresh().catch(() => undefined);
    setBusy(false);
    if (failed) throw failed.e;
    if (refocus) document.getElementById('family-title')?.focus();
  };

  const saveControl = (r: FamilyRow, control: NonNullable<FamilyRow['control']>) => {
    setStepped(null);
    if (!busy && control !== r.control) void act(() => api.post(`/api/family/${r.id}/control`, { control }), false);
  };

  const invite = async (door: string, address: string, setError: (e: string | null) => void, done: () => void) => {
    setBusy(true);
    setError(null);
    try {
      const { againAt, never } = await api.post<{ againAt?: string; never?: boolean }>(door, { email: address.trim() });
      if (never) setError(copy.family.againNever);
      else if (againAt) setError(fill(copy.family.againAfter, { date: shortDate(againAt) }));
      else {
        done();
        toast(copy.family.sent);
      }
      await load();
    } catch (e) {
      const code = e instanceof ApiError ? e.code : '';
      setError(code === 'invalid_email' ? copy.errors.email : code === 'cannot_add' ? copy.family.limit : copy.errors.generic);
    }
    setBusy(false);
  };

  const row = (r: FamilyRow & { asking?: true; refused?: true }, door = '/api/family', isChild = false) => {
    const key = `${door}/${r.id}`;
    if (r.declined) {
      return (
        <Person key={key} avatar={null} name={typedName(r.email ?? '')}>
          <span className="note">
            {copy.family.declinedByThem}
            {r.againAt && <><br />{fill(copy.family.againAfter, { date: shortDate(r.againAt) })}</>}
            {r.never && <><br />{copy.family.againNever}</>}
          </span>
          {!acting && <button type="button" className="btn ghost small" disabled={busy} onClick={() => void act(() => api.del(key))}>{copy.family.remove}</button>}
        </Person>
      );
    }
    if (r.state === 'waiting') {
      return (
        <Person key={key} avatar={null} name={typedName(r.email ?? '')}>
          <span className="note">{r.refused ? copy.family.askRefused : r.asking ? copy.family.askingParent : r.noAnswer ? copy.family.noAnswer : copy.family.waiting}</span>
          {asks && <button type="button" className="btn ghost small" disabled={busy} onClick={() => void act(() => api.del(key))}>{r.refused ? copy.family.remove : copy.family.cancel}</button>}
        </Person>
      );
    }
    if (r.state === 'incoming') {
      return (
        <div key={r.id} className="stack">
          { }
          <Person avatar={r.avatar} name={fill(copy.family.incoming, { username: r.handle ?? '' })}>{null}</Person>
          {inviteWords(me, copy.family.warning, r.handle ?? '')}
          {asks && (
            <div className="row wrap-row">
              <button type="button" className="btn" disabled={busy} onClick={() => void act(() => api.post(`/api/family/${r.id}/accept`))}>{copy.family.accept}</button>
              <button type="button" className="btn ghost" disabled={busy} onClick={() => void act(() => api.post(`/api/family/${r.id}/decline`))}>{copy.family.decline}</button>
              <button type="button" className="text-btn" style={{ minHeight: 48 }} disabled={busy} onClick={() => setBlocking({ door, id: r.id, handle: r.handle })}>{copy.direct.block}</button>
              <button type="button" className="text-btn" style={{ minHeight: 48 }} disabled={busy} onClick={() => setReport({ familyInviteId: r.id })}>{copy.family.report}</button>
            </div>
          )}
          {asks && !noParentYet(me) && <p className="note">{copy.family.declineHeadsUp}</p>}
        </div>
      );
    }
    const name = r.handle ?? '';
    const step = stepped?.id === r.id ? stepped.control : null;
    return (
      <Fragment key={key}>
        <Person avatar={r.avatar} avatarUrl={r.avatarUrl} name={r.handle ?? ''} tag={isChild ? copy.family.yourChild : undefined}>
          {asks && <button type="button" className="btn ghost small" disabled={busy} onClick={() => setRemoving({ ...r, isChild })}>{copy.family.remove}</button>}
        </Person>
        { }
        {(r.control || r.childBlocked) && (
          <div className="stack" style={{ paddingInlineStart: 24 }}>
            {r.control && (
              <>
                <FormField id={`safety-${r.id}`} label={fill(copy.family.safetyLabel, { child: name })}>
                  <select id={`safety-${r.id}`} value={step ?? r.control} disabled={!asks} aria-busy={busy} aria-describedby={`safety-${r.id}-note`}
                    onPointerDown={() => { stepping.current = false; }}
                    onKeyDown={(e) => {
                      stepping.current = !e.altKey && !e.ctrlKey && !e.metaKey && /^(Arrow|Home$|End$|Page|\S$)/.test(e.key);
                      if (e.key === 'Enter' && step) saveControl(r, step);
                    }}
                    onBlur={() => { stepping.current = false; if (step) saveControl(r, step); }}
                    onChange={(e) => (stepping.current ? setStepped({ id: r.id, control: e.target.value as NonNullable<FamilyRow['control']> }) : saveControl(r, e.target.value as NonNullable<FamilyRow['control']>))}>
                    {FAMILY_CONTROLS.map((c) => <option key={c} value={c}>{FAMILY_CONTROL_LABELS[c]}</option>)}
                  </select>
                </FormField>
                <p className="note" id={`safety-${r.id}-note`}>{fill(copy.family.safetyNotes[step ?? r.control], { child: name })}</p>
              </>
            )}
            {r.childBlocked && <p className="note">{fill(copy.family.blockedFor, { child: name })}</p>}
            {r.childBlocked?.map((b) => (
              <Person key={`${b.userId}-${b.anon ? 'anon' : 'real'}`} avatar={b.avatar} name={b.handle} tag={b.anon ? fill(copy.family.anonOfChild, { child: name }) : undefined}>
                {asks && (r.control === 'approve' || r.control === 'notify') && <button type="button" className="btn ghost small" disabled={busy} onClick={() => void act(() => api.del(`/api/family/${r.id}/blocks/${b.userId}?as=${b.anon ? 'anon' : 'real'}`))}>{copy.direct.unblock}</button>}
              </Person>
            ))}
          </div>
        )}
        {r.anon && (
          <div style={{ paddingInlineStart: 36 }}>
            <Person avatar={r.anon.avatar} avatarUrl={r.anon.avatarUrl} name={r.anon.handle} tag={fill(copy.family.anonOfChild, { child: name })}>{null}</Person>
          </div>
        )}
        {r.messageAsks?.map((a) => <ParentAsk key={a.id} id={`message-ask-${a.id}`} text={fill(copy.family.messageAsk, { name: a.anon ?? name, other: a.other })}
          anon={a.anon ? { name: a.anon, tag: fill(copy.family.anonOfChild, { child: name }) } : undefined} warning={copy.family.messageAskWarning}
          name={name} wait={{}} asks={asks} busy={busy} answer={(approve) => void act(() => api.post(`/api/family/message-asks/${a.id}`, { approve }))} />)}
        {r.unblockAsks?.map((a) => <ParentAsk key={a.id} id={`unblock-ask-${a.id}`} text={fill(copy.family.unblockAsk, { child: a.anon ?? name, name: a.name })}
          anon={a.anon ? { name: a.anon, tag: fill(copy.family.anonOfChild, { child: name }) } : undefined}
          name={name} wait={{}} asks={asks} busy={busy} answer={(approve) => void act(() => api.post(`/api/family/unblock-asks/${a.id}`, { approve }))} />)}
        { }
        {r.parentAsks?.filter(ownAsk).map((a) => <ParentAsk key={a.id} id={`parent-ask-${a.id}`} text={fill(copy.family.parentAsk, { child: name })} typed={a.name} warning={copy.family.parentAskWarning}
          name={name} wait={{}} asks={asks} busy={busy} answer={(approve) => void act(() => api.post(`/api/family/parent-asks/${a.id}`, { approve }))} />)}
        {r.ageAsk && <ParentAsk id={`age-ask-${r.id}`} text={fill(r.ageAsk.to === 'adult' ? copy.family.ageAskAdult : copy.family.ageAskTeen, { name })} name={name} wait={r.ageAsk} asks={asks} busy={busy} answer={(approve) => void act(async () => {
          await api.post(`/api/family/${r.id}/age`, { approve });
          toast(approve ? fill(r.ageAsk!.to === 'adult' ? copy.family.ageDoneAdult : copy.family.ageDoneTeen, { name }) : fill(copy.family.ageDeclined, { name }));
        })} />}
        {r.searchAsk && <ParentAsk id={`search-ask-${r.id}`} text={fill(r.adult ? copy.family.searchAskAdult : copy.family.searchAsk, { name })} name={name} wait={r.searchAsk} asks={asks} busy={busy} answer={(approve) => void act(async () => {
          await api.post(`/api/family/${r.id}/search`, { approve });
          if (!approve) toast(fill(copy.family.ageDeclined, { name }));
        })} />}
        {r.searchable && <p className="note">{copy.family.searchOn}</p>}
        {r.anonSearchAsk && <ParentAsk id={`anon-ask-${r.id}`} text={fill(r.adult ? copy.family.searchAskAnonAdult : copy.family.searchAskAnon, { name, anon: r.anonSearchAsk.name })} name={name} wait={r.anonSearchAsk} asks={asks} busy={busy} answer={(approve) => void act(async () => {
          await api.post(`/api/family/${r.id}/search`, { approve, anon: true });
          if (!approve) toast(fill(copy.family.ageDeclined, { name }));
        })} />}
        {r.anonSearchable && <p className="note">{fill(copy.family.searchOnAnon, { anon: r.anonSearchable })}</p>}
        {r.findAsk && <ParentAsk id={`find-ask-${r.id}`} text={fill(copy.family.findAsk, { child: name })} name={name} wait={{}} asks={asks} busy={busy} answer={(approve) => void act(async () => {
          await api.post(`/api/family/${r.id}/search`, { approve, find: true });
          if (!approve) toast(fill(copy.family.ageDeclined, { name }));
        })} />}
        {r.findByEmail && <p className="note">{copy.family.findOn}</p>}
        {r.notices?.map((inviter) => <p key={inviter} className="msg err"><strong>{fill(copy.family.notice, { inviter, child: r.handle ?? '' })}</strong></p>)}
      </Fragment>
    );
  };

  const adult = me?.ageBand === 'adult';
  const sent = (invites?.sent ?? []).map(({ state: _state, ...i }) => ({ ...i, state: 'waiting' as const, handle: null, avatar: null, avatarUrl: null }));
  const incoming = invites?.incoming ?? [];
  const canAddParent = asks && Boolean(invites?.canAddParent);
  const empty = view && invites && !view.parents.length && !view.children.length && !sent.length && !incoming.length;
  const blocked = [
    ...(view?.blocked ?? []).map((b) => ({ ...b, door: `/api/family/blocks/${b.id}?askParent=1`, report: b.reportId != null ? { familyInviteId: b.reportId } : null })),
    ...(invites?.blocked ?? []).map((b) => ({ ...b, door: `/api/family/parent-invites/${b.id}/block`, report: { parentInviteId: b.id } })),
  ];
  const parentDoor = '/api/family/parent-invites';
  const linkedParent = Boolean(view?.parents.some((r) => r.state === 'linked'));
  const tellTeen = me?.ageBand === 'teen' && (linkedParent || canAddParent) && !view?.parents.some((r) => r.state === 'incoming');

  return (
    <>
      <AppHeader menu />
      <PageHeader title={copy.family.title} titleId="family-title" />
      <main className="wrap stack pc-me-page" id="main" style={{ maxWidth: 520, paddingTop: 8, paddingBottom: 40 }}>
        {(failed || late) && (
          <>
            <p className="msg err" role="status">{copy.errors.generic}</p>
            <RetryButton onClick={() => void load()} />
          </>
        )}
        {!view && !failed && <Loading />}
        {view && (
          <>
            {empty && !adult && !canAddParent && <p className="note">{copy.family.empty}</p>}
            {adult && asks && (view.canAddChild
              ? <button type="button" className="btn block" onClick={() => (setEmailError(null), setAdding(true))}>{copy.family.add}</button>
              : <p className="note">{copy.family.limit}</p>)}
            {(adult || view.children.length > 0 || incoming.length > 0) && (
              <Card id="family-children" title={copy.family.children}>
                {view.children.some((r) => r.control === 'approve' && !r.adult) && <p className="note">{copy.family.yesFirst}</p>}
                {empty && <p className="note">{copy.family.empty}</p>}
                { }
                {incoming.map((i) => (
                  <div key={i.id} className="stack">
                    <Person avatar={i.avatar} name={fill(copy.family.parentIncoming, { username: i.handle })}>{null}</Person>
                    <p className="msg err">{copy.family.parentIncomingWarning}</p>
                    {asks && (
                      <div className="row wrap-row">
                        <button type="button" className="btn" disabled={busy} onClick={() => void act(() => api.post(`${parentDoor}/${i.id}/accept`))}>{copy.family.accept}</button>
                        <button type="button" className="btn ghost" disabled={busy} onClick={() => void act(() => api.post(`${parentDoor}/${i.id}/decline`))}>{copy.family.decline}</button>
                        <button type="button" className="text-btn" style={{ minHeight: 48 }} disabled={busy} onClick={() => setBlocking({ door: parentDoor, id: i.id, handle: i.handle })}>{copy.direct.block}</button>
                        <button type="button" className="text-btn" style={{ minHeight: 48 }} disabled={busy} onClick={() => setReport({ parentInviteId: i.id })}>{copy.family.report}</button>
                      </div>
                    )}
                  </div>
                ))}
                {view.children.map((r) => row(r, '/api/family', true))}
              </Card>
            )}
            {view.coParents.length > 0 && (
              <Card id="family-coparents" title={copy.family.coParents}>
                {view.coParents.map((p) => (
                  <Fragment key={p.handle}>
                    <Person avatar={p.avatar} name={p.handle}>{null}</Person>
                    <div style={{ paddingInlineStart: 24 }}>{p.children.map((c) => <Person key={c.handle} avatar={c.avatar} name={c.handle}>{null}</Person>)}</div>
                  </Fragment>
                ))}
              </Card>
            )}
            {(view.parents.length > 0 || sent.length > 0 || canAddParent) && (
              <Card id="family-parents" title={copy.family.parents}>
                {tellTeen && <p className="note">{copy.family.safetyTeam}</p>}
                { }
                {me?.needsYes && !adult && <p className="note">{copy.family.yesFirst}</p>}
                {view.parentHolds && <p className="note">{copy.family.safetyTeamAdult}</p>}
                {view.parents.map((r) => row(r))}
                {sent.map((r) => row(r, parentDoor))}
                { }
                {canAddParent && (
                  <form id="family-parent-form" className="stack" noValidate onSubmit={(e) => (e.preventDefault(), void invite(parentDoor, parentEmail, setParentError, () => (setParentEmail(''), document.getElementById('family-parent-email')?.focus())))}>
                    <p className="note">{copy.family.addParent}</p>
                    {me?.anon && <p className="note">{copy.family.anonShared}</p>}
                    <FormField id="family-parent-email" label={copy.family.email} error={parentError}>
                      <input id="family-parent-email" type="email" inputMode="email" enterKeyHint="done" autoCapitalize="none" autoComplete="off" value={parentEmail} maxLength={254} onChange={(e) => setParentEmail(e.target.value)} aria-describedby="family-parent-email-err" aria-invalid={Boolean(parentError)} />
                    </FormField>
                    <button className="btn" disabled={busy || !parentEmail.trim()} aria-busy={busy}>{copy.family.send}</button>
                  </form>
                )}
              </Card>
            )}
            {blocked.length > 0 && (
              <Card id="family-blocked" title={copy.family.blocked}>
                {blocked.map((b) => (
                  <Person key={b.door} avatar={b.avatar} name={b.handle}>
                    {asks && <button type="button" className="btn ghost small" disabled={busy} onClick={() => void act(async () => {
                      const res = await api.del<{ asked?: true }>(b.door);
                      if (res?.asked) toast(copy.family.askingParent);
                    })}>{copy.direct.unblock}</button>}
                    {asks && b.report && <button type="button" className="text-btn" style={{ minHeight: 48 }} disabled={busy} onClick={() => setReport(b.report)}>{copy.family.report}</button>}
                  </Person>
                ))}
              </Card>
            )}
          </>
        )}
        <Sheet open={adding} onClose={() => setAdding(false)} title={copy.family.add}>
          <form className="stack" noValidate onSubmit={(e) => (e.preventDefault(), void invite('/api/family/invite', email, setEmailError, () => (setAdding(false), setEmail(''))))}>
            <FormField id="family-email" label={copy.family.email} error={emailError}>
              <input id="family-email" type="email" inputMode="email" enterKeyHint="done" autoCapitalize="none" autoComplete="off" value={email} maxLength={254} onChange={(e) => setEmail(e.target.value)} aria-describedby="family-email-err" aria-invalid={Boolean(emailError)} />
            </FormField>
            <button className="btn block" disabled={busy || !email.trim()} aria-busy={busy}>{copy.family.send}</button>
          </form>
        </Sheet>
        <RemoveSheet danger open={Boolean(removing)} onCancel={() => setRemoving(null)} title={fill(copy.family.removeTitle, { name: removing?.handle ?? '' })}
          text={removing && !removing.isChild ? copy.family.removeChildSide : copy.family.removeBody} label={fill(copy.family.removeConfirm, { name: removing?.handle ?? '' })}
          onConfirm={async () => (await act(() => api.del(`/api/family/${removing!.id}`), false, true), setRemoving(null), setTimeout(() => document.getElementById('family-title')?.focus()))} />
        <RemoveSheet danger open={Boolean(blocking)} onCancel={() => setBlocking(null)} title={fill(copy.direct.blockTitle, { name: blocking?.handle ?? '' })} text={copy.family.blockBody} label={fill(copy.direct.blockConfirm, { name: blocking?.handle ?? '' })}
          onConfirm={async () => (await act(() => api.post(`${blocking!.door}/${blocking!.id}/block`), false, true), setBlocking(null), setTimeout(() => document.getElementById('family-title')?.focus()))} />
        <ReportSheet target={report} onClose={() => setReport(null)} />
      </main>
    </>
  );
}
