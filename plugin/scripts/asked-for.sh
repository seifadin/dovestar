#!/usr/bin/env bash
# Dovestar, read by guard.sh: asked_for says whether Dovestar was ever asked for on this computer. In a file of its own
# because it names the data folder: a script that does is one the data folder guard stops, and a trial of guard.sh by
# hand, with a folder of its own, must pass.

# Whether this computer shows that Dovestar was ever asked for, read with bash alone (awake.py decides it otherwise):
# where the guards can't run, a computer that never asked for them is let be (decision 0051).
asked_for() {
  case "${DOVESTAR_GUARDS:-}" in *[Aa][Ll][Ww][Aa][Yy][Ss]*) return 0 ;; *) ;; esac
  local data=${CLAUDE_PLUGIN_DATA:-${HOME}/.dovestar} folder=${CLAUDE_PROJECT_DIR:-${PWD}} file
  while [[ -n "${folder}" ]]; do
    [[ -e "${folder}/.dovestar/profile.md" ]] && return 0
    [[ "${folder}" == */* ]] || break
    folder=${folder%/*}
  done
  [[ -e "${data}/asked-for" ]] && return 0
  for file in "${data}"/plans/*.json; do [[ -e "${file}" ]] && return 0; done   # from a version before that sign
  return 1
}

# Whether a note waits for the next hook that is heard (hosts/plain.py, keep).
anything_kept() {
  local file
  for file in "${CLAUDE_PLUGIN_DATA:-${HOME}/.dovestar}"/carried/*.json; do [[ -e "${file}" ]] && return 0; done
  return 1
}
