#!/usr/bin/env bash
# scripts/check-style.sh — run by `npm run check` (so by the push hook): ruff over the plugin's and the server's
# Python (ruff.toml) and shellcheck at its strictest (-o all) over every shell script. Both tools are
# pinned in requirements-dev.txt; without them the check fails and says how to install them.

set -uo pipefail
TOP=$(git rev-parse --show-toplevel) || exit 2
cd "${TOP}" || exit 2

missing=()
command -v ruff >/dev/null 2>&1 || missing+=(ruff)
command -v shellcheck >/dev/null 2>&1 || missing+=(shellcheck)
if [[ ${#missing[@]} -gt 0 ]]; then
  echo "✗ Missing: ${missing[*]}. Install once: python3 -m pip install -r requirements-dev.txt"
  exit 1
fi

status=0
ruff check plugin/scripts server || status=1
LIST=$(git ls-files '*.sh') || exit 2
mapfile -t SCRIPTS <<< "${LIST}"
shellcheck -o all -x "${SCRIPTS[@]}" || status=1
if [[ "${status}" -eq 0 ]]; then echo "✓ Style: ruff and shellcheck clean."; fi
exit "${status}"
