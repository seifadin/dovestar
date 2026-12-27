"""The Claude Code adapter: its hook input, tool names, replies, transcript and version, read into the host
port (port.py). Field and tool names are Claude Code's own (its hooks reference and tools reference); the
wiring of its events to Dovestar's stages is hooks/hooks.json, described by stages.json."""
import functools
import glob
import json
import os
import re
import subprocess
import sys
from datetime import datetime

from hosts import port

POSIX_TOOLS = ("Bash", "Monitor")   # Monitor runs a shell command in the background and streams its output
SHELL_TOOLS = (*POSIX_TOOLS, "PowerShell")
MAIN_SHELL = "Bash"
WRITE_TOOLS = ("Edit", "Write", "NotebookEdit")  # one family for a pass's key
AGENT_TOOLS = ("Agent", "Task")
ASYNC_STATUS = ("async_launched", "running", "started")
CALL_EVENTS = ("PreToolUse", "PostToolUse")
CONTEXT_EVENTS = (*CALL_EVENTS, "PostToolBatch")   # those whose notes go to the model as additionalContext
VERSION_TIMEOUT = 5   # seconds `claude --version` may take

# Tool names as Claude sees them; the server part may carry a prefix in other environments
# (mcp__<prefix>claude-artifacts__…), so it is matched loosely. GitHub: every tool but reads.
HANDOVER_TOOLS = [
    r"SendUserFile",
    (r"mcp__.*claude-artifacts__(publish_files|publish_version|edit_version|create_from_type|copy_file|copy_asset"
     r"|upload_asset|delete_artifact)"),
    r"mcp__.*Claude_Docs__(batch|update|create|delete)",
    r"mcp__.*github__(?!(?:get|list|search)_)(?!.*_read$).+",
]
UNSEEN = None
PUSHES_OFF = None   # it runs a file before each command: checks/session_start.py
MESSAGE_TOOLS = ("SendMessage",)   # that speak to an agent already started
# Tools known to send nothing out of the chat: Claude Code's own that read, work or ask; memory; the browsers (what
# they do on a page is asked by the host); and any server's tool whose name says it only reads.
QUIET_TOOLS = [
    r"Read|Grep|Glob|LS|Edit|Write|NotebookEdit|NotebookRead|Bash|BashOutput|KillShell|KillBash|Monitor|PowerShell",
    r"Agent|Skill|ToolSearch|AskUserQuestion|SendMessage|SendUserMessage|SubagentHandback|StructuredOutput",
    r"(?:Task|Todo|Enter|Exit|Web|List|Read|Search|Suggest|Refresh|Report|Show|Mcp)[A-Z]\w*|Task|ReadNotifications",
    r"(?:Cron|Schedule|Push)[A-Z]\w*|enable__\w+|propose_skills",
    r"LSP|Sleep|mcp__(?:memory|claude-in-chrome|remote-browser|computer-use|Claude_Browser|ide|context7)__.+",
    r"mcp__claude-code-remote__register_repo_root",
]
# Another server's tool is judged by the words of its own name: the first or the last says it reads, and none says that
# it writes.
READS_FIRST = {"get", "list", "search", "read", "fetch", "find", "query", "describe", "show", "view", "count", "guide",
               "help", "compare", "lookup", "recent"}
# What a reading name can end in, though it is a writing word too: get_commit reads one.
THINGS = {"comment", "commit", "copy", "email", "mail", "merge", "message", "patch", "post", "run", "set", "share",
          "update"}
READS_LAST = {"search", "find", "fetch", "query", "get", "status", "info", "read", "tree", "list"}
# Words of a name that say it changes or sends something, whatever else it says (find_and_replace).
WRITING_WORDS = {"add", "append", "apply", "approve", "archive", "assign", "broadcast", "cancel", "change", "clear",
                 "close", "comment", "commit", "copy", "create", "delete", "deploy", "drop", "edit", "email",
                 "execute", "forward", "insert", "invite", "mail", "mark", "merge", "message", "move", "notify",
                 "patch", "post", "publish", "purge", "push", "put", "remove", "rename", "replace", "reply",
                 "resolve", "run", "save", "send", "set", "share", "submit", "sync", "transfer", "trigger", "tweet",
                 "update", "upload", "upsert", "write"}
ATTACHES = "mcp__claude-code-remote__add_repo"   # attaches a repository to the chat, to read it or to push to it
FILE_TOOLS = ("SendUserFile",)   # those of them that only send files to the user
# Where an administrator's settings file is, by system (Claude Code's managed settings page). A policy delivered another
# way (from claude.ai, a device profile, the registry) is in none of these, so it is not seen.
POLICY_FOLDERS = {"darwin": "/Library/Application Support/ClaudeCode", "win32": r"C:\Program Files\ClaudeCode"}
POLICY_FOLDER = "/etc/claude-code"
EFFORT_VARIABLE = "CLAUDE_CODE_EFFORT_LEVEL"   # comes before the effort any call or agent file gives
MOST_TOKENS = 10**12   # no response comes near it; a larger number is damage, and counts as none
EFFORT_UNSET = ("", "auto", "unset")
PROJECT_WRITES = {"project_write", "project_delete"}
NAME, WIRING, KNOWS_LEVELS, CARRIES, START_NOTE = "Claude Code", ("hooks", "hooks.json"), True, False, None
LOADS_AGENTS = True
ABSENT = UNHEARD = ()   # every stage has its hook, and every note its reader
HANDOFF = "dovestar-handoff.md"   # the Project document the handoff skill writes
PS_TIMEOUT = 2   # seconds `ps` may take


def text_or_none(value):
    return value if isinstance(value, str) else None


class ClaudeEvent(port.Event):
    def __init__(self, data):
        self.data = data
        self.raw_input = data.get("tool_input")
        self.input = self.raw_input if isinstance(self.raw_input, dict) else {}
        self.tool = data.get("tool_name")
        self.kind = self.kind_of(self.tool)
        self.session, self.call_id = data.get("session_id"), data.get("tool_use_id")
        self.agent_id, self.agent_role = data.get("agent_id") or None, data.get("agent_type")
        self.cwd = text_or_none(data.get("cwd"))
        self.prompt, self.prompt_id = text_or_none(data.get("prompt")), data.get("prompt_id")
        self.source, self.transcript = data.get("source"), data.get("transcript_path")
        self.scratchpad = data.get("scratchpad_dir")
        self.model = text_or_none(data.get("model"))
        effort = data.get("effort")
        self.effort = text_or_none(effort.get("level")) if isinstance(effort, dict) else None
        self.agent_transcript = text_or_none(data.get("agent_transcript_path"))
        self.limited = data.get("error") == "rate_limit"
        given = data.get("tool_calls")
        self.calls = [ClaudeEvent({**{k: v for k, v in data.items() if k != "tool_calls"}, **c})
                      for c in (given if isinstance(given, list) else []) if isinstance(c, dict)]
        self.changed_file = text_or_none(data.get("file_path"))

    @staticmethod
    def kind_of(tool):
        if tool is None or tool in POSIX_TOOLS:   # the shell stage's hook may name no tool: judged as a command
            return port.SHELL
        if tool == "PowerShell":
            return port.POWERSHELL
        if tool in WRITE_TOOLS:
            return port.WRITE
        return port.AGENT if tool in AGENT_TOOLS else port.OTHER

    @property
    def command(self):
        given = self.raw_input or {}
        return given.get("command", "") if isinstance(given, dict) else None

    @property
    def description(self):
        return self.input.get("description")

    @property
    def written_path(self):
        return next((self.input[key] for key in ("file_path", "notebook_path", "path")
                     if isinstance(self.input.get(key), str)), None)

    @property
    def written_texts(self):
        """Write's content, Edit's new text, a notebook cell's source."""
        texts = [self.input.get(k) for k in ("content", "new_string", "new_source")]
        return [t for t in texts if isinstance(t, str)]

    @property
    def brief(self):
        return text_or_none(self.input.get("prompt")) or ""

    @property
    def started_role(self):
        return self.input.get("subagent_type")

    @property
    def started_model(self):
        return self.input.get("model")

    @property
    def started_effort(self):
        return self.input.get("effort")

    @property
    def started_skill(self):
        return text_or_none(self.input.get("skill")) if self.tool == "Skill" else None

    @property
    def response(self):
        return self.data.get("tool_response")

    @property
    def failed(self):
        """PostToolUse fires only after a tool succeeds; a response that carries an exit code or an interruption is
        read too."""
        if not isinstance(self.response, dict):
            return False
        if any(isinstance(self.response.get(key), int) and self.response[key] != 0
               for key in ("exit_code", "exitCode", "returncode", "code")):
            return True
        return bool(self.response.get("interrupted"))

    @property
    def in_background(self):
        if self.input.get("run_in_background"):
            return True
        return isinstance(self.response, dict) and (
            bool(self.response.get("isAsync")) or self.response.get("status") in ASYNC_STATUS
            or bool(self.response.get("backgroundTaskId")))

    @property
    def started_agent_id(self):
        return self.response.get("agentId") if isinstance(self.response, dict) else None

    @property
    def given_model(self):
        """The Agent tool's result names it, for a background start too (hooks reference, PostToolUse)."""
        return text_or_none(self.response.get("resolvedModel")) if isinstance(self.response, dict) else None

    @property
    def output(self):
        if isinstance(self.response, str):
            return self.response
        if isinstance(self.response, dict):
            return "\n".join(v for v in self.response.values() if isinstance(v, str))
        return ""


def read(data):
    return ClaudeEvent(data)


def began(_data):
    """Its calls name their chat themselves."""


def concerns(_entry, _event):
    return True   # its matchers choose the calls


def judges_call(entry):
    return entry["event"] in CALL_EVENTS


def reply(entry, denial, text, shown=None):
    """A denial goes to stderr with exit 2; notes go to the context: as additionalContext for a tool event, as plain
    text for the others. A line for the user is a systemMessage, which needs the answer to be JSON."""
    if denial:
        return port.Reply("", f"{denial}\n{text}\n" if text else f"{denial}\n", 2)
    if shown or (text and entry["event"] in CONTEXT_EVENTS):
        text = json.dumps({**({"systemMessage": shown} if shown else {}),
                           "hookSpecificOutput": {"hookEventName": entry["event"], "additionalContext": text}},
                          ensure_ascii=False)
    return port.Reply(f"{text}\n" if text else "", "", 0)


def with_command(answer, _event, _command):
    return answer


def keeps_record(tool, given):
    """A Projects call that writes no document only reads. (A Project document is a record kept beside the work,
    decision 0025; a project that wants it gated adds it to its Delivery tools, and then only its writes count: a
    call whose method is malformed is judged by its text.)"""
    if tool != "Projects":
        return False
    method = given.get("method") if isinstance(given, dict) else None
    if isinstance(method, str):
        return method.strip().lower() not in PROJECT_WRITES
    return not any(w in str(given).lower() for w in PROJECT_WRITES)


def sends_nothing(tool, given=None):
    """Whether a tool is known to hand nothing over (Projects is judged by what the call does: keeps_record and
    writes_handoff). A repository attached to be read is a read; one attached to push to isn't."""
    if tool == "Projects":
        return True
    if tool == ATTACHES:
        return isinstance(given, dict) and given.get("access", "read") == "read"
    if any(re.fullmatch(p, tool) for p in QUIET_TOOLS):
        return True
    if not tool.startswith("mcp__"):
        return False
    words = [w.lower() for w in re.split(r"[_\W]+|(?<=[a-z0-9])(?=[A-Z])", tool.rpartition("__")[2]) if w]
    if len(words) > 1 and words[0] in tool.lower().rpartition("__")[0]:   # slack_read_channel, of a server named slack
        words.pop(0)
    if len(words) > 1 and words[0] in READS_FIRST and words[-1] in THINGS and not {"and", "or", "then"} & set(words):
        words.pop()
    return bool(words) and (words[0] in READS_FIRST or words[-1] in READS_LAST) and not set(words) & WRITING_WORDS


def writes_handoff(tool, given):
    """Whether a call writes the Project's handoff document, whichever folder of the Project it is in."""
    if tool != "Projects" or not isinstance(given, dict):
        return False
    method, path = given.get("method"), given.get("path")
    return (isinstance(method, str) and method.strip().lower() == "project_write" and isinstance(path, str)
            and path.strip().rsplit("/", 1)[-1].lower() == HANDOFF)


def process():
    """What tells this run of Claude Code from any other: its process number (CLAUDE_PID, seen in a cloud chat's hooks)
    with when it started, since a restarted cloud machine gives the same number again. On Linux the start is counted
    from the machine's own (boot_id), which a changed clock leaves alone; elsewhere `ps` says it. None where neither can
    be read, as on Windows or without that variable."""
    pid = os.environ.get("CLAUDE_PID", "")
    if not re.fullmatch(r"[0-9]{1,10}", pid):
        return None
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as f:
            started = f.read().rpartition(")")[2].split()[19]   # field 22; the name before it can hold anything
        with open("/proc/sys/kernel/random/boot_id", encoding="utf-8") as f:
            return f"{f.read().strip()} {pid} {started}"
    except (OSError, ValueError, IndexError):
        pass
    try:
        out = subprocess.run(["ps", "-o", "lstart=", "-p", pid], capture_output=True, text=True, timeout=PS_TIMEOUT,
                             check=True, env={**os.environ, "LC_ALL": "C"})
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return f"{pid} {out.stdout.strip()}" if out.stdout.strip() else None


TOKENS = {"input": "input_tokens", "cacheRead": "cache_read_input_tokens",
          "cacheWrite": "cache_creation_input_tokens", "output": "output_tokens"}


def context_of(usage):
    """The tokens a turn's request carried in all: new input, cache reads and cache writes."""
    keys = (TOKENS["input"], TOKENS["cacheRead"], TOKENS["cacheWrite"])
    values = [usage.get(k) for k in keys]
    if not any(isinstance(v, int) and not isinstance(v, bool) for v in values):
        return None
    return sum(v for v in values if isinstance(v, int) and not isinstance(v, bool) and v > 0)


def responses(path, sidechains):
    """[(entry, message)] of the model responses in a transcript (JSON lines), or None when the file can't be read. A
    response written as several lines (one per content block, the same message id) counts once, at its last line;
    subagents' lines (isSidechain) are left out unless sidechains."""
    if not isinstance(path, str) or not os.path.isfile(os.path.expanduser(path)):
        return None
    path = os.path.expanduser(path)
    try:
        now = os.stat(path)
    except OSError:
        return None
    return read_responses(path, sidechains, (now.st_mtime_ns, now.st_size))


@functools.lru_cache(maxsize=2)   # several checks of one hook ask for the same transcript, which may be long
def read_responses(path, sidechains, _stamp):
    seen, ids = [], {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if not isinstance(entry, dict) or entry.get("type") != "assistant" or \
                        (entry.get("isSidechain") and not sidechains):
                    continue
                message = entry.get("message")
                if not isinstance(message, dict) or not isinstance(message.get("usage"), dict) or \
                        not context_of(message["usage"]):
                    continue
                given = text_or_none(message.get("id"))
                if given in ids:   # the same request written again (another content block): keep its last line
                    seen[ids[given]] = (entry, message)
                    continue
                if given:
                    ids[given] = len(seen)
                seen.append((entry, message))
    except OSError:
        return None
    return seen


def turns(path):
    """[(context tokens, model ID)] of the main session's model responses in a transcript, or None when the file can't
    be read."""
    seen = responses(path, sidechains=False)
    return None if seen is None else [(context_of(m["usage"]), text_or_none(m.get("model")) or "") for _, m in seen]


def when(entry):
    """A transcript line's time in seconds since the epoch, or None when it has none that can be read."""
    try:
        return datetime.fromisoformat(str(entry.get("timestamp")).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def usage(path, since=0, agent=False):
    """What each model response in a transcript used, from a time on (a line whose time can't be read is then left
    out). A subagent keeps its own transcript, every line of it a sidechain's; the main one's leaves them out."""
    seen = responses(path, sidechains=agent)
    if seen is None:
        return None
    found = []
    for entry, message in seen:
        if since and (when(entry) or 0) < since:
            continue
        given = message["usage"]
        found.append({"model": text_or_none(message.get("model")) or "", "at": when(entry),
                      **{name: given[key] if isinstance(given.get(key), int) and not isinstance(given.get(key), bool)
                         and 0 < given[key] < MOST_TOKENS else 0 for name, key in TOKENS.items()}})
    return found


def policy(folder=None):
    """What an administrator's settings files allow: managed-settings.json, then each file of managed-settings.d by
    name, lists joined and a later single value over an earlier one, as Claude Code combines them. A file that can't be
    read says nothing here (Claude Code itself refuses to start on a broken one), nor does a highest effort set for one
    model alone (modelSettings)."""
    folder = folder or POLICY_FOLDERS.get(sys.platform, POLICY_FOLDER)
    merged = {}
    for path in [os.path.join(folder, "managed-settings.json"),
                 *sorted(glob.glob(os.path.join(glob.escape(folder), "managed-settings.d", "*.json")))]:
        try:
            with open(path, encoding="utf-8-sig") as f:
                given = json.load(f)
        except (OSError, ValueError, RecursionError):
            continue
        for key in ("availableModels", "deniedModels") if isinstance(given, dict) else ():
            if isinstance(given.get(key), list):
                merged[key] = [*merged.get(key, []), *(v for v in given[key] if isinstance(v, str))]
        if isinstance(given, dict) and isinstance(given.get("maxEffortLevel"), str):
            merged["maxEffortLevel"] = given["maxEffortLevel"]
    return {"models": merged.get("availableModels"), "denied": merged.get("deniedModels"),
            "effort": merged.get("maxEffortLevel")}


def typed(path, prompt_id):
    """[the texts of the user's messages under this id], None when no line names it, False when the transcript can't
    tell. A message sent while Claude works carries the id of the turn it was sent in, and is kept as a queued command
    after that turn's own message, so an id can stand for several."""
    if not isinstance(path, str):
        return False
    texts, named, carries, turn = [], False, False, None
    try:
        with open(os.path.expanduser(path), encoding="utf-8", errors="replace") as f:
            for line in f:
                if '"promptId"' not in line and '"queued_command"' not in line:
                    continue
                try:
                    entry = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if not isinstance(entry, dict) or entry.get("isMeta") or entry.get("isSidechain"):
                    continue   # the host's own note, or an agent's brief
                given = entry.get("promptId")
                carries = carries or given is not None
                named = named or (given is not None and given == prompt_id)
                text = own_text(entry)
                turn = given if text and given is not None else turn
                if text and prompt_id and (given or turn) == prompt_id:
                    texts.append(text)
    except OSError:
        return False
    return texts if named else None if carries else False


def own_text(entry):
    """The text of a line that holds a message of the user's, sent between turns or while Claude worked, or ""."""
    message, attached = entry.get("message"), entry.get("attachment")
    if entry.get("type") == "user" and isinstance(message, dict) and message.get("role") == "user":
        return message_text(message.get("content"))
    if isinstance(attached, dict) and attached.get("type") == "queued_command":
        return message_text(attached.get("prompt"))
    return ""


def message_text(content):
    """A user message's own text: a tool's result is none."""
    if isinstance(content, str):
        return content
    parts = content if isinstance(content, list) else []
    return "\n".join(p["text"] for p in parts if isinstance(p, dict) and p.get("type") == "text"
                     and isinstance(p.get("text"), str))


def variables_file():
    return os.environ.get("CLAUDE_ENV_FILE") or None


def settings_files(project):
    home = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return [os.path.join(home, "settings.json"), os.path.join(project, ".claude", "settings.json"),
            os.path.join(project, ".claude", "settings.local.json")]


def settings_of(path):
    """A settings file's object, {} when it is missing, damaged or something else."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


# Variables that change what the guards do, where they keep their records or what git does behind them.
GUARD_VARIABLES = re.compile(r"^(?:DOVESTAR_(?!GUARDS$)\w+|CLAUDE_PLUGIN_(?:DATA|ROOT)|GIT_CONFIG_\w+|HUSKY)$")


def loosened(path):
    data, found = settings_of(path), []
    if data.get("disableAllHooks") is True:
        found.append("disableAllHooks turns every hook off, the guards included")
    plugins = data.get("enabledPlugins")
    found += [f"enabledPlugins turns {name} off" for name, on in (plugins if isinstance(plugins, dict) else {}).items()
              if on is False and name.split("@")[0] == "dovestar"]
    env = data.get("env")
    found += [f"env sets {name}" for name in (env if isinstance(env, dict) else {}) if GUARD_VARIABLES.match(name)]
    return found + opened(part(data, "sandbox"))


# Programs that run whatever they are given: one of them excluded with any arguments lets every command out.
RUNS_ANYTHING = re.compile(r"^(?:\S*/)?(?:\*|(?:ba|z|da|k|fi|c|tc)?sh|env|sudo|xargs|nohup|time|timeout|find|make|git|"
                           r"ssh|python[\d.]*|node|deno|perl|ruby|php|npm|npx|pnpm|yarn|bunx?|uvx?|pwsh|powershell|"
                           r"osascript|awk)(?:\s+-\S+)*(?:\s*:?\*+)?$")
EVERY_FOLDER = re.compile(r"^(?:~|\$HOME)?/*(?:\*+/*)*$")   # "/", "//", "~", "~/", "/**"
EVERY_HOST = re.compile(r"^\*(?:\.\*)*$")


def opened(limits):
    """What the sandbox's settings open so far that it holds nothing back."""
    found = ["sandbox.enabled is false"] if limits.get("enabled") is False else []
    found += ["sandbox.allowUnsandboxedCommands lets a command ask to run outside the sandbox"] \
        if limits.get("allowUnsandboxedCommands") is True else []
    found += [f"sandbox.excludedCommands lets {c} run outside the sandbox"
              for c in texts(limits, "excludedCommands") if RUNS_ANYTHING.match(c.strip())]
    found += [f"sandbox.filesystem.allowWrite opens {p}"
              for p in texts(part(limits, "filesystem"), "allowWrite") if p.strip() and EVERY_FOLDER.match(p.strip())]
    return found + [f"sandbox.network.allowedDomains opens {d}"
                    for d in texts(part(limits, "network"), "allowedDomains") if EVERY_HOST.match(d.strip())]


def part(data, key):
    value = data.get(key)
    return value if isinstance(value, dict) else {}


def protects(path):
    data, found = settings_of(path), []
    limits, plugins = part(data, "sandbox"), data.get("enabledPlugins")
    if limits.get("enabled") is True:
        found.append("sandbox.enabled")
    if limits.get("allowUnsandboxedCommands") is False:
        found.append("sandbox.allowUnsandboxedCommands")
    if str(part(data, "env").get("DOVESTAR_GUARDS", "")).strip().lower() == "always":
        found.append("env.DOVESTAR_GUARDS")
    return found + [f"enabledPlugins.{name}" for name, on in (plugins if isinstance(plugins, dict) else {}).items()
                    if on is True and name.split("@")[0] == "dovestar"]


def texts(data, key):
    value = data.get(key)
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def sandbox(project):
    """The sandbox settings as the files combine them: a later file's single value wins, lists are joined."""
    on, excluded = False, []
    for path in settings_files(project):
        given = settings_of(path).get("sandbox")
        if not isinstance(given, dict):
            continue
        on = given["enabled"] if isinstance(given.get("enabled"), bool) else on
        excluded += texts(given, "excludedCommands")
    return {"on": on, "excluded": excluded}


def forced_effort():
    value = os.environ.get(EFFORT_VARIABLE, "").strip().lower()
    return None if value in EFFORT_UNSET else value


def version():
    """`claude --version`, or None when it can't be run."""
    try:
        out = subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=VERSION_TIMEOUT,
                             check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None
