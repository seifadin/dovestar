#!/usr/bin/env bash
# server/build.sh — gathers what the server runs into server/dist: its own files and the plugin's scripts, data,
# ladder and Core cards, copied as they are, so the server never holds a second version of them. wrangler runs it
# before each deploy (wrangler.jsonc); the tests run it into a folder of their own.
#
#   bash server/build.sh [folder]
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PLUGIN="${HERE}/../plugin"
OUT=${1:-${HERE}/dist}
rm -rf "${OUT}" && mkdir -p "${OUT}/practices" "${OUT}/selection"
cp "${HERE}"/{worker,protocol,tools}.py "${OUT}/"
# What tools.py imports, and what those import in turn (a test keeps this list complete).
cp "${PLUGIN}"/scripts/{plan_file,estimates,guard_state,hook_support,profile_snapshot,project_facts}.py "${PLUGIN}/scripts/defaults.json" "${OUT}/"
cp "${PLUGIN}"/scripts/selection/*.py "${OUT}/selection/"
cp "${PLUGIN}/skills/plan/references/ladder.md" "${OUT}/"
cp "${PLUGIN}"/skills/plan/references/practices/*.md "${OUT}/practices/"
cp "${PLUGIN}/.claude-plugin/plugin.json" "${OUT}/version.json"
