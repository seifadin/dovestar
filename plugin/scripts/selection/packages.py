"""Selection adapter: each package.json's own scripts (decision 0028). A changed file runs the scripts of the nearest
package above it; a file in no package runs the root's."""
import os

from selection import readings as facts
from selection.port import Found


def package_scripts(project):
    found = Found()
    for folder in project.packages:
        scripts = facts.scripts_of(project.root, folder)
        source = os.path.join(folder, "package.json") if folder else "package.json"
        found.full += [(command, source) for command in facts.full_commands(scripts, folder)]
        commands = facts.path_commands(scripts, folder)
        if commands:
            found.rules.append({"paths": facts.cover(project.files, project.packages, folder), "commands": commands})
    return found
