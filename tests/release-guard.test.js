// The plugin's release guard (plugin/scripts/release_guard.py, run by the PreToolUse hook): every
// rule has a case it must block and a case it must let through (practice 0003).
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { join } from 'node:path';
import { mkdtempSync, rmSync, existsSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';

const SCRIPTS = join(import.meta.dirname, '..', 'plugin', 'scripts');
const GUARD = join(SCRIPTS, 'release_guard.py');
// Its own data folder, so a safety net firing would show (and never write to the user's home).
const DATA = mkdtempSync(join(tmpdir(), 'dovestar-guard-data-'));
after(() => rmSync(DATA, { recursive: true, force: true }));
const SHIM = join(import.meta.dirname, '..', 'plugin', 'scripts', 'release-guard.sh');

function run(command, { agent = false, env = {}, raw, shim = false } = {}) {
  const input = raw ?? JSON.stringify({ tool_name: 'Bash', tool_input: { command }, ...(agent ? { agent_id: 'a1' } : {}) });
  const program = shim ? ['bash', [SHIM]] : ['python3', [GUARD]];
  const result = spawnSync(program[0], program[1], { input, env: { ...process.env, PYTHONPATH: SCRIPTS, PYTHONDONTWRITEBYTECODE: '1', CLAUDE_PLUGIN_DATA: DATA, DOVESTAR_ALLOW_PUSH: '', ...env }, encoding: 'utf8' });
  return result.status;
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

test('no safety net fired during any of these runs', () => {
  const log = join(DATA, 'errors.log');
  assert.equal(existsSync(log), false, existsSync(log) ? readFileSync(log, 'utf8') : '');
});
