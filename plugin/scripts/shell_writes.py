"""What a shell command line writes: the files it redirects output to, and those its programs change, as far as its
words show them. Read by the ready gate and the read-only roles' guard (checks/shell.py); shell_commands.py reads the
line itself."""
import os
import re

import release_guard as judge_module
from data_guard import REDIRECT
from shell_commands import NESTING_LIMIT, RESTORE, Scanner, Unreadable, command_word, simple_commands

QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"")

def unquoted(command):
    return QUOTED.sub("''", command)


def redirect_targets(command):
    """The files a line redirects output to, as the shell reader reads it (shell_commands.Scanner): quotes, comments,
    arithmetic and here-document bodies are not redirections; a command substitution's own redirections are, read
    the same way. A line the reader can't read is judged on its whole text, quotes aside."""
    found, texts, seen = [], [command], 0
    while texts and seen < NESTING_LIMIT * 4:
        text, seen = texts.pop(), seen + 1
        try:
            outer, inner = Scanner(text).run()
        except (ValueError, Unreadable):
            return [t for t in REDIRECT.findall(unquoted(command))]
        found += [t.translate(RESTORE) for t in REDIRECT.findall(outer)]
        texts += inner
    return found


FIND_WRITES = ("-delete", "-exec", "-execdir")

def git_writes(args, defaults):
    try:
        sub = args[judge_module.git_options(args, {})] if args else ""
    except (judge_module.Blocked, IndexError):
        return "runs git with options that change its set-up"
    return f"runs git {sub}" if sub in defaults.get("gitWriteVerbs", []) else None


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
    if name == "dd":
        return [w[3:] for w in words if w.startswith("of=")]
    if name == "sed":
        return words if any(a in ("-e", "-f", "--expression", "--file") for a in args) else words[1:]
    if name == "find":
        start = []
        for a in args:
            if a.startswith(("-", "(", "!")):
                break
            start.append(a)
        return start
    return words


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


# Programs whose writing depends on their options: each gives (why, the paths it writes), or None when this use
# writes nothing. An interpreter's own code (python3 -c, node -e) is not read: what it writes can't be told from
# its words.
OPTION_WRITERS = {"tar": tar_writes, "curl": curl_writes, "wget": wget_writes, "perl": perl_writes,
                  "awk": awk_writes, "gawk": awk_writes}

def find_writes(args, defaults):
    """Why find writes through a program it runs: every program -exec or -execdir runs must only read."""
    for i, a in enumerate(args):
        if a in ("-exec", "-execdir"):
            ran = os.path.basename(args[i + 1]) if i + 1 < len(args) else ""
            if ran not in defaults.get("readOnlyCommands", []):
                return f"runs find {a} {ran}".rstrip()   # what that program writes can't be told
    return None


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

    if name in defaults.get("writeCommands", []):
        return into_free_places(f"runs {name}")
    if name == "sed" and sed_in_place(args):
        return into_free_places("runs sed -i")
    if name == "find" and any(a in FIND_WRITES for a in args):
        return find_writes(args, defaults) or (into_free_places("runs find -delete") if "-delete" in args else None)
    if name in OPTION_WRITERS:
        found = OPTION_WRITERS[name](args)
        return found and (None if all(p and scratch(ctx, p) for p in found[1]) else found[0])
    if name in defaults.get("packageManagers", []) and any(a in defaults.get("installCommands", []) for a in args):
        return f"runs {name} to change what is installed"
    return git_writes(args, defaults) if name == "git" else None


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
    for words in commands:
        program, args, _ = command_word(words)
        why = program_writes(os.path.basename(program or ""), args, ctx)
        if why:
            return why
    return None


def shell_targets(ctx):
    """The files a command line writes, as far as its words show them: the files it redirects output to, and the
    files a write program (defaults' writeCommands, sed -i, and the programs that write through an option) names.
    A path is read from the call's folder: a folder change or a variable inside the line is not followed."""
    found = [(t, True) for t in redirect_targets(ctx.command) if t != "/dev/null"]   # raw text: quotes still on
    try:
        commands = simple_commands(ctx.command, ctx.cwd or None)
    except Unreadable as reason:
        commands = reason.commands
    for words in commands:   # the reader's words: quotes already removed
        program, args, _ = command_word(words)
        name = os.path.basename(program or "")
        if name in ctx.defaults.get("writeCommands", []) or (name == "sed" and sed_in_place(args)):
            found += [(p, False) for p in written_paths(name, args) or [] if p]
        elif name in OPTION_WRITERS:
            written = OPTION_WRITERS[name](args)
            found += [(p, False) for p in (written[1] if written else []) if p]
    return found


def sed_in_place(args):
    """Whether sed edits in place: -i alone, with a suffix, or in a group of short options (-Ei, -ni), or
    --in-place with or without a suffix."""
    return any(re.match(r"^-[A-Za-z]*i", a) or a == "--in-place" or a.startswith("--in-place=") for a in args)
