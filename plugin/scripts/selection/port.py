"""The selection port's two shapes: the project a provider reads, and what it found (selection/__init__.py)."""
from dataclasses import dataclass, field


@dataclass
class Project:
    root: str
    files: list
    packages: list   # package folders, deepest first ("" is the root)


@dataclass
class Found:
    """rules: {"paths", "commands"}, and "inputs" where the provider knows exactly what a command's result for one file
    depends on beside that file: {command: [glob, ...]} (decision 0038). A result then stands until the file or one of
    those changes; a command with no inputs named is taken to depend on the whole working tree."""
    rules: list = field(default_factory=list)
    full: list = field(default_factory=list)
