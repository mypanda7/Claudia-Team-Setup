
let dropping: Promise<void> | null = null;
let released = false;
const marked = () => Boolean((history.state as { pcPage?: boolean } | null)?.pcPage);

export function pushPage() {
  released = false;
  const push = () => {
    if (!marked()) history.pushState({ ...(history.state as object | null), pcPage: true }, '');
  };
  if (dropping) void dropping.then(push);
  else push();
}

export function releasePage() {
  released = true;
  queueMicrotask(() => released && void dropPage());
}

export function dropPage(): Promise<void> {
  if (dropping) return dropping;
  if (!marked()) return Promise.resolve();
  return (dropping = new Promise((resolve) => {
    const done = () => {
      removeEventListener('popstate', done);
      clearTimeout(late);
      dropping = null;
      resolve();
    };
    const late = setTimeout(done, 1000);
    addEventListener('popstate', done);
    history.back();
  }));
}

export function onPageBack(back: () => void) {
  const pop = () => {
    if (!dropping && !marked()) back();
  };
  addEventListener('popstate', pop);
  return () => removeEventListener('popstate', pop);
}
