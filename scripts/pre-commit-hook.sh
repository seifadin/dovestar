#!/usr/bin/env bash
# scripts/pre-commit-hook.sh — runs on every `git commit` (installed once per clone,
# docs/CONTRIBUTING.md). Each check below stops the commit when it fails; fix and commit again.
#   1. Names of other projects (scripts/check-names.sh).
#   2. A staged file under docs/adr, practices or the bundle, or the ladder, the guards file or the data
#      files the generator reads: the indexes, the plugin's bundled Core cards, the guards file and the
#      ladder's generated tables are written (scripts/records.js) and added to this commit; unstaged or
#      untracked edits to records, cards or those files, or a record it can't read, stop it.
#   3. A staged .md file: markdownlint over the hand-written Markdown, and the in-repo link check.
#   4. A staged plugin/, tests/ or scripts/ file: the tests (npm test), so a broken plugin is never
#      committed.
# A failing check prints its failures in short and keeps its whole output in a file (practice 0012).

set -euo pipefail
# shellcheck source=scripts/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
REPO_ROOT="$(git rev-parse --show-toplevel)"
cd "${REPO_ROOT}"
BIN="${REPO_ROOT}/node_modules/.bin"
# Every staged path as written (git's -z output is never quoted), any kind of change, and a move counted
# as both of its paths. A path holding a line break can't be read line by line, so it stops the commit.
NAMES=$(git diff --cached --name-only --no-renames -z | tr '\0' '\001') || exit 1
if [[ "${NAMES}" == *$'\n'* ]]; then
  echo "✗ A staged file name holds a line break: rename it, then commit again."
  exit 1
fi
STAGED=${NAMES//$'\001'/$'\n'}

if [[ ! -x "${BIN}/markdownlint-cli2" ]] || [[ ! -x "${BIN}/markdown-link-check" ]]; then
  echo "✗ The checks' tools are missing: run npm ci, then commit again."
  exit 1
fi

bash scripts/check-names.sh

# Deletions count here too: removing a record or card changes its index.
LADDER=plugin/skills/plan/references/ladder.md
GUARDS=plugin/scripts/guards.json
if printf '%s\n' "${STAGED}" | grep -qE "^(docs/adr/|practices/|plugin/skills/plan/references/practices/|${LADDER}$|${GUARDS}$|plugin/scripts/(stages|defaults)\.json$)"; then
  # The generated files are written from the working tree: it must match what is staged.
  RECORDS=(docs/adr practices plugin/skills/plan/references/practices "${LADDER}" "${GUARDS}" plugin/scripts/stages.json plugin/scripts/defaults.json)
  UNTRACKED=$(git ls-files --others -- "${RECORDS[@]}")   # ignored files too: records.js reads every card
  # A file git is told not to look at (assume-unchanged, skip-worktree) would hide its edits from git diff.
  FLAGS=$(git ls-files -v -- "${RECORDS[@]}")
  HIDDEN=$(printf '%s\n' "${FLAGS}" | awk '/^([a-z]|S) /')
  # git diff trusts file times, sizes and fsmonitor; an edit that keeps them is found only by comparing
  # content. A staged regular file counts as changed when it differs both ways: its working file, cleaned
  # as git add would, has another hash, and the staged file, checked out, differs byte for byte (line-ending
  # settings make either one alone differ on an unchanged file). A missing or non-regular file counts too.
  CHANGED=""
  INDEXED=$(mktemp); trap 'rm -f "${INDEXED}"' EXIT
  git ls-files -s -z -- "${RECORDS[@]}" > "${INDEXED}"
  while IFS= read -r -d '' ENTRY; do
    MODE=${ENTRY%% *}; SHA=${ENTRY#* }; SHA=${SHA%% *}; FILE=${ENTRY#*$'\t'}
    [[ "${MODE}" == 100* ]] || continue
    if [[ ! -f "${FILE}" || -L "${FILE}" ]]; then CHANGED+="${FILE}"$'\n'; continue; fi
    CLEANED=$(git hash-object -- "${FILE}")
    if [[ "${CLEANED}" != "${SHA}" ]] && ! git cat-file --filters ":${FILE}" | cmp -s - "${FILE}"; then
      CHANGED+="${FILE}"$'\n'
    fi
  done < "${INDEXED}"
  if ! git -c core.fsmonitor=false diff --quiet -- "${RECORDS[@]}" \
      || [[ -n "${CHANGED}" ]] || [[ -n "${UNTRACKED}" ]] || [[ -n "${HIDDEN}" ]]; then
    echo "✗ Unstaged, untracked or hidden changes in the records or cards: stage, stash or remove them (and clear any assume-unchanged or skip-worktree mark), then commit again."
    exit 1
  fi
  if ! LOG=$(node scripts/records.js 2>&1); then
    printf '%s\n' "${LOG}" | sed 's/^/    /'
    echo "✗ The records above can't be indexed: commit stopped."
    exit 1
  fi
  git add docs/adr/README.md practices/README.md practices/index.json
  git add -A plugin/skills/plan/references/practices
  # The ladder and the guards file are written too; a repository without them has nothing to add.
  for GENERATED in "${LADDER}" "${GUARDS}"; do
    if [[ -e "${GENERATED}" ]]; then git add -- "${GENERATED}"; fi
  done
  echo "✓ Indexes and bundled cards written and added."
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
    FULL="$(git rev-parse --git-dir)/dovestar-tests.log"
    show_failure "${LOG}" "${FULL}"
    echo "✗ Tests failed (above: the totals and the failing tests; the whole run: ${FULL}): commit stopped."
    exit 1
  fi
  echo "✓ Tests passed."
fi
