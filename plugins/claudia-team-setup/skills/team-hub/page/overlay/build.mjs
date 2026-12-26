// Builds Claudia's page for one project, into the folder that hub.py serves that project's page from.
//   node overlay/build.mjs --project <folder> [--hub <hub.py's folder>]     TEAM_HUB_STATE_DIR: another state folder
import { execFileSync, execSync } from 'node:child_process';
import { cpSync, existsSync, lstatSync, mkdirSync, readdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { basename, dirname, isAbsolute, join, relative, resolve, sep } from 'node:path';
import { parseArgs } from 'node:util';
import { fileURLToPath } from 'node:url';

const page = fileURLToPath(new URL('..', import.meta.url));
const { values } = parseArgs({ options: { project: { type: 'string' }, hub: { type: 'string' } } });
if (!values.project) {
  console.error('usage: node overlay/build.mjs --project <project folder> [--hub <hub.py folder>]');
  process.exit(2);
}
const project = resolve(values.project);
const hubDir = resolve(values.hub ?? join(page, '..', 'scripts'));
const scratch = process.env.TEAM_HUB_STATE_DIR ? resolve(process.env.TEAM_HUB_STATE_DIR) : '';

// hub.py names the folder itself, so the build and the server cannot disagree. -B: no __pycache__ in the plugin.
const ask = `import json, sys
sys.path.insert(0, sys.argv[1])
import hub
print(json.dumps([hub.ui_dir(sys.argv[3] or hub.DEFAULT_STATE_DIR, sys.argv[2]), hub.norm(sys.argv[2]), hub.MAXFILE]))`;
const python = process.platform === 'win32' ? 'python' : 'python3';
const [out, name, max] = JSON.parse(execFileSync(python, ['-B', '-I', '-c', ask, hubDir, project, scratch], { encoding: 'utf8' }));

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
if (!isAbsolute(inProject) && inProject.split(sep)[0] !== '..') refuse('inside the project');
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

// The plugin's folder is replaced on each update, so the build happens beside the hub's state, which keeps node_modules.
const work = join(scratch || join(homedir(), '.claude', 'team-hub'), 'page-build');
mkdirSync(work, { recursive: true });
plain(work);
for (const dir of ['app', 'shared']) {
  rmSync(join(work, dir), { recursive: true, force: true });
  cpSync(join(page, dir), join(work, dir), { recursive: true });
}
cpSync(join(page, 'overlay', 'app'), join(work, 'app'), { recursive: true });
cpSync(join(page, 'overlay', 'vite.config.ts'), join(work, 'vite.config.ts'));

// shortcut: exact direct versions and no lockfile, so what they depend on can move; ship a lockfile if that ever bites.
const wanted = readFileSync(join(page, 'overlay', 'package.json'), 'utf8');
const have = join(work, 'package.json');
if (!existsSync(join(work, 'node_modules', '.installed')) || !existsSync(have) || readFileSync(have, 'utf8') !== wanted) {
  writeFileSync(have, wanted);
  execSync('npm install --no-audit --no-fund --no-package-lock', { cwd: work, stdio: 'inherit' });
  writeFileSync(join(work, 'node_modules', '.installed'), '');
}

console.log(`Claudia page -> ${out}`);
const run = (...args) => execFileSync(process.execPath, args, { cwd: work, stdio: 'inherit', env: { ...process.env, HUB_OUT: out, HUB_PROJECT: name } });
try {
  run(join(work, 'node_modules', 'vite', 'bin', 'vite.js'), 'build', '--config', 'vite.config.ts', '--mode', 'hub');
  run(join(work, 'app', 'scripts', 'check-mobile.mjs'), out);
  const big = readdirSync(out, { recursive: true }).filter((f) => lstatSync(join(out, f)).size > max);
  if (big.length) throw new Error(`over the hub's ${max} byte limit: ${big.join(', ')}`);
  console.log(`page built: nothing over ${max} bytes`);
} catch (error) {
  rmSync(join(out, 'hub.html'), { force: true }); // the hub falls back to its built-in page
  throw error;
}
