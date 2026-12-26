// Writes to a repository on GitHub that go past git's push (plugin/scripts/github_writes.py, decision 0057): a read
// goes on, talk about the work goes on, and any other write is left to the user, a kind nobody listed included.
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync } from 'node:fs';
import { makeWorld, plan, run, seed } from './guard-helpers.js';

const made = [];
after(() => { for (const d of made) rmSync(d, { recursive: true, force: true }); });
const w = makeWorld(made);
seed(w, 'plans', `${w.session}.json`, plan({ state: 'confirmed' }));
const shell = (command, { agent = false, tool = 'Bash', env = {} } = {}) => run(w, 'shell', { tool_name: tool, tool_input: { command }, ...(agent ? { agent_id: 'a1' } : {}) }, { env });
const LEFT = /changes a repository on GitHub, and that is the user's to do/;
const API = 'https://api.github.com';

const STOPPED = [
  'gh api -X PUT repos/o/r/contents/a -f message=x', 'gh api repos/o/r/git/refs/heads/main -X PATCH -f sha=x', 'gh api --method=DELETE repos/{owner}/{repo}/git/refs/heads/x', 'gh api -X put /repos/o/r/contents/a', 'gh api repos/o/r/merges -f base=main -f head=x',
  'gh api -X PUT repos/o/r/pulls/3/merge', 'gh api -X PUT repos/o/r/pulls/3/update-branch', 'gh api -X PUT repos/o/r/pulls/3/something-new', 'gh api -X POST repos/o/r/something-new', 'gh api -X PATCH repos/o/r', 'gh api -X PUT repos/o/r/issues/../contents/a', 'gh api -X PUT repos/o/r/issues/%2e%2e/contents/a',
  'gh api -X PUT repositories/5/contents/a', 'gh api -X POST user/repos -f name=x', `gh api -X PUT ${API}/repos/o/r/contents/a`, 'M=PUT; gh api -X "$M" repos/o/r/contents/a', 'gh api -X "$M" repos/o/r/contents/a', 'gh api -X PUT "repos/$REPO/contents/a"',
  'gh pr merge 3 --squash', 'gh pr update-branch 3', 'gh pr revert 3', 'gh pr close 3 -d', 'gh pr close 3 --delete-branch', 'gh repo sync o/r', 'gh repo delete o/r --yes', 'gh repo edit --visibility public', 'gh repo create x --public', 'gh issue develop 3', 'gh workflow run x.yml', 'gh run rerun 5', 'gh secret set A -b x', 'gh release create v1', 'gh release upload v1 a.zip', 'gh something-new write',
  "gh api graphql -f query='mutation { mergePullRequest(input: {pullRequestId: \"x\"}) { clientMutationId } }'", "gh api graphql -f query='mutation M($i: X!) { createCommitOnBranch(input: $i) { commit { oid } } }'", "gh api graphql -f query='mutation { addComment(input: {}) { x } updateRef(input: {}) { x } }'", 'gh api graphql -F query=@q.graphql', 'gh api graphql --input q.json',
  `curl -X PUT ${API}/repos/o/r/contents/a -d @x`, `curl -d @x ${API}/repos/o/r/merges`, `curl --request PATCH --url=${API}/repos/o/r/git/refs/heads/main`, 'curl -T a.zip https://uploads.github.com/repos/o/r/releases/1/assets', 'curl --data-binary @p https://github.com/o/r.git/git-receive-pack', `curl -X put ${API}/repos/o/r/contents/a`,
  `curl -d x ${API}/repos/o/r/issues ${API}/repos/o/r/merges`, `wget --method=PUT --body-file=x ${API}/repos/o/r/contents/a`, `http PUT ${API}/repos/o/r/contents/a message=x`, `http ${API}/repos/o/r/merges base=main`, `U=${API}/repos/o/r/contents/a; curl -X PUT "$U"`,
  `bash -c 'gh pr merge 3'`, `sudo -u me gh pr merge 3`, `python3 -c "import subprocess; subprocess.run(['gh', 'pr', 'merge', '3'])"`,
];
const GOES_ON = [
  'gh api repos/o/r/contents/a', 'gh api -X GET repos/o/r/merges -f a=b', 'gh api --method HEAD repos/o/r', 'gh pr view 3', 'gh pr checkout 3', 'gh pr checks 3', 'gh run watch 5', 'gh release download v1', 'gh repo clone o/r', 'gh auth status', 'gh pr merge --help', 'gh',
  'gh issue create -t x -b y', 'gh issue comment 3 -b "please merge"', 'gh issue close 3', 'gh label create bug', 'gh pr create --fill', 'gh pr comment 3 -b x', 'gh pr review 3 --approve', 'gh pr edit 3 --add-label x', 'gh pr close 3', 'gh pr ready 3', 'gh gist create a.md', 'gh project item-add 1 --url x',
  'gh api repos/o/r/issues -f title=x', 'gh api repos/{owner}/{repo}/issues/3/comments -f body=x', 'gh api -X PATCH repos/o/r/pulls/3 -f title=x', 'gh api repos/o/r/pulls -f title=x -f head=a -f base=main', 'gh api repos/o/r/pulls/3/reviews -f event=APPROVE', 'gh api -X DELETE repos/o/r/labels/x', 'gh api "repos/$REPO/issues/3/comments" -f body=x',
  "gh api graphql -f query='{ viewer { login } }'", "gh api graphql -f query='mutation { addComment(input: {body: \"merge(me)\"}) { clientMutationId } }'", "gh api graphql -f query='mutation($i: ID!) { resolveReviewThread(input: {threadId: $i}) { thread { id } } }'",
  `curl ${API}/repos/o/r/contents/a`, `curl -G -d q=x ${API}/search/issues`, `curl -d '{"body":"x"}' ${API}/repos/o/r/issues/3/comments`, 'curl -X PUT https://example.com/repos/o/r/contents/a', 'curl -X POST https://github.com/login/device/code -d a=b', 'curl -LO https://github.com/o/r/archive/main.zip', `wget ${API}/repos/o/r`, 'curl -X POST https://notgithub.com/repos/o/r/merges', 'grep -rn "gh pr merge" docs',
];

test('a write to a repository that is no talk about the work is left to the user', () => {
  for (const command of STOPPED) for (const agent of [false, true]) assert.equal(shell(command, { agent }).status, 2, command);
  assert.match(shell('gh pr merge 3').err, LEFT);
  assert.match(shell(`curl -X PUT ${API}/repos/o/r/contents/a -d @x`).err, LEFT);
  assert.equal(shell('gh pr merge 3', { env: { DOVESTAR_ALLOW_PUSH: '1' } }).status, 0, 'where pushes are allowed');
});

test('a read, and talk about the work, go on', () => {
  for (const command of GOES_ON) assert.equal(shell(command).status, 0, command);
});

test('PowerShell: the same, one part of the line at a time', () => {
  const ps = (command) => shell(command, { tool: 'PowerShell' }).status;
  for (const command of ['gh pr merge 3', 'cd x; gh.exe api -X PUT repos/o/r/contents/a', '(gh pr merge 3)', `Invoke-RestMethod -Method Put -Uri ${API}/repos/o/r/contents/a -Body $b`, `irm "${API}/repos/o/r/merges" -Body $b -Method Post`, `iwr -Uri ${API}/repos/o/r/contents/a -Method DELETE`, `curl.exe -X PUT ${API}/repos/o/r/contents/a`]) assert.equal(ps(command), 2, command);
  for (const command of ['gh pr view 3', 'gh issue comment 3 -b x', `Invoke-RestMethod ${API}/repos/o/r/contents/a`, `irm -Method Get -Uri ${API}/repos/o/r`, `irm -Method Post -Uri ${API}/repos/o/r/issues -Body $b`, 'irm -Method Post -Uri https://example.com/x -Body $b', 'Get-Content gh-notes.txt']) assert.equal(ps(command), 0, command);
});

test('the GitHub connector: its writes to code are left to the user, also when the work is done', () => {
  const own = makeWorld(made);
  const call = (tool, env = {}) => run(own, 'delivery', { tool_name: tool, tool_use_id: 't', tool_input: { owner: 'o', repo: 'r' } }, { env });
  for (const name of ['push_files', 'create_or_update_file', 'delete_file', 'create_branch', 'merge_pull_request', 'update_pull_request_branch', 'create_repository', 'fork_repository', 'actions_run_trigger', 'create_pull_request_with_copilot', 'something_new']) {
    assert.match(call(`mcp__github__${name}`).err, LEFT, name);
    assert.match(call(`mcp__team_GitHub_2__${name}`).err, LEFT, `${name}, another connector's prefix`);
  }
  for (const name of ['get_file_contents', 'list_commits', 'search_code', 'pull_request_read', 'issue_write', 'add_issue_comment', 'pull_request_review_write', 'create_pull_request', 'update_pull_request', 'label_write']) assert.doesNotMatch(call(`mcp__github__${name}`).all, LEFT, name);
  assert.doesNotMatch(call('mcp__github__push_files', { DOVESTAR_ALLOW_PUSH: '1' }).all, LEFT);
  assert.doesNotMatch(call('mcp__drive__push_files').all, LEFT, 'another service');
});

// What the independent checkers of 0.10.3 got past the first form of the rule, and what it stopped for nothing.
const LATER_STOPS = [
  "gh api graphql -f query='mutation { addComment(input: {body: \"a\\\" \"}) {x} mergePullRequest(input: {pullRequestId: \"x\"}) {x} }' ",
  "gh api graphql -f query='mutation { mergePullRequest,(input: {}) {x} }'",
  "gh api graphql -F query=@merge.graphql -f body='add_comment(x)'",
  "gh api graphql --input q.json -f body='add_comment(x)'",
  "gh api graphql -f query=\"$(cat m)\" -f body='add_comment(x)' ",
  "gh api graphql -f query='query A { x } #x\nmutation M { mergePullRequest(input:{}) {x} }'",
  "gh api graphql -f query='mutation { updateIssue(input: {agentAssignment: {}}) {x} }'",
  "curl --req DELETE https://api.github.com/repos/o/r/git/refs/heads/x",
  "wget --meth=DELETE https://api.github.com/repos/o/r/git/refs/heads/x",
  "curl -K cfg https://api.github.com/repos/o/r/contents/a",
  "curl -d @p https://github.com/login/oauth/../../o/r.git/git-receive-pack",
  "curl --globoff -X PUT \"https://api.github.com/repos/o/r/issues/{.}{.}/contents/a\"",
  "curl -X PUT https://api.github.com./repos/o/r/contents/a",
  "curl -X PUT https://u:p@api.github.com/repos/o/r/contents/a",
  "curl -X PUT \"$API/repos/o/r/contents/a\" -d x",
  "curl -iXPUT https://api.github.com/repos/o/r/contents/a",
  "curl -sST f https://api.github.com/repos/o/r/contents/a -G",
  "curl --url https://api.github.com/repos/o/r/merges --json x",
  "gh api -iXPUT repos/o/r/contents/a",
  "gh api -X=PUT repos/o/r/contents/a",
  "gh api --newopt repos/o/r",
  "gh -R o/r pr merge 3",
  "gh pr -R o/r merge 3",
  "gh pr merge 3 -b --help",
  "gh alias set m 'pr merge 3 --squash' && gh m",
  "gh alias set m '!git x'",
  "gh m 3",
  "gh m",
  "gh issue edit 3 --add-assignee @copilot",
  "gh issue create -a @copilot -t x",
  "gh api repos/o/r/issues/3/assignees -f 'assignees[]=copilot-swe-agent[bot]'",
  "gh api -X PUT -f a=b repos/o/r/contents/a",
  "gh api repos/o/r/contents/a --input c.json",
  "gh pr close 3 -d",
  "curl -X DELETE https://api.github.com/repos/o/r/git/refs/heads/a --next -X GET https://api.github.com/repos/o/r",
  "curl -G -d x https://api.github.com/repos/o/r --next -d y https://api.github.com/repos/o/r/merges",
  "curl -X PUT 'https://{api}.github.com/repos/o/r/contents/a'",
  "curl -X PUT https://api%2egithub.com/repos/o/r/contents/a",
  "curl --js x https://api.github.com/repos/o/r/merges",
  "wget --post-d x https://api.github.com/repos/o/r/merges",
  "wget --post-f=x https://api.github.com/repos/o/r/merges",
  "wget2 --method=PUT https://api.github.com/repos/o/r/contents/a",
  "httpie PUT https://api.github.com/repos/o/r/contents/a",
  "http --raw x https://api.github.com/repos/o/r/merges",
  "gh api -if base=main repos/o/r/merges",
  "hub release create x",
  "hub api -XPUT repos/o/r/contents/a",
  "curl -d '{\"query\":\"mutation { mergePullRequest(input:{}) {x} }\"}' https://api.github.com/graphql",
  "gh pr -b list merge 5",
  "gh -XDELETE api repos/o/r/git/refs/heads/x",
  "gh release -t view create v1",
  "gh extension exec m",
  "gh issue edit 3 -a=@copilot",
  "gh issue create -t x -wa@copilot",
  "gh api repos/o/r/issues -f title=x -F \"agent_assignment[target_repo]=o/r\"",
  "curl -X POST --request-target /repos/o/r/merges https://api.github.com/repos/o/r/issues",
  "curl -X PUT 'https://{api.github.com,example.org}/repos/o/r/contents/a'",
  "curl -X PUT https:///api.github.com/repos/o/r/contents/a",
  "curl -G -d x https://api.github.com/repos/o/r/issues -: -d y https://api.github.com/repos/o/r/merges",
  "curl -X PUT 'https://api.gith[u-u]b.com/repos/o/r/contents/a'",
  "wget --method=PUT https:///api.github.com/repos/o/r/contents/a",
  "hub pull-request -p",
  "http PUT https://api.github.com/repos/o/r/contents/a a=b --auth GET",
  "http -a GET https://api.github.com/repos/o/r/merges base=main",
  "gh api graphql -f query='mutation { ...q mergePullRequest(input:{}) {x} } fragment q on Mutation { addStar(input:{}) {x} }'",
  "gh api graphql -f query='mutation { updateOrganizationCopilotCodeReviewPolicy(input:{}) {x} }'",
  "gh -XDELETE api repos/o/r",
];
const LATER_GO_ON = [
  "gh api -f body=x repos/o/r/issues/3/comments",
  "gh api --input c.json repos/o/r/issues/3/comments",
  "gh api -f query='{ viewer { login } }' graphql",
  "curl -d '{\"text\":\"https://github.com/o/r/pull/3\"}' https://hooks.slack.com/x",
  "curl -d '{\"body\":\"see https://github.com/o/r\"}' https://api.github.com/repos/o/r/issues/3/comments",
  "curl -H \"Referer: https://github.com/x\" -X POST https://example.com/a",
  "curl -e https://github.com/o -d a=b https://example.com",
  "gh issue create -t \"Copilot bug\" -b \"assign copilot\"",
  "gh pr -R o/r view 3",
  "gh alias set v \"pr view\"",
  "gh alias list",
  "gh pr edit 3 --add-reviewer x",
  "curl -sSL -H \"Authorization: Bearer $T\" https://api.github.com/repos/o/r/commits",
  "curl --retry 3 --connect-timeout 5 --fail -o x https://api.github.com/repos/o/r",
  "gh api repos/o/r/issues --paginate -q \".[].number\"",
  "gh run list",
  "gh issue develop 3 --list",
  "gh pr create -t x -b \"$(cat b.md)\"",
  "gh api graphql -f query='query($o:String!){repository(owner:$o,name:\"x\"){id}}' -f o=x",
  "gh co 1",
  "curl -X POST https://api.github.com/repos/o/r/labels/good%20first%20issue",
  "curl -d '{\"query\":\"{ viewer { login } }\"}' https://api.github.com/graphql",
  "gh api graphql -f query='mutation($b:String!){addComment(input:{body:$b}){clientMutationId}}' -f b='please merge (see main)'",
  "http GET https://api.github.com/repos/o/r/issues",
  "gh issue create -t \"copilot\" -b \"x\"",
  "gh issue edit 3 --add-label copilot",
  "gh label create copilot",
  "gh pr edit 3 --add-reviewer @copilot",
  "gh pr create --reviewer copilot",
  "gh copilot suggest \"x\"",
  "curl -X POST \"$BASE/repos/import\" -d @x.json",
  "curl -d a=b \"$API/repos/42/items\"",
  "wget -Orelease.zip https://github.com/o/r/x.zip",
  "http https://api.github.com/repos/o/r",
  "xh api.github.com/repos/o/r",
  "gh ext list",
  "gh cs list",
  "gh skill search x",
  "curl -X POST https://api.github.com/repos/o/r/labels/good%20first%20issue",
  "curl --fail-with-body -X POST https://api.github.com/repos/o/r/issues -d @x",
  "curl -s https://api.github.com/repos/o/r/pulls/3",
  "gh pr merge --help",
  "gh issue view 3 --comments",
  "gh pr list --assignee @me",
  "http https://api.github.com/repos/o/r/git/refs",
  "gh completion -s bash",
  "gh browse --no-browser",
  "gh browse -n 3",
  "gh browse --branch main",
  "gh status --org o",
  "gh status -e o/x",
  "gh copilot -p \"why\"",
];
const POWERSHELL_STOPS = [
  "$u='https://api.github.com/repos/o/r/contents/a'; irm $u -Method Put -Body $b",
  "$p=@{Uri='https://api.github.com/repos/o/r/merges';Method='Post'}; irm @p",
  "irm https://api.github.com/repos/o/r/git/refs/heads/x -CustomMethod DELETE",
  "gh alias set m \"pr merge\"",
  "gh pr -R o/r merge 3",
  "curl.exe -sXPUT https://api.github.com/repos/o/r/contents/a",
  "curl.exe -sd x https://api.github.com/repos/o/r/merges",
  "wget.exe --post-data=x https://api.github.com/repos/o/r/merges",
  "http PUT https://api.github.com/repos/o/r/contents/a",
  "irm https://api.github.com/repos/o/r/contents/a -CustomMethod PUT",
  "$u='https://api.github.com/repos/o/r/merges'; irm $u -Method Post",
  "Start-Process gh 'pr','merge','1'",
  "Start-Process gh -ArgumentList 'pr','merge','1'",
  "curl https://api.github.com/repos/o/r/contents/a -Method PUT -Body $b",
  "if (Get-Command gh -ErrorAction SilentlyContinue) { gh pr merge 3 }",
  "gh pr merge 3 --subject install",
];
const POWERSHELL_GOES_ON = [
  "gh pr -R o/r view 3",
  "irm https://api.github.com/repos/o/r/contents/a",
  "irm -Method Get -Uri https://api.github.com/repos/o/r",
  "$b='x'; irm -Method Post -Uri https://api.github.com/repos/o/r/issues -Body $b",
  "git clone -b main https://github.com/o/r",
  "gh issue create -t x -b 'see https://github.com/o/r'",
  "npm i -D https://github.com/o/r",
  "curl.exe -L -f https://github.com/o/r/x.zip",
  "gh pr -R o/r view 3",
  "echo \"use gh pr merge\"",
  "curl.exe -L -f https://github.com/o/r/x.zip",
  "curl https://api.github.com/repos/o/r",
  "iwr https://github.com/o/r/archive/main.zip -OutFile m.zip; Write-Host \"done\" -ForegroundColor Green",
  "New-Item -ItemType Directory -Force d | Out-Null; iwr https://github.com/o/r/archive/main.zip -OutFile m.zip; Expand-Archive -Force m.zip d",
  "git checkout -b x; Invoke-RestMethod https://api.github.com/repos/o/r",
  "if (Get-Command gh -ErrorAction SilentlyContinue) { gh --version }",
  "if ($x) { gh --version }",
  "Install-Module gh -Force",
  "choco install gh -y",
  "Select-String -Path docs/*.md -Pattern \"gh pr merge\"",
];

test('hidden methods, hosts, options and queries are seen; links in a text are not taken for the address', () => {
  for (const command of LATER_STOPS) assert.equal(shell(command).status, 2, command);
  for (const command of LATER_GO_ON) assert.equal(shell(command).status, 0, command);
  for (const command of POWERSHELL_STOPS) assert.equal(shell(command, { tool: 'PowerShell' }).status, 2, command);
  for (const command of POWERSHELL_GOES_ON) assert.equal(shell(command, { tool: 'PowerShell' }).status, 0, command);
});

test('the connector: odd names, the coding agent, and a quiet chat', () => {
  const own = makeWorld(made);
  const call = (at, tool, input = {}) => run(at, 'delivery', { tool_name: tool, tool_use_id: 't', tool_input: input });
  for (const name of ['push-files', 'ui_push_files', 'apply_review_suggestion', 'pushFiles', 'get_or_create_branch']) assert.match(call(own, `mcp__github__${name}`).err, LEFT, name);
  for (const name of ['request_copilot_review', 'actions_get', 'projects_list', 'subscribe_pr_activity', 'authenticate']) assert.doesNotMatch(call(own, `mcp__github__${name}`).all, LEFT, name);
  assert.match(call(own, 'mcp__github__issue_write', { assignees: ['copilot-swe-agent[bot]'] }).err, LEFT);
  assert.match(call(own, 'mcp__github__issue_write', { assignees: [{ login: 'copilot' }] }).err, LEFT);
  assert.doesNotMatch(call(own, 'mcp__github__issue_write', { title: 'copilot', body: 'assign copilot' }).all, LEFT);
  assert.doesNotMatch(call(own, 'mcp__github__issue_write', { assignees: ['octocat'] }).all, LEFT);
  const quiet = makeWorld(made, { quiet: true });
  assert.match(call(quiet, 'mcp__github__push_files').err, /Turn on Dovestar's guards here/, 'a quiet chat asks there too');
  assert.equal(call(quiet, 'mcp__github__issue_write').status, 0);
});
