// Builds Claudia's page for one project, into the folder that hub.py serves that project's page from.
//   node overlay/build.mjs --project <folder> [--hub <hub.py's folder>]     TEAM_HUB_STATE_DIR: another state folder
//   node overlay/build.mjs --ship     builds the page that ships with the plugin (../page-dist), for any project, from committed files; commit it
import { execFileSync, execSync } from 'node:child_process';
import { cpSync, existsSync, lstatSync, mkdirSync, readdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { homedir, userInfo } from 'node:os';
import { basename, dirname, extname, isAbsolute, join, relative, resolve, sep } from 'node:path';
import { createHash, randomBytes } from 'node:crypto';
import { parseArgs } from 'node:util';
import { fileURLToPath } from 'node:url';

const page = fileURLToPath(new URL('..', import.meta.url));
const { values } = parseArgs({ options: { project: { type: 'string' }, hub: { type: 'string' }, ship: { type: 'boolean' } } });
const ship = values.ship === true;
if (ship === Boolean(values.project)) {
  console.error('usage: node overlay/build.mjs --project <project folder> | --ship  [--hub <hub.py folder>]');
  process.exit(2);
}
const git = (...args) => execFileSync('git', ['-C', page, ...args], { encoding: 'utf8' }).trim();
const tree = ship && git('rev-parse', 'HEAD:./');
if (ship) { // what ships is built from committed files alone, and page-dist/source.txt names them
  if (git('status', '--porcelain', '--', '.')) {
    console.error('page build refused, page/ has uncommitted changes');
    process.exit(1);
  }
  if (!readFileSync(join(page, 'app', 'src', 'hub', 'link.ts'), 'utf8').includes('dataset.project')) {
    console.error('page build refused, the page cannot read its project yet (app/src/hub/link.ts); sync it first');
    process.exit(1);
  }
}
const project = resolve(values.project ?? page);
const hubDir = resolve(values.hub ?? join(page, '..', 'scripts'));
const scratch = process.env.TEAM_HUB_STATE_DIR ? resolve(process.env.TEAM_HUB_STATE_DIR) : '';

// hub.py names the folder itself, so the build and the server cannot disagree. -B: no __pycache__ in the plugin.
const ask = `import json, sys
sys.path.insert(0, sys.argv[1])
import hub
print(json.dumps([hub.ui_dir(sys.argv[3] or hub.DEFAULT_STATE_DIR, sys.argv[2]), hub.norm(sys.argv[2]), hub.MAXFILE]))`;
const python = process.platform === 'win32' ? 'python' : 'python3';
let [out, name, max] = JSON.parse(execFileSync(python, ['-B', '-I', '-c', ask, hubDir, project, scratch], { encoding: 'utf8' }));
// The plugin's folder is replaced on each update, so the build happens beside the hub's state, which keeps node_modules.
const work = join(scratch || join(homedir(), '.claude', 'team-hub'), 'page-build');
if (ship) { // a fresh folder of its own, named as a page folder so check-mobile.mjs tests all its marks
  mkdirSync(work, { recursive: true });
  out = join(work, `${randomBytes(8).toString('hex')}-ui`);
  name = '';
}

// Vite empties the folder, and the hub's key file sits beside it: refuse anything but a plain folder holding a page.
function refuse(why, what = out) {
  console.error(`page build refused, ${why}: ${what}`);
  process.exit(1);
}
function plain(dir) {
  const real = join(realpathSync.native(dirname(dir)), basename(dir));
  if (lstatSync(dir).isSymbolicLink() || realpathSync.native(dir).toLowerCase() !== real.toLowerCase()) refuse('a link', dir);
}
const inProject = relative(project, out);
if (!/^[0-9a-f]{16}-ui$/.test(basename(out))) refuse('not a page folder name');
if (!ship && !isAbsolute(inProject) && inProject.split(sep)[0] !== '..') refuse('inside the project');
if (lstatSync(out, { throwIfNoEntry: false })) {
  plain(out);
  if (readdirSync(out).some((f) => f !== 'hub.html' && f !== 'assets')) refuse('it holds other files');
  if (readdirSync(out, { recursive: true }).some((f) => lstatSync(join(out, f)).isSymbolicLink())) refuse('a link inside it');
}

const manifest = JSON.parse(readFileSync(join(page, 'sync-manifest.json'), 'utf8'));
const plugin = join(hubDir, '../../../.claude-plugin/plugin.json');
const older = (a, b) => a.localeCompare(b, 'en', { numeric: true }) < 0;
if (existsSync(plugin) && manifest.pluginVersion && older(JSON.parse(readFileSync(plugin, 'utf8')).version, manifest.pluginVersion)) {
  console.warn(`warning: this page was synced with plugin ${manifest.pluginVersion}; the installed one is older, update it`);
}

mkdirSync(work, { recursive: true });
plain(work);
// What ships is read from the commit, through a throwaway index: page/ can hold files git does not show.
const from = ship ? join(work, 'committed') : page;
if (ship) {
  rmSync(from, { recursive: true, force: true });
  mkdirSync(from);
  const env = { ...process.env, GIT_INDEX_FILE: join(from, '.index') };
  const top = ['-C', git('rev-parse', '--show-toplevel'), '-c', 'core.autocrlf=false', '-c', 'core.eol=lf'];
  execFileSync('git', [...top, 'read-tree', tree], { env });
  execFileSync('git', [...top, 'checkout-index', '-a', `--prefix=${from.replaceAll('\\', '/')}/`], { env });
}
for (const dir of ['app', 'shared']) {
  rmSync(join(work, dir), { recursive: true, force: true });
  cpSync(join(from, dir), join(work, dir), { recursive: true });
}
cpSync(join(from, 'overlay', 'app'), join(work, 'app'), { recursive: true });
cpSync(join(from, 'overlay', 'vite.config.ts'), join(work, 'vite.config.ts'));

// What is built here is published, so what goes into it is fixed by the shipped lockfile.
const files = ['package.json', 'package-lock.json'];
const same = (f) => existsSync(join(work, f)) && readFileSync(join(work, f), 'utf8') === readFileSync(join(from, 'overlay', f), 'utf8');
if (!existsSync(join(work, 'node_modules', '.installed')) || !files.every(same)) {
  for (const f of files) cpSync(join(from, 'overlay', f), join(work, f));
  execSync('npm ci --no-audit --no-fund', { cwd: work, stdio: 'inherit' });
  writeFileSync(join(work, 'node_modules', '.installed'), '');
}

console.log(`Claudia page -> ${out}`);
// What ships must not take a value from this shell: Vite puts VITE_* variables into the page.
const needed = ['PATH', 'SystemRoot', 'TEMP', 'TMP', 'TMPDIR'];
const base = ship ? Object.fromEntries(needed.filter((k) => process.env[k]).map((k) => [k, process.env[k]])) : process.env;
const run = (...args) => execFileSync(process.execPath, args, { cwd: work, stdio: 'inherit', env: { ...base, HUB_OUT: out, HUB_PROJECT: name } });
try {
  run(join(work, 'node_modules', 'vite', 'bin', 'vite.js'), 'build', '--config', 'vite.config.ts', '--mode', 'hub');
  run(join(work, 'app', 'scripts', 'check-mobile.mjs'), out);
  const big = readdirSync(out, { recursive: true }).filter((f) => lstatSync(join(out, f)).size > max);
  if (big.length) throw new Error(`over the hub's ${max} byte limit: ${big.join(', ')}`);
  console.log(`page built: nothing over ${max} bytes`);
  if (ship) publish();
} catch (error) {
  rmSync(join(out, 'hub.html'), { force: true }); // the hub falls back to its built-in page
  throw error;
}

// Replaces ../page-dist with the checked build, its stamp, its file list and the licence files of what is bundled into it.
function publish() {
  const home = homedir();
  const marks = [home, home.replaceAll('\\', '/'), home.replaceAll('\\', '\\\\'), userInfo().username].filter((m) => m.length > 2);
  for (const f of readdirSync(out, { recursive: true })) {
    if (!['.html', '.js', '.css', '.json', '.svg', '.txt', '.map'].includes(extname(f))) continue;
    const text = readFileSync(join(out, f), 'utf8').toLowerCase();
    if (marks.some((m) => text.includes(m.toLowerCase()))) throw new Error(`the user name or home folder is in the built ${f}`);
  }
  const { packages } = JSON.parse(readFileSync(join(work, 'package-lock.json'), 'utf8'));
  for (const [path, info] of Object.entries(packages)) {
    if (!path || info.dev || !existsSync(join(work, path))) continue;
    const found = readdirSync(join(work, path)).filter((f) => /^(licen[cs]e|notice|copying|ofl)/i.test(f));
    if (!found.length) throw new Error(`no licence file in ${path}`);
    const to = join(out, 'licenses', path.replace(/^node_modules\//, '').replaceAll('/', '_'));
    for (const f of found) cpSync(join(work, path, f), join(to, f));
  }
  writeFileSync(join(out, 'source.txt'), `${tree}\n`);
  // hub.py checks this list before it switches to the page; hub.html comes last, so a cut list shows
  const sums = [...readdirSync(join(out, 'assets')).sort().map((f) => `assets/${f}`), 'hub.html'];
  writeFileSync(join(out, 'sha256.txt'), sums.map((f) => `${createHash('sha256').update(readFileSync(join(out, f))).digest('hex')}  ${f}\n`).join(''));
  writeFileSync(join(out, '.gitattributes'), '* -text\n');
  const dist = join(page, '..', 'page-dist');
  rmSync(dist, { recursive: true, force: true });
  cpSync(out, dist, { recursive: true });
  rmSync(out, { recursive: true, force: true });
  console.log(`shipped page -> ${dist}; commit it`);
}
