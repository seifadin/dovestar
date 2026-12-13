#!/usr/bin/env bash
# scripts/pre-commit-hook.sh — runs on every `git commit` (installed once per clone,
# docs/CONTRIBUTING.md). Each check below stops the commit when it fails; fix and commit again.
#   1. Names of other projects (scripts/check-names.sh).
#   2. A staged decision record or practice card: the indexes are written (scripts/records.js) and
#      added to this commit; a record it can't read stops the commit.
#   3. A staged .md file: markdownlint over the hand-written Markdown, and the in-repo link check.
#   4. A staged plugin/, tests/ or scripts/ file: the tests (npm test), so a broken plugin is never
#      committed.
# A failing check prints its whole output (practice 0012).

set -euo pipefail
REPO_ROOT="$(git rev-parse --show-toplevel)"
cd "${REPO_ROOT}"
BIN="${REPO_ROOT}/node_modules/.bin"
STAGED=$(git diff --cached --name-only --diff-filter=ACMR)

if [[ ! -x "${BIN}/markdownlint-cli2" ]] || [[ ! -x "${BIN}/markdown-link-check" ]]; then
  echo "✗ The checks' tools are missing: run npm ci, then commit again."
  exit 1
fi

bash scripts/check-names.sh

# Deletions count here too: removing a record or card changes its index.
if git diff --cached --name-only | grep -qE '^(docs/adr|practices)/[0-9]{4}-'; then
  if ! LOG=$(node scripts/records.js 2>&1); then
    printf '%s\n' "${LOG}" | sed 's/^/    /'
    echo "✗ The records above can't be indexed: commit stopped."
    exit 1
  fi
  git add docs/adr/README.md practices/README.md practices/index.json
  echo "✓ Indexes written and added."
fi

if printf '%s\n' "${STAGED}" | grep -qE '\.md$'; then
  echo "→ Markdown checks (markdownlint, links)..."
  if ! LOG=$("${BIN}/markdownlint-cli2" 2>&1); then
    printf '%s\n' "${LOG}" | sed 's/^/    /'
    echo "✗ markdownlint found the above: commit stopped."
    exit 1
  fi
  FAILED=false
  DOCS=$(git ls-files '*.md')
  while IFS= read -r DOC; do
    if ! LOG=$("${BIN}/markdown-link-check" -q -c .markdown-link-check.json "${DOC}" 2>&1); then
      printf '%s\n' "${LOG}" | sed 's/^/    /'
      FAILED=true
    fi
  done <<< "${DOCS}"
  if [[ "${FAILED}" = true ]]; then
    echo "✗ Dead links above: commit stopped."
    exit 1
  fi
  echo "✓ Markdown checks passed."
fi

if printf '%s\n' "${STAGED}" | grep -qE '^(plugin|tests|scripts)/'; then
  echo "→ Tests..."
  if ! LOG=$(npm test --silent 2>&1); then
    printf '%s\n' "${LOG}" | sed 's/^/    /'
    echo "✗ Tests failed (whole output above): commit stopped."
    exit 1
  fi
  echo "✓ Tests passed."
fi
