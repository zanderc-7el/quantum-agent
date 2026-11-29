'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {spawnSync} = require('node:child_process');
if (!fs.existsSync(path.join(__dirname, '../node_modules/electron/dist/electron.exe'))) {
  const result = spawnSync(process.execPath, [path.join(__dirname, 'install-electron.cjs')], {stdio: 'inherit', windowsHide: true});
  if (result.status !== 0) process.exit(result.status || 1);
}
const runtimeDir = path.join(__dirname, '../resources/node');
fs.mkdirSync(runtimeDir, {recursive: true});
fs.copyFileSync(process.execPath, path.join(runtimeDir, 'node.exe'));
fs.copyFileSync(path.join(__dirname, '../assets/node-LICENSE.txt'), path.join(runtimeDir, 'LICENSE'));
fs.writeFileSync(path.join(runtimeDir, 'manifest.json'), JSON.stringify({nodeVersion: process.version, sha256: createHash('sha256').update(fs.readFileSync(process.execPath)).digest('hex'), source: process.execPath}, null, 2));
// Without a machine-specific override the launcher discovers the project from
// the executable's ancestors and resolves Python in the runtime environment.
fs.writeFileSync(path.join(__dirname, '../resources/desktop.config.json'), '{}\n');
console.log(`Runtime prepared: Node ${process.version}`);
