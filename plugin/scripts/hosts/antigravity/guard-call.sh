#!/usr/bin/env bash
# Dovestar for a host whose hooks can't choose their tools (Antigravity; decision 0060): guard-call.sh before|after <host>
# reads the call once and asks, one after the other, the stages that its tool needs (guard.sh). The first stage that
# stops the call, or says something, answers for all. Which stages a tool needs is only a saving here: the adapter
# (__init__.py beside this) decides what a stage judges, and a tool this script doesn't know goes to all of them.
scripts=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
moment=${1:-} host=${2:-}
input=$(cat)
tool=''
# Byte by byte: in another locale bash takes many seconds for a large input, and Antigravity lets a late call through.
name_tool() {
  local LC_ALL=C name='"tool_name"[[:space:]]*:[[:space:]]*"([^"]*)"'
  [[ ${input} =~ ${name} ]] || return 0
  tool=${BASH_REMATCH[1]}
  if [[ ${input} =~ ${name}.*${name} ]]; then tool=''; fi   # named twice: which one is the call's own can't be told here
}
name_tool
case "${moment}:${tool}" in
  before:run_command) stages=(shell delivery) ;;
  before:write_file | before:write_to_file | before:edit_file | before:replace_file_content | before:multi_replace_file_content) stages=(write delivery) ;;
  before:invoke_subagent) stages=(agent-start delivery) ;;
  before:read_file | before:view_file | before:list_dir | before:grep_search | before:find_by_name | before:call_mcp_tool) stages=(delivery) ;;
  before:*) stages=(shell write agent-start delivery) ;;
  after:run_command | after:invoke_subagent | after:) stages=(after-check) ;;
  *) stages=() ;;
esac
for stage in "${stages[@]}"; do
  said=$(printf '%s' "${input}" | bash "${scripts}/guard.sh" "${stage}" "${host}")
  if [[ -n "${said}" ]]; then printf '%s\n' "${said}"; exit 0; fi
done
exit 0
