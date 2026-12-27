// Shared by the tests of the hosts beside Claude Code: a guard run through that host's own wiring name.
import { spawnSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { HOOK_TIMEOUT_MS, SCRIPTS, chatFile, makeWorld, plan, seed } from './guard-helpers.js';

export const PUSH = ['git', 'push', 'origin', 'main'].join(' ');
export const SECRET = `KEY = "sk-ant-api03-${'a1B2'.repeat(24)}"`;

// A brief that answers what card 0016 asks.
export const BRIEF = ['Who: you', 'What: read', 'Why: a check', 'Where: /p/x/y.md', 'When: now', 'How: read'].join('\n');

export function hostRun(w, host, stage, event, env = {}, script = 'guard.sh') {
  const r = spawnSync('bash', [join(SCRIPTS, script), stage, host], { input: JSON.stringify({ session_id: w.session, cwd: w.project, ...event }), env: { ...w.vars, GIT_CONFIG_PARAMETERS: '', ...env }, encoding: 'utf8', timeout: HOOK_TIMEOUT_MS });
  if (r.error) throw r.error;
  return { status: r.status, out: r.stdout, err: r.stderr, get json() { return r.stdout ? JSON.parse(r.stdout) : {}; } };
}

export const state = (w) => JSON.parse(readFileSync(chatFile(w, 'state', '.json'), 'utf8'));
export const planOf = (w) => JSON.parse(readFileSync(chatFile(w, 'plans', '.json'), 'utf8'));

// A confirmed world that knows `npm test` as a check and has a file for it to cover, and whether it then counts as passed.
export function checkWorld(made) {
  const w = confirmed(made, { profile: { source: 'snapshot', commandsByPath: [], fullCommands: ['npm test'], uiPaths: [], sharedPaths: [], otherProjects: [], acceptedWarnings: [], extraAudit: [], deliveryTools: [], deliveryCommands: [], practices: {}, guardModes: {}, models: {} } });
  mkdirSync(join(w.project, 'src'), { recursive: true });
  writeFileSync(join(w.project, 'src', 'a.js'), 'one\n');
  return w;
}
export const passed = (w) => Boolean(state(w).passed['.\0npm test']);

// A world whose plan is confirmed, built by the main session.
export function confirmed(made, extra = {}) {
  const w = makeWorld(made);
  seed(w, 'plans', 's1.json', plan({ state: 'confirmed', confirmedBy: { promptId: 'p' }, parts: [{ name: 'a', owner: 'main', role: 'developer', risk: 'normal', files: ['src/**'] }], ...extra }));
  return w;
}
