"""Selection adapter: each package.json's own scripts (decision 0028). A changed file runs the scripts of the nearest
package above it; a file in no package runs the root's.

Where the root's test script is Jest or Vitest and nothing else, a change to a module runs the tests the tool itself
says use it first, so a break shows early; the whole test script always follows (decision 0038). Nothing is narrowed:
both tools follow imports only, and a test can reach a file without one (a fixture read from disk, a setup file). A
script with options of its own, or a nested package, runs whole at once: the tool would need the same options, or
another folder to read the names from."""
import os
import re

from selection import readings as facts
from selection.port import Found

RELATED = {"jest": "npx jest --passWithNoTests --findRelatedTests {files}",
           "vitest": "npx vitest related --run --passWithNoTests {files}"}
TOOL_ALONE = re.compile(r"^\s*(?:npx\s+)?(?:(jest)|(vitest)(?:\s+(?:run|--run))?)\s*$")
MODULES = [f"**/*.{kind}" for kind in ("js", "jsx", "mjs", "cjs", "ts", "tsx", "mts", "cts", "vue", "svelte")]


def related_first(project):
    """The rule that runs a change's related tests before the whole test script, or none."""
    tool = TOOL_ALONE.match(facts.scripts_of(project.root, "").get("test", ""))
    if not tool or any(project.packages):   # with nested packages, a root run isn't what checks their files
        return []
    return [{"paths": MODULES, "commands": [RELATED[tool.group(1) or tool.group(2)]], "source": "package.json"}]


def package_scripts(project):
    found = Found(rules=related_first(project))
    for folder in project.packages:
        scripts = facts.scripts_of(project.root, folder)
        source = os.path.join(folder, "package.json") if folder else "package.json"
        found.full += [(command, source) for command in facts.full_commands(scripts, folder)]
        commands = facts.path_commands(scripts, folder)
        if commands:
            found.rules.append({"paths": facts.cover(project.files, project.packages, folder), "commands": commands})
    return found
