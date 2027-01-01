// Builds web/site/room/three.js: the three.js parts in three-entry.js, minified, with the licence
// at the top and THREE-LICENSE.txt copied beside it. Run from the repository root:
//   node web/room/build_three.mjs
// The three package and esbuild come from THREE_ROOT, a node_modules folder (default: the local
// ai-control-center install, which has three 0.186.1).
import { createRequire } from 'node:module';
import { copyFileSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, '..', '..');
const modules = process.env.THREE_ROOT || 'node_modules';
const require = createRequire(join(modules, 'x.js'));
const { build } = require('esbuild');
const pkg = JSON.parse(readFileSync(join(modules, 'three', 'package.json'), 'utf8'));
const out = join(root, 'web', 'site', 'room');

const result = await build({
  entryPoints: [join(here, 'three-entry.js')],
  bundle: true,
  format: 'esm',
  minify: true,
  treeShaking: true,
  write: false,
  nodePaths: [modules],
  banner: { js: `/* three.js ${pkg.version} (MIT, see THREE-LICENSE.txt), bundled for umoria-blood */` },
  legalComments: 'none',
  target: 'es2020',
});
writeFileSync(join(out, 'three.js'), result.outputFiles[0].contents);
copyFileSync(join(modules, 'three', 'LICENSE'), join(out, 'THREE-LICENSE.txt'));
console.log(`wrote web/site/room/three.js (${result.outputFiles[0].contents.length} bytes, three ${pkg.version})`);
