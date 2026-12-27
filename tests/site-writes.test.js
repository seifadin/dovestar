// Writes to a repository on GitLab, Gitea or Forgejo, and Bitbucket that go past git's push (plugin/scripts/site_writes/,
// decision 0061): the same three steps as on GitHub (github-writes.test.js). A read goes on, talk about the work goes
// on, and any other write is left to the user, a kind nobody listed included.
import { test, after } from 'node:test';
import assert from 'node:assert/strict';
import { rmSync } from 'node:fs';
import { makeWorld, plan, run, seed } from './guard-helpers.js';

const made = [];
after(() => { for (const d of made) rmSync(d, { recursive: true, force: true }); });
const w = makeWorld(made);
seed(w, 'plans', `${w.session}.json`, plan({ state: 'confirmed' }));
const shell = (command, { tool = 'Bash', env = {} } = {}) => run(w, 'shell', { tool_name: tool, tool_input: { command } }, { env });
const left = (site) => new RegExp(`changes a repository on ${site}, and that is the user's to do`);
const each = (site, stopped, goesOn) => {
  for (const command of stopped) assert.match(shell(command).err, left(site), command);
  for (const command of goesOn) assert.equal(shell(command).status, 0, `${command}: ${shell(command).err}`);
};
const V4 = 'https://gitlab.com/api/v4/projects';
const OWN = 'https://git.example.org/api/v4/projects';

test('glab: its writes past issues and merge requests are left to the user', () => {
  each('GitLab', [
    'glab mr merge 3', 'glab mr accept 3', 'glab mr rebase 3', 'glab -R o/r mr merge 3', 'glab mr -R o/r merge 3', 'glab ci run', 'glab pipeline run', 'glab ci retry 5', 'glab ci cancel pipeline 5', 'glab release create v1', 'glab repo create x', 'glab project delete o/r', 'glab repo members add x', 'glab variable set A b', 'glab schedule run 5', 'glab mr for 3', 'glab stack sync', 'glab something new', 'glab mr something-new', 'glab --newopt x mr merge 3',
    'glab mr note 3 -m --help -m /merge', 'glab repo delete x -m --help', 'glab mr create --fill', 'glab mr create -f -y', 'glab mr create -yf', 'glab mr create -t x --push', 'glab mr new --fill --push=true', 'glab mr create -t x --create-source-branch', 'glab mr create -i 5', 'glab mr create -t x -d y --auto-merge',
    'glab mr note 3 -m "/merge"', 'glab mr note 3 --message="/rebase"', 'glab mr note create 3 -m "looks good\n/merge"', 'glab issue note 3 -m "/create_merge_request fix"', 'glab mr update 3 -d "text\n/run_pipeline"', 'glab mr note 3 -m "@duo-developer-acme please fix this"', 'glab issue update 3 --assignee duo-developer-acme',
    'glab api -X PUT projects/:id/merge_requests/3/merge', 'glab api projects/5/repository/commits -f branch=x', 'glab api -X POST projects/o%2Fr/repository/branches', 'glab api projects/5/merge_requests/3/notes -f body=/merge', 'glab api -X PUT projects/5/something-new', 'glab api --newopt projects/5',
    "glab api graphql -f query='mutation { mergeRequestAccept(input: {}) { x } }'", "glab api graphql -f query='mutation { createNote(input: {}) { x } }' -f body=/merge", 'glab api graphql --input q.json', "glab alias set m 'mr merge'", "glab alias set m '!git x'",
    'bash -c "glab mr merge 3"', `python3 -c "import subprocess; subprocess.run(['glab', 'mr', 'merge', '3'])"`,
  ], [
    'glab', 'glab mr list', 'glab mr view 3', 'glab mr diff 3', 'glab mr checkout 3', 'glab mr merge --help', 'glab repo fork x --clone=false --help', 'glab ci status', 'glab ci view', 'glab ci lint', 'glab job artifact main build', 'glab release download v1', 'glab repo clone o/r', 'glab repo view', 'glab auth status', 'glab variable list', 'glab co 3', 'glab stack save -m x', 'glab stack list', 'glab search semantic x',
    'glab mr create -t x -d y', 'glab mr create --fill --push=false', 'glab mr create -i 5 -s mine', 'glab mr note 3 -m "please merge"', 'glab mr note 3 -m "see /merge/docs and src/merge"', 'glab mr approve 3', 'glab mr close 3', 'glab mr update 3 --ready', 'glab issue create -t x -d "a/merge"', 'glab issue note 3 -m "/close"', 'glab label create -n bug', 'glab incident close 3', 'glab todo done 5',
    'glab api projects/5/merge_requests', 'glab api -X GET projects/5/repository/branches -f a=b', 'glab api projects/:fullpath/issues -f title=x', 'glab api projects/o%2Fr/merge_requests/3/notes -f body=x', 'glab api -X POST projects/5/merge_requests/3/approve', "glab api graphql -f query='{ currentUser { username } }'", "glab api graphql -f query='mutation { createNote(input: {body: \"x\"}) { note { id } } }'", "glab alias set v 'mr view'",
  ]);
  assert.match(shell('glab stack save --no-verify -m x').err, /skipping the project's own hooks/);
  assert.equal(shell('glab mr merge 3', { env: { DOVESTAR_ALLOW_PUSH: '1' } }).status, 0, 'where pushes are allowed');
});

test('GitLab by a web request, also on a server of one\'s own', () => {
  each('GitLab', [
    `curl -X PUT ${V4}/5/merge_requests/3/merge`, `curl -X PUT ${OWN}/5/merge_requests/3/merge`, `curl --data @c.json ${OWN}/o%2Fr/repository/commits`, `curl -X DELETE "$CI_API_V4_URL/projects/5/repository/branches/x"`, `curl -X POST "$GITLAB_URL/api/v4/projects/5/pipeline?ref=main"`, `curl -d body=/merge ${V4}/5/merge_requests/3/notes`, `curl -d '{"body":"/merge"}' ${V4}/5/merge_requests/3/notes`, `curl -X POST "${V4}/5/merge_requests/3/notes?body=/merge"`, `curl -X PUT ${V4}/5/issues/../repository/files/a`,
    'curl -d x https://gitlab.example.org/o/r.git/git-receive-pack', `wget --method=PUT ${OWN}/5/merge_requests/3/merge`, `http PUT ${OWN}/5/merge_requests/3/merge`,
  ], [
    `curl ${V4}/5/repository/files/a`, `curl -X GET ${V4}/5 -d a=b`, `curl -d title=x ${OWN}/5/issues`, `curl -d body=x ${V4}/o%2Fr/merge_requests/3/notes`, `curl -d 'source_branch=a&target_branch=b&title=x' ${V4}/5/merge_requests`, 'curl -d a=b https://gitlab.com/oauth/token', 'curl -X PUT http://localhost:8080/api/v4/projects/5/merge_requests/3/merge', 'curl -d x https://chat.example.org/api/v4/posts', 'curl -d \'{"query":"{ currentUser { username } }"}\' https://gitlab.com/api/graphql', 'curl -d "see https://gitlab.com/o/r" https://example.com/x',
  ]);
  const ps = (command) => shell(command, { tool: 'PowerShell' });
  assert.match(ps('glab mr merge 3').err, left('GitLab'));
  assert.match(ps(`irm -Method Put -Uri ${OWN}/5/merge_requests/3/merge`).err, left('GitLab'));
  assert.equal(ps(`irm -Method Post -Uri ${OWN}/5/issues -Body $b`).status, 0);
});

test('Gitea and Forgejo: tea and web requests', () => {
  const api = 'https://git.example.org/api/v1/repos/o/r';
  each('Gitea', [
    'tea pulls merge 3', 'tea pr m 3', 'tea pr clean 3', 'tea releases create v1', 'tea repos create --name x', 'tea org delete x', 'tea --login a pr merge 3', 'tea pr create --agit -t x', 'tea actions secrets create A b', 'tea branches protect main', 'tea something new', 'tea api -X PUT /repos/o/r/contents/a', 'tea-cli pr merge 3',
    `curl -X POST ${api}/pulls/3/merge -d '{"Do":"merge"}'`, `curl -X POST ${api}/pulls/3/update`, `curl -X PUT ${api}/contents/a -d x`, `curl -X POST ${api}/branches -d x`, 'curl -X DELETE https://codeberg.org/api/v1/repos/o/r', 'curl -X POST "$FORGE/api/v1/repos/o/r/merge-upstream"', `curl -X POST ${api}/something-new`,
  ], [
    'tea', 'tea issues', 'tea issues 189', 'tea pulls ls', 'tea pr checkout 3', 'tea clone o/r', 'tea login list', 'tea repos o/r', 'tea releases ls', 'tea actions runs list', 'tea issues create -t x', 'tea comment 3 "please merge"', 'tea pr create -t x', 'tea pr approve 3', 'tea pr close 3', 'tea labels create --name x', 'tea milestones issues add x 3', 'tea api /repos/o/r/contents/a', 'tea api -X POST /repos/{owner}/{repo}/issues -f title=x',
    `curl ${api}/contents/a`, `curl -d x ${api}/issues`, `curl -d x ${api}/issues/3/comments`, `curl -X PATCH ${api}/pulls/3 -d x`, `curl -X POST ${api}/pulls/3/reviews -d x`, 'curl -X POST http://localhost:3000/api/v1/repos/o/r/pulls/3/merge',
  ]);
});

test('Bitbucket: Atlassian\'s twg, and the web interfaces of the cloud and of Data Center', () => {
  const cloud = 'https://api.bitbucket.org/2.0/repositories/ws/r';
  const own = 'https://git.example.org/rest/api/1.0/projects/P/repos/r';
  each('Bitbucket', [
    'twg bb prs merge 42', 'twg bitbucket pull-requests merge 42', 'twg -o json bb --repo ws/r prs merge 42', 'twg bb branch create --name x', 'twg bb branch delete x', 'twg bb commit create -m x', 'twg bb pipeline run --branch main', 'twg bb pipeline rerun-failed 5', 'twg bb pipeline config update --enabled', 'twg bb repo create x', 'twg bb commit report create a b', 'twg bb something new', 'twg --newopt x bb prs merge 3',
    `curl -X POST ${cloud}/pullrequests/3/merge`, `curl -F a=@b ${cloud}/src`, `curl -d x ${cloud}/refs/branches`, `curl -d x ${cloud}/pipelines/`, `curl -X POST ${own}/pull-requests/3/merge?version=1`, `curl -X PUT ${own}/browse/a -F content=@a`, 'curl -d x https://git.example.org/rest/branch-utils/latest/projects/P/repos/r/branches', `curl -X POST ${cloud}/something-new`,
  ], [
    'twg', 'twg bb', 'twg bb prs query', 'twg bb prs get 42', 'twg bb prs merge-status --task x', 'twg bb prs mergeability 42', 'twg bb prs merge --help', 'twg bb repo file a.txt', 'twg bb pipeline latest-failure', 'twg bb pipeline config get', 'twg bb inbox', 'twg bb search prs "x"', 'twg bb prs comment query 42',
    'twg bb prs create --title x --source a', 'twg bb prs approve 42', 'twg bb prs comment create 42 --body "please merge"', 'twg bb prs task create 42 --content x', 'twg bb prs decline 42', 'twg jira workitem create --summary "bb merge"', 'twg confluence content create -t x',
    `curl ${cloud}/src/main/a`, `curl -d x ${cloud}/pullrequests`, `curl -d x ${cloud}/pullrequests/3/comments`, `curl -X POST ${cloud}/pullrequests/3/approve`, `curl -d x ${own}/pull-requests`, `curl -d x ${own}/pull-requests/3/comments`, 'curl -d x https://bitbucket.org/site/oauth2/access_token',
  ]);
});

test('what the first check of these rules found: a long text\'s here-document, plain lists, and words that are no command', () => {
  each('GitLab', [
    "glab mr note 3 -m \"$(cat <<'X'\nlooks good\n/merge\nX\n)\"",
    "glab api projects/5/merge_requests/3/notes -f body=/merge",
    "glab mr update 3 -d /merge"
  ], [
    "glab issue create --title Router --description 'the route \"/tag\" is broken'",
    "glab mr note 5 -m \"the path=/merge is wrong\"",
    "glab issue create --title \"/tag route broken\"",
    "tea issues --state all",
    "tea issues list --labels bug",
    "tea notifications --mine",
    "tea repos --starred",
    "tea pulls --state closed",
    "glab repo archive o/r",
    'glab issue create -t Bug -d "Response was {\\"path\\": \\"/tag\\"}"',
  ]);
  const ps = shell('$base=\'https://gitlab.com/api/v4/projects/5\'; irm -Method Put "$base/merge_requests/3/merge"', { tool: 'PowerShell' });
  assert.match(ps.err, left('GitLab'));
});

test('GitLab: a command in what a program sends is read there too, by its name', () => {
  each('GitLab', [
    "python3 - <<'E'\nimport json, os, requests\npayload={'body':'/merge'}\nrequests.post('https://gitlab.com/api/v4/projects/1/merge_requests/2/notes', json=payload)\nE",
    "python3 - <<'E'\nimport json, os, requests\npayload={}\npayload['body']='/merge'\nrequests.post('https://gitlab.com/api/v4/projects/1/merge_requests/2/notes', json=payload)\nE",
    "node - <<'E'\nconst b='/merge'; await fetch('https://gitlab.com/api/v4/projects/1/merge_requests/2/notes', {method:'POST', body:JSON.stringify({body:b})})\nE",
  ], [
    "python3 - <<'E'\nimport json, os, requests\npayload={'body':'looks good'}\nrequests.post('https://gitlab.com/api/v4/projects/1/merge_requests/2/notes', json=payload)\nE",
    "glab issue update 3 --title /tag",
    "glab api projects/5/issues -f title=/merge",
  ]);
});

test('the connectors: GitLab\'s and Atlassian\'s, in both forms of its tools, and GitHub\'s under another name', () => {
  const own = makeWorld(made);
  const call = (tool, input = {}) => run(own, 'delivery', { tool_name: tool, tool_use_id: 't', tool_input: input });
  const stops = (site, tool, input) => assert.match(call(tool, input).err, left(site), `${tool} ${JSON.stringify(input)}`);
  const goes = (tool, input) => assert.doesNotMatch(call(tool, input).all, /changes a repository on/, `${tool} ${JSON.stringify(input)}`);
  for (const name of ['accept_merge_request', 'add_commit', 'add_branch', 'save_pipeline', 'manage_pipeline', 'fork_repository', 'apply_suggestion', 'start_duo_session', 'create_or_update_file', 'something_new']) stops('GitLab', `mcp__claude_ai_GitLab__${name}`);
  for (const name of ['get_merge_request', 'search', 'save_note', 'save_merge_request', 'save_merge_request_review', 'save_work_item', 'create_issue', 'link_work_items', 'create_merge_request']) goes(`mcp__gitlab__${name}`);
  stops('GitLab', 'mcp__gitlab__save_note', { body: 'fine\n/merge' });
  stops('GitLab', 'mcp__gitlab__save_note', { note: { body: '@duo-developer-acme do it' } });
  for (const name of ['mergeBitbucketRepoPullRequest', 'createBitbucketRepoBranch', 'createBitbucketRepoCommit', 'runBitbucketRepoPipeline', 'somethingBitbucketNew']) {
    stops('Bitbucket', `mcp__claude_ai_Atlassian_Rovo__${name}`);
    stops('Bitbucket', 'mcp__atlassian__executeWrite', { tool: name, arguments: {} });
    stops('Bitbucket', 'mcp__atlassian__executeDestructive', { calls: [{ toolName: name }] });
  }
  for (const name of ['createBitbucketRepoPullRequest', 'approveBitbucketRepoPullRequest', 'requestChangesOnBitbucketRepoPullRequest', 'addBitbucketRepoPullRequestComment', 'setBitbucketRepoPullRequestTaskState', 'getBitbucketRepo']) {
    goes(`mcp__atlassian__${name}`);
    goes('mcp__atlassian__executeWrite', { tool: name });
  }
  goes('mcp__atlassian__createJiraIssue', { summary: 'merge the Bitbucket branch' });
  goes('mcp__atlassian__executeWrite', { tool: 'createJiraIssue', arguments: { summary: 'about Bitbucket pipelines' } });
  stops('Bitbucket', 'mcp__atlassian__bitbucketPullRequest', { action: 'merge' });
  stops('Bitbucket', 'mcp__atlassian__bitbucketRepoContent', { action: 'commit.create' });
  goes('mcp__atlassian__bitbucketPullRequest', { action: 'create' });
  goes('mcp__atlassian__bitbucketRepoContent', { action: 'file.get' });
  stops('Gitea', 'mcp__gitea__pull_request_write', { method: 'merge' });
  goes('mcp__gitea__pull_request_write', { method: 'create' });
  stops('GitHub', 'mcp__code__merge_pull_request', { owner: 'o', repo: 'r' });
  stops('GitHub', 'mcp__code__push_files', { owner: 'o', repo: 'r', branch: 'main', files: [] });
  goes('mcp__drive__create_file', { name: 'x' });
  for (const name of ['whoami', 'my_issues', 'mr_discussions', 'download_job_log']) goes(`mcp__gitlab__${name}`);
  for (const name of ['push_files', 'delete_file', 'create_or_update_file']) stops('GitLab', `mcp__code__${name}`, { project_id: 5, branch: 'x' });
  stops('GitLab', 'mcp__code__create_branch', { project_id: 5, branch: 'x', ref: 'main' });
  goes('mcp__database__create_branch', { project_id: 'x', branch: 'dev' });
  goes('mcp__gitea__actions_run_read');
  for (const name of ['create_pull_request', 'add_comment', 'approve_pull_request']) goes(`mcp__bitbucket__${name}`);
  stops('Bitbucket', 'mcp__bitbucket__merge_pull_request');
  stops('Bitbucket', 'mcp__work__executeWrite', { tool: 'mergeBitbucketRepoPullRequest' });
  goes('mcp__work__executeWrite', { tool: 'createJiraIssue' });
  for (const [tool, input] of [['mcp__docker_hub__createRepository', { name: 'x' }], ['mcp__ecr__create_repository', { name: 'x' }], ['mcp__notes__create_or_update_file', { path: 'a', content: 'x' }]]) goes(tool, input);
});
