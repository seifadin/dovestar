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
