"""Dovestar hand-over reading (the delivery stage's first step): does this tool call hand work over?

Handing over means a tool that sends work out of the session, or a shell command that does the
same; the plugin README (Hooks) lists both, and a project adds its own under "## Delivery tools" and
"## Delivery commands" in its profile (one name or regular expression per "- " line). The checks of
the delivery stage (checks/delivery.py) run only when delivery_reason says so. Shell commands are read
by shell_commands.py, which says what it can and can't read.

Every other tool passes untouched. A command it can't read passes too, with a note: a gate on every
tool that failed closed would stop all work, and the release guard stays the hard stop for pushes,
publishing and deploying. A request to this machine's own address passes: it can't tell a port that is forwarded to
another machine (`ssh -L`, a tunnel) from a local server.
"""

import os
import re

import hosts
from releases import GH_OPTION_VALUES, WRITE_METHODS, release_reason
from shell_commands import Unreadable, command_word, last_value, positional, simple_commands

HOST = hosts.current()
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


# A request that stays on this machine hands nothing over: every address is written out as the machine's own, with no
# option or variable that could send it elsewhere (a proxy, another address for the name, a config file named or kept at
# home, a redirect).
HERE_ONLY = re.compile(r"^(?:https?://)?(?:localhost|127(?:\.\d{1,3}){3}|\[::1\])(?::\d+)?(?:[/?#][^\s@\\]*)?$",
                       re.IGNORECASE)
CURL_ELSEWHERE = ("proxy", "preproxy", "socks", "resolve", "connect-to", "config", "location", "url", "next", "doh-url",
                  "unix-socket", "abstract-unix-socket", "expand", "variable", "interface", "haproxy", "dns", "netrc")
CURL_ELSEWHERE_LETTERS = set("xKL:")
CURL_LONG_VALUES = {"--request", "--header", "--output", "--max-time", "--connect-timeout", "--retry", "--retry-delay",
                    "--user", "--user-agent", "--write-out", "--cookie", "--cookie-jar", "--referer"}
PROXIES = ("http_proxy", "https_proxy", "all_proxy")


def proxied(assignments):
    """Whether a proxy variable is set, on the line or around it, with no exception for this machine."""
    given = {**os.environ, **assignments}
    excepted = re.split(r"[\s,]+", f"{given.get('no_proxy', '')},{given.get('NO_PROXY', '')}")
    return any(given.get(p) or given.get(p.upper()) for p in PROXIES) and \
        not {"localhost", "127.0.0.1", "*"} & set(excepted)


def configured(assignments):
    """Whether curl reads a config file of the user's own, which can send a request elsewhere."""
    given = {**os.environ, **assignments}
    home = given.get("HOME") or os.path.expanduser("~")
    folders = [(given.get("CURL_HOME"), ".curlrc"), (given.get("XDG_CONFIG_HOME") or f"{home}/.config", "curlrc"),
               (home, ".curlrc"), (given.get("USERPROFILE"), "_curlrc")]
    return any(folder and os.path.lexists(os.path.join(folder, name)) for folder, name in folders)


def curl_stays_here(args, assignments):
    if proxied(assignments) or configured(assignments):
        return False
    addresses, i = [], 0
    while i < len(args):
        arg, takes = args[i], False
        if arg.startswith("--"):
            name = arg[2:].partition("=")[0].removeprefix("no-")
            if any(o.startswith(name) or name.startswith(o) for o in CURL_ELSEWHERE):
                return False
            takes = "=" not in arg and (arg in CURL_LONG_VALUES or curl_long_option(arg) is not None)
        elif arg.startswith("-") and len(arg) > 1:
            for k, letter in enumerate(arg[1:]):
                if letter in CURL_ELSEWHERE_LETTERS:
                    return False
                if letter in CURL_VALUE_LETTERS:
                    takes = k == len(arg) - 2   # the value is the next word
                    break
        else:
            addresses.append(arg)
        i += 2 if takes else 1
    return bool(addresses) and all(HERE_ONLY.match(a) for a in addresses)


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


def shell_reason(words, set_before=None):
    """Why this simple command hands work over, or None: a hand-over tool, or a release (gh's own
    releases are among its write commands)."""
    name, args, assignments = command_word(words)
    judge = REASONS.get(name)
    if name == "curl" and curl_stays_here(args, {**(set_before or {}), **assignments}):
        return None
    if judge:
        return judge(args)
    if "--dry-run" in args:   # a rehearsal of a release hands nothing over
        return None
    return release_reason(name, args)


def shell_delivery(command, cwd, profile, notes):
    """Why this command line hands work over, or None; what it could not judge goes into notes."""
    try:
        commands = simple_commands(command, cwd or None)
    except Unreadable as reason:   # judge what could be read; the rest goes through, with a note
        notes.append(f"{reason}; that part of the command was let through unread.")
        commands = reason.commands
    set_before = {}   # what earlier commands of the line set, a proxy among them
    for words in commands:
        reason = shell_reason(words, set_before)
        if reason:
            return reason
        name, args, assignments = command_word(words)
        if not name or name in ("export", "declare", "typeset"):
            set_before |= assignments | dict(w.split("=", 1) for w in args if "=" in w)
    for pattern in profile.get("deliveryCommands") or []:
        try:
            if re.search(pattern, command):
                return f"the profile's delivery command {pattern!r}"
        except re.error:
            notes.append(f"ignored the profile's delivery command {pattern!r}, which isn't a valid pattern; "
                         "fix it under '## Delivery commands'.")
    return None


def delivery_reason(tool, tool_input, cwd, profile=None, notes=None):
    """Why this tool call hands work over, or None. The profile is the plan's snapshot or the profile on
    disk, as a dict (profile_snapshot.parse); notes, if given, collects what could not be judged."""
    profile = profile or {}
    notes = notes if notes is not None else []
    if tool in HOST.SHELL_TOOLS:
        command = tool_input.get("command") if isinstance(tool_input, dict) else tool_input
        reason = shell_delivery(command if isinstance(command, str) else str(command or ""), cwd, profile, notes)
        if reason or tool == HOST.MAIN_SHELL:
            return f"this command ({reason})" if reason else None
    if HOST.keeps_record(tool, tool_input):
        return None
    for pattern in HOST.HANDOVER_TOOLS + (profile.get("deliveryTools") or []):
        try:
            if re.fullmatch(pattern, tool):
                return tool
        except re.error:
            notes.append(f"ignored the profile's delivery tool {pattern!r}, which isn't a valid pattern; "
                         "fix it under '## Delivery tools'.")
    return None
