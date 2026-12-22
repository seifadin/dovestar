// Estimates for the tests: what a hook call is expected to take, and the limit past which it has failed. Read from
// the plugin's own files, never picked here (decision 0028):
//
// - estimateSeconds(stage): the guard engine's own time budget for a stage (defaults.json's stageSeconds), which it
//   plans its checks within;
// - limitMs(stage): the timeout the host itself gives that stage's hook (hooks.json). Past it the host stops the hook
//   in real use, so a test call that takes longer has failed for real, on any machine;
// A slowdown is caught by a doubling ratio instead (hook-estimates.test.js, decision 0028).
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

const PLUGIN = join(import.meta.dirname, '..', 'plugin');
const read = (path) => JSON.parse(readFileSync(join(PLUGIN, path), 'utf8'));

// The hooks.json entry whose command runs guard.sh with this stage.
function hookFor(stage) {
  const found = Object.values(read('hooks/hooks.json').hooks).flat().flatMap(entry => entry.hooks ?? [])
    .find(hook => new RegExp(`guard\\.sh"? ${stage}$`).test(hook.command ?? ''));
  if (!found) throw new Error(`hooks.json has no hook for the ${stage} stage`);
  return found;
}

export const STAGES = Object.values(read('hooks/hooks.json').hooks).flat().flatMap(entry => entry.hooks ?? [])
  .map(hook => (hook.command ?? '').match(/guard\.sh"? ([\w-]+)$/)?.[1]).filter(Boolean);

export function estimateSeconds(_stage) {
  return read('scripts/defaults.json').stageSeconds;   // one budget for every stage
}

export function limitMs(stage) {
  const seconds = hookFor(stage).timeout;
  if (typeof seconds !== 'number' || seconds <= 0) throw new Error(`hooks.json gives the ${stage} stage no timeout`);
  return seconds * 1000;
}

// The longest limit of any stage: for a call made outside guard.sh (guard_engine.py run straight, or a stage name
// the call doesn't carry), which may take as long as the slowest stage the host allows.
export const LONGEST_LIMIT_MS = Math.max(...STAGES.map(limitMs));
