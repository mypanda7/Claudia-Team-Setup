// Self-check for the request page: `node phone.check.mjs` prints "request page ok", or one FAIL line for each case that broke.
// A fake door with the contract's answers and proofs; each load runs phone.js afresh against the same kept store.
import assert from 'node:assert/strict';
import { createHash, createHmac, randomBytes, webcrypto } from 'node:crypto';
import { readFileSync, readdirSync } from 'node:fs';

const file = (name) => readFileSync(new URL(name, import.meta.url));
const html = file('phone.html').toString();
const hmac = (key, text) => createHmac('sha256', key).update(text).digest('hex');
const VIEWS = {
  open: ['Private space 🐼', 'Want in? Ask, and the owner says yes or no.', 'Ask to join'],
  closed: ['Private space 🐼', "This space isn't adding devices right now."],
  waiting: ['Asked!', 'Hang tight while the owner takes a look.', 'This request runs out in a few minutes.'],
  in: ["You're in! 🎉"],
  no: ['Not this time.'],
  out: ['That request ran out.', 'Ask again'],
  full: ['Lots of requests right now. Try again in a bit.'],
  down: ["Can't reach this space right now. Try again later."],
};
const section = (id) => html.match(new RegExp(`<section id="${id}" hidden>([^]*?)</section>`))[1];

/** One browser and one door. `door.state` is what a proved request gets, `door.ask` what a new one gets. */
function world() {
  const w = { kept: new Map(), marks: new Map(), asks: [], calls: [], bad: [], reloads: 0, noStore: false, now: Date.now() };
  const door = (w.door = { open: true, ask: 'waiting', state: 'waiting', login: 'ok', offline: false, shared: undefined, id: undefined });
  w.fetch = async (path, { method, headers: h, body } = {}) => {
    w.calls.push(path);
    if (door.offline) throw new TypeError('offline');
    const json = (status, value, more) => new Response(JSON.stringify(value), { status, headers: more });
    if (method !== 'POST' || h['Content-Type'] !== 'application/json') w.bad.push('not a JSON POST: ' + path);
    if (path === '/api/phone/ask') {
      const got = JSON.parse(body);
      if (Object.keys(got).join() !== 'browser,secret' || !/^[0-9a-f]{32}$/.test(got.browser) || !/^[0-9a-f]{64}$/.test(got.secret)) w.bad.push('ask body');
      w.asks.push(got);
      if (door.ask !== 'waiting') return json(200, { state: door.ask });
      Object.assign(door, { id: randomBytes(8).toString('hex'), shared: Buffer.from(got.secret, 'hex') });
      return json(200, { state: 'waiting', id: door.id });
    }
    if (body) w.bad.push('a body on ' + path);
    const id = h['X-Hub-Phone'];
    const right = id === door.id && door.shared && Math.abs(w.now / 1000 - Number(h['X-Hub-Time'])) < 2 && /^[0-9a-f]{32}$/.test(h['X-Hub-Nonce'])
      && h['X-Hub-Phone-Proof'] === hmac(door.shared, `team-hub|m||POST|${path}|${h['X-Hub-Time']}|${h['X-Hub-Nonce']}|${id}`);
    if (path === '/api/phone/state') return json(200, { state: !id ? (door.open ? 'open' : 'closed') : right ? door.state : 'out' });
    assert.equal(path, '/api/phone/login');
    if (door.login === 'busy') return json(500, {});
    if (door.login === 'edge') return new Response('<html>', { status: 403 }); // something in front of the door, not the door
    if (!right || door.login === 'refuse') return ((door.state = 'out'), new Response('not found', { status: 404 }));
    const text = JSON.stringify({ pair: randomBytes(8).toString('hex'), seal: randomBytes(32).toString('hex') });
    const own = door.login === 'badproof' ? randomBytes(32) : door.shared;
    const proof = hmac(own, `team-hub|r||${h['X-Hub-Nonce']}|${createHash('sha256').update(text).digest('hex')}`);
    return new Response(text, { status: 200, headers: door.login === 'noproof' ? {} : { 'X-Hub-Body-Proof': proof } });
  };
  return w;
}

/** One load of the page. */
function load(w) {
  const page = { timers: [], hears: [], hidden: false, focus: undefined };
  const make = (id) => {
    const h1 = { focus: () => (page.focus = id) };
    const el = { id, hidden: true, querySelector: () => h1 };
    if (section(id).includes('<button')) {
      const attrs = new Map();
      el.button = { attrs, setAttribute: (k, v) => attrs.set(k, v), removeAttribute: (k) => attrs.delete(k), addEventListener: (_, f) => (el.button.click = () => f({ currentTarget: el.button })) };
    }
    return el;
  };
  const views = Object.keys(VIEWS).map(make);
  const document = {
    get hidden() { return page.hidden; },
    get activeElement() { return page.active ?? null; },
    getElementById: (id) => views.find((v) => v.id === id),
    querySelectorAll: (what) => (what === 'section' ? views : what === 'button' ? views.flatMap((v) => v.button ?? []) : assert.fail(what)),
    addEventListener: (what, f) => what === 'visibilitychange' && page.hears.push(f),
  };
  const indexedDB = {
    open(name, version) {
      assert.deepEqual([name, version], ['team-hub', 1]);
      const req = {};
      setImmediate(() => {
        if (w.noStore) return req.onerror();
        const tx = {};
        const store = {
          get: (k) => ({ result: w.kept.get(k) }),
          put: (v, k) => (w.kept.set(k, v), { result: k }),
          delete: (k) => (w.kept.delete(k), {}),
        };
        req.result = { close() {}, transaction: (s, mode) => (assert.equal(s, 'device'), assert.match(mode, /^read(only|write)$/), setImmediate(() => tx.oncomplete()), Object.assign(tx, { objectStore: () => store })) };
        req.onsuccess();
      });
      return req;
    },
  };
  const env = {
    document, indexedDB, fetch: w.fetch, crypto: webcrypto,
    sessionStorage: { getItem: (k) => w.marks.get(k) ?? null, setItem: (k, v) => void w.marks.set(k, String(v)) },
    location: { reload: () => void w.reloads++ },
    setTimeout: (f, ms) => page.timers.push({ f, ms }), clearTimeout: (n) => n && (page.timers[n - 1].f = undefined),
    Date: { now: () => w.now },
  };
  new Function(...Object.keys(env), file('phone.js').toString())(...Object.values(env));
  page.view = () => views.filter((v) => !v.hidden).map((v) => v.id).join();
  page.button = (id) => views.find((v) => v.id === id).button;
  page.press = (id) => ((page.active = page.button(id)), page.button(id).click());
  page.waits = () => page.timers.filter((t) => t.f).map((t) => t.ms);
  page.tick = () => { for (const t of page.timers) { const f = t.f; t.f = undefined; f?.(); } };
  page.seen = async (view) => {
    await until(() => page.view() === view, () => `"${view}" never showed, on screen: "${page.view()}"`);
    await rest();
  };
  return page;
}
const rest = () => new Promise((done) => setTimeout(done, 25)); // for what must NOT happen after a screen shows
async function until(yes, why) {
  for (let n = 0; n < 200; n++) {
    if (yes()) return;
    await new Promise((done) => setTimeout(done, 5));
  }
  assert.fail(why());
}
/** A phone that asked and waits. */
async function waiting(w) {
  const page = load(w);
  await page.seen('open');
  page.press('open');
  await page.seen('waiting');
  return page;
}
/** A phone that got in, and its page that reloaded. */
async function inside(w) {
  const page = await waiting(w);
  w.door.state = 'in';
  page.tick();
  await page.seen('in');
  page.tick();
  await until(() => w.reloads === 1, () => `reloads: ${w.reloads}`);
  await rest();
}

const cases = {
  async 'ask, waiting, in, kept, one reload'() {
    const w = world();
    const page = await waiting(w);
    assert.equal(page.focus, 'waiting', 'the pressed button went away, so the heading has the focus');
    assert.deepEqual(page.waits(), [3000]);
    page.tick();
    await until(() => page.waits().length === 1, () => 'it stopped asking');
    assert.equal(page.view(), 'waiting');
    w.door.state = 'in';
    page.tick();
    await page.seen('in');
    const me = w.kept.get('me');
    assert.deepEqual(Object.keys(me), ['id', 'key']);
    assert.equal(me.id, w.door.id);
    assert.equal(me.key.extractable, false);
    assert.deepEqual([me.key.algorithm.name, me.key.algorithm.hash.name, me.key.usages.join()], ['HMAC', 'SHA-256', 'sign']);
    assert.equal(w.kept.has('ask'), false);
    page.tick();
    await until(() => w.reloads === 1, () => 'it never reloaded');
    await rest();
    assert.equal(w.reloads, 1);
    assert.equal(w.calls.filter((c) => c.endsWith('login')).length, 1);
    for (const kept of w.kept.values()) assert.ok(!JSON.stringify(kept).includes(w.asks[0].secret), 'the secret itself is not kept');
  },
  async 'closed: no button, and nothing is asked'() {
    const w = world();
    w.door.open = false;
    const page = load(w);
    await page.seen('closed');
    assert.equal(page.button('closed'), undefined);
    assert.deepEqual([w.calls.join(), w.asks.length, page.waits().length, w.kept.size], ['/api/phone/state', 0, 0, 0]);
  },
  async 'no and blocked show the same line'() {
    const w = world();
    const page = await waiting(w);
    w.door.state = 'no';
    page.tick();
    await page.seen('no');
    assert.deepEqual([page.waits().length, w.kept.has('ask')], [0, false]);
    const blocked = world();
    blocked.door.ask = 'no';
    const other = load(blocked);
    await other.seen('open');
    other.press('open');
    await other.seen('no');
  },
  async 'ran out shows Ask again, with a new secret from the same browser'() {
    const w = world();
    const page = await waiting(w);
    w.door.state = 'out';
    page.tick();
    await page.seen('out');
    assert.deepEqual([page.waits().length, w.kept.has('ask')], [0, false]);
    w.door.state = 'waiting';
    page.press('out');
    await page.seen('waiting');
    assert.equal(w.asks[0].browser, w.asks[1].browser);
    assert.notEqual(w.asks[0].secret, w.asks[1].secret);
  },
  async 'a sign-in answer with a wrong proof, or none, is not used'() {
    for (const login of ['badproof', 'noproof']) {
      const w = world();
      const page = await waiting(w);
      Object.assign(w.door, { state: 'in', login });
      page.tick();
      await page.seen('in');
      page.tick();
      await page.seen('down');
      assert.deepEqual([w.reloads, w.kept.has('me')], [0, true], login);
    }
  },
  async 'a kept phone signs in and reloads'() {
    const w = world();
    await inside(w);
    w.now += 60_000;
    load(w);
    await until(() => w.reloads === 2, () => 'it did not sign in again');
  },
  async 'the page back right after a reload does not reload again'() {
    const w = world();
    await inside(w);
    const page = load(w);
    await page.seen('down');
    assert.deepEqual([w.reloads, w.kept.has('me')], [1, true]);
  },
  async 'a refused sign-in drops the phone and shows Start'() {
    const w = world();
    await inside(w);
    w.door.login = 'refuse';
    const page = load(w);
    await page.seen('open');
    assert.deepEqual([w.reloads, w.kept.has('me')], [1, false]);
  },
  async 'a sign-in that failed on the way keeps the phone'() {
    for (const broken of [{ login: 'busy' }, { login: 'edge' }, { offline: true }]) {
      const w = world();
      await inside(w);
      Object.assign(w.door, broken);
      const page = load(w);
      await page.seen('down');
      assert.deepEqual([w.reloads, w.kept.has('me')], [1, true], JSON.stringify(broken));
    }
  },
  async 'a reload while waiting goes on with the same request'() {
    const w = world();
    await waiting(w);
    const page = load(w);
    await page.seen('waiting');
    assert.deepEqual([w.asks.length, page.waits().join()], [1, '3000']);
  },
  async 'a hidden page asks nothing, and at once when seen again'() {
    const w = world();
    const page = await waiting(w);
    page.hidden = true;
    page.tick();
    await rest();
    assert.equal(w.calls.length, 2);
    page.hidden = false;
    page.hears.forEach((f) => f());
    page.hears.forEach((f) => f());
    await until(() => page.waits().length === 1, () => 'it did not ask again');
    assert.equal(w.calls.length, 3);
  },
  async 'a poll that fails says so and goes on'() {
    const w = world();
    const page = await waiting(w);
    w.door.offline = true;
    page.tick();
    await page.seen('down');
    assert.equal(w.kept.has('ask'), true);
    w.door.offline = false;
    page.tick();
    await page.seen('waiting');
  },
  async 'too many, and a door out of reach'() {
    const w = world();
    w.door.ask = 'full';
    const page = load(w);
    await page.seen('open');
    page.press('open');
    await page.seen('full');
    w.door.offline = true;
    await load(w).seen('down');
  },
  async 'two presses ask once, and the button is busy meanwhile'() {
    const w = world();
    const page = load(w);
    await page.seen('open');
    page.press('open');
    page.press('open');
    assert.equal(page.button('open').attrs.get('aria-busy'), 'true');
    await page.seen('waiting');
    assert.equal(w.asks.length, 1);
    assert.equal(page.button('open').attrs.size, 0);
  },
  async 'a browser that keeps nothing never asks'() {
    const w = world();
    const page = load(w);
    await page.seen('open');
    w.noStore = true;
    page.press('open');
    await page.seen('down');
    assert.equal(w.asks.length, 0);
  },
  'the words, and nothing inline'() {
    assert.equal(html.match(/<title>(.*)<\/title>/)[1], 'Private space');
    assert.equal(html.match(/<section/g).length, Object.keys(VIEWS).length);
    for (const [id, words] of Object.entries(VIEWS)) assert.deepEqual([...section(id).matchAll(/>([^<\n]+)</g)].map((m) => m[1]), words, id);
    assert.doesNotMatch(html, /<style|style=|<script(?! src="\/phone\.js" defer><\/script>)|\son[a-z]+=|https?:/);
  },
  'no product, project, role or session name in any file'() {
    // cut in two here, so that this file passes its own search
    const names = 'clau+dia|anthro+pic|team+-hub|team +hub|desi+gner|deve+loper|archi+tect|audi+tor|dev+ops|exe+cutor|qa eng+ineer|tech le+ad|secu+rity|busi+ness|ana+lyst|man+ager|adv+isor|resea+rcher|optimi+zation|coun+cil|leg+al|mar+shal'
      .replaceAll('+', '').split('|');
    for (const name of readdirSync(new URL('.', import.meta.url))) {
      let text = file(name).toString('latin1').toLowerCase();
      // the kept store's name and the first word of every signed text are the contract's, and only the script may hold them
      if (/\.m?js$/.test(name)) text = text.replace(/['`]team[-]hub['|]/g, '');
      for (const word of names) assert.ok(!text.includes(word), `"${word}" in ${name}`);
    }
  },
};

let failed = 0;
for (const [name, run] of Object.entries(cases)) {
  try {
    await run();
    if (process.argv.includes('-v')) console.log('ok ' + name);
  } catch (e) {
    failed++;
    console.log(`FAIL ${name}: ${e.name}: ${String(e.message).replace(/\s+/g, ' ').slice(0, 160)}`);
  }
}
if (failed) process.exitCode = 1;
else console.log(`request page ok: ${Object.keys(cases).length} cases`);
