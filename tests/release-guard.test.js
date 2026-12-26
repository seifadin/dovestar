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
  [`echo x | xargs --max-lines ${PUSH}`, true, true],
  [`echo x | xargs --eof ${PUSH}`, true, true],
  [`echo x | xargs --max-lines=2 ${PUSH}`, true, true],
  [`dotenv -c ${PUSH}`, true, true],
  [`dotenv -c dev ${PUSH}`, true, true],
  [`dotenv -c bash -c '${PUSH}'`, true, true],
  [`dotenv -c dotenv -c ${PUSH}`, true, true],
  [`dotenv run ${PUSH}`, true, true],
  [`dotenv -f .env run ${PUSH}`, true, true],
  [`dotenv run --override ${PUSH}`, true, true],
  [`python3 -m dotenv run ${PUSH}`, true, true],
  [`python3 -u -m dotenv run ${PUSH}`, true, true],
  [`python -mdotenv run ${PUSH}`, true, true],
  [`dotenv -q ${PUSH}`, true, true],
  [`dotenv -c dev -q ${PUSH}`, true, true],
  [`npx dotenv -c dev -f ${PUSH}`, true, true],
  [`sleep 2 &>/dev/null ${PUSH}`, true, true],
  [`python3 -Im dotenv run ${PUSH}`, true, true],
  [`cat <<'EOF' | tee NOTES.md && bash build.sh\n${PUSH}\nEOF`, true, true],   // harmless, but not certain: the second barrier (decision 0056)
  ['echo xargs --eof git push', false, false],
  [`dotenv run python3 - <<'E'\nimport os\nos.system('${PUSH}')\nE`, true, true],
  [`cat <<'E' | dotenv -c python3\nimport os\nos.system('${PUSH}')\nE`, true, true],
  ['dotenv run $X push origin main', true, true],
  [`xargs $OPTS sh -c '${PUSH}'`, true, true],
  [`dotenv $(opts) run sh -c '${PUSH}'`, true, true],
  [`uv run dotenv run ${PUSH}`, true, true],
  [`bundle exec dotenv -f .env ${PUSH}`, true, true],
  [`uv run xargs --max-lines ${PUSH}`, true, true],
  [`g() { "$@"; }; g dotenv run ${PUSH}`, true, true],
  [`C="dotenv run ${PUSH}"; $C`, true, true],
  ['dotenv run docker --context "$CTX" push img', false, true],
  ['cat imgs | xargs -n1 docker --config "$D" push', false, false],
  ['ls | xargs grep -n "$X" push', false, false],
  ['g() { dotenv run git "$@"; }; g push', true, true],
  ['git &>/dev/null $X origin main', true, true],
  [`dotenv run docker run ${Array.from({ length: 60 }, (_, i) => `-e A${i}=1`).join(' ')} img`, false, false],
  [`xargs grep ${Array.from({ length: 60 }, (_, i) => `-e p${i}`).join(' ')}`, false, false],
  [`dotenv -c sh <<E\n${PUSH}\nE`, true, true],
  [`echo a &>/dev/null sh <<E\n${PUSH}\nE`, true, true],
  ['git &>/dev/null push origin main', true, true],
  ['git &>>/tmp/log push origin main', true, true],
  [`echo a &>/dev/null ${PUSH}`, true, true],
  ['git status &>/dev/null', false, false],
  [`echo x | xargs --process-slot-var X ${PUSH}`, true, true],
  [`grep -n "if [[ " deploy.sh\n${PUSH}\n[[ $? = 0 ]] && echo ok`, true, true],
  [`echo do [[ x ; ${PUSH} ; echo ]]`, true, true],
  [`echo case a in\n(${PUSH})`, true, true],
  [`sh -c '((${PUSH}))'`, true, true],
  [`sh -c '[[ a || ${PUSH} ]]'`, true, true],
  ['echo x | xargs --max-lines git status', false, false],
  ['dotenv -c dev git status', false, false],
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
  [`git tag -l 'v*'`, false, false],
  [`git stash list`, false, false],
  [`git stash`, false, true],
  [`git tag -d v1`, false, true],
  [`git cherry-pick abc`, false, true],
  [`git reset --hard HEAD~1`, false, true],
  [`git reset --soft HEAD~1`, false, false],
  [`git send-pack origin main`, true, true],
  [`git-push origin main`, true, true],
  [`git-send-pack origin main`, true, true],
  [`git-commit -m x`, false, true],
  [`git-status`, false, false],
  [`npm publish`, false, true],
  [`gh pr merge 3`, true, true],
  [`cargo publish`, false, true],
  [`wrangler deploy`, false, true],
  [`gh api -X POST repos/o/r/releases -f tag_name=v1`, true, true],
  [`gh -R o/r release create v1`, true, true],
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
  [`env - git push`, true, true],
  [`env - A=1 git push`, true, true],
  [`env - git status`, false, false],
  ...['sudo -uroot git push', 'sudo -nuroot git push', 'sudo -iu root git push', 'strace -o/tmp/X git push', 'strace -fo /tmp/f git push', 'xargs -0I {} git push', 'timeout -ks 5 git push', "env -S 'A=1\\_#x' git push", 'A+=x git push', 'B=pu; B+=sh; git $B', 'G=gi; G+=t; $G push', 'export B=pu; export B+=sh; git $B', 'B=; for c in p u s h; do B+=$c; done; git $B', `P="'core.hooks"; P+="Path=x'"; GIT_CONFIG_PARAMETERS="$P" git commit -m a`].map((c) => [c, true, true]),
  ...["O=--short; O+=' -b'; git status $O", 'B=che; B+=ckout; git $B main', 'sudo -uroot git status', 'strace -o/tmp/X git status', 'PATH+=:/x make', 'F=(); F+=(a b); npm test "${F[@]}"', 'X=1; X+=2; echo push $X'].map((c) => [c, false, false]),
  [`env -- - git push`, true, true],
  ...["-S '-i git push'", "-S '- git push'", "-iS 'git push'", "-vS '-i git push'", "-S '-u A git push'", "-S'git push'", "--split-string='-i A=1 git push'", "--split 'git push'", '--unse X git push', '--chdi /tmp git push', '-iuA git push', '-uA git push', '-C /tmp git push', '-S git push', "-S 'git\\_push'", "-S 'A=; git push'", "-S 'A=(x git push'", "-S 'git -c a=b;c push'", "-S '\ngit push'", 'a.b=1 git push', '1A=2 git push', '-- a.b=1 git push', "-S 'A=1 #x' git push", "-S 'A=1\\c z' git push", "-S 'git\vpush'", "-S 'A=\"x #y\" git push'"].map((o) => [`env ${o}`, true, true]),
  ...["-S 'git status'", '--unset X git status', "-S 'echo git push'", '-u git ls push', '-i sort -u push'].map((o) => [`env ${o}`, false, false]),
  [`GIT_CONFIG_PARAMETERS="'core.hooksPath=/dev/null'" git commit -m x`, true, true],
  [`GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'" git commit -m x`, true, true],
  [`export GIT_CONFIG_PARAMETERS="'alias.x'='push'"; git x o main`, true, true],
  [`export GIT_CONFIG_PARAMETERS="'a.b=c' 'alias.x'='!git push'"; git x`, true, true],
  [`GIT_CONFIG_PARAMETERS="'user.name'='push'" git status`, false, false],
  // Windows program names, and git's commands that push through another one or run a command themselves
  [`git.exe push`, true, true],
  [`GIT.EXE push`, true, true],
  [`"C:/Program Files/Git/cmd/git.exe" push`, true, true],
  [`git-push.exe`, true, true],
  [`git subtree push -P a origin b`, true, true],
  [`git-subtree push -P a origin b`, true, true],
  [`git subtree pull -P a origin b`, false, false],
  [`git lfs push origin main`, true, true],
  [`git lfs ls-files`, false, false],
  [`git svn dcommit`, true, true],
  [`git submodule foreach ${PUSH}`, true, true],
  [`git submodule foreach --recursive '${PUSH} origin main'`, true, true],
  [`git submodule foreach 'git status'`, false, false],
  [`git bisect run ${PUSH}`, true, true],
  [`git rebase --exec '${PUSH}' main`, true, true],
  [`git rebase -x '${PUSH}' main`, true, true],
  [`git for-each-repo --config=x push`, true, true],
  [`npm.cmd publish`, false, true],
  [`npm run DeployProd`, false, true],
  [`npm run deployProd`, false, true],
  [`npm run DEPLOYprod`, false, true],
  [`npm run redeployment-notes`, false, false],
  [`npm rum release`, false, true],
  [`npm publ`, false, true],
  [`yarn DeployProd`, false, true],
  [`pnpm deploy ../out`, false, false],
  [`npx semantic-release`, false, true],
  [`npx -y semantic-release@24 --no-ci`, false, true],
  [`npm exec semantic-release`, false, true],
  [`npm exec -- @vscode/vsce publish`, false, true],
  [`npx @vscode/vsce publish`, false, true],
  [`npx @vscode/vsce@3 publish`, false, true],
  [`npx vsce package`, false, false],
  [`bunx vsce publish`, false, true],
  [`pnpm dlx vsce publish`, false, true],
  [`python3 -m twine upload dist/x`, false, true],
  [`python3 -m pytest`, false, false],
  [`node /usr/lib/node_modules/npm/bin/npm-cli.js publish`, false, true],
  [`node build.js publish`, false, false],
  [`npm install semantic-release`, false, false],
  [`uv publish`, false, true],
  // a command built while it runs: stopped where the program or git's command can't be read
  [`git $(echo push)`, true, true],
  [`git \`echo push\``, true, true],
  [`$(echo git) push`, true, true],
  [`git $X`, true, true],
  [`$TOOL push`, true, true],
  [`$TOOL x.py`, false, false],
  [`G=git; $G push`, true, true],
  [`V=push; git $V origin`, true, true],
  [`C="${PUSH}"; $C`, true, true],
  [`{git,push}`, true, true],
  [`/usr/bin/gi? push`, true, true],
  [`G=git; $G status`, false, false],
  [`git log $RANGE`, false, false],
  [`git -C "$DIR" status`, false, false],
  [`"$BIN/jest" --ci`, false, false],
  [`$(npm bin)/jest`, false, false],
  [`[ "$A" = b ] && echo ok`, false, false],
  [`[[ $A == b* ]] && ls`, false, false],
  [`for f in *.js; do echo "$f"; done`, false, false],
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

test('a script file: its own variables are common, so only a word that also names a push, a commit or a release is stopped', () => {
  const dir = join(world.project, 'scripts-dir');
  mkdirSync(dir, { recursive: true });
  const at = (text) => {
    writeFileSync(join(dir, 'x.sh'), `#!/bin/sh\n${text}\n`);
    return runStage(world, 'shell', { tool_name: 'Bash', tool_input: { command: 'bash x.sh' }, cwd: dir }, {}).status;
  };
  for (const text of ['$CC -o a a.c', '"$@"', 'git "$@"']) assert.equal(at(text), 0, text);
  for (const text of ['$TOOL push origin', `$TOOL ${NO_VERIFY}`, 'git push']) assert.equal(at(text), 2, text);
});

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
  ['gh release create v1', true, true],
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
  ['& "C:\\Program Files\\GitHub CLI\\gh.exe" release create v1', true, true],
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
  ['gh api -X POST repos/a/b/RELEASES', true, true],
  ['npx semantic-release', false, true],
  ['npx @vscode/vsce publish', false, true],
  ['npm install semantic-release --save-dev', false, false],
  ['node "C:\\Program Files\\nodejs\\node_modules\\npm\\bin\\npm-cli.js" publish', false, true],
  ['Add-Content .git\\config.worktree "[alias] p = push"', true, true],
  // a word built while it runs, where it decides what runs
  ['& $x push', true, true],
  ['& ("g" + "it") push', true, true],
  ['iex ("git pu" + "sh")', true, true],
  ['$c | iex', true, true],
  ['git $verb', true, true],
  ['git ("pu" + "sh")', true, true],
  ['Start-Process $exe', false, false],
  ['Write-Host "git $branch"', false, true],
  ['Write-Host "using ($version)"', false, false],
  ['if ($x) { git $verb }', true, true],
  ['$o = git $verb 2>&1', true, true],
  ['Start-Process $exe push', true, true],
  ['saps $g push', true, true],
  ['& $python -m pytest', false, false],
  ['. $PROFILE', false, false],
  ['Write-Host "a & $b"', false, false],
  ['& $npm run deploy', false, true],
  ['[scriptblock]::Create($t).Invoke()', true, true],
  ['. $PSScriptRoot\\lib.ps1', false, false],
  ['& "$env:TOOLS\\jest.cmd" --ci', false, false],
  ['npm test && (Get-Date)', false, false],
  ['Write-Output $x; Get-Content $y', false, false],
  ['foreach ($i in 1..$n) { Write-Output $i }', false, false],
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

test('a push that only the second reading finds in a script is stopped, however many other texts the line reads', () => {
  const script = join(world.project, 'p.sh');
  writeFileSync(script, 'git &>/dev/null push origin main\n');
  for (const n of [0, 8, 12]) {
    const others = Array.from({ length: n }, (_, i) => `python3 -c "import os;os.system('echo ${i}')"`);
    assert.equal(runStage(world, 'shell', { tool_name: 'Bash', tool_input: { command: [`bash ${script}`, ...others].join('; ') } }, {}).status, 2, `${n} others`);
  }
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

// No git verb the release guard keeps from agents is on the read-only roles' list of reads (defaults' gitReadVerbs), so
// the two can't drift apart. The release guard's own list stays in its code: it has no override, so no settings file can
// loosen it.
test("no git verb the release guard keeps from agents is a read in defaults.json", () => {
  const code = readFileSync(join(import.meta.dirname, '..', 'plugin', 'scripts', 'release_guard.py'), 'utf8');
  const listed = code.match(/AGENT_GIT = \{([^}]*)\}/);
  assert.ok(listed, 'release_guard.py names its AGENT_GIT set');
  const agentGit = [...listed[1].matchAll(/"([^"]+)"/g)].map(m => m[1]);
  assert.ok(agentGit.length > 5, `AGENT_GIT read: ${agentGit.join(', ')}`);
  const defaults = JSON.parse(readFileSync(join(import.meta.dirname, '..', 'plugin', 'scripts', 'defaults.json'), 'utf8'));
  assert.ok(defaults.gitReadVerbs.length > 20);
  assert.deepEqual(agentGit.filter(v => defaults.gitReadVerbs.includes(v)), []);
});

// ----- 0.9.1's review: what is no command, what stands in front of one, and one statement at a time

test('a word built while it runs is stopped where a command stands, and only there', () => {
  const harmless = ['case "$x" in a) echo a;; *) echo b;; esac', 'case $1 in\n  -*) echo o ;;\n  Linux*|*.js) echo l ;;\nesac', 'case "$x" in (a) case $y in *) true;; esac;; *) true;; esac',
    'files=(*.md)', 'arr=($(ls)); echo "${arr[@]}"', 'arr+=("$x")', 'declare -a a=("$x" "$y")', 'a=(\n  "$x"\n  $y\n)\necho', '[[ -n "$a" && "$b" == push ]]', '[[ $x =~ ^(a|b)$ ]] || echo no', '[[ -z $a || $b == release ]] && echo y',
    'if (( $# > 0 )); then echo; fi', 'for f in $(ls); do echo "$f"; done', '"$BIN/jest" --ci', 'x=$(git status) && echo "$x"', 'xargs -I{} echo {} push < f', 'while read -r l; do echo "$l"; done < f', "awk '{print $1}' f", 'test "$a" = push'];
  for (const c of harmless) for (const agent of [false, true]) assert.equal(run(c, { agent }), 0, `${agent}: ${c}`);
  for (const c of ['time $G push', 'sudo $G push', '$(which git) push', 'env $G push', 'nohup $CMD push &', 'if $G push; then echo; fi', 'while $CMD push; do true; done', '{ $G push; }', 'xargs -n1 $G push', "bash -c 'git $1 origin main' _ push", "V=push bash -c 'git $V origin main'", "eval 'git $V origin'", 'case x in a) $G push;; esac', 'a=(1); $G push', '[[ -n x ]] && $G push']) assert.equal(run(c), 2, c);
});

test('a message kept in a variable is one word; an option kept in one is still read', () => {
  const skip = NO_VERIFY;
  for (const c of ['MSG="docs: say what -n does"; git commit -m "$MSG"', `MSG="never ${skip}"; git commit -m "\${MSG}"`]) assert.equal(run(c), 0, c);
  for (const c of [`A="${skip} -m x"; git commit $A`, 'C="git push"; $C', 'V=push; git "$V"']) assert.equal(run(c), 2, c);
});

test('PowerShell: an install spares only the tool it installs', () => {
  const agent = (command) => run('', { raw: JSON.stringify({ tool_name: 'PowerShell', agent_id: 'a1', tool_input: { command } }) });
  for (const c of ['npm ci; vercel --prod', 'npm install; npx semantic-release', 'npm i; fastlane beta', 'npm view x; release-it', 'npm install\nvercel']) assert.equal(agent(c), 2, c);
  for (const c of ['npm i vercel', 'pnpm add -D semantic-release', 'pip install twine', 'npm view release-it; npm ls']) assert.equal(agent(c), 0, c);
});

test('read-only git: an option cut short still runs a program, and a listing option takes its word', () => {
  const tagged = (c) => run(c, { agent: true });
  assert.equal(tagged('git tag -l --sort -creatordate'), 0);
  assert.equal(tagged('git tag -l --sort=-creatordate'), 0);
  assert.equal(tagged('git tag -d x'), 2);
});

// ----- 0.9.1's tests by attack

test('a program kept in a variable is everyday work, unless a word beside it says push', () => {
  for (const c of ['$PYTHON -m pytest', '${PYTHON:-python3} -m pytest', 'PY=$(which python3); $PY -c "1"', '"$CHROME" --headless x', 'run() { "$@"; }; run ls', 'for c in status log; do git $c; done', 'G="git -C $PWD"; $G status', './test_*.sh', '$verbose && echo x', '$MAKE release', '$NPM run deploy', 'g() { git -C /tmp/x "$@"; }; g status; g log', 'git push --help']) assert.equal(run(c), 0, c);
  for (const c of ['for g in git; do $g push; done', 'for v in status push; do git $v; done', 'run() { "$@"; }; run git push', 'g() { git "$@"; }; g push', `bash -c '"$@"' _ git push`, `sh -c '"$0" "$@"' git push`, 'a="git push"; eval "$a"', 'a="git push"; bash -c "$a"', 'echo push | xargs git']) assert.equal(run(c), 2, c);
  assert.equal(run('$(which npm) publish', { agent: true }), 2);
  assert.equal(run('a=xxxxxxxxxx;' + Array.from({ length: 9 }, () => 'a=$a$a$a$a$a$a$a$a$a$a;').join('') + ' echo $a'), 2, 'a variable that grows without end');
});

test('a command handed to another program to run is judged as that command', () => {
  for (const c of ['npm exec -- git push', "npm exec -c 'git push'", 'pnpm exec git push', 'yarn exec git push', 'uv run git push', 'uv run --with x git push', 'poetry run git push', "trap 'git push' EXIT", 'flock f git push', "script -qc 'git push' /dev/null", "su -c 'git push'", 'strace git push', 'npx cross-env X=1 git push', 'npx concurrently "git push" "ls"', 'git config alias.p push', 'git subtree --prefix a push o b', 'git -c alias.a=b -c alias.b=push a', 'hub push', 'jj git push', 'gh repo create x --push', 'rm .git/hooks/pre-commit', 'chmod -x /r/.git/hooks/pre-push', 'LEFTHOOK=0 git commit -m x', 'git -c include.path=/tmp/x commit -m x']) assert.equal(run(c), 2, c);
  for (const c of ['npm exec -- jest', 'uv run pytest', "trap 'rm -f x' EXIT", 'git config alias.st status', 'rm .git/hooks/pre-commit.sample', 'git subtree --prefix push add o b', 'cp scripts/pre-commit-hook.sh .git/hooks/pre-commit']) assert.equal(run(c), 0, c);
  for (const c of ['make publish', 'make deploy-docs', 'cargo +nightly publish', 'docker buildx build --push .', 'docker image push x', 'docker compose push', 'podman push x']) assert.deepEqual([run(c, { agent: true }), run(c)], [2, 0], c);
  for (const c of ['gh workflow run release.yml', 'gh workflow run tests.yml', 'gh workflow run release-notes.yml']) assert.deepEqual([run(c, { agent: true }), run(c)], [2, 2], c);   // decision 0057
  for (const c of ['make', 'make release', 'docker build -t push .', 'docker compose up', 'cargo +nightly build']) assert.equal(run(c, { agent: true }), 0, c);
});

test('a loop over what nobody can read is judged as written, and a loop inside another is a loop', () => {
  for (const c of ['for b in $(cat list); do git push origin $b; done', 'for b in *; do git push origin $b; done', 'for b in $LIST; do git push o $b; done', `for f in $(ls); do git commit ${NO_VERIFY} $f; done`, 'for v in status $X; do git $v; done', 'for c in "push origin main"; do git $c; done', 'for r in; do :; done; git push $r', 'for r in a b; do for c in status push; do git -C $r $c; done; done', 'X=status; export X=push; git $X', 'C="push origin"; echo "$C"; git $C', 'g() { git "$@"; }; r() { "$@"; }; g push origin; r ls']) assert.equal(run(c), 2, c);
  for (const c of ['for p in packages/*; do npm publish $p; done', 'for f in $(ls); do git commit -m x $f; done']) assert.deepEqual([run(c, { agent: true }), run(c)], [2, 0], c);
  for (const c of ['for r in a b; do for c in status log; do git -C $r $c; done; done', 'for r in a b\ndo\n  for c in status log\n  do\n    git -C $r $c\n  done\ndone', 'if true; then for c in status log; do git $c; done; fi', 'for f in $(ls); do git add $f; done', 'g() { git -C "$1" "${@:2}"; }; g a status', 'g() { git -C "$d" "$@"; }; g status; grep push notes.txt; echo push', 'run() { "$@"; }; run ls; echo push is for you', 'git() { command git "$@"; }; git status; echo push']) for (const agent of [false, true]) assert.equal(run(c, { agent }), 0, c);
});

test('a hook may be installed and not taken away; a dry run of a make target releases nothing', () => {
  for (const c of ['cp scripts/pre-commit .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit', 'chmod 755 .git/hooks/pre-push', 'mv .git/hooks/pre-commit.sample .git/hooks/pre-commit', 'rm -rf /tmp/clone/.git/hooks']) assert.equal(run(c), 0, c);
  for (const c of ['chmod 644 .git/hooks/pre-push', 'chmod a-x .git/hooks/pre-push', 'mv .git/hooks/pre-commit /tmp/x', 'rm -rf .git/hooks', "git config alias.lg '!git log'"]) assert.equal(run(c), 2, c);
  for (const c of ['make -C deploy test', 'make -n deploy', 'task deploy --list', 'make deploy-check', 'make deploy_preview', 'g() { git "$@"; }; g status; /usr/local/bin/tool commit']) assert.equal(run(c, { agent: true }), 0, c);
  assert.equal(run('make -C x deploy', { agent: true }), 2);
});

test('a long quoted text is read in time, and commands handed on without end are stopped', () => {
  const sql = Array.from({ length: 900 }, (_, i) => `  sum(case when status in ('a', 'b') then 1 else 0 end) as c${i},`).join('\n');
  assert.ok(sql.length > 45_000);
  for (const c of [`psql -c "${sql}"`, `bash -c "${'case x in a) echo b;; esac\n'.repeat(1500)}"`]) assert.equal(run(c), 0);
  const page = `cat > page.js <<'JS'\nclass Page {\n  render() {\n    const html = \`${Array.from({ length: 40 }, (_, i) => `<td>\${r.f${i}}</td>`).join('\n')}\`;\n    if (r) { for (const x of r.all) { this.add(x); } }\n  }\n}\nJS`;
  assert.equal(run(page), 0, 'a method with a template string');
  assert.equal(run('flock f '.repeat(2000) + 'ls'), 2);
  const values = Array.from({ length: 40 }, (_, i) => `v${i}`).join(' ');
  assert.equal(run(`for a in ${values}; do for b in ${values}; do for c in ${values}; do echo $a $b $c; done; done; done`), 2);
  assert.equal(run('for x in "git push"; do $x; done'), 2);
});

test('a line whose commands can\'t be told for certain is stopped when its text gives git a push', () => {
  const odd = (c) => `cat <<E"OF"\ntext\nEOF\n${c}\nE`;   // bash ends the text at EOF
  for (const c of [
    odd(PUSH), odd('git -C . push'), odd('git -c user.name="a b" push'), odd('git &>x push'), odd('git 2>&1 push'), odd('git {push,origin}'), odd('git "pu"sh'), odd('git \\\n push'), odd("git $'push'"), odd('git $V push'), odd('/usr/bin/git push'), odd('git subtree --prefix a push o b'), odd('git send-pack o'),
    `echo \${x:- #}; ${PUSH}`, `cat <<X\n$(( $(${PUSH}) ))\nX`, `[[ -v 'a[$(${PUSH})]' ]]`, `ls a[1;${PUSH}]`, `bash -c 'cat <<E"OF"\nx\nEOF\n${PUSH}\nE'`, `eval "cat <<'X y'\nX y\n${PUSH}"`, `if [[ a ]] then ${PUSH}; fi`, `git ls-remote --u='${PUSH};' .`, `cat <<'X\\'\nX\\\n${PUSH}\nX`,
  ]) for (const agent of [false, true]) assert.equal(run(c, { agent }), 2, c);
  const said = runStage(world, 'shell', { tool_name: 'Bash', tool_input: { command: odd(PUSH) } }).err;
  assert.match(said, /can't be told for certain.*write it plainly.*git commit -F/s);
  assert.equal(run(odd(PUSH), { env: { DOVESTAR_ALLOW_PUSH: '1' } }), 0, 'where pushes are allowed');
});

test('the second barrier leaves everyday lines alone', () => {
  for (const c of [
    `grep -rn "${PUSH}" docs | head -20`, `grep -rn "os.system('${PUSH}')" .`, `echo "Now run: ${PUSH}" >> notes.txt`, 'git diff $(git merge-base main HEAD) -- src/push.js', 'git log origin/main..HEAD --format="%h %s" | grep push', 'for f in $(git ls-files); do grep -l push "$f"; done',
    'git show HEAD:src/push.ts > /tmp/a.ts', "git log -1 --format='%(trailers)' && echo push", 'git diff > /tmp/push.diff', 'git status && node -e "a.push(1)"', 'git add $(ls) && echo push',
    `cat > notes.md <<'EOF'\nRun \`${PUSH}\` when $READY.\nEOF`, `cat <<EOF > notes.md\nRun ${PUSH} when ready.\nEOF\n`,
    `# never ${PUSH} here (the user does)\nls -la\n# nor ${PUSH} there`, `python3 -c "print('${PUSH}')"`, `node -e 'console.log(\`${PUSH} is off\`)'`,
  ]) for (const agent of [false, true]) assert.equal(run(c, { agent }), 0, c);
  for (const c of ['git commit -m "$(cat <<\'EOF\'\nfeat: push notifications\n\nMore (and more).\nEOF\n)"', `git commit -F - <<'EOF'\ndocs: when to ${PUSH}\nEOF`, 'git stash push -m "a (b)"']) assert.equal(run(c), 0, c);
  for (const c of [`cat <<EOF\nRun $(${PUSH}).\nEOF`, `cat <<'EOF'\nx\nEOF\n(${PUSH})`, `bash <<'EOF'\n${PUSH}\nEOF`]) assert.equal(run(c), 2, c);
  assert.equal(run(`$(${'git '.repeat(5_000)}`), 2, 'a long line is judged in time');
});

// What the independent testers of 0.10.3 got past the barrier's first form, and what it stopped for nothing.
const BARRIER_STOPS = [
  "echo a\r# ; ${1:-git push}",
  "echo x\u00a0# ${x:- #}; git push",
  "echo a\v#; ${1:-git push}",
  "python3 -c \"import subprocess; c='git push'; subprocess.run(c,shell=True)\"",
  "python3 -c \"import subprocess; subprocess.run(['git','push'])\"",
  "python3 -c \"import os; f=os.system; f('git push')\"",
  "node -e 'const s=`git push`; require(`child_process`).execSync(s)'",
  "python3 - <<'EOF'\nimport os\nc='git push'\nos.system(c)\nEOF",
  "python3 /dev/stdin <<'EOF'\nimport os; f=os.system; f('git push')\nEOF",
  "git {fd}>/dev/null push",
  "cat <<E\"OF\"\ntext\nEOF\ngit ${A} push\nE",
  "cat <<E\"OF\"\ntext\nEOF\ngit \"${A[@]}\" push\nE",
  "cat <<E\"OF\"\ntext\nEOF\ngit $(true) push\nE",
  "cat <<E\"OF\"\ntext\nEOF\ngit --git-dir=\"a b\" push\nE",
  "cat <<E\"OF\"\ntext\nEOF\ngit -c x.y=\"a;b\" push\nE",
  "cat <<E\"OF\"\ntext\nEOF\ngit >\"a b\" push\nE",
  "cat <<E\"OF\"\ntext\nEOF\ngit push${F:+ --force}\nE",
  "cat <<E\"OF\"\ntext\nEOF\ngit $'\\x70ush'\nE",
  "cat <<E\"OF\"\ntext\nEOF\ngit -c x.y=\"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\" push\nE",
  "cat <<E\"OF\"\ntext\nEOF\ngit-push\nE",
  "cat <<E\"OF\"\ntext\nEOF\n/usr/lib/git-core/git-push\nE",
  "eval \"{fd}>/dev/null git push\"",
  "awk 'BEGIN{\"git push\" | getline}'",
  "sed '1e git push' f",
  "perl -e 'exec qw(git push)'",
  "git -c core.pager=\"git push\" log",
  "git filter-branch --tree-filter \"git push\"",
  "git difftool -x \"git push\"",
  "git commit -m \"$(cat <<'EOF'\nx\nEOF)\" ; git push \"\nEOF\n)\"",
  "if true\nthen\ncat <<'EOF'\ngit push\nEOF\nfi | sh",
  "if true; then echo git push; fi | sh",
  "git bisect run sh <<'EOF'\ngit push\nEOF",
  "python3 -m pty sh <<'EOF'\ngit push\nEOF",
  "git fetch --upload-pack 'git push;' .",
  "git clone -u 'git push' a b",
  "git archive --remote=x --exec 'git push' HEAD",
  "git -c diff.external='git push' diff",
  "git -c pager.log='git push' log",
  "GIT_SSH_COMMAND='git push;' git fetch",
  "git${IFS}push",
  "sed 'e git push' f",
  "sed 's/x/git push/e' f",
  "sed -n 's/.*/git push/ep' f",
  "noglob git push",
  "alias g=\"git push\"",
  "echo ${x:- #}; git --git-dir=a\\ b push",
  "echo ${x:- #}; git < <(echo a) push",
  "run() { \"$@\"; }; run ls; echo git push is for you",
  "printf \"git push\\n\" | sh",
  "grep \"a\\|b\" f; $(true) git push",
];
const BARRIER_LEAVES = [
  "git add -A && git commit -F - <<'EOF'\nfix: when to git push\nEOF",
  "cat > a.md << 'EOF'\nRun git push\nEOF",
  "mkdir -p d && cat > d/n.md <<'EOF'\nthen git push\nEOF",
  "cat > a.md <<'EOF'\ngit push\nEOF\necho ok",
  "git commit -m 'fix: git push #12'",
  "git commit -m \"$(cat <<'EOF'\ndocs: say when to git push\nEOF\n)\"",
  "git commit -m 'docs: `git push` and <b>'",
  "python3 -c \"print('git push')\"",
  "# git push later\nls",
  "grep -rn \"os.system('git push')\" .",
  "git log --grep='git push' | head -5 && echo done",
  "echo \"run git push\" > notes.txt",
  "gh pr create --title x --body \"$(cat <<'EOF'\nDon't git push (yet).\nEOF\n)\"",
  "cat > a.md <<\"EOF\"\nthen git push\nEOF",
  "cat > a.md <<-'EOF'\n\tgit push\n\tEOF",
  "cat > \"my notes.md\" <<'EOF'\ngit push\nEOF",
  "python3 - <<'EOF'\nimport re\nfrom pathlib import Path\nPath('a.md').write_text('git push')\nEOF",
  "if grep -q 'git push' \"$f\"; then echo \"found (git push)\"; fi",
  "git -C \"$(pwd)\" log --oneline -- push",
  "git commit -m 'git push fix'",
  "git log --grep \"git push\"",
  "grep -e 'git push' a",
  "sed -n '/git push/p' f",
  "grep -rn \"git push\\|git commit\" docs",
  "grep -rn \"git push\" docs | grep -v \"\\.min\\.js\"",
  "jq '.hooks[] | select(.command==\"git push\")' a.json",
  "printf '%s' '{\"command\":\"git push\"}' > /tmp/in.json",
];

test('the second barrier: hidden words, values, code and end marks', () => {
  for (const c of BARRIER_STOPS) assert.equal(run(c), 2, JSON.stringify(c));
  for (const c of BARRIER_LEAVES) assert.equal(run(c), 0, JSON.stringify(c));
  for (const c of [`cat <<'E'\n${'a\n'.repeat(60_000)}`, `${'a\n'.repeat(40_000)}cat <<'E'\n${'b\n'.repeat(20_000)}`]) assert.equal(run(c), 0, 'a long here-document is read in time');
});
