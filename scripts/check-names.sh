#!/usr/bin/env bash
# scripts/check-names.sh — run by the commit hook (scripts/pre-commit-hook.sh). Dovestar names no
# other project (docs/adr/0010): each maintainer lists the names of their other projects, one per
# line, in .git/info/dovestar-blocked-names (inside .git, so the list itself is never committed).
# A staged line or file path holding one of them, in any letter case, stops the commit.
#
#   bash scripts/check-names.sh            check what is staged
#   bash scripts/check-names.sh --all      check every tracked file (after adding a name to the list)

set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
LIST="$(git rev-parse --git-path info/dovestar-blocked-names)"

if [ ! -s "$LIST" ]; then
  echo "  (No names to block: $LIST is empty or missing.)"
  exit 0
fi
PATTERNS=$(mktemp); trap 'rm -f "$PATTERNS"' EXIT
grep -v '^[[:space:]]*\(#\|$\)' "$LIST" > "$PATTERNS" || exit 0

if [ "${1:-}" = "--all" ]; then
  FOUND=$( {
    git ls-files | grep -iF -f "$PATTERNS" | sed 's/^/path: /' || true
    git ls-files -z | xargs -0 grep -n -I -i -F -f "$PATTERNS" -- 2>/dev/null || true
  } )
else
  FOUND=$( {
    git diff --cached --name-only | grep -iF -f "$PATTERNS" | sed 's/^/path: /' || true
    git diff --cached -U0 --no-color | grep -E '^\+' | grep -vE '^\+\+\+ ' | grep -iF -f "$PATTERNS" || true
  } )
fi

if [ -n "$FOUND" ]; then
  printf '%s\n' "$FOUND" | sed 's/^/    /'
  echo "✗ The above names another project (.git/info/dovestar-blocked-names): Dovestar stays self-contained."
  exit 1
fi
