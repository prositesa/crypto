"""LE12 "Must NOT" for the L0 re-tune kernel: a static census of every lab_retune module.

Every ``src/trader_domain/lab_retune_*.py`` is found by glob, so a later lab_retune module joins
by its name. Each one is read as source text and parsed; nothing of the product is imported or
run. Sources: .cache/learning-design/PLAN.md section 3, L0 row (pure: no I/O, no clock, no float
in the learning kernel) and LE12 "Must NOT" (import trader; write any database; run in the core
process); .cache/p12-design/PLAN.md C8 (a gate number never comes from numpy or from a libm
transcendental function). A module is refused when it

    LRT-1  imports, at any depth, cmath, random, secrets, uuid, time, datetime, statistics, numpy,
           os, io, pathlib, shutil, tempfile, sqlite3, socket, ssl, subprocess, multiprocessing,
           threading, asyncio, concurrent, urllib or http, or a project root package other than
           trader_domain, or imports math except by naming an integer function in measured use
           (comb), or imports from trader_domain except by naming a name of a lab_retune module
           or a measured name of DOMAIN_NAMES; ``import trader_domain...`` and ``from
           trader_domain import <module>`` (each binds a whole domain module) and a relative
           import (it hides the dotted module name) are refused;
    LRT-2  holds a float or complex literal, or names ``float`` or ``complex`` (as a name or as an
           attribute);
    LRT-3  names __import__, import_module, exec, eval, compile or open, as a name, an attribute
           or an imported name, so neither an alias (``run = exec``) nor a method
           (``path.open()``) hides one;
    LRT-4  is missing from the scanned list: the list holds at least the five real modules (grid,
           schedule, design, plan and gate), so an empty or broken glob is RED, never vacuous.

Measured at e84331907 (claude/p15-lane) from the source text: the five modules import collections,
collections.abc, dataclasses, decimal, enum, fractions, itertools, math (comb only), types and
typing, plus lab_retune_* modules and five names of three other domain modules: canonical_json
(CanonicalJsonError, content_id), clock (NS_PER_S, SECONDS_PER_DAY) and plan_vocab
(is_lineage_id). The census reads the direct imports only, so it pins the domain names that enter
the kernel and does not walk the modules they come from. The domain outside the kernel is not
pure: clock.py imports time and datetime and holds SystemClock, risk_stats.py and
brain_calibration.py call math.sqrt, math.log and math.exp on floats, and market_source.py
imports threading. Nothing else checks the standard-library reach of a domain name: AR-D-01-L0
(tests/architecture) keeps trader_domain off the other project packages only, and the closure
walk of test_lab_retune_gate.py looks only for the names lab_stats, lab_splits, lab_gate and
learn_. So DOMAIN_NAMES admits exactly the measured names (two int constants, an id hash with
its error class and a regex check) and no other name of those modules; every other domain module
is refused, and a lab_retune module may be named by any name because the census reads it too.

Each planted control runs ``findings`` on a concrete text and expects its rule id. A named mutant
of ``findings`` (one check replaced by a weaker one) misses that text, so the control is shown to
turn RED (AGENTS lesson 81). Each clean control passes ``findings`` and is refused by a named
over-reaching mutant instead. The LRT-4 controls do the same with ``module_list_findings``.
"""

import ast
import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from pathlib import Path
from typing import Final

import pytest

from tests.architecture.rules.contracts import ROOT_PACKAGES
from tests.conftest import PROJECT_ROOT

type Finding = tuple[int, str, str]
type Check = Callable[[ast.AST], Iterator[str]]
type ListCheck = Callable[[Iterable[Path]], list[tuple[str, str]]]
type Control = tuple[str, str, str]

RETUNE_GLOB: Final = "lab_retune_*.py"
DOMAIN: Final = PROJECT_ROOT / "src" / "trader_domain"
KERNEL_MODULES: Final = frozenset(
    f"lab_retune_{name}.py" for name in ("grid", "schedule", "design", "plan", "gate")
)
CHANCE_AND_CLOCK_MODULES: Final = frozenset(
    {"cmath", "random", "secrets", "uuid", "time", "datetime", "statistics", "numpy"}
)
IO_AND_PROCESS_MODULES: Final = frozenset(
    {
        "os",
        "io",
        "pathlib",
        "shutil",
        "tempfile",
        "sqlite3",
        "socket",
        "ssl",
        "subprocess",
        "multiprocessing",
        "threading",
        "asyncio",
        "concurrent",
        "urllib",
        "http",
    }
)
FORBIDDEN_MODULES: Final = CHANCE_AND_CLOCK_MODULES | IO_AND_PROCESS_MODULES
OTHER_ROOT_PACKAGES: Final = frozenset(
    {
        "trader",
        "trader_lab",
        "trader_harness",
        "trader_dash",
        "trader_ctl",
        "trader_safebox",
        "trader_shim",
    }
)
REFUSED_ROOTS: Final = FORBIDDEN_MODULES | OTHER_ROOT_PACKAGES
MATH_INTEGER_FUNCTIONS: Final = frozenset({"comb"})
DOMAIN_PACKAGE: Final = "trader_domain"
RETUNE_MODULE: Final = re.compile(r"trader_domain\.lab_retune_[a-z0-9_]+")
# The names the five modules import from a domain module outside the kernel, measured at
# e84331907. Any other name of these modules is refused: clock.py also holds SystemClock, the
# float DEFAULT_DEGRADED_FRACTION and the names it binds by ``import time`` and ``from datetime``.
DOMAIN_NAMES: Final[Mapping[str, frozenset[str]]] = {
    "trader_domain.canonical_json": frozenset({"CanonicalJsonError", "content_id"}),
    "trader_domain.clock": frozenset({"NS_PER_S", "SECONDS_PER_DAY"}),
    "trader_domain.plan_vocab": frozenset({"is_lineage_id"}),
}
FLOAT_NAMES: Final = frozenset({"float", "complex"})
IMPORT_HOOKS: Final = frozenset({"__import__", "import_module"})
DYNAMIC_NAMES: Final = IMPORT_HOOKS | frozenset({"exec", "eval", "compile", "open"})


def _imports(node: ast.AST) -> Iterator[tuple[str, str | None]]:
    """(module, imported name) of an absolute import; the name is None for ``import x``."""
    if isinstance(node, ast.Import):
        for alias in node.names:
            yield alias.name, None
    elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module is not None:
        for alias in node.names:
            yield node.module, alias.name


def _root(module: str) -> str:
    return module.partition(".")[0]


def _math_refused(name: str | None) -> bool:
    """``import math`` reaches every libm function; ``from math import`` may name comb only."""
    return name not in MATH_INTEGER_FUNCTIONS


def _domain_refused(module: str, name: str | None) -> bool:
    """``import trader_domain.x`` binds the package, whose attributes reach every loaded domain
    module, and ``from trader_domain import x`` binds a whole module; a from-import of a domain
    module may name any name of a lab_retune module and a measured name of DOMAIN_NAMES only."""
    if name is None or module == DOMAIN_PACKAGE:
        return True
    if RETUNE_MODULE.fullmatch(module) is not None:
        return False
    return name not in DOMAIN_NAMES.get(module, frozenset())


def _refused(
    module: str,
    name: str | None,
    *,
    roots: frozenset[str] = REFUSED_ROOTS,
    root_of: Callable[[str], str] = _root,
    math_refused: Callable[[str | None], bool] = _math_refused,
    domain_refused: Callable[[str, str | None], bool] = _domain_refused,
) -> bool:
    """Whether importing ``name`` (None for ``import module``) breaks LRT-1; each keyword is a
    clause that a mutant weakens."""
    root = root_of(module)
    return (
        root in roots
        or (root == "math" and math_refused(name))
        or (root == DOMAIN_PACKAGE and domain_refused(module, name))
    )


def _relative_imports(node: ast.AST) -> Iterator[str]:
    """A relative import names a domain module without its dotted name, so it would hide a name
    from DOMAIN_NAMES; ruff TID252 bans it in the tree as well."""
    if isinstance(node, ast.ImportFrom) and node.level > 0:
        yield "." * node.level + (node.module or "")


def _import_breaks(
    node: ast.AST, refused: Callable[[str, str | None], bool], *, relative: bool = True
) -> Iterator[str]:
    for module, name in _imports(node):
        if refused(module, name):
            yield module if name is None else f"{module}.{name}"
    if relative:
        yield from _relative_imports(node)


def check_imports(node: ast.AST) -> Iterator[str]:
    """LRT-1."""
    return _import_breaks(node, _refused)


def check_floats(node: ast.AST) -> Iterator[str]:
    """LRT-2."""
    if isinstance(node, ast.Constant) and isinstance(node.value, float | complex):
        yield repr(node.value)
    elif isinstance(node, ast.Name) and node.id in FLOAT_NAMES:
        yield node.id
    elif isinstance(node, ast.Attribute) and node.attr in FLOAT_NAMES:
        yield node.attr


def check_dynamic(node: ast.AST) -> Iterator[str]:
    """LRT-3."""
    if isinstance(node, ast.Name) and node.id in DYNAMIC_NAMES:
        yield node.id
    elif isinstance(node, ast.Attribute) and node.attr in DYNAMIC_NAMES:
        yield node.attr
    elif isinstance(node, ast.ImportFrom):
        yield from (alias.name for alias in node.names if alias.name in DYNAMIC_NAMES)


CHECKS: Final[Mapping[str, Check]] = {
    "LRT-1": check_imports,
    "LRT-2": check_floats,
    "LRT-3": check_dynamic,
}


def findings(source: str, checks: Mapping[str, Check] = CHECKS) -> list[Finding]:
    """(line, rule id, offending name) of every LRT-1..3 break of a source text, sorted."""
    return sorted(
        (getattr(node, "lineno", 0), rule, detail)
        for node in ast.walk(ast.parse(source))
        for rule, check in checks.items()
        for detail in check(node)
    )


def retune_modules(pattern: str = RETUNE_GLOB) -> list[Path]:
    return sorted(DOMAIN.glob(pattern))


def module_list_findings(paths: Iterable[Path]) -> list[tuple[str, str]]:
    """LRT-4: (rule id, module name) of every real kernel module the scanned list lacks."""
    names = {path.name for path in paths}
    return [("LRT-4", name) for name in sorted(KERNEL_MODULES - names)]


def domain_names_in_use(paths: Iterable[Path]) -> dict[str, frozenset[str]]:
    """(module -> names) the modules import from a domain module outside the kernel."""
    used: dict[str, set[str]] = {}
    for path in paths:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            for module, name in _imports(node):
                if name is None or _root(module) != DOMAIN_PACKAGE:
                    continue
                if RETUNE_MODULE.fullmatch(module) is None:
                    used.setdefault(module, set()).add(name)
    return {module: frozenset(names) for module, names in used.items()}


def _rules(found: Iterable[Finding]) -> set[str]:
    return {rule for _, rule, _ in found}


# The mutants of findings() and module_list_findings(), one named weakness each.


def _imports_plain_only(node: ast.AST) -> Iterator[str]:
    """Reads ``import x`` only, so every ``from x import y`` passes."""
    if isinstance(node, ast.Import):
        yield from check_imports(node)


def _imports_from_only(node: ast.AST) -> Iterator[str]:
    """Reads ``from x import y`` only, so every ``import x`` passes."""
    if isinstance(node, ast.ImportFrom):
        yield from check_imports(node)


def _whole_name(module: str) -> str:
    return module


def _never_math(_name: str | None) -> bool:
    return False


def _plain_math(name: str | None) -> bool:
    return name is None


def _never_domain(_module: str, _name: str | None) -> bool:
    return False


def _domain_by_module(module: str, name: str | None) -> bool:
    """Reads the module of a domain from-import, not its name."""
    if name is None or module == DOMAIN_PACKAGE:
        return True
    return RETUNE_MODULE.fullmatch(module) is None and module not in DOMAIN_NAMES


def _domain_from_only(module: str, name: str | None) -> bool:
    return name is not None and _domain_refused(module, name)


def _domain_submodules_only(module: str, name: str | None) -> bool:
    return module != DOMAIN_PACKAGE and _domain_refused(module, name)


def _domain_retune_only(module: str, name: str | None) -> bool:
    return name is None or RETUNE_MODULE.fullmatch(module) is None


def _imports_full_name(node: ast.AST) -> Iterator[str]:
    """Compares the whole dotted name, not its root package: ``import numpy.linalg`` passes."""
    return _import_breaks(node, lambda module, name: _refused(module, name, root_of=_whole_name))


def _imports_without_project_roots(node: ast.AST) -> Iterator[str]:
    """Forgets the other project root packages: ``import trader`` passes."""
    return _import_breaks(
        node, lambda module, name: _refused(module, name, roots=FORBIDDEN_MODULES)
    )


def _imports_without_io(node: ast.AST) -> Iterator[str]:
    """Refuses the chance and clock modules only: ``import os`` passes."""
    roots = CHANCE_AND_CLOCK_MODULES | OTHER_ROOT_PACKAGES
    return _import_breaks(node, lambda module, name: _refused(module, name, roots=roots))


def _imports_math_free(node: ast.AST) -> Iterator[str]:
    """Never refuses math: ``import math`` passes."""
    return _import_breaks(
        node, lambda module, name: _refused(module, name, math_refused=_never_math)
    )


def _imports_math_whole_only(node: ast.AST) -> Iterator[str]:
    """Refuses a plain ``import math`` only: ``from math import sqrt`` passes."""
    return _import_breaks(
        node, lambda module, name: _refused(module, name, math_refused=_plain_math)
    )


def _imports_any_domain_name(node: ast.AST) -> Iterator[str]:
    """Admits every domain import: ``from trader_domain.risk_stats import x`` passes."""
    return _import_breaks(
        node, lambda module, name: _refused(module, name, domain_refused=_never_domain)
    )


def _imports_domain_by_module(node: ast.AST) -> Iterator[str]:
    """Admits every name of a module of DOMAIN_NAMES: ``from trader_domain.clock import
    SystemClock`` passes."""
    return _import_breaks(
        node, lambda module, name: _refused(module, name, domain_refused=_domain_by_module)
    )


def _imports_domain_from_only(node: ast.AST) -> Iterator[str]:
    """Reads domain from-imports only: ``import trader_domain.lab_retune_grid`` passes, and with
    it the attribute path ``trader_domain.clock.SystemClock``."""
    return _import_breaks(
        node, lambda module, name: _refused(module, name, domain_refused=_domain_from_only)
    )


def _imports_domain_submodules_only(node: ast.AST) -> Iterator[str]:
    """Reads domain submodules only: ``from trader_domain import clock`` passes."""
    return _import_breaks(
        node, lambda module, name: _refused(module, name, domain_refused=_domain_submodules_only)
    )


def _imports_absolute_only(node: ast.AST) -> Iterator[str]:
    """Reads absolute imports only: ``from .clock import SystemClock`` passes."""
    return _import_breaks(node, _refused, relative=False)


def _imports_domain_retune_only(node: ast.AST) -> Iterator[str]:
    """Over-reaches: only a lab_retune module may be named, so the measured names of
    DOMAIN_NAMES (the clock constants among them) are refused."""
    return _import_breaks(
        node, lambda module, name: _refused(module, name, domain_refused=_domain_retune_only)
    )


def _imports_by_prefix(node: ast.AST) -> Iterator[str]:
    """Over-reaches: a module starting with a refused root is refused, so ``trader_domain``
    (which starts with ``trader``) is refused."""
    for module, _ in _imports(node):
        if module.startswith(tuple(sorted(REFUSED_ROOTS))):
            yield module


def _floats_without_complex(node: ast.AST) -> Iterator[str]:
    """Refuses float only: ``1j`` and ``complex`` pass."""
    if isinstance(node, ast.Constant) and isinstance(node.value, float):
        yield repr(node.value)
    elif isinstance(node, ast.Name) and node.id == "float":
        yield node.id
    elif isinstance(node, ast.Attribute) and node.attr == "float":
        yield node.attr


def _floats_names_only(node: ast.AST) -> Iterator[str]:
    """Reads names, not literals: ``0.5`` passes."""
    if not isinstance(node, ast.Constant):
        yield from check_floats(node)


def _floats_literals_only(node: ast.AST) -> Iterator[str]:
    """Reads literals, not names: ``float(y)`` passes."""
    if isinstance(node, ast.Constant):
        yield from check_floats(node)


def _floats_without_attributes(node: ast.AST) -> Iterator[str]:
    """Reads bare names only: ``builtins.float(y)`` passes."""
    if not isinstance(node, ast.Attribute):
        yield from check_floats(node)


def _floats_in_text(node: ast.AST) -> Iterator[str]:
    """Over-reaches: a string that only mentions float is refused."""
    yield from check_floats(node)
    if isinstance(node, ast.Constant) and isinstance(node.value, str) and "float" in node.value:
        yield node.value


def _dynamic_calls_only(node: ast.AST) -> Iterator[str]:
    """Reads call targets only: an alias or an imported name passes."""
    if isinstance(node, ast.Call):
        yield from check_dynamic(node.func)


def _dynamic_without_attributes(node: ast.AST) -> Iterator[str]:
    """Reads bare names only: ``importlib.import_module`` and ``path.open()`` pass."""
    if not isinstance(node, ast.Attribute):
        yield from check_dynamic(node)


def _dynamic_import_hooks_only(node: ast.AST) -> Iterator[str]:
    """Refuses the import hooks only: exec, eval, compile and open pass."""
    yield from (name for name in check_dynamic(node) if name in IMPORT_HOOKS)


def _dynamic_without_import_hooks(node: ast.AST) -> Iterator[str]:
    """Forgets the import hooks: ``__import__`` passes."""
    yield from (name for name in check_dynamic(node) if name not in IMPORT_HOOKS)


def _dynamic_by_substring(node: ast.AST) -> Iterator[str]:
    """Over-reaches: a name holding a refused one (evaluate_study, opened) is refused."""
    if isinstance(node, ast.Name | ast.Attribute):
        ident = node.id if isinstance(node, ast.Name) else node.attr
        if any(name in ident for name in DYNAMIC_NAMES):
            yield ident


def _list_vacuous_when_empty(paths: Iterable[Path]) -> list[tuple[str, str]]:
    """Refuses nothing when the glob found nothing: an empty or broken glob passes."""
    listed = list(paths)
    return module_list_findings(listed) if listed else []


def _list_nonempty_only(paths: Iterable[Path]) -> list[tuple[str, str]]:
    """Asks for some module only: a list without the gate module passes."""
    listed = list(paths)
    return [] if listed else module_list_findings(listed)


MUTANTS: Final[Mapping[str, tuple[str, Check]]] = {
    "imports_plain_only": ("LRT-1", _imports_plain_only),
    "imports_from_only": ("LRT-1", _imports_from_only),
    "imports_full_name": ("LRT-1", _imports_full_name),
    "imports_without_project_roots": ("LRT-1", _imports_without_project_roots),
    "imports_without_io": ("LRT-1", _imports_without_io),
    "imports_math_free": ("LRT-1", _imports_math_free),
    "imports_math_whole_only": ("LRT-1", _imports_math_whole_only),
    "imports_any_domain_name": ("LRT-1", _imports_any_domain_name),
    "imports_domain_by_module": ("LRT-1", _imports_domain_by_module),
    "imports_domain_from_only": ("LRT-1", _imports_domain_from_only),
    "imports_domain_submodules_only": ("LRT-1", _imports_domain_submodules_only),
    "imports_absolute_only": ("LRT-1", _imports_absolute_only),
    "imports_domain_retune_only": ("LRT-1", _imports_domain_retune_only),
    "imports_by_prefix": ("LRT-1", _imports_by_prefix),
    "floats_without_complex": ("LRT-2", _floats_without_complex),
    "floats_names_only": ("LRT-2", _floats_names_only),
    "floats_literals_only": ("LRT-2", _floats_literals_only),
    "floats_without_attributes": ("LRT-2", _floats_without_attributes),
    "floats_in_text": ("LRT-2", _floats_in_text),
    "dynamic_calls_only": ("LRT-3", _dynamic_calls_only),
    "dynamic_without_attributes": ("LRT-3", _dynamic_without_attributes),
    "dynamic_import_hooks_only": ("LRT-3", _dynamic_import_hooks_only),
    "dynamic_without_import_hooks": ("LRT-3", _dynamic_without_import_hooks),
    "dynamic_by_substring": ("LRT-3", _dynamic_by_substring),
}
LIST_MUTANTS: Final[Mapping[str, ListCheck]] = {
    "list_vacuous_when_empty": _list_vacuous_when_empty,
    "list_nonempty_only": _list_nonempty_only,
}


def mutant_findings(mutant: str, source: str) -> list[Finding]:
    rule, check = MUTANTS[mutant]
    return findings(source, {**CHECKS, rule: check})


def _plain_import_mutant(root: str) -> str:
    if root in OTHER_ROOT_PACKAGES:
        return "imports_without_project_roots"
    if root in IO_AND_PROCESS_MODULES:
        return "imports_without_io"
    return "imports_from_only"


# (source, rule id, the mutant that misses it)
PLANTED: Final[tuple[Control, ...]] = (
    ("import uuid as u\n", "LRT-1", "imports_from_only"),
    ("from random import random\n", "LRT-1", "imports_plain_only"),
    ("from datetime import UTC, datetime\n", "LRT-1", "imports_plain_only"),
    ("import numpy.linalg\n", "LRT-1", "imports_full_name"),
    ("from concurrent.futures import ThreadPoolExecutor\n", "LRT-1", "imports_full_name"),
    ("def load() -> None:\n    import sqlite3\n", "LRT-1", "imports_without_io"),
    ("import trader_lab.retune as lab\n", "LRT-1", "imports_without_project_roots"),
    ("import math\n", "LRT-1", "imports_math_free"),
    ("import math as m\nn = m.comb(4, 2)\n", "LRT-1", "imports_math_free"),
    ("from math import sqrt\n", "LRT-1", "imports_math_whole_only"),
    ("from math import comb, log\n", "LRT-1", "imports_math_whole_only"),
    ("from math import isqrt\n", "LRT-1", "imports_math_whole_only"),
    ("from math import *\n", "LRT-1", "imports_math_whole_only"),
    ("from trader_domain.risk_stats import x\n", "LRT-1", "imports_any_domain_name"),
    ("from trader_domain.clock import SystemClock\n", "LRT-1", "imports_domain_by_module"),
    (
        "from trader_domain.clock import time as wall\nnow = wall.time_ns()\n",
        "LRT-1",
        "imports_domain_by_module",
    ),
    (
        "from trader_domain.clock import DEFAULT_DEGRADED_FRACTION\n",
        "LRT-1",
        "imports_domain_by_module",
    ),
    ("from trader_domain.canonical_json import *\n", "LRT-1", "imports_domain_by_module"),
    (
        "import trader_domain.lab_retune_grid\nclock = trader_domain.clock.SystemClock()\n",
        "LRT-1",
        "imports_domain_from_only",
    ),
    ("from trader_domain import clock\n", "LRT-1", "imports_domain_submodules_only"),
    ("from .clock import SystemClock\n", "LRT-1", "imports_absolute_only"),
    ("from . import clock\n", "LRT-1", "imports_absolute_only"),
    ("x = 0.5\n", "LRT-2", "floats_names_only"),
    ("limit = 1e-9\n", "LRT-2", "floats_names_only"),
    ("z = 1j\n", "LRT-2", "floats_without_complex"),
    ("kind = complex\n", "LRT-2", "floats_without_complex"),
    ("x = float(y)\n", "LRT-2", "floats_literals_only"),
    ("def f(x: float) -> None: ...\n", "LRT-2", "floats_literals_only"),
    ("rows: list[complex] = []\n", "LRT-2", "floats_literals_only"),
    ("import builtins\nx = builtins.float(y)\n", "LRT-2", "floats_without_attributes"),
    ("m = __import__('o' + 's')\n", "LRT-3", "dynamic_without_import_hooks"),
    (
        "import importlib\nm = importlib.import_module('time')\n",
        "LRT-3",
        "dynamic_without_attributes",
    ),
    (
        "from importlib import import_module as load\nm = load('time')\n",
        "LRT-3",
        "dynamic_calls_only",
    ),
    ("exec('x = 1')\n", "LRT-3", "dynamic_import_hooks_only"),
    ("x = eval('1 + 1')\n", "LRT-3", "dynamic_import_hooks_only"),
    ("code = compile('1', '<s>', 'eval')\n", "LRT-3", "dynamic_import_hooks_only"),
    (
        "with open('rows.txt', encoding='utf-8') as f:\n    rows = f.read()\n",
        "LRT-3",
        "dynamic_import_hooks_only",
    ),
    (
        "def read(path: P) -> str:\n    return path.open().read()\n",
        "LRT-3",
        "dynamic_without_attributes",
    ),
    ("import builtins\nbuiltins.exec('x = 1')\n", "LRT-3", "dynamic_without_attributes"),
    ("run = exec\nrun('x = 1')\n", "LRT-3", "dynamic_calls_only"),
)
# Every refused root, as a plain and as a dotted from-import.
ROOT_CONTROLS: Final[tuple[Control, ...]] = tuple(
    control
    for root in sorted(REFUSED_ROOTS)
    for control in (
        (f"import {root}\n", "LRT-1", _plain_import_mutant(root)),
        (f"from {root}.part import name\n", "LRT-1", "imports_full_name"),
    )
)
# One planted line appended to each real module: (line, rule id, the mutant that misses it).
REAL_PLANTS: Final[tuple[Control, ...]] = (
    ("import os\n", "LRT-1", "imports_without_io"),
    ("from trader_domain.clock import SystemClock\n", "LRT-1", "imports_domain_by_module"),
    ("half = 0.5\n", "LRT-2", "floats_names_only"),
    ("run = exec\n", "LRT-3", "dynamic_calls_only"),
)
MEASURED_IMPORTS: Final = (
    "from collections import Counter\n"
    "from collections.abc import Iterable, Mapping, Sequence\n"
    "from dataclasses import dataclass, fields\n"
    "from decimal import Context, Decimal\n"
    "from enum import StrEnum\n"
    "from fractions import Fraction\n"
    "from itertools import product\n"
    "from math import comb\n"
    "from types import MappingProxyType\n"
    "from typing import Final\n"
    "from trader_domain.canonical_json import CanonicalJsonError, content_id\n"
    "from trader_domain.clock import NS_PER_S, SECONDS_PER_DAY\n"
    "from trader_domain.lab_retune_design import RetuneStudyDesign\n"
    "from trader_domain.plan_vocab import is_lineage_id\n"
)
EXACT_NUMBERS: Final = (
    '"""Gate numbers are Decimal or Fraction, never float or complex."""\n'
    "from decimal import Decimal\n"
    "from fractions import Fraction\n"
    "half = Decimal('0.5') + Fraction(1, 2)\n"
    "scale = 10**9\n"
    "exact = True\n"
    "note = 'no float, no 1e-9 and no 1j'\n"
)
NEAR_NAMES: Final = (
    "result = gate.evaluate_study(rows, study, policy)\n"
    "opened = compiled_rows = reopen = 0\n"
    "note = 'no open(), exec(), eval() or compile() here'\n"
)
# (clean source, the over-reaching mutant that refuses it)
CLEAN: Final[tuple[tuple[str, str], ...]] = (
    (MEASURED_IMPORTS, "imports_by_prefix"),
    (MEASURED_IMPORTS, "imports_domain_retune_only"),
    (EXACT_NUMBERS, "floats_in_text"),
    (NEAR_NAMES, "dynamic_by_substring"),
)
# (scanned list, the mutant that misses its gap)
LIST_CONTROLS: Final[tuple[tuple[tuple[Path, ...], str], ...]] = (
    ((), "list_vacuous_when_empty"),
    (tuple(retune_modules("lab-retune_*.py")), "list_vacuous_when_empty"),
    (
        tuple(DOMAIN / name for name in sorted(KERNEL_MODULES - {"lab_retune_gate.py"})),
        "list_nonempty_only",
    ),
    ((DOMAIN / "lab_retune.py", DOMAIN / "lab_retune_grid.pyi"), "list_nonempty_only"),
)


@pytest.mark.parametrize("path", retune_modules(), ids=lambda path: path.name)
def test_a_retune_module_breaks_no_must_not_rule(path: Path) -> None:
    assert findings(path.read_text(encoding="utf-8")) == []


def test_the_scanned_list_holds_the_five_real_modules() -> None:
    assert module_list_findings(retune_modules()) == []


def test_the_other_root_packages_are_those_of_the_import_contracts() -> None:
    assert ROOT_PACKAGES - {"trader_domain"} == OTHER_ROOT_PACKAGES


def test_the_admitted_domain_names_are_those_in_measured_use() -> None:
    # Every admitted name is imported by a real module, so DOMAIN_NAMES never grows past use.
    assert domain_names_in_use(retune_modules()) == DOMAIN_NAMES


@pytest.mark.parametrize(("source", "rule", "mutant"), PLANTED + ROOT_CONTROLS)
def test_a_planted_break_is_found_and_its_mutant_misses_it(
    source: str, rule: str, mutant: str
) -> None:
    assert rule in _rules(findings(source))
    assert MUTANTS[mutant][0] == rule
    assert rule not in _rules(mutant_findings(mutant, source))


@pytest.mark.parametrize("path", retune_modules(), ids=lambda path: path.name)
@pytest.mark.parametrize(("plant", "rule", "mutant"), REAL_PLANTS)
def test_one_line_planted_in_a_real_module_is_found(
    path: Path, plant: str, rule: str, mutant: str
) -> None:
    source = path.read_text(encoding="utf-8") + "\n" + plant
    assert _rules(findings(source)) == {rule}
    assert _rules(mutant_findings(mutant, source)) == set()


@pytest.mark.parametrize(("source", "mutant"), CLEAN)
def test_a_clean_source_passes_and_its_over_reaching_mutant_refuses_it(
    source: str, mutant: str
) -> None:
    assert findings(source) == []
    rule, _ = MUTANTS[mutant]
    assert rule in _rules(mutant_findings(mutant, source))


@pytest.mark.parametrize(("paths", "mutant"), LIST_CONTROLS)
def test_a_short_module_list_is_found_and_its_mutant_misses_it(
    paths: tuple[Path, ...], mutant: str
) -> None:
    assert {rule for rule, _ in module_list_findings(paths)} == {"LRT-4"}
    assert LIST_MUTANTS[mutant](paths) == []


def test_every_mutant_turns_a_control_red_and_every_rule_has_a_control() -> None:
    planted = PLANTED + ROOT_CONTROLS + REAL_PLANTS
    assert {m for _, _, m in planted} | {m for _, m in CLEAN} == set(MUTANTS)
    assert {m for _, m in LIST_CONTROLS} == set(LIST_MUTANTS)
    assert {rule for _, rule, _ in PLANTED} == {rule for rule, _ in MUTANTS.values()} == set(CHECKS)
