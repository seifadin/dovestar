#!/usr/bin/env bash
# Dovestar release guard (PreToolUse, Bash): see release_guard.py for what it blocks and why.
# If the guard fails to run or takes longer than GUARD_SECONDS, the command is blocked (hooks.json also
# sets onFailure "block", for Claude Code 2.1.295 and later). Without python3 it falls back to a
# coarse check: it blocks any command whose text has git and then push (some harmless ones too), and
# checks nothing else; without grep as well, it blocks every command.
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
GUARD_SECONDS=${DOVESTAR_GUARD_SECONDS:-9}   # inside the hook's 10 s (the tests set it shorter)
if command -v python3 >/dev/null 2>&1; then
  limit=()
  if command -v timeout >/dev/null 2>&1; then limit=(timeout "${GUARD_SECONDS}"); fi
  PYTHONPATH="${here}${PYTHONPATH:+:${PYTHONPATH}}" "${limit[@]}" python3 -B "${here}/release_guard.py"
  status=$?
  # 0 lets the command run and 2 blocks it; anything else means the guard itself failed: block.
  if [[ "${status}" -ne 0 ]] && [[ "${status}" -ne 2 ]]; then
    echo "Dovestar: the release guard failed to run (exit ${status}), so the command was blocked to be safe." >&2
    exit 2
  fi
  exit "${status}"
fi
input=$(cat)
[[ "${DOVESTAR_ALLOW_PUSH:-0}" = "1" ]] && exit 0
printf '%s' "${input}" | grep -Eq 'git[^"]*[[:space:]]push([[:space:]"]|$)'
case $? in
  0) echo "Dovestar: git push is blocked: the user pushes (python3 is missing, so this check is coarse)." >&2; exit 2 ;;
  1) exit 0 ;;
  *) echo "Dovestar: python3 and grep are missing, so the command was blocked to be safe." >&2; exit 2 ;;
esac
