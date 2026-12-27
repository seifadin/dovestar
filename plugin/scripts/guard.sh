#!/usr/bin/env bash
# Dovestar guard (every stage): guard.sh <stage> [host] runs guard_engine.py for that stage; stages.json lists them.
# The host is named by its own wiring (decisions 0059 and 0060); with none it is Claude Code, or Copilot where its hooks' own
# variable says so (a wiring it took from Claude Code's).
# A guard that fails to run or runs longer than GUARD_SECONDS (defaults.json: stageSeconds) stops the call only at a fail-closed stage
# (the shell stage, closed too when stages.json can't be read: hooks.json also sets onFailure "block", for
# Claude Code 2.1.295 and later). Elsewhere it lets the call through and says so. All of that only where Dovestar was
# ever asked for (asked-for.sh); a computer that never did is let be. Without python3 the shell stage falls back to a coarse check (any
# command whose text has git and then push is blocked, some harmless ones too, and nothing else is checked;
# without grep as well, every command is blocked), and the prompt stage prints the short reminder.
# Two stages judge nothing and only pass something on (guard_engine.py, HELPERS): carried, agent-began.
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
stage=${1:-}
export DOVESTAR_HOST=${2:-${COPILOT_PLUGIN_ROOT:+copilot}}
DOVESTAR_HOST=${DOVESTAR_HOST:-claude-code}
# The stage's time is defaults.json's stageSeconds (inside the hook's 10 s; the tests set DOVESTAR_GUARD_SECONDS
# shorter), read with bash alone (one key per line); 9 only when the file or the key can't be read.
GUARD_SECONDS=''
if [[ -r "${here}/defaults.json" ]]; then
  while IFS= read -r line; do
    if [[ ${line} =~ ^[[:space:]]*\"stageSeconds\"[[:space:]]*:[[:space:]]*([0-9]+(\.[0-9]+)?) ]]; then
      GUARD_SECONDS=${BASH_REMATCH[1]}
      break
    fi
  done < "${here}/defaults.json"
fi
GUARD_SECONDS=${DOVESTAR_GUARD_SECONDS:-${GUARD_SECONDS:-9}}
closed=0   # read with bash alone (stages.json has one stage per line), so it works without grep and python3
if [[ -r "${here}/stages.json" ]]; then
  while IFS= read -r line; do
    [[ ${line} == *"\"name\":\"${stage}\""*"\"failClosed\":true"* ]] && closed=1
  done < "${here}/stages.json"
elif [[ "${stage}" = "shell" ]]; then
  closed=1   # no list of stages to read: the shell stage stays closed, as the list would have said
fi
FALLBACK="Dovestar reminder: open your reply with three lines, • Scope: … • Not: … • Stop: …; settle open points before handing anything over; read whole outputs."

asked_for() { return 0; }   # where the file that says it is missing or empty: as if it was
anything_kept() { return 0; }
# shellcheck source=plugin/scripts/asked-for.sh
if [[ -r "${here}/asked-for.sh" ]]; then source "${here}/asked-for.sh"; fi

if [[ "${stage}" = "carried" ]] && ! anything_kept; then exit 0; fi   # at every call of some hosts, so without python3

# Stop the call with this reason. Antigravity reads no exit code: there it is JSON (the reason has no quotes in it).
stop_call() {
  if [[ "${DOVESTAR_HOST}" = "antigravity" ]]; then printf '{"decision":"deny","reason":"%s"}\n' "$1"; exit 0; fi
  echo "$1" >&2
  exit 2
}

# The short reminder, in the form each host reads: as text, as JSON, or not at all where that hook isn't heard.
remind() {
  case "${DOVESTAR_HOST}" in
    antigravity) printf '{"additional_context":"%s"}\n' "${FALLBACK}" ;;
    gemini-cli) printf '{"hookSpecificOutput":{"hookEventName":"BeforeAgent","additionalContext":"%s"}}\n' "${FALLBACK}" ;;
    copilot | grok | grok-desktop) ;;
    *) echo "${FALLBACK}" ;;
  esac
}

if command -v python3 >/dev/null 2>&1; then
  limit=()
  if command -v timeout >/dev/null 2>&1; then limit=(timeout "${GUARD_SECONDS}"); fi
  PYTHONPATH="${here}${PYTHONPATH:+:${PYTHONPATH}}" "${limit[@]}" python3 -B "${here}/guard_engine.py" "${stage}"
  status=$?
  # 0 lets the call go on and 2 blocks it; anything else means the guard itself failed.
  if [[ "${status}" -eq 2 ]] && [[ "${DOVESTAR_HOST}" = "antigravity" ]]; then
    stop_call "Dovestar: the ${stage} guard could not judge this call, so it was blocked to be safe."
  fi
  if [[ "${status}" -eq 0 ]] || [[ "${status}" -eq 2 ]]; then exit "${status}"; fi
  asked_for || exit 0
  if [[ "${closed}" -eq 1 ]]; then
    stop_call "Dovestar: the ${stage} guard failed to run (exit ${status}), so the call was blocked to be safe."
  fi
  echo "Dovestar: the ${stage} guard failed to run (exit ${status}); the call went on unchecked." >&2
  if [[ "${stage}" = "prompt" ]]; then remind; fi
  exit 0
fi

asked_for || exit 0
input=$(cat)
if [[ "${closed}" -eq 1 ]]; then
  [[ "${DOVESTAR_ALLOW_PUSH:-0}" = "1" ]] && exit 0
  printf '%s' "${input}" | grep -Eq 'git[^"]*[[:space:]]push([[:space:]"]|$)'
  case $? in
    0) stop_call "Dovestar: git push is blocked: the user pushes (python3 is missing, so this check is coarse)." ;;
    1) exit 0 ;;
    *) stop_call "Dovestar: python3 and grep are missing, so the command was blocked to be safe." ;;
  esac
fi
echo "Dovestar guard (${stage}): python3 is missing, so nothing was checked." >&2
if [[ "${stage}" = "prompt" ]]; then remind; fi
exit 0
