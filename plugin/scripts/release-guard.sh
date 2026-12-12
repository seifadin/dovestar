#!/usr/bin/env bash
# Dovestar release guard (PreToolUse, Bash): see release_guard.py for what it blocks and why.
# Without python3 it falls back to a coarse check: it blocks any command whose text has git and
# then push (some harmless ones too), and checks nothing else.
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
if command -v python3 >/dev/null 2>&1; then
  exec python3 -B "$here/release_guard.py"
fi
input=$(cat)
if [ "${DOVESTAR_ALLOW_PUSH:-0}" != "1" ] && printf '%s' "$input" | grep -Eq 'git[^"]*[[:space:]]push([[:space:]"]|$)'; then
  echo "Dovestar: git push is blocked: the user pushes (python3 is missing, so this check is coarse)." >&2
  exit 2
fi
exit 0
