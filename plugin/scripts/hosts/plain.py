"""What the adapters of the hosts beside Claude Code share (decisions 0059 and 0060). Those hosts took over the shape
of Claude Code's hooks, each with names of its own, so an adapter puts a call into that shape and ClaudeEvent reads it.
What such a host doesn't tell is answered here, once, in the port's own words for "not known": the guards then say
nothing about it."""
import contextlib
import json
import os
import re

import pushes_off
from hook_support import chat_file, data_folder, locked

from hosts import claude_code, port
from hosts.claude_code import ClaudeEvent

LOADS_AGENTS = False
KNOWS_LEVELS = False   # the levels' models are Claude's: another host's can't be judged against them
SHELL_TOOLS = ("Bash",)
MAIN_SHELL = "Bash"
FILE_TOOLS = ()
PUSHES_OFF = None
UNSEEN = None
# The services whose connector's writes are judged (site_writes/), as their names stand in a server's.
SITES = r"github|gitlab|gitea|forgejo|codeberg|bitbucket|atlassian|rovo"
MESSAGE_TOOLS = ()
HANDOVER_TOOLS = [r"mcp__.*github__(?!(?:get|list|search)_)(?!.*_read$).+"]
CARRIES = False
# The kinds of call each stage judges, for a host whose hooks may fire for more (VS Code's own ignore a matcher).
KINDS = {"write": (port.WRITE,), "agent-start": (port.AGENT,), "shell": (port.SHELL, port.POWERSHELL),
         "after-check": (port.SHELL, port.AGENT)}
ROLE_LINE = re.compile(r"(?im)^[ \t>*_#-]*Role:[ \t*_`]*(?:dovestar:)?([a-z][a-z-]*)")
# Cursor's names of tools and fields: Grok Build's desktop app keeps them, and its terminal tool gives them too since
# 2.0.
CURSOR_TOOLS = {"Shell": "Bash", "Write": "Write", "StrReplace": "Edit", "EditNotebook": "Edit", "Delete": "Edit",
                "Task": "Agent"}
CURSOR_FIELDS = {"path": "file_path", "target_file": "file_path", "target_notebook": "file_path",
                 "contents": "content", "old_str": "old_string", "new_str": "new_string",
                 "agent_type": "subagent_type"}
CURSOR_QUIET = (r"Read|List|Grep|Glob|Fetch|ReadLints|ListMcpResources|FetchMcpResource|ComputerUse|RecordScreen"
                r"|WriteShellStdin|WebSearch|WebFetch|SemanticSearch|TodoWrite|AskQuestion|SwitchMode|Skill|Await\w*")
LEVELS = 5   # how deep an agent started by an agent is followed to its chat
CUT_PATH = re.compile(r'"(?:file_path|path)"\s*:\s*"((?:[^"\\]|\\.)*)"')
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
    writes several; inputs: the input of each when one call starts several agents."""
    names_agents = False

    def __init__(self, data, given=None, files=(), inputs=()):
        super().__init__(data)
        self.raw_input = given if given is not None else self.raw_input
        self.stray = data.get("stray")
        self.inputs = [{"file_path": path, "content": text} for path, text in files] or list(inputs)

    @property
    def command(self):
        known = isinstance(self.data.get("tool_input") or {}, dict)
        return pushes_off.without(self.input.get("command", "")) if known else None

    @property
    def failed(self):
        """A command whose end isn't told counts as failed: a check is taken as passed only when the host says so."""
        code = self.response.get("exit_code") if isinstance(self.response, dict) else None
        return code != 0 or super().failed

    @property
    def writes(self):
        """One event for each file the call writes, or for each agent it starts."""
        if not self.inputs[1:]:   # one is the call itself
            return (self,)
        return tuple(type(self)({**self.data, "tool_input": one}, self.raw_input) for one in self.inputs)


def concerns(entry, event):
    """Whether a stage has anything to judge in this event. A message to an agent is not the work owner's: its brief
    could be a bare yes."""
    if entry["name"] == "prompt" and event.agent_id:
        return False
    kinds = KINDS.get(entry["name"])
    return kinds is None or event.kind in kinds


def new_input(event, command):
    """The call's whole input as the host gave it, with this command in it; None where it holds none to change."""
    given = event.raw_input if isinstance(event.raw_input, dict) else {}
    return {**given, "command": command} if given.get("command") == event.command else None


def with_command(answer, event, command, field="updatedInput", **more):
    """Beside what the answer says already. Nothing here allows the call: where a host reads an allowance, it skips the
    user's own approval."""
    changed = new_input(event, command)
    if changed is None:
        return answer
    said = json.loads(answer.out) if answer.out.strip() else {}
    inner = {"hookEventName": "PreToolUse", **(said.get("hookSpecificOutput") or {}), **more, field: changed}
    return answer._replace(out=json.dumps({**said, "hookSpecificOutput": inner}, ensure_ascii=False) + "\n")


judges_call = claude_code.judges_call
reply = claude_code.reply
began = claude_code.began


def parent_file(agent):
    return chat_file(os.path.join(data_folder(), "agents"), agent, ".txt")


def keep_parent(agent, chat):
    """Keep which chat (or which agent) started an agent."""
    if isinstance(agent, str) and isinstance(chat, str) and agent and agent != chat:
        path = parent_file(agent)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".new", "w", encoding="utf-8") as f:
            f.write(chat)
        os.replace(path + ".new", path)   # a call of the agent may be reading it


def chat_of(session):
    """The chat that a session belongs to: itself, or the one its start was kept for, up through agents of agents."""
    for _ in range(LEVELS):
        try:
            with open(parent_file(session), encoding="utf-8") as f:
                session = f.read()
        except (OSError, TypeError, ValueError):
            break
    return session


def kept_file(session):
    return chat_file(os.path.join(data_folder(), "carried"), session, ".json")


def keep(session, event, text):
    """Keep what a hook that is not heard had to say for the next one that is: of the start and of the work owner's
    message the latest, of the calls since then each once."""
    path = kept_file(session)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with locked(path):
        notes = kept(path)
        before = notes.pop(event, "")
        if event not in ("SessionStart", "UserPromptSubmit") and before:
            text = before if text in before else f"{before}\n{text}"
        with open(path, "w", encoding="utf-8", errors="replace") as f:
            json.dump({**notes, event: text}, f)


def kept(path):
    try:
        with open(path, encoding="utf-8") as f:
            found = json.load(f)
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in found.items() if isinstance(v, str)} if isinstance(found, dict) else {}


def take(session):
    """What was kept for this chat, once."""
    path = kept_file(session)
    if not os.path.exists(path):   # the usual case, at every call
        return ""
    with locked(path):
        notes = kept(path)
        with contextlib.suppress(OSError):
            os.remove(path)
    return "\n".join(notes.values())


def readable(text):
    """The start of an input that the host cut off, as far as it can be read: the file it names and its text."""
    found = CUT_PATH.search(text)
    if not found:
        return {}
    with contextlib.suppress(ValueError):
        return {"file_path": json.loads(f'"{found[1]}"'), "content": text.replace("\\n", "\n").replace('\\"', '"')}
    return {}


def folder(given, cwd):
    """The folder a command runs in, where the tool's own input names one."""
    own = given.get("working_directory") or given.get("cwd")
    return os.path.join(cwd or "", own) if isinstance(own, str) and own else cwd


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
