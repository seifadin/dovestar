"""What changes a repository on GitHub without git's push: gh, a web request, and a connector's tools (decision 0057).

Three steps. A call that reads goes on. One that writes goes on where nothing but talk about the work can change:
issues, labels, milestones, and a pull request's own text, comments and reviews. Any other write is left to the user,
a kind that GitHub adds later included. A write whose form isn't fully known here (an unknown option, an address with
marks in it, a GraphQL query in a file) counts as any other.

The places and names below are the whole list, and it is read offline; scripts/github-writes.js compares the places
with GitHub's own published permissions when a release is prepared. Not seen: a request to another site, one that a
program makes itself, an address held in a file or in a variable that the line doesn't set, and an issue given to
GitHub's coding agent by a file's content."""
import json
import re
import unicodedata
from urllib.parse import unquote

import hosts
from shell_commands import SUB

READS = {"GET", "HEAD"}
# The addresses below repos/<owner>/<repo>/ whose writes go on. In a pull request only what is known: update-branch
# needs no more than the permission to edit it, and changes a branch.
PLACES = re.compile(r"(?:issues|labels|milestones)(?:/.+)?|pulls(?:/[^/]+)?|pulls/comments/.+"
                    r"|pulls/[^/]+/(?:comments|reviews|requested_reviewers|artifacts|copilot-code-review)(?:/.+)?")
OUTSIDE = re.compile(r"(?:gists|notifications|markdown|user/starred|user/subscriptions)(?:/.+)?")   # in no repository
# What follows the repository's name; one variable may hold both of its halves.
REPOSITORY = (re.compile(r"repos/\$\w+/(.+)"), re.compile(r"repos/[^/]+/[^/]+/(.+)"))
# An address with nothing in it that gh or curl would work out, and no hidden dot, slash or percent.
WRITTEN_OUT = re.compile(r"(?:[\w.~$:/@+-]|%(?!2[ef5]))+", re.ASCII | re.IGNORECASE)
HOST = r"(?:https?:/*)?(?:[^/@\s]*@)?((?:[\w-]+\.)*github(?:usercontent)?\.com)\.?(?::\d*)?(?=[/?#]|$)"
AT_GITHUB = re.compile(HOST, re.IGNORECASE)
# GitHub's, however the host is written: api%2egithub.com, {api}.github.com, a dot at its end.
GITHUBS = re.compile(r"(?:.*[@.])?github(?:usercontent)?\.com\.?(?::\d*)?", re.IGNORECASE)
# "$API/repos/o/r/contents/a": a host in a variable, taken as GitHub's where the rest is an address of its own.
BUILT_HOST = re.compile(r"\$\{?\w+\}?/(?:api/v3/)?repos/[^/]+/[^/]+/(?:contents|git|merges|merge-upstream|branches"
                        r"|releases|pulls/[^/]+/(?:merge|update-branch))\b")
SIGN_IN = re.compile(r"login/(?:device/code|oauth/access_token)")
# GitHub's coding agent, given an issue, writes code of its own.
AGENT = "copilot"
ASSIGNS = re.compile(r"(?:--(?:add-)?assignee(?:=|$)|-(?!-)[A-Za-z]*?a(?:=|$)?)(.*)", re.DOTALL)
AGENT_FIELD = re.compile(r"\W*(?:agent_assignment\b|assignees?\b.*copilot)", re.IGNORECASE | re.DOTALL)

# ----- gh
# Groups that change nothing on GitHub but the sign-in, and the others.
LOCAL = {"attestation", "auth", "browse", "co", "completion", "config", "copilot", "ext", "extension", "help",
         "licenses", "search", "status", "version"}
GROUPS = {*LOCAL, "agent-task", "alias", "api", "cache", "codespace", "cs", "gist", "gpg-key", "issue", "label",
          "org", "pr",
          "preview", "project", "release", "repo", "ruleset", "run", "secret", "skill", "ssh-key", "variable",
          "workflow"}
READ_VERBS = {"view", "list", "ls", "status", "diff", "checks", "checkout", "clone", "download", "watch", "get", "logs",
              "check", "verify", "verify-asset", "ssh", "code", "help", "set-default", "search", "preview"}
NESTED = {"deploy-key", "autolink", "license", "gitignore"}   # gh repo <group> <verb>
# The verbs that write and go on; None: every one of the group.
TALK_VERBS = {
    "issue": {"close", "comment", "create", "new", "delete", "edit", "lock", "unlock", "pin", "unpin", "reopen"},
    "pr": {"close", "comment", "create", "new", "edit", "lock", "unlock", "ready", "reopen", "review"},
    "label": None, "gist": None, "project": None,
}
DELETES_BRANCH = re.compile(r"-(?!-)[a-z]*d|--delete-branch(?!=false)")
# gh api's options: whether each takes a value.
API_OPTIONS = {"X": "method", "H": "header", "f": "raw-field", "F": "field", "q": "jq", "t": "template", "p": "preview",
               "i": "include", "h": "help"}
API_VALUES = {"method", "header", "raw-field", "field", "input", "hostname", "jq", "template", "preview", "cache"}
API_ALONE = {"include", "paginate", "slurp", "silent", "verbose", "help"}

# ----- GraphQL
TALK = re.compile(r"issue|comment|label|reaction|review|discussion|projectv2|star$|subscription|upvote|assignees"
                  r"|^(?:create|update|close|reopen)pullrequest$|lockable$|^convertpullrequesttodraft$", re.IGNORECASE)
CODE = re.compile(r"branch|commit|merge|revert|repository|ruleset|ref(?:s|erences)?$|file|agent|enterprise"
                  r"|collaborator|team|organization|policy|settings?$", re.IGNORECASE)
TEXTS = re.compile(r'"""(?:[^\\]|\\.)*?"""|"(?:[^"\\\n]|\\.)*"|#[^\n\r]*', re.DOTALL)   # strings and comments
# What a query declares and its directives: names before a bracket that are no change.
AROUND = re.compile(r"\b(?:mutation|query|subscription)\b\s*\w*\s*\([^()]*\)|@\w+\s*\([^()]*\)")

# ----- a connector's tools
TOOL = re.compile(r"mcp__.*github.*?__(.+)", re.IGNORECASE)
TALK_TOOLS = {"add_comment_to_pending_review", "add_issue_comment", "add_reply_to_pull_request_comment", "create_gist",
              "create_issue", "create_pull_request", "create_pull_request_review", "discussion_comment_write",
              "dismiss_notification", "issue_write", "label_write", "manage_notification_subscription",
              "manage_repository_notification_subscription", "mark_all_notifications_read", "projects_write",
              "pull_request_review_write", "request_copilot_review", "star_repository", "sub_issue_write",
              "unstar_repository", "update_gist", "update_issue", "update_issue_comment", "update_issue_status",
              "update_pull_request",
              "add_pull_request_review_comment", "resolve_review_thread",
              # what a chat does for itself: signing in, and hearing about a pull request
              "authenticate", "complete_authentication", "subscribe_pr_activity", "unsubscribe_pr_activity"}

LEFT = ("{what} changes a repository on GitHub, and that is the user's to do, like a push. Reading goes on, and so do "
        "issues, comments, labels, reviews and opening a pull request, each written out plainly.")


def place_goes_on(place):
    """Whether a write to this address of GitHub's web interface, without its host, may go on."""
    place = re.split(r"[?#]", re.sub(r"\{(owner|repo)\}", r"\1", place))[0]
    place = re.sub(r"^/?(?:api/v3/)?", "", place)
    if not WRITTEN_OUT.fullmatch(place) or "//" in place or {".", ".."} & set(place.split("/")):
        return False
    inside = [found[1] for found in (form.fullmatch(place) for form in REPOSITORY) if found]
    return bool(OUTSIDE.fullmatch(place)) or any(PLACES.fullmatch(rest) for rest in inside)


def is_githubs(address):
    """Whether an address is GitHub's, also with more slashes, or with marks or other letters in its host."""
    host = re.split(r"[/?#]", re.sub(r"^\w*:/*", "", address))[0]
    host = unicodedata.normalize("NFKC", unquote(host))
    marked = re.search(r"[{}\[\]]", host) and "git" in host.lower()
    return bool(marked or GITHUBS.fullmatch(host) or BUILT_HOST.match(address))


def address_goes_on(address):
    """The same for a whole address: GitHub's own site takes only a sign-in."""
    found = AT_GITHUB.match(address)
    if not found:   # a host in a variable, or one written in an unusual way
        return False
    host, rest = found[1].lower(), address[found.end():]
    if host == "api.github.com":
        return place_goes_on(rest)
    return host == "github.com" and bool(SIGN_IN.fullmatch(rest[1:]))


def query_kind(query):
    """"read", "talk" or "other" for a GraphQL query; one that isn't written out is "other"."""
    text = TEXTS.sub(" ", query).replace(",", " ").strip()
    if not re.match(r"\{|(?:query|mutation|subscription|fragment)\b", text) or SUB in query or '"' in text:
        return "other"
    if not text.isascii() or (re.search(r"\bfragment\b", text) and re.search(r"\bmutation\b", text, re.IGNORECASE)):
        return "other"
    if not re.search(r"\bmutation\b", text):
        return "read"
    named = re.findall(r"\b(\w+)\s*\(", AROUND.sub(" ", text))
    talks = named and all(TALK.search(n) and not CODE.search(n) for n in named)
    return "talk" if talks and "agentassignment" not in text.lower() else "other"


def api_option(arg):
    """(the options one word of gh api holds, the value written with the last one or None): -iXPUT, --method=PUT."""
    if arg.startswith("--"):
        name, equals, value = arg[2:].partition("=")
        return [name], value if equals else None
    names = []
    for at, letter in enumerate(arg[1:], 2):
        names.append(API_OPTIONS.get(letter, letter))
        if names[-1] in API_VALUES:
            return names, arg[at:].removeprefix("=") or None
    return names, None


def api_call(args):
    """(address, {option: [its values]}) of a gh api command, or None when an option isn't known."""
    words, given, rest = [], {}, list(args)
    while rest:
        arg = rest.pop(0)
        if arg == "--":
            words, rest = words + rest, []
        elif not arg.startswith("-") or arg == "-":
            words.append(arg)
        else:
            names, value = api_option(arg)
            if not set(names) <= API_VALUES | API_ALONE or (names[-1] in API_VALUES and value is None and not rest):
                return None
            if names[-1] in API_VALUES and value is None:
                value = rest.pop(0)
            for name in names:
                given.setdefault(name, []).append(value or "")
    return (words[0] if words else ""), given


def by_api(args):
    call = api_call(args)
    if call is None:
        return "gh api with an option that isn't known here"
    address, given = call
    if "help" in given or not address:
        return None
    fields = given.get("raw-field", []) + given.get("field", [])
    methods = given.get("method") or ["POST" if fields or "input" in given else "GET"]
    if re.fullmatch(r"(?:https?://[^/]+)?/?(?:api/)?graphql", address):
        queries = [f.partition("=")[2] for f in fields if f.startswith("query=")]
        kinds = {query_kind(q) for q in queries} if len(queries) == 1 and "input" not in given else {"other"}
        return None if kinds <= {"read", "talk"} else "gh api graphql with a change, or a query that isn't written out,"
    if all(m.upper() in READS for m in methods):
        return None
    place = address_goes_on(address) if AT_GITHUB.match(address) else place_goes_on(address)
    if place and not any(AGENT_FIELD.match(f) for f in fields):
        return None
    return f"gh api with {methods[-1]} to {address}"


def command_words(args):
    """(gh's plain words, past -R and its repository; what follows the first; whether an option stands before the
    command that isn't known: gh then takes the next word as its value, so the command can't be told)."""
    words, after, unknown, rest = [], [], False, list(args)
    while rest:
        arg = rest.pop(0)
        if arg in ("-R", "--repo"):
            del rest[:1]
        elif not arg.startswith("-"):
            words.append(arg)
            after = after or list(rest)
        elif words[:1] == ["api"]:
            break
        elif not words[1:] and not LOCAL & set(words) and not re.match(r"--repo=|-R.|(?:-h|--help|--version)$", arg):
            unknown = True
    return words, after, unknown


def assigns_agent(args):
    """Whether an option gives the work to the coding agent."""
    for arg, following in zip(args, [*args[1:], ""]):
        found = ASSIGNS.fullmatch(arg)
        if found and AGENT in (found[1] or following).lower():
            return True
    return False


def alias_change(verb, args):
    """gh alias: judged as what the new name stands for; one that runs a shell, or comes from a file, can't be."""
    text = args[-1]
    shell = text.startswith("!") or {"--shell", "-s"} & set(args)
    if verb == "import" or (verb == "set" and (shell or by_gh(text.split()))):
        return f"gh alias {verb}"
    return None


def by_gh(args):
    """gh's own commands, by group and verb."""
    words, after, unknown = command_words(args)
    group, verb, third = (*words, "", "", "")[:3]
    helps = args[-1:] in (["--help"], ["-h"]) and not "".join(args[-2:-1]).startswith("-")   # else a value: -b --help
    if unknown:
        return "gh with an option before its command"
    if not group or helps or (group in LOCAL and verb != "exec"):
        return None
    if group in ("api", "alias"):
        return by_api(after) if group == "api" else alias_change(verb, args)
    verb = third if verb in NESTED and third else verb
    listing = [group, verb] == ["issue", "develop"] and {"--list", "-l"} & set(args)
    if group in GROUPS and (not verb or verb in READ_VERBS or verb.endswith("-list") or listing):
        return None
    known = group in TALK_VERBS and (TALK_VERBS[group] is None or verb in TALK_VERBS[group])
    kept = [group, verb] != ["pr", "close"] or not any(DELETES_BRANCH.match(a) for a in args)
    if known and kept and not assigns_agent(args):
        return None
    return " ".join(["gh", group, verb]).rstrip()


def by_hub(args):
    """hub: git with commands of its own; its push and git's others are the guard's (release_guard.other_push)."""
    words, after, _ = command_words(args)
    if words[:1] == ["api"]:
        return by_api(after)
    writes = words[:1] in (["create"], ["delete"], ["fork"], ["sync"]) \
        or (words[:1] == ["release"] and words[1:2] in (["create"], ["edit"], ["delete"])) \
        or (words[:1] == ["pull-request"] and {"-p", "--push"} & set(args))
    return f"hub {words[0]}" if writes else None


# ----- a web request
# curl's short options that take a value, by their long names.
CURL_VALUES = {
    "d": "data", "F": "form", "H": "header", "A": "user-agent", "e": "referer", "b": "cookie", "o": "output",
    "u": "user", "w": "write-out", "x": "proxy", "X": "request", "T": "upload-file", "K": "config", "c": "cookie-jar",
    "D": "dump-header", "E": "cert", "m": "max-time", "r": "range", "C": "continue-at", "U": "proxy-user",
    "P": "ftp-port", "Q": "quote", "t": "telnet-option", "y": "speed-time", "Y": "speed-limit", "z": "time-cond",
}
# Long options whose value is no address asked for.
NO_ADDRESS = ("data", "form", "json", "header", "user-agent", "referer", "cookie", "output", "write-out", "request",
              "user", "config", "proxy", "dump-header", "cookie-jar", "upload-file")
WGET_SENDS = ("method", "post-", "body-", "execute", "config")


def is_option(name, among):
    """Whether a long option is one of these: it, a longer one that starts so, or it cut short."""
    return any(name.startswith(o) or (len(name) > 1 and o.startswith(name)) for o in among)


def curl_option(arg):
    """(a curl word's option by its long name, the value written with it or None, whether it asks by GET)."""
    if arg.startswith("--"):
        name, equals, value = arg[2:].partition("=")
        return name, value if equals else None, name == "get"
    if ":" in arg.split("=")[0] and not re.match(r"-\w*[" + "".join(CURL_VALUES) + "]", arg):   # -: is --next
        return "next", "", "G" in arg
    for at, letter in enumerate(arg[1:], 2):
        if letter in CURL_VALUES:
            return CURL_VALUES[letter], arg[at:] or None, "G" in arg[:at]
    return "", "", "G" in arg


def curl_call(args):
    """(addresses, methods asked for, the data given, whether it sends something, whether a file or a setting says
    how)."""
    addresses, options, asks, rest = [], [], False, list(args)
    while rest:
        arg = rest.pop(0)
        if not arg.startswith("-") or arg == "-":
            addresses.append(arg)
            continue
        name, value, get = curl_option(arg)
        asks = asks or get
        if value is None and rest and (name in CURL_VALUES.values() or name == "url" or is_option(name, NO_ADDRESS)):
            value = rest.pop(0)
        if name == "url":
            addresses.append(value or "")
        elif name:
            options.append((name, value or ""))

    def given(*among):
        return [v for n, v in options if is_option(n, among)]
    # -G turns data into a question, for one request alone: --next begins another.
    sends = given("form", "json", "upload-file") or (given("data") and (not asks or given("next")))
    how = given("config", "expand-", "variable", "quote") or "request-target" in dict(options)
    return addresses, given("request"), given("json", "data") if sends else [], bool(sends), bool(how)


def asks_graphql(data):
    """Whether the data of a request to GitHub's GraphQL address, written out as JSON, only reads or talks."""
    try:
        queries = [json.loads(d)["query"] for d in data]
    except (ValueError, TypeError, KeyError):
        return False
    return len(queries) == 1 and isinstance(queries[0], str) and query_kind(queries[0]) in ("read", "talk")


def by_request(program, args):
    """curl, wget and httpie's programs, when an address asked for is GitHub's."""
    configured, data = False, []
    if program == "curl":
        addresses, methods, data, sends, configured = curl_call(args)
        reads = all(m.upper() in READS for m in methods) and not configured and not sends
    else:
        addresses = plain = [a for a in args if not a.startswith("-")]
        if program in ("wget", "wget2"):
            reads = not any(is_option(a[2:].partition("=")[0], WGET_SENDS) for a in args if a.startswith("--")) \
                and not any(re.match(r"-(?!-)[bcdhKkLlmNnpqrSvx]*e", a) for a in args)
        else:   # httpie: an optional method, the address, and what is sent
            if plain and args[max(args.index(plain[0]) - 1, 0)].startswith("-"):   # it may be that option's value
                plain = plain[1:] if not is_githubs(plain[0]) else plain
            method = plain[0] if plain and re.fullmatch(r"[A-Za-z]+", plain[0]) else ""
            sent = [a for a in plain[2 if method else 1:] if re.search(r"=|@", a) and "==" not in a]
            reads = method.upper() in READS or (not method and not sent
                                                and not any(re.match("--(?:raw|form|multipart)|-f$", a) for a in args))
    ours = [a for a in addresses if is_githubs(a)]
    if reads or not ours:
        return None
    to_agent = any(re.search(r"agent_assignment|assignees?\b.*copilot", d, re.IGNORECASE) for d in data)
    if not configured and not to_agent and (
            all(address_goes_on(a) for a in ours)
            or (all(re.fullmatch(r"https://api\.github\.com/graphql", a) for a in ours) and asks_graphql(data))):
        return None
    return f"{program}'s request to GitHub"


def reason(program, args):
    """What this command changes on GitHub that is the user's to change, or None."""
    if program == "gh":
        return by_gh(args)
    if program == "hub":
        return by_hub(args)
    if program in ("curl", "wget", "wget2", "http", "https", "httpie", "xh", "xhs"):
        return by_request(program, args)
    return None


def tool_reason(tool, given=None):
    """The same for a connector's tool. A read is told by the host's own words for one."""
    found = TOOL.fullmatch(tool) if isinstance(tool, str) else None
    if not found or hosts.current().sends_nothing(tool):
        return None
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|[^A-Za-z0-9]+", "_", found[1]).lower()
    chosen = {k.lower(): v for k, v in given.items() if isinstance(k, str)} if isinstance(given, dict) else {}
    coding = "agent_assignment" in chosen or any(AGENT in str(v).lower() for k, v in chosen.items() if "assign" in k)
    return None if name in TALK_TOOLS and not coding else f"the GitHub connector's {name}"


# ----- PowerShell
WEB_CLIENTS = re.compile(r"\b(?:curl|wget|irm|iwr|invoke-(?:restmethod|webrequest)|start-bitstransfer"
                         r"|(?:web|http|rest)client|webrequest)\b", re.IGNORECASE)
# A method other than GET, a body or a file sent along, or a web client's own call, wherever it stands.
POWERSHELL_SENDS = re.compile(r"\s-(?:me\w*|cu\w*)[\s:=]+(?!get\b|head\b)[^\s:=]|\bmethod\s*=\s*(?!get\b|head\b)\w"
                              r"|\b(?:body|infile)\s*=|\s-(?:bo\w*|inf\w*|for?m?)[\s:]"
                              r"|\.(?:put|post|patch|delete|upload|send)\w*\(", re.IGNORECASE)
ONLY_SAYS = {"echo", "write-host", "write-output", "write-verbose", "#", "select-string", "sls"}
LOOKS_FOR = {"get-command", "gcm", "get-process", "install", "install-module"}   # the name after it isn't run
RUN_BY_NAME = {"gh", "hub", "curl", "wget", "wget2", "http", "https", "httpie", "xh", "xhs"}


def in_powershell(text):
    """The same for a PowerShell text, already without quotes and escapes: a program by its name, one part of the line
    at a time; PowerShell's own web requests by the whole text, since address and method may be set before."""
    for part in re.split(r"[;|&\n]+", text):
        starts = re.match(r"\s*(?:start-process|saps|start)\b", part, re.IGNORECASE)   # its arguments are a list
        each = (part.replace(",", " ") if starts else part).split()
        words = [w.strip("(){}") if set(w) & set("()") else w for w in each if w.strip("{}")]
        names = [re.sub(r"\.exe$", "", re.split(r"[\\/]", w)[-1].lower().strip("({")) for w in words]
        at = next((i for i, (before, name) in enumerate(zip(["", *names], names))
                   if name in RUN_BY_NAME and before not in LOOKS_FOR), None) \
            if names and names[0] not in ONLY_SAYS else None
        found = reason(names[at], words[at + 1:]) if at is not None else None
        if found:
            return found
    addresses = [w for w in re.split(r"[\s;|(),=]+|@\{|\}", text) if w and is_githubs(w)]
    if WEB_CLIENTS.search(text) and addresses and POWERSHELL_SENDS.search(text) \
            and not all(address_goes_on(a) for a in addresses):
        return "a web request to GitHub"
    return None
