"""A shell command line read into its pipelines, for the check that finds a command hiding another's output
(checks/shell.py, pipes_hide_output)."""
import re

from shell_commands import PUNCTUATION, RESTORE, SHELLS, Scanner, Unreadable, command_word, words_of

PIPED = 2   # a pipeline has at least a command and one that reads its output

INNER_SHELL_DEPTH = 2   # `bash -c '…'` inside `bash -c '…'`

SEPARATORS = re.compile(r"\|\||&&|\|&|\||&|;;|;|\(|\)|\n")

class Walk:
    """A command line read into pipelines. A pipeline is a list of stages, a stage the simple commands of one
    side of a `|`: one command, or a group `( … )` or `{ … ; }` holding several."""

    def __init__(self):
        self.pipelines = []
        self.frames = [self.frame()]

    @staticmethod
    def frame():
        return {"stages": [], "stage": [], "cmd": [], "done": []}

    def end_command(self):
        top = self.frames[-1]
        if top["cmd"]:
            top["stage"].append(top["cmd"])
            top["cmd"] = []

    def end_stage(self):
        self.end_command()
        top = self.frames[-1]
        top["stages"].append(top["stage"])
        top["stage"] = []

    def end_pipeline(self):
        self.end_stage()
        top = self.frames[-1]
        if len(top["stages"]) >= PIPED:
            self.pipelines.append(top["stages"])
        top["done"] += [c for st in top["stages"] for c in st]
        top["stages"] = []

    def open_group(self):
        self.end_command()
        self.frames.append(self.frame())

    def close_group(self):
        if len(self.frames) == 1:
            return
        self.end_pipeline()
        inner = self.frames.pop()
        self.frames[-1]["stage"].extend(inner["done"])   # the group is one stage holding all its commands

    def separator(self, text):
        for part in SEPARATORS.findall(text):
            if part == "(":
                self.open_group()
            elif part == ")":
                self.close_group()
            elif part in ("|", "|&"):
                self.end_stage()
            else:
                self.end_pipeline()

    def feed(self, tokens):
        skip = False
        for token in tokens:
            punctuation = bool(token) and all(c in PUNCTUATION for c in token)
            if skip:   # the target of a redirection
                skip = False
                continue
            word = token.translate(RESTORE)
            if not punctuation:
                top = self.frames[-1]
                if word == "{" and not top["cmd"]:
                    self.open_group()
                elif word == "}" and not top["cmd"]:
                    self.close_group()
                else:
                    top["cmd"].append(word)
                continue
            at = min((token.index(c) for c in "<>" if c in token), default=len(token))
            self.separator(token[:at])
            if at < len(token):
                top = self.frames[-1]
                if top["cmd"] and top["cmd"][-1].isdigit():   # the descriptor number of `2>&1`
                    top["cmd"].pop()
                skip = True
        while len(self.frames) > 1:
            self.close_group()
        self.end_pipeline()
        return self


def read_walk(command):
    """The command line read into pipelines (a Walk), or None when it can't be read."""
    try:
        outer, _ = Scanner(command.replace("\0", "")).run()
    except Unreadable:
        return None
    try:
        tokens = words_of(outer)
    except ValueError:   # unbalanced quotes: a plain split at every separator
        tokens = re.findall(r"[^ \t\r]+", re.sub(r"([;&|()\n])", r" \1 ", outer))
    return Walk().feed(tokens)


def shell_text(words, depth):
    """The text a `bash -c '…'` command runs (INNER_SHELL_DEPTH levels deep), else None."""
    program, args, _ = command_word(words)
    if depth < INNER_SHELL_DEPTH and program in SHELLS and "-c" in args and args.index("-c") + 1 < len(args):
        return args[args.index("-c") + 1]
    return None


def pipelines(command, depth=0):
    """Each pipe of a command line as a chain: one command that feeds it (a `bash -c '…'` feeds through the commands
    inside it), then every command of the later stages. A group `( … )` or `{ … ; }` before the pipe feeds with each
    of its commands; `bash -c '…'` is read inside. A line that can't be read has none."""
    walk = read_walk(command)
    if walk is None:
        return []
    found = []
    for stages in walk.pipelines:
        later = [c for stage in stages[1:] for c in stage]
        for first in stages[0]:
            text = shell_text(first, depth)
            inner = read_walk(text).frames[0]["done"] if text and read_walk(text) else []
            found += [[feeder, *later] for feeder in [first, *inner]]
    for words in walk.frames[0]["done"]:
        text = shell_text(words, depth)
        if text:
            found += pipelines(text, depth + 1)
    return found


def run_text(words):
    program, args, _ = command_word(words)
    return " ".join([program, *args]) if program else ""
