import { useEffect, useRef } from 'react';
import { useLocation } from 'react-router';
import { AppHeader, Rail } from '../features/entry/Shell';
import { Board } from './Board';
import { Community } from './Community';
import { Sales } from './Sales';
import { Settings } from './Settings';

const pages = { tech: 'Tech Team', sales: 'Sales Team', community: 'Community' } as const;
export type Page = 'chat' | 'settings' | keyof typeof pages;

export function pageOf(hash: string): Page {
  const at = hash.slice(1);
  const named = at === 'sales-dashboard' ? 'sales' : at === 'community-dashboard' ? 'community' : at;
  return named === 'tech' || named === 'sales' || named === 'community' || named === 'settings' ? named : 'chat';
}

export function usePage(): Page {
  const { hash } = useLocation();
  const page = pageOf(hash);
  const first = useRef(true);
  useEffect(() => {
    if (first.current) return void (first.current = false);
    const h = document.querySelector<HTMLElement>('main h1, .pc-chat-header h1') ?? document.getElementById('main');
    if (!h) return;
    if (!h.hasAttribute('tabindex')) h.tabIndex = -1;
    h.focus();
  }, [page]);
  return page;
}

export function HubNav({ at }: { at: Page }) {
  return (
    <nav aria-label="Main" className="pc-hub-nav">
      {(Object.keys(pages) as (keyof typeof pages)[]).map((p) => (
        <a key={p} className="pc-top-about" href={`#${p}`} aria-current={p === at ? 'page' : undefined}>
          {pages[p]}
        </a>
      ))}
    </nav>
  );
}

export function HubPage({ at }: { at: keyof typeof pages | 'settings' }) {
  return (
    <>
      <AppHeader />
      <div className="pc-layout">
        <Rail />
        <main className="wrap pc-list-main" id="main">
          { }
          {at === 'settings' ? <Settings /> : at === 'sales' ? (
            <>
              <h1 className="visually-hidden">{pages[at]}</h1>
              <Sales />
            </>
          ) : at === 'community' ? (
            <>
              <h1 className="visually-hidden">{pages[at]}</h1>
              <Community />
            </>
          ) : (
            <>
              <h1 className="visually-hidden">{pages[at]}</h1>
              <Board />
            </>
          )}
        </main>
      </div>
    </>
  );
}
