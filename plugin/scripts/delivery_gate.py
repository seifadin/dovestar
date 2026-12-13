"""Dovestar delivery gate (PreToolUse, every tool): blocks handing work over while this chat's
open-points list still has open points (Ready and Done). Exit 2 with the reason blocks the tool.

It reads the open-points list first: with nothing open, no tool is even judged. Handing over means
a tool that sends work out of the session, or a shell command that does the same; the plugin
README (Hooks) lists both, and a project adds its own under "## Delivery tools" and
"## Delivery commands" in .dovestar/profile.md (one name or regular expression per "- " line).
Shell commands are read by shell_commands.py, which says what it can and can't read.

Every other tool passes untouched. Input it can't read, or a command it can't read, passes too,
with a note: a gate on every tool that failed closed would stop all work, and the release guard
stays the hard stop for pushes, publishing and deploying. Once a tool is known to hand work over,
a list that exists but can't be read blocks it.
"""
import json
import os
import re
import sys

from hook_support import record_error
from open_points import open_points, path_for
from releases import GH_OPTION_VALUES, WRITE_METHODS, release_reason
from shell_commands import Unreadable, command_word, last_value, positional, simple_commands

# Tool names as Claude sees them; the server part may carry a prefix in other environments
# (mcp__<prefix>claude-artifacts__…), so it is matched loosely. GitHub: every tool but reads.
DELIVERY = [
    r"SendUserFile",
    (r"mcp__.*claude-artifacts__(publish_files|publish_version|edit_version|create_from_type|copy_file|copy_asset"
     r"|upload_asset|delete_artifact)"),
    r"mcp__.*Claude_Docs__(batch|update|create|delete)",
    r"mcp__.*github__(?!(?:get|list|search)_)(?!.*_read$).+",
]
PROJECT_WRITES = {"project_write", "project_delete"}
# gh: every command hands work over except reads (as with GitHub's own tools above). Groups that
# only read or change the local set-up, and the verbs that read, pass.
GH_LOCAL_GROUPS = {"help", "version", "completion", "auth", "browse", "search", "status", "config", "alias",
                   "extension", "attestation"}
GH_READ_VERBS = {"view", "list", "ls", "status", "diff", "checks", "checkout", "clone", "download", "watch",
                 "get", "logs", "check", "verify", "ssh", "code", "help", "set-default"}
GH_NESTED_GROUPS = {"deploy-key", "autolink", "license", "gitignore"}   # gh repo <group> <verb>
GH_FIELDS = re.compile(r"(?:-[fF]|--field|--raw-field|--input)(?:$|=)|-[fF].")
# curl: its short options that take a value (in a cluster, the rest of it is that value), and
# its long options that send data (accepted when shortened to 3 letters or more, as curl does).
CURL_VALUE_LETTERS = set("AbcCdDeEFHKmoPQrTtuUwxXyYz")
CURL_DATA_LONG = ("data", "data-ascii", "data-binary", "data-raw", "data-urlencode", "form", "form-string",
                  "upload-file", "json")
ABBREVIATION_MIN = 3   # curl accepts a long option shortened to this many letters or more
SHOWN_POINTS = 8   # open points named in the block message
CURL_GET_DATA = {"-d", "--data", "--data-ascii", "--data-binary", "--data-raw", "--data-urlencode"}
WGET_SENDS = re.compile(r"--(?:post-data|post-file|body-data|body-file)(?:$|=)")
# Options of scp and rsync that take a value (given as a separate word).
COPY_OPTION_VALUES = {
    "scp": {"-P", "-i", "-o", "-F", "-c", "-l", "-S", "-J", "-D", "-X"},
    "rsync": {"-e", "--rsh", "--exclude", "--include", "-f", "--filter", "--exclude-from", "--include-from",
              "--files-from", "--port", "--chmod", "--log-file", "--password-file", "-T", "--temp-dir",
              "--partial-dir", "--backup-dir", "--compare-dest", "--link-dest", "--copy-dest", "-B",
              "--block-size", "--bwlimit", "--timeout", "--max-size", "--min-size", "--suffix", "-M",
              "--remote-option", "--out-format", "--rsync-path", "--chown", "--usermap", "--groupmap"},
}
REMOTE = re.compile(r"^(?:rsync://|(?:[\w.-]+@)?(?:[\w.-]+|\[[0-9A-Fa-f:.]+\]):)")


def gh_words(args):
    """gh's group, verb and further plain words, past options and their values."""
    return positional(args, GH_OPTION_VALUES)


def graphql_reason(args):
    """A GraphQL call is a read unless its query is a mutation, or can't be read."""
    for i, arg in enumerate(args):
        value = None
        if arg in ("-f", "-F", "--field", "--raw-field") and i + 1 < len(args):
            value = args[i + 1]
        elif re.match(r"--(?:raw-)?field=|-[fF].", arg):
            value = arg.split("=", 1)[-1] if arg.startswith("--") else arg[2:]
        elif arg == "--input" or arg.startswith("--input="):
            return "gh api graphql with --input (the query can't be read)"
        if value is not None and value.startswith("query="):
            query = re.sub(r"(?m)^\s*#.*$", "", value[len("query="):]).strip()   # without comments
            if not re.match(r"(?:\{|(?:query|subscription|fragment)\b)", query):
                return "gh api graphql with a mutation or a query it can't read"
            if re.search(r"\}\s*mutation\b", query):
                return "gh api graphql with a mutation"
    return None


def api_reason(args):
    """gh api: a write by its method, or by fields unless -X GET."""
    method = last_value(args, ("-X",), ("--method",))
    if method in WRITE_METHODS:
        return f"gh api with {method}"
    if method != "GET" and any(GH_FIELDS.match(a) for a in args):
        return "gh api with fields (a write unless -X GET)"
    return None


def gh_reason(args):
    rest = gh_words(args)
    if rest[:2] == ["api", "graphql"]:
        return graphql_reason(args)
    if rest[:1] == ["api"]:
        return api_reason(args)
    if not rest or rest[0] in GH_LOCAL_GROUPS or {"--help", "-h", "--list"} & set(args):   # help, or a listing
        return None
    nested = rest[1:2] and rest[1] in GH_NESTED_GROUPS   # gh repo deploy-key <verb>
    verb_at = 2 if nested else 1
    verb = rest[verb_at] if len(rest) > verb_at else None
    if verb is None or verb in GH_READ_VERBS or verb.endswith("-list"):
        return None
    return f"gh {' '.join(rest[:verb_at + 1])}"


def curl_long_option(arg):
    """The full name of a data-sending long option (as written, or shortened), or None."""
    option = arg[2:].split("=", 1)[0]
    if len(option) < ABBREVIATION_MIN:
        return None
    return next((o for o in CURL_DATA_LONG if o.startswith(option)), None)


def curl_sends(args):
    """(sends data, uploads a file, asks for a GET) from curl's options."""
    get = "--get" in args
    data = upload = None
    for arg in args:
        if arg.startswith("--"):
            full = curl_long_option(arg)
            if full == "upload-file":
                upload = "--" + full
            elif full:
                data = data or "--" + full
        elif arg.startswith("-") and len(arg) > 1:
            for letter in arg[1:]:   # a cluster: up to the first letter that takes a value
                get = get or letter == "G"
                if letter == "T":
                    upload = "-T"
                elif letter in "dF":
                    data = data or "-" + letter
                if letter in CURL_VALUE_LETTERS:
                    break
    return data, upload, get


def curl_reason(args):
    method = last_value(args, ("-X",), ("--request",))
    if method in WRITE_METHODS:
        return f"curl with {method}"
    data, upload, get = curl_sends(args)
    if upload:
        return f"curl {upload}"
    if data and not (get and data in CURL_GET_DATA):
        return f"curl {data}"
    return None


def wget_reason(args):
    for arg in args:
        if WGET_SENDS.match(arg):
            return f"wget {arg.split('=')[0]}"
    if last_value(args, (), ("--method",)) in WRITE_METHODS:
        return "wget with a write method"
    return None


def copy_reason(name, args):
    positional, i = [], 0
    while i < len(args):
        if args[i] in COPY_OPTION_VALUES[name]:
            i += 2
            continue
        if not args[i].startswith("-"):
            positional.append(args[i])
        i += 1
    return f"{name} to another machine" if positional and REMOTE.match(positional[-1]) else None


REASONS = {
    "gh": gh_reason,
    "curl": curl_reason,
    "wget": wget_reason,
    "scp": lambda args: copy_reason("scp", args),
    "rsync": lambda args: copy_reason("rsync", args),
}


def shell_reason(words):
    """Why this simple command hands work over, or None: a hand-over tool, or a release (gh's own
    releases are among its write commands)."""
    name, args, _ = command_word(words)
    judge = REASONS.get(name)
    if judge:
        return judge(args)
    if "--dry-run" in args:   # a rehearsal of a release hands nothing over
        return None
    return release_reason(name, args)


def profile_section(cwd, heading):
    """A list from the project's profile on disk ("- item" lines under the heading), if it has one;
    a "none" line is no item."""
    for base in filter(None, (os.environ.get("CLAUDE_PROJECT_DIR"), cwd)):
        path = os.path.join(base, ".dovestar", "profile.md")
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        section = re.search(r"^## " + heading + r"\s*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
        if section:
            items = [m.strip().strip("`") for m in re.findall(r"^- (.+)$", section.group(1), re.MULTILINE)]
            return [item for item in items if item.lower().rstrip(".") != "none"]
    return []


def shell_delivery(command, cwd):
    """Why this command line hands work over, or None."""
    try:
        commands = simple_commands(command, cwd or None)
    except Unreadable as reason:   # judge what could be read; the rest goes through, with a note
        sys.stderr.write(f"Dovestar delivery gate: {reason}; that part of the command was let through unread.\n")
        commands = reason.commands
    for words in commands:
        reason = shell_reason(words)
        if reason:
            return reason
    for pattern in profile_section(cwd, "Delivery commands"):
        try:
            if re.search(pattern, command):
                return f"the profile's delivery command {pattern!r}"
        except re.error:
            sys.stderr.write(f"Dovestar delivery gate: ignored the profile's delivery command {pattern!r}, "
                             "which isn't a valid pattern; fix it under '## Delivery commands'.\n")
    return None


def delivery_reason(tool, tool_input, cwd):
    """Why this tool call hands work over, or None."""
    if tool == "Bash":
        command = tool_input.get("command") if isinstance(tool_input, dict) else tool_input
        reason = shell_delivery(command if isinstance(command, str) else str(command or ""), cwd)
        return f"this command ({reason})" if reason else None
    if tool == "Projects":
        method = tool_input.get("method") if isinstance(tool_input, dict) else None
        if isinstance(method, str):
            return tool if method.strip().lower() in PROJECT_WRITES else None
        malformed = any(w in str(tool_input).lower() for w in PROJECT_WRITES)   # judge by its text
        return tool if malformed else None
    for pattern in DELIVERY + profile_section(cwd, "Delivery tools"):
        try:
            if re.fullmatch(pattern, tool):
                return tool
        except re.error:
            sys.stderr.write(f"Dovestar delivery gate: ignored the profile's delivery tool {pattern!r}, "
                             "which isn't a valid pattern; fix it under '## Delivery tools'.\n")
    return None


def main():
    try:
        data = json.loads(sys.stdin.read())
    except ValueError:
        data = None
    if not isinstance(data, dict):
        sys.stderr.write("Dovestar delivery gate: could not read the hook input; the tool was let through.\n")
        return 0
    tool = str(data.get("tool_name") or "")
    session = data.get("session_id")
    try:   # the list first: with nothing open, no tool needs judging
        still_open, error = open_points(session), None
    except OSError as failure:
        still_open, error = None, failure
    if not still_open and error is None:
        return 0
    what = delivery_reason(tool, data.get("tool_input"), str(data.get("cwd") or ""))
    if not what:
        return 0
    if error is not None:
        sys.stderr.write(f"Dovestar: {what} hands work over, but the open-points list {path_for(session)} "
                         f"can't be read ({error.__class__.__name__}). Fix or remove it first.\n")
        return 2
    shown = "\n".join(f"  - {p}" for p in still_open[:SHOWN_POINTS])
    shown += "\n  - …" if len(still_open) > SHOWN_POINTS else ""
    sys.stderr.write(
        f"Dovestar: {what} hands work over, but {len(still_open)} point(s) are still open in "
        f"{path_for(session)}:\n{shown}\n"
        "Settle each one with the user (done, decided, or set aside by them) and tick it ('- [x]') first.\n")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as error:   # the safety net: say what happened, keep the details, let the tool through
        log = record_error("delivery gate")
        where = f" Details: {log}." if log else ""
        sys.stderr.write(f"Dovestar delivery gate: unexpected {error.__class__.__name__}; "
                         f"the tool was let through.{where}\n")
        sys.exit(0)
