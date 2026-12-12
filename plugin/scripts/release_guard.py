"""Dovestar release guard: the logic behind scripts/release-guard.sh (PreToolUse, Bash).

Reads the hook's JSON on stdin and exits 2 (reason on stderr) to block:
  - anyone: git push (unless DOVESTAR_ALLOW_PUSH=1); skipping a project's own hooks
    (--no-verify, commit -n, core.hooksPath, HUSKY=0);
  - agents (a subagent: agent_id present): history-changing git commands and release commands.
The main session may commit, for example to rehearse a commit message in a throwaway copy.

Commands are parsed, so words inside messages, quotes, file names and here-documents that are
only data never trigger a block. The guard follows every line, `;`, `&&`, `|`, sub-shells,
$(...) and `...`, here-documents and here-strings fed to a shell, `bash -c`, `eval`, piping text
into a shell, shell keywords (if, then, {, !) and common wrappers (env, sudo, timeout, nice, xargs).
Comments, redirections and substitutions placed before a command are skipped over. If the guard
itself fails, it blocks. It is best effort: a command built at run time (`git $(echo push)`,
`$cmd push`, escapes inside $'...'), a script file, an alias, or a command run by another program
(find -exec, script -c, python -c) can't be known before it runs. Delivery rules in the project's
profile still apply.
"""
import json
import os
import re
import shlex
import sys

ALLOW_PUSH = os.environ.get("DOVESTAR_ALLOW_PUSH") == "1"
SEPARATORS = {";", "&&", "||", "|", "&", "|&", "(", ")"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
KEYWORDS = {"if", "then", "elif", "else", "while", "until", "do", "{", "!", "}", "fi", "done", "function"}
SUB = "__dovestar_substitution__"
MAX_COMMAND = 1_000_000  # characters; a longer command is blocked unread
# Wrappers that run the rest of their words as a command: options that take a value, then how many
# plain words to skip before the command (timeout's duration).
WRAPPERS = {
    "env": ({"-u", "--unset", "-C", "--chdir", "-S", "--split-string"}, 0),
    "command": (set(), 0),
    "builtin": (set(), 0),
    "exec": ({"-a"}, 0),
    "nohup": (set(), 0),
    "time": ({"-f", "-o"}, 0),
    "sudo": ({"-u", "-g", "-h", "-p", "-C", "-D", "-r", "-t", "-U", "-T"}, 0),
    "doas": ({"-u", "-C"}, 0),
    "nice": ({"-n", "--adjustment"}, 0),
    "ionice": ({"-c", "-n", "-p"}, 0),
    "timeout": ({"-s", "--signal", "-k", "--kill-after"}, 1),
    "stdbuf": ({"-i", "-o", "-e"}, 0),
    "setsid": (set(), 0),
    "watch": ({"-n", "--interval", "-d"}, 0),
    "xargs": ({"-I", "-i", "-n", "-P", "-L", "-l", "-d", "-E", "-e", "-s", "-a", "--max-args", "--max-procs",
               "--delimiter", "--arg-file", "--replace"}, 0),
}
GIT_GLOBAL_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--super-prefix", "--config-env"}
AGENT_GIT = {"commit", "tag", "merge", "rebase", "cherry-pick", "am", "revert", "commit-tree", "update-ref", "pull", "stash"}
# Value-taking short options of git commit (the value is the rest of the cluster or the next word).
COMMIT_VALUE_SHORT = set("mFCct")
# Short options of git commit whose value can only be attached (-Skey, -uno): the rest of the cluster.
COMMIT_ATTACHED_SHORT = set("Su")
COMMIT_VALUE_LONG = {"--message", "--file", "--reuse-message", "--reedit-message", "--template", "--author",
                     "--date", "--fixup", "--squash", "--cleanup", "--trailer", "--pathspec-from-file"}
SHELL_WORD = r"(?:\S*/)?(?:bash|sh|zsh|dash|ksh)(?:\s+-[A-Za-z-]+)*"
HEREDOC = re.compile(r"<<(-?)[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
REDIRECT = re.compile(r"^[<>&|]*[<>][<>&|-]*$")
SHELL_BEFORE = re.compile(r"(?:^|[;&|(]|\s)" + SHELL_WORD + r"\s*$")
SHELL_PIPED = re.compile(r"\|\s*" + SHELL_WORD + r"\s*(?:$|[;&|)])")


def block(reason):
    sys.stderr.write("Dovestar: " + reason + "\n")
    sys.exit(2)


def substitutions(text):
    """The $(...) and `...` inside text, outside single quotes (where the shell runs none)."""
    text = re.sub(r"'[^']*'", "''", text)
    return re.findall(r"\$\(([^()]*)\)", text) + re.findall(r"`([^`]*)`", text)


def split_heredocs(command):
    """Cut here-document bodies out of a command: they are a program's input, not commands.
    Returns the command without them, and the commands they still hold: all of a body fed to a
    shell (directly or through a pipe), and the substitutions of a body whose delimiter isn't
    quoted (the shell expands those)."""
    kept, inner, pending = [], [], []
    for line in command.split("\n"):
        if pending:
            delimiter, dash, quoted, shell, body = pending[0]
            if (line.lstrip("\t") if dash else line) == delimiter:
                pending.pop(0)
                text = "\n".join(body)
                if shell:
                    inner.append(text)
                elif not quoted:
                    inner += substitutions(text)
            else:
                body.append(line)
            continue
        kept.append(line)
        for match in HEREDOC.finditer(line):
            shell = bool(SHELL_BEFORE.search(line[:match.start()]) or SHELL_PIPED.search(line[match.end():]))
            pending.append((match.group(3), bool(match.group(1)), bool(match.group(2)), shell, []))
    for *_, body in pending:  # an unterminated body: judge it as commands
        inner.append("\n".join(body))
    return "\n".join(kept), inner


def strip_comments(text):
    """Drop shell comments: a # starting a word, outside quotes, to the end of its line."""
    out, quote, i = [], None, 0
    while i < len(text):
        c = text[i]
        if quote:
            if c == "\\" and quote == '"' and i + 1 < len(text):
                out.append(text[i:i + 2])
                i += 2
                continue
            if c == quote:
                quote = None
        elif c == "\\" and i + 1 < len(text):
            out.append(text[i:i + 2])
            i += 2
            continue
        elif c in "'\"":
            quote = c
        elif c == "#" and (i == 0 or text[i - 1] in " \t\n;&|()"):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
            continue
        out.append(c)
        i += 1
    return "".join(out)


def placeholders(text):
    """Replace each $(...) and `...` outside single quotes with one word: their commands are
    judged on their own (substitutions), and what they print can't be known."""
    parts = re.split(r"('[^']*')", text)
    for k in range(0, len(parts), 2):
        parts[k] = re.sub(r"`[^`]*`", SUB, re.sub(r"\$\([^()]*\)", SUB, parts[k]))
    return "".join(parts)


def drop_redirections(words):
    """Remove redirections (2>/dev/null, >f, <<EOF) and their targets; keep a here-string as one
    word "<<<text" so a shell fed one can be judged."""
    out, i = [], 0
    while i < len(words):
        word = words[i]
        if REDIRECT.match(word):
            target = words[i + 1] if i + 1 < len(words) else ""
            if word == "<<<":
                out.append("<<<" + target)
            if out and out[-1].isdigit():
                out.pop()  # the file descriptor: 2>
            i += 2
            continue
        out.append(word)
        i += 1
    return out


def segments(command):
    """Split a shell command into simple commands (lists of words), following everything the
    module docstring lists."""
    command = re.sub(r"\\\n", "", command)  # line continuations
    command = command.replace("$'", "'")   # $'...' quoting, read as plain quotes
    command, inner = split_heredocs(command)
    command = strip_comments(command)
    found = []
    for text in inner + substitutions(command):
        found += segments(text)
    command = placeholders(command)
    try:
        lexer = shlex.shlex(command.replace("\n", ";"), posix=True, punctuation_chars=";&|()<>")
        lexer.whitespace_split = True
        lexer.commenters = ""
        words = list(lexer)
    except ValueError:
        # Unbalanced quotes: fall back to plain words, line by line and at every separator.
        return found + [part.split() for part in re.split(r"[;&|()\n]", command) if part.split()]
    current, previous = [], []
    for word in drop_redirections(words) + [";"]:
        if word in SEPARATORS or set(word) <= set(";&|()"):
            if current:
                found.append(current)
                # Text piped into a shell (echo 'git push' | bash): judge the text as commands.
                if previous and previous[-1] in ("|", "|&") and os.path.basename(current[0]) in SHELLS \
                        and not any(w.startswith("-") and "c" in w for w in current[1:]):
                    feeder = previous[:-1]
                    if feeder and os.path.basename(feeder[0]) in ("echo", "printf"):
                        text = " ".join(w for w in feeder[1:] if not w.startswith("-"))
                        found += segments(text.replace("\\n", "\n"))
                previous = current + [word]
            else:
                previous = previous[:-1] + [word] if previous else []
            current = []
        else:
            current.append(word)
    return found


def unwrap(words, env):
    """Drop variable assignments, shell keywords and wrappers in front of the real command."""
    changed = True
    while words and changed:
        changed = False
        while words and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]):
            name, _, value = words[0].partition("=")
            env[name] = value
            words = words[1:]
            changed = True
        while words and words[0] == SUB:  # a substitution's output may be empty: judge what follows
            words = words[1:]
            changed = True
        while words and words[0] in KEYWORDS:
            words = words[2:] if words[0] == "function" else words[1:]
            changed = True
        if words and os.path.basename(words[0]) in WRAPPERS:
            with_value, plain = WRAPPERS[os.path.basename(words[0])]
            words = words[1:]
            while words and words[0].startswith("-") and words[0] != "-":
                option = words[0]
                words = words[1:]
                if option == "--":
                    break
                if option in ("-S", "--split-string") and words:
                    words = words[0].split() + words[1:]  # env -S 'cmd args'
                    break
                if option in with_value and words:
                    words = words[1:]
            words = words[plain:]
            changed = True
    return words


def check(words, agent, exported=None):
    exported = {} if exported is None else exported
    env = dict(exported)
    words = unwrap(words, env)
    if not words:
        return
    program = os.path.basename(words[0])
    args = words[1:]

    if program in ("export", "declare", "typeset"):
        for word in args:
            if "=" in word and not word.startswith("-"):
                name, _, value = word.partition("=")
                exported[name] = value
        return

    if program == "eval":
        for inner in segments(" ".join(args)):
            check(inner, agent, exported)
        return

    if program in SHELLS:
        i = 0
        while i < len(args):
            word = args[i]
            if word.startswith("<<<"):  # a here-string fed to the shell
                text = word[3:] or (args[i + 1] if i + 1 < len(args) else "")
                for inner in segments(text):
                    check(inner, agent, exported)
                return
            if word == "--":
                i += 1
                continue
            if word in ("-O", "+O", "-o", "+o"):
                i += 2
                continue
            if word.startswith("-") and not word.startswith("--") and "c" in word[1:]:
                rest = [w for w in args[i + 1:] if w != "--"]
                if rest:
                    for inner in segments(rest[0]):
                        check(inner, agent, exported)
                return
            if not word.startswith(("-", "+")):
                return  # a script file: can't be known in advance
            i += 1
        return

    if program == "git":
        i = 0
        while i < len(args) and args[i].startswith("-"):
            option = args[i]
            if option in GIT_GLOBAL_WITH_VALUE:
                value = args[i + 1] if i + 1 < len(args) else ""
                if option in ("-c", "--config-env") and value.lower().startswith("core.hookspath"):
                    block("overriding the project's hooks (core.hooksPath) is blocked.")
                i += 2
                continue
            attached = option[2:] if option.startswith("-c") and not option.startswith("--") else \
                option.partition("=")[2] if option.startswith("--config-env=") else ""
            if attached.lower().startswith("core.hookspath"):
                block("overriding the project's hooks (core.hooksPath) is blocked.")
            if option.startswith("--git-dir=") or option.startswith("--work-tree="):
                i += 1
                continue
            i += 1
        sub = args[i] if i < len(args) else ""
        rest = args[i + 1:]
        if env.get("HUSKY") == "0" or any(w.startswith("--no-v") and "--no-verify".startswith(w) for w in rest):
            block("skipping the project's own hooks is blocked (--no-verify, HUSKY=0).")
        if sub == "config" and any(w.lower() == "core.hookspath" for w in rest):
            block("changing core.hooksPath is blocked: the project's own hooks stay on.")
        if sub == "push" and not ALLOW_PUSH:
            block("git push is blocked: the user pushes. Deliver the work as the project profile says.")
        if sub == "commit":
            j = 0
            while j < len(rest):
                word = rest[j]
                if word == "--":
                    break
                if word in COMMIT_VALUE_LONG:
                    j += 2
                    continue
                if word.startswith("-") and not word.startswith("--") and len(word) > 1:
                    for k, ch in enumerate(word[1:]):
                        if ch == "n":
                            block("skipping the project's own hooks is blocked (commit -n).")
                        if ch in COMMIT_ATTACHED_SHORT:
                            break
                        if ch in COMMIT_VALUE_SHORT:
                            if k == len(word) - 2:
                                j += 1  # the value is the next word
                            break
                j += 1
        if agent and (sub in AGENT_GIT or (sub == "reset" and "--hard" in rest) or (sub == "push")):
            block("agents never commit, tag, merge, rewrite history or push; report back to the Sentinel instead.")
        return

    if agent:
        joined = " ".join([program] + args[:2])
        releases = (r"^(npm|pnpm|yarn|bun) (publish|run release|release)", r"^gh (release|pr merge)", r"^cargo publish",
                    r"^twine upload", r"^poetry publish", r"^gem push", r"^docker push", r"^fastlane", r"^wrangler deploy",
                    r"^firebase deploy", r"^vercel( |$)", r"^netlify deploy")
        if any(re.match(r, joined) for r in releases):
            block("agents never publish, deploy or release; report back to the Sentinel instead.")


def main():
    raw = sys.stdin.read()
    try:
        data = json.loads(raw)
    except ValueError:
        block("the hook could not read its input, so the command was blocked to be safe.")
    if not isinstance(data, dict) or data.get("tool_name") not in (None, "Bash"):
        if isinstance(data, dict):
            return
        block("the hook could not read its input, so the command was blocked to be safe.")
    tool_input = data.get("tool_input") or {}
    command = tool_input.get("command", "") if isinstance(tool_input, dict) else None
    if not isinstance(command, str):
        block("the hook could not read the command, so it was blocked to be safe.")
    if len(command) > MAX_COMMAND:
        block("the command is too long to judge, so it was blocked to be safe.")
    agent = bool(data.get("agent_id"))
    exported = {}
    for words in segments(command):
        check(words, agent, exported)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:  # any failure blocks: a crash must never let a command through
        block("the hook could not judge this command, so it was blocked to be safe.")
