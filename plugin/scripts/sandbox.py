"""Claude Code's own sandbox for shell commands, for the setup skill (decision 0039): it limits what any command, and
any program a command starts, can write and reach, whatever its text says. Dovestar never turns it on: this script shows
how it is set and the exact lines to add, and the skill writes them only after the work owner's yes.

  python3 sandbox.py show --project DIR

needed() gives those lines: the sandbox on, and outside it the plugin's two tools that keep the plan and the counts,
each by its full path. No setting lets another command write the host's own folder, where the records are, so no
program can forge them. Two things follow: a tool runs outside only as a command of its own (not after `cd` or `&&`),
and the open-points list, in the same folder, is kept with the Edit and Write tools, which the sandbox doesn't cover.
The sandbox runs on macOS, and on Linux and WSL2 with bubblewrap and socat."""
import argparse
import json
import os
import shutil
import sys

import hosts

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = ("plan_file.py", "guard_state.py")
PROGRAMS = ("bwrap", "socat")


def tool_patterns(scripts=HERE):
    """The commands that run outside: each tool, its path in quotes or not, as the skills write it."""
    return [f"python3 {quote}{os.path.join(scripts, tool)}{quote} *" for tool in TOOLS for quote in ('"', "")]


def needed():
    return {"sandbox": {"enabled": True, "excludedCommands": tool_patterns()}}


def missing(state):
    """What a sandbox that is on lacks for Dovestar's own tools, as plain phrases."""
    if all(p in state["excluded"] for p in tool_patterns()):
        return []
    return ["sandbox.excludedCommands does not name this version's plan_file.py and guard_state.py"]


def programs_missing(platform=None):
    if (platform or sys.platform) == "darwin":
        return []
    return [p for p in PROGRAMS if not shutil.which(p)]


def show(project):
    state = hosts.current().sandbox(project)
    if state is None:
        return "Dovestar can't read this tool's sandbox: its own documentation says how it is set."
    lines = [f"The sandbox is {'on' if state['on'] else 'off'}."]
    if state["on"]:
        lines += [f"Missing: {m}." for m in missing(state)] or ["Dovestar's tools are set up in it."]
    if sys.platform == "win32":
        lines.append("It does not run on Windows itself, only inside WSL2.")
    elif programs_missing():
        lines.append(f"Not installed: {', '.join(programs_missing())} (Debian, Ubuntu: apt-get install bubblewrap "
                     "socat). Without them commands run outside the sandbox.")
    if not state["on"] or missing(state):
        lines += ["", ("To add to .claude/settings.local.json (this project, not committed), after the user's yes, "
                       "each list joined with what the file already holds:"), json.dumps(needed(), indent=2)]
    return "\n".join(lines)


def main(argv):
    parser = argparse.ArgumentParser(description="How Claude Code's sandbox is set, and what Dovestar needs in it.")
    parser.add_argument("action", choices=["show"])
    parser.add_argument("--project", default=os.getcwd())
    print(show(parser.parse_args(argv).project))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
