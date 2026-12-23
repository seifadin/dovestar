"""What a shell command line writes: the files it redirects output to, and those its programs change, as far as its
words show them. Read by the ready gate and the read-only roles' guard (checks/shell.py); shell_commands.py reads the
line itself."""
import os
import re

import git_reading
from data_guard import REDIRECT
from shell_commands import (
    COMMAND_LIMIT,
    COMPARISON,
    NESTING_LIMIT,
    RESTORE,
    SHELLS,
    Scanner,
    Unreadable,
    command_word,
    program_name,
    shell_options,
    simple_commands,
    split,
)

MOVES = ("cd", "pushd", "popd")
FEEDERS = ("xargs", "parallel")   # they add words the line doesn't show to the command they run
BOTH_STREAMS = re.compile(r">&[ \t]*(?!\d+-?(?:[\s;&|<>()]|$)|-)([^\s;&|<>()]+)")   # `>& file`, not `>&2`
QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"")

def unquoted(command):
    return QUOTED.sub("''", command)


def run_inside(outer):
    """The texts a line's own shells run: `bash -c '…'` and eval, each a command line of its own."""
    try:
        commands = [words for words, _after, _inputs in split(outer)]
    except ValueError:
        return []
    found = []
    for words in commands:
        program, args, _ = command_word(words)
        if program == "eval":
            found.append(" ".join(args))
        elif program in SHELLS:
            kind, text, noexec = shell_options(args)
            found += [text] if kind in ("command", "here") and text and not noexec else []
    return found


def redirect_targets(command):
    """The files a line redirects output to, as the shell reader reads it (shell_commands.Scanner): quotes, comments,
    arithmetic, comparisons (`[[ a > b ]]`) and here-document bodies are not redirections; a command substitution's
    own redirections are, and those of a `bash -c` or an eval on the line, read the same way. A line the reader can't
    read, or one past its size limit, is judged on its whole text, quotes aside."""
    if len(command) > COMMAND_LIMIT:
        return REDIRECT.findall(unquoted(command))
    found, texts, seen = [], [command], 0
    while texts and seen < NESTING_LIMIT * 4:
        text, seen = texts.pop(), seen + 1
        try:
            outer, inner = Scanner(text).run()
        except (ValueError, Unreadable):
            return [t for t in REDIRECT.findall(unquoted(command))]
        compared = COMPARISON.sub(r"\1 : ", outer)
        targets = REDIRECT.findall(compared) + BOTH_STREAMS.findall(compared)
        found += [t.translate(RESTORE) for t in targets]
        texts += inner + run_inside(outer)
    return found


FIND_WRITES = ("-delete", "-exec", "-execdir", "-ok", "-okdir")
FIND_FILES = ("-fprint", "-fprint0", "-fprintf", "-fls")   # each takes the file it writes

def git_writes(args, defaults):
    """Why a git command is not a read, or None (git_reading.changes_nothing)."""
    if git_reading.changes_nothing(args, defaults.get("gitReadVerbs", [])):
        return None
    return f"runs git {git_reading.verb_of(args)[0]}".rstrip()


def feeds(words):
    """What xargs or parallel adds to a command's words: None when neither runs it, "" when the added words come last,
    or the text that stands for them (-I {})."""
    start = next((i for i, w in enumerate(words) if program_name(w) in FEEDERS), None)
    if start is None:
        return None
    for i, w in enumerate(words[start + 1:], start + 1):
        if w == "-I":
            return words[i + 1] if i + 1 < len(words) else ""
        if w.startswith("-I"):
            return w[2:]
    return "{}" if program_name(words[start]) == "parallel" else ""


def links_elsewhere(commands, ctx):
    """Whether the line makes a link to something that is not a free place: a path that looks free could then lead into
    the project, and the link isn't there yet when the line is judged."""
    for words in commands:
        program, args, _ = command_word(words)
        given = plain_words(args)
        if program == "mount" or (program == "ln" and not all(scratch(ctx, p) for p in given[:-1] or given)):
            return True
        if program == "cp" and any(re.match(r"^-(?!-)\w*[sl]", a) or a in ("--link", "--symbolic-link") for a in args):
            return True
    return False


def plain_words(args):
    return [a for a in args if not a.startswith("-")]


def target_directory(args):
    """The folder named by `-t DIR`, `-tDIR`, `-rt DIR`, `--target-directory DIR` or `--target-directory=DIR`."""
    for i, arg in enumerate(args):
        if arg.startswith("--target-directory="):
            return arg.partition("=")[2]
        if arg == "--target-directory" or re.fullmatch(r"-[A-Za-z]*t", arg):
            return args[i + 1] if i + 1 < len(args) else None
        if re.match(r"-[A-Za-z]*t.", arg) and not arg.startswith("--"):
            return arg.partition("t")[2]
    return None


def written_paths(name, args):
    """The paths a write command changes, as far as its words show them (None: can't tell, so not free)."""
    words = plain_words(args)
    if name in ("chmod", "chown"):
        return words[1:]
    if name in ("cp", "install", "ln", "rsync", "scp"):   # only the destination changes
        return [target_directory(args)] if target_directory(args) else words[-1:]
    if name in ("dd", "patch"):
        return patched(args) if name == "patch" else [w[3:] for w in words if w.startswith("of=")]
    if name == "sed":
        scripts = option_values(args, "e", ("--expression",)) + option_values(args, "f", ("--file",))
        given = any(re.match(r"^-(?!-)\w*[ef]|^--(?:expression|file)", a) for a in args)
        return [w for w in words if w not in scripts] if given else words[1:]
    if name == "find":
        start = []
        for a in args:
            if a.startswith(("-", "(", "!")):
                break
            start.append(a)
        return start
    return words


def patched(args):
    """What patch changes: its -o file, the file it is given, or else whatever its folder holds that the patch names."""
    out = option_values(args, "o", ("--output",))
    folder = (option_values(args, "d", ("--directory",)) or ["."])[-1]
    values = {v for letter in "oidprBDFVYz" for v in option_values(args, letter)}
    given = [w for w in plain_words(args) if w not in values][:1]
    return out or [os.path.join(folder, w) if folder != "." else w for w in given or [""]] if out or given else [folder]


def option_values(args, letter, longs=()):
    """Every value of a short option (`-o x`, `-ox`, or grouped as in `-sSLo x`) or of its long names
    (`--output x`, `--output=x`)."""
    found, i = [], 0
    while i < len(args):
        a = args[i]
        nxt = args[i + 1] if i + 1 < len(args) else None
        if a in longs:
            found += [nxt] if nxt is not None else []
            i += 1
        elif any(a.startswith(n + "=") for n in longs):
            found.append(a.partition("=")[2])
        elif a.startswith("-") and not a.startswith("--") and letter in a[1:]:
            rest = a[1:].partition(letter)[2]
            if rest:
                found.append(rest)
            elif nxt is not None:
                found.append(nxt)
                i += 1
        i += 1
    return found


def short_flags(args):
    """The letters of every single-dash group (`-czf` gives c, z, f)."""
    return "".join(a[1:] for a in args if a.startswith("-") and not a.startswith("--"))


def tar_writes(args):
    flags = short_flags(args) + (args[0] if args and not args[0].startswith("-") else "")
    if "x" in flags or "--extract" in args or "--get" in args:
        return "runs tar to extract", [(option_values(args, "C", ("--directory",)) or ["."])[-1]]
    if "c" in flags or "--create" in args:
        archive = (option_values(args, "f", ("--file",)) or [None])[0]
        if archive is None and args and not args[0].startswith("-") and "f" in args[0] and len(args) > 1:
            archive = args[1]   # old style: "tar czf ARCHIVE …"
        if archive == "-":
            return None   # the archive goes to standard output
        return "runs tar to create an archive", [archive or "-"]
    return None


def curl_writes(args):
    paths = option_values(args, "o", ("--output",))
    if "O" in short_flags(args) or "--remote-name" in args or "--remote-name-all" in args:
        paths.append(".")
    paths = [p for p in paths if p != "-"]
    return ("runs curl to save a file", paths) if paths else None


def wget_writes(args):
    out = option_values(args, "O", ("--output-document",))
    if out and all(o == "-" for o in out):
        return None
    return "runs wget", [o for o in out if o != "-"] or ["."]


def code_and_files(args, code_letters, value_letters, in_place):
    """The plain words of a perl or awk command that are files: the code (after `-e`, or the first plain word when
    no option gave it) is not one, nor the values of the options that take one."""
    files, given, i = [], False, 0
    while i < len(args):
        a = args[i]
        if a.startswith("-") and not a.startswith("--") and len(a) > 1:
            for k, ch in enumerate(a[1:]):
                rest = a[k + 2:]
                if ch in in_place:
                    break   # the rest is a backup suffix
                if ch in code_letters or ch in value_letters:
                    given = given or ch in code_letters
                    i += 0 if rest else 1   # the value is the rest of the group, or the next word
                    break
        elif not a.startswith("-") and not re.fullmatch(r"[A-Za-z_]\w*=.*", a):
            files.append(a)
        i += 1
    return files if given else files[1:]


def perl_writes(args):
    def edits(a):
        group = a[1:]
        stop = min([group.index(c) for c in "eEIMm" if c in group] or [len(group)])
        return a.startswith("-") and not a.startswith("--") and "i" in group[:stop]
    if not any(edits(a) for a in args):
        return None
    return "runs perl -i", code_and_files(args, "eE", "IMmx", "i") or ["-"]


def awk_writes(args):
    in_place = any(a in ("-iinplace", "--include=inplace") or (a in ("-i", "--include") and n == "inplace")
                   for a, n in zip(args, [*args[1:], ""]))
    if not in_place:
        return None
    rest = [a for a in args if a not in ("inplace", "-iinplace", "--include=inplace")]
    rest = [a for a in rest if a not in ("-i", "--include")]
    return "runs awk -i inplace", code_and_files(rest, "f", "vF", "") or ["-"]


def unzip_writes(args):
    if any(re.match(r"^-(?!-)\w*[lptzZ]", a) for a in args):
        return None   # a listing, a test, or output to the terminal
    return "runs unzip", [(option_values(args, "d") or ["."])[-1]]


def seven_writes(args):
    if args[:1] in (["x"], ["e"]):
        return "runs 7z to extract", [next((a[2:] for a in args if a.startswith("-o")), ".") or "."]
    return ("runs 7z to write an archive", plain_words(args)[1:2]) if args[:1] in (["a"], ["u"], ["d"]) else None


def pack_writes(args):
    """gzip, xz, zstd and their undoing forms: each file named is replaced."""
    if any(re.match(r"^-(?!-)\w*[clt]", a) or a in ("--stdout", "--list", "--test") for a in args):
        return None
    return ("replaces packed files", plain_words(args)) if plain_words(args) else None


def cpio_writes(args):
    extracts = any(re.match(r"^-(?!-)\w*[ip]|^--(?:extract|pass)", a) for a in args)
    return ("runs cpio to extract", ["."]) if extracts else None


# Programs whose writing depends on their options: each gives (why, the paths it writes), or None when this use
# writes nothing. An interpreter's own code (python3 -c, node -e) is not read: what it writes can't be told from
# its words.
OPTION_WRITERS = {"tar": tar_writes, "curl": curl_writes, "wget": wget_writes, "perl": perl_writes,
                  "awk": awk_writes, "gawk": awk_writes, "bsdtar": tar_writes, "gtar": tar_writes,
                  "unzip": unzip_writes, "7z": seven_writes, "7za": seven_writes, "cpio": cpio_writes,
                  "zip": lambda args: ("runs zip", plain_words(args)[:1]),
                  **dict.fromkeys(("gzip", "gunzip", "bzip2", "bunzip2", "xz", "unxz", "zstd", "unzstd"), pack_writes)}

def find_files(args):
    """The files find writes its list into."""
    return [args[i + 1] if i + 1 < len(args) else "" for i, a in enumerate(args) if a in FIND_FILES]


def find_writes(args, defaults):
    """Why find writes through a program it runs: every program -exec or -execdir runs must only read."""
    for i, a in enumerate(args):
        if a in FIND_WRITES[1:]:
            ran = os.path.basename(args[i + 1]) if i + 1 < len(args) else ""
            if ran not in defaults.get("readOnlyCommands", []):
                return f"runs find {a} {ran}".rstrip()   # what that program writes can't be told
    return None


GIT_PROGRAMS = {"GIT_EXTERNAL_DIFF", "GIT_PAGER", "PAGER", "GIT_SSH", "GIT_SSH_COMMAND", "GIT_ASKPASS", "GIT_EDITOR"}


def scratch(ctx, path):
    """A free place written out in full: a relative path never counts, whatever folder the hook runs in."""
    return bool(path) and os.path.isabs(path) and ctx.is_free_path(path)


def program_writes(name, args, ctx):
    """Why one program with its arguments is not read-only, or None. A write to a free place (the temporary
    folder, the data folder, the session's scratchpad) is not a write to the project."""
    defaults = ctx.defaults

    def into_free_places(why):
        paths = written_paths(name, args)
        return None if paths and all(scratch(ctx, p) for p in paths) else why

    why = None
    if name == "patch" and {"--dry-run", "-C", "--check"} & set(args):
        pass   # it only says what it would do
    elif name in defaults.get("writeCommands", []) or (name == "sed" and sed_in_place(args)):
        why = into_free_places("runs sed -i" if name == "sed" else f"runs {name}")
    elif name == "find":
        why = find_writes(args, defaults) or (into_free_places("runs find -delete") if "-delete" in args else None)
        if not why and not all(scratch(ctx, p) for p in find_files(args)):
            why = "runs find to write a file"
    elif name in OPTION_WRITERS:
        found = OPTION_WRITERS[name](args)
        why = found and (None if all(p and scratch(ctx, p) for p in found[1]) else found[0])
    elif name in defaults.get("packageManagers", []) and any(a in defaults.get("installCommands", []) for a in args):
        why = f"runs {name} to change what is installed"
    elif name == "git":
        why = git_writes(args, defaults)
    return why


def writes(ctx):
    """Why the command is not read-only, or None (judged by the programs it runs and the files it redirects to). A
    scratch place counts only when written out in full: a path through a variable or a folder change is not
    followed, and a relative path never counts (decision 0024 lists why: each way of reading one had a way around
    it)."""
    redirect = next((t for t in redirect_targets(ctx.command)
                     if t != "/dev/null" and not scratch(ctx, t)), None)
    if redirect:
        return f"redirects output into {redirect}"
    try:
        commands = simple_commands(ctx.command, ctx.cwd or None)
    except Unreadable as reason:
        commands = reason.commands
    linked = links_elsewhere(commands, ctx)
    for words in commands:
        program, args, assignments = command_word(words)
        name, added = os.path.basename(program or ""), feeds(words)
        if only_asks(words, name, args):
            continue
        why = program_writes(name, args, ctx)
        if name == "git" and GIT_PROGRAMS & set(assignments):
            why = why or "gives git a program to run"
        if not why and written(name, args, ctx) is not None:   # a write to free places, as far as the line shows
            if linked and name != "ln":
                why = f"runs {name} beside a link made on the same line, which can lead anywhere"
            elif added is not None and (not added or any(added in p for p in written(name, args, ctx))):
                why = f"runs {name} on names the line doesn't show"
        if why:
            return why
    return "redirects output beside a link made on the same line" if linked and \
        any(t != "/dev/null" for t in redirect_targets(ctx.command)) else None


def only_asks(words, name, args):
    """Whether a program is only asked about (command -v rm, cp --version), or here copies nothing (rsync -n)."""
    return (words[:1] == ["command"] and words[1:2] in (["-v"], ["-V"])) or args in (["--help"], ["--version"]) or \
        (name == "rsync" and any(a == "--dry-run" or re.match(r"^-(?!-)[a-zA-Z]*n", a) for a in args)) or \
        (name == "dd" and not any(a.startswith("of=") for a in args))


def written(name, args, ctx):
    """The files one program changes, as its words name them: None when this use writes nothing, [] when it writes what
    its words don't name."""
    paths = None
    if name == "patch" and {"--dry-run", "-C", "--check"} & set(args):
        pass   # it only says what it would do
    elif name in ctx.defaults.get("writeCommands", []) or (name == "sed" and sed_in_place(args)):
        paths = [p for p in written_paths(name, args) or [] if p]
        paths = None if name == "tee" and not paths else paths   # tee alone only prints
    elif name in OPTION_WRITERS:
        found = OPTION_WRITERS[name](args)
        paths = [p for p in found[1] if p] if found else None
    elif name == "find":
        changes = "-delete" in args or find_writes(args, ctx.defaults)
        paths = ((written_paths(name, args) or ["."]) if changes else []) + find_files(args) or None
    elif name == "git":
        paths = git_reading.work_tree_targets(args) or None
    return paths


# How a target of shell_targets reads: a redirect's text, its quotes still on; a word, quotes already off; or a doubt, a
# sentence that says what the line writes without naming it.
RAW, WORD, DOUBT = "raw", "word", "doubt"


def shell_targets(ctx):
    """[(target, how it reads)] for what a command line writes, as far as its words show: the files it redirects output
    to, and those its programs change (written). Nothing is followed: where a folder change, a link made on the same
    line, xargs, or a program given no name leaves the place in doubt, the target is a doubt, which the gate takes as
    the project's (decision 0036). A path is read from the call's folder. What a program or a script writes by its own
    code is not seen here."""
    found = [(t, RAW) for t in redirect_targets(ctx.command) if t != "/dev/null"]
    try:
        commands = simple_commands(ctx.command, ctx.cwd or None)
    except Unreadable as reason:
        commands = reason.commands
    moved = any(command_word(words)[0] in MOVES for words in commands)
    linked = links_elsewhere(commands, ctx)
    for words in commands:   # the reader's words: quotes already removed
        program, args, _ = command_word(words)
        name, added = os.path.basename(program or ""), feeds(words)
        paths = None if only_asks(words, name, args) else written(name, args, ctx)
        if paths is None:
            continue
        if not paths or (added is not None and (not added or any(added in p for p in paths))):
            found.append((f"what {name} is given, which the line doesn't name", DOUBT))
            continue
        found += [(p, WORD) for p in paths]

    def in_doubt(target, how):
        word = target.strip("\"'") if how == RAW else target
        if how != DOUBT and moved and not os.path.isabs(os.path.expanduser(word)):
            return f"{word}, after a folder change, so its place can't be told"
        if how != DOUBT and linked and scratch(ctx, word):
            return f"{word}, beside a link made on the same line, which can lead anywhere"
        return None
    return [(in_doubt(t, how), DOUBT) if in_doubt(t, how) else (t, how) for t, how in found]


def sed_in_place(args):
    """Whether sed edits in place: -i alone, with a suffix, or in a group of short options (-Ei, -ni), or
    --in-place with or without a suffix."""
    return any(re.match(r"^-[A-Za-z]*i", a) or a == "--in-place" or a.startswith("--in-place=") for a in args)
