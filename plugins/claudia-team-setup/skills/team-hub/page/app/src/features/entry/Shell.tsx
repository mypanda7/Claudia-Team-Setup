import { useGiveUp } from '../../components/useGiveUp';
import { ShoutOutSheet } from './ShoutOut';
import { keepSaved } from '../../lib/savedChats';
import { InviteFriends } from '../chat/sheets';
import { directName, nameless } from '../chat/inviteText';
import { PUBLIC_PAGE } from '../../lib/publicPages.ts';
import { still } from '../../lib/still';
import { createContext, Fragment, useContext, useEffect, useId, useRef, useState, type ReactNode, type Ref, useSyncExternalStore } from 'react';
import { Link, useLocation, useNavigate } from 'react-router';
import type { DirectSummary, GroupSummary } from '@app/shared';
import { Loading } from '../../components/Loading';
import { Avatar, RetryButton, RoomMark, Sheet, toast } from '../../components/ui';
import { api, ApiError, APP_BASE } from '../../lib/api';
import { roomId } from '../../lib/roomId';
import { onShownRoom, passedFits, shownRoom } from './passed';
import { useSession } from '../../lib/sessionContext';
import { markLeaving } from '../../lib/guestWatch';
import { dropPage } from '../../lib/pageHistory';
import { useSaveMode } from '../../lib/saveMode';
import { currentLook } from '../../lib/theme';
import { forgetDevice } from '../../lib/forgetDevice';
import { chime, directStep, setSounds, soundsOn } from '../../lib/sound';
import { shows, usePopups } from '../../lib/popups';
import { markSeen, onSeen, seenKeys, seenVersion } from '../../lib/seen';
import { copy, fill } from '../../copy';
import { MenuIcon, ExpandIcon, IncognitoIcon, InfoIcon, PlusIcon, SearchIcon } from '../../components/icons';
import { useAiNotices } from '../ai/notices';
import { UpdateBanner } from './UpdateBanner';
import { bounceSet } from './bounces';
import { useActivityFeed, usePolls, useRoomBounce, useUnreadRooms } from './roomActivity';
import { capRows, newestUnread, sideList, type Group, type Team, type Teams, type RoomsState, seenAsks, withActs, openedChat, votesIn, badge, unreadTotal, waitingElsewhere } from './sideList';
import { saveFolds, useFolds } from './railFolds';
import { age, pathOf, supportRows, type SideChat, type SupportAnswer } from '../support/rows';
import { ActingBanner } from './ActingBanner';
import { apiUrl } from '../../lib/native.ts';
import { startProvider } from '../../lib/oauthApp.ts';
import { DOORS, afterAccept, takeHeld } from '../direct/emailInvite.ts';
import { SideAd } from '../ads/AdPlaces';
import { usePillAnon } from '../chat/anonMessage';
import './header.css';

export function panelShut(key: string) {
  try { return localStorage.getItem(key) === '1'; } catch { return false; }
}
export function keepShut(key: string, shut: boolean) {
  try { if (shut) localStorage.setItem(key, '1'); else localStorage.removeItem(key); } catch {   }
}
const RAIL_SHUT = 'pc-rail-shut';

const bounce = (on: boolean) => (on ? 'pc-bounce on' : 'pc-bounce');

const AnonMark = () => <span className="pc-anon-mark" aria-hidden="true"><IncognitoIcon size={20} /></span>;

const SIDE_PIC = 40;

const goneWords = (g: GroupSummary) => (g.joinAgain === 'no' ? copy.joinAgain.parentNo : copy.joinAgain.gone);

function RoomIcon({ g, size }: { g: GroupSummary; size: 32 | 40 }) {
  const b = useRoomBounce(g.id);
  return (
    <span className={bounce(b)}>
      <RoomMark emoji={g.emoji} url={g.pictureUrl} size={size} card={g.name} about={g.description} topic={g.topicLabel} room={g.isMember ? g.id : undefined} pending={g.requestPending ? g.id : undefined} />
      {g.anon && <AnonMark />}
    </span>
  );
}

function ActivityFeed() {
  useActivityFeed();
  return null;
}

function toMain(e: React.MouseEvent<HTMLAnchorElement>) {
  e.preventDefault();
  const main = e.currentTarget.parentElement?.querySelector('main');
  if (!main) return;
  main.tabIndex = -1;
  main.focus();
}

export const HubHead = createContext<{ nav: ReactNode; pill?: ReactNode; side: boolean; line?: (chatId: number) => ReactNode; empty?: (chatId: number) => ReactNode; strips?: (chatId: number) => ReactNode; teams?: Teams<DirectSummary>; profile?: (chatId: number, who: { avatar: string | null; name: string }) => ReactNode } | null>(null);

export function AppHeader({ currentId, room, search, page, leave, onSignIn, menu, bare, signedIn }: {
  currentId?: number;
  room?: boolean;
  search?: SharedSearch;
  page?: 'full' | 'static';
  leave?: () => void;
  onSignIn?: () => void;
  menu?: boolean;
  bare?: boolean;
  signedIn?: { name: string; logo: ReactNode };
} = {}) {
  const { me, ensure, termsAsk } = useSession();
  const hub = __HUB__ ? useContext(HubHead) : null;
  const locked = page === 'full' && !leave;
  const side = Boolean((page && page !== 'full') || menu || bare);
  const [asked, setAsked] = useState(0);
  const logo = <><img src="/favicon.svg" alt="" width={32} height={32} />{copy.app.name}</>;
  const home = __HUB__ ? (
    <Link to="/" viewTransition={!still()} className="logo">{copy.app.name}</Link>
  ) : locked ? (
    <span className="logo">{logo}</span>
  ) : leave ? (
    <a href={`${APP_BASE}/`} className="logo" onClick={(e) => !(e.ctrlKey || e.metaKey || e.shiftKey) && (e.preventDefault(), leave())}>{logo}</a>
  ) : (
    <Link to="/" reloadDocument={page === 'static'} viewTransition={!still()} className="logo">{logo}</Link>
  );
  return (
    <>
    {__ACT_AS__ && page !== 'static' && <ActingBanner />}
    { }
    {page !== 'static' && <a className="pc-skip" href="#main" onClick={toMain}>{currentId || room ? copy.app.skipChat : copy.app.skipContent}</a>}
    {page !== 'static' && <a className="pc-skip pc-skip-box" href="#composer" onClick={(e) => (e.preventDefault(), document.getElementById('composer')?.focus())}>{copy.app.skipBox}</a>}
    <header className={page ? 'pc-app-header page' : 'pc-app-header'}>
      <div className="wrap">
        {home}
        { }
        { }
        {__HUB__ ? hub?.nav : (
          <span className="pc-top-links">
            {locked ? <span className="pc-top-about" aria-disabled="true">{copy.app.about}</span> : <a className="pc-top-about" href={apiUrl('/about')}>{copy.app.about}</a>}
            {(page === 'static' || !me) && (locked ? <span className="pc-top-about pc-top-guides" aria-disabled="true">{copy.app.guides}</span> : <a className="pc-top-about pc-top-guides" href={apiUrl('/guides')}>{copy.app.guides}</a>)}
          </span>
        )}
        { }
        {!__HUB__ && page && me && <span className="btn ghost small pc-signin-room" aria-hidden="true">{copy.list.signIn}</span>}
        {__HUB__ ? hub?.pill : me ? (
          <MeMenu page={page} leave={leave} locked={locked} />
        ) : page === 'static' ? (
          <a className="btn ghost small" href={`${APP_BASE}/?auth=sign_in`}>{copy.list.signIn}</a>
        ) : signedIn ? (
          <span className="btn ghost small pc-signed-pill" role="img" aria-label={fill(copy.age.signedInWith, { provider: signedIn.name })}>
            {signedIn.logo} <span className="pc-me-name">{signedIn.name} ✓</span>
          </span>
        ) : (
          <button className="btn ghost small" disabled={page && !onSignIn} onClick={onSignIn ?? (() => void ensure({ title: copy.signIn.heading, direct: true, choose: true }))}>{copy.list.signIn}</button>
        )}
      </div>
      {!page && !__HUB__ && (
        <>
          <ActivityFeed />
          {!termsAsk && <NoticeBar />}
          <UpdateBanner />
        </>
      )}
      { }
      {side && <ChatExpand className="pc-side-open" disabled={locked} quiet={locked || bare} onClick={() => setAsked((n) => n + 1)} />}
      {!page && (!__HUB__ || hub?.side) && (
        <>
          { }
          <LeftBar currentId={currentId} search={search} asked={asked} anyWidth={side} bare={bare} />
        </>
      )}
      { }
      {page && !locked && <LeftBar asked={asked} anyWidth loads />}
    </header>
    </>
  );
}

const FOLDED: Record<Group, string> = { unread: '🔔', rooms: '💬', contacts: '👤', support: '🎧', requests: '📨', sales: '👤', tech: '👤', advisory: '👤' };
const groupWords = (g: Group, teams?: Teams<DirectSummary>) => teams?.words[g as Team] ?? copy.list.rail[g as Exclude<Group, Team>];

export function ChatExpand({ className = 'pc-head-open', onClick = () => void dispatchEvent(new Event('pc-open-drawer')), disabled, quiet }: { className?: string; onClick?: () => void; disabled?: boolean; quiet?: boolean } = {}) {
  const direct = useDirect();
  const { unreadAt, counts, actions } = useUnreadRooms();
  const aiActivity = useAiNotices().length > 0;
  const unread = unreadAt.size > 0 || direct.some((d) => d.unread);
  const here = Array.from(unreadAt.keys(), (id) => ({ id }));
  const elsewhere = useElsewhere(direct);
  const votes = votesIn(direct);
  const msgs = __HUB__ ? 0 : unreadTotal(here, unreadAt, counts, direct) - votes, acts = unreadTotal(here, unreadAt, new Map(), [], actions) + elsewhere + votes;
  return (
    <button type="button" className={`icon-btn ${className}`} aria-label={[copy.header.menu, ...(!quiet && (unread || elsewhere) ? saidNew(msgs, acts) : []), !quiet && aiActivity && copy.ais.menuActivity].filter(Boolean).join(', ')} aria-haspopup="dialog" disabled={disabled} onClick={onClick}>
      <ExpandIcon />
      {!quiet && (unread || aiActivity || elsewhere > 0) && <Dot n={msgs + acts} />}
    </button>
  );
}

export function LeftBar({ currentId, search, asked, anyWidth, bare, loads, onOpen }: {
  currentId?: number;
  search?: SharedSearch;
  asked?: number;
  anyWidth?: boolean;
  bare?: boolean;
  loads?: boolean;
  onOpen?: (search: boolean) => void;
}) {
  const loc = useLocation();
  const [drawer, setDrawer] = useState(false);
  const toSearch = useRef(false);
  const [peek, setPeek] = useState(false);
  const drawerSearch = useRef<HTMLInputElement>(null);
  const bar = useRef<HTMLElement>(null);
  const { me } = useSession();
  const teams = __HUB__ ? useContext(HubHead)?.teams : undefined;
  const { mine } = useMine();
  const direct = useDirect();
  const { unreadAt, counts, actions } = useUnreadRooms();
  const folds = useFolds(me?.id ?? null, newestUnread(unreadAt, direct));
  const votes = votesIn(direct);
  const msgs = __HUB__ ? 0 : unreadTotal(mine, unreadAt, counts, direct) - votes;
  const acts = unreadTotal(mine, unreadAt, new Map(), [], actions) + votes;
  const roomsBox = useRef<HTMLDivElement>(null);
  const focusAt = useRef<number | null>(null);
  const cues = () => {
    const el = roomsBox.current;
    if (!el) return;
    el.parentElement!.toggleAttribute('data-more-up', el.scrollTop > 1);
    el.parentElement!.toggleAttribute('data-more-down', el.scrollHeight - el.clientHeight - el.scrollTop > 1);
  };
  useEffect(cues);
  useEffect(() => {
    const seen = new ResizeObserver(cues);
    seen.observe(roomsBox.current!);
    return () => seen.disconnect();
  }, []);
  useEffect(() => {
    if (focusAt.current === null) return;
    (roomsBox.current?.children[focusAt.current] as HTMLElement | undefined)?.focus();
    focusAt.current = null;
  }, [folds]);
  const aiActivity = useAiNotices().length > 0;
  const elsewhere = useElsewhere(direct);
  useEffect(() => {
    if (onOpen) return;
    const news = () => document.querySelector('.pc-head-open') && setPeek(true);
    const open = () => ((toSearch.current = false), setPeek(false), setDrawer(true));
    addEventListener('pc-news', news);
    addEventListener('pc-open-drawer', open);
    return () => (removeEventListener('pc-news', news), removeEventListener('pc-open-drawer', open));
  }, []);
  useEffect(() => {
    if (!peek) return;
    const tap = (e: Event) => !bar.current?.contains(e.target as Node) && setPeek(false);
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && setPeek(false);
    const pick = (e: Event) => (e.target as Element).closest('a') && setPeek(false);
    const el = bar.current;
    document.addEventListener('pointerdown', tap);
    document.addEventListener('focusin', tap);
    document.addEventListener('keydown', esc);
    el?.addEventListener('click', pick);
    return () => {
      document.removeEventListener('pointerdown', tap);
      document.removeEventListener('focusin', tap);
      document.removeEventListener('keydown', esc);
      el?.removeEventListener('click', pick);
    };
  }, [peek]);
  useEffect(() => {
    if (asked) (toSearch.current = false), setDrawer(true);
  }, [asked]);
  useEffect(() => {
    if (!drawer || !loads) return;
    const go = (e: Event) => {
      const a = (e.target as Element).closest<HTMLAnchorElement>('.pc-sheet-left a[href]');
      if (!a) return;
      e.preventDefault();
      e.stopPropagation();
      location.assign(a.href);
    };
    document.addEventListener('click', go, true);
    return () => document.removeEventListener('click', go, true);
  }, [drawer, loads]);
  useEffect(() => (setPeek(false), setDrawer(false)), [loc.pathname]);
  const [closing, setClosing] = useState(false);
  const closeTimer = useRef<number | undefined>(undefined);
  const shut = () => {
    if (closing) return;
    setClosing(true);
    closeTimer.current = window.setTimeout(() => (setClosing(false), setDrawer(false)), matchMedia('(prefers-reduced-motion: reduce)').matches ? 100 : 350);
  };
  useEffect(() => {
    if (!drawer) (clearTimeout(closeTimer.current), setClosing(false));
  }, [drawer]);
  useEffect(() => () => clearTimeout(closeTimer.current), []);
  useEffect(() => {
    if (!drawer) return;
    if (toSearch.current) drawerSearch.current?.focus();
    const wide = matchMedia('(min-width: 768px)');
    const onWide = () => wide.matches && setDrawer(false);
    if (!anyWidth) wide.addEventListener('change', onWide);
    const header = bar.current?.closest('header');
    const onHeader = (e: Event) => !(e.target as Element).closest('.pc-sheet-backdrop') && setDrawer(false);
    header?.addEventListener('click', onHeader);
    return () => {
      wide.removeEventListener('change', onWide);
      header?.removeEventListener('click', onHeader);
    };
  }, [drawer]);
  return (
    <>
      <nav ref={bar} className="pc-leftbar" aria-label={copy.list.rail.mine} data-closing={closing ? '' : undefined} data-peek={peek ? '' : undefined}>
        <button type="button" className={onOpen ? 'icon-btn pc-leftbar-open pc-rail-open' : 'icon-btn pc-leftbar-open'} aria-label={[copy.header.menu, ...(elsewhere ? saidNew(0, elsewhere) : []), aiActivity && copy.ais.menuActivity].filter(Boolean).join(', ')} aria-expanded={drawer} aria-haspopup={onOpen ? undefined : 'dialog'} onClick={() => (onOpen ? onOpen(false) : ((toSearch.current = false), setDrawer(true)))}>
          <ExpandIcon />
          { }
          {elsewhere ? <Dot n={elsewhere} /> : aiActivity && <Dot />}
        </button>
        <button type="button" className="icon-btn" aria-label={search ? copy.list.search : copy.list.rail.search} aria-haspopup={onOpen ? undefined : 'dialog'} onClick={() => (onOpen ? onOpen(true) : ((toSearch.current = true), setDrawer(true)))}>
          <SearchIcon />
        </button>
        <div className="pc-leftbar-scroll">
        <div ref={roomsBox} className="pc-leftbar-rooms" onScroll={cues}>
          { }
          <span className="pc-leftbar-line" aria-hidden="true" />
          {sideList(mine === 'error' ? [] : mine, unreadAt, direct, undefined, folds, teams).map((x, i) => {
            if ('head' in x)
              return (
                <Fragment key={x.head}>
                  {i > 0 && <span className="pc-leftbar-line" aria-hidden="true" />}
                  {!x.open && (
                    <button
                      type="button"
                      className="icon-btn pc-leftbar-fold"
                      aria-label={[groupWords(x.head, teams), x.head === 'support' && waitingWords(), ...(x.head === 'unread' ? saidNew(msgs, acts) : [])].filter(Boolean).join(', ')}
                      aria-expanded="false"
                      onClick={(e) => {
                        if (!me) return;
                        focusAt.current = Array.prototype.indexOf.call(roomsBox.current?.children, e.currentTarget);
                        saveFolds(me.id, { ...folds, [x.head]: undefined });
                      }}
                    >
                      <span aria-hidden="true">{teams?.icons[x.head as Team] ?? FOLDED[x.head]}</span>
                      <span className="pc-leftbar-chevron" aria-hidden="true">▸</span>
                      {x.head === 'unread' && <Dot n={msgs + acts} />}
                    </button>
                  )}
                </Fragment>
              );
            if ('state' in x) return x.state === 'loading' && <Loading key="wait" size={36} />;
            if ('room' in x)
              return (
                <Link key={`r${x.room.id}`} className={x.room.joinAgain ? 'gone' : undefined} to={`/g/${x.room.id}`} aria-label={[x.room.name, x.room.joinAgain && goneWords(x.room), x.room.anon && copy.anon.switch, x.room.muted && copy.direct.muted, ...(x.unread ? saidNew(counts.get(x.room.id), actions.get(x.room.id)) : [])].filter(Boolean).join(', ')} aria-current={x.room.id === currentId ? 'page' : undefined}>
                  <RoomIcon g={x.room} size={SIDE_PIC} />
                  {x.unread && <Dot n={(counts.get(x.room.id) ?? 0) + (actions.get(x.room.id) ?? 0)} />}
                </Link>
              );
            const d = x.chat;
            const { name, news, number } = directWords(d);
            return (
              <Link key={`d${d.id}`} to={pathOf(d)} aria-label={[name, d.anon && copy.anon.switch, d.other.status, news].filter(Boolean).join(', ')} aria-current={loc.pathname === pathOf(d) ? 'page' : undefined}>
                <span className={bounce(dmBounce.has(d.id))}><Avatar emoji={d.other.avatar} imageUrl={d.other.avatarUrl} size={SIDE_PIC} status={d.other.status} card={d.family || d.support ? undefined : name} person={d.family || d.support ? undefined : { id: d.other.id, chat: d.id }} />{d.anon && <AnonMark />}</span>
                {news && <Dot n={number} />}
              </Link>
            );
          })}
          {!__HUB__ && me && !dmsAnswered && mine !== null && <Loading size={36} />}
        </div>
          <span className="pc-leftbar-more up" aria-hidden="true"><ExpandIcon size={15} /></span>
          <span className="pc-leftbar-more down" aria-hidden="true"><ExpandIcon size={15} /></span>
        </div>
        { }
        {!__HUB__ && (
          <>
            <a href={apiUrl('/about')} aria-label={copy.app.about}><InfoIcon /></a>
            <Link to="/create" state={{ background: loc }} aria-label={copy.list.rail.create}><span className="pc-leftbar-create"><PlusIcon /></span></Link>
          </>
        )}
      </nav>
      <Sheet open={drawer} variant="left" title={copy.list.rail.mine} noHead onClose={shut}>
        <Rail drawer bare={bare} currentId={currentId} onPick={() => setDrawer(false)} onShut={shut} search={search} inputRef={drawerSearch} />
      </Sheet>
    </>
  );
}

function MeMenu({ page, leave, locked }: { page?: 'full' | 'static'; leave?: () => void; locked: boolean }) {
  const { me, acting, logout, chooseAccount, ensure } = useSession();
  const [open, setOpen] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [asking, setAsking] = useState(false);
  const [shouting, setShouting] = useState(false);
  const [inviting, setInviting] = useState(false);
  const loc = useLocation();
  const navigate = useNavigate();
  const chip = useRef<HTMLButtonElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const panelId = useId();
  const { save: saveMode, saving } = useSaveMode();
  const [sounds, setSoundsState] = useState(soundsOn);
  useEffect(() => setOpen(false), [loc.pathname]);
  useEffect(() => {
    if (!open) return;
    const outside = (e: Event) => !box.current?.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && (setOpen(false), chip.current?.focus());
    document.addEventListener('pointerdown', outside);
    document.addEventListener('focusin', outside);
    document.addEventListener('keydown', esc);
    return () => {
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('focusin', outside);
      document.removeEventListener('keydown', esc);
    };
  }, [open]);
  useSyncExternalStore(onSeen, seenVersion);
  const seen = me ? seenKeys(me.id) : new Set<string>();
  const asks = me?.familyAskKeys?.filter((k) => !seen.has(k)).length ?? 0;
  const speaksAnon = usePillAnon();
  if (!me) return null;
  const shown = speaksAnon === null && me.anon ? { handle: '', avatar: null, avatarUrl: null } : speaksAnon && me.anon ? me.anon : me;
  const logOut = () => {
    chip.current?.focus();
    setOpen(false);
    if (me.isGuest) return setConfirm(true);
    if (!__HUB__ && !acting) return setAsking(true);
    signOut(false);
  };
  const signOut = (forget: boolean) => {
    logout(forget).then(() => {
      if (forget) (forgetDevice(), toast(copy.header.forgotten));
      return leave ? leave() : page !== 'static' && (navigate('/'), chooseAccount());
    }, () => toast(copy.errors.generic));
  };
  const dark = (currentLook() ?? (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')) === 'dark';
  const link = (to: string, icon: 'admin' | 'profile' | 'family' | 'support', label: string, extra?: ReactNode) => (
    <Link to={to} reloadDocument={page === 'static'} replace={loc.pathname === to} viewTransition={!still()} onClick={(e) => {
      setOpen(false);
      if (!leave || e.ctrlKey || e.metaKey || e.shiftKey) return;
      e.preventDefault();
      leave();
      void dropPage().then(() => navigate(to));
    }}><MenuIcon name={icon} />{label}{extra}</Link>
  );
  const flipMode = () => {
    setOpen(false);
    chip.current?.focus();
    void saveMode(dark ? 'day' : 'night');
  };
  const signUp = () => {
    chip.current?.focus();
    setOpen(false);
    const go = () => void ensure({ title: copy.create.guestCta, accountOnly: true, next: '/me' });
    if (!leave) return go();
    leave();
    void dropPage().then(go);
  };
  return (
    <div className="pc-me-menu" ref={box}>
      { }
      {open && <div className="pc-me-scrim" aria-hidden="true" onClick={() => setOpen(false)} />}
      <button ref={chip} type="button" className="btn ghost small" aria-label={[shown.handle || copy.header.menu, me.isGuest && copy.guest.chip, 'active'].filter(Boolean).join(', ')} aria-expanded={open} aria-controls={panelId} disabled={locked} onClick={() => setOpen(!open)}>
        <Avatar emoji={shown.avatar} imageUrl={shown.avatarUrl} size={32} status="active" /> <span className="pc-me-name">{shown.handle}</span>
        {me.isGuest && <span className="pill">{copy.guest.chip}</span>}
      </button>
      <div id={panelId} className="pc-me-panel" hidden={!open}>
        { }
        <div className="pc-me-who">
          <Avatar emoji={shown.avatar} imageUrl={shown.avatarUrl} size={48} status="active" />
          <span className="pc-me-who-name">{shown.handle}</span>
          {me.isGuest && <span className="pill">{copy.guest.chip}</span>}
        </div>
        { }
        {me.isGuest && <button type="button" className="pc-signup-row" onClick={signUp}><MenuIcon name="star" />{copy.signIn.signUp}</button>}
        { }
        {me.isStaff && link('/admin', 'admin', copy.header.admin)}
        { }
        <button type="button" onClick={() => (chip.current?.focus(), setOpen(false), setShouting(true))}><MenuIcon name="shout" />{copy.shout.title}</button>
        <button type="button" onClick={() => (chip.current?.focus(), setOpen(false), setInviting(true))}><MenuIcon name="invite" />{copy.chat.invite}</button>
        {link('/me', 'profile', copy.header.profile)}
        <button type="button" onClick={flipMode} disabled={saving}><MenuIcon name={dark ? 'sun' : 'moon'} />{dark ? copy.header.dayMode : copy.header.nightMode}</button>
        { }
        <button type="button" role="switch" aria-checked={sounds} className="pc-switch-row" onClick={() => (setSounds(!sounds), setSoundsState(!sounds))}>
          <MenuIcon name="sound" />
          {copy.header.sounds}
          <span className="pc-switch" aria-hidden="true" />
        </button>
        { }
        {!__HUB__ && !me.isGuest && link('/family', 'family', copy.family.title, asks ? <NewDot words={asks === 1 ? copy.chat.oneAction : fill(copy.chat.manyActions, { n: badge(asks) })} n={asks} /> : null)}
        {!__HUB__ && link('/support', 'support', copy.support.menu)}
        <button type="button" onClick={logOut}><MenuIcon name="leave" />{copy.header.logOut}</button>
      </div>
      <GuestSignOut open={confirm} onClose={() => setConfirm(false)} />
      {!__HUB__ && (
        <LogOutSheet open={asking} onClose={() => setAsking(false)} onPick={signOut} />
      )}
      {shouting && <ShoutOutSheet onClose={() => setShouting(false)} />}
      {inviting && <InviteFriends onClose={() => setInviting(false)} />}
    </div>
  );
}

export function LogOutSheet({ open, onClose, onPick }: { open: boolean; onClose: () => void; onPick: (forget: boolean) => void }) {
  return (
    <Sheet open={open} onClose={onClose} title={copy.header.logOutTitle}>
      <p>{copy.header.logOutBody}</p>
      <button type="button" className="btn block" autoFocus onClick={() => (onClose(), onPick(false))}>{copy.header.logOut}</button>
      <button type="button" className="btn ghost block" onClick={() => (onClose(), onPick(true))}>{copy.header.logOutForget}</button>
      <button type="button" className="btn ghost block" onClick={onClose}>{copy.header.logOutCancel}</button>
      <p className="note">{copy.header.logOutNote}</p>
    </Sheet>
  );
}

export function GuestSignOut({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { me, logout, ensure } = useSession();
  const location = useLocation();
  const stars = me?.stars?.total ?? 0;
  const signUp = () => (onClose(), void ensure({ title: copy.create.guestCta, accountOnly: true, next: location.pathname + location.search }));
  const [leaving, setLeaving] = useState(false);
  const [error, setError] = useState(false);
  useEffect(() => {
    if (open) setError(false);
  }, [open]);
  const signOut = async () => {
    setLeaving(true);
    setError(false);
    try {
      await logout();
      onClose();
    } catch {
      setError(true);
    } finally {
      setLeaving(false);
    }
  };
  return (
    <Sheet open={open} onClose={onClose} title={copy.guest.signOutTitle}>
      <p>{stars ? fill(copy.guest.signOutStarsBody, { stars: stars === 1 ? copy.stars.one : fill(copy.stars.count, { n: String(stars) }) }) : copy.guest.signOutBody}</p>
      {error && <p className="msg err" role="status">{copy.errors.generic}</p>}
      {stars > 0 && <button className="btn block" onClick={signUp}>{copy.create.guestCta}</button>}
      { }
      {!stars && <button className="btn block" onClick={onClose}>{copy.guest.signOutCancel}</button>}
      <button className="btn ghost block pc-danger" onClick={() => void signOut()} disabled={leaving} aria-busy={leaving}>{copy.guest.signOutConfirm}</button>
      {stars > 0 && <button className="btn ghost block" onClick={onClose}>{copy.guest.signOutCancel}</button>}
    </Sheet>
  );
}

let roomInvites: string[] = [];
const inviteListeners = new Set<() => void>();
const onInvites = (f: () => void) => (inviteListeners.add(f), () => void inviteListeners.delete(f));
function useElsewhere(direct: SideChat[]): number {
  const { me } = useSession();
  const invites = useSyncExternalStore(onInvites, () => roomInvites);
  useSyncExternalStore(onSeen, seenVersion);
  if (__HUB__ || !me) return 0;
  const seen = seenKeys(me.id);
  return waitingElsewhere(invites.filter((k) => !seen.has(k)).length, me.familyAskKeys ?? [], direct, seen);
}

export function NoticeBar() {
  const { me } = useSession();
  const popups = usePopups();
  const [items, setItems] = useState<{ id: number; kind: string; payload: Record<string, string> }[]>([]);
  const { pathname } = useLocation();
  const onScreen = useSyncExternalStore(onShownRoom, shownRoom);
  const direct = useDirect();
  const inviting = pathname.startsWith('/invite/') || pathname.startsWith('/r/');
  const loaded = useRef(false);
  useEffect(() => {
    if (!loaded.current) return;
    roomInvites = items.flatMap((i) => (i.kind === 'invite' ? [`inv:${i.id}`] : []));
    inviteListeners.forEach((f) => f());
  }, [items]);
  useEffect(() => {
    if (me) markSeen(me.id, items.flatMap((i) => (i.kind === 'invite' && pathname === `/invite/${i.payload.code}` ? [`inv:${i.id}`] : [])));
  }, [me, items, pathname]);
  useEffect(() => {
    if (!me) return setItems([]);
    const load = () => void api.get<typeof items>('/api/notices').then((got) => ((loaded.current = true), setItems(got)), () => undefined);
    load();
    addEventListener('pc-vote-closed', load);
    addEventListener('pc-news', load);
    return () => {
      removeEventListener('pc-vote-closed', load);
      removeEventListener('pc-news', load);
    };
  }, [me, inviting]);
  const polls = usePolls(items.some((i) => i.kind === 'room_vote' || i.kind === 'family_invite'));
  useEffect(() => {
    if (!polls) return;
    api.get<typeof items>('/api/notices').then((now) => setItems((had) => had.filter((i) => (i.kind !== 'room_vote' && i.kind !== 'direct_request' && i.kind !== 'family_invite') || now.some((n) => n.id === i.id))), () => undefined);
  }, [polls]);
  const asking = (id: number) => pathname === '/family' || pathname === `/dm/-${id}` || direct.some((d) => d.familyAsk === id && pathname === `/dm/${d.id}`);
  const here = items.filter((i) => (i.kind === 'family_invite' && asking(Number(i.payload.inviteId))) || ((i.kind === 'room_vote' || i.kind === 'mention' || i.kind === 'mention_all') && pathname.startsWith('/g/') && roomId(pathname.slice(3)) === Number(i.payload.groupId)) || (i.kind === 'direct_request' && pathname === `/dm/${i.payload.chatId}`));
  const hereIds = here.map((i) => i.id).join();
  useEffect(() => {
    if (!hereIds) return;
    for (const id of hereIds.split(',')) void api.post(`/api/notices/${id}/read`).catch(() => undefined);
    setItems((had) => had.filter((i) => !hereIds.split(',').includes(String(i.id))));
  }, [hereIds]);
  const passed = items.find((i) => i.kind === 'vote_passed' && passedFits(pathname, i.payload.groupId, onScreen));
  const first = items.find((i) => copy.notices[i.kind] && !here.includes(i) && shows(i.kind, popups) && !(i.kind === 'invite' && pathname === `/invite/${i.payload.code}`));
  const text = first ? fill(copy.notices[first.kind] ?? '', first.payload) : '';
  const read = async (id = first!.id) => {
    await api.post(`/api/notices/${id}/read`).catch(() => undefined);
    setItems((had) => had.filter((i) => i.id !== id));
  };
  const removal = passed?.payload.type === 'removal';
  const words = copy.votePassed;
  const popup = passed && (
    <Sheet open noHead focusSelf title={removal ? words.removalTitle : words.title} onClose={() => void read(passed.id)}>
      <div className="pc-passed">
        <h2>{removal ? words.removalTitle : words.title}</h2>
        <p>{fill(removal ? words.removal : passed.payload.type === 'direct' ? words.direct : words.room, passed.payload)}</p>
        <button type="button" className="btn block" onClick={() => void read(passed.id)}>{removal ? words.removalButton : words.button}</button>
      </div>
    </Sheet>
  );
  if (!first) return popup || null;
  return (
    <>
    {popup}
    <div className="wrap" role="status">
      <div className="row spread pc-notice">
        {first.kind === 'room_vote' ? (
          <Link className="pc-notice-hit" to={`/g/${first.payload.groupId}`} onClick={() => void read()}>
            {copy.notices.room_vote.split('[room]').flatMap((part, n) => (n ? [<strong key={n}>{first.payload.room}</strong>, part] : [part]))}
          </Link>
        ) : first.kind === 'mention' || first.kind === 'mention_all' ? (
          <Link className="pc-notice-hit" to={`/g/${first.payload.groupId}`} state={{ jump: Number(first.payload.messageId) }} onClick={() => void read()}>{text}</Link>
        ) : (
          <span>{text}</span>
        )}
        {first.kind === 'invite' && first.payload.code && (
          <Link className="btn small" to={`/invite/${first.payload.code}`}>{copy.teen.join}</Link>
        )}
        {first.kind === 'let_in' && (
          <Link className="btn small" to={`/g/${first.payload.groupId}`} onClick={() => void read()}>{copy.notices.open}</Link>
        )}
        {first.kind === 'join_question' && (
          <Link className="btn small" to={`/g/${first.payload.groupId}`} onClick={() => void read()}>{copy.notices.answer}</Link>
        )}
        {first.kind === 'family_invite' && (
          <Link className="btn small" to={`/dm/-${first.payload.inviteId}`} onClick={() => void read()}>{copy.notices.see}</Link>
        )}
        {first.kind === 'parent_unblocked' && (
          <Link className="btn small" to="/me#me-blocked" onClick={() => void read()}>{copy.notices.see}</Link>
        )}
        {first.kind === 'direct_request' && (
          <Link className="btn small" to={`/dm/${first.payload.chatId}`} onClick={() => void read()}>{copy.notices.see}</Link>
        )}
        <button className="icon-btn" aria-label={copy.inactive.dismiss} onClick={() => void read()}>
          <span aria-hidden="true">✕</span>
        </button>
      </div>
    </div>
    </>
  );
}

let asking: Promise<GroupSummary[]> | null = null;
function fetchMine() {
  if (!asking) setTimeout(() => (asking = null));
  return (asking ??= api.get<GroupSummary[]>('/api/groups/mine'));
}

let mineCache: { id: number; list: GroupSummary[] } | null = null;
export function useMine() {
  const { me } = useSession();
  const loc = useLocation();
  const [mine, setMine] = useState<GroupSummary[] | null | 'error'>(() => (me && mineCache?.id === me.id ? mineCache.list : null));
  const [tick, setTick] = useState(0);
  const { version } = useUnreadRooms();
  const last = useRef('');
  const retrying = useRef(false);
  useEffect(() => {
    if (!me) return (mineCache = null, setMine([]));
    const key = `${me.id} ${loc.pathname} ${tick}`;
    const reorder = last.current === key;
    last.current = key;
    let on = true;
    if (!reorder && !retrying.current) setMine((m) => (m === 'error' ? null : m));
    retrying.current = false;
    fetchMine().then((m) => on && ((mineCache = { id: me.id, list: m }), setMine(m), void dropUnlisted(me.id, m)), () => on && setMine((m) => (reorder && Array.isArray(m) ? m : 'error')));
    return () => void (on = false);
  }, [me, loc.pathname, tick, version]);
  return { mine, retry: () => ((retrying.current = true), setTick((t) => t + 1)) };
}

let dms: SideChat[] = [];
let dmsShown: SideChat[] = [];
let dmsFor: number | null = null;
let dmsOk: number | null = null;
let dmsAnswered = false;
let support = { waiting: 0, more: false, pages: 1, at: undefined as string | undefined };
const SUPPORT_PAGES = 10;
const waitingWords = () => support.waiting > 0 && fill(copy.support.waiting, { n: badge(support.waiting) });
const wipeDms = () => ((dms = dmsShown = []), (support = { waiting: 0, more: false, pages: 1, at: undefined as string | undefined }), (dmsPrimed = false), (dmsAnswered = false), (dmsOk = null), dmBounce.clear());
let reqMe: number | null = null;
const reqKey = () => `pc-req-opened-${reqMe}`;
const openedReqs = (): number[] => {
  try {
    return JSON.parse(localStorage.getItem(reqKey()) ?? '[]') as number[];
  } catch {
    return [];
  }
};
export function markRequestOpened(id: number) {
  if (reqMe == null || openedReqs().includes(id)) return;
  try {
    localStorage.setItem(reqKey(), JSON.stringify([...openedReqs(), id].slice(-200)));
  } catch {
  }
  showDms();
  dmListeners.forEach((f) => f());
}
const showDms = () => {
  const opened = reqMe == null ? [] : openedReqs();
  const seen = reqMe == null ? new Set<string>() : seenKeys(reqMe);
  dmsShown = dms.map((raw) => {
    const d = withActs(raw.state !== 'incoming' ? seenAsks(raw, seen) : raw, seen);
    if (d.id === openDirect && d.unread && d.state !== 'incoming' && !(d as { asking?: boolean }).asking) return openedChat(d, seen);
    return d.state === 'incoming' && (d.familyKey ? seen.has(d.familyKey) : opened.includes(d.id)) ? { ...d, unread: false, count: undefined } : d;
  });
};
let dmsPrimed = false;
const dmBounce = bounceSet(() => dmListeners.forEach((f) => f()));
let openDirect: number | null = null;

export function bounceDirect(id: number) {
  dmBounce.start(id);
  dmListeners.forEach((f) => f());
}

export async function dropUnlisted(me: number, rooms: GroupSummary[]) {
  if (__HUB__) return;
  if (dmsOk !== me) await (dmLoading ?? pollDirect());
  if (dmsOk !== me || dmsFor !== me) return;
  const mine = [...rooms.filter((r) => r.isMember), ...dms.filter((d) => d.state === 'open')];
  await keepSaved(mine.map((c) => c.id));
}

export function useOpenDirect(id: number | null) {
  useEffect(() => {
    if (id == null) return;
    openDirect = id;
    showDms();
    dmListeners.forEach((f) => f());
    return () => void (openDirect === id && (openDirect = null));
  }, [id]);
}
const dmListeners = new Set<() => void>();
onSeen(() => (showDms(), dmListeners.forEach((f) => f())));
let dmTimer: ReturnType<typeof setTimeout> | undefined;
let dmLoading: Promise<void> | null = null;
function pollDirect(): Promise<void> {
  dmLoading ??= (async () => {
    const who = dmsFor;
    const [direct, help] = await Promise.all([
      api.get<DirectSummary[]>('/api/direct').catch(() => null),
      __HUB__ ? null : api.get<SupportAnswer>(`/api/support?pages=${support.pages}`).catch(() => null),
    ]);
    if (who !== dmsFor) return (dmLoading = null), pollDirect();
    const since = support.at;
    if (help) support = { ...support, at: help.at, waiting: help.waiting ?? 0, more: Boolean(help.more) };
    const got = direct && [...direct, ...(help ? supportRows(help, copy.support.name, copy.chat.deletedMember) : dms.filter((d) => d.support))];
    if (direct) dmsOk = who;
    const step = directStep(dms, got, dmsPrimed, dmListeners.size > 0, openDirect, since);
    dms = step.list;
    showDms();
    dmsPrimed = step.primed;
    dmsAnswered = true;
    if (step.chime) chime();
    if (step.fresh.length) (step.fresh.forEach(dmBounce.start), dispatchEvent(new Event('pc-news')));
    dmListeners.forEach((f) => f());
    clearTimeout(dmTimer);
    dmTimer = dmListeners.size ? setTimeout(() => void pollDirect(), document.hidden ? 60_000 : 15_000) : undefined;
    dmLoading = null;
  })();
  return dmLoading;
}
const askDirect = () => ((dmLoading = null), void pollDirect());
export function refreshDirect() {
  dispatchEvent(new Event('pc-direct'));
  void (dmLoading ?? Promise.resolve()).then(pollDirect);
}
export function useDirect(): SideChat[] {
  const { me } = useSession();
  const loc = useLocation();
  const [, rerender] = useState(0);
  if (dmsFor !== (me?.id ?? null)) (dmsFor = me?.id ?? null), wipeDms();
  useEffect(() => {
    if (!me) return;
    reqMe = me.id;
    const f = () => rerender((n) => n + 1);
    dmListeners.add(f);
    return () => {
      dmListeners.delete(f);
      setTimeout(() => {
        if (!dmListeners.size) wipeDms();
      });
    };
  }, [me?.id]);
  useEffect(() => {
    if (me) void pollDirect();
  }, [me?.id, loc.pathname]);
  return me ? dmsShown : [];
}

function directWords(d: SideChat) {
  const name = d.support?.name ?? nameless(d) ?? directName(d.email, d.other.handle, copy.chat.deletedMember);
  const number = d.unread ? d.count : undefined;
  const votes = votesIn([d]);
  return { name, number, news: !d.unread ? null : d.asks ? fill(copy.notices.direct_request, { name }) : d.state === 'incoming' ? fill(copy.direct.incoming, { name }) : saidNew((number ?? 0) - votes, votes).filter(Boolean).join(', ') };
}

const newWords = (n?: number) => (!n ? copy.chat.newMessages : n === 1 ? copy.chat.oneNew : fill(copy.chat.manyNew, { n: badge(n) }));

const saidNew = (msgs = 0, acts = 0) => [
  (msgs > 0 || !acts) && newWords(msgs),
  acts > 0 && (acts === 1 ? copy.chat.oneAction : fill(copy.chat.manyActions, { n: badge(acts) })),
];

const Dot = ({ n, className }: { n?: number; className?: string }) => (
  <span key={n} className={['pc-dot', n ? 'pc-count' : '', className].filter(Boolean).join(' ')} aria-hidden="true">{n ? badge(n) : null}</span>
);

const matches = (name: string, filter: string) => name.toLowerCase().includes(filter.trim().toLowerCase());

const NewDot = ({ words, n }: { words: string; n?: number }) => (
  <>
    <Dot n={n} className="pc-dm-dot" />
    <span className="visually-hidden">{words}</span>
  </>
);

export function DirectRow({ d }: { d: SideChat }) {
  const loc = useLocation();
  const { name, news, number } = directWords(d);
  return (
    <Link className="pc-mine-row" to={pathOf(d)} aria-current={loc.pathname === pathOf(d) ? 'page' : undefined}>
      <span className={bounce(dmBounce.has(d.id))}><Avatar emoji={d.other.avatar} imageUrl={d.other.avatarUrl} size={SIDE_PIC} status={d.other.status} card={d.family || d.support ? undefined : name} person={d.family || d.support ? undefined : { id: d.other.id, chat: d.id }} />{d.anon && <AnonMark />}</span> <span className={d.support ? 'pc-mine-name pc-support-name' : 'pc-mine-name'}>{d.email ? <><bdi>{name}</bdi>{d.state === 'waiting' && <span className="note">{copy.direct.waitingEmailShort}</span>}</> : name}{(d.familyAsk != null || d.messageAsks || d.parentAsks || d.checks) && <span className="note">{copy.family.chatPreview}</span>}{d.support?.preview && <span className="note">{d.support.preview}</span>}</span>
      {d.anon && <span className="visually-hidden">{copy.anon.switch}</span>}
      {news && (d.support?.admin ? <span className="pc-support-end"><span className="note pc-support-age">{age(d.lastAt)}</span><NewDot words={news} n={number} /></span> : <NewDot words={news} n={number} />)}
    </Link>
  );
}

const RailList = ({ drawer, children }: { drawer?: boolean; children: ReactNode }) => (drawer ? <div className="pc-rail-scroll">{children}</div> : <>{children}</>);


function RoomsNote({ state, retry }: { state: RoomsState; retry: () => void }) {
  const late = useGiveUp(state === 'loading');
  if (state === 'empty') return <p className="note pc-rail-pad">{copy.list.rail.empty}</p>;
  if (state === 'loading' && !late) return <Loading size={56} />;
  return (
    <div className="stack pc-rail-pad pc-fadein">
      <p className="note" role="status">{copy.list.rail.error}</p>
      <RetryButton onClick={retry} />
    </div>
  );
}

const RailHead = ({ words }: { words: string }) => <h2 className="note pc-rail-pad" style={{ paddingTop: 8 }}>{words}</h2>;

const FoldHead = ({ words, open, dot, n, acts, onClick, unread, waiting }: { words: string; open: boolean; dot: boolean; n: number; acts: number; onClick: () => void; unread?: boolean; waiting?: string | false }) => (
  <h2 className={`note pc-rail-pad pc-fold${unread ? ' pc-fold-unread' : ''}`}>
    <button type="button" aria-expanded={open} onClick={onClick}>
      {words}
      {waiting && <span className="pc-fold-wait">{waiting}</span>}
      {dot && <NewDot words={saidNew(n, acts).filter(Boolean).join(', ')} n={n + acts} />}
      <span className="pc-fold-chevron" aria-hidden="true"><ExpandIcon size={16} stroke={3} /></span>
    </button>
  </h2>
);

export interface SharedSearch { q: string; setQ: (q: string) => void }

export function Rail({ currentId, drawer, bare, onPick, onShut, search, inputRef }: { currentId?: number; drawer?: boolean; bare?: boolean; onPick?: () => void; onShut?: () => void; search?: SharedSearch; inputRef?: Ref<HTMLInputElement> }) {
  const { me } = useSession();
  const teams = __HUB__ ? useContext(HubHead)?.teams : undefined;
  const loc = useLocation();
  const { mine, retry } = useMine();
  const direct = useDirect();
  const [ownQ, setOwnQ] = useState('');
  const [shut, setShut] = useState(() => !drawer && panelShut(RAIL_SHUT));
  const nav = useRef<HTMLElement>(null);
  const toggled = useRef<string | null>(null);
  useEffect(() => {
    const at = toggled.current;
    if (!at) return;
    toggled.current = null;
    (shut ? column.current : nav.current)?.querySelector<HTMLElement>(at)?.focus();
  }, [shut]);
  const column = useRef<HTMLDivElement>(null);
  const shutRail = (next: boolean, focus = next ? '.pc-rail-open' : '.pc-rail-close') => {
    toggled.current = focus;
    keepShut(RAIL_SHUT, next);
    if (next) (search ? search.setQ : setOwnQ)('');
    setShut(next);
  };
  const q = search ? search.q : ownQ;
  const searchId = useId();
  const { unreadAt, counts, actions } = useUnreadRooms();
  const votes = votesIn(direct);
  const msgs = __HUB__ ? 0 : unreadTotal(mine, unreadAt, counts, direct) - votes, acts = unreadTotal(mine, unreadAt, new Map(), [], actions) + votes;
  const label = search ? copy.list.search : copy.list.rail.search;
  const chats = direct.filter((d) => matches(directWords(d).name, q));
  const newest = newestUnread(unreadAt, direct);
  const folds = useFolds(me?.id ?? null, newest);
  const searching = q.trim() !== '';
  const toggle = (group: Group, open: boolean) => {
    if (me && !searching) saveFolds(me.id, { ...folds, [group]: !open ? undefined : group === 'unread' ? newest : true });
  };
  const box = (
    <div className="pc-search" role="search">
      <label htmlFor={searchId} className="visually-hidden">{label}</label>
      <input id={searchId} ref={inputRef} type="search" enterKeyHint="search" autoCapitalize="none" autoCorrect="off" spellCheck={false} placeholder={label} value={q} onChange={(e) => (search ? search.setQ : setOwnQ)(e.target.value)} />
    </div>
  );
  const [more, setMore] = useState<{ rooms?: boolean; contacts?: boolean }>({});
  const rows = me ? capRows(sideList(mine, unreadAt, chats, (g) => matches(g.name, q), searching ? {} : folds, teams), more, (x) => ('room' in x ? x.room.id === currentId : loc.pathname === pathOf(x.chat)), searching || Boolean(teams)) : [];
  if (shut) return (
    <div ref={column} className="pc-rail-col">
      <LeftBar currentId={currentId} search={search} bare={bare} onOpen={(toSearch) => shutRail(false, toSearch ? 'input[type=search]' : undefined)} />
    </div>
  );
  return (
    <nav ref={nav} className={drawer ? 'pc-rail pc-rail-drawer' : 'pc-rail'} aria-label={copy.list.rail.mine} onClick={(e) => (e.target as Element).closest('a') && onPick?.()}>
      <>
      { }
      {drawer ? (
        <div className="pc-sheet-head">
          {box}
          <button type="button" className="icon-btn pc-drawer-close" aria-label="Close" aria-expanded="true" onClick={onShut ?? onPick}><span className="pc-x-menu" aria-hidden="true"><ExpandIcon /></span><span className="pc-x-cross" aria-hidden="true">✕</span></button>
        </div>
      ) : (
        <div className="pc-rail-head">
          {box}
          <button type="button" className="icon-btn pc-rail-close" aria-label="Close" aria-expanded="true" onClick={() => shutRail(true)}><span aria-hidden="true">✕</span></button>
        </div>
      )}
      <RailList drawer={drawer}>
      { }
      {!bare && !(rows[0] && 'head' in rows[0]) && <span className="pc-rail-line" aria-hidden="true" />}
      {bare ? null : me ? (
        rows.flatMap((x, i) => {
          const item = 'head' in x ? <FoldHead key={x.head} words={groupWords(x.head, teams)} open={x.open} dot={x.head === 'unread' && !x.open} n={msgs} acts={acts} unread={x.head === 'unread'} waiting={x.head === 'support' && waitingWords()} onClick={() => toggle(x.head, x.open)} />
          : 'more' in x ? <button key={`more-${x.more}`} type="button" className="pc-mine-row pc-rail-more" aria-expanded={x.expanded} aria-label={x.expanded ? undefined : fill(copy.list.rail.showAll, { n: x.total })} onClick={() => setMore((m) => ({ ...m, [x.more]: !x.expanded }))}><span className="pc-avatar pc-rail-more-n" aria-hidden="true">{x.expanded ? <ExpandIcon size={16} stroke={3} /> : `+${badge(x.hidden)}`}</span><span className="pc-mine-name">{x.expanded ? copy.list.rail.showLess : copy.list.rail.showAllRow}</span></button>
          : 'state' in x ? (__HUB__ ? null : <RoomsNote key="note" state={x.state} retry={retry} />)
          : 'chat' in x ? <DirectRow key={`d${x.chat.id}`} d={x.chat} />
          : (
            <Link key={`r${x.room.id}`} className={x.room.joinAgain ? 'pc-mine-row gone' : 'pc-mine-row'} to={`/g/${x.room.id}`} aria-current={x.room.id === currentId ? 'page' : undefined}>
              <RoomIcon g={x.room} size={SIDE_PIC} /> <span className="pc-mine-name"><span className="pc-gone-name">{x.room.name}</span>{x.room.joinAgain && <span className="note">{goneWords(x.room)}</span>}</span>
              {x.room.muted && <><MenuIcon name="mute" /><span className="visually-hidden">{copy.direct.muted}</span></>}
              {x.room.anon && <span className="visually-hidden">{copy.anon.switch}</span>}
              {x.unread && <NewDot words={saidNew(counts.get(x.room.id), actions.get(x.room.id)).filter(Boolean).join(', ')} n={(counts.get(x.room.id) ?? 0) + (actions.get(x.room.id) ?? 0)} />}
            </Link>
          );
          const next = rows[i + 1];
          const ends = support.more && support.pages < SUPPORT_PAGES && !(next && 'chat' in next) && ('head' in x ? x.head === 'support' && x.open : 'chat' in x && x.chat.support?.admin && !x.chat.unread);
          return !ends ? [item] : [item, <button key="more-support" type="button" className="btn ghost small" onClick={() => ((support = { ...support, pages: support.pages + 1 }), refreshDirect())}>{copy.list.showMore}</button>];
        })
      ) : (
        <>
          <RailHead words={copy.list.rail.mine} />
          <p className="note pc-rail-pad">{copy.list.rail.signedOut}</p>
        </>
      )}
      {!__HUB__ && !bare && me && !dmsAnswered && mine !== null && <Loading size={56} again={askDirect} />}
      {drawer && Array.isArray(mine) && <span className="visually-hidden" role="status">{mine.find((g) => g.id === currentId)?.name}</span>}
      {drawer && !__HUB__ && <a href={apiUrl('/about')}>{copy.app.about}</a>}
      {drawer && !__HUB__ && (!me || PUBLIC_PAGE.test(loc.pathname) || loc.pathname.endsWith('.html')) && <a href={apiUrl('/guides')}>{copy.app.guides}</a>}
      {!bare && !__HUB__ && <Link to="/create" state={{ background: loc }} className="btn small">{copy.list.rail.create}</Link>}
      </RailList>
      {__ADS__ && !bare && <SideAd />}
      </>
    </nav>
  );
}

export function useHeldEmailInvite() {
  const { me, acting, loading, termsAsk } = useSession();
  const navigate = useNavigate();
  const [ask, setAsk] = useState<{ token: string; name: string } | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (loading || !me || me.isGuest || acting || termsAsk) return;
    const token = takeHeld(localStorage);
    if (!token) return;
    api.post<{ sender: { handle: string }; room?: unknown }>(DOORS.card, { token }).then(async (r) => {
      if (!r.room) return setAsk({ token, name: r.sender.handle });
      try {
        navigate(afterAccept(await api.post<{ code?: string; groupId?: number }>(DOORS.accept, { token })));
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) navigate('/e');
        else toast(copy.errors.generic);
      }
    }, () => undefined);
  }, [loading, me?.id, me?.isGuest, acting, termsAsk]);
  const accept = async () => {
    if (!ask) return;
    setBusy(true);
    try {
      const r = await api.post<{ id: number }>(DOORS.accept, { token: ask.token });
      setAsk(null);
      navigate(`/dm/${r.id}`);
    } catch {
      setAsk(null);
      toast(copy.errors.generic);
    } finally {
      setBusy(false);
    }
  };
  return ask && me && !acting ? (
    <Sheet open onClose={busy ? () => undefined : () => setAsk(null)} closeDisabled={busy} title={fill(copy.direct.confirmTitle, { name: ask.name })}>
      <div className="stack">
        <p className="note"><bdi>{fill(copy.direct.confirmLine, { handle: me.handle })}</bdi></p>
        <button className="btn block" disabled={busy} aria-busy={busy} onClick={() => void accept()}>{copy.direct.accept}</button>
        <button className="btn ghost block" disabled={busy} onClick={() => setAsk(null)}>{copy.direct.confirmNotNow}</button>
      </div>
    </Sheet>
  ) : null;
}

export function useToastOnAuthReturn() {
  const { ensure, loading } = useSession();
  useEffect(() => {
    const p = new URLSearchParams(location.search);
    if (p.get('auth') === 'matched') toast(copy.signIn.matched);
  }, []);
  useEffect(() => {
    if (loading) return;
    const p = new URLSearchParams(location.search);
    const auth = p.get('auth');
    if (auth !== 'terms_required' && auth !== 'age_required') return;
    const next = p.get('next') ?? '/';
    const resume = p.get('resume');
    history.replaceState(null, '', location.pathname);
    void (async () => {
      if (!resume) return void ensure({ title: copy.signIn.heading, next });
      await ensure({ title: copy.signIn.heading, ageOnly: true });
      const r = await api.get<{ accepted: boolean; ageBand: string | null }>('/api/me').catch(() => null);
      if (r?.accepted && r.ageBand && /^[a-z]+$/.test(resume)) {
        markLeaving();
        void startProvider(resume, next);
      }
    })();
  }, [loading, ensure]);
}
