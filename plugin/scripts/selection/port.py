"""The selection port's two shapes: the project a provider reads, and what it found (selection/__init__.py)."""
from dataclasses import dataclass, field


@dataclass
class Project:
    root: str
    files: list
    packages: list   # package folders, deepest first ("" is the root)


@dataclass
class Found:
    rules: list = field(default_factory=list)
    full: list = field(default_factory=list)
