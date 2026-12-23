# 0015. Checks scaled to risk

- **Priority:** Core
- **Category:** process
- **Source:** Risk-based testing (ISO/IEC/IEEE 29119)
- **Applies to:** whoever plans and runs the checks
- **Applies when:** a change is checked before it is handed over
- **Applies where:** the checks before a change is handed over: tests, reviews, audits
- **Status:** Accepted
- **Enforced by:** agent_budget (agent-start, block)
- **Enforced by:** agent_level (agent-start, block)
- **Enforced by:** check_run_budget (shell, block)
- **Enforced by:** repeat_run_reused (shell, block)
- **Enforced by:** full_set_once (shell, block)
- **Enforced by:** record_passing_code (after-check, warn)
- **Enforced by:** hook_time_share (after-check, warn)
- **Enforced by:** model_fits_work (shell, warn)
- **Enforced by:** team_fits_budget (shell, warn)
- **Enforced by:** record_level_given (after-check, warn)
- **Enforced by:** record_agent_usage (agent-stop, warn)
- **Enforced by:** record_usage_limit (turn-failed, warn)

## Practice

Each part of a change is checked as deeply as its risk calls for, and led by a model whose level fits it, chosen before the work starts; a change that mixes risks gets each part checked at its own level. Independent review, the mechanical checks and a final check for shortcuts hold at every level, and a change users can see is still compared before and after.

| Risk | What it covers | Checks |
|---|---|---|
| **Low** | Docs and cards no tool or agent follows as instructions; comments; wording users don't see; configuration that changes no behaviour; tests that only add cases, except a guard's | The project's checks, and one independent read of the change |
| **Normal** | Code that guards nothing; wording or layout users see in the product; configuration that changes behaviour; a changed or removed test that isn't a guard's | The project's checks, attempts to break it, and an independent review, once |
| **High** | Guards and hooks, and their configuration (allow-lists, turned-off rules, accepted warnings, hook and CI settings); anything that decides which checks run or what they cover (check scripts, test globs, lint ignores, inline suppressions); a guard's or hook's test changed, removed, or given a new case; security, including the lists that keep secrets out and dependency changes; release and delivery paths; rules and prompts that agents follow; anything that can lose data | As Normal, and also deliberate attempts to get past the guard or make the path do harm (bypasses, misuse, lost data), and a comparison of the old and new behaviour on the same inputs |

Each part's level follows from this table; a generated file takes its source's level. A part that fits more than one row takes the highest of them. A part that fits no row is checked as High, and the work owner (card 0014) is asked which level it belongs to; a case likely to recur is proposed as a line in this table, or as a card. The reviewer also says whether each part's level is right; a part rated higher is checked at that level before delivery. After fixes, only what the fixes touched is checked again, at that part's level after the fix (when a fix raises it by this table, the work owner is told): the project's checks again, an independent read of the fixed parts against the findings they answer, and for a high-risk part the attempts to get past it and the old-and-new comparison too. A whole new round happens only when a fix changes the design; that changes the plan, so the work owner agrees first.

While building and in fix rounds, only the checks the changed files call for run, found by mapping the project's paths to its checks, and only for those files; the full set of checks runs once, at delivery.

## Why

Checking everything at the depth of its riskiest part, and repeating whole rounds after each fix, multiplies the time a change takes without making the low-risk parts any safer. Scaling the depth to the risk keeps the deep checks where a mistake costs most, and keeps the rest quick.

## How to check

The plan names each part's risk level and its checks, and the reviewer confirms each level; the checks run match it; after fixes, the re-checks cover the fixed parts and the findings they answer, and a new full round is explained. Checks keep the agents, check runs and rounds within the plan's allowance, stop the same check running again on unchanged code, hold each agent to its level and effort, keep the full set for delivery, flag when the hooks' own time grows past its share, and note a plan whose team goes past the budget learned from past use. Which level a part belongs to, and how narrow a re-check's brief is, stay judgment.
