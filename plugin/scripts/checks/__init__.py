"""Dovestar checks: the registry every guard check registers in, by function name.

A check is a function of one argument, the guard context (guard_context.Ctx), registered with
@check(...). It returns None, {"finding": text, "fix": text or None}, or {"note": text} (see
guard_context). Each stage's checks live in checks/<stage with - written as _>.py; guards.json (generated
from the practice cards' Enforced-by lines) says which card each check enforces, at which stage and in
which mode, and the engine runs a stage's checks in that file's order.

  fail_closed  an error inside the check (or a missing field it needs) denies the call, instead of letting
               it through with a warning
  override     the user can pass one blocked call with a yes (the engine's 🔴 question); False means the
               check denies and its mode can't be lowered (only a finding marked "ask" is a question)
"""
import importlib
import importlib.util
import json
import os
import re

REGISTRY = {}


class DuplicateCheck(ValueError):
    def __init__(self, name):
        super().__init__(f"check {name} is registered twice")


class Entry:
    def __init__(self, fn, fail_closed, override):
        self.fn, self.fail_closed, self.override = fn, fail_closed, override
        self.module = fn.__module__.rsplit(".", 1)[-1]


def check(fail_closed=False, override=True):
    def register(fn):
        if fn.__name__ in REGISTRY:
            raise DuplicateCheck(fn.__name__)
        REGISTRY[fn.__name__] = Entry(fn, fail_closed, override)
        return fn
    return register


def stage_module(stage):
    return stage.replace("-", "_")


def load(stage):
    importlib.import_module(f"checks.{stage_module(stage)}")


def module_exists(stage):
    """Whether a stage module of that name exists (a stage that stages.json does not list may still have one)."""
    if not re.fullmatch(r"[a-z]+(?:-[a-z]+)*", stage):
        return False
    try:
        return importlib.util.find_spec(f"checks.{stage_module(stage)}") is not None
    except (ImportError, ValueError):
        return False


def load_all(stages):
    for stage in stages:
        load(stage)


def stages():
    """The stage names, in order, from stages.json."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(here, "stages.json"), encoding="utf-8") as f:
        return [s["name"] for s in json.load(f)["stages"]]


def everything():
    """Every registered check (all stage modules loaded)."""
    load_all(stages())
    return REGISTRY
