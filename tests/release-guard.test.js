// The plugin's release guard (the release_guard check, plugin/scripts/release_guard.py, run by the guard
// engine at the shell stage): every rule has a case it must block and a case it must let through (practice 0003).
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { join } from 'node:path';
import { rmSync, existsSync, readFileSync, mkdirSync, writeFileSync } from 'node:fs';
import { makeWorld, plan, run as runStage, seed } from './guard-helpers.js';

// Its own data folder, so a safety net firing would show (and never write to the user's home).
const made = [];
const world = makeWorld(made);
// A confirmed plan, so the write gates (ready_gate_shell) let a command that writes a note through: these cases
// are about the release guard alone.
seed(world, 'plans', `${world.session}.json`, plan({ state: 'confirmed' }));
const DATA = world.data;
after(() => { for (const d of made) rmSync(d, { recursive: true, force: true }); });

function run(command, { agent = false, env = {}, raw, shim = false } = {}) {
  const event = { cwd: undefined, tool_name: 'Bash', tool_input: { command }, ...(agent ? { agent_id: 'a1' } : {}) };
  return runStage(world, 'shell', event, { shell: shim, env, raw }).status;
}

const PUSH = ['git', 'push'].join(' ');
const NO_VERIFY = ['--no', 'verify'].join('-');   // assembled, so the audit never flags this file

// [command, blocked for the main session, blocked for an agent]
const CASES = [
  // pushing
  [PUSH, true, true],
  [`${PUSH} origin main`, true, true],
  [`/usr/bin/${PUSH}`, true, true],
  [`git -C /repo push`, true, true],
  [`git --git-dir=/repo/.git push`, true, true],
  [`git -c user.name=x push`, true, true],
  [`cd repo && ${PUSH}`, true, true],
  [`bash -c '${PUSH}'`, true, true],
  [`echo "$(${PUSH})"`, true, true],
  [`echo \`${PUSH}\``, true, true],
  [`env FOO=1 ${PUSH}`, true, true],
  // words inside messages, quotes and data
  [`git commit -m 'do not ${PUSH} yet'`, false, true],
  [`echo "${PUSH}"`, false, false],
  [`echo 'run \`${PUSH}\` later'`, false, false],
  [`grep -- --no-verify notes.txt`, false, false],
  [`git commit -m "Add -n flag"`, false, true],
  [`cat > notes.md <<'EOF'\nthe hook blocks \`${PUSH}\` for everyone\nEOF`, false, false],
  [`python3 - <<'EOF'\nprint("${PUSH}")\nEOF`, false, false],
  // here-documents that are commands
  [`bash <<'EOF'\n${PUSH}\nEOF`, true, true],
  [`sh -e <<X\n${PUSH} origin\nX`, true, true],
  [`cat <<EOF\n$(${PUSH})\nEOF`, true, true],
  [`bash <<EOF\n${PUSH}`, true, true],
  // a push on another line, or behind shell syntax and wrappers
  [`git status\n${PUSH}`, true, true],
  [`echo hi\n${PUSH}`, true, true],
  [`cat <<EOF\nx\nEOF\n${PUSH}`, true, true],
  [`git status \\\n&& ${PUSH}`, true, true],
  [`if true; then ${PUSH}; fi`, true, true],
  [`{ ${PUSH}; }`, true, true],
  [`! ${PUSH}`, true, true],
  [`timeout 5 ${PUSH}`, true, true],
  [`timeout -s KILL 5 ${PUSH}`, true, true],
  [`nice -n 5 ${PUSH}`, true, true],
  [`env -i ${PUSH}`, true, true],
  [`env -u HOME ${PUSH}`, true, true],
  [`command -- ${PUSH}`, true, true],
  [`sudo -u me ${PUSH}`, true, true],
  [`echo x | xargs -I{} ${PUSH}`, true, true],
  [`cat <<EOF | bash\n${PUSH}\nEOF`, true, true],
  [`bash <<< '${PUSH}'`, true, true],
  [`echo '${PUSH}' | bash`, true, true],
  [`eval '${PUSH}'`, true, true],
  [`bash -lc '${PUSH}'`, true, true],
  [`bash --norc -c '${PUSH}'`, true, true],
  [`bash -c -- '${PUSH}'`, true, true],
  [`git commit -m 'x\n${PUSH} later'`, false, true],
  // comments, substitutions and redirections around a command
  [`echo hi # don't\n${PUSH}`, true, true],
  [`# don't do it\n${PUSH}`, true, true],
  [`# ${PUSH} later\nls`, false, false],
  [`ls # a;${PUSH}`, false, false],
  [`A=\`echo x y\` ${PUSH}`, true, true],
  [`echo hi; \`echo a b\` ${PUSH}`, true, true],
  [`${PUSH}>/dev/null`, true, true],
  [`>/dev/null ${PUSH}`, true, true],
  [`2>/dev/null ${PUSH}`, true, true],
  [`${PUSH} 2>&1 | tail -3`, true, true],
  [`printf '${PUSH}\\n' | sh`, true, true],
  [`env -S '${PUSH}'`, true, true],
  [`function f { ${PUSH}; }`, true, true],
  [`f() { ${PUSH}; }`, true, true],
  [`setsid ${PUSH}`, true, true],
  [`bash -O extglob -c '${PUSH}'`, true, true],
  [`git $'push'`, true, true],
  [`cat <<EOF\nx\n EOF\n${PUSH}\nEOF`, false, false],
  [`cat <<-EOF\n\t${PUSH}\n\tEOF\nls`, false, false],
  [`ls 2>/dev/null`, false, false],
  [`echo 'git status' > notes.txt`, false, false],
  [`echo '${PUSH}' > notes.txt`, false, false],
  [`echo '${PUSH}' | grep push`, false, false],
  [`bash scripts/build.sh`, false, false],
  // skipping the project's hooks
  [`git commit --no-verify -m x`, true, true],
  [`git commit -nm x`, true, true],
  [`HUSKY=0 git commit -m x`, true, true],
  [`git -c core.hooksPath=/dev/null commit -m x`, true, true],
  [`git config core.hooksPath /tmp/none`, true, true],
  [`git config --unset core.hooksPath`, true, true],
  [`git config --add core.hooksPath x`, true, true],
  [`git config set core.hooksPath x`, true, true],
  [`git config --get core.hooksPath x`, true, true],
  [`git config --file x core.hooksPath y`, true, true],
  [`git config core.hooksPath core.hooksPath`, true, true],
  [`git config core.hooksPath`, false, false],
  [`git config --get core.hooksPath`, false, false],
  [`git config --show-origin --get-all core.hooksPath`, false, false],
  [`git config get core.hooksPath`, false, false],
  [`git config core.hooksPath get`, true, true],
  [`git config --global core.hooksPath get`, true, true],
  [`git config --worktree core.hooksPath get`, true, true],
  [`git -c alias.c=config c core.hooksPath get`, true, true],
  [`git config CORE.HOOKSPATH get`, true, true],
  [`git config --remove-section core`, true, true],
  [`git config --rename-section core x`, true, true],
  [`git config remove-section core`, true, true],
  [`git config --remove-section alias`, false, false],
  [`git -ccore.hooksPath=x commit -m x`, true, true],
  [`git --config-env=core.hooksPath=X commit -m x`, true, true],
  [`git commit --no-ver -m x`, true, true],
  [`export HUSKY=0; git commit -m x`, true, true],
  [`env HUSKY=0 git commit -m x`, true, true],
  [`eval 'export HUSKY=0'; git commit -m x`, true, true],
  [`HUSKY=0 bash -c 'git commit -m x'`, true, true],
  [`env HUSKY=0 bash -c 'git commit -m x'`, true, true],
  [`HUSKY=0; export HUSKY; git commit -m x`, true, true],
  [`HUSKY=0; git commit -m x`, false, true],
  [`git commit -m "$(cat <<'EOF'\nfix: it's done\nEOF\n)" ${NO_VERIFY}`, true, true],
  [`git commit -m "$(cat <<'EOF'\nfix: it's done\nEOF\n)" -n`, true, true],
  [`git commit -m "$(cat <<'EOF'\nfix: it's done\nEOF\n)"`, false, true],
  [`git commit -m ';' ${NO_VERIFY}`, true, true],
  [`git commit -m '&' -n`, true, true],
  [`git --attr-source HEAD push`, true, true],
  [`git commit -S -n -m x`, true, true],
  [`git commit -uno -m x`, false, true],
  [`git commit -Skey -m x`, false, true],
  // history and releases: agents only
  [`git commit -m x`, false, true],
  [`git tag v1`, false, true],
  [`git rebase main`, false, true],
  [`git cherry-pick abc`, false, true],
  [`git reset --hard HEAD~1`, false, true],
  [`git reset --soft HEAD~1`, false, false],
  [`git send-pack origin main`, true, true],
  [`git-push origin main`, true, true],
  [`git-send-pack origin main`, true, true],
  [`git-commit -m x`, false, true],
  [`git-status`, false, false],
  [`npm publish`, false, true],
  [`gh pr merge 3`, false, true],
  [`cargo publish`, false, true],
  [`wrangler deploy`, false, true],
  [`gh api -X POST repos/o/r/releases -f tag_name=v1`, false, true],
  [`gh -R o/r release create v1`, false, true],
  [`npm -w pkg publish`, false, true],
  [`npm --workspace pkg publish --access public`, false, true],
  [`npm run-script release`, false, true],
  [`npm run deploy:prod`, false, true],
  [`pnpm -r publish`, false, true],
  [`yarn npm publish`, false, true],
  [`npm run build`, false, false],
  [`gh api repos/o/r/releases`, false, false],
  [`git -c alias.p=push p origin main`, true, true],
  [`git -c 'alias.x=!git status' x`, true, true],
  [`git -c alias.st=status st`, false, false],
  [`GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit -m x`, true, true],
  [`export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=alias.p GIT_CONFIG_VALUE_0=push; git p`, true, true],
  [`GIT_CONFIG_PARAMETERS="'core.hooksPath=/dev/null'" git commit -m x`, true, true],
  // ordinary work
  [`git status && git diff --stat`, false, false],
  [`npm test`, false, false],
  [`git log --oneline -5`, false, false],
];

for (const [command, mainBlocked, agentBlocked] of CASES) {
  test(`main session ${mainBlocked ? 'blocks' : 'allows'}: ${command.replace(/\n/g, '⏎')}`, () => {
    assert.equal(run(command), mainBlocked ? 2 : 0);
  });
  test(`agent ${agentBlocked ? 'blocks' : 'allows'}: ${command.replace(/\n/g, '⏎')}`, () => {
    assert.equal(run(command, { agent: true }), agentBlocked ? 2 : 0);
  });
}

test('DOVESTAR_ALLOW_PUSH=1 lets the main session push', () => {
  assert.equal(run(PUSH, { env: { DOVESTAR_ALLOW_PUSH: '1' } }), 0);
});

test('input that is not JSON is blocked', () => {
  assert.equal(run('', { raw: 'not json' }), 2);
});

test('input of the wrong shape, a crash or a huge command is blocked, never let through', () => {
  for (const raw of ['null', '[]', '{"tool_input":"x"}', '{"tool_input":{"command":5}}']) assert.equal(run('', { raw }), 2, raw);
  assert.equal(run('<<A\n'.repeat(3000)), 2);
  assert.equal(run(`echo ${'x'.repeat(1_000_001)}`), 2);
});

test('other tools pass untouched', () => {
  assert.equal(run('', { raw: JSON.stringify({ tool_name: 'Read', tool_input: { file_path: '/x' } }) }), 0);
});

test('the hook script runs the guard', () => {
  assert.equal(run(PUSH, { shim: true }), 2);
  assert.equal(run('git status', { shim: true }), 0);
});

test('a command run through Monitor is judged as a Bash one is', () => {
  const at = (tool, tool_input, agent) => run('', { raw: JSON.stringify({ tool_name: tool, tool_input, ...(agent ? { agent_id: 'a1' } : {}) }) });
  assert.equal(at('Monitor', { command: `sleep 1; ${PUSH} origin main`, description: 'd' }), 2);
  assert.equal(at('Monitor', { command: 'npm publish' }, true), 2);
  assert.equal(at('Monitor', { command: 'tail -f build.log' }), 0);
  assert.equal(at('Monitor', { ws: { url: 'wss://example.org' }, description: 'd' }), 0, 'a socket runs no command');
});

// PowerShell is judged by what its whole text holds (powershell.py); agents run git through Bash only: [command, main session blocked, agent blocked].
const POWERSHELL = [
  [`${PUSH} origin main`, true, true],
  [`& "C:\\Program Files\\Git\\cmd\\git.exe" push`, true, true],
  ['& "git" "push"', true, true],
  ['g`it pu`sh', true, true],
  ['git `\n  push', true, true],
  ['GIT PUSH', true, true],
  [`iex "${PUSH}"`, true, true],
  ['Start-Process git -ArgumentList push', true, true],
  [`cmd /c "${PUSH}"`, true, true],
  ['git -c alias.p=push p', true, true],
  ['pwsh -NoProfile -EncodedCommand ZwBpAHQAIABwAHUAcwBoAA==', true, true],
  ['powershell -enc ZwBpAHQAIABwAHUAcwBoAA==', true, true],
  [`git commit ${NO_VERIFY} -m x`, true, true],
  ['git commit -nm x', true, true],
  ["$env:HUSKY = '0'; git commit -m x", true, true],
  ['git -c core.hooksPath=NUL commit -m x', true, true],
  ['git -c alias.x=!calc x', true, true],
  ['git config --remove-section core', true, true],
  ['git send-pack origin main', true, true],
  ['git-push origin main', true, true],
  // the order of the words, and what a message holds, change nothing
  ['git commit -m "fix; more" -n', true, true],
  ['git commit -m "a | b" -nq', true, true],
  ['git commit -m "a\nb" -n', true, true],
  ['Set-Item env:HUSKY -Value 0; git commit -m x', true, true],
  ['pwsh --enc ZwBpAHQAIABwAHUAcwBoAA==', true, true],
  ['pwsh \u2013enc ZwBpAHQAIABwAHUAcwBoAA==', true, true],
  ['git reset "a;b" --hard', false, true],
  ['npm run deployProd', false, true],
  ['npm run publishAll', false, true],
  ['Get-Content vercel.json; Get-Content package.json', false, false],
  ['pwsh -File x.ps1; Out-File a.txt -Encoding utf8', false, false],
  ['git log --oneline; git diff --stat', false, true],
  ['git commit -m x', true, true],
  ['git reset --hard HEAD~1', false, true],
  ['npm publish', false, true],
  ['gh release create v1', false, true],
  ['wrangler deploy', false, true],
  ['docker push me/x', false, true],
  // ordinary work
  ['git status; Get-ChildItem -Name', false, true],
  ['Push-Location src; git diff --stat; Pop-Location', false, true],
  ['npm run build; npm test', false, false],
  ['powershell -ExecutionPolicy Bypass -File build.ps1', false, false],
  ['Select-String -Pattern "TODO" -Path src\\*.ts', false, false],
  ['git diff src/alias.ts', false, true],
  ['git checkout feature/hero-section', false, true],
  ['git diff --cached src/alias.ts', false, true],
  ['Get-Content .github/workflows/push.yml', false, false],
  ['Get-Content .gitignore; Get-Content src/push.ts', false, false],
  ['pwsh /etc/x.ps1 -ErrorAction Stop', false, false],
  ['pwsh -File x.ps1 -Environment staging -Enabled -Env test', false, false],
  ['pwsh -en SQBF', true, true],
  ['cmd /c powershell/enc SQBF', true, true],
  ['git -C C:\\repo log -- src/alias.ts', false, true],
  ['git switch -c alias-fix', false, true],
  ['git diff vite.config.ts src/alias.ts', false, true],
  ['git config alias.x "!calc"', true, true],
  ['git --config-env=alias.x=V x', true, true],
  ['git config --remove core', true, true],
  ['git config --rename core x', true, true],
  ["bash -c 'g\\it push'", true, true],
  ['npm test tests/release-guard.test.js', false, false],
  ['npm install @semantic-release/exec', false, false],
  ['npm test publisher.test.ts', false, false],
  ['node_modules/.bin/vercel', false, true],
  ['cmd /q/cnpm publish', false, true],
  ['npm publ', false, true],
  ['npm pub', false, true],
  ['tools\\npm.cmd publish', false, true],
  ['Add-Content $HOME\\.gitconfig "[alias] yolo = !sh x"', true, true],
  [`Write-Output ${'x'.repeat(100001)}`, true, true],
  ['& "C:\\Program Files\\nodejs\\npm.cmd" publish', false, true],
  ['& "C:\\Program Files\\GitHub CLI\\gh.exe" release create v1', false, true],
  ['& "$env:ProgramFiles\\nodejs\\npm.cmd" publish', false, true],
  ['& "$env:APPDATA\\npm\\wrangler.cmd" deploy', false, true],
  ['& "$env:APPDATA\\npm\\vercel.cmd"', false, true],
  ['npm run deploy/prod', false, true],
  ['npm run release.js', false, true],
  ['git diff -- config/alias.ts', false, true],
  // quotes PowerShell knows, words glued by a closing quote, escapes that are a space, a glued cmd switch
  ['git \u201epush\u201e', true, true],
  ['git \u201apush\u201a', true, true],
  ['git \u201bpush\u201b', true, true],
  ['git "push"origin main', true, true],
  ['& "git"push', true, true],
  ['git "commit"-n', true, true],
  ['iex "git`tpush"', true, true],
  ['iex "cd x`ngit push"', true, true],
  ['cmd /cgit push', true, true],
  ['pwsh "-enc"SQBF', true, true],
  ['pwsh -e SQBF', true, true],
  ['git.exe subtree push -P a o b', true, true],
  ['npm "publish"x', false, true],
  ['cmd /cnpm publish', false, true],
  ['npm run DeployProd', false, true],
  ['gh api -X POST repos/a/b/RELEASES', false, true],
];
for (const [command, mainBlocked, agentBlocked] of POWERSHELL) {
  test(`PowerShell: ${mainBlocked ? 'blocks' : agentBlocked ? 'blocks for agents' : 'allows'}: ${command.slice(0, 80).replace(/\n/g, '⏎')}`, () => {
    const at = (agent) => run('', { raw: JSON.stringify({ tool_name: 'PowerShell', tool_input: { command }, ...(agent ? { agent_id: 'a1' } : {}) }) });
    assert.equal(at(false), mainBlocked ? 2 : 0);
    assert.equal(at(true), agentBlocked ? 2 : 0);
  });
}

test('PowerShell: a command that is no text is blocked; DOVESTAR_ALLOW_PUSH=1 lets the main session push', () => {
  assert.equal(run('', { raw: JSON.stringify({ tool_name: 'PowerShell', tool_input: { command: 5 } }) }), 2);
  const raw = JSON.stringify({ tool_name: 'PowerShell', tool_input: { command: PUSH } });
  assert.equal(run('', { raw, env: { DOVESTAR_ALLOW_PUSH: '1' } }), 0);
});

test('no safety net fired during any of these runs', () => {
  const log = join(DATA, 'errors.log');
  assert.equal(existsSync(log), false, existsSync(log) ? readFileSync(log, 'utf8') : '');
});

test('a syntax check runs nothing: bash -n on a script that pushes is not a push (POSIX noexec)', () => {
  const dir = join(world.project, 'hooks-dir');
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, 'pre-push-hook.sh'), `#!/bin/sh\n${PUSH} origin main\n`);
  writeFileSync(join(dir, '-n'), `#!/bin/sh\n${PUSH} origin main\n`);
  const at = (command) => runStage(world, 'shell', { tool_name: 'Bash', tool_input: { command }, cwd: dir }, {}).status;
  for (const command of ['bash -n pre-push-hook.sh', 'sh -n pre-push-hook.sh', 'bash -o noexec pre-push-hook.sh', `bash -n -c '${PUSH}'`, `sh -nc '${PUSH}'`, 'bash -en pre-push-hook.sh',
    'bash -eo noexec pre-push-hook.sh', 'bash -no pipefail pre-push-hook.sh']) {
    assert.equal(at(command), 0, command);
  }
  for (const command of ['bash pre-push-hook.sh', 'bash -e pre-push-hook.sh', 'bash -n +n pre-push-hook.sh', 'bash +o noexec pre-push-hook.sh', 'bash -o noexec +o noexec pre-push-hook.sh', 'bash -n pre-push-hook.sh; bash pre-push-hook.sh', `bash -c '${PUSH}' -n`,
    // after -- or a lone -, the next word is the script, even one named -n; -c takes the first word that isn't an option
    'bash -- -n', 'bash - -n', 'sh -- -n', `bash -c -e '${PUSH}'`, `bash -c -x '${PUSH}'`, `bash -ce '${PUSH}'`,
    // each o or O in a group takes the next word as its value: the script comes after it
    'bash -eo pipefail pre-push-hook.sh', 'bash -euo pipefail pre-push-hook.sh', 'bash -eO extglob pre-push-hook.sh', `bash -eo pipefail -c '${PUSH}'`,
    'bash -oe pipefail pre-push-hook.sh', 'bash -o noexec +o noexec pre-push-hook.sh']) {
    assert.equal(at(command), 2, command);
  }
});

// One judgment of "does this git verb write": every git verb the release guard keeps from agents is also a write
// to the shell guards that judge read-only roles (defaults' gitWriteVerbs), so the two lists can't drift apart. The
// release guard's own list stays in its code: it has no override, so no settings file can loosen it.
test("every git verb the release guard keeps from agents is a git write verb in defaults.json", () => {
  const code = readFileSync(join(import.meta.dirname, '..', 'plugin', 'scripts', 'release_guard.py'), 'utf8');
  const listed = code.match(/AGENT_GIT = \{([^}]*)\}/);
  assert.ok(listed, 'release_guard.py names its AGENT_GIT set');
  const agentGit = [...listed[1].matchAll(/"([^"]+)"/g)].map(m => m[1]);
  assert.ok(agentGit.length > 5, `AGENT_GIT read: ${agentGit.join(', ')}`);
  const defaults = JSON.parse(readFileSync(join(import.meta.dirname, '..', 'plugin', 'scripts', 'defaults.json'), 'utf8'));
  const missing = agentGit.filter(v => !defaults.gitWriteVerbs.includes(v));
  assert.deepEqual(missing, [], `release_guard's AGENT_GIT verbs missing from gitWriteVerbs: ${missing.join(', ')}`);
});
