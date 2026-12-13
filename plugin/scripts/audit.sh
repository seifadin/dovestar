#!/usr/bin/env bash
# Dovestar audit: the mechanical part of the forced final audit, run on every change.
# Looks only at lines the change adds (git diff against --base), plus files the change touches.
#
#   bash audit.sh --base <ref> [--plan <file>] [--extra <file>]
#
#   --base   what the change is compared with (default: HEAD, i.e. uncommitted work)
#   --plan   a file listing the paths (or globs) the plan allows, one per line; any other changed
#            file is reported
#   --extra  the project's own checks, one per line: label | regular expression | glob
#            (split on the first and last " | ", so the expression may contain "|" without spaces
#            around it; the glob limits which files the check applies to, "*" or omitted for all)
#
# Prints each finding as "check: file:line: text" and exits 1 if there are any, 0 if none.
set -u
base=HEAD plan='' extra=''
# A file's absolute path, so it stays valid after the cd to the repository root.
absolute() {
  local dir=${1%/*} name=${1##*/}
  [[ "${dir}" = "$1" ]] && dir=.
  if dir=$(cd "${dir}" 2>/dev/null && pwd); then printf '%s/%s\n' "${dir}" "${name}"; else printf '%s\n' "$1"; fi
}
need() { [[ -n "${2:-}" ]] || { echo "audit.sh: $1 needs a value" >&2; exit 2; }; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --base) need "$1" "${2:-}"; base=$2; shift 2 ;;
    --plan) need "$1" "${2:-}"; plan=$(absolute "$2"); shift 2 ;;
    --extra) need "$1" "${2:-}"; extra=$(absolute "$2"); shift 2 ;;
    *) echo "audit.sh: unknown option $1" >&2; exit 2 ;;
  esac
done
git rev-parse --git-dir >/dev/null 2>&1 || { echo "audit.sh: not inside a git repository" >&2; exit 2; }
git rev-parse --verify --quiet "${base}" >/dev/null || { echo "audit.sh: unknown base '${base}'" >&2; exit 2; }
top=$(git rev-parse --show-toplevel) || exit 2
cd "${top}" || exit 2   # every path is relative to the repository root
g() { git -c core.quotePath=false "$@"; }        # file names as they are, not \-escaped
tmp=$(mktemp -d) || exit 2
trap 'rm -rf "${tmp}"' EXIT

findings=0
report() { printf '%s: %s\n' "$1" "$2"; findings=$((findings + 1)); }

# Added lines as "file<TAB>line<TAB>text", untracked files included.
added() {
  # New files the repository doesn't track yet: every line counts as added (the index is not touched).
  g ls-files --others --exclude-standard -z > "${tmp}/untracked" || exit 2
  while IFS= read -r -d '' f; do
    awk -v f="${f}" '{ print f "\t" NR "\t" $0 }' "${f}" 2>/dev/null
  done < "${tmp}/untracked"
  # Inside a hunk, count its lines: a "+++" there is an added line starting with "++", not a header.
  g diff --unified=0 --no-color --no-ext-diff "${base}" > "${tmp}/diff" || exit 2
  awk '
    left == 0 && /^\+\+\+ / { file = substr($0, 5); sub(/^b\//, "", file); next }
    left == 0 && /^--- / { next }
    /^@@/ { split($3, a, ","); line = substr(a[1], 2) + 0; left = (a[2] == "" ? 1 : a[2] + 0); next }
    /^\+/ && left > 0 { print file "\t" line "\t" substr($0, 2); line++; left--; next }' "${tmp}/diff"
}
lines=$(added) || exit 2
changed=$(g diff --name-only "${base}"; g ls-files --others --exclude-standard)

# The added text, one line per added line, and where each came from (same line numbers).
printf '%s\n' "${lines}" | cut -f3- > "${tmp}/text"
printf '%s\n' "${lines}" | cut -f1,2 > "${tmp}/where"

check() { # label, extended regular expression (grep -E), optional file glob (default: all), "i" to ignore case
  local label=$1 re=$2 glob=${3:-*} flags=-nE k f n text where
  [[ "${4:-}" = i ]] && flags=-niE
  [[ -z "${lines}" ]] && return
  grep "${flags}" -- "${re}" "${tmp}/text" > "${tmp}/hits"
  [[ $? -eq 2 ]] && { echo "audit.sh: check '${label}' has an invalid expression: ${re}" >&2; exit 2; }
  while IFS=: read -r k text; do
    where=$(sed -n "${k}p" "${tmp}/where")
    IFS=$'\t' read -r f n <<< "${where}"
    # shellcheck disable=SC2053
    [[ ${f} == ${glob} ]] || continue
    text=${text#"${text%%[![:space:]]*}"}   # without its indent
    report "${label}" "${f}:${n}: ${text:0:160}"
  done < "${tmp}/hits"
}

# Patterns are POSIX extended expressions (grep -E): [(] for a literal parenthesis, and
# (^|[^A-Za-z0-9_$]) where a word must start.
B='(^|[^A-Za-z0-9_$])'
# Tests switched off or narrowed
check "skipped or focused test" "${B}(it|test|describe|context|suite)[.](skip|only)([^A-Za-z0-9_]|$)|${B}x(it|describe)[(]|@pytest[.]mark[.]skip|${B}t[.]Skip[(]|@Disabled|@Ignore"
# Stubs and unfinished work
check "stub" "not implemented|NotImplementedError|unimplemented!|todo![(]|throw new Error[(].(TODO|TBD)"
check "unfinished marker" "${B}(TODO|FIXME|XXX|HACK)([^A-Za-z0-9_]|$)"
# Debug leftovers
check "debug leftover" "console[.](log|debug)[(]|${B}debugger([^A-Za-z0-9_]|$)|${B}breakpoint[(][)]|pdb[.]set_trace[(]|var_dump[(]"
# Secrets
check "possible secret" "-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{30,}|sk-[A-Za-z0-9_-]{20,}|xox[baprs]-[A-Za-z0-9-]{10,}|(api[_-]?key|secret|token|password)[A-Za-z_]*[\"' ]*[:=][ ]*[\"'][A-Za-z0-9_/+=.-]{16,}[\"']" "*" i
# Checks loosened in place
check "check loosened" "eslint-disable|@ts-ignore|@ts-nocheck|#[ ]*noqa|#[ ]*type:[ ]*ignore|--no-verify|[|][|][ ]*true([^A-Za-z0-9_]|$)"

# Files outside the plan
if [[ -n "${plan}" ]]; then
  printf '%s\n' "${changed}" | sort -u > "${tmp}/changed"
  [[ -r "${plan}" ]] || { echo "audit.sh: cannot read plan file ${plan}" >&2; exit 2; }
  while IFS= read -r f; do
    [[ -z "${f}" ]] && continue
    ok=0
    while IFS= read -r g; do
      g=${g%%#*}; g=$(printf '%s' "${g}" | sed 's/[[:space:]]*$//')
      [[ -z "${g}" ]] && continue
      # shellcheck disable=SC2053
      [[ ${f} == ${g} ]] && { ok=1; break; }
    done < "${plan}"
    [[ "${ok}" = 1 ]] || report "outside the plan" "${f}"
  done < "${tmp}/changed"
fi

# The project's own checks
if [[ -n "${extra}" ]]; then
  [[ -r "${extra}" ]] || { echo "audit.sh: cannot read extra checks ${extra}" >&2; exit 2; }
  while IFS= read -r row; do
    row=$(printf '%s' "${row}" | sed 's/^[[:space:]]*//')
    [[ -z "${row}" ]] || [[ "${row:0:1}" = "#" ]] && continue
    # label | expression | glob, split on the first and the last " | ", so the expression may hold "|".
    label=${row%% | *}; rest=${row#* | }
    if [[ ${rest} == *" | "* ]]; then re=${rest% | *}; glob=${rest##* | }; else re=${rest}; glob='*'; fi
    [[ -z "${re}" ]] && { echo "audit.sh: extra check '${label}' has no expression" >&2; exit 2; }
    check "${label}" "${re}" "${glob:-*}"
  done < "${extra}"
fi

if [[ "${findings}" -eq 0 ]]; then echo "audit: no findings"; exit 0; fi
echo "audit: ${findings} finding(s)"; exit 1
