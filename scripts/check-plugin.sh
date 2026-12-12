#!/usr/bin/env bash
# scripts/check-plugin.sh — run by the push hook (scripts/pre-push-hook.sh). Runs
# `claude plugin validate plugin` and reads its whole output: a pass with warnings is not a clean
# pass (practice 0012). It fails on a failed validation, on any warning or problem it counts, on a
# pass "with warnings", and on parts that reach hosts the manifest doesn't declare. Advice lines
# ("does not change the verdict") are allowed: today only the marketplace install line, which waits
# for publishing.
#
#   bash scripts/check-plugin.sh                 validate the plugin
#   bash scripts/check-plugin.sh --output FILE   judge a saved validator output (the tests use this)

set -uo pipefail
cd "$(git rev-parse --show-toplevel)"

if [ "${1:-}" = "--output" ]; then
  [ -r "${2:-}" ] || { echo "check-plugin.sh: --output needs a readable file" >&2; exit 2; }
  OUT=$(cat "$2"); STATUS=0
else
  if ! command -v claude >/dev/null 2>&1; then
    echo "  (claude isn't installed here, so the plugin's own validation was skipped; the tests check its files.)"
    exit 0
  fi
  OUT=$(claude plugin validate plugin 2>&1); STATUS=$?
fi

# Any count of warnings or problems, an undeclared host, a failure, or a pass "with warnings".
PROBLEMS=$(printf '%s\n' "$OUT" | grep -E 'Found [0-9]+ .*(warning|problem)|Hosts not declared|Validation failed|passed with warnings' || true)
# The verdict line itself, whole: its first character is a check mark that differs between terminals.
CLEAN_VERDICT=$(printf '%s\n' "$OUT" | grep -E '^[^[:space:]]+ Validation passed$' || true)
if [ "$STATUS" -ne 0 ] || [ -n "$PROBLEMS" ] || [ -z "$CLEAN_VERDICT" ]; then
  printf '%s\n' "$OUT" | sed 's/^/    /'
  echo "✗ The plugin's validation reported the above: fix it, or record why it stands."
  exit 1
fi
echo "✓ Plugin validation: clean."
