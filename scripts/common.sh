#!/usr/bin/env bash
# scripts/common.sh — helpers the repository's scripts source.

# Run a search command (grep, git grep) where finding nothing is not a failure: exit 1 becomes 0,
# while a real error (exit 2: an unreadable file, a bad pattern) still fails, which ignoring every
# failure would hide.
allow_no_match() {
  local status=0
  "$@" || status=$?
  return $((status == 1 ? 0 : status))
}

# Show a failed check's output in short: what follows the test totals (the totals, node's list of the failing
# tests with their whole messages, and whatever ran after the tests), or all of it when the tests never ran.
# The whole output goes to FILE, so nothing is lost (practice 0012).
show_failure() {
  local log=$1 file=$2 cut
  printf '%s\n' "${log}" > "${file}"
  cut=$(printf '%s\n' "${log}" | awk '/^[[:space:]]*ℹ tests [0-9]/{t=1} t{print}')
  printf '%s\n' "${cut:-${log}}" | sed 's/^/    /'
}
