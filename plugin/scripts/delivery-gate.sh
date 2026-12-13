#!/usr/bin/env bash
# Dovestar delivery gate (PreToolUse, every tool): see delivery_gate.py. Without python3 the gate
# can't read the open-points list, so it lets tools through and says so. A gate that runs longer than
# GATE_SECONDS is stopped and lets the tool through with a note, rather than run past the hook's 10 s.
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
GATE_SECONDS=${DOVESTAR_GATE_SECONDS:-9}
if ! command -v python3 >/dev/null 2>&1; then
  cat >/dev/null
  echo "Dovestar delivery gate: python3 is missing, so open points were not checked." >&2
  exit 0
fi
limit=()
if command -v timeout >/dev/null 2>&1; then limit=(timeout "${GATE_SECONDS}"); fi
PYTHONPATH="${here}${PYTHONPATH:+:${PYTHONPATH}}" "${limit[@]}" python3 -B "${here}/delivery_gate.py"
status=$?
if [[ "${status}" -eq 124 ]]; then
  echo "Dovestar delivery gate: judging this took too long, so the tool was let through unchecked." >&2
  exit 0
fi
exit "${status}"
