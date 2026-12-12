#!/usr/bin/env bash
# Dovestar reminder (UserPromptSubmit): see prompt_reminder.py. Without python3 it prints the
# reminder alone, without the open-points file's path.
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
if command -v python3 >/dev/null 2>&1; then
  exec python3 -B "$here/prompt_reminder.py"
fi
cat >/dev/null
echo "Dovestar reminder: scope line first (Scope: … · Not: … · Stop: …); settle open points before handing anything over; read whole outputs."
