// Compares the guard's list of GitHub writes that go on (plugin/scripts/site_writes/github.py) with what GitHub itself
// publishes: which permission each request of its web interface needs. Run it when a release is prepared; it needs the
// internet, so no hook and no test runs it. It fails when a write that goes on needs more than the permission for
// issues or pull requests, and lists the writes with only that permission that are stopped, to be looked at.
// Not compared: gh's commands, GraphQL's changes and the connector's tools, which are listed by name, and a new request
// under issues or in a pull request's comments and reviews that would change a branch with only that permission.
// Usage: node scripts/github-writes.js [the published file, already downloaded]
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

const PUBLISHED = 'https://raw.githubusercontent.com/github/docs/main/src/github-apps/data/fpt-2022-11-28/fine-grained-pat-permissions.json';
const SCRIPTS = join(import.meta.dirname, '..', 'plugin', 'scripts');
const TALK = ['issues', 'pull_requests'];
// Needs only the pull requests permission, and changes a branch or isn't known well enough: stopped on purpose.
const STOPPED_ON_PURPOSE = /\/pulls\/\{pull_number\}\/update-branch$|\/stacks(?:\/|$)/;

const read = async () => {
  if (process.argv[2]) return readFileSync(process.argv[2], 'utf8');
  const answer = await fetch(PUBLISHED, { signal: AbortSignal.timeout(60_000) });
  if (!answer.ok) throw new Error(`${PUBLISHED}: ${answer.status}`);
  return answer.text();
};

const needs = new Map();   // "PUT /repos/…" → the permissions that allow it
for (const [name, group] of Object.entries(JSON.parse(await read()))) {
  for (const { verb, requestPath, access } of group.permissions) {
    if (verb.toLowerCase() === 'get' || access === 'read' || !requestPath.startsWith('/repos/')) continue;
    const key = `${verb.toUpperCase()} ${requestPath}`;
    needs.set(key, [...(needs.get(key) ?? []), name]);
  }
}
if (needs.size < 100) throw new Error(`only ${needs.size} writes found: the published file has another form now`);

const program = 'import json, sys\nfrom site_writes import github as g\nprint(json.dumps([g.place_goes_on(p) for p in json.load(sys.stdin)]))';
const requests = [...needs.keys()];
const judged = spawnSync('python3', ['-B', '-c', program], {
  input: JSON.stringify(requests.map((r) => r.split(' ')[1].replace(/\{\w+\}/g, '1'))), encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS },
});
if (judged.status !== 0) throw new Error(judged.stderr);
const goesOn = JSON.parse(judged.stdout);
const onlyTalk = (r) => needs.get(r).every((name) => TALK.includes(name));

const wrong = requests.filter((r, i) => goesOn[i] && !onlyTalk(r));
const fresh = requests.filter((r, i) => !goesOn[i] && onlyTalk(r) && !STOPPED_ON_PURPOSE.test(r));
for (const r of wrong) console.log(`✗ goes on, and needs ${needs.get(r).join(', ')}: ${r}`);
for (const r of fresh) console.log(`? stopped, and needs only ${needs.get(r).join(', ')}: ${r}`);
console.log(`${wrong.length ? '✗' : '✓'} ${requests.length} writes published, ${goesOn.filter(Boolean).length} go on, ${fresh.length} to look at. Not compared: gh's commands, GraphQL and the connector's tools.`);
process.exitCode = wrong.length ? 1 : 0;
