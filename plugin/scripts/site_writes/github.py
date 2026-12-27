"""GitHub, as a site whose repositories a command can change without git's push (decision 0057): gh and hub, its web
interface, and its connector's tools. port.py says what a site answers.

The places and names below are the whole list, and it is read offline; scripts/github-writes.js compares the places
with GitHub's own published permissions when a release is prepared. Not seen: an issue given to GitHub's coding agent
by a file's content."""
import re
import unicodedata
from urllib.parse import unquote

from site_writes.port import HERE, READS, host_and_path, is_plain
from site_writes.requests import Options, api_call, asks_graphql, query_kind

NAME = "GitHub"
REQUEST = "pull request"   # what the site calls a proposed change
# The addresses below repos/<owner>/<repo>/ whose writes go on. In a pull request only what is known: update-branch
# needs no more than the permission to edit it, and changes a branch.
PLACES = re.compile(r"(?:issues|labels|milestones)(?:/.+)?|pulls(?:/[^/]+)?|pulls/comments/.+"
                    r"|pulls/[^/]+/(?:comments|reviews|requested_reviewers|artifacts|copilot-code-review)(?:/.+)?")
OUTSIDE = re.compile(r"(?:gists|notifications|markdown|user/starred|user/subscriptions)(?:/.+)?")   # in no repository
# What follows the repository's name; one variable may hold both of its halves.
REPOSITORY = (re.compile(r"repos/\$\w+/(.+)"), re.compile(r"repos/[^/]+/[^/]+/(.+)"))
HOST = r"(?:https?:/*)?(?:[^/@\s]*@)?((?:[\w-]+\.)*github(?:usercontent)?\.com)\.?(?::\d*)?(?=[/?#]|$)"
AT_GITHUB = re.compile(HOST, re.IGNORECASE)
# GitHub's, however the host is written: api%2egithub.com, {api}.github.com, a dot at its end.
GITHUBS = re.compile(r"(?:.*[@.])?github(?:usercontent)?\.com\.?(?::\d*)?", re.IGNORECASE)
# "$API/repos/o/r/contents/a": a host in a variable, taken as GitHub's where the rest is an address of its own.
BUILT_HOST = re.compile(r"\$\{?\w+\}?/(?:api/v3/)?repos/[^/]+/[^/]+/(?:contents|git|merges|merge-upstream|branches"
                        r"|releases|pulls/[^/]+/(?:merge|update-branch))\b")
# A company's own: GitHub Enterprise Server by the form of its address, Enterprise Cloud by its host.
OWN_SERVER = re.compile(r"(?:https?:/*)?(?:[^/@\s]*@)?[\w.-]+(?::\d+)?/api/v3/(?=repos/)", re.IGNORECASE)
OWN_CLOUD = re.compile(r"(?:https?:/*)?(?:[^/@\s]*@)?api\.[\w-]+\.ghe\.com/", re.IGNORECASE)
GRAPHQL = re.compile(r"https://api\.(?:github|[\w-]+\.ghe)\.com/graphql")
SIGN_IN = re.compile(r"login/(?:device/code|oauth/access_token)")
# GitHub's coding agent, given an issue, writes code of its own.
AGENT = "copilot"
ASSIGNS = re.compile(r"(?:--(?:add-)?assignee(?:=|$)|-(?!-)[A-Za-z]*?a(?:=|$)?)(.*)", re.DOTALL)
CALLS_AGENT = re.compile(r"(?<![\w`])@copilot\b", re.IGNORECASE)   # in a comment: it goes to work on the branch
SAID = re.compile(r".*/(?:comments|replies|reviews|events)(?:/\d+)?(?:[?#].*)?")   # where a comment is written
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
    "issue": {"close", "comment", "create", "new", "delete", "edit", "lock", "unlock", "pin", "unpin", "reopen",
              "transfer"},
    "pr": {"close", "comment", "create", "new", "edit", "lock", "unlock", "ready", "reopen", "review"},
    "label": None, "gist": None, "project": None,
}
DELETES_BRANCH = re.compile(r"-(?!-)[a-z]*d|--delete-branch(?!=false)")
API = Options({"X": "method", "H": "header", "f": "raw-field", "F": "field", "q": "jq", "t": "template", "p": "preview",
               "i": "include", "h": "help"},
              {"method", "header", "raw-field", "field", "input", "hostname", "jq", "template", "preview", "cache"},
              {"include", "paginate", "slurp", "silent", "verbose", "help"})

# ----- GraphQL
TALK = re.compile(r"issue|comment|label|reaction|review|discussion|projectv2|star$|subscription|upvote|assignees"
                  r"|^(?:create|update|close|reopen)pullrequest$|lockable$|^convertpullrequesttodraft$", re.IGNORECASE)
CODE = re.compile(r"branch|commit|merge|revert|repository|ruleset|ref(?:s|erences)?$|file|agent|enterprise"
                  r"|collaborator|team|organization|policy|settings?$", re.IGNORECASE)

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


def place_goes_on(place):
    """Whether a write to this address of GitHub's web interface, without its host, may go on."""
    place = re.split(r"[?#]", re.sub(r"\{(owner|repo)\}", r"\1", place))[0]
    place = re.sub(r"^/?(?:api/v3/)?", "", place)
    if not is_plain(place):
        return False
    inside = [found[1] for found in (form.fullmatch(place) for form in REPOSITORY) if found]
    return bool(OUTSIDE.fullmatch(place)) or any(PLACES.fullmatch(rest) for rest in inside)


def is_its(address):
    """Whether an address is GitHub's, also with more slashes, or with marks or other letters in its host."""
    host = re.split(r"[/?#]", re.sub(r"^\w*:/*", "", address))[0]
    host = unicodedata.normalize("NFKC", unquote(host))
    marked = re.search(r"[{}\[\]]", host) and "git" in host.lower()
    own = OWN_CLOUD.match(address) or (OWN_SERVER.match(address) and not HERE.fullmatch(host_and_path(address)[0]))
    return bool(marked or own or GITHUBS.fullmatch(host) or BUILT_HOST.match(address))


def address_goes_on(address):
    """The same for a whole address: GitHub's own site takes only a sign-in."""
    own = OWN_SERVER.match(address) or OWN_CLOUD.match(address)
    if own:
        return place_goes_on(address[own.end():])
    found = AT_GITHUB.match(address)
    if not found:   # a host in a variable, or one written in an unusual way
        return False
    host, rest = found[1].lower(), address[found.end():]
    if host == "api.github.com":
        return place_goes_on(rest)
    return host == "github.com" and bool(SIGN_IN.fullmatch(rest[1:]))


def talks(change):
    """Whether a GraphQL change of this name is talk about the work."""
    return bool(TALK.search(change) and not CODE.search(change))


def by_api(args):
    call = api_call(args, API)
    if call is None:
        return "gh api with an option that isn't known here"
    address, given = call
    if "help" in given or not address:
        return None
    fields = given.get("raw-field", []) + given.get("field", [])
    methods = given.get("method") or ["POST" if fields or "input" in given else "GET"]
    if re.fullmatch(r"(?:https?://[^/]+)?/?(?:api/)?graphql", address):
        queries = [f.partition("=")[2] for f in fields if f.startswith("query=")]
        kinds = {query_kind(q, talks) for q in queries} \
            if len(queries) == 1 and "input" not in given and not calls_agent(fields) else {"other"}
        return None if kinds <= {"read", "talk"} else "gh api graphql with a change, or a query that isn't written out,"
    if all(m.upper() in READS for m in methods):
        return None
    place = address_goes_on(address) if AT_GITHUB.match(address) else place_goes_on(address)
    to_agent = any(AGENT_FIELD.match(f) for f in fields) or (SAID.fullmatch(address) and calls_agent(fields))
    if place and not to_agent:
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


def calls_agent(texts):
    """Whether a comment among these calls the coding agent."""
    return any(CALLS_AGENT.search(t) for t in texts)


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
        return f"gh {group} {verb} to @copilot, which writes code," \
            if verb in ("comment", "review") and calls_agent(args) else None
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


def data_goes_on(addresses, data):
    """Whether a write to these addresses of GitHub's, with this data, may go on."""
    if any(re.search(r"agent_assignment|assignees?\b.*copilot", d, re.IGNORECASE) for d in data):
        return False
    if calls_agent(data) and any(SAID.fullmatch(a) or a.endswith("/graphql") for a in addresses):
        return False
    return all(address_goes_on(a) for a in addresses) or (
        all(GRAPHQL.fullmatch(a) for a in addresses) and asks_graphql(data, talks))


def tool_goes_on(name, given):
    """Whether a call of the connector's tool may go on."""
    coding = "agent_assignment" in given or any(AGENT in str(v).lower() for k, v in given.items() if "assign" in k)
    said = re.search(r"comment|review", name) and calls_agent([str(v) for v in given.values()])
    return name in TALK_TOOLS and not coding and not said


def own_tool(name, given):
    """The names that GitHub's own connector gives to its writes: some are no other service's, others are GitHub's where
    a repository and a branch go with them."""
    return name in OWN_TOOLS or (name in WITH_A_BRANCH and {"owner", "repo", "branch"} <= set(given))


OWN_TOOLS = {"merge_pull_request", "update_pull_request_branch", "assign_copilot_to_issue",
             "create_pull_request_with_copilot"}
WITH_A_BRANCH = {"push_files", "delete_file", "create_branch", "create_or_update_file"}
PROGRAMS = {"gh": by_gh, "hub": by_hub}
TOLD = {}   # delivery_gate.gh_reason
