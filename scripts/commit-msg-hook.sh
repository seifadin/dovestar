#!/usr/bin/env bash
# scripts/commit-msg-hook.sh — runs on every `git commit` after the message is written (installed
# once per clone, docs/CONTRIBUTING.md). Checks the message with commitlint against
# .commitlintrc.json (the allowed types and scopes); a message that fails stops the commit.

REPO_ROOT="$(git rev-parse --show-toplevel)"
COMMITLINT="${REPO_ROOT}/node_modules/.bin/commitlint"

if [[ ! -x "${COMMITLINT}" ]]; then
  echo "✗ commitlint is missing: run npm ci, then commit again."
  exit 1
fi
"${COMMITLINT}" --config "${REPO_ROOT}/.commitlintrc.json" --edit "$1"
