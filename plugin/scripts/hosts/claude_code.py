"""The Claude Code adapter: its hook input, tool names, replies, transcript and version, read into the host
port (port.py). Field and tool names are Claude Code's own (its hooks reference and tools reference); the
wiring of its events to Dovestar's stages is hooks/hooks.json, described by stages.json."""
import json
import os
import subprocess

from hosts import port

POSIX_TOOLS = ("Bash", "Monitor")   # Monitor runs a shell command in the background and streams its output
SHELL_TOOLS = (*POSIX_TOOLS, "PowerShell")
MAIN_SHELL = "Bash"
WRITE_TOOLS = ("Edit", "Write", "NotebookEdit", "MultiEdit")   # one family for a pass's key
AGENT_TOOLS = ("Agent", "Task")
ASYNC_STATUS = ("async_launched", "running", "started")
CALL_EVENTS = ("PreToolUse", "PostToolUse")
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
PROJECT_WRITES = {"project_write", "project_delete"}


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
        """Write's content, Edit's new text, a notebook cell's source, each edit of a multi-edit."""
        texts = [self.input.get(k) for k in ("content", "new_string", "new_source")]
        texts += [edit.get("new_string") for edit in self.input.get("edits") or [] if isinstance(edit, dict)]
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
    def output(self):
        if isinstance(self.response, str):
            return self.response
        if isinstance(self.response, dict):
            return "\n".join(v for v in self.response.values() if isinstance(v, str))
        return ""


def read(data):
    return ClaudeEvent(data)


def judges_call(entry):
    return entry["event"] in CALL_EVENTS


def reply(entry, denial, text):
    """A denial goes to stderr with exit 2; notes go to the context: as additionalContext for a tool event, as plain
    text for the others."""
    if denial:
        return port.Reply("", f"{denial}\n{text}\n" if text else f"{denial}\n", 2)
    if text and judges_call(entry):
        text = json.dumps({"hookSpecificOutput": {"hookEventName": entry["event"], "additionalContext": text}},
                          ensure_ascii=False)
    return port.Reply(f"{text}\n" if text else "", "", 0)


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


def context_of(usage):
    """The tokens a turn's request carried in all: new input, cache reads and cache writes."""
    keys = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
    values = [usage.get(k) for k in keys]
    if not any(isinstance(v, int) and not isinstance(v, bool) for v in values):
        return None
    return sum(v for v in values if isinstance(v, int) and not isinstance(v, bool) and v > 0)


def turns(path):
    """[(context tokens, model ID)] of the main session's model responses in a transcript (JSON lines), or None when
    the file can't be read. A response written as several lines (one per content block, the same message id) counts
    once, at its last line; subagents' lines (isSidechain) are left out."""
    if not isinstance(path, str) or not path or not os.path.isfile(path):
        return None
    seen, ids = [], {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(entry, dict) or entry.get("type") != "assistant" or entry.get("isSidechain"):
                    continue
                message = entry.get("message")
                usage = message.get("usage") if isinstance(message, dict) else None
                size = context_of(usage) if isinstance(usage, dict) else None
                if not size:
                    continue
                model = text_or_none(message.get("model")) or ""
                given = text_or_none(message.get("id"))
                if given in ids:   # the same request written again (another content block): keep its last line
                    seen[ids[given]] = (size, model)
                    continue
                if given:
                    ids[given] = len(seen)
                seen.append((size, model))
    except OSError:
        return None
    return seen


def version():
    """`claude --version`, or None when it can't be run."""
    try:
        out = subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=VERSION_TIMEOUT,
                             check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None
