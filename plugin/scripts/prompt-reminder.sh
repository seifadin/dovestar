#!/usr/bin/env bash
# Dovestar reminder (UserPromptSubmit): see prompt_reminder.py. Without python3, or if it fails to
# run, it prints the short reminder (the same text as FALLBACK there), without the open-points file.
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
if command -v python3 >/dev/null 2>&1; then
  PYTHONPATH="${here}${PYTHONPATH:+:${PYTHONPATH}}" python3 -B "${here}/prompt_reminder.py" && exit 0
else
  cat >/dev/null
fi
echo "Dovestar reminder: scope line first (Scope: … · Not: … · Stop: …); settle open points before handing anything over; read whole outputs."
