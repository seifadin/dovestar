// Writes the generated files from the records themselves, each time (never typed by hand):
//   docs/adr/README.md          the decision records
//   practices/README.md         the practice cards, for people
//   practices/index.json        the practice cards, for the plugin (it searches this online), with each card's guards
//   plugin/scripts/guards.json  every guard the Accepted cards name (their `Enforced by` lines), for the hooks
//   plugin/skills/plan/references/ladder.md   only its three generated blocks (the defaults, the fit and the
//                               allowance tables), filled from plugin/scripts/defaults.json; the rest is written by hand
//   plugin/skills/plan/references/practices/   the Accepted Core cards, bundled in the plugin so
//                               every install carries them (each card is written once: practices/)
// The commit hook runs it when anything under docs/adr/, practices/, the bundle, the ladder or the guards' data files is staged; tests/records.test.js and `npm test` fail when a
// committed index differs from what this writes.
//
//   node scripts/records.js            write the indexes
//   node scripts/records.js --check    only compare (exit 1 if a record is unreadable or an index is out of date)
//
// Both kinds of record are NNNN-title.md files: a `# NNNN. Title` heading, `- **Field:** value`
// lines, then fixed `## ` sections (KINDS below).
import { readFileSync, writeFileSync, readdirSync, mkdirSync, rmSync, existsSync, lstatSync, realpathSync } from 'node:fs';
import { join, relative, dirname, sep } from 'node:path';
import { pathToFileURL } from 'node:url';

const REPO = join(import.meta.dirname, '..');
// A record that isn't a regular file (a pipe, a device) would hang or misdirect the read: it is never read.
const isRegular = (p) => lstatSync(p, { throwIfNoEntry: false })?.isFile() === true;
const COMMITLINT = join(REPO, '.commitlintrc.json');
if (!isRegular(COMMITLINT)) throw new Error(`${COMMITLINT} is not a regular file`);
const SCOPES = JSON.parse(readFileSync(COMMITLINT, 'utf8')).rules['scope-enum'][2];

export const KINDS = {
  adr: {
    dir: join(REPO, 'docs', 'adr'),
    fields: {
      Date: /^\d{4}-\d{2}-\d{2}$/,
      Status: /^(Proposed|Accepted|Deprecated|Superseded by \[\d{4}\]\(\d{4}-[a-z0-9-]+\.md\))$/,
      Topic: new RegExp(`^(${SCOPES.join('|')})$`),
    },
    sections: ['Context', 'Decision', 'Alternatives', 'Consequences'],
  },
  practices: {
    dir: join(REPO, 'practices'),
    fields: {
      Priority: /^(Core|Recommended|Situational)$/,
      Category: /^(process|review|testing|security|docs|release|tooling)$/,
      Source: /^\S.{4,}$/,
      'Applies to': /^\S.{4,}$/,
      'Applies when': /^\S.{9,}$/,
      'Applies where': /^\S.{4,}$/,
      Status: /^(Proposed|Accepted|Retired)$/,
    },
    sections: ['Practice', 'Why', 'How to check'],
    // A field that may repeat, one guard per line: `<check> (<stage>, <mode>)`, or exactly `none (judgment)`.
    repeated: { 'Enforced by': /^([a-z][a-z0-9_]*) \(([a-z-]+), (block|warn)\)$/ },
  },
};
export const NONE = 'none (judgment)';

// A file the generated output needs is missing or unreadable: said plainly, never a stack trace.
export class GenerateError extends Error {}

const STAGES = join(REPO, 'plugin', 'scripts', 'stages.json');
const DEFAULTS = join(REPO, 'plugin', 'scripts', 'defaults.json');
const GUARDS = join(REPO, 'plugin', 'scripts', 'guards.json');
const LADDER = join(REPO, 'plugin', 'skills', 'plan', 'references', 'ladder.md');

function readJson(path, what) {
  if (!isRegular(path)) throw new GenerateError(`${relative(REPO, path)} is missing (${what}); it is not written by this script`);
  try {
    return JSON.parse(readFileSync(path, 'utf8'));
  } catch (e) {
    throw new GenerateError(`${relative(REPO, path)} can't be read as JSON: ${e.message}`);
  }
}

// The stages a guard may run at, in order, from plugin/scripts/stages.json: [{name, event, matcher, failClosed}].
export function loadStages(path = STAGES) {
  const data = readJson(path, 'the stages every guard runs at');
  if (!Array.isArray(data.stages) || !data.stages.length || data.stages.some((s) => typeof s.name !== 'string' || typeof s.event !== 'string')) {
    throw new GenerateError(`${relative(REPO, path)}: expected {"stages": [{"name", "event", "matcher"}, ...]}`);
  }
  return data.stages;
}

// The settings and the allowance table for the ladder, from plugin/scripts/defaults.json.
export function loadDefaults(path = DEFAULTS) {
  const data = readJson(path, 'the settings and the allowance the ladder shows');
  const bad = [];
  if (!Array.isArray(data.settings) || !data.settings.length) bad.push('settings');
  else if (data.settings.some((s) => ['label', 'default', 'profileSection'].some((k) => typeof s[k] !== 'string'))) bad.push('settings (label, default, profileSection)');
  if (!Array.isArray(data.allowance) || !data.allowance.length) bad.push('allowance');
  else if (data.allowance.some((a) => typeof a.size !== 'string' || ['agents', 'checkRuns', 'rounds'].some((k) => typeof a[k] !== 'number'))) bad.push('allowance (size, agents, checkRuns, rounds)');
  const limit = (v) => v === null || (Number.isInteger(v) && v >= 0);
  if (!Array.isArray(data.ladderFit) || !data.ladderFit.length) bad.push('ladderFit');
  else if (data.ladderFit.some((r) => typeof r.size !== 'string' || ['files', 'lines', 'surfaces', 'unknowns'].some((k) => !limit(r[k])) || !['low', 'normal', 'high'].includes(r.risk) || typeof r.visible !== 'boolean')) bad.push('ladderFit (size, files, lines, surfaces, unknowns, risk, visible)');
  if (bad.length) throw new GenerateError(`${relative(REPO, path)}: missing or not allowed: ${bad.join(', ')}`);
  return data;
}

export const fieldKey = (name) => name.replace(/ (\w)/g, (_, c) => c.toUpperCase()).replace(/^\w/, (c) => c.toLowerCase());

export function records(kind, dir = KINDS[kind].dir) {
  const { fields } = KINDS[kind];
  return readdirSync(dir)
    .filter((f) => /^\d{4}-.+\.md$/.test(f))
    .sort()
    .map((file) => {
      if (!isRegular(join(dir, file))) return { file, text: '', notFile: true };
      const text = readFileSync(join(dir, file), 'utf8');
      const head = text.match(/^# (\d{4})\. (.+)$/m);
      const r = { file, text, number: head?.[1], title: head?.[2].trim() };
      for (const name of Object.keys(fields)) {
        r[fieldKey(name)] = text.match(new RegExp(`^- \\*\\*${name}:\\*\\* (.+)$`, 'm'))?.[1].trim();
      }
      for (const [name, rule] of Object.entries(KINDS[kind].repeated ?? {})) {
        const lines = [...text.matchAll(new RegExp(`^- \\*\\*${name}:\\*\\* (.+)$`, 'gm'))].map((m) => m[1].trim());
        r[`${fieldKey(name)}Lines`] = lines;
        r[fieldKey(name)] = lines.map((l) => l.match(rule)).filter(Boolean).map((m) => ({ check: m[1], stage: m[2], mode: m[3] }));
      }
      return r;
    });
}

// A card's conditions: the list lines of its Practice section, `- **name:** text *(checked by `check`, …; judgment: why)*`,
// with either mark or both. The rule is written there once: people read it, and guards.json carries it to the gates.
const CONDITION = /^- \*\*([^*]+):\*\* (.+)$/;
const CONDITION_NAME = /^[a-z][a-z0-9-]*$/;
const MARK = /^(.*\S) \*\((?:checked by ((?:`[a-z][a-z0-9_]*`(?:, )?)+))?(?:; )?(?:judgment: (.+))?\)\*$/;
export function conditionsOf(text) {
  const practice = text.split('\n## Practice\n')[1]?.split('\n## ')[0] ?? '';
  return practice.split('\n').filter((l) => /^\s*[-*+] /.test(l)).map((line) => {
    const [, name, rest] = line.match(CONDITION) ?? [];
    const [, said, checks, judgment] = (rest ?? '').match(MARK) ?? [];
    const marked = Boolean(said && (checks || judgment));
    return { line, name, text: said, checks: marked && checks ? [...checks.matchAll(/`([^`]+)`/g)].map((m) => m[1]) : [], judgment: judgment ?? null, marked };
  });
}

// The gates that hold no condition of their own: they run the ones the cards give them, each by its evaluator there.
const CONDITIONS_PY = join(REPO, 'plugin', 'scripts', 'conditions.py');
export const GATES = ['ready_gate', 'ready_gate_shell', 'ready_gate_agents', 'done_gate'];
const evaluators = () => {
  if (!isRegular(CONDITIONS_PY)) throw new GenerateError(`${relative(REPO, CONDITIONS_PY)} is missing (the gates' conditions)`);
  return new Set([...readFileSync(CONDITIONS_PY, 'utf8').matchAll(/^@condition\("(\d{4})", "([a-z0-9-]+)"\)$/gm)].map((m) => `${m[1]}/${m[2]}`));
};

export function conditionProblems(list, known = evaluators()) {
  const out = [];
  const accepted = list.filter((r) => r.status === 'Accepted' && !r.notFile);
  const checks = new Set(accepted.flatMap((r) => r.enforcedBy.map((g) => g.check)));
  const run = new Set();
  for (const r of accepted) {
    const found = conditionsOf(r.text);
    const names = new Set();
    if (!found.length) out.push(`${r.file}: its Practice section names no condition`);
    for (const c of found) {
      if (!CONDITION_NAME.test(c.name ?? '')) out.push(`${r.file}: a condition needs a name ("- **name:** …"): "${c.line.slice(0, 60)}"`);
      else if (names.has(c.name)) out.push(`${r.file}: the condition ${c.name} is there twice`);
      if (!c.marked) out.push(`${r.file}: the condition ${c.name} names neither its check nor why it is judgment`);
      names.add(c.name);
      for (const k of c.checks) if (!checks.has(k)) out.push(`${r.file}: the condition ${c.name} names the check ${k}, which no card has`);
      if (c.checks.some((k) => GATES.includes(k))) {
        run.add(`${r.number}/${c.name}`);
        if (!known.has(`${r.number}/${c.name}`)) out.push(`${r.file}: a gate should check ${c.name}, but conditions.py has no evaluator for it`);
      }
    }
    const named = new Set(found.flatMap((c) => c.checks));
    for (const g of r.enforcedBy) if (!named.has(g.check)) out.push(`${r.file}: no condition names its check ${g.check}`);
  }
  for (const k of known) if (!run.has(k)) out.push(`plugin/scripts/conditions.py: ${k} is on no card's condition for a gate`);
  return out;
}

// What makes a record unreadable for its index, one line each (empty = fine).
// `stages` are the stages a guard may name (loaded from plugin/scripts/stages.json when a card is checked).
export function problems(kind, list = records(kind), stages) {
  const { fields, sections, repeated = {} } = KINDS[kind];
  const out = [];
  const stageNames = Object.keys(repeated).length ? new Set((stages ?? loadStages()).map((s) => s.name)) : null;
  const owners = new Map();   // check name -> the Accepted card that has it
  list.forEach((r, i) => {
    if (r.notFile) { out.push(`${r.file}: not a regular file`); return; }
    const want = String(i + 1).padStart(4, '0');
    if (r.number !== want || !r.file.startsWith(`${want}-`)) out.push(`${r.file}: expected number ${want} (heading and file name)`);
    if (!r.title) out.push(`${r.file}: no "# NNNN. Title" heading`);
    for (const [name, rule] of Object.entries(fields)) {
      if (!r[fieldKey(name)] || !rule.test(r[fieldKey(name)])) out.push(`${r.file}: ${name} missing or not allowed`);
    }
    for (const s of sections) if (!r.text.includes(`\n## ${s}\n`)) out.push(`${r.file}: no "## ${s}" section`);
    for (const [name, rule] of Object.entries(repeated)) {
      const lines = r[`${fieldKey(name)}Lines`] ?? [];
      const none = lines.filter((l) => l === NONE).length;
      if (r.status === 'Accepted' && !lines.length) out.push(`${r.file}: ${name} missing (a card with no check says "${NONE}")`);
      if (none && lines.length > 1) out.push(`${r.file}: ${name} "${NONE}" can't be combined with another line`);
      for (const l of lines) {
        const m = l.match(rule);
        if (l === NONE) continue;
        if (!m) out.push(`${r.file}: ${name} line not allowed: "${l}" (expected "<check> (<stage>, block|warn)" or "${NONE}")`);
        else if (!stageNames.has(m[2])) out.push(`${r.file}: ${name} names an unknown stage "${m[2]}" (stages: ${[...stageNames].join(', ')})`);
      }
      // Only Accepted cards have guards; a check name belongs to one card, once.
      if (r.status === 'Accepted') {
        for (const l of lines) {
          const m = l.match(rule);
          if (!m) continue;
          if (owners.has(m[1])) out.push(`${r.file}: check ${m[1]} is already on ${owners.get(m[1])}`);
          else owners.set(m[1], r.file);
        }
      }
    }
  });
  return out;
}

const cell = (s) => s.replace(/\|/g, '\\|');
const NOTE = (kind) => `<!-- Generated by scripts/records.js from the ${kind === 'adr' ? 'records' : 'cards'} in this folder: never edit by hand. -->`;

function adrIndex(list) {
  const lines = [
    '# Decision records',
    '',
    NOTE('adr'),
    '',
    'Why Dovestar is the way it is: one decision per file; a changed decision gets a new record that supersedes the old one ([CONTRIBUTING.md](../CONTRIBUTING.md)). Topics are the commit scopes.',
    '',
    '| № | Decision | Topic | Date | Status |',
    '|---|---|---|---|---|',
    ...list.map((r) => `| ${r.number} | [${cell(r.title)}](${r.file}) | ${r.topic} | ${r.date} | ${cell(r.status)} |`),
  ];
  return `${lines.join('\n')}\n`;
}

function practicesIndex(list) {
  const lines = [
    '# Practices',
    '',
    NOTE('practices'),
    '',
    'Proven ways of working, one per card. Core cards come with the plugin; the plugin searches the rest through `index.json` in this folder. The card format and how a card is added: [CONTRIBUTING.md](../docs/CONTRIBUTING.md#practice-cards).',
    '',
  ];
  for (const priority of ['Core', 'Recommended', 'Situational']) {
    const mine = list.filter((r) => r.priority === priority);
    if (!mine.length) continue;
    lines.push(`## ${priority}`, '', '| № | Practice | Category | Applies to | Applies when | Status |', '|---|---|---|---|---|---|');
    lines.push(...mine.map((r) => `| ${r.number} | [${cell(r.title)}](${r.file}) | ${r.category} | ${cell(r.appliesTo)} | ${cell(r.appliesWhen)} | ${r.status} |`), '');
  }
  return `${lines.join('\n').trimEnd()}\n`;
}

function practicesJson(list) {
  const keys = ['number', 'title', 'file', ...Object.keys(KINDS.practices.fields).map(fieldKey), ...Object.keys(KINDS.practices.repeated).map(fieldKey)];
  const cards = list.map((r) => Object.fromEntries(keys.map((k) => [k, r[k]])));
  return `${JSON.stringify(cards, null, 2)}\n`;
}

// The cards the plugin carries: Core and Accepted.
export const BUNDLE = join(REPO, 'plugin', 'skills', 'plan', 'references', 'practices');
export const bundled = (list) => list.filter((r) => r.priority === 'Core' && r.status === 'Accepted');
// A bundled card is its source with a note under the heading (card 0010).
const bundledText = (r) => r.text.replace(/^(# .+\n)/, `$1\n<!-- Generated by scripts/records.js from practices/${r.file}: never edit by hand. -->\n`);

// Every guard the Accepted cards name, in stage order, then card number, then check (a Proposed or Retired card has none).
export function guardsJson(list, stages = loadStages()) {
  const at = new Map(stages.map((s, i) => [s.name, i]));
  const guards = list.filter((r) => r.status === 'Accepted').flatMap((r) => r.enforcedBy.map((g) => ({
    check: g.check, card: r.number, file: r.file, priority: r.priority, stage: g.stage, mode: g.mode,
    event: stages[at.get(g.stage)]?.event, matcher: stages[at.get(g.stage)]?.matcher ?? null,
  })));
  guards.sort((a, b) => at.get(a.stage) - at.get(b.stage) || a.card.localeCompare(b.card) || a.check.localeCompare(b.check));
  const conditions = list.filter((r) => r.status === 'Accepted').flatMap((r) => conditionsOf(r.text ?? '')
    .map(({ name, text, checks, judgment }) => ({ card: r.number, name, text, checks, judgment })));
  return `${JSON.stringify({ generatedBy: 'scripts/records.js', generatedFrom: 'practices/*.md', guards, conditions }, null, 2)}\n`;
}

// The ladder's three generated blocks: from the line `<!-- BEGIN generated: NAME (...) -->` to `<!-- END generated: NAME -->`.
const upTo = (v) => (v === null ? 'any' : v === 0 ? 'none' : `up to ${v}`);
const BLOCK_NOTE = 'Generated by scripts/records.js from plugin/scripts/defaults.json: never edit by hand.';
const blockTable = {
  defaults: (d) => ['| Setting | Default | Changed in the profile\'s |', '|---|---|---|', ...d.settings.map((s) => `| ${cell(s.label)} | ${cell(s.default)} | ${cell(s.profileSection)} |`)],
  fit: (d) => ['| Size | Files | Lines | Surfaces | Highest risk | Visible change | Unknowns |', '|---|---|---|---|---|---|---|', ...d.ladderFit.map((r) => `| ${cell(r.size)} | ${upTo(r.files)} | ${upTo(r.lines)} | ${upTo(r.surfaces)} | ${r.risk} | ${r.visible ? 'yes' : 'no'} | ${upTo(r.unknowns)} |`)],
  allowance: (d) => ['| Size | Agents | Check runs | Rounds |', '|---|---|---|---|', ...d.allowance.map((a) => `| ${cell(a.size)} | ${a.agents} | ${a.checkRuns} | ${a.rounds} |`)],
};
export function ladderText(text, defaults = loadDefaults(), file = relative(REPO, LADDER)) {
  let out = text;
  for (const [name, table] of Object.entries(blockTable)) {
    const begin = out.split('\n').filter((l) => l.startsWith(`<!-- BEGIN generated: ${name} (`));
    const endLine = `<!-- END generated: ${name} -->`;
    const ends = out.split('\n').filter((l) => l === endLine).length;
    if (begin.length !== 1 || ends !== 1) {
      throw new GenerateError(`${file}: needs exactly one "<!-- BEGIN generated: ${name} (from plugin/scripts/defaults.json) -->" line and one "${endLine}" line (found ${begin.length} and ${ends})`);
    }
    const from = out.indexOf(begin[0]);
    const to = out.indexOf(endLine);
    if (to < from) throw new GenerateError(`${file}: the "${name}" END line comes before its BEGIN line`);
    out = `${out.slice(0, from + begin[0].length)}\n\n${table(defaults).join('\n')}\n\n${BLOCK_NOTE}\n\n${out.slice(to)}`;
  }
  return out;
}

// Every generated file, path → content.
export function outputs() {
  const adr = records('adr');
  const cards = records('practices');
  if (!isRegular(LADDER)) throw new GenerateError(`${relative(REPO, LADDER)} is missing (the ladder, which holds the generated tables)`);
  return {
    [join(KINDS.adr.dir, 'README.md')]: adrIndex(adr),
    [join(KINDS.practices.dir, 'README.md')]: practicesIndex(cards),
    [join(KINDS.practices.dir, 'index.json')]: practicesJson(cards),
    [GUARDS]: guardsJson(cards),
    [LADDER]: ladderText(readFileSync(LADDER, 'utf8')),
    ...Object.fromEntries(bundled(cards).map((r) => [join(BUNDLE, r.file), bundledText(r)])),
  };
}

// Links that would make writing the bundle reach outside the repository, one line each.
// `files` are the other files written (the indexes): each must be a real file in a folder inside the repository.
export function linkProblems(dir = BUNDLE, root = REPO, files = []) {
  const out = [];
  const real = realpathSync(root);
  const outside = (p) => {
    let parent = dirname(p);
    while (!existsSync(parent)) parent = dirname(parent);
    const where = realpathSync(parent);
    return where !== real && !where.startsWith(real + sep);
  };
  if (outside(dir)) out.push(`${dir}: its folder is outside the repository (through a link)`);
  // a hard link writes through to its other names, so it counts as a link too
  // a pipe, socket or device would hang or misdirect the read, so it counts too
  const linked = (st) => st && (st.isSymbolicLink() || (st.isFile() && st.nlink > 1) || st.isFIFO() || st.isSocket() || st.isCharacterDevice() || st.isBlockDevice());
  for (const f of files) {
    if (outside(f)) out.push(`${f}: its folder is outside the repository (through a link)`);
    else if (linked(lstatSync(f, { throwIfNoEntry: false }))) out.push(`${f}: a link or not a regular file`);
  }
  if (existsSync(dir) || lstatSync(dir, { throwIfNoEntry: false })) {
    if (lstatSync(dir).isSymbolicLink()) out.push(`${dir}: a link, not a folder`);
    else for (const f of readdirSync(dir)) if (linked(lstatSync(join(dir, f)))) out.push(`${join(dir, f)}: a link or not a regular file`);
  }
  return out;
}

// Entries in the bundle folder that no card produces (a card retired, renamed or no longer Core).
export function strays(out = outputs(), dir = BUNDLE) {
  if (!existsSync(dir)) return [];
  const want = new Set(Object.keys(out).filter((p) => p.startsWith(`${BUNDLE}/`)).map((p) => p.slice(BUNDLE.length + 1)));
  return readdirSync(dir).filter((f) => !want.has(f)).map((f) => join(dir, f));
}

function main() {
  const bad = [...problems('adr'), ...problems('practices')];
  if (!bad.length) bad.push(...conditionProblems(records('practices')));
  if (bad.length) {
    console.error(bad.join('\n'));
    process.exit(1);
  }
  const check = process.argv.includes('--check');
  // Never write or delete through a link: the bundle must be a real folder inside this repository.
  const links = linkProblems(BUNDLE, REPO, Object.keys(outputs()).filter((p) => !p.startsWith(`${BUNDLE}/`)));
  if (links.length) {
    console.error(`${links.join('\n')}\nReplace each with a real folder or file, then run npm run indexes.`);
    process.exit(1);
  }
  let stale = false;
  const out = outputs();
  for (const path of strays(out)) {
    if (check) {
      console.error(`${relative(REPO, path)} is not a bundled card: run npm run indexes`);
      stale = true;
    } else {
      rmSync(path, { recursive: true, force: true });
    }
  }
  if (!check) mkdirSync(BUNDLE, { recursive: true });
  for (const [path, content] of Object.entries(out)) {
    let current = '';
    try { current = readFileSync(path, 'utf8'); } catch { /* not written yet */ }
    if (current === content) continue;
    if (check) {
      console.error(`${relative(REPO, path)} is out of date: run npm run indexes`);
      stale = true;
    } else {
      writeFileSync(path, content);
    }
  }
  if (stale) process.exit(1);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    main();
  } catch (e) {
    if (!(e instanceof GenerateError)) throw e;
    console.error(`${e.message}\nThe generated files can't be checked or written until it is fixed.`);
    process.exit(1);
  }
}
