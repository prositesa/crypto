"""P5 H2 in-test mutations: one product function or method recompiled from its REAL source text.

Owner document: .cache/p5-design/PLAN.md task H2 ("at least 8 new mutations"). Written by a
non-author of the code under test, after the H3 pattern (tests/hardening/h3 on
claude/p5-h3-containment): nothing on disk changes.

``mutant`` reads the defining module's file as UTF-8 text, cuts out exactly the named function
or method (found by its qualified name in the parsed tree), applies ONE textual replacement to
that copy, and executes the copy in a namespace copied from the real module, so every name it
uses is the real product object. The test then installs it with ``monkeypatch`` for one test
only. A missing or ambiguous anchor raises ``MutantNotAppliedError`` (never an AssertionError),
so a mutant that did not apply cannot pass for a guard that bites. ``assert_bites`` runs an H2
check against the mutant and requires it to FAIL.
"""

import ast
import inspect
import sys
import textwrap
from collections.abc import Callable
from pathlib import Path
from types import FunctionType, ModuleType
from typing import Final

import pytest

_READ_BYTES: Final = Path.read_bytes
_DEFINITIONS: Final = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


class MutantNotAppliedError(LookupError):
    """A mutation anchor is missing or ambiguous: never an AssertionError, so a broken mutant
    cannot pass for a guard failure."""


def _definition(tree: ast.Module, qualname: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    body: list[ast.stmt] = tree.body
    found: ast.stmt | None = None
    for part in qualname.split("."):
        matches = [node for node in body if isinstance(node, _DEFINITIONS) and node.name == part]
        if len(matches) != 1:
            raise MutantNotAppliedError(qualname)
        found = matches[0]
        body = found.body
    if not isinstance(found, ast.FunctionDef | ast.AsyncFunctionDef):
        raise MutantNotAppliedError(qualname)
    return found


def mutant(owner: type | ModuleType, name: str, old: str, new: str) -> object:
    """``owner.name`` recompiled from its real source with ``old`` replaced once by ``new``."""
    raw = inspect.getattr_static(owner, name)
    function = raw.__func__ if isinstance(raw, staticmethod | classmethod) else raw
    if not isinstance(function, FunctionType):
        raise MutantNotAppliedError(name)
    module = sys.modules[function.__module__]
    if module.__file__ is None:
        raise MutantNotAppliedError(function.__module__)
    source = _READ_BYTES(Path(module.__file__)).decode("utf-8")
    node = _definition(ast.parse(source), function.__qualname__)
    lines = source.splitlines(keepends=True)
    text = textwrap.dedent("".join(lines[node.lineno - 1 : node.end_lineno]))
    if text.count(old) != 1:
        raise MutantNotAppliedError(old)
    changed = text.replace(old, new)
    namespace = dict(vars(module))
    code = compile(changed, f"<H2 mutant of {function.__qualname__}>", "exec")
    exec(code, namespace)  # noqa: S102 - the mutant copy of real product text, test-only
    made = namespace[function.__name__]
    if isinstance(raw, staticmethod):
        return staticmethod(made)
    if isinstance(raw, classmethod):
        return classmethod(made)
    return made


def install(
    monkeypatch: pytest.MonkeyPatch, owner: type | ModuleType, name: str, old: str, new: str
) -> None:
    """Install the mutant of ``owner.name`` for this test only."""
    monkeypatch.setattr(owner, name, mutant(owner, name, old, new))


def assert_bites(check: Callable[[], object]) -> None:
    """Run an H2 check on the mutant: it must fail with an AssertionError."""
    try:
        check()
    except AssertionError:
        return
    pytest.fail("the H2 check passed on the mutant: this guard does not bite")
