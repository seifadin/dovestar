#!/usr/bin/env bash
# scripts/pre-push-hook.sh — runs on every push (installed once per clone, docs/CONTRIBUTING.md).
# Runs the whole check before anything leaves the machine (npm run check): the indexes, the tests,
# markdownlint, the names of other projects over every file, and the plugin's own validation read in
# full (scripts/check-plugin.sh) when the claude command is installed. A failure prints what failed, keeps
# the whole output in .git/dovestar-check.log (practice 0012), and stops the push: nothing is pushed.
# In a terminal, a progress line shows while the check runs (run_check in scripts/common.sh).

set -euo pipefail
# shellcheck source=scripts/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
REPO_ROOT="$(git rev-parse --show-toplevel)"
cd "${REPO_ROOT}"

announce_check "→ Full check before the push..."
if [[ ! -x node_modules/.bin/markdownlint-cli2 ]]; then
  echo "✗ The checks' tools are missing: run npm ci, then push again."
  exit 1
fi
LOG=""
run_check LOG "Full check" npm run --silent check
if [[ "${CHECK_STATUS}" -ne 0 ]]; then
  FULL="$(git rev-parse --git-dir)/dovestar-check.log"
  show_failure "${LOG}" "${FULL}"
  echo "✗ The check failed (above: what failed; the whole run: ${FULL}): push stopped, nothing was pushed."
  exit 1
fi
printf '%s\n' "${LOG}" | allow_no_match grep -E '^ *(✓|\()'   # the checks' own result lines
check_passed "All checks passed."
