"""GitLab, also on a server of one's own (decision 0061): glab, its web interface, and its connector's tools. port.py
says what a site answers.

From glab's own source (2026-12), GitLab's documentation of its interface, its quick actions and its connector. Two
things are GitLab's alone: a comment can hold a command (/merge), and `glab mr create --fill` pushes the branch. Not
seen: a text in a file, and GitLab's coding agent assigned by its number."""
import re

from site_writes.port import HERE, LEFT_ALONE, READ, READS, TALK, Program, host_and_path, is_plain, told
from site_writes.requests import Options, api_call, asks_graphql, query_kind

NAME = "GitLab"
REQUEST = "merge request"

# ----- its web interface
FORM = re.compile(r".*?/api/v4/(?=(?:projects|groups)/)")   # on any host: no other service is known to have it
BY_CI = re.compile(r"\$\{?CI_API_V4_URL\}?/")   # GitLab's own variable for the address up to api/v4/
A_HOST = re.compile(r"(?:.*\.)?gitlab(?:\..*)?")
SIGN_IN = re.compile(r"/oauth/(?:token|authorize_device|revoke)")
OF_REQUEST = ("notes|discussions|draft_notes|approve|unapprove|subscribe|unsubscribe|todo|time_estimate"
              "|reset_time_estimate|add_spent_time|reset_spent_time|award_emoji")
PLACES = re.compile(r"(?:issues|labels|milestones|boards|epics|snippets|uploads|work_items)(?:/.+)?|ci/lint"
                    rf"|merge_requests(?:/[^/]+(?:/(?:{OF_REQUEST})(?:/.+)?)?)?"
                    r"|repository/commits/[^/]+/(?:comments|discussions)(?:/.+)?")
OUTSIDE = re.compile(r"(?:snippets|todos|markdown|user/status)(?:/.+)?")   # in no project
# In a project, by its number or by its name, written group%2Fproject.
INSIDE = re.compile(r"(?:projects|groups)/((?:[\w.~$:{}-]|%2f)+)/(.+)", re.ASCII | re.IGNORECASE)

# ----- commands in a text: https://docs.gitlab.com/user/project/quick_actions/
# It stands at the start of a line: of a word, of a field's or an option's value, or of a text in JSON.
COMMAND = r"/(merge|rebase|run_pipeline|create_merge_request|tag)(?![\w/.-])"
QUICK = re.compile(r"(?:^|\n|\\n|^-(?!-)\w|^(?:--|\S*[?&])?[\w.\[\]-]+=)[ \t]*" + COMMAND)
IN_JSON = re.compile(r'\s*[{\[].*:\s*"\s*' + COMMAND, re.DOTALL)
TITLES = re.compile(r"(?:--)?(?:title|name)=")   # in which nothing is a command
AGENT = re.compile(r"@duo-developer\b|(?:assignee\S*|^-a)[=: \"\[]*\W*duo-developer\b", re.IGNORECASE)

# ----- glab
ALIASES = {"pipe": "ci", "pipeline": "ci", "project": "repo", "stacks": "stack", "sched": "schedule", "skd": "schedule",
           "var": "variable", "cr": "container-registry", "tf": "opentofu", "terraform": "opentofu", "conf": "config",
           "rc": "runner-controller", "ac": "artifact-central", "v": "version", "df": "dependency-firewall"}
GLAB = Program(
    "glab", {"-R", "--repo"}, ALIASES,
    {"analytics", "attestation", "auth", "changelog", "check-update", "co", "completion", "config",
     "dependency-firewall", "duo", "help", "iteration", "mcp", "minder", "orbit", "search", "skills", "timelog", "user",
     "version", "whatsnew"},
    {"artifact-central", "artifact-registry", "ci", "cluster", "container-registry", "deploy-key", "deploy-token",
     "gpg-key", "incident", "issue", "job", "label", "milestone", "mr", "opentofu", "packages", "release", "repo",
     "runner", "runner-controller", "schedule", "securefile", "security", "service-account", "snippet", "ssh-key",
     "stack", "todo", "token", "variable", "work-items"},
    {"approvers", "archive", "artifact", "checkout", "clone", "contributors", "diff", "dl", "download", "ex", "export",
     "find", "get", "get-token", "go-auth", "graph", "help", "issues", "jobs", "lint", "list", "login", "lookup", "ls",
     "managers", "search", "show", "stats", "status", "trace", "users", "view", "compile"},
    {"issue": {"board", "close", "comment", "create", "del", "delete", "new", "note", "open", "reopen", "sub",
               "subscribe", "unsub", "unsubscribe", "update"},
     "incident": {"close", "comment", "note", "open", "reopen", "sub", "subscribe", "unsub", "unsubscribe"},
     "work-items": {"create", "delete", "update"},
     "mr": {"add-todo", "approve", "close", "comment", "create", "del", "delete", "issue", "new", "note", "open",
            "reopen", "revoke", "sub", "subscribe", "todo", "unapprove", "unsub", "unsubscribe", "update"},
     "label": None, "milestone": None, "snippet": None, "todo": None,
     # all but its sync stay in the local repository
     "stack": {"amend", "create", "new", "first", "infer", "last", "move", "next", "prev", "reorder", "save",
               "switch"}},
    {"agent", "config", "members", "repository", "scope", "state", "tag", "tags", "token"})
API = Options({"X": "method", "H": "header", "f": "raw-field", "F": "field", "i": "include", "h": "help"},
              {"method", "header", "raw-field", "field", "form", "input", "hostname", "jq", "output", "placeholder"},
              {"include", "paginate", "silent", "help"})
OFF = re.compile(r"--push=(?:false|0|f)", re.IGNORECASE)
FILLS = re.compile(r"--fill(?:=(?!false).*)?|-(?!-)[wy]*f\w*")

# ----- GraphQL
TALKS = re.compile(r"(?:(?:create|update|destroy)(?:diff|imagediff)?note|creatediscussion|discussiontoggleresolve"
                   r"|issue\w+|workitem\w+|epic\w+|label\w+|awardemoji\w+|todo\w+|timelog\w+|(?:create|update|destroy)"
                   r"(?:issue|epic|snippet|board)\w*|mergerequest(?:create|update|reviewerrereview|requestchanges"
                   r"|set(?:assignees|draft|labels|locked|milestone|reviewers|subscription)))", re.IGNORECASE)

# ----- the connector's tools: GitLab's own, and names that others' use for the same
TOOL = re.compile(r"mcp__.*gitlab.*?__(.+)", re.IGNORECASE)
TALK_TOOLS = re.compile(r"(?:add|create|save|update|delete|edit|resolve|publish|bulk_publish|approve|unapprove|link"
                        r"|reply|close|reopen)_(?:.*_)?(?:issues?|notes?|comments?|discussions?|threads?|labels?"
                        r"|milestones?|epics?|work_?items?|todos?|merge_requests?|merge_request_review|draft_notes?|snippets?|links?)"
                        r"|approve|authenticate|complete_authentication")
# "merge" in a name makes no write of it.
READ_TOOLS = re.compile(r"(?:get|list|search|my|download)_(?!.*(?:or|and|then)_).+|whoami|mr_discussions")


def is_its(address):
    """GitLab's by its host, or by the form of the address; never this machine's."""
    if BY_CI.match(address):
        return True
    host, path = host_and_path(address)
    return not HERE.fullmatch(host) and bool(A_HOST.fullmatch(host) or FORM.match(path))


def place_goes_on(place):
    """Whether a write to this address of GitLab's web interface, from after api/v4/, may go on."""
    place = re.split(r"[?#]", place)[0].removeprefix("/")
    found = INSIDE.fullmatch(place)
    if found:
        named, rest = found.groups()
        return ".." not in named and is_plain(rest) and bool(PLACES.fullmatch(rest))
    return is_plain(place) and bool(OUTSIDE.fullmatch(place))


def commands_in(texts):
    """What a text sent to GitLab makes it do beside being read, in words, or None."""
    for text in texts:
        found = None if TITLES.match(text) else QUICK.search(text) or IN_JSON.match(text)
        if found:
            return f"the quick action /{found[1]}"
        if AGENT.search(text):
            return "a call to GitLab's coding agent"
    return None


def address_goes_on(address):
    if commands_in([address]):
        return False
    by_ci = BY_CI.match(address)
    path = address[by_ci.end():] if by_ci else re.split(r"/api/v4/", host_and_path(address)[1], maxsplit=1)[-1]
    return place_goes_on(path) or (not by_ci and bool(SIGN_IN.fullmatch(path)))


def talks(change):
    return bool(TALKS.fullmatch(change))


def data_goes_on(addresses, data):
    if commands_in(data):
        return False
    return all(address_goes_on(a) for a in addresses) or (
        all(host_and_path(a)[1] == "/api/graphql" for a in addresses) and asks_graphql(data, talks))


def by_graphql(fields, from_file):
    queries = [f.partition("=")[2] for f in fields if f.startswith("query=")]
    kind = query_kind(queries[0], talks) if len(queries) == 1 and not from_file else "other"
    if kind in (READ, TALK) and not commands_in(fields):
        return kind, "glab api graphql"
    return LEFT_ALONE, "glab api graphql with a change, or a query that isn't written out,"


def by_api(args):
    call = api_call(args, API)
    if call is None:
        return LEFT_ALONE, "glab api with an option that isn't known here"
    address, given = call
    if "help" in given or not address:
        return READ, "glab api"
    fields = [f for name in ("raw-field", "field", "form") for f in given.get(name, [])]
    if re.fullmatch(r"(?:https?://[^/]+)?/?(?:api/)?graphql", address):
        return by_graphql(fields, "input" in given)
    methods = given.get("method") or ["POST" if fields or "input" in given else "GET"]
    if all(m.upper() in READS for m in methods):
        return READ, "glab api"
    does = commands_in([*fields, address])
    if not does and place_goes_on(re.sub(r"^(?:https?://[^/]+)?/?(?:api/v4/)?", "", address)):
        return TALK, "glab api"
    return LEFT_ALONE, f"glab api with {does or methods[-1]} to {address}"


def pushes(args):
    """How `glab mr create` makes or changes a branch, in words, or None."""
    if any(a.startswith("--auto-merge") and a != "--auto-merge=false" for a in args):
        return "--auto-merge, which merges it"
    if any(re.fullmatch(r"--(?:push|create-source-branch)(?:=(?:true|1|t))?", a, re.IGNORECASE) for a in args):
        return "an option that makes or pushes a branch"
    if any(FILLS.fullmatch(a) for a in args) and not any(OFF.fullmatch(a) for a in args):
        return "--fill, which pushes the branch (--push=false stops that)"
    from_issue = any(re.fullmatch(r"-i.*|--related-issue(?:=.*)?", a) for a in args)
    if from_issue and not any(re.fullmatch(r"-s.*|--source-branch(?:=.*)?", a) for a in args):
        return "--related-issue, which makes a branch (--source-branch names one that is there)"
    return None


def of_glab(args):
    """glab's own commands."""
    words = [a for a in args if not a.startswith("-")]
    if words[:1] == ["api"]:
        return by_api(args[args.index("api") + 1:])
    if words[:1] == ["alias"]:   # judged as what the new name stands for; one that runs a shell can't be
        shell = {"-s", "--shell"} & set(args) or args[-1].startswith("!")
        stands_for = of_glab(args[-1].split())[0] if words[1:2] == ["set"] and not shell else LEFT_ALONE
        return (READ if words[1:2] != ["set"] or stands_for != LEFT_ALONE else LEFT_ALONE), "glab alias set"
    kind, says = told(GLAB, args)
    if kind == TALK:
        said = [a for before, a in zip(["", *args], args) if before not in ("-t", "--title")]
        does = commands_in([*said, *(" ".join(pair) for pair in zip(args, args[1:]) if pair[0].startswith("-a"))])
        does = does or commands_in([" ".join(pair) for pair in zip(args, args[1:]) if "assignee" in pair[0]])
        does = does or (pushes(args) if says in ("glab mr create", "glab mr new") else None)
        if does:
            return LEFT_ALONE, f"{says} with {does}"
    return kind, says


def by_glab(args):
    kind, says = of_glab(args)
    return says if kind == LEFT_ALONE else None


def tool_goes_on(name, given):
    """Whether a call of the connector's tool may go on: no command in what it writes, and only talk."""
    return bool(READ_TOOLS.fullmatch(name) or (TALK_TOOLS.fullmatch(name) and not commands_in(texts_of(given))))


def own_tool(name, given):
    return name in ("accept_merge_request", "merge_merge_request") or (
        name in ("push_files", "create_or_update_file", "create_branch", "delete_file", "add_branch", "add_commit")
        and "project_id" in given and "branch" in given
        and ("ref" in given or not name.endswith("_branch")))   # databases have branches too


def texts_of(given):
    """Every text in an input, however deep, each with its field's name before it."""
    if isinstance(given, dict):
        return [f"{key}={text}" for key, value in given.items() for text in texts_of(value)]
    if isinstance(given, list):
        return [text for value in given for text in texts_of(value)]
    return [given] if isinstance(given, str) else []


PROGRAMS = {"glab": by_glab}
TOLD = {"glab": of_glab}
