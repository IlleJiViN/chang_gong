import { spawn } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const cwd = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const webPort = process.env.VISIONBOAT_WEB_PORT || '3000';
const apiPort = process.env.VISIONBOAT_API_PORT || '8780';
const origins = ['127.0.0.1', 'localhost'].map(host => `http://${host}:${webPort}`).join(',');
const commands = [
  [process.env.API_PYTHON || 'python3', ['-u', '-m', 'server.bridge', '--port', apiPort],
    {
      ...process.env,
      BOAT_API_MODE: process.env.BOAT_API_MODE || 'mock',
      PANTILT_MODE: process.env.PANTILT_MODE || 'mock',
      FRONTEND_ORIGINS: origins,
      VISIONBOAT_LOG_DIR: process.env.VISIONBOAT_LOG_DIR || resolve(cwd, 'logs'),
    }],
  [process.execPath, ['node_modules/vite/bin/vite.js', ...(process.argv.includes('--preview') ? ['preview'] : [])], process.env],
];
const children = [];
let closing = false;
function stop(code = 0) {
  if (closing) return;
  closing = true;
  process.exitCode = code;
  for (const child of children) child.kill('SIGTERM');
}
for (const [command, args, env] of commands) {
  const child = spawn(command, args, { cwd, env, stdio: 'inherit' });
  children.push(child);
  child.on('error', error => { console.error(error.message); stop(1); });
  child.on('exit', (code, signal) => stop(code ?? (signal ? 1 : 0)));
}
process.on('SIGINT', () => stop());
process.on('SIGTERM', () => stop());
