"""Test selection for a candidate (judge step J2): the test files a change reaches through the
import graph, plus the ALWAYS set, or the FULL suite (L0).

Owner document: the self-improvement and safe-box plan (.cache/si-design/PLAN.md), task SI11
    ("from si_selection and si_shards: select_tests(graph, changed, always, triggers) ->
    Selection"; properties: "the selection is monotone"; mutation: "the ALWAYS set dropped") and
    section 4.11 J2 (the AST graph of the CANDIDATE tree; "the test files whose closure meets a
    changed module, plus changed test files, plus the ALWAYS set"; the FULL suite runs instead
    when the change touches pyproject, a lock, deps/, any conftest, scripts/linux_gate.py,
    tests/architecture/rules, or trader_domain clock or canonical_json; deletes a module; or
    would select more than 60%).
Filled in: the self-improvement pipeline, task SI11 (after SI0; worktree-eligible). The graph
    itself is built by task SI13 (scripts/si_graph.py), which never imports what it analyses.

What is fixed here:

* Every node is a POSIX path relative to the repository root (``src/trader/risk/engine.py``,
  ``tests/unit/si/test_si_model.py``, a data file). ``ImportGraph.edges`` maps a file to the
  files it imports or names (static imports, package ``__init__`` chains, ``-m`` targets,
  import_module literals, data-path literals: SI13 resolves them). ``ImportGraph.tests`` maps
  every test file of the candidate tree to its number of test functions: the 60% limit is a
  share of test functions (the plan's 4.8% and 31% figures are counted that way).
* A test file is selected when it is in the ALWAYS set, when it changed (and was not deleted),
  or when its import closure reaches a changed path. An ALWAYS entry that ends in ``/`` is a
  directory prefix, any other entry is one exact file. ``DEFAULT_ALWAYS`` holds the plan's five
  directories; the caller adds the dynamic-import test files that SI13 flags.
* The FULL suite (every test file) replaces the selection when a changed path matches a
  trigger, when a ``.py`` file is deleted, or when the selection holds more than 60% of the
  test functions. ``DEFAULT_TRIGGERS`` holds the plan's list; "a lock" is any ``.lock`` file.
* The selection is monotone: more changed paths, more ALWAYS entries or more triggers never
  select fewer test files (the FULL suite holds every test file).

Selection is only an optimisation (J3 always runs before a deploy), so it is not safe-box code.
Fail closed: a malformed path raises ``ValueError`` (a value of the wrong type ``TypeError``).
No I/O, no clock, no randomness, no float.
"""

from collections import deque
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from enum import StrEnum
from types import MappingProxyType
from typing import Final

FULL_SHARE_LIMIT: Final = Decimal("0.60")
"""4.11 J2: the FULL suite runs instead when the selection would hold more than 60%."""
_CONTEXT: Final = Context(prec=34)


class ChangeKind(StrEnum):
    """How a path changed between the base and the candidate tree (a rename is a deletion of
    the old path and an addition of the new one)."""

    ADDED = "ADDED"
    MODIFIED = "MODIFIED"
    DELETED = "DELETED"


class TriggerMatch(StrEnum):
    """How a trigger pattern matches a changed path."""

    EXACT = "EXACT"
    """The whole path."""
    PREFIX = "PREFIX"
    """A directory: the pattern ends in ``/``."""
    BASENAME = "BASENAME"
    """The last path component (``conftest.py`` anywhere)."""
    SUFFIX = "SUFFIX"
    """The end of the path (``.lock``)."""


class FullReason(StrEnum):
    """Why the FULL suite replaced the selection (4.11 J2)."""

    TRIGGER = "TRIGGER"
    DELETED_MODULE = "DELETED_MODULE"
    SHARE_ABOVE_LIMIT = "SHARE_ABOVE_LIMIT"


def _path(value: object, name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{name} is a string path")
    parts = value.split("/")
    if (
        not value
        or value.startswith("/")
        or "\\" in value
        or ":" in parts[0]
        or any(part in {"", ".", ".."} for part in parts[:-1])
        or parts[-1] in {".", ".."}
    ):
        raise ValueError(f"{name} is a relative POSIX path: {value!r}")
    return value


def _file(value: object, name: str) -> str:
    path = _path(value, name)
    if path.endswith("/"):
        raise ValueError(f"{name} names a file, not a directory: {path!r}")
    return path


@dataclass(frozen=True, slots=True)
class Trigger:
    """One FULL-suite trigger: a pattern and how it matches."""

    match: TriggerMatch
    pattern: str

    def __post_init__(self) -> None:
        if not isinstance(self.match, TriggerMatch):
            raise TypeError("trigger.match is a TriggerMatch")
        if not isinstance(self.pattern, str):
            raise TypeError("trigger.pattern is a string")
        if not self.pattern:
            raise ValueError("trigger.pattern is a non-empty string")
        if self.match is TriggerMatch.PREFIX:
            if not self.pattern.endswith("/"):
                raise ValueError("a PREFIX trigger ends in /")
            _path(self.pattern, "trigger.pattern")
        elif self.match is TriggerMatch.EXACT:
            _file(self.pattern, "trigger.pattern")
        elif "/" in self.pattern:
            raise ValueError(f"a {self.match} trigger holds no /")

    def matches(self, path: str) -> bool:
        """True when the changed ``path`` matches this trigger."""
        if self.match is TriggerMatch.EXACT:
            return path == self.pattern
        if self.match is TriggerMatch.PREFIX:
            return path.startswith(self.pattern)
        if self.match is TriggerMatch.BASENAME:
            return path.rsplit("/", 1)[-1] == self.pattern
        return path.endswith(self.pattern)


DEFAULT_ALWAYS: Final = (
    "tests/architecture/",
    "tests/security/",
    "tests/safebox/",
    "tests/invariants/",
    "tests/unit/scaffold/",
)
"""4.11 J2: the ALWAYS directories (the caller adds the 6 dynamic-import files SI13 flags)."""
DEFAULT_TRIGGERS: Final = (
    Trigger(TriggerMatch.EXACT, "pyproject.toml"),
    Trigger(TriggerMatch.SUFFIX, ".lock"),
    Trigger(TriggerMatch.PREFIX, "deps/"),
    Trigger(TriggerMatch.BASENAME, "conftest.py"),
    Trigger(TriggerMatch.EXACT, "scripts/linux_gate.py"),
    Trigger(TriggerMatch.PREFIX, "tests/architecture/rules/"),
    Trigger(TriggerMatch.EXACT, "src/trader_domain/clock.py"),
    Trigger(TriggerMatch.EXACT, "src/trader_domain/canonical_json.py"),
)
"""4.11 J2: pyproject, a lock, deps/, any conftest, scripts/linux_gate.py, tests/architecture/
rules, trader_domain clock and canonical_json."""


@dataclass(frozen=True, slots=True)
class ImportGraph:
    """The candidate tree's graph: ``edges`` (file -> the files it imports or names) and
    ``tests`` (test file -> its number of test functions)."""

    edges: Mapping[str, frozenset[str]]
    tests: Mapping[str, int]

    def __post_init__(self) -> None:
        if not isinstance(self.edges, Mapping):
            raise TypeError("the edges of an import graph are a mapping")
        if not isinstance(self.tests, Mapping):
            raise TypeError("the tests of an import graph are a mapping")
        edges: dict[str, frozenset[str]] = {}
        for source, targets in self.edges.items():
            if not isinstance(targets, frozenset):
                raise TypeError("the targets of an edge are a frozenset")
            edges[_file(source, "edge source")] = frozenset(
                _file(target, "edge target") for target in targets
            )
        tests: dict[str, int] = {}
        for path, count in self.tests.items():
            if type(count) is not int or count < 0:
                raise ValueError(f"the test function count of {path!r} is a whole number")
            tests[_file(path, "test file")] = count
        object.__setattr__(self, "edges", MappingProxyType(edges))
        object.__setattr__(self, "tests", MappingProxyType(tests))


@dataclass(frozen=True, slots=True)
class Selection:
    """The result of J2 selection.

    ``tests`` is every test file to run (all of them when ``full``); ``reasons`` says why the
    FULL suite was chosen (empty when it was not); ``share`` is the share of test functions the
    selection held before that decision."""

    full: bool
    reasons: tuple[FullReason, ...]
    tests: frozenset[str]
    share: Decimal


def _reverse(edges: Mapping[str, frozenset[str]]) -> dict[str, set[str]]:
    reverse: dict[str, set[str]] = {}
    for source, targets in edges.items():
        for target in targets:
            reverse.setdefault(target, set()).add(source)
    return reverse


def _reaching(graph: ImportGraph, changed: Iterable[str]) -> set[str]:
    """Every node whose import closure contains one of ``changed`` (the changed paths too)."""
    reverse = _reverse(graph.edges)
    seen = set(changed)
    queue = deque(seen)
    while queue:
        for importer in reverse.get(queue.popleft(), ()):
            if importer not in seen:
                seen.add(importer)
                queue.append(importer)
    return seen


def _in_always(path: str, always: tuple[str, ...]) -> bool:
    return any(path.startswith(entry) if entry.endswith("/") else path == entry for entry in always)


def _share(selected: Iterable[str], weights: Mapping[str, int]) -> Decimal:
    total = sum(weights.values())
    if total == 0:
        return Decimal(0)
    with localcontext(_CONTEXT):
        return Decimal(sum(weights[path] for path in selected)) / total


def _check_inputs(graph: object, changed: object, always: object, triggers: object) -> None:
    if not isinstance(graph, ImportGraph):
        raise TypeError("graph is an ImportGraph")
    if not isinstance(changed, Mapping):
        raise TypeError("changed maps a path to its ChangeKind")
    if not isinstance(always, tuple) or not isinstance(triggers, tuple):
        raise TypeError("always and triggers are tuples")
    for entry in always:
        _path(entry, "always entry")
    for trigger in triggers:
        if not isinstance(trigger, Trigger):
            raise TypeError("triggers holds Trigger values")
    for path, kind in changed.items():
        _file(path, "changed path")
        if not isinstance(kind, ChangeKind):
            raise TypeError("a change is a ChangeKind")


def _full_reasons(
    changed: Mapping[str, ChangeKind], triggers: tuple[Trigger, ...]
) -> set[FullReason]:
    """TRIGGER when a changed path matches a trigger; DELETED_MODULE when a .py file is deleted."""
    reasons: set[FullReason] = set()
    for path, kind in changed.items():
        if any(trigger.matches(path) for trigger in triggers):
            reasons.add(FullReason.TRIGGER)
        if kind is ChangeKind.DELETED and path.endswith(".py"):
            reasons.add(FullReason.DELETED_MODULE)
    return reasons


def select_tests(
    graph: ImportGraph,
    changed: Mapping[str, ChangeKind],
    always: tuple[str, ...] = DEFAULT_ALWAYS,
    triggers: tuple[Trigger, ...] = DEFAULT_TRIGGERS,
) -> Selection:
    """4.11 J2: the test files to run for the change ``changed`` (path -> how it changed)."""
    _check_inputs(graph, changed, always, triggers)
    reasons = _full_reasons(changed, triggers)
    reached = _reaching(graph, changed)
    selected = frozenset(
        test
        for test in graph.tests
        if _in_always(test, always)
        or (test in reached and changed.get(test) is not ChangeKind.DELETED)
    )
    share = _share(selected, graph.tests)
    if share > FULL_SHARE_LIMIT:
        reasons.add(FullReason.SHARE_ABOVE_LIMIT)
    ordered = tuple(reason for reason in FullReason if reason in reasons)
    if ordered:
        return Selection(full=True, reasons=ordered, tests=frozenset(graph.tests), share=share)
    return Selection(full=False, reasons=(), tests=selected, share=share)
