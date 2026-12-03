"""PLAN section 8 and LE1/LE2 "Must NOT": no float, math, random, uuid or time in L0 learn modules.

Every ``src/trader_domain/learn_*.py`` (so LE6's learn_decay and LE10's learn_gate join by name)
is read as an AST and refused when it
    LRN-1  imports a module of floats, chance, ids or clocks (math, cmath, random, secrets, uuid,
           time, datetime, statistics, numpy), or imports by a name that is not a literal;
    LRN-2  holds a float or complex literal, or names ``float`` or ``complex`` at all.
A planted source proves each rule fires; the module list is checked to be the real one.
"""

import ast
from pathlib import Path

import pytest

from tests.conftest import PROJECT_ROOT

LEARN_GLOB = "learn_*.py"
DOMAIN = PROJECT_ROOT / "src" / "trader_domain"
FORBIDDEN_MODULES = frozenset(
    {"math", "cmath", "random", "secrets", "uuid", "time", "datetime", "statistics", "numpy"}
)
FORBIDDEN_NAMES = frozenset({"float", "complex"})
DYNAMIC_IMPORTS = frozenset({"__import__", "import_module"})


def findings(source: str) -> list[tuple[int, str, str]]:
    found: list[tuple[int, str, str]] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import | ast.ImportFrom):
            modules = (
                [alias.name for alias in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if node.level == 0
                else []
            )
            found.extend(
                (node.lineno, "LRN-1", name)
                for name in modules
                if name.split(".")[0] in FORBIDDEN_MODULES
            )
        if isinstance(node, ast.Call):
            called = node.func
            name = called.id if isinstance(called, ast.Name) else getattr(called, "attr", "")
            if name in DYNAMIC_IMPORTS:
                found.append((node.lineno, "LRN-1", name))
        if isinstance(node, ast.Constant) and type(node.value) in (float, complex):
            found.append((node.lineno, "LRN-2", repr(node.value)))
        if isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            found.append((node.lineno, "LRN-2", node.id))
    return sorted(found)


def learn_modules() -> list[Path]:
    return sorted(DOMAIN.glob(LEARN_GLOB))


def test_the_scanned_modules_are_the_learning_kernel() -> None:
    names = {path.name for path in learn_modules()}
    assert {
        "learn_vocab.py",
        "learn_stats.py",
        "learn_seq.py",
        "learn_records.py",
        "learn_adapt.py",
        "learn_view.py",
    } <= names


@pytest.mark.parametrize("path", learn_modules(), ids=lambda path: path.name)
def test_learn_module_uses_no_float_math_chance_id_or_clock(path: Path) -> None:
    assert findings(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    ("source", "rule"),
    [
        ("import math\n", "LRN-1"),
        ("from random import random\n", "LRN-1"),
        ("import uuid as u\n", "LRN-1"),
        ("from time import monotonic_ns\n", "LRN-1"),
        ("from datetime import datetime\n", "LRN-1"),
        ("import numpy.linalg\n", "LRN-1"),
        ("from statistics import NormalDist\n", "LRN-1"),
        ("m = __import__('ma' + 'th')\n", "LRN-1"),
        ("import importlib\nm = importlib.import_module('time')\n", "LRN-1"),
        ("x = 0.5\n", "LRN-2"),
        ("x = 1j\n", "LRN-2"),
        ("x = float(y)\n", "LRN-2"),
        ("def f(x: float) -> None: ...\n", "LRN-2"),
        ("x = complex\n", "LRN-2"),
    ],
)
def test_a_planted_violation_is_found(source: str, rule: str) -> None:
    assert rule in {item[1] for item in findings(source)}


def test_decimal_fraction_and_text_mentions_are_not_violations() -> None:
    clean = (
        "from decimal import Decimal\nfrom fractions import Fraction\n"
        "x = Decimal('0.5') + Fraction(1, 2)\n"
        "message = 'never float/bool/text'\n"
    )
    assert findings(clean) == []
