"""What the adapters of the hosts beside Claude Code share (decision 0059). Copilot, Codex and Gemini CLI took over
the shape of Claude Code's hooks, each with names of its own, so an adapter puts a call into that shape and
ClaudeEvent reads it. What such a host doesn't tell is answered here, once, in the port's own words for "not known":
the guards then say nothing about it."""
import re

from hosts import claude_code, port
from hosts.claude_code import ClaudeEvent

LOADS_AGENTS = False
KNOWS_LEVELS = False   # the levels' models are Claude's: another host's can't be judged against them
SHELL_TOOLS = ("Bash",)
MAIN_SHELL = "Bash"
FILE_TOOLS = ()
MESSAGE_TOOLS = ()
HANDOVER_TOOLS = [r"mcp__.*github__(?!(?:get|list|search)_)(?!.*_read$).+"]
CARRIES = False
# The kinds of call each stage judges, for a host whose hooks may fire for more (VS Code's own ignore a matcher).
KINDS = {"write": (port.WRITE,), "agent-start": (port.AGENT,), "shell": (port.SHELL, port.POWERSHELL),
         "after-check": (port.SHELL, port.AGENT)}
ROLE_LINE = re.compile(r"(?im)^[ \t>*_#-]*Role:[ \t*_`]*(?:dovestar:)?([a-z][a-z-]*)")
PATCH_FILE = re.compile(r"\*\*\* (?:(?:Add|Update|Delete) File|Move to):[ \t]*(\S.*)")


def role_in(brief):
    """The Dovestar role that a brief gives an agent with its "Role:" line, for a host that loads no agent of the
    plugin's, or None."""
    found = ROLE_LINE.search(brief or "")
    return f"dovestar:{found[1].lower()}" if found else None


def patched(patch):
    """[(file, the lines added to it)] of a patch in the apply_patch form, a moved file under both names. A header is
    read wherever it stands on its line, as the tools themselves do; one quoted in a file's text then counts as a file
    too, which can only stop more."""
    found = []
    for line in patch.splitlines() if isinstance(patch, str) else []:
        header = PATCH_FILE.fullmatch(line.strip())
        if header and not line.startswith("+"):
            found.append((header[1].strip(), []))
        elif found and line.startswith("+"):
            found[-1][1].append(line[1:])
    return [(path, "\n".join(added)) for path, added in found]


class Event(ClaudeEvent):
    """A call put into Claude Code's shape; given: its input as the host gave it; files: [(path, text)] when one call
    writes several."""
    names_agents = False

    def __init__(self, data, given=None, files=()):
        super().__init__(data)
        self.raw_input = given if given is not None else self.raw_input
        self.files = list(files)

    @property
    def command(self):
        return self.input.get("command", "") if isinstance(self.data.get("tool_input") or {}, dict) else None

    @property
    def failed(self):
        """A command whose end isn't told counts as failed: a check is taken as passed only when the host says so."""
        code = self.response.get("exit_code") if isinstance(self.response, dict) else None
        return code != 0 or super().failed

    @property
    def writes(self):
        """One event for each file the call writes."""
        if not self.files[1:]:   # one file is the call itself
            return (self,)
        return tuple(Event({**self.data, "tool_input": {"file_path": path, "content": text}}, self.raw_input)
                     for path, text in self.files)


def concerns(entry, event):
    """Whether a stage has anything to judge in this event. A message to an agent is not the work owner's: its brief
    could be a bare yes."""
    if entry["name"] == "prompt" and event.agent_id:
        return False
    kinds = KINDS.get(entry["name"])
    return kinds is None or event.kind in kinds


judges_call = claude_code.judges_call
reply = claude_code.reply


def quiet(tool, given, own):
    """Whether a tool sends nothing out: one of the host's own that only read, work or ask, or one of a server's that
    says so by its name."""
    return bool(re.fullmatch(own, tool)) or claude_code.sends_nothing(tool, given)


def turns(_path):
    return None


def usage(_path, _since=0, _agent=False):
    return None


def policy():
    return {"models": None, "denied": None, "effort": None}


def forced_effort():
    return None


def version():
    return ""   # not asked for: "" says so, None that it should have been there


def typed(_path, _prompt_id):
    return False


def variables_file():
    return None


def settings_files(_project):
    return []


def loosened(_path):
    return []


def protects(_path):
    return []


def sandbox(_project):
    return None


def keeps_record(_tool, _given):
    return False


def writes_handoff(_tool, _given):
    return False


def process():
    return None
