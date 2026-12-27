// Keeps this folder's app/ and shared/ equal to the parts of the source app that Claudia's page runs, cleaned.
// Those two folders are written only here; Claudia's own files go in overlay/. Source files are read from the source
// repo's last commit only, never its working tree; installed packages (node_modules) are the one thing taken as it is.
//   node sync.mjs --from <source repo> [--map f] [--words f] [--to dir] [--take-source]
//   node sync.mjs --check --words f [--to dir]
//   node sync.mjs --install-hook --from <source repo>
//   node sync.mjs --selftest [--from <source repo>]
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, rmSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { homedir, tmpdir, userInfo } from 'node:os';
import { dirname, extname, isAbsolute, join, relative, resolve } from 'node:path';
import { parseArgs } from 'node:util';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const MIRROR = ['app', 'shared'];
const EXTRA = ['app/scripts/check-mobile.mjs']; // build.mjs runs it, so it is not in the module graph
const WATCHED = ['app/package.json', 'app/vite.config.ts', 'app/scripts/build-hub.mjs']; // the overlay does their job
const JS = /\.(ts|tsx|js|mjs|jsx)$/;

class Stop extends Error {}
const stop = (why) => { throw new Stop(why); };
const sha = (data) => createHash('sha256').update(data).digest('hex');
const posix = (p) => p.replaceAll('\\', '/');
const read = (file) => (existsSync(file) ? readFileSync(file) : null);
const walk = (root, sub = '') =>
  existsSync(join(root, sub))
    ? readdirSync(join(root, sub), { withFileTypes: true }).flatMap((e) => {
        const rel = sub ? `${sub}/${e.name}` : e.name;
        return e.isDirectory() ? (e.name === 'node_modules' ? [] : walk(root, rel)) : [rel];
      })
    : [];
const gitEnv = Object.fromEntries(Object.entries(process.env).filter(([k]) => !k.startsWith('GIT_'))); // a hook sets GIT_*
const git = (dir, ...args) => execFileSync('git', ['-C', dir, ...args], { encoding: 'utf8', env: gitEnv }).trim();

// --- cleaning -----------------------------------------------------------------------------------------------------

export const wordList = (text) => text.split(/\r?\n/).map((l) => l.trim()).filter((l) => l && !l.startsWith('#'));

export function replacer(words, map) {
  const lower = Object.fromEntries(Object.entries(map).map(([k, v]) => [k.toLowerCase(), v]));
  const missing = words.filter((w) => !(w.toLowerCase() in lower)).length;
  if (missing) stop(`${missing} line(s) of the words file have no entry in the map`);
  const keys = Object.keys(lower).sort((a, b) => b.length - a.length);
  if (!keys.length) return (text) => text;
  const re = new RegExp(keys.map((k) => k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'gi');
  return (text) =>
    text.replace(re, (hit) => {
      const to = lower[hit.toLowerCase()];
      if (hit === hit.toLowerCase()) return to.toLowerCase();
      return hit === hit.toUpperCase() ? to.toUpperCase() : to;
    });
}

const KEEP = /^\/\s*<reference|@vite-ignore|[#@]__PURE__|@__NO_SIDE_EFFECTS__/;

// Removes [start, end) ranges. A line that held only a comment goes with it; code is never reformatted.
function cut(text, ranges) {
  let out = '';
  let at = 0;
  for (const { start, end } of ranges) {
    let a = start;
    let b = end;
    while (a > at && (text[a - 1] === ' ' || text[a - 1] === '\t')) a--;
    const startsLine = a === 0 || text[a - 1] === '\n';
    const eol = /^[ \t]*(\r?\n|$)/.exec(text.slice(b, b + 200));
    let filler = text.slice(start, end).replace(/[^\n]/g, '') || ' ';
    if (eol && startsLine) { b += eol[0].length; filler = ''; }
    else if (eol && filler === ' ') filler = '';
    else a = start;
    out += text.slice(at, a) + filler;
    at = b;
  }
  return out + text.slice(at);
}

export function strip(rel, text, parseSync) {
  if (JS.test(rel)) {
    const { comments, errors } = parseSync(rel, text);
    if (errors.length) stop(`cannot parse ${rel}`);
    return cut(text, comments.filter((c) => !KEEP.test(c.value)));
  }
  const pattern = rel.endsWith('.css') ? /\/\*[\s\S]*?\*\//g : /\.(html|svg)$/.test(rel) ? /<!--[\s\S]*?-->/g : null;
  if (!pattern) return text;
  return cut(text, [...text.matchAll(pattern)].map((m) => ({ start: m.index, end: m.index + m[0].length })));
}

export function stubFor(rel, source, exports) {
  const bad = exports.filter((n) => !/^[A-Za-z_$][\w$]*$/.test(n));
  if (bad.length) stop(`cannot make a stand-in for ${rel}`);
  const css = [...source.matchAll(/^import\s+(['"][^'"]+\.css['"]);?/gm)].map((m) => `import ${m[1]};`);
  const names = [...exports].sort().map((n) => (n === 'default' ? 'export default undefined;' : `export const ${n} = undefined;`));
  return [...css, ...(names.length ? names : ['export {};'])].join('\n') + '\n';
}

// --- the check ------------------------------------------------------------------------------------------------------

// Written so that this file does not contain what it looks for.
const RULES = [
  ['owner mark', /owner,\s20/i],
  ['design path', /design\//i],
  ['handoff path', /[.]handoff/i],
  ['drive path', /(?<![\w\\])[CD]:[\\/]/i],
  ['email', /[\w.%+-]+@(?!(?:[\w-]+\.)*example\.com\b)(?:[\w-]+\.)+[a-z]{2,}\b/i],
  // XML namespace names are identifiers that an SVG cannot do without, not hosts anything calls.
  ['outside address', /https?:\/\/(?!(?:[\w-]+\.)*example\.com(?![\w.-])|www\.w3\.org\/(?:2000\/svg|1999\/xlink|1999\/xhtml)(?![\w/-]))[\w-]+\.[\w.-]+/i],
];

// Package metadata links that the overlay's lock file cannot do without.
// These whole hosts, in that file only (owner, 2026-12-27, card 723).
const LOCK_HOSTS = /https?:\/\/(?:registry\.npmjs\.org|opencollective\.com|github\.com|tidelift\.com)(?=[\/?#"]|$)/g;

function userNames() {
  const names = [userInfo().username, userInfo().username.replace(/\s+/g, '')];
  for (const key of ['user.name', 'user.email']) {
    try { names.push(execFileSync('git', ['config', '--global', key], { encoding: 'utf8' }).trim().split('@')[0]); } catch { /* not set */ }
  }
  return [...new Set(names.filter((n) => n.length >= 4).map((n) => n.toLowerCase()))];
}

// Returns "file: rule" lines; never the matched text. sync.mjs itself is held to the words and names only.
export function findHits(files, words, names = userNames()) {
  const hits = [];
  const lows = words.map((w) => w.toLowerCase());
  for (const [rel, data] of files) {
    const text = data.toString('latin1').toLowerCase() + '\n' + data.toString('utf8').toLowerCase();
    const path = rel.toLowerCase();
    if (lows.some((w) => text.includes(w) || path.includes(w))) hits.push(`${rel}: private word`);
    if (names.some((n) => text.includes(n))) hits.push(`${rel}: user or email name`);
    if (rel === 'sync.mjs' || /\.(mp3|woff2?|png)$/.test(rel)) continue;
    const source = data.toString('utf8');
    for (const [name, re] of RULES) {
      const seen = name === 'outside address' && rel === 'overlay/package-lock.json' ? source.replace(LOCK_HOSTS, ' ') : source;
      if (re.test(seen)) hits.push(`${rel}: ${name}`);
    }
  }
  return hits;
}

const pageFiles = (page) => walk(page).map((rel) => [rel, readFileSync(join(page, rel))]);

// --- writing ----------------------------------------------------------------------------------------------------------

export function apply(page, desired, manifest, takeSource) {
  const known = manifest?.files ?? {};
  const existing = MIRROR.flatMap((d) => walk(page, d));
  const edited = existing.filter((rel) => {
    const now = readFileSync(join(page, rel));
    return sha(now) !== known[rel]?.clean && !(desired.has(rel) && now.equals(desired.get(rel)));
  });
  if (edited.length && !takeSource) stop(`edited in the copy (Claudia-only changes go in overlay/; --take-source overwrites):\n  ${edited.join('\n  ')}`);
  const added = [...desired.keys()].filter((rel) => !(rel in known));
  const dropped = existing.filter((rel) => !desired.has(rel));
  const changed = [...desired].filter(([rel, data]) => !read(join(page, rel))?.equals(data)).map(([rel]) => rel);
  for (const rel of changed) {
    mkdirSync(dirname(join(page, rel)), { recursive: true });
    writeFileSync(join(page, rel), desired.get(rel));
  }
  for (const rel of dropped) rmSync(join(page, rel));
  return { added, dropped, changed };
}

// --- committed files only ---------------------------------------------------------------------------------------

// Checks app/ and shared/ of one commit out into a new temp folder, through a throwaway index.
export function snapshot(from, commit) {
  const dir = realpathSync.native(mkdtempSync(join(tmpdir(), 'claudia-head-')));
  const env = { ...gitEnv, GIT_INDEX_FILE: join(dir, '.index') };
  const run = (args, input) => execFileSync('git', ['-C', from, '-c', 'core.autocrlf=false', '-c', 'core.eol=lf', ...args], { encoding: 'utf8', env, input, maxBuffer: 1 << 26 });
  run(['read-tree', commit]);
  run(['checkout-index', '-z', '--stdin', `--prefix=${posix(dir)}/`], run(['ls-files', '-z', '--full-name', '--', ...MIRROR.map((d) => `:(top)${d}`)]));
  rmSync(env.GIT_INDEX_FILE);
  return dir;
}

// The snapshot borrows the installed packages. Returns the clean-up, which takes the links away before the files.
function borrowPackages(dir, from) {
  const links = ['node_modules', 'app/node_modules'].filter((p) => existsSync(join(from, p)) && !existsSync(join(dir, p)));
  for (const p of links) symlinkSync(join(from, p), join(dir, p), 'junction');
  return () => {
    for (const p of links) unlinkSync(join(dir, p));
    rmSync(dir, { recursive: true, force: true });
  };
}

// --- the build graph ----------------------------------------------------------------------------------------------

async function toolchain(from) {
  const req = createRequire(join(from, 'app/package.json'));
  const viteFile = req.resolve('vite');
  const utils = createRequire(viteFile).resolve('rolldown/utils');
  return { vite: await import(pathToFileURL(viteFile)), parseSync: (await import(pathToFileURL(utils))).parseSync };
}

async function hubGraph(vite, from, stubs) {
  const root = posix(from);
  const rel = (id) => {
    const file = posix(id.split('?')[0]);
    if (id.startsWith('\0') || !isAbsolute(file)) return null;
    if (file.includes('/node_modules/')) return null;
    if (!file.toLowerCase().startsWith(`${root.toLowerCase()}/`)) stop(`the build loads a file outside the source repo: ${file.split('/').pop()}`);
    const out = file.slice(root.length + 1);
    if (!MIRROR.some((d) => out.startsWith(`${d}/`))) stop(`the build loads a file outside app/ and shared/: ${out}`);
    return out;
  };
  const pkg = (id) => /.*\/node_modules\/((?:@[^/]+\/)?[^/?]+)/.exec(posix(id))?.[1];
  const mods = new Map();
  const out = new Map();
  const mod = (name) => mods.get(name) ?? mods.set(name, { length: 0, rendered: new Set(), exports: new Set(), packages: new Set(), id: '' }).get(name);
  const lister = {
    name: 'claudia-lister',
    buildEnd() {
      for (const id of this.getModuleIds()) {
        const name = rel(id);
        if (!name) continue;
        const info = this.getModuleInfo(id);
        const m = mod(name);
        m.id = id;
        for (const e of info.exports ?? []) m.exports.add(e);
        for (const i of [...info.importedIds, ...info.dynamicallyImportedIds]) if (pkg(i)) m.packages.add(pkg(i));
      }
    },
    generateBundle(_options, bundle) {
      for (const item of Object.values(bundle)) {
        // html names the hashed bundle, so only what it points at is compared.
        if (item.type !== 'chunk') {
          if (!item.fileName.endsWith('.html')) out.set(item.fileName, sha(item.source));
          continue;
        }
        for (const [id, info] of Object.entries(item.modules)) {
          const name = rel(id);
          if (info.code) out.set(`module ${name ?? id}`, sha(info.code));
          if (!name) continue;
          mod(name).length += info.renderedLength;
          for (const e of info.renderedExports) mod(name).rendered.add(e);
        }
      }
    },
  };
  // The shared package's installed link points into the working tree and its built files are not committed: the
  // committed source answers for it.
  const shared = JSON.parse(readFileSync(join(from, 'shared/package.json'), 'utf8')).name;
  const stand = {
    name: 'claudia-stand-in',
    enforce: 'pre',
    resolveId: (source) => (source === shared ? posix(join(from, 'shared/src/index.ts')) : null),
    load: (id) => (stubs.size && rel(id) && stubs.get(rel(id))) || null,
  };
  const temp = mkdtempSync(join(tmpdir(), 'claudia-sync-'));
  const before = { HUB_OUT: process.env.HUB_OUT, HUB_PROJECT: process.env.HUB_PROJECT };
  try {
    Object.assign(process.env, { HUB_OUT: join(temp, 'out'), HUB_PROJECT: 'sync' });
    await vite.build({
      root: join(from, 'app'), configFile: join(from, 'app/vite.config.ts'), configLoader: 'native', cacheDir: join(temp, 'cache'),
      mode: 'hub', logLevel: 'error', build: { write: false },
      plugins: [stand, lister], worker: { plugins: () => [stand, lister] },
    });
  } finally {
    for (const [k, v] of Object.entries(before)) if (v === undefined) delete process.env[k]; else process.env[k] = v;
    rmSync(temp, { recursive: true, force: true });
  }
  return { mods, out };
}

const sameOutput = (a, b) => a.size === b.size && [...a].every(([k, v]) => b.get(k) === v);

// The files the page runs; files the build strips to nothing get an empty stand-in, proven by a build in which every
// module's code, the styles and the assets come out identical (the order of modules inside the bundle may move).
// Both builds read the overlay's files in place of the ones they replace, so what only the original pulled in is not
// part of the set.
async function componentSet(vite, from, replaced) {
  const own = new Map([...replaced].map((name) => [name, readFileSync(join(here, 'overlay', name), 'utf8')]));
  const full = await hubGraph(vite, from, own);
  const stubs = new Map();
  for (const [name, m] of full.mods) {
    if (JS.test(name) && !replaced.has(name) && !m.length && !m.rendered.size) {
      stubs.set(name, stubFor(name, readFileSync(join(from, name), 'utf8'), [...m.exports]));
    }
  }
  const trimmed = await hubGraph(vite, from, new Map([...own, ...stubs]));
  if (!sameOutput(full.out, trimmed.out)) {
    const guilty = [];
    for (const [name, stub] of stubs) if (!sameOutput(full.out, (await hubGraph(vite, from, new Map([...own, [name, stub]]))).out)) guilty.push(name);
    stop(`no empty stand-in possible, the build output changes: ${guilty.join(', ') || 'only in combination'}`);
  }
  return { trimmed, stubs };
}

// --- the sync -----------------------------------------------------------------------------------------------------

function pluginVersion(page) {
  const places = [join(page, '../../..'), join(here, '../../..'), join(homedir(), '.claude/plugins/marketplaces/claudia-team-setup/plugins/claudia-team-setup')];
  for (const dir of places) {
    const file = read(join(dir, '.claude-plugin/plugin.json'));
    if (file) return JSON.parse(file).version;
  }
  return null;
}

async function sync({ from, map, words, page, takeSource, writeList, quiet }) {
  from = resolve(from);
  const list = wordList(readFileSync(words, 'utf8'));
  const swap = replacer(list, JSON.parse(readFileSync(map, 'utf8')));
  const overlay = walk(join(here, 'overlay'));
  const replaced = new Set(overlay.filter((rel) => MIRROR.some((d) => rel.startsWith(`${d}/`))));
  const allowed = JSON.parse(readFileSync(join(here, 'overlay/package.json'), 'utf8')).dependencies;
  const { vite, parseSync } = await toolchain(from);
  const commit = git(from, 'rev-parse', 'HEAD');
  const head = snapshot(from, commit);
  const release = borrowPackages(head, from);
  try {
    await mirror({ head, commit, list, swap, overlay, replaced, allowed, vite, parseSync, page, takeSource, writeList, quiet });
  } finally {
    release();
  }
}

// `head` holds the committed files; nothing below reads the source repo's working tree.
async function mirror({ head, commit, list, swap, overlay, replaced, allowed, vite, parseSync, page, takeSource, writeList, quiet }) {
  const { trimmed, stubs } = await componentSet(vite, head, replaced);

  const names = [...new Set([...trimmed.mods.keys(), ...EXTRA])].filter((rel) => !replaced.has(rel)).sort();
  const unknown = [...new Set(names.flatMap((rel) => (stubs.has(rel) ? [] : [...(trimmed.mods.get(rel)?.packages ?? [])])))].filter((p) => !(p in allowed));
  if (unknown.length) stop(`package(s) not in overlay/package.json: ${unknown.join(', ')}`);

  const desired = new Map();
  const files = {};
  for (const rel of names) {
    const source = readFileSync(join(head, rel));
    let data = source;
    if (!/\.(mp3|woff2?|png)$/.test(rel)) {
      const text = stubs.get(rel) ?? source.toString('utf8');
      if (rel.endsWith('.css') && /@import|url\(\s*['"]?(?!['"]?(?:#|%23|data:))/.test(strip(rel, text, parseSync))) stop(`${rel} pulls in a file through CSS, which the sync does not follow`);
      data = Buffer.from(swap(strip(rel, text, parseSync)), 'utf8');
    }
    desired.set(rel, data);
    files[rel] = { source: sha(source), clean: sha(data), ...(stubs.has(rel) && { stub: true }) };
  }

  const manifestFile = join(page, 'sync-manifest.json');
  const old = read(manifestFile) && JSON.parse(read(manifestFile));
  const watched = Object.fromEntries([...replaced, ...WATCHED].filter((r) => existsSync(join(head, r))).map((r) => [r, sha(readFileSync(join(head, r)))]));
  const manifest = { sourceCommit: commit, pluginVersion: pluginVersion(page), watched, files };
  const listing = names.join('\n') + '\n';
  const own = [['sync.mjs', readFileSync(join(here, 'sync.mjs'))], ...overlay.map((r) => [`overlay/${r}`, readFileSync(join(here, 'overlay', r))])];
  const hits = findHits([...desired, ...own, ['sync-manifest.json', Buffer.from(JSON.stringify(manifest))], ['FILES.txt', Buffer.from(listing)]], list);
  if (hits.length) stop(`the check refused, nothing written:\n  ${hits.join('\n  ')}`);

  const done = apply(page, desired, old, takeSource);
  if (!existsSync(page) || realpathSync.native(page) !== realpathSync.native(here)) {
    for (const [rel, data] of own) {
      mkdirSync(dirname(join(page, rel)), { recursive: true });
      writeFileSync(join(page, rel), data);
    }
  }
  for (const rel of Object.keys(watched)) if (old && old.watched?.[rel] !== watched[rel]) console.log(`review overlay: ${rel}`);
  if (old && !done.changed.length && !done.dropped.length) return console.log('no changes');
  writeFileSync(manifestFile, JSON.stringify(manifest, null, 1) + '\n');
  writeFileSync(join(page, 'FILES.txt'), listing);

  const rows = names.map((rel) => `${rel}  ${/\.(mp3|woff2?|png)$/.test(rel) ? `${desired.get(rel).length} bytes` : `${desired.get(rel).toString('utf8').split('\n').length - 1} lines`}${stubs.has(rel) ? '  stubbed' : ''}`);
  if (writeList) writeFileSync(join(page, '..', 'component-list.txt'), rows.join('\n') + '\n'); // for reading, not part of the page
  if (!quiet) console.log(rows.join('\n')); // the hook's lines end up in a commit's output
  for (const rel of done.added) if (old) console.log(`new: ${rel}`);
  for (const rel of done.dropped) console.log(`dropped: ${rel}`);
  const stubbed = names.filter((r) => stubs.has(r));
  console.log(`carried: ${names.length - stubbed.length}`);
  console.log(`stubbed: ${stubbed.length} (${stubbed.join(', ')})`);
  console.log('carried whole: none unused');
  console.log(`replaced by overlay: ${[...replaced].join(', ')}`);
  console.log(`written: ${done.changed.length}, dropped: ${done.dropped.length}`);
}

// --- the git hook ---------------------------------------------------------------------------------------------------

const MARK = '# claudia-page-sync';

function installHook(from) {
  const hook = resolve(from, git(from, 'rev-parse', '--git-path', 'hooks'), 'post-commit');
  if (existsSync(hook) && !readFileSync(hook, 'utf8').includes(MARK)) stop(`another post-commit hook is there, left alone: ${hook}`);
  const arg = (p) => `'${posix(p).replaceAll("'", "'\\''")}'`;
  mkdirSync(dirname(hook), { recursive: true });
  writeFileSync(hook, `#!/bin/sh\n${MARK}\nnode ${arg(join(here, 'sync.mjs'))} --hook --from ${arg(resolve(from))}\nexit 0\n`); // a sync that stops never reads as a failed commit
  chmodSync(hook, 0o755);
  console.log(`hook installed: ${hook}`);
}

// Commits this folder when the sync changed it, and says so in one line; a sync that changed nothing prints nothing.
function commitPage(from, page) {
  git(page, 'add', '-A', '--', '.');
  if (!git(page, 'status', '--porcelain', '--', '.')) return;
  // The last commit's author, never this machine's own identity: the repo may be public.
  const [name, email] = git(page, 'log', '-1', '--format=%an%n%ae').split('\n');
  git(page, '-c', `user.name=${name}`, '-c', `user.email=${email}`, 'commit', '-m', `Claudia page: update from source ${git(from, 'rev-parse', '--short', 'HEAD')}`, '--', '.');
  console.log('page sync committed: a push candidate that carries the page needs a new audit and a new dry run');
}

// After a source commit: sync when it touched something used, then commit only this folder, locally.
async function hookRun(options) {
  const { from, page } = options;
  // Work copies share this hook, but the sync reads `from`: a commit made anywhere else is not its business.
  const gitDir = (dir) => realpathSync.native(git(dir, 'rev-parse', '--absolute-git-dir'));
  if (gitDir(process.cwd()) !== gitDir(from)) return;
  const failed = join(from, '.handoff', 'claudia-sync-failed.txt');
  const old = JSON.parse(read(join(page, 'sync-manifest.json')) ?? '{}');
  const used = new Set([...Object.keys(old.files ?? {}), ...Object.keys(old.watched ?? {})]);
  const changed = git(from, 'diff-tree', '--no-commit-id', '--name-only', '-r', '--root', 'HEAD').split('\n');
  if (!existsSync(failed) && !changed.some((f) => used.has(f))) return;
  try {
    for (const k of Object.keys(process.env)) if (k.startsWith('GIT_')) delete process.env[k];
    await sync(options);
    commitPage(from, page);
    rmSync(failed, { force: true });
  } catch (error) {
    mkdirSync(dirname(failed), { recursive: true });
    writeFileSync(failed, `${error.message}\n`);
    throw error;
  }
}

// --- self-test ------------------------------------------------------------------------------------------------------

async function selftest(from) {
  const swap = replacer(['Zorp', 'zorp.test'], { Zorp: 'Claudia', 'zorp.test': 'example.com' });
  assert.equal(swap('zorp.test Zorp ZORP useZorpMenu'), 'example.com Claudia CLAUDIA useClaudiaMenu');
  assert.throws(() => replacer(['Other'], {}), Stop);

  const { parseSync } = await toolchain(resolve(from)).catch(() => stop('--selftest needs the source repo: --from <path>'));
  const code = '/// <reference types="x" />\n// gone\nconst a = <p>{/* gone */}//kept</p>; // gone\nimport(/* @vite-ignore */ a);\n/* @__PURE__ */ f("/* kept */");\n';
  assert.equal(strip('a.tsx', code, parseSync), '/// <reference types="x" />\nconst a = <p>{ }//kept</p>;\nimport(/* @vite-ignore */ a);\n/* @__PURE__ */ f("/* kept */");\n');
  assert.equal(strip('a.css', '/* x */\na { b: c } /* y */\n', parseSync), 'a { b: c }\n');

  assert.equal(stubFor('a.tsx', "import './a.css';\nexport function B() {}\n", ['default', 'B']), "import './a.css';\nexport const B = undefined;\nexport default undefined;\n");

  assert.deepEqual(findHits([['app/a.ts', Buffer.from('a zOrP b')]], ['Zorp'], []), ['app/a.ts: private word']);
  assert.equal(findHits([['app/a.ts', Buffer.from('http://www.w3.org/2000/svg https://example.com/x x@example.com')]], [], []).length, 0);
  assert.equal(findHits([['app/a.ts', Buffer.from('https://other.net a@other.net')]], [], []).length, 2);
  const outside = (rel, text) => findHits([[rel, Buffer.from(text)]], [], []).includes(`${rel}: outside address`);
  const lock = 'overlay/package-lock.json';
  for (const host of ['registry.npmjs.org', 'opencollective.com', 'github.com', 'tidelift.com']) {
    const url = `"https://${host}/x"`;
    assert.equal(outside(lock, url), false, `${host} in the lock file`);
    for (const rel of ['app/a.ts', `app/${lock}`]) assert.equal(outside(rel, url), true, `${host} in ${rel}`);
    for (const bad of [`${host}.other.net/`, `${host}@other.net/`, `${host}:8080/`, `${host}munity/`, `not${host}/`, `x.${host}/`]) {
      assert.equal(outside(lock, `"https://${bad}"`), true, bad);
    }
  }
  assert.equal(outside(lock, '"https://other.net/x"'), true);
  assert.equal(outside(lock, '"https://github.com/x" "https://other.net/x"'), true);
  assert.equal(outside(lock, '"https://github.com/https://other.net/x"'), true);

  const repo = mkdtempSync(join(tmpdir(), 'claudia-repo-'));
  try {
    mkdirSync(join(repo, 'app'));
    writeFileSync(join(repo, 'app/a.ts'), 'committed');
    git(repo, 'init', '-q');
    git(repo, 'add', '-A');
    git(repo, '-c', 'user.name=t', '-c', 'user.email=t@example.com', 'commit', '-q', '-m', 'one');
    writeFileSync(join(repo, 'app/a.ts'), 'uncommitted');
    git(repo, 'add', 'app/a.ts'); // staged is not committed either
    writeFileSync(join(repo, 'app/new.ts'), 'untracked');
    const head = snapshot(repo, git(repo, 'rev-parse', 'HEAD'));
    assert.deepEqual([walk(head), readFileSync(join(head, 'app/a.ts'), 'utf8')], [['app/a.ts'], 'committed']);
    rmSync(head, { recursive: true, force: true });
  } finally {
    rmSync(repo, { recursive: true, force: true });
  }

  const home = mkdtempSync(join(tmpdir(), 'claudia-commit-'));
  const printed = [];
  const realLog = console.log;
  try {
    mkdirSync(join(home, 'page'));
    writeFileSync(join(home, 'page/a.txt'), '1');
    git(home, 'init', '-q');
    git(home, 'add', '-A');
    git(home, '-c', 'user.name=t', '-c', 'user.email=t@example.com', 'commit', '-q', '-m', 'one');
    console.log = (line) => printed.push(line);
    commitPage(home, join(home, 'page')); // nothing changed: no commit, no line
    writeFileSync(join(home, 'page/a.txt'), '2');
    commitPage(home, join(home, 'page'));
    commitPage(home, join(home, 'page')); // the change is committed now: no second line
  } finally {
    console.log = realLog;
    const count = git(home, 'rev-list', '--count', 'HEAD');
    rmSync(home, { recursive: true, force: true });
    assert.equal(count, '2');
  }
  assert.deepEqual(printed, ['page sync committed: a push candidate that carries the page needs a new audit and a new dry run']);

  // Work copies share the hooks folder: only a commit in the source folder itself syncs.
  const base = realpathSync.native(mkdtempSync(join(tmpdir(), 'claudia-hook-')));
  const cwd = process.cwd();
  try {
    const main = join(base, 'main');
    const copy = join(base, 'copy');
    const options = { from: main, page: join(base, 'page') };
    const failed = join(main, '.handoff', 'claudia-sync-failed.txt');
    mkdirSync(join(main, 'app'), { recursive: true });
    mkdirSync(options.page);
    writeFileSync(join(options.page, 'sync-manifest.json'), '{"files":{"app/a.ts":{}}}');
    writeFileSync(join(main, 'app/a.ts'), 'used');
    git(main, 'init', '-q');
    git(main, 'add', '-A');
    git(main, '-c', 'user.name=t', '-c', 'user.email=t@example.com', 'commit', '-q', '-m', 'one');
    git(main, 'worktree', 'add', '-q', '--detach', copy);
    process.chdir(copy);
    await hookRun(options);
    assert.equal(existsSync(failed), false, 'a commit in a work copy started a sync');
    process.chdir(join(main, 'app'));
    await assert.rejects(hookRun(options)); // the source folder still syncs; this one has nothing to build
    assert.equal(existsSync(failed), true);
  } finally {
    process.chdir(cwd);
    rmSync(base, { recursive: true, force: true });
  }

  const dir = mkdtempSync(join(tmpdir(), 'claudia-selftest-'));
  try {
    const set = (o) => new Map(Object.entries(o).map(([k, v]) => [k, Buffer.from(v)]));
    const manifestOf = (m) => ({ files: Object.fromEntries([...m].map(([k, v]) => [k, { clean: sha(v) }])) });
    const one = set({ 'app/a.ts': '1', 'app/b.ts': '2' });
    assert.deepEqual(apply(dir, one, null).added, ['app/a.ts', 'app/b.ts']);
    const two = set({ 'app/a.ts': '1', 'app/c.ts': '3' });
    const done = apply(dir, two, manifestOf(one));
    assert.deepEqual([done.added, done.dropped], [['app/c.ts'], ['app/b.ts']]);
    writeFileSync(join(dir, 'app/a.ts'), 'edited');
    assert.throws(() => apply(dir, set({ 'app/a.ts': '1' }), manifestOf(two)), /app\/a\.ts/);
    assert.equal(existsSync(join(dir, 'app/c.ts')), true); // the stop wrote and deleted nothing
    apply(dir, two, manifestOf(two), true);
    assert.equal(readFileSync(join(dir, 'app/a.ts'), 'utf8'), '1');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
  console.log('selftest ok');
}

// --- command line -----------------------------------------------------------------------------------------------

async function main() {
  const flag = { type: 'boolean' };
  const value = { type: 'string' };
  const { values: v } = parseArgs({ options: { from: value, map: value, words: value, to: value, check: flag, selftest: flag, hook: flag, 'install-hook': flag, 'take-source': flag } });
  const page = v.to ? join(resolve(v.to), 'page') : here;
  if (v.selftest) return selftest(v.from ?? '.');
  if (v.check) {
    const words = v.words ? wordList(readFileSync(v.words, 'utf8')) : stop('--check needs --words');
    const files = pageFiles(page);
    const hits = findHits(files, words);
    console.log(`${hits.length} hits in ${files.length} files${hits.map((h) => `\n  ${h}`).join('')}`);
    if (hits.length || !files.length) process.exitCode = 1;
    return;
  }
  if (!v.from) stop('--from <source repo> is needed');
  if (v['install-hook']) return installHook(v.from);
  const options = { from: v.from, map: v.map ?? join(v.from, '.handoff/claudia-copy-map.json'), words: v.words ?? join(v.from, '.handoff/private-words.txt'), page, takeSource: v['take-source'], writeList: Boolean(v.to), quiet: v.hook };
  return v.hook ? hookRun(options) : sync(options);
}

main().catch((error) => {
  console.error(error instanceof Stop ? `claudia sync stopped: ${error.message}` : error);
  process.exitCode = 1;
});
