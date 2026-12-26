#!/usr/bin/env bash
# scripts/check-plugin.sh — run by the push hook (scripts/pre-push-hook.sh, through npm run check).
# Runs `claude plugin validate` on the plugin and on the marketplace (.claude-plugin/marketplace.json)
# and reads each whole output: a pass with warnings is not a clean pass (practice 0012). It fails on a
# failed validation, on any warning or problem it counts, on a pass "with warnings", on parts that
# reach hosts the manifest doesn't declare, and on any line the validator isn't known to print. Advice
# lines ("does not change the verdict") are allowed.
#
#   bash scripts/check-plugin.sh                 validate the plugin and the marketplace
#   bash scripts/check-plugin.sh --output FILE [--root DIR]
#                                               judge a saved validator output (the tests use this);
#                                               DIR is the repository it names (default: this one)

set -uo pipefail
# shellcheck source=scripts/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
TOP=$(git rev-parse --show-toplevel) || exit 2
cd "${TOP}" || exit 2

if [[ "${1:-}" = "--output" ]]; then
  [[ -r "${2:-}" ]] || { echo "check-plugin.sh: --output needs a readable file" >&2; exit 2; }
  OUT=$(cat "$2"); STATUS=0
  [[ "${3:-}" = "--root" ]] && TOP="${4:?--root needs a folder}"
else
  if ! command -v claude >/dev/null 2>&1; then
    echo "  (claude isn't installed here, so the plugin and marketplace validation was skipped; the tests check the plugin's files.)"
    exit 0
  fi
  OUT=""; STATUS=0
  # The marketplace by its file: given the folder, the validator also reads hooks/hooks.json, which is Gemini CLI's
  # wiring (decision 0059), as if it were Claude Code's. The plugin's source is ./plugin, so Claude Code never loads it.
  for TARGET in plugin .claude-plugin/marketplace.json; do
    PART=$(claude plugin validate "${TARGET}" 2>&1) || STATUS=1
    OUT+="${PART}"$'\n'
  done
fi

# Any count of warnings or problems, an undeclared host, a failure, or a pass "with warnings".
PROBLEMS=$(printf '%s\n' "${OUT}" | allow_no_match grep -E 'Found [0-9]+ .*(warning|problem)|Hosts not declared|Validation failed|passed with warnings')
# The verdict line itself, whole: its first character is a check mark that differs between terminals.
VERDICTS=$(printf '%s\n' "${OUT}" | allow_no_match grep -cE 'Validation (passed|failed)')
CLEAN=$(printf '%s\n' "${OUT}" | allow_no_match grep -cE '^[^[:space:]]+ Validation passed$')
# Every other line must be one the validator is known to print, whole: anything new is a finding until
# it is read and added here (practice 0012).
# Paths are compared whole against this repository's, so a path with spaces passes and nothing hides in one.
UNKNOWN=$(printf '%s\n' "${OUT}" | R="${TOP}" awk '
  BEGIN {
    R = ENVIRON["R"]
    about = "  > The repository root was taken to be " R ", the nearest parent folder with a .git folder or file."
  }
  /^$/ { next }
  # A note is marked ">" or, in some terminals, "❯": read as ">" so the patterns below hold either way.
  { sub(/^  (>|❯) /, "  > ") }
  $0 == "Validating plugin manifest: " R "/plugin/.claude-plugin/plugin.json" ||
  $0 == "Validating marketplace manifest: " R "/.claude-plugin/marketplace.json" { part = ""; next }
  /^Provides:$/ { part = "provides"; next }
  /^About these checks:$/ { part = "about"; next }
  /^[^[:space:]]+ Advice \(does not change the verdict\):$/ { part = "advice"; next }
  part == "provides" && /^  > mcpServers: [a-z0-9-]+ http https:\/\/[a-z0-9.-]+\/[a-z0-9\/-]*$/ {
    host = $NF; sub(/^https:\/\//, "", host); sub(/\/.*$/, "", host); gsub(/\./, "[.]", host); served[host] = 1; next
  }
  /^  > / {
    if (part == "provides" && $0 ~ /^  > (hooks|skills|agents|commands|lspServers|outputStyles): /) next
    if (part == "about" && index($0, about) == 1 && substr($0, length(about) + 1) ~ /^( LICENSE was taken from it, because this plugin folder has none of its own\.)?( For a plugin submitted from a git repository, the repository root is the top folder of that repository, with only what is committed there, so check that the folder named above is that top folder\.)?$/) next
    if (part == "advice") next
    print; next
  }
  { part = "" }
  # The host of a server the plugin brings carries no mark: it is known from the server'"'"'s own line above.
  /^Hosts: / {
    whole = $0
    for (host in served) gsub("(^Hosts: |, )" host "(,|$)", "&\001", $0)
    gsub(/,\001/, " (declared),", $0); gsub(/\001/, " (declared)", $0)
    if ($0 ~ /^Hosts: [a-z0-9.-]+ \(declared\)(, [a-z0-9.-]+ \(declared\))*$/) next
    print whole; next
  }
  /^Hosts not read for: [a-zA-Z]+ \([0-9]+\)(, [a-zA-Z]+ \([0-9]+\))*$/ { next }
  $0 == "Plugin directory checks for " R "/plugin. The plugin directory is the catalog that plugins are submitted to; this is a subset of what it runs." { next }
  /^[^[:space:]]+ These checks found nothing to report$/ || /^[^[:space:]]+ Validation passed$/ { next }
  /^The directory also runs a safety scan and a policy review that this command does not\.$/ { next }
  { print }')
if [[ "${STATUS}" -ne 0 ]] || [[ -n "${PROBLEMS}" ]] || [[ -n "${UNKNOWN}" ]] || [[ "${CLEAN}" -eq 0 ]] \
    || [[ "${CLEAN}" -ne "${VERDICTS}" ]]; then
  printf '%s\n' "${OUT}" | sed 's/^/    /'
  echo "✗ The plugin's validation reported the above: fix it, or record why it stands."
  exit 1
fi
echo "✓ Plugin validation: clean."
