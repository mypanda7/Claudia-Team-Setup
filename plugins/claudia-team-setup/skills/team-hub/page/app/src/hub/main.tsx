import { StrictMode, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Route, Routes, useLocation, useNavigate, useParams } from 'react-router';
import '@fontsource/inter/400.css';
import '@fontsource/inter/500.css';
import '@fontsource/inter/600.css';
import '@fontsource/inter/800.css';
import '../styles/tokens.css';
import '../styles/controls.css';
import '../styles/hover.css';
import '../lib/longHover';
import '../styles/base.css';
import '../styles/motion.css';
import '../lib/motion';
import { door, downWords, forgetBanner, hubPost, hubSigned, remembered, signIn } from './link';
import { notices } from './notices';
import { HowToConfirm } from './Confirm';
import { ToastHost } from '../components/ui';
import { ChatFrame, ChatLayout } from '../features/chat/ChatLayout';
import '../features/entry/entry.css';
import { DirectScreen } from '../features/direct/DirectScreen';
import { AppHeader, HubHead, Rail } from '../features/entry/Shell';
import { copy } from '../copy';
import { APP_BASE } from '../lib/api';
import { SessionContext } from '../lib/sessionContext';
import { applyMode, storedMode } from '../lib/theme';
import { chatAt } from './api';
import { session } from './session';
import { teams } from './teams';
import { Home } from './Home';
import { HubNav, HubPage, usePage } from './HubNav';
import { Empty, Line, Profile, Strips } from './Line';
import { CardHover } from './CardHover';
import { CardPanel } from './CardPanel';
import { PreviewPanel } from './Preview';
import { RoomMembers } from './RoomMembers';
import { Notify } from './Notify';
import { PandaMenu, PhonePush } from './Switches';
import { PhoneNews, Trusted } from './Trusted';
import { Under } from './Under';
import { FromOther, Unpaired, useFootBoxes, useWindows } from './Windows';
import claudia from './claudia.svg?inline';
import claudiaSmall from './claudia-small.svg?inline';
import './hub.css';
import './conversation.css';

applyMode(storedMode());
copy.app.name = 'Claudia';
copy.app.title = 'Claudia';
copy.list.rail.rooms = 'Rooms';
copy.chat.deleteBody = "It's removed from this chat for good. A session that already got it keeps it.";
copy.chat.reconnecting = "Can't reach Claudia. Statuses are out of date.";
try {
  if (!localStorage.getItem('hub-sounds-free')) {
    localStorage.removeItem('pc-sounds');
    localStorage.setItem('hub-sounds-free', '1');
  }
} catch {
}
const line = (chatId: number) => <Line chatId={chatId} />;
const strips = (chatId: number) => <Strips chatId={chatId} />;
const empty = (chatId: number) => <Empty chatId={chatId} />;
const profile = (chatId: number, who: { avatar: string | null; name: string }) => <Profile chatId={chatId} {...who} />;

const off = () => document.documentElement.hasAttribute('data-hub-off');
const hold = (e: Event) => (e.preventDefault(), e.stopPropagation());
document.addEventListener('submit', (e) => void (off() && (e.target as Element).matches('.pc-composer') && hold(e)), true);
document.addEventListener('keydown', (e) => void (off() && e.key === 'Enter' && !e.shiftKey && (e.target as Element).id === 'composer' && hold(e)), true);

notices.onMark = (name) => void hubPost('/api/notices', { key: name }).catch(() => {});
const pullNotices = () => hubSigned<{ seen: string[] }>('/api/notices').then((r) => notices.adopt(r.seen), () => {});

function Dm() {
  const place = Number(useParams().id);
  const name = (useLocation().state as { name?: string } | null)?.name;
  const navigate = useNavigate();
  const moved = place >= 1 && place <= 100;
  useEffect(() => {
    if (!moved) return;
    let here = true;
    const go = (id: number | null) => void (here && navigate(id ? `/dm/${id}` : '/', { replace: true }));
    void chatAt(place, name).then(go, () => go(null));
    return () => void (here = false);
  }, [moved, place, name, navigate]);
  return moved ? null : <DirectScreen />;
}

function Remembered() {
  const [now, setNow] = useState<'new'>();
  useEffect(() => {
    const read = () => void pullNotices().then(remembered).then((v) => (v && notices.seen('remembered') ? (setNow(undefined), void forgetBanner()) : setNow(v)));
    read();
    addEventListener('pc-hub-remembered', read);
    return () => removeEventListener('pc-hub-remembered', read);
  }, []);
  if (!now) return null;
  return (
    <div className="pc-banner row spread wrap-row" role="status">
      <span>This browser is remembered. Remove it any time in Chat windows.</span>
      <button type="button" className="btn ghost small" onClick={() => (notices.mark('remembered'), setNow(undefined), void forgetBanner())}>OK</button>
    </div>
  );
}

function Hub() {
  const at = usePage();
  const boxes = useFootBoxes();
  const windows = useWindows(boxes);
  const [, redraw] = useState(0);
  useEffect(() => {
    const again = () => redraw((n) => n + 1);
    addEventListener('pc-hub-restarted', again);
    return () => removeEventListener('pc-hub-restarted', again);
  }, []);
  const { pathname, hash } = useLocation();
  const navigate = useNavigate();
  const before = useRef('/');
  const from = useRef('/');
  if (at !== 'trusted') {
    from.current = pathname + hash;
    if (at !== 'chat') before.current = `/${hash}`;
    else if (pathname === '/') before.current = '/';
  }
  return (
    <HubHead.Provider value={{ nav: <HubNav at={at} />, pill: <PandaMenu />, side: true, line, strips, empty, profile, teams }}>
      <Remembered />
      <Unpaired />
      <HowToConfirm />
      {pathname.startsWith('/dm/') && <RoomMembers key={pathname} id={Number(pathname.slice(4))} onClose={() => navigate(before.current)} />}
      {at === 'chat' ? (
        <Routes>
          <Route element={<ChatLayout />}>
            <Route path="/" element={<ChatFrame kind="pc-panel-off"><Home /></ChatFrame>} />
            <Route path="/dm/:id" element={<Dm />} />
          </Route>
        </Routes>
      ) : at === 'trusted' ? (
        <>
          <AppHeader />
          <div className="pc-layout">
            <Rail />
            <main className="wrap pc-list-main" id="main"><Trusted back={from.current} /></main>
          </div>
        </>
      ) : (
        <HubPage at={at} />
      )}
      {windows.line}
      {windows.sheets}
      <FromOther onOpen={windows.show} />
      <Under />
      <CardPanel />
      <PreviewPanel />
      <CardHover />
      <Notify />
      <PhoneNews />
      {door() === 'phone' && <PhonePush />}
    </HubHead.Provider>
  );
}

const app = (
  <SessionContext.Provider value={session}>
    <BrowserRouter basename={APP_BASE}>
      <Hub />
      <ToastHost />
    </BrowserRouter>
  </SessionContext.Provider>
);

document.documentElement.style.setProperty('--claudia', `url("${claudia}")`);
document.documentElement.style.setProperty('--claudia-small', `url("${claudiaSmall}")`);
document.querySelector<HTMLLinkElement>('link[rel=icon]')!.href = claudiaSmall;
const root = createRoot(document.getElementById('root')!);
void signIn().then((state) =>
  root.render(
    <StrictMode>
      {state === 'ok' ? app : <p role="alert">{downWords("Can't reach Claudia. Statuses are out of date.")}</p>}
    </StrictMode>,
  ),
);
