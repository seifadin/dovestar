"""The GitHub Copilot adapter: Copilot CLI, the Copilot app and VS Code's Copilot sessions, which share one runtime
(GitHub's hooks reference; seen in Copilot CLI 1.0.129). A hook under a name such as PreToolUse gets Claude Code's
fields and tool names, with these differences:

  - a file's fields are path, file_text, old_str and new_str; what a call gave back is tool_result;
  - a denial is JSON on stdout with exit 0: beside exit 2 its reason is thrown away, whatever the reference says;
  - what the hook of the work owner's message says is dropped: it is kept (carry) for userPromptTransformed, which fires
    next and may add to what the model reads;
  - an agent's calls carry the agent's own id as the session: the chat is its parent. An agent started by an agent can't
    be followed to the chat, so nothing is confirmed for it;
  - its shell tool is called Bash on Windows too, where it runs PowerShell;
  - there is no hook after a batch of calls, for a changed settings file, or for a turn ended by the usage limit.

VS Code's older Local sessions fire the same hooks with tool names of their own and for every tool (KINDS in plain.py):
those names are taken from its documentation and source, not seen."""
import contextlib
import json
import os
import re
import sys

from hook_support import chat_file, data_folder

from hosts import plain, port
from hosts.plain import (  # noqa: F401 - the port's answers that this host shares with the others
    FILE_TOOLS,
    HANDOVER_TOOLS,
    KNOWS_LEVELS,
    MAIN_SHELL,
    SHELL_TOOLS,
    concerns,
    forced_effort,
    judges_call,
    keeps_record,
    loosened,
    policy,
    process,
    protects,
    sandbox,
    settings_files,
    turns,
    typed,
    usage,
    variables_file,
    writes_handoff,
)

NAME = "GitHub Copilot"
WIRING = ("hooks", "copilot.json")
ABSENT = ("tool-batch", "config-change", "turn-failed")   # the stages it has no hook for
UNHEARD = ("PreCompact",)
CARRIES = True
LOADS_AGENTS = True
START_NOTE = None
MESSAGE_TOOLS = ("write_agent",)
TOOLS = {"run_in_terminal": "Bash", "create_file": "Write", "replace_string_in_file": "Edit",
         "multi_replace_string_in_file": "Edit", "insert_edit_into_file": "Edit", "edit_notebook_file": "Edit",
         "apply_patch": "Edit", "runSubagent": "Agent", "skill": "Skill"}
FIELDS = {"path": "file_path", "filePath": "file_path", "file_text": "content", "code": "new_string",
          "newCode": "new_string", "new_str": "new_string", "newString": "new_string", "agent_type": "subagent_type",
          "agentName": "subagent_type", "reasoning_effort": "effort"}
GITHUB = re.compile(r"(?:mcp_)?github[\w.]*?(?:-mcp-server)?[-_](?!repo$|text_search$)([a-z]\w+)")   # its GitHub server
QUIET = (r"(?:read|stop|list|write)_(?:bash|powershell|agent|agents)|fetch_copilot_cli_documentation|report_intent|sql"
         r"|session_store_sql|run_program|run_dynamic_workflow|dynamic_workflows_manage|exit_plan_mode|store_memory|view"
         r"|task_complete|show_file|memory|view_image|create_directory|create_new_\w+|run_notebook_cell|install_extension"
         r"|terminal_\w+|switch_agent|\w+_subagent|copilot_getNotebookSummary|search_workspace_symbols"
         r"|resolve_memory_file_uri"
         r"|github_repo"
         r"|read_\w+|list_\w+|get_\w+|\w+_search|manage_todo_list|\w+_todos?|vscode_\w+|fetch_webpage|open_\w+|run_task"
         r"|runTests|test_failure|semantic\w*|think")
EXIT_CODE = re.compile(r"with exit code (-?\d+)>?\s*$")
ROOT = re.compile(r"session-state[\\/]([\w-]+)[\\/]")


def snake(name):
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower()


def chat_of(data):
    """The chat a call belongs to: an agent's is its parent's, or the one its record is kept under."""
    kept = ROOT.search(str(data.get("transcript_path") or "")) if data.get("agent_id") else None
    return kept[1] if kept else data.get("parent_agent_id") or data.get("session_id")


def read(data):
    data = {**{snake(k): v for k, v in data.items()}, **{k: v for k, v in data.items() if snake(k) == k}}
    given, tool, files = data.get("tool_input"), data.get("tool_name"), []
    shaped = {**data, "session_id": chat_of(data)}
    if isinstance(tool, str):
        shaped["tool_name"] = named(tool)
    if isinstance(given, dict):
        fields = {FIELDS.get(k, k): v for k, v in given.items()}
        patch = next((given[k] for k in ("input", "patch", "command") if isinstance(given.get(k), str)
                      and "*** Begin Patch" in given[k]), None) if shaped.get("tool_name") == "Edit" else None
        if patch is not None:
            files = plain.patched(patch)
        elif isinstance(given.get("replacements"), list):
            files = [(r.get("filePath"), r.get("newString") or "") for r in given["replacements"]
                     if isinstance(r, dict) and isinstance(r.get("filePath"), str)]
        if files:
            fields = {"file_path": files[0][0], "content": files[0][1]}
        if given.get("mode") in ("background", "async") or given.get("isBackground"):   # an agent's, a command's
            fields["run_in_background"] = True
        shaped["tool_input"] = fields
        if given.get("command") == "view" and shaped.get("tool_name") == "Edit":   # its editor tool only reads here
            shaped["tool_name"] = "view"
        elif tool == "create_and_run_task" and isinstance(given.get("task"), dict):
            task = given["task"]
            shaped.update(tool_name="Bash", tool_input={"command": " ".join(
                str(part) for part in [task.get("command") or "", *(task.get("args") or [])])})
    elif isinstance(given, str) and shaped.get("tool_name") == "Edit":   # a patch given as bare text
        files = plain.patched(given)
        shaped["tool_input"] = {"file_path": files[0][0], "content": files[0][1]} if files else {}
    if "tool_result" in data:
        shaped["tool_response"] = answered(data["tool_result"])
    return plain.Event(shaped, given, files)


def named(tool):
    """The tool's name as the guards know it."""
    if tool in TOOLS:
        tool = TOOLS[tool]
    if tool == "Bash" and sys.platform == "win32":
        return "PowerShell"
    ours = GITHUB.fullmatch(tool)
    return f"mcp__github__{ours[1]}" if ours else tool


def answered(result):
    """What a call gave back: its text, and the exit code of its command where the text ends with one."""
    if not isinstance(result, dict):
        return result
    text = result.get("text_result_for_llm") or result.get("textResultForLlm")
    text = text if isinstance(text, str) else ""
    code = EXIT_CODE.search(text)
    failed = (result.get("result_type") or result.get("resultType") or "success") != "success"
    return {"stdout": text, "exit_code": int(code[1]) if code else 1 if failed else None}   # None: it doesn't say


def reply(entry, denial, text, shown=None):
    if denial:
        said = f"{denial}\n{text}" if text else denial
        decided = {"permissionDecision": "deny", "permissionDecisionReason": said}
        return port.Reply(json.dumps({**decided, "hookSpecificOutput": {"hookEventName": entry["event"], **decided}},
                                     ensure_ascii=False) + "\n", "", 0)
    said = {"systemMessage": shown} if shown else {}
    if text:   # before a call it is read from hookSpecificOutput, after it and at the start from the top level
        said.update(additionalContext=text,
                    hookSpecificOutput={"hookEventName": entry["event"], "additionalContext": text})
    return port.Reply(json.dumps(said, ensure_ascii=False) + "\n" if said else "", "", 0)


def carried_file(session):
    return chat_file(os.path.join(data_folder(), "carried"), session, ".txt")


def carry(event, said):
    """Keep what the hook of the work owner's message answered, for the hook that follows it."""
    path, text = carried_file(event.session), json.loads(said).get("additionalContext", "") if said else ""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", errors="replace") as f:
        f.write(text)


def carried(event, data):
    """The answer of the hook that follows the message: the message with what was kept for it, once; "" for none."""
    whole = data.get("transformedPrompt")
    if event.agent_id or not isinstance(whole, str):
        return ""
    path, text = carried_file(event.session), ""
    with contextlib.suppress(OSError):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        os.remove(path)
    return json.dumps({"modifiedTransformedPrompt": f"{whole}\n\n{text}"}, ensure_ascii=False) + "\n" if text else ""


def version():
    return os.environ.get("COPILOT_CLI_BINARY_VERSION", "")


def sends_nothing(tool, given=None):
    return plain.quiet(tool, given, QUIET)
