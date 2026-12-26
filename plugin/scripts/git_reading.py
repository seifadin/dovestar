"""What a git command does to the project's files, for the read-only roles' guard and the ready gate (shell_writes.py).

changes_nothing() says whether a command only reads: an allow-list (defaults' gitReadVerbs), since git has far more
commands that write than anyone lists, and new ones come. Some commands read or write by their words (branch, tag,
stash, config): READS_WHEN says when each only reads. An option that writes a file or runs a program is never a read.
work_tree_targets() names the files a command changes in the working tree, for a command line written before the plan's
yes. A pull and a clone aren't among them: they bring in others' work, they don't write the plan's."""
import os
import re

GLOBAL_WITH_VALUE = ("-C", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--super-prefix", "--attr-source")
# Settings given with -c that can't run a program or change what a read does beyond its look.
HARMLESS_SETTING = re.compile(r"^(?:color\.|column\.|log\.|advice\.|core\.quotepath=|core\.pager=(?:cat)?$"
                              r"|core\.fsmonitor=false$|core\.abbrev=|diff\.(?:renames|algorithm|context|nameonly|noprefix|mnemonicprefix)"
                              r"|safe\.directory=|i18n\.|diff\.external=$|pager\.\w+=(?:false|cat)$)", re.IGNORECASE)
# Options, of any command, that write a file or run a program.
NEVER_A_READ = ("--output", "--ext-diff", "--upload-pack", "--receive-pack", "--exec", "--open-files-in-pager",
                "--lost-found")
SHORTEST = len("--up")   # git takes a long option cut short, as long as it stays unique
LONG_WRITES = ("--edit-description", "--unset-upstream", "--set-upstream-to", "--delete", "--move", "--copy")
LISTS = ("-l", "--list", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at", "--show-current")
BRANCH_WRITES = re.compile(r"^-(?!-)[A-Za-z]*[dDmMcCfut]|^--(?:delete|move|copy|force|set-upstream|unset-upstream|edit"
                           r"|track|create-reflog)")
TAG_WRITES = re.compile(r"^-(?!-)[A-Za-z]*[dasmfFu]|^--(?:delete|annotate|sign|message|file|force|local-user|create"
                        r"|edit)")


def cut_short(option, names):
    """Whether a word is one of these long options, whole or cut short as git allows (--upload-p=x)."""
    name = option.partition("=")[0]
    return name in names or (name.startswith("--") and len(name) >= SHORTEST and any(n.startswith(name) for n in names))


def without_values(args):
    """branch's and tag's words without the word a listing option takes (--sort -committerdate)."""
    return [a for i, a in enumerate(args) if not (i and args[i - 1] in ("--sort", "--format"))]


def plain(args):
    return [a for a in args if not a.startswith("-")]


def first(args):
    return next(iter(plain(args)), "")


def listed(args, writes):
    """branch and tag: a list, when no option writes and no name is given outside a listing option."""
    args = without_values(args)
    return not any(writes.match(a) or cut_short(a, LONG_WRITES) for a in args) and \
        (not plain(args) or any(a.split("=")[0] in LISTS for a in args)
                                                       or any(re.match(r"^-n\d*$", a) for a in args))


def config_reads(args):
    words, options = plain(args), [a for a in args if a.startswith("-")]
    if words[:1] and words[0] in ("get", "list"):
        return True
    if any(o.split("=")[0] in ("--get", "--get-all", "--get-regexp", "--get-urlmatch", "--list", "-l", "--get-color",
                               "--get-colorbool") for o in options):
        return True
    asks = ("--local", "--global", "--system", "--worktree", "--show-origin", "--show-scope", "--null", "-z", "--bool",
            "--int", "--path", "--includes", "--no-includes", "--name-only")
    return len(words) == 1 and words[0] not in ("set", "unset", "edit", "remove-section", "rename-section") \
        and all(o in asks or o.startswith("--type=") for o in options)


READS_WHEN = {
    "branch": lambda a: listed(a, BRANCH_WRITES),
    "tag": lambda a: listed(a, TAG_WRITES),
    "config": config_reads,
    "stash": lambda a: first(a) in ("list", "show"),
    "remote": lambda a: first(a) in ("", "show", "get-url"),
    "worktree": lambda a: first(a) == "list",
    "interpret-trailers": lambda a: not any(cut_short(w, ("--in-place",)) for w in a),
    "submodule": lambda a: first(a) in ("", "status", "summary"),
    "reflog": lambda a: first(a) not in ("delete", "expire", "drop", "write"),
    "notes": lambda a: first(a) in ("", "list", "show"),
    "bisect": lambda a: first(a) in ("log", "terms"),
    "bundle": lambda a: first(a) in ("verify", "list-heads"),
    "sparse-checkout": lambda a: first(a) == "list",
    "lfs": lambda a: first(a) in ("ls-files", "status", "env", "version"),
    "apply": lambda a: bool({"--check", "--stat", "--numstat", "--summary"} & set(a))
    and not any(cut_short(w, ("--apply",)) for w in a),
    "hash-object": lambda a: "-w" not in a,
    "symbolic-ref": lambda a: len(plain(a)) == 1 and not {"-d", "--delete", "-m"} & set(a),
    "archive": lambda a: not any(re.match(r"^(?:-o|--output)", w) for w in a),
}


def verb_of(args):
    """(git's command, what follows it, the settings given with -c, the folder it works in or None)."""
    settings, folder, i = [], None, 0
    while i < len(args) and args[i].startswith("-"):
        option, value = args[i], args[i + 1] if i + 1 < len(args) else ""
        if option in ("-c", "--config-env"):
            settings.append(value)
            i += 1
        elif option in ("-C", "--work-tree"):
            folder = value if folder is None or os.path.isabs(value) else os.path.join(folder, value)
            i += 1
        elif option in GLOBAL_WITH_VALUE:
            i += 1
        elif option.startswith("--work-tree="):
            folder = option.partition("=")[2]
        elif option.startswith(("-c", "--config-env=", "--exec-path=")):
            settings.append(option)
        i += 1
    return (args[i] if i < len(args) else ""), args[i + 1:], settings, folder


def changes_nothing(args, read_verbs):
    """Whether a git command only reads."""
    verb, rest, settings, _folder = verb_of(args)
    if any(not HARMLESS_SETTING.match(s) for s in settings):
        return False
    if any(cut_short(a, NEVER_A_READ) or (verb == "grep" and re.match(r"^-(?!-)\w*O", a)) for a in rest):
        return False
    if verb in READS_WHEN:
        return READS_WHEN[verb](rest)
    return verb in read_verbs or verb == ""


def named(rest):
    """The files a command names after `--`, or None."""
    return rest[rest.index("--") + 1:] if "--" in rest else None


def makes_branch(rest):
    """checkout -b X, switch -c X: a new name for where the work stands, with no other place given."""
    return bool({"-b", "-B", "-c", "-C", "--create", "--orphan"} & set(rest)) and len(plain(rest)) <= 1


def work_tree_targets(args):
    """The files and folders a git command changes in the working tree, from the folder it runs in ("." is the whole of
    it); [] when it changes none."""
    verb, rest, _settings, folder = verb_of(args)
    whole = ["."]
    if verb in ("checkout", "switch", "restore"):
        staged_only = verb == "restore" and {"--staged", "-S"} & set(rest) and not {"--worktree", "-W"} & set(rest)
        given = named(rest) or (plain(rest) if verb == "restore" else whole)
        found = [] if makes_branch(rest) or staged_only else given
    elif verb in ("rm", "mv"):
        found = [] if {"--cached", "-n", "--dry-run"} & set(rest) else plain(rest)
    elif verb == "reset":
        found = whole if {"--hard", "--merge", "--keep"} & set(rest) else []
    elif verb == "clean":
        found = [] if any(re.match(r"^-(?!-)\w*n", a) or a == "--dry-run" for a in rest) else plain(rest) or whole
    elif verb == "stash":
        found = [] if first(rest) in ("list", "show", "drop", "clear", "create", "store") else whole
    elif verb == "apply":
        found = [] if READS_WHEN["apply"](rest) or "--cached" in rest else whole
    elif verb in ("merge", "rebase", "cherry-pick", "revert", "am", "read-tree", "checkout-index"):
        found = whole
    elif verb == "submodule":
        found = whole if first(rest) in ("add", "update", "deinit") else []
    elif verb == "worktree":
        found = plain(rest)[1:2] if first(rest) in ("add", "move", "remove") else []
    else:
        found = []
    return [os.path.join(folder, f) if folder else f for f in found]
