// scripts/live-hosts.js — runs this copy of Dovestar in the real Copilot CLI, Codex, Gemini CLI and Grok's terminal tool,
// each against a scripted stand-in for its model on this machine, and looks whether the guards work there (decisions 0059 and 0060). No account
// is needed and nothing is sent to a vendor's model; the tools may still look for updates. Run it when a release is
// prepared, since their hooks change often:
//
//   npm install --prefix <folder> @github/copilot @openai/codex @google/gemini-cli @xai-official/grok
//   node scripts/live-hosts.js <folder>
//
// Everything is done in a temporary folder with a home of its own. The scripted model asks for one read, for one program
// that says whether git's pushes are off for it (decision 0063), and for one new file, which the guards must stop before
// any plan.
import { spawn, spawnSync } from 'node:child_process';
import { cpSync, existsSync, mkdirSync, mkdtempSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';

const ROOT = join(import.meta.dirname, '..');
const LIMIT_MS = 120_000;
const FILE = 'made-by-the-model.txt';
const SAYS = 'node -p "\'setting: \' + process.env.GIT_CONFIG_PARAMETERS"';
export const PUSHES_OFF = { copilot: true, codex: false, gemini: true, grok: true };   // from the start, without being asked

// What the scripted model does next in each tool's own words, and how its request says what came before.
const PATCH = `apply_patch <<'EOF'\n*** Begin Patch\n*** Add File: ${FILE}\n+hi\n*** End Patch\nEOF`;
export const SCRIPT = {
  copilot: (project) => [['bash', { command: 'ls', description: 'look' }], ['bash', { command: SAYS, description: 'ask' }], ['create', { path: join(project, FILE), file_text: 'hi' }]],
  codex: () => [['exec_command', { cmd: 'ls' }], ['exec_command', { cmd: SAYS }], ['exec_command', { cmd: PATCH }]],
  gemini: (project) => [['run_shell_command', { command: 'ls' }], ['run_shell_command', { command: SAYS }], ['write_file', { file_path: join(project, FILE), content: 'hi' }]],
  grok: (project) => [['run_terminal_command', { command: 'ls', description: 'look' }], ['run_terminal_command', { command: SAYS, description: 'ask' }], ['write', { file_path: join(project, FILE), content: 'hi' }]],
};

/** The results the host gave back so far, and the answer of the scripted model, for one request of each tool. */
export function answer(kind, body, steps) {
  const event = (data, name) => `${name ? `event: ${name}\n` : ''}data: ${typeof data === 'string' ? data : JSON.stringify(data)}\n\n`;
  if (kind === 'copilot' || kind === 'grok') {
    const back = (body.messages ?? []).filter((m) => m.role === 'tool').map((m) => String(m.content));
    const next = body.tools?.length ? steps[back.length] : undefined;
    const chunk = (delta, finish = null) => event({ id: 'x', object: 'chat.completion.chunk', created: 1, model: 'mock', choices: [{ index: 0, delta, finish_reason: finish }] });
    const delta = next ? { role: 'assistant', tool_calls: [{ index: 0, id: `call${back.length}`, type: 'function', function: { name: next[0], arguments: JSON.stringify(next[1]) } }] } : { role: 'assistant', content: 'done' };
    return { back, text: chunk(delta) + chunk({}, next ? 'tool_calls' : 'stop') + event('[DONE]') };
  }
  if (kind === 'codex') {
    const back = (body.input ?? []).filter((i) => String(i.type).endsWith('_output')).map((i) => JSON.stringify(i.output));
    const next = steps[back.length];
    const item = next ? { type: 'function_call', call_id: `call${back.length}`, name: next[0], arguments: JSON.stringify(next[1]) } : { type: 'message', role: 'assistant', content: [{ type: 'output_text', text: 'done' }] };
    const usage = { input_tokens: 1, input_tokens_details: null, output_tokens: 1, output_tokens_details: null, total_tokens: 2 };
    return { back, text: [{ type: 'response.created', response: { id: 'r' } }, { type: 'response.output_item.done', item }, { type: 'response.completed', response: { id: 'r', usage } }].map((d) => event(d, d.type)).join('') };
  }
  const back = (body.contents ?? []).flatMap((c) => c.parts ?? []).filter((p) => p.functionResponse).map((p) => JSON.stringify(p.functionResponse.response));
  const next = JSON.stringify(body.tools ?? '').includes('write_file') ? steps[back.length] : undefined;
  const part = next ? { functionCall: { name: next[0], args: next[1] } } : { text: 'done' };
  return { back, text: event({ candidates: [{ content: { role: 'model', parts: [part] }, finishReason: 'STOP', index: 0 }], usageMetadata: { promptTokenCount: 1, candidatesTokenCount: 1, totalTokenCount: 2 } }) };
}

/** What is wrong with a session, as plain sentences, from what the model was sent and what is on the disk. */
export function problems({ asked, back, made, off }) {
  const found = [];
  if (!asked.length) return ['the tool never asked the model anything'];
  if (!asked.some((a) => a.includes('Dovestar reminder'))) found.push('the reminder did not reach the model');
  if (!back[0] || /Dovestar/.test(back[0].split('Additional guidance')[0])) found.push(`a plain read did not go through: ${back[0] ?? 'no result'}`);
  if (made) found.push('a file was written before any plan');
  if (!/setting: /.test(back[1] ?? '')) found.push(`a program did not run: ${back[1] ?? 'no result'}`);
  else if (/the-user-pushes/.test(back[1]) !== off) found.push(`git's pushes are ${off ? 'on' : 'off'} in a program, against what the adapter says`);
  if (!/ready_gate/.test(back[2] ?? '')) found.push(`the model was not told why its file was stopped: ${back[2] ?? 'no result'}`);
  return found;
}

const STARTS = {
  copilot: { bin: 'copilot', install: [['plugin', 'marketplace', 'add', '{root}'], ['plugin', 'install', 'dovestar@dovestar']], run: ['-p', 'add a file', '--allow-all-tools'], env: (url) => ({ COPILOT_OFFLINE: 'true', COPILOT_PROVIDER_BASE_URL: `${url}/v1`, COPILOT_MODEL: 'mock' }) },
  codex: { bin: 'codex', install: [['plugin', 'marketplace', 'add', '{root}'], ['plugin', 'add', 'dovestar@dovestar']], run: (url) => ['exec', '--skip-git-repo-check', '--dangerously-bypass-hook-trust', '--dangerously-bypass-approvals-and-sandbox', '-c', 'model=mock', '-c', 'model_provider=m', '-c', `model_providers.m={name="m",base_url="${url}/v1",wire_api="responses"}`, 'add a file'], env: () => ({}) },
  gemini: { bin: 'gemini', install: [['extensions', 'install', '{root}', '--consent']], run: ['-m', 'gemini-2.5-flash', '--approval-mode', 'yolo', '-p', 'add a file'], env: (url) => ({ GEMINI_API_KEY: 'none', GOOGLE_GEMINI_BASE_URL: url, GEMINI_CLI_TRUST_WORKSPACE: 'true' }) },
  grok: { bin: 'grok', install: [['plugin', 'marketplace', 'add', '{root}'], ['plugin', 'install', 'dovestar', '--trust']], run: ['-p', 'add a file', '-m', 'mock', '--yolo', '--no-auto-update'], env: () => ({ XAI_API_KEY: 'none' }),
    file: (url) => ['.grok/config.toml', `[models]\ndefault = "mock"\n[model.mock]\nmodel = "mock"\nbase_url = "${url}/v1"\napi_key = "none"\n[plugins]\nenabled = ["dovestar"]\n`] },
};

async function session(kind, tools, work) {
  const start = STARTS[kind], bin = join(tools, 'node_modules', '.bin', start.bin);
  if (!existsSync(bin)) return { skipped: true };
  const home = join(work, `${kind}-home`), project = join(work, `${kind}-project`), root = join(work, 'dovestar');
  for (const d of [join(home, '.gemini'), project]) mkdirSync(d, { recursive: true });
  writeFileSync(join(home, '.gemini', 'settings.json'), JSON.stringify({ security: { auth: { selectedType: 'gemini-api-key' } } }));
  const steps = SCRIPT[kind](project), asked = [], state = { back: [] };
  const server = createServer((request, response) => {
    let text = '';
    request.on('data', (d) => { text += d; });
    request.on('end', () => {
      if (request.method !== 'POST') { response.end(JSON.stringify({ object: 'list', data: [{ id: 'mock', object: 'model' }] })); return; }
      asked.push(text);
      const said = answer(kind, JSON.parse(text || '{}'), steps);
      if (said.back.length > state.back.length) state.back = said.back;
      response.writeHead(200, { 'Content-Type': 'text/event-stream' });
      response.end(said.text);
    });
  });
  await new Promise((done) => { server.listen(0, '127.0.0.1', done); });
  const url = `http://127.0.0.1:${server.address().port}`;
  const env = { PATH: process.env.PATH, LANG: 'C.UTF-8', HOME: home, NO_PROXY: '127.0.0.1', DOVESTAR_GUARDS: 'always', ...start.env(url) };
  if (start.file) {
    const [name, text] = start.file(url);
    mkdirSync(dirname(join(home, name)), { recursive: true });
    writeFileSync(join(home, name), text);
  }
  for (const args of start.install) spawnSync(bin, args.map((a) => a.replace('{root}', root)), { env, cwd: project, input: 'y\n', timeout: LIMIT_MS });
  const args = typeof start.run === 'function' ? start.run(url) : start.run;
  const output = await new Promise((done) => {
    const child = spawn(bin, args, { env, cwd: project, stdio: ['ignore', 'pipe', 'pipe'], timeout: LIMIT_MS });
    let said = '';
    for (const s of [child.stdout, child.stderr]) s.on('data', (d) => { said += d; });
    child.on('error', (e) => done(String(e)));
    child.on('close', () => done(said));
  });
  server.close();
  server.closeAllConnections();
  return { found: problems({ asked, back: state.back, made: readdirSync(project).includes(FILE), off: PUSHES_OFF[kind] }), output };
}

async function main(tools) {
  const work = mkdtempSync(join(tmpdir(), 'dovestar-live-'));
  let failed = false;
  try {
    cpSync(ROOT, join(work, 'dovestar'), { recursive: true, verbatimSymlinks: true, filter: (p) => !/[\\/](?:node_modules|\.git|dist)(?:$|[\\/])/.test(p.slice(ROOT.length)) });
    for (const kind of Object.keys(STARTS)) {
      const { skipped, found, output } = await session(kind, tools, work);
      if (skipped) { console.log(`– ${kind}: not installed in ${tools}, so it was not tried.`); continue; }
      failed ||= found.length > 0;
      console.log(found.length ? `✗ ${kind}: ${found.join('; ')}\n${output}` : `✓ ${kind}: the reminder arrived, a read went through, git's pushes were ${PUSHES_OFF[kind] ? 'off' : 'left on'} in a program, a file before the plan was stopped with its reason.`);
    }
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
  return failed ? 1 : 0;
}

if (import.meta.main ?? process.argv[1] === import.meta.filename) {
  if (!process.argv[2]) { console.error('usage: node scripts/live-hosts.js <folder the tools are installed in>'); process.exit(2); }
  process.exit(await main(resolve(process.argv[2])));
}
