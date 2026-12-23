#!/usr/bin/env bash
# Dovestar audit: the mechanical part of the forced final audit, run on every change.
# Looks only at lines the change adds (git diff against --base), plus files the change touches.
#
#   bash audit.sh --base <ref> [--plan <file>] [--extra <file>] [--reuse <file>] [--shared <glob>]...
#                 [--records <glob>]...
#
#   --base   what the change is compared with (default: HEAD, i.e. uncommitted work)
#   --plan   a file listing the paths (or globs) the plan allows, one per line; any other changed
#            file is reported
#   --extra  the project's own checks, one per line: label | regular expression | glob
#            (split on the first and last " | ", so the expression may contain "|" without spaces
#            around it; the glob limits which files the check applies to, "*" or omitted for all)
#   --reuse  the plan's reuse map, one path or glob per line: a file the change adds under a --shared glob
#            (a new component, builder or style file) that no line of the map names is reported
#   --shared a glob for such shared files (repeatable; "**/" at the start also matches the top folder)
#   --records a glob for decision records (repeatable): a changed record that names none of the other
#            changed files is reported, when other files changed
#
# The secret patterns are in secret-patterns.txt beside this script (shared with the write stage's check).
#
# Prints each finding as "check: file:line: text" and exits 1 if there are any, 0 if none.
set -u
base=HEAD plan='' extra='' reuse=''
shared=() records=()
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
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
    --reuse) need "$1" "${2:-}"; reuse=$(absolute "$2"); shift 2 ;;
    --shared) need "$1" "${2:-}"; shared+=("$2"); shift 2 ;;
    --records) need "$1" "${2:-}"; records+=("$2"); shift 2 ;;
    *) echo "audit.sh: unknown option $1" >&2; exit 2 ;;
  esac
done
git rev-parse --git-dir >/dev/null 2>&1 || { echo "audit.sh: not inside a git repository" >&2; exit 2; }
git rev-parse --verify --quiet "${base}" >/dev/null || { echo "audit.sh: unknown base '${base}'" >&2; exit 2; }
top=$(git rev-parse --show-toplevel) || exit 2
cd "${top}" || exit 2   # every path is relative to the repository root
g() { git -c core.quotePath=false -c core.fsmonitor=false "$@"; }   # names not \-escaped; no program run to read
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
# Secrets: the patterns are shared with the write stage's check (label | pattern, or label | pattern | case
# for a format whose spelling is fixed; the others are matched without regard to case)
patterns="${here}/secret-patterns.txt" used=0
[[ -f "${patterns}" ]] && [[ -r "${patterns}" ]] || { echo "audit.sh: cannot read the secret patterns ${patterns}" >&2; exit 2; }
while IFS= read -r row || [[ -n "${row}" ]]; do   # the last line may have no newline
  [[ -z "${row}" ]] || [[ "${row:0:1}" = "#" ]] && continue
  label=${row%% | *}; re=${row#* | }; ignore=i
  if [[ ${re} == *" | case" ]]; then re=${re% | case}; ignore=''; fi
  used=$((used + 1))
  check "possible secret (${label})" "${re}" "*" "${ignore}"
done < "${patterns}"
[[ "${used}" -gt 0 ]] || { echo "audit.sh: the secret patterns ${patterns} hold no pattern, or could not be read" >&2; exit 2; }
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

# The reuse map: a new shared file the map doesn't name
matches() { # a path, a glob: whether it matches (a leading "**/" also matches the top folder)
  local path=$1 glob=$2
  # shellcheck disable=SC2053
  [[ ${path} == ${glob} ]] || [[ ${path} == ${glob#\*\*/} ]]
}
if [[ -n "${reuse}" ]] && [[ ${#shared[@]} -gt 0 ]]; then
  [[ -r "${reuse}" ]] || { echo "audit.sh: cannot read reuse map ${reuse}" >&2; exit 2; }
  g diff --name-only --diff-filter=A "${base}" > "${tmp}/added-tracked" || exit 2
  g ls-files --others --exclude-standard > "${tmp}/added-untracked" || exit 2
  sort -u "${tmp}/added-tracked" "${tmp}/added-untracked" > "${tmp}/added"
  while IFS= read -r f; do
    [[ -z "${f}" ]] && continue
    is_shared=0
    for glob in "${shared[@]}"; do matches "${f}" "${glob}" && { is_shared=1; break; }; done
    [[ "${is_shared}" = 1 ]] || continue
    listed=0
    while IFS= read -r entry; do
      entry=${entry%%#*}; entry=$(printf '%s' "${entry}" | sed 's/[[:space:]]*$//')
      [[ -z "${entry}" ]] && continue
      matches "${f}" "${entry}" && { listed=1; break; }
    done < "${reuse}"
    [[ "${listed}" = 1 ]] || report "new shared file not in the reuse map" "${f}"
  done < "${tmp}/added"
fi

# Decision records that name no changed path
if [[ ${#records[@]} -gt 0 ]]; then
  printf '%s\n' "${changed}" | sort -u > "${tmp}/all"
  while IFS= read -r f; do
    [[ -z "${f}" ]] && continue
    is_record=0
    for glob in "${records[@]}"; do matches "${f}" "${glob}" && { is_record=1; break; }; done
    [[ "${is_record}" = 1 ]] && [[ -f "${f}" ]] || continue
    # The records folder's own index (README.md or index.md, as record tools name their table of contents) is no
    # decision record. Nothing a file says about itself takes it out: a record can't opt out of this check.
    name="${f##*/}"
    [[ "${name,,}" = "readme.md" || "${name,,}" = "index.md" ]] && continue
    linked=0 others=0
    while IFS= read -r other; do
      [[ -z "${other}" ]] || [[ "${other}" = "${f}" ]] && continue
      is_other_record=0
      for glob in "${records[@]}"; do matches "${other}" "${glob}" && { is_other_record=1; break; }; done
      [[ "${is_other_record}" = 1 ]] && continue
      others=1
      grep -qF -- "${other}" "${f}" && { linked=1; break; }
    done < "${tmp}/all"
    [[ "${others}" = 0 ]] || [[ "${linked}" = 1 ]] || report "record not linked to a path" "${f}"
  done < "${tmp}/all"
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
