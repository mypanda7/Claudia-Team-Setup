import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import { defineConfig, normalizePath, type Plugin } from 'vite';

const at = (path: string) => fileURLToPath(new URL(path, import.meta.url));
const src = (path: string) => normalizePath(at(`./app/src/${path}`));

// The page answers the app's API calls from its own client: every import of lib/api outside src/hub gets hub/api,
// and the upload store goes the same way.
const hubApi: Plugin = {
  name: 'hub-api',
  enforce: 'pre',
  async resolveId(source, importer, options) {
    if (!importer || normalizePath(importer).startsWith(src('hub/'))) return;
    const found = await this.resolve(source, importer, { ...options, skipSelf: true });
    if (found && normalizePath(found.id) === src('lib/api.ts')) return src('hub/api.ts');
    if (found && normalizePath(found.id) === src('features/chat/uploads.ts')) return src('hub/uploads.ts');
    // The app's uploads file is not carried: an import of it that did not resolve still gets the page's own.
    if (!found && /(^|\/)uploads$/.test(source)) return src('hub/uploads.ts');
  },
};

// build.mjs gives the folder and the project.
export default defineConfig(() => {
  const { HUB_OUT, HUB_PROJECT } = process.env;
  // an empty project is the shipped build: the hub writes the project into the page as it serves it
  if (!HUB_OUT || HUB_PROJECT === undefined) throw new Error('Run the build with: node overlay/build.mjs --project <folder>');
  return {
    root: at('./app'),
    base: '/',
    publicDir: false as const,
    envDir: false,
    define: { __ACT_AS__: 'false', __ADS__: 'false', __HUB__: 'true', __HUB_PROJECT__: JSON.stringify(HUB_PROJECT) },
    plugins: [hubApi, react()],
    resolve: { alias: [{ find: /^@app\/shared$/, replacement: at('./shared/src/index.ts') }] },
    build: { outDir: HUB_OUT, emptyOutDir: true, rollupOptions: { input: at('./app/hub.html') } },
  };
});
