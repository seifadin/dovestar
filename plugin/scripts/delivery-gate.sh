#!/usr/bin/env bash
# Dovestar delivery gate (PreToolUse, every tool): see delivery_gate.py. Without python3 the gate
# can't read the open-points list, so it lets tools through and says so.
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
if command -v python3 >/dev/null 2>&1; then
  exec python3 -B "$here/delivery_gate.py"
fi
cat >/dev/null
echo "Dovestar delivery gate: python3 is missing, so open points were not checked." >&2
exit 0
