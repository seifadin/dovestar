#!/usr/bin/env bash
# scripts/pre-push-hook.sh — runs on every push (installed once per clone, docs/CONTRIBUTING.md).
# Runs the whole check before anything leaves the machine (npm run check): the indexes, the tests,
# markdownlint, the names of other projects over every file, and the plugin's own validation read in
# full (scripts/check-plugin.sh) when the claude command is installed. A failure prints the whole
# output (practice 0012) and stops the push: nothing is pushed.

set -euo pipefail
# shellcheck source=scripts/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
REPO_ROOT="$(git rev-parse --show-toplevel)"
cd "${REPO_ROOT}"

echo "→ Full check before the push..."
if [[ ! -x node_modules/.bin/markdownlint-cli2 ]]; then
  echo "✗ The checks' tools are missing: run npm ci, then push again."
  exit 1
fi
if ! LOG=$(npm run --silent check 2>&1); then
  printf '%s\n' "${LOG}" | sed 's/^/    /'
  echo "✗ The check failed (whole output above): push stopped, nothing was pushed."
  exit 1
fi
printf '%s\n' "${LOG}" | allow_no_match grep -E '^ *(✓|\()'   # the checks' own result lines
echo "✓ All checks passed."
