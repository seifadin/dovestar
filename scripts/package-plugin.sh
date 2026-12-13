#!/usr/bin/env bash
# scripts/package-plugin.sh — builds dist/dovestar.plugin, the file people install: the plugin/
# folder (which carries the Core practice cards, generated into skills/plan/references/practices/
# by scripts/records.js) and the license.
#
#   npm run package                          the tests, then dist/dovestar.plugin
#   bash scripts/package-plugin.sh <folder>  only the packaging, into <folder> (the tests use this)

set -euo pipefail
# shellcheck source=scripts/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
REPO_ROOT="$(git rev-parse --show-toplevel)"
cd "${REPO_ROOT}"

OUT="${1:-${REPO_ROOT}/dist}"
rm -rf "${OUT}/dovestar" "${OUT}/dovestar.plugin" && mkdir -p "${OUT}/dovestar"
cp -a plugin/. "${OUT}/dovestar/"
find "${OUT}/dovestar" -name __pycache__ -prune -exec rm -rf {} +
cp LICENSE "${OUT}/dovestar/"
CARDS="${OUT}/dovestar/skills/plan/references/practices"
node scripts/records.js --check || { echo "✗ The bundled Core cards are out of date: run npm run indexes."; exit 1; }
COUNT=$(find "${CARDS}" -name '*.md' | wc -l)
[[ "${COUNT}" -gt 0 ]] || { echo "✗ No Core cards found: nothing packaged."; exit 1; }

# A zip with the plugin's files at its top level, as the installer expects.
python3 - "${OUT}/dovestar" "${OUT}/dovestar.plugin" <<'EOF'
import os, sys, zipfile
root, target = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
    for folder, _, files in sorted(os.walk(root)):
        for name in sorted(files):
            path = os.path.join(folder, name)
            info = zipfile.ZipInfo.from_file(path, os.path.relpath(path, root))
            with open(path, "rb") as f:
                z.writestr(info, f.read(), zipfile.ZIP_DEFLATED)
EOF
VERSION=$(node -p "require('./plugin/.claude-plugin/plugin.json').version")
echo "✓ ${OUT}/dovestar.plugin: Dovestar ${VERSION} with ${COUNT} Core cards."
