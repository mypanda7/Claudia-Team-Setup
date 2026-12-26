import { readdirSync, readFileSync } from 'node:fs';
import { basename, join, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const dir = resolve(fileURLToPath(new URL('..', import.meta.url)), process.argv[2] ?? 'dist-mobile', 'assets') + sep;
const files = readdirSync(dir).filter((f) => f.endsWith('.js'));
const marks = ['/api/acting/stop', '/api/admin/two-step', 'pc-acting', 'PAU: acting as', 'VAU [name]', 'Perform As User', 'View As User', 'Decide for the room', 'bicea.org', 'acscdn.com', 'aclib'];
if (/^[0-9a-f]{16}-ui$/.test(basename(resolve(dir, '..')))) marks.push('/api/auth/', '/api/acting', 'EntryFlow');
const found = marks.filter((m) => files.some((f) => readFileSync(join(dir, f), 'utf8').includes(m)));
if (!files.length || found.length) {
  console.error(`act-as check FAILED: ${found.join(', ') || 'no bundle found'}`);
  process.exit(1);
}
console.log('act-as check ok: not in the bundle');
