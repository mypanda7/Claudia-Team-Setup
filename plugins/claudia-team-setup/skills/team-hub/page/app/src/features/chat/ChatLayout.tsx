import { createContext, useContext, useLayoutEffect, useState, type ReactNode } from 'react';
import { Outlet } from 'react-router';
import { AppHeader, Rail } from '../entry/Shell';
import { BesideChat } from '../ads/BesideChat';

interface Frame { kind: string; currentId?: number; room?: boolean }

const Claim = createContext<(frame: Frame | null) => void>(() => undefined);

export function ChatLayout() {
  const [frame, setFrame] = useState<Frame | null>(null);
  return (
    <Claim.Provider value={setFrame}>
      <BesideChat.Provider value={frame !== null}>
      <div className={frame ? `pc-chat-layout ${frame.kind}` : undefined} style={frame ? undefined : { display: 'contents' }}>
        {frame && <AppHeader currentId={frame.currentId} room={frame.room} />}
        {frame && <Rail currentId={frame.currentId} />}
        <Outlet />
      </div>
      </BesideChat.Provider>
    </Claim.Provider>
  );
}

export function ChatFrame({ kind = '', currentId, room, children }: { kind?: string; currentId?: number; room?: boolean; children: ReactNode }) {
  const claim = useContext(Claim);
  useLayoutEffect(() => {
    claim({ kind, currentId, room });
    return () => claim(null);
  }, [claim, kind, currentId, room]);
  return <>{children}</>;
}
