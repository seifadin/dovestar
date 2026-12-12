#!/usr/bin/env bash
# scripts/pre-push-hook.sh — runs on every push (installed once per clone, docs/CONTRIBUTING.md).
# Runs the whole check before anything leaves the machine: the indexes, the tests, markdownlint,
# the names of other projects over every file, and the plugin's own validation read in full
# (scripts/check-plugin.sh) when the claude command is installed. A failure stops the push: nothing is pushed.

set -euo pipefail
REPO_ROOT="$(git rev-parse --show-toplevel)"
cd "$REPO_ROOT"

echo "→ Full check before the push..."
if [ ! -x node_modules/.bin/markdownlint-cli2 ]; then
  echo "✗ The checks' tools are missing: run npm ci, then push again."
  exit 1
fi
if ! LOG=$( { npm test --silent && node_modules/.bin/markdownlint-cli2 && bash scripts/check-names.sh --all; } 2>&1); then
  printf '%s\n' "$LOG" | grep -E -A8 '^not ok|out of date| error |✗' | head -40 | sed 's/^/    /'
  echo "✗ The check failed: push stopped, nothing was pushed."
  exit 1
fi
if ! bash scripts/check-plugin.sh; then
  echo "✗ Push stopped, nothing was pushed."
  exit 1
fi
echo "✓ All checks passed."
