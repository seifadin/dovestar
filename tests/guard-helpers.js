// Shared by the guard tests: the stage table the checks are registered under (the same as the cards'
// Enforced-by lines, written here as a fixture so these tests do not depend on the generated
// plugin/scripts/guards.json being current), a temporary data folder and project, and a way to run one stage.
import { spawnSync } from 'node:child_process';
import { mkdtempSync, writeFileSync, mkdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { conditionsOf, records } from '../scripts/records.js';
import { LONGEST_LIMIT_MS, STAGES, limitMs } from './hook-estimates.js';

// Every program these tests start gets a home of the tests' own: no result depends on the machine's (a test that assumed
// /root failed on another machine, 2026-12-24).
const HOME = mkdtempSync(join(tmpdir(), 'dovestar-home-'));
process.env.HOME = HOME;
process.on('exit', () => rmSync(HOME, { recursive: true, force: true }));

export const SCRIPTS = join(import.meta.dirname, '..', 'plugin', 'scripts');

// [stage, check, card, mode, priority]
export const TABLE = [
  ['session-start', 'hooks_wired', '0001', 'warn', 'Core'], ['session-start', 'profile_health', '0014', 'warn', 'Core'],
  ['session-start', 'snapshot_restored', '0014', 'warn', 'Core'], ['session-start', 'self_integrity', '0018', 'warn', 'Core'],
  ['session-start', 'fixed_clock', '0018', 'warn', 'Core'], ['session-start', 'pushes_turned_off', '0006', 'warn', 'Core'], ['session-start', 'session_settings', '0018', 'warn', 'Core'],
  ['prompt', 'working_reminder', '0013', 'warn', 'Core'], ['prompt', 'record_confirmation', '0014', 'warn', 'Core'],
  ['prompt', 'record_yes_no', '0017', 'warn', 'Core'], ['agent-start', 'reading_brief', '0017', 'block', 'Core'],
  ['shell', 'reader_only_answers', '0017', 'block', 'Core'], ['shell', 'confirm_by_reading', '0017', 'warn', 'Core'],
  ['delivery', 'reader_alone', '0017', 'block', 'Core'],
  ['write', 'secrets_in_write', '0005', 'block', 'Core'], ['write', 'ready_gate', '0014', 'block', 'Core'], ['shell', 'ready_gate_shell', '0014', 'block', 'Core'],
  ['write', 'one_owner_per_file', '0016', 'block', 'Core'], ['write', 'guard_data_protected', '0018', 'block', 'Core'],
  ['agent-start', 'ready_gate_agents', '0014', 'block', 'Core'], ['agent-start', 'agent_budget', '0015', 'block', 'Core'],
  ['agent-start', 'agent_level', '0015', 'block', 'Core'], ['agent-start', 'brief_6w1h', '0016', 'block', 'Core'],
  ['shell', 'read_only_roles', '0004', 'block', 'Core'], ['shell', 'release_guard', '0006', 'block', 'Core'], ['delivery', 'connector_writes', '0006', 'block', 'Core'],
  ['shell', 'pipes_hide_output', '0012', 'block', 'Core'], ['shell', 'check_run_budget', '0015', 'block', 'Core'],
  ['shell', 'guard_data_protected_shell', '0018', 'block', 'Core'], ['shell', 'full_set_once', '0015', 'block', 'Core'],
  ['shell', 'handoff_before_new_work', '0019', 'block', 'Core'], ['shell', 'model_fits_work', '0015', 'warn', 'Core'],
  ['shell', 'housekeeping_in_plan', '0020', 'block', 'Core'], ['shell', 'assumptions_in_plan', '0022', 'block', 'Core'], ['shell', 'repeat_run_reused', '0015', 'block', 'Core'],
  ['after-check', 'accepted_warnings_listed', '0012', 'warn', 'Core'], ['after-check', 'hook_time_share', '0015', 'warn', 'Core'],
  ['after-check', 'record_passing_code', '0015', 'warn', 'Core'], ['after-check', 'record_agent_owner', '0016', 'warn', 'Core'],
  ['shell', 'team_fits_budget', '0015', 'warn', 'Core'],
  ['after-check', 'record_level_given', '0015', 'warn', 'Core'],
  ['tool-batch', 'change_before_yes', '0014', 'warn', 'Core'], ['tool-batch', 'yes_on_record', '0014', 'warn', 'Core'],
  ['config-change', 'settings_not_loosened', '0018', 'warn', 'Core'],
  ['agent-stop', 'record_review_done', '0004', 'warn', 'Core'], ['agent-stop', 'record_agent_usage', '0015', 'warn', 'Core'],
  ['turn-failed', 'record_usage_limit', '0015', 'warn', 'Core'],
  ['delivery', 'guards_not_loosened', '0002', 'block', 'Core'], ['delivery', 'review_after_last_edit', '0004', 'block', 'Core'],
  ['delivery', 'projects_self_contained', '0007', 'block', 'Core'], ['delivery', 'records_linked', '0008', 'block', 'Recommended'],
  ['delivery', 'reuse_map_followed', '0009', 'block', 'Core'], ['delivery', 'generated_current', '0010', 'warn', 'Recommended'],
  ['delivery', 'ui_comparison', '0011', 'block', 'Situational'], ['delivery', 'done_gate', '0014', 'block', 'Core'],
  ['delivery', 'misses_logged', '0014', 'block', 'Core'], ['delivery', 'vulnerabilities_checked', '0023', 'block', 'Core'],
  ['compaction', 'keep_instructions', '0014', 'warn', 'Core'], ['compaction', 'save_snapshot', '0014', 'warn', 'Core'],
];

// The conditions the cards hold, read from the cards themselves (the gates run them: decision 0045).
export const CONDITIONS = records('practices').flatMap((r) => conditionsOf(r.text).map(({ name, text, checks, judgment }) => ({ card: r.number, name, text, checks, judgment })));

export function guardsJson(table = TABLE) {
  return { conditions: CONDITIONS, generatedBy: 'fixture', generatedFrom: 'fixture', guards: table.map(([stage, check, card, mode, priority]) => ({ check, card, file: `${card}-x.md`, priority, stage, mode, event: 'x', matcher: null })) };
}

// The profile's Guard modes section for the fixture's guards: every blocking guard set to block (a guard with no
// line warns first, decision 10), as a profile that has finished its warning sprints would say.
// Their cards say warn; a project's owner may still set them to block, and the tests of what they then do say so.
const SET_BY_OWNER = ['change_before_yes', 'yes_on_record', 'settings_not_loosened'];
export const GUARD_MODES_MD = (table = TABLE) => `## Guard modes\n\n${table.filter((r) => r[3] === 'block' || SET_BY_OWNER.includes(r[1])).map((r) => `- ${r[1]}: block\n`).join('')}`;

// A profile file on disk (.dovestar/profile.md in the project), with the Guard modes added.
export function diskProfile(project, text = '', table = TABLE) {
  mkdirSync(join(project, '.dovestar'), { recursive: true });
  // The test world opts out of the built-in model levels (a Models section of "none" means no levels; an empty one
  // changes nothing), so a test that starts an agent judges its level only when it sets models itself.
  const models = /^## Models/m.test(text) ? '' : '\n## Models\n\nnone\n';
  writeFileSync(join(project, '.dovestar', 'profile.md'), Buffer.concat([Buffer.from(text), Buffer.from(`\n${GUARD_MODES_MD(table)}${models}`)]));
}

// The guards run in a test's chat from the start, as in every project with an overrides file; quiet: true leaves that file
// out, so nobody asked for Dovestar yet (decision 0051; tests/awake.test.js).
export function makeWorld(made, { table = TABLE, session = 's1', quiet = false } = {}) {
  const data = mkdtempSync(join(tmpdir(), 'dovestar-data-'));
  const project = mkdtempSync(join(tmpdir(), 'dovestar-project-'));
  made.push(data, project);
  const guards = join(data, 'guards-fixture.json');
  writeFileSync(guards, JSON.stringify(guardsJson(table)));
  if (!quiet) diskProfile(project, '', table);
  const vars = { ...process.env, PYTHONPATH: SCRIPTS, PYTHONDONTWRITEBYTECODE: '1', CLAUDE_PLUGIN_DATA: data, CLAUDE_PROJECT_DIR: project, DOVESTAR_GUARDS_FILE: guards, DOVESTAR_ALLOW_PUSH: '', DOVESTAR_GUARDS: '', DOVESTAR_NOW: '' };
  return { data, project, vars, session, guards };
}

export const chatFile = (w, folder, ext, session = w.session) => join(w.data, folder, `${session}${ext}`);

// The team of plan() below, as finished: a test of another hand-over rule starts from a team that ran (the tests of
// team-ran set finishedRoles themselves).
export const TEAM_RAN = { developer: 1, tester: 1, reviewer: 1 };

export function seed(w, folder, name, given) {
  const content = folder === 'state' && typeof given === 'object' ? { finishedRoles: TEAM_RAN, ...given } : given;
  mkdirSync(join(w.data, folder), { recursive: true });
  writeFileSync(join(w.data, folder, name), typeof content === 'string' ? content : JSON.stringify(content));
}

// Run one stage through guard.sh (the hook's real entry point) or guard_engine.py.
export function run(w, stage, event, { shell = true, scripts = SCRIPTS, env = {}, raw } = {}) {
  const input = raw ?? JSON.stringify({ session_id: w.session, cwd: w.project, ...event });
  const args = shell ? ['bash', [join(scripts, 'guard.sh'), stage]] : ['python3', [join(scripts, 'guard_engine.py'), stage]];
  const r = spawnSync(args[0], args[1], { input, env: { ...w.vars, ...env }, encoding: 'utf8', timeout: limitFor(stage) });
  if (r.error) throw r.error;   // past the limit (ETIMEDOUT), or a start that failed: the test fails
  return { status: r.status, out: r.stdout, err: r.stderr, all: r.stdout + r.stderr };
}

export const cleanup = (made) => { for (const d of made) rmSync(d, { recursive: true, force: true }); };

// The limit on one hook call in the tests: the timeout the host gives that stage's hook (hook-estimates.js reads it from
// hooks.json), since past it the host would stop the hook in real use. Past it Node stops the call and run() throws,
// so the test fails whatever it checks. The tests check behaviour, not elapsed time; the one that times anything
// compares two sizes on the same machine (hook-estimates.test.js).
export const HOOK_TIMEOUT_MS = LONGEST_LIMIT_MS;
const limitFor = (stage) => (STAGES.includes(stage) ? limitMs(stage) : LONGEST_LIMIT_MS);

export function plan(extra = {}) {
  return {
    version: 1, state: 'planned', confirmedBy: null, size: 'M',
    parts: [{ name: 'a', owner: 'D1', role: 'developer', risk: 'normal', files: ['src/a/**'] }, { name: 'b', owner: 'D2', role: 'developer', risk: 'low', files: ['src/b/**'] }],
    reuse: [], housekeeping: [], assumptions: [], team: [{ role: 'developer', level: 'entry', count: 2, parts: ['a', 'b'] }, { role: 'tester', level: 'entry' }, { role: 'reviewer', level: 'middle' }], estimate: { agentRuns: 3, checkRuns: 4, rounds: 1, turns: 20 },
    scores: { files: 8, lines: 300, surfaces: 1, visible: false, unknowns: 0 },
    ...extra,
  };
}
