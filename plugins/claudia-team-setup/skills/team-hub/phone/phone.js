// The page a phone sees until the owner lets it in: it asks, waits, keeps its key and signs in. The door's side is a script of its own.
const POLL = 3000;
const AGAIN = 30_000; // back here this soon after a reload: the door's cookie did not hold, and one more would go round for ever
const buttons = [...document.querySelectorAll('button')];

const hex = (bytes) => Array.from(new Uint8Array(bytes), (b) => b.toString(16).padStart(2, '0')).join('');
const random = (n) => hex(crypto.getRandomValues(new Uint8Array(n)));
const utf8 = (text) => new TextEncoder().encode(text);
const sign = async (key, text) => hex(await crypto.subtle.sign('HMAC', key, utf8(text)));
/** Not extractable: it signs, and its bytes can never be read back. */
const keyOf = (secret) =>
  crypto.subtle.importKey('raw', Uint8Array.from(secret.match(/../g), (h) => parseInt(h, 16)), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);

/** One transaction on what this browser keeps: `browser` (its random id), `ask` (the open request), `me` (once in), the last two as {id, key}. */
const kept = (mode, act) =>
  new Promise((done, fail) => {
    const open = indexedDB.open('team-hub', 1);
    open.onupgradeneeded = () => open.result.createObjectStore('device');
    open.onerror = () => fail(open.error);
    open.onsuccess = () => {
      const tx = open.result.transaction('device', mode);
      const req = act(tx.objectStore('device'));
      tx.oncomplete = () => (open.result.close(), done(req.result));
      tx.onabort = () => (open.result.close(), fail(tx.error));
    };
  });
const get = (name) => kept('readonly', (s) => s.get(name));
const put = (name, value) => kept('readwrite', (s) => s.put(value, name));
const drop = (name) => kept('readwrite', (s) => s.delete(name));

function show(view) {
  const pressed = buttons.includes(document.activeElement);
  for (const s of document.querySelectorAll('section')) s.hidden = s.id !== view;
  if (pressed) document.getElementById(view).querySelector('h1').focus(); // its button is gone from the screen
}

/** One POST, signed when `who` is given. `proved`: the answer is signed with the same key, over its exact bytes. */
async function post(path, who, body) {
  const headers = { 'Content-Type': 'application/json' };
  const nonce = random(16);
  if (who) {
    const time = String(Math.floor(Date.now() / 1000));
    const proof = await sign(who.key, `team-hub|m||POST|${path}|${time}|${nonce}|${who.id}`);
    Object.assign(headers, { 'X-Hub-Phone': who.id, 'X-Hub-Time': time, 'X-Hub-Nonce': nonce, 'X-Hub-Phone-Proof': proof });
  }
  const res = await fetch(path, { method: 'POST', headers, body, cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(15_000) });
  const got = await res.arrayBuffer();
  const proved = async () =>
    res.headers.get('X-Hub-Body-Proof') === (await sign(who.key, `team-hub|r||${nonce}|${hex(await crypto.subtle.digest('SHA-256', got))}`));
  return { status: res.status, proved, said: () => JSON.parse(new TextDecoder().decode(got)) };
}

async function state(who, known) {
  const answer = await post('/api/phone/state', who);
  const now = answer.status === 200 && answer.said().state;
  if (!known.includes(now)) throw new Error('no answer');
  return now;
}
const start = async () => show(await state(undefined, ['open', 'closed']));

let asked; // the request that waits: {id, key}
let timer;
let polling = false;
async function poll() {
  clearTimeout(timer);
  if (!asked || polling || document.hidden) return;
  polling = true;
  try {
    const now = await state(asked, ['waiting', 'in', 'no', 'out', 'closed']);
    if (now === 'in') {
      const me = asked;
      await kept('readwrite', (s) => (s.delete('ask'), s.put(me, 'me')));
      asked = undefined;
      show('in');
      await new Promise((done) => setTimeout(done, 1000)); // long enough to read
      await enter(me);
    } else {
      if (now === 'no' || now === 'out') {
        await drop('ask');
        asked = undefined;
      }
      show(now);
    }
  } catch {
    show('down');
  } finally {
    polling = false;
    if (asked) timer = setTimeout(poll, POLL);
  }
}

async function enter(me) {
  const answer = await post('/api/phone/login', me);
  // a refusal has no proof behind it and may come from something in front of the door: the key goes only when the door says `out` too
  if (answer.status !== 200 && (await state(me, ['in', 'out'])) === 'out') {
    await drop('me');
    return start();
  }
  if (answer.status !== 200 || !(await answer.proved())) throw new Error('not signed in');
  if (Date.now() - Number(sessionStorage.getItem('entered')) < AGAIN) throw new Error('no cookie');
  sessionStorage.setItem('entered', Date.now());
  location.reload(); // the door's cookie is set: the same address now gives the real page
}

let asking = false;
async function ask({ currentTarget: button }) {
  if (asking) return;
  asking = true;
  button.setAttribute('aria-busy', 'true');
  try {
    let browser = await get('browser');
    if (!browser) await put('browser', (browser = random(16)));
    const secret = random(32);
    const answer = await post('/api/phone/ask', undefined, JSON.stringify({ browser, secret }));
    const { state: now, id } = answer.status === 200 ? answer.said() : {};
    if (!['waiting', 'closed', 'no', 'full'].includes(now)) throw new Error('no answer');
    if (now === 'waiting') {
      const mine = { id, key: await keyOf(secret) };
      await put('ask', mine);
      asked = mine;
      timer = setTimeout(poll, POLL);
    }
    show(now);
  } catch {
    show('down');
  } finally {
    asking = false;
    button.removeAttribute('aria-busy');
  }
}

for (const b of buttons) b.addEventListener('click', ask);
document.addEventListener('visibilitychange', poll);
(async () => {
  try {
    const me = await get('me');
    if (me) return await enter(me);
    asked = await get('ask');
    await (asked ? poll() : start());
  } catch {
    show('down');
  }
})();
