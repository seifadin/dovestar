// Compares the guard's list of Gitea writes that go on (plugin/scripts/site_writes/gitea.py) with what Gitea itself
// publishes: every request of its web interface, each under a subject. Run it when a release is prepared; it needs the
// internet, so no hook and no test runs it. It fails when a write goes on that is about something else than issues,
// pull requests, notifications or a text's markup, and lists the writes about those that are stopped, to be looked at.
// GitHub has a script of its own (github-writes.js), since it publishes permissions. GitLab, Bitbucket, the sites' own
// programs and the connectors' tools publish no such list: they are listed by name, from their documentation and source.
// Usage: node scripts/site-writes.js [the published file, already downloaded]
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

const PUBLISHED = 'https://raw.githubusercontent.com/go-gitea/gitea/main/templates/swagger/v1-swagger.generated.json';
const SCRIPTS = join(import.meta.dirname, '..', 'plugin', 'scripts');
const TALK = ['issue', 'notification', 'miscellaneous'];
const OF_PULLS = /^\/repos\/\{owner\}\/\{repo\}\/pulls(?:$|\/(?:\{index\}|comments))/;   // Gitea keeps these under "repository"
const STOPPED_ON_PURPOSE = /\/(?:merge|merge-queue|update)$|^\/token$/;   // a merge or a branch, and the sign-in itself
const HARMLESS = /^\/(?:user\/(?:starred|subscriptions)|repos\/\{owner\}\/\{repo\}\/subscription|orgs\/\{org\}\/labels)/;

const read = async () => {
  if (process.argv[2]) return readFileSync(process.argv[2], 'utf8');
  const answer = await fetch(PUBLISHED, { signal: AbortSignal.timeout(60_000) });
  if (!answer.ok) throw new Error(`${PUBLISHED}: ${answer.status}`);
  return answer.text();
};

const writes = Object.entries(JSON.parse(await read()).paths).flatMap(([path, verbs]) => Object.entries(verbs)
  .filter(([verb]) => ['put', 'post', 'patch', 'delete'].includes(verb)).map(([verb, { tags }]) => ({ verb, path, tags: tags ?? [] })));
if (writes.length < 100) throw new Error(`only ${writes.length} writes found: the published file has another form now`);

const program = 'import json, sys\nfrom site_writes import gitea as g\nprint(json.dumps([g.place_goes_on(p) for p in json.load(sys.stdin)]))';
const judged = spawnSync('python3', ['-B', '-c', program], {
  input: JSON.stringify(writes.map((w) => w.path.replace(/\{\w+\}/g, '1'))), encoding: 'utf8', env: { ...process.env, PYTHONPATH: SCRIPTS },
});
if (judged.status !== 0) throw new Error(judged.stderr);
const goesOn = JSON.parse(judged.stdout);
const talk = ({ path, tags }) => (tags.some((t) => TALK.includes(t)) || OF_PULLS.test(path) || HARMLESS.test(path)) && !STOPPED_ON_PURPOSE.test(path);

const wrong = writes.filter((w, i) => goesOn[i] && !talk(w));
const fresh = writes.filter((w, i) => !goesOn[i] && talk(w));
const shown = ({ verb, path, tags }) => `${verb.toUpperCase()} ${path} (${tags.join(', ')})`;
for (const w of wrong) console.log(`✗ goes on, and is no talk: ${shown(w)}`);
for (const w of fresh) console.log(`? stopped, and may be talk: ${shown(w)}`);
console.log(`${wrong.length ? '✗' : '✓'} Gitea: ${writes.length} writes published, ${goesOn.filter(Boolean).length} go on, ${fresh.length} to look at.`);
process.exitCode = wrong.length ? 1 : 0;
