"""BT0: the LAB-1, LAB-3, LAB-5 and LAB-6 controls bite before the actual lab tree is scanned.

Every control runs the real scanner on a concrete source string and compares the (line, rule)
findings it actually returns. Every rule table of rules/lab_static.py is pinned here, every
pinned row has its own control, and each row control also runs its mutant: the table without
that row (or with one extra row for an allow-list), which must change the control's findings.
MUTANTS swaps each guard for a weaker form (the r1 form where there was one) and shows that its
control then changes too, so no row and no guard can be deleted silently (lessons 46 and 81).
The fixtures are strings: nothing here writes a file, opens account material or changes the
source policy being inspected.
"""

import ast
import re
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final

import pytest

from tests.architecture.rules import lab_static
from tests.architecture.rules.lab_static import (
    ALLOW_LISTED,
    L0_ROOT,
    LAB_ROOT,
    MATH_ALLOWED,
    STATISTICS_ALLOWED,
    WRITE_HOMES,
    kernel_names_of,
    lab_scanner,
)
from tests.architecture.rules.sources import (
    Resolver,
    label_of,
    python_files,
    scan_files,
    scan_text,
)

REPLAY: Final = f"{LAB_ROOT}/replay.py"
BUNDLE: Final = f"{LAB_ROOT}/bundle.py"
KERNELS: Final = frozenset({"psr", "estimate_cost", "SplitMix64Stream"})
"""The kernel names of the fixtures; the real set is collected from the tree below."""

_Hits = list[tuple[int, str]]

CLEAN: Final = (
    '"""A clean lab module: bench.* is never read here (a docstring is not a read)."""\n'
    "import math\n"
    "import statistics\n"
    "from decimal import Decimal, localcontext\n"
    "from pathlib import Path\n"
    "from trader_domain.lab_stats import psr\n"
    "SCALE = 10 ** 8\n"
    "def chunk_names(folder: Path) -> list[str]:\n"
    "    return [path.name for path in sorted(folder.iterdir())]\n"
    "def score(values: list[float], text: str) -> float:\n"
    "    with open(text.replace('a', 'b'), encoding='utf-8') as handle:\n"
    "        handle.read()\n"
    "    seen = set(values)\n"
    "    if 1.0 in seen and len(seen) > 1:\n"
    "        return statistics.median(sorted(seen))\n"
    "    return math.sqrt(math.fsum(values)) + float(Decimal(2).ln())\n"
    "def grow(rate: Decimal, years: int) -> Decimal:\n"
    "    with localcontext() as context:\n"
    "        return context.power(1 + rate, years)\n"
    "class Benchmarks:\n"
    "    def evaluate(self, row: object) -> object:\n"
    "        return psr(row)\n"
)

# The pinned copy of every rule table. A row added to or removed from a table turns
# test_every_rule_table_is_pinned RED; a removed row also turns its own control RED.
PINNED_BANNED_MODULES: Final = ("random", "secrets", "uuid", "numpy.random", "cmath")
PINNED_BANNED_NAMES: Final = (
    "hash",
    "id",
    "pow",
    "operator.pow",
    "operator.ipow",
    "os.urandom",
    "os.getrandom",
)
PINNED_BANNED_DUNDERS: Final = ("__hash__", "__pow__", "__rpow__", "__ipow__")
PINNED_DYNAMIC_NAMES: Final = (
    "importlib.import_module",
    "importlib.__import__",
    "importlib.reload",
    "importlib.util.module_from_spec",
    "__import__",
    "sys.modules",
    "eval",
    "exec",
    "compile",
    "__builtins__",
)
PINNED_MATH_ALLOWED: Final = (
    "sqrt",
    "fsum",
    "isfinite",
    "isinf",
    "isnan",
    "inf",
    "nan",
    "floor",
    "ceil",
    "trunc",
    "fabs",
    "copysign",
    "isqrt",
    "gcd",
    "lcm",
    "comb",
    "perm",
    "factorial",
)
PINNED_STATISTICS_ALLOWED: Final = (
    "StatisticsError",
    "mean",
    "variance",
    "pvariance",
    "stdev",
    "pstdev",
    "median",
    "median_low",
    "median_high",
    "quantiles",
    "mode",
    "multimode",
)
PINNED_LISTING_FUNCTIONS: Final = ("os.listdir", "os.scandir", "glob.glob", "glob.iglob")
PINNED_LISTING_METHODS: Final = ("iterdir", "glob", "rglob")
PINNED_NESTED_LISTINGS: Final = ("os.walk", "os.fwalk")
PINNED_NESTED_LISTING_METHODS: Final = ("walk",)
PINNED_NOT_LISTINGS: Final = ("ast.walk",)
PINNED_SET_BUILDERS: Final = ("set", "frozenset")
PINNED_ORDERED_CONSUMERS: Final = (
    "list",
    "tuple",
    "enumerate",
    "iter",
    "zip",
    "map",
    "filter",
    "sum",
    "bytes",
    "bytearray",
    "dict.fromkeys",
    "functools.reduce",
)
PINNED_ORDERED_MODULES: Final = ("itertools",)
PINNED_ORDERED_METHODS: Final = ("join", "extend")
PINNED_CALLABLE_FACTORIES: Final = (
    "functools.partial",
    "functools.partialmethod",
    "functools.cache",
    "functools.lru_cache",
    "functools.wraps",
    "functools.update_wrapper",
    "functools.singledispatch",
    "staticmethod",
    "classmethod",
)
PINNED_WRITE_MODULES: Final = ("shutil", "tempfile", "shelve", "dbm", "logging.config")
PINNED_ALWAYS_WRITERS: Final = (
    "os.replace",
    "os.rename",
    "os.renames",
    "os.remove",
    "os.unlink",
    "os.rmdir",
    "os.removedirs",
    "os.mkdir",
    "os.makedirs",
    "os.mknod",
    "os.mkfifo",
    "os.link",
    "os.symlink",
    "os.truncate",
    "os.ftruncate",
    "os.write",
    "os.pwrite",
    "os.writev",
    "os.pwritev",
    "sqlite3.connect",
    "sqlite3.Connection",
    "sqlite3.dbapi2.connect",
    "sqlite3.dbapi2.Connection",
    "logging.FileHandler",
    "logging.handlers.BaseRotatingHandler",
    "logging.handlers.RotatingFileHandler",
    "logging.handlers.TimedRotatingFileHandler",
    "logging.handlers.WatchedFileHandler",
    "numpy.save",
    "numpy.savez",
    "numpy.savez_compressed",
    "numpy.savetxt",
)
PINNED_MODE_OPENERS: Final = (
    "open",
    "io.open",
    "_io.open",
    "io.FileIO",
    "_io.FileIO",
    "codecs.open",
    "gzip.open",
    "gzip.GzipFile",
    "bz2.open",
    "bz2.BZ2File",
    "lzma.open",
    "lzma.LZMAFile",
    "compression.gzip.open",
    "compression.gzip.GzipFile",
    "compression.bz2.open",
    "compression.bz2.BZ2File",
    "compression.lzma.open",
    "compression.lzma.LZMAFile",
    "compression.zstd.open",
    "compression.zstd.ZstdFile",
    "tarfile.open",
    "tarfile.TarFile",
    "tarfile.TarFile.open",
    "tarfile.TarFile.taropen",
    "tarfile.TarFile.gzopen",
    "tarfile.TarFile.bz2open",
    "tarfile.TarFile.xzopen",
    "tarfile.TarFile.zstopen",
    "zipfile.ZipFile",
    "zipfile.PyZipFile",
    "os.fdopen",
)
PINNED_MEMMAP_OPENERS: Final = {
    "numpy.memmap": (2, "mode", "r+"),
    "numpy.lib.format.open_memmap": (1, "mode", "r+"),
    "numpy.load": (1, "mmap_mode", None),
}
PINNED_MEMMAP_READ_MODES: Final = ("r", "c", "readonly", "copyonwrite")
PINNED_ZIP_CONSTRUCTORS: Final = ("zipfile.ZipFile", "zipfile.PyZipFile")
PINNED_PATH_MODULES: Final = ("pathlib",)
PINNED_WRITE_METHODS: Final = (
    "write_text",
    "write_bytes",
    "touch",
    "mkdir",
    "unlink",
    "rmdir",
    "rename",
    "symlink_to",
    "hardlink_to",
    "writestr",
    "writepy",
    "copy_into",
    "move",
    "move_into",
    "tofile",
    "dump",
    "extract",
    "extractall",
)
PINNED_TARGET_METHODS: Final = ("replace", "copy")
PINNED_FIELD_NAMES: Final = ("open", "move")
PINNED_VALUE_REPLACES: Final = ("dataclasses.replace", "copy.replace")
PINNED_VALUE_COPIES: Final = ("copy.copy", "numpy.copy")
PINNED_NAME_GETTERS: Final = ("operator.methodcaller", "operator.attrgetter")
PINNED_OS_READ_FLAGS: Final = (
    "O_RDONLY",
    "O_CLOEXEC",
    "O_DIRECTORY",
    "O_NOFOLLOW",
    "O_BINARY",
    "O_NOATIME",
)
_PINNED_SETS: Final = {
    "BANNED_NAMES": PINNED_BANNED_NAMES,
    "BANNED_DUNDERS": PINNED_BANNED_DUNDERS,
    "DYNAMIC_NAMES": PINNED_DYNAMIC_NAMES,
    "LISTING_FUNCTIONS": PINNED_LISTING_FUNCTIONS,
    "LISTING_METHODS": PINNED_LISTING_METHODS,
    "NESTED_LISTINGS": PINNED_NESTED_LISTINGS,
    "NESTED_LISTING_METHODS": PINNED_NESTED_LISTING_METHODS,
    "NOT_LISTINGS": PINNED_NOT_LISTINGS,
    "SET_BUILDERS": PINNED_SET_BUILDERS,
    "ORDERED_CONSUMERS": PINNED_ORDERED_CONSUMERS,
    "ORDERED_METHODS": PINNED_ORDERED_METHODS,
    "CALLABLE_FACTORIES": PINNED_CALLABLE_FACTORIES,
    "ALWAYS_WRITERS": PINNED_ALWAYS_WRITERS,
    "MODE_OPENERS": PINNED_MODE_OPENERS,
    "MEMMAP_READ_MODES": PINNED_MEMMAP_READ_MODES,
    "ZIP_CONSTRUCTORS": PINNED_ZIP_CONSTRUCTORS,
    "WRITE_METHODS": PINNED_WRITE_METHODS,
    "TARGET_METHODS": PINNED_TARGET_METHODS,
    "FIELD_NAMES": PINNED_FIELD_NAMES,
    "VALUE_REPLACES": PINNED_VALUE_REPLACES,
    "VALUE_COPIES": PINNED_VALUE_COPIES,
    "NAME_GETTERS": PINNED_NAME_GETTERS,
    "OS_READ_FLAGS": PINNED_OS_READ_FLAGS,
}
_PINNED_TUPLES: Final = {
    "BANNED_MODULES": PINNED_BANNED_MODULES,
    "ORDERED_MODULES": PINNED_ORDERED_MODULES,
    "WRITE_MODULES": PINNED_WRITE_MODULES,
    "PATH_MODULES": PINNED_PATH_MODULES,
}


def _hits(source: str, label: str = REPLAY) -> _Hits:
    """(line, rule) of every finding the real scanner returns for ``source``."""
    return [(row.line, row.rule) for row in scan_text(lab_scanner(KERNELS), source, label)]


def _rules(source: str, label: str = REPLAY) -> set[str]:
    return {rule for _, rule in _hits(source, label)}


def _drop(monkeypatch: pytest.MonkeyPatch, table: str, entry: str) -> None:
    """Mutant: the rule table ``table`` of lab_static without the row ``entry``."""
    current = getattr(lab_static, table)
    assert entry in current
    kept = tuple(item for item in current if item != entry)
    monkeypatch.setattr(lab_static, table, kept if isinstance(current, tuple) else frozenset(kept))


def _allow(monkeypatch: pytest.MonkeyPatch, module: str, *, drop: str = "", add: str = "") -> None:
    """Mutant: the S6 allow-list of ``module`` without ``drop`` or with ``add``."""
    lists = {name: dict(allowed) for name, allowed in ALLOW_LISTED.items()}
    lists[module].pop(drop, None)
    if add:
        lists[module][add] = "mutant"
    proxies = {name: MappingProxyType(rows) for name, rows in lists.items()}
    monkeypatch.setattr(lab_static, "ALLOW_LISTED", MappingProxyType(proxies))


def _drop_memmap(monkeypatch: pytest.MonkeyPatch, opener: str) -> None:
    """Mutant: MEMMAP_OPENERS without the row ``opener``."""
    assert opener in lab_static.MEMMAP_OPENERS
    kept = {name: row for name, row in lab_static.MEMMAP_OPENERS.items() if name != opener}
    monkeypatch.setattr(lab_static, "MEMMAP_OPENERS", MappingProxyType(kept))


def test_the_clean_module_has_no_finding_under_any_rule() -> None:
    assert _hits(CLEAN) == []


def test_every_rule_table_is_pinned() -> None:
    assert {name: getattr(lab_static, name) for name in _PINNED_SETS} == {
        name: frozenset(rows) for name, rows in _PINNED_SETS.items()
    }
    assert {name: getattr(lab_static, name) for name in _PINNED_TUPLES} == _PINNED_TUPLES
    assert frozenset(MATH_ALLOWED) == frozenset(PINNED_MATH_ALLOWED)
    assert frozenset(STATISTICS_ALLOWED) == frozenset(PINNED_STATISTICS_ALLOWED)
    assert dict(ALLOW_LISTED) == {"math": MATH_ALLOWED, "statistics": STATISTICS_ALLOWED}
    assert all(reason for reason in (*MATH_ALLOWED.values(), *STATISTICS_ALLOWED.values()))
    assert dict(lab_static.MEMMAP_OPENERS) == PINNED_MEMMAP_OPENERS
    assert (lab_static.OS_OPEN, lab_static.BASIC_CONFIG) == ("os.open", "logging.basicConfig")
    assert (lab_static.OPEN_METHOD, lab_static.METHOD_CALLER) == ("open", "operator.methodcaller")
    assert frozenset({BUNDLE}) == WRITE_HOMES


# LAB-1 ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "source",
    [
        "import random",
        "import random as entropy",
        "from random import Random",
        "import secrets",
        "from secrets import token_bytes as make",
        "import uuid",
        "from uuid import uuid4",
        "import numpy.random",
        "from numpy import random as draw",
        "import numpy as np\nnp.random.default_rng(1)",
        "import cmath\ncmath.exp(1j)",
        "import importlib\nimportlib.import_module('random')",
        "import importlib as loader\nloader.import_module(name)",
        "import importlib\nimportlib.import_module('math').exp(1.0)",
        "__import__('uuid')",
    ],
)
def test_lab1_refuses_every_banned_module_form(source: str) -> None:
    assert _rules(source) == {"LAB-1"}


@pytest.mark.parametrize("module", PINNED_BANNED_MODULES)
def test_lab1_each_banned_module_row_bites(module: str, monkeypatch: pytest.MonkeyPatch) -> None:
    source = f"import {module}\n"
    assert _hits(source) == [(1, "LAB-1")]
    _drop(monkeypatch, "BANNED_MODULES", module)
    assert _hits(source) == []


def _name_sources(name: str) -> tuple[tuple[str, _Hits], ...]:
    """Two sources that use ``name`` on line 2, with the findings each one must have."""
    if "." in name:
        module, member = name.rsplit(".", 1)
        return (
            (f"import {module}\nvalue = {name}\n", [(2, "LAB-1")]),
            (
                f"from {module} import {member} as alias\nvalue = alias\n",
                [(1, "LAB-1"), (2, "LAB-1")],
            ),
        )
    return (
        (f"import builtins\nvalue = {name}\n", [(2, "LAB-1")]),
        (f"import builtins\nvalue = builtins.{name}\n", [(2, "LAB-1")]),
    )


@pytest.mark.parametrize(
    ("table", "name"),
    [
        *(("BANNED_NAMES", name) for name in PINNED_BANNED_NAMES),
        *(("DYNAMIC_NAMES", name) for name in PINNED_DYNAMIC_NAMES),
    ],
)
def test_lab1_each_banned_or_dynamic_name_row_bites(
    table: str, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    sources = _name_sources(name)
    assert [_hits(source) for source, _ in sources] == [expected for _, expected in sources]
    _drop(monkeypatch, table, name)
    assert [_hits(source) for source, _ in sources] == [[], []]


@pytest.mark.parametrize("dunder", PINNED_BANNED_DUNDERS)
def test_lab1_each_banned_dunder_row_bites(dunder: str, monkeypatch: pytest.MonkeyPatch) -> None:
    source = f"value = row.{dunder}(2)\n"
    assert _hits(source) == [(1, "LAB-1")]
    _drop(monkeypatch, "BANNED_DUNDERS", dunder)
    assert _hits(source) == []


@pytest.mark.parametrize(
    "source",
    [
        "key = hash(row)",
        "key = id(row)",
        "rows.sort(key=id)",
        "make = hash\nmake(row)",
        "import builtins\nbuiltins.hash(row)",
        "key = row.__hash__()",
        "value = pow(2.0, 0.5)",
        "import operator\nvalue = operator.__pow__(2.0, 0.5)",
        "import math\nmath.exp(1.0)",
        "import math as m\nm.log(2.0)",
        "from math import pow as power\npower(2.0, 3.0)",
        "import math\nmath.erf(0.5)",
        "import math\nmath.log1p(0.5)",
        "import statistics\nstatistics.NormalDist()",
        "from statistics import NormalDist",
        "import os\nos.urandom(8)",
        "value = eval(text)",
        "import sys\nmodule = sys.modules['math']",
        "value = __builtins__.hash",
    ],
)
def test_lab1_refuses_every_banned_call_and_alias(source: str) -> None:
    assert _rules(source) == {"LAB-1"}


def test_lab1_reports_each_banned_use_at_its_own_line() -> None:
    source = "import math\nx = math.sqrt(2.0)\ny = math.exp(x)\nz = hash(y)\n"
    assert _hits(source) == [(3, "LAB-1"), (4, "LAB-1")]


def test_lab1_leaves_a_local_name_that_shadows_no_import_alone() -> None:
    source = "def run(statistics, random):\n    return statistics.items(), random.seed\n"
    assert _hits(source) == []


@pytest.mark.parametrize(
    ("module", "member"),
    [
        *(("math", member) for member in PINNED_MATH_ALLOWED),
        *(("statistics", member) for member in PINNED_STATISTICS_ALLOWED),
    ],
)
def test_lab1_allows_each_member_of_the_s6_lists_and_the_row_bites(
    module: str, member: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    sources = (
        f"import {module}\nvalue = {module}.{member}\n",
        f"from {module} import {member}\nvalue = {member}\n",
    )
    assert [_hits(source) for source in sources] == [[], []]
    _allow(monkeypatch, module, drop=member)
    assert [_hits(source) for source in sources] == [
        [(2, "LAB-1")],
        [(1, "LAB-1"), (2, "LAB-1")],
    ]


REFUSED_MATH: Final = (
    "exp",
    "exp2",
    "expm1",
    "log",
    "log1p",
    "log2",
    "log10",
    "pow",
    "erf",
    "erfc",
    "cbrt",
    "sin",
    "cos",
    "atan2",
    "gamma",
    "lgamma",
    "hypot",
    "dist",
    "sumprod",
    "fma",
    "prod",
    "isclose",
    "fmod",
    "remainder",
    "ldexp",
    "frexp",
    "modf",
    "nextafter",
    "ulp",
    "degrees",
    "pi",
    "e",
    "tau",
    "member_of_a_later_python",
)
REFUSED_STATISTICS: Final = (
    "NormalDist",
    "fmean",
    "geometric_mean",
    "harmonic_mean",
    "median_grouped",
    "covariance",
    "correlation",
    "linear_regression",
    "kde",
    "kde_random",
    "member_of_a_later_python",
)


@pytest.mark.parametrize(
    ("module", "member"),
    [
        *(("math", member) for member in REFUSED_MATH),
        *(("statistics", member) for member in REFUSED_STATISTICS),
    ],
)
def test_lab1_refuses_every_member_outside_the_s6_lists(
    module: str, member: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert member not in ALLOW_LISTED[module]
    sources = (
        f"import {module}\nvalue = {module}.{member}(1.0)\n",
        f"from {module} import {member}\nvalue = {member}\n",
    )
    assert [_hits(source) for source in sources] == [
        [(2, "LAB-1")],
        [(1, "LAB-1"), (2, "LAB-1")],
    ]
    _allow(monkeypatch, module, add=member)
    assert [_hits(source) for source in sources] == [[], []]


@pytest.mark.parametrize(
    ("source", "module"),
    [
        ("import math\nm = math\n", "math"),
        ("import math\nvalue = getattr(math, 'sqrt')(2.0)\n", "math"),
        ("import math\nuse(math)\n", "math"),
        ("import statistics as st\nf = st\n", "statistics"),
    ],
)
def test_lab1_refuses_an_allow_listed_module_used_as_a_value(
    source: str, module: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _hits(source) == [(2, "LAB-1")]
    kept = {name: allowed for name, allowed in ALLOW_LISTED.items() if name != module}
    monkeypatch.setattr(lab_static, "ALLOW_LISTED", MappingProxyType(kept))
    assert _hits(source) == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("value = 2.0 ** 0.5\n", [(1, "LAB-1")]),
        ("value = x ** 2\n", [(1, "LAB-1")]),
        ("value = 2 ** x\n", [(1, "LAB-1")]),
        ("value = 10 ** -2\n", [(1, "LAB-1")]),
        ("value = (-2) ** 3\n", [(1, "LAB-1")]),
        ("value = 2 ** 3.0\n", [(1, "LAB-1")]),
        ("value = True ** 2\n", [(1, "LAB-1")]),
        ("x **= 2\n", [(1, "LAB-1")]),
        ("from decimal import Decimal\nvalue = Decimal(2) ** 3\n", [(2, "LAB-1")]),
    ],
)
def test_lab1_refuses_every_power_outside_int_literals(
    source: str, expected: _Hits, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _hits(source) == expected
    monkeypatch.setattr(lab_static, "_literal_power", lambda _node: True)
    assert _hits(source) == []


@pytest.mark.parametrize(
    "source", ["value = 10 ** 8\n", "value = 2 ** 0\n", "value = -(2 ** 63)\n"]
)
def test_lab1_accepts_a_power_of_int_literals(source: str, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _hits(source) == []
    monkeypatch.setattr(lab_static, "_literal_power", lambda _node: False)
    assert _hits(source) == [(1, "LAB-1")]


@pytest.mark.parametrize(
    "source", ["from math import *\nvalue = exp(1.0)\n", "from os import *\nvalue = urandom(8)\n"]
)
def test_lab1_refuses_a_star_import(source: str, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _hits(source) == [(1, "LAB-1")]
    monkeypatch.setattr(lab_static, "_star_import", lambda _node: False)
    assert _hits(source) == []


@pytest.mark.parametrize(
    "source",
    [
        "import os\nvalue = getattr(os, 'urandom')(8)\n",
        "import builtins\nvalue = getattr(builtins, 'hash')(row)\n",
        "import importlib\nmodule = getattr(importlib, 'import_module')(name)\n",
        "import operator\nvalue = getattr(operator, 'pow')(2.0, 0.5)\n",
    ],
)
def test_lab1_refuses_a_banned_name_reached_by_getattr(source: str) -> None:
    assert _hits(source) == [(2, "LAB-1")]


_LISTING_HEAD: Final = "import glob\nimport os\nfrom pathlib import Path\n"


@pytest.mark.parametrize(
    "call",
    [
        "os.listdir(folder)",
        "os.scandir(folder)",
        "glob.glob(pattern)",
        "glob.iglob(pattern)",
        "folder.iterdir()",
        "folder.glob('*.json')",
        "folder.rglob('*.json')",
        "Path(folder).iterdir()",
    ],
)
def test_lab1_accepts_a_listing_only_as_the_direct_argument_of_sorted(call: str) -> None:
    assert _hits(f"{_LISTING_HEAD}names = sorted({call})") == []
    assert _hits(f"{_LISTING_HEAD}names = sorted({call}, key=str)") == []
    refused = (
        f"for entry in {call}:\n    use(entry)",
        f"names = list({call})",
        f"names = {call}\nnames = sorted(names)",
        f"names = sorted(str(entry) for entry in {call})",
        f"names = sorted([next(iter({call}))])",
        f"names = sorted(reversed(list({call})))",
    )
    assert [_hits(f"{_LISTING_HEAD}{body}") for body in refused] == [[(4, "LAB-1")]] * 6


@pytest.mark.parametrize("function", PINNED_LISTING_FUNCTIONS)
def test_lab1_each_listing_function_row_bites(
    function: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    module, member = function.rsplit(".", 1)
    head = f"from {module} import {member}\n"
    source = f"{head}for entry in {member}(folder):\n    use(entry)\n"
    assert _hits(source) == [(2, "LAB-1")]
    assert _hits(f"{head}names = sorted({member}(folder))\n") == []
    _drop(monkeypatch, "LISTING_FUNCTIONS", function)
    assert _hits(source) == []


@pytest.mark.parametrize("method", PINNED_LISTING_METHODS)
def test_lab1_each_listing_method_row_bites(method: str, monkeypatch: pytest.MonkeyPatch) -> None:
    source = f"for entry in folder.{method}():\n    use(entry)\n"
    assert _hits(source) == [(1, "LAB-1")]
    assert _hits(f"names = sorted(folder.{method}())\n") == []
    _drop(monkeypatch, "LISTING_METHODS", method)
    assert _hits(source) == []


@pytest.mark.parametrize("function", PINNED_NESTED_LISTINGS)
def test_lab1_refuses_a_walk_even_inside_sorted(
    function: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    module, member = function.rsplit(".", 1)
    head = f"from {module} import {member}\n"
    sources = (
        f"{head}names = sorted({member}(folder))\n",
        f"{head}for root, dirs, files in {member}(folder):\n    use(files)\n",
    )
    assert [_hits(source) for source in sources] == [[(2, "LAB-1")], [(2, "LAB-1")]]
    _drop(monkeypatch, "NESTED_LISTINGS", function)
    assert [_hits(source) for source in sources] == [[], []]


def test_lab1_refuses_path_walk_and_leaves_ast_walk_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    walk = "names = sorted(folder.walk())\n"
    ast_walk = "import ast\nfor node in ast.walk(tree):\n    use(node)\n"
    assert _hits(walk) == [(1, "LAB-1")]
    assert _hits(ast_walk) == []
    _drop(monkeypatch, "NOT_LISTINGS", "ast.walk")
    assert _hits(ast_walk) == [(2, "LAB-1")]
    _drop(monkeypatch, "NESTED_LISTING_METHODS", "walk")
    assert _hits(walk) == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import os\nlisting = os.listdir\n", [(2, "LAB-1")]),
        ("lister = folder.iterdir\n", [(1, "LAB-1")]),
        ("import os\nnames = sorted(map(os.listdir, folders))\n", [(2, "LAB-1")]),
    ],
)
def test_lab1_refuses_a_listing_used_other_than_as_a_direct_call(
    source: str, expected: _Hits
) -> None:
    assert _hits(source) == expected


@pytest.mark.parametrize(
    ("source", "line"),
    [
        ("for x in {1, 2}:\n    use(x)\n", 1),
        ("for x in set(rows):\n    use(x)\n", 1),
        ("for x in frozenset(rows):\n    use(x)\n", 1),
        ("async def run():\n    async for x in set(rows):\n        use(x)\n", 2),
        ("values = [x for x in {a, b}]\n", 1),
        ("values = {x: 1 for x in set(rows)}\n", 1),
        ("values = list({x for x in rows})\n", 1),
        ("values = tuple(set(rows))\n", 1),
        ("total = sum({0.1, 0.2})\n", 1),
        ("text = ','.join(set(names))\n", 1),
        ("out.extend(set(rows))\n", 1),
        ("use(*set(rows))\n", 1),
        ("values = [*{1, 2}]\n", 1),
        ("first, second = {1, 2}\n", 1),
        ("def gen():\n    yield from set(rows)\n", 2),
        ("for i, x in enumerate(set(rows)):\n    use(i)\n", 1),
        ("values = list(zip(rows, set(rows)))\n", 1),
        ("values = list(map(str, set(rows)))\n", 1),
        ("values = list(filter(None, set(rows)))\n", 1),
        ("values = iter(set(rows))\n", 1),
        ("values = bytes({1, 2})\n", 1),
        ("values = dict.fromkeys(set(rows))\n", 1),
        ("import functools\nvalue = functools.reduce(f, set(rows))\n", 2),
        ("import itertools\nvalues = itertools.chain(set(rows))\n", 2),
        ("import builtins\nvalues = builtins.list(set(rows))\n", 2),
    ],
)
def test_lab1_refuses_set_iteration_in_order(
    source: str, line: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _hits(source) == [(line, "LAB-1")]
    monkeypatch.setattr(lab_static, "_is_set", lambda *_: False)
    assert _hits(source) == []


@pytest.mark.parametrize(
    ("table", "entry", "source"),
    [
        *(
            ("SET_BUILDERS", builder, f"for x in {builder}(rows):\n    use(x)\n")
            for builder in PINNED_SET_BUILDERS
        ),
        *(
            ("ORDERED_CONSUMERS", name, f"import functools\nvalue = {name}(set(rows))\n")
            for name in PINNED_ORDERED_CONSUMERS
        ),
        *(
            ("ORDERED_MODULES", module, f"import {module}\nvalue = {module}.chain(set(rows))\n")
            for module in PINNED_ORDERED_MODULES
        ),
        *(
            ("ORDERED_METHODS", method, f"import functools\nvalue = out.{method}(set(rows))\n")
            for method in PINNED_ORDERED_METHODS
        ),
    ],
)
def test_lab1_each_set_iteration_row_bites(
    table: str, entry: str, source: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    line = 1 if table == "SET_BUILDERS" else 2
    assert _hits(source) == [(line, "LAB-1")]
    _drop(monkeypatch, table, entry)
    assert _hits(source) == []


@pytest.mark.parametrize(
    "source",
    [
        "values = sorted({b, a})\n",
        "values = sorted(set(rows))\n",
        "count = len(set(rows))\n",
        "found = row in {1, 2}\n",
        "low = min({2, 1})\n",
        "seen = set()\nseen.add(row)\n",
        "union = set(a) | set(b)\n",
        "frozen = frozenset(set(rows))\n",
        "found = any(set(rows))\n",
    ],
)
def test_lab1_leaves_order_free_set_use_alone(source: str) -> None:
    assert _hits(source) == []


# LAB-3 ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("source", "line"),
    [
        ("def psr(values):\n    return 0\n", 1),
        ("async def estimate_cost(request):\n    return None\n", 1),
        ("class SplitMix64Stream:\n    seed = 1\n", 1),
        ("def run():\n    def psr(values):\n        return 0\n    return psr\n", 2),
        ("class Report:\n    @staticmethod\n    def psr(values):\n        return 0\n", 3),
        ("class Report:\n    class SplitMix64Stream:\n        seed = 1\n", 2),
        ("psr = lambda values: 0\n", 1),
        ("psr: object = lambda values: 0\n", 1),
        ("value = (psr := lambda values: 0)\n", 1),
        ("def run():\n    psr = lambda values: 0\n    return psr\n", 2),
        ("def impl(values):\n    return 0\npsr = impl\n", 3),
        ("class Impl:\n    seed = 1\nSplitMix64Stream = Impl\n", 3),
        ("from mylib import fast\npsr = fast\n", 2),
        ("import mylib\npsr = mylib.fast\n", 2),
        ("import functools\ndef impl(values):\n    return 0\npsr = functools.partial(impl)\n", 4),
        ("import functools\npsr = functools.lru_cache(maxsize=8)(lambda values: 0)\n", 2),
        ("class Report:\n    psr = staticmethod(lambda values: 0)\n", 2),
        ("from mylib import fast as psr\n", 1),
        ("from mylib import psr\n", 1),
        ("import psr\n", 1),
        ("import mylib as estimate_cost\n", 1),
    ],
)
def test_lab3_refuses_a_second_definition_of_a_kernel_name(source: str, line: int) -> None:
    assert _hits(source) == [(line, "LAB-3")]


@pytest.mark.parametrize(
    "source",
    [
        "from trader_domain.lab_stats import psr\nvalue = psr(rows)\n",
        "from trader_domain import lab_stats\npsr = lab_stats.psr\n",
        "from trader_domain.lab_stats import psr as kernel\npsr = kernel\n",
        "import trader_domain.lab_stats as psr\n",
        (
            "import functools\nfrom trader_domain import lab_stats\n"
            "psr = functools.partial(lab_stats.psr, 2)\n"
        ),
        (
            "from trader_domain import lab_stats\n"
            "class Report:\n    psr = staticmethod(lab_stats.psr)\n"
        ),
        "def psr_report(values):\n    return 0\n",
        "class Report:\n    def psr(self):\n        return self.value\n",
        "class Report:\n    @classmethod\n    def psr(cls):\n        return cls\n",
        "class Report:\n    psr = lambda self: 0\n",
        "def run(rows):\n    psr = sum(rows)\n    return psr\n",
        "def run(psr):\n    return psr\n",
        "for psr in rows:\n    use(psr)\n",
    ],
)
def test_lab3_leaves_l0_bindings_methods_and_values_alone(source: str) -> None:
    assert _hits(source) == []


@pytest.mark.parametrize("factory", PINNED_CALLABLE_FACTORIES)
def test_lab3_each_callable_factory_row_bites(
    factory: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = f"import functools\ndef impl(values):\n    return 0\npsr = {factory}(impl)\n"
    assert _hits(source) == [(4, "LAB-3")]
    _drop(monkeypatch, "CALLABLE_FACTORIES", factory)
    assert _hits(source) == []


def test_lab3_names_come_from_the_public_module_level_definitions_only() -> None:
    sources = {
        f"{L0_ROOT}/a.py": "def psr(x):\n    return x\ndef _hidden(x):\n    return x\nLIMIT = 3\n",
        f"{L0_ROOT}/b.py": (
            "class Stream:\n    def step(self):\n        return 1\n"
            "async def fetch():\n    return 1\nclass _Private:\n    pass\n"
        ),
    }
    names = kernel_names_of(sources)
    assert names == {"psr", "Stream", "fetch"}
    assert _hits("def step():\n    return 1") == []
    assert [
        (row.line, row.rule)
        for row in scan_text(lab_scanner(names), "def fetch():\n    return 1", REPLAY)
    ] == [(1, "LAB-3")]
    assert scan_text(lab_scanner(frozenset()), "def fetch():\n    return 1", REPLAY) == []


# LAB-5 ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "source",
    [
        "import bench",
        "import bench.targets as goals",
        "from bench import daily_target",
        "from trader.config import bench",
        "from trader import bench as goals",
        "value = settings['bench.daily_target_usd']",
        "value = settings['BENCH.x']",
        "value = settings.get('bench')",
        "value = settings.get('risk.bench.daily')",
        "value = settings.bench.daily_target_usd",
        "value = settings.benchTarget",
        "value = settingsBench",
        "value = bench_target",
        "value = load(BENCH)",
        "value = BENCH_LIMIT",
        "value = 'bench_daily_target_usd'",
        "value = getattr(settings, 'bench_target')",
        "value = b'bench.daily'",
        "def run(bench):\n    return 1",
        "run(bench=1)",
        "value = f'{prefix}.bench.daily'",
        "def bench_view():\n    return 1",
        "class BenchView:\n    pass",
        "def run():\n    global bench\n    return 1",
        "try:\n    pass\nexcept ValueError as bench:\n    pass",
        "match row:\n    case {'k': bench}:\n        pass",
        "match row:\n    case Point(bench=1):\n        pass",
        "match row:\n    case [*bench]:\n        pass",
        "match row:\n    case {**bench}:\n        pass",
        "def run[bench]():\n    return 1",
        "type Bench = int",
    ],
)
def test_lab5_refuses_every_bench_import_name_and_key(source: str) -> None:
    assert _rules(source) == {"LAB-5"}


def test_lab5_reports_the_line_of_the_bench_word() -> None:
    assert _hits("value = 1\nvalue = settingsBench\nvalue = b'bench.'\n") == [
        (2, "LAB-5"),
        (3, "LAB-5"),
    ]


@pytest.mark.parametrize(
    "source",
    [
        "from trader_lab import benchmarks",
        "value = settings['benchmarks.hold']",
        "workbench = 1",
        "value = 'workbench.x'",
        "value = 'WORKBENCH'",
        "value = 'Benchmark'",
        "value = 'benches'",
        "value = b'benchmarks'",
        "class BenchmarkView:\n    pass",
        "def run():\n    '''bench.* is never read (LAB-5).'''\n    return 1",
    ],
)
def test_lab5_leaves_benchmarks_and_docstrings_alone(source: str) -> None:
    assert _hits(source) == []


# LAB-6 ------------------------------------------------------------------------------------

_HEAD_LINES: Final = (
    "import _io",
    "import bz2",
    "import codecs",
    "import functools",
    "import gzip",
    "import io",
    "import logging",
    "import logging.handlers",
    "import lzma",
    "import operator",
    "import os",
    "import shutil",
    "import sqlite3",
    "import tarfile",
    "import tempfile",
    "import zipfile",
    "from pathlib import Path",
    "import trader_lab.paths as p",
    "from trader_lab.paths import OUT",
    "import compression.bz2",
    "import compression.gzip",
    "import compression.lzma",
    "import compression.zstd",
    "import numpy as np",
)
"""``OUT`` and ``p.OUT`` are imported path constants: an imported receiver is no excuse.

``path``, ``archive`` and ``rows`` are bound nowhere: a receiver of unknown type.
"""
_HEAD: Final = "".join(f"{line}\n" for line in _HEAD_LINES)
_HEAD_FINDINGS: Final = [(12, "LAB-6"), (15, "LAB-6")]
"""The shutil and tempfile imports of the fixture head are themselves LAB-6 findings."""
_ROW: Final = 25
"""The line each WRITES row lands on, right after the head."""

WRITES: Final = (
    "open(path, 'w', encoding='utf-8')",
    "open(path, 'ab')",
    "open(path, mode='x')",
    "open(path, 'r+')",
    "open(path, mode)",
    "open(path, **options)",
    "open(*arguments)",
    "io.open(path, 'wb')",
    "io.FileIO(path, 'w')",
    "io.FileIO(path, mode='ab')",
    "_io.FileIO(path, 'w')",
    "codecs.open(path, 'w', 'utf-8')",
    "gzip.open(path, 'wt')",
    "gzip.GzipFile(path, 'wb')",
    "bz2.open(path, 'wb')",
    "bz2.BZ2File(path, 'w')",
    "lzma.open(path, 'wt')",
    "lzma.LZMAFile(path, 'w')",
    "compression.gzip.open(path, 'wb')",
    "compression.gzip.GzipFile(path, 'w')",
    "compression.bz2.open(path, 'wt')",
    "compression.bz2.BZ2File(path, 'w')",
    "compression.lzma.open(path, 'w')",
    "compression.lzma.LZMAFile(path, mode='w')",
    "compression.zstd.open(path, 'w')",
    "compression.zstd.ZstdFile(path, 'w')",
    "compression.zstd.ZstdFile(path, mode)",
    "tarfile.open(target, 'w:gz')",
    "tarfile.TarFile(path, 'w')",
    "tarfile.TarFile.open(path, 'w:xz')",
    "tarfile.TarFile.taropen(path, 'w')",
    "tarfile.TarFile.gzopen(path, 'w')",
    "tarfile.TarFile.bz2open(path, mode='w')",
    "tarfile.TarFile.xzopen(path, 'x')",
    "tarfile.TarFile.zstopen(path, 'a')",
    "zipfile.ZipFile(path).extractall(target)",
    "zipfile.ZipFile(path).extract(name, target)",
    "tarfile.open(path).extractall(target)",
    "archive.extract(member)",
    "np.save(path, rows)",
    "np.savez(path, rows=rows)",
    "np.savez_compressed(path, rows=rows)",
    "np.savetxt(path, rows)",
    "rows.tofile(path)",
    "rows.dump(path)",
    "np.memmap(path)",
    "np.memmap(path, dtype=np.float64)",
    "np.memmap(path, np.float64, 'w+')",
    "np.memmap(path, mode='readwrite')",
    "np.memmap(path, mode=mode)",
    "np.lib.format.open_memmap(path)",
    "np.lib.format.open_memmap(path, 'w+', dtype=np.float64, shape=(2,))",
    "np.load(path, mmap_mode='r+')",
    "np.load(path, 'w+')",
    "np.load(path, **options)",
    "writer = np.memmap",
    "writer = np.load",
    "zipfile.ZipFile(path, 'w')",
    "zipfile.ZipFile(path, mode='a')",
    "zipfile.ZipFile(path, 'x')",
    "zipfile.PyZipFile(path, 'w')",
    "zipfile.ZipFile(path).write(name)",
    "os.fdopen(fd, 'w')",
    "path.open('w')",
    "path.open(mode='a')",
    "path.open(**options)",
    "path.open(*arguments)",
    "Path(name).open('wb')",
    "archive.open('out.json', 'w')",
    "archive.open(name, mode='w')",
    "archive.writestr('a.txt', 'x')",
    "archive.writepy(path)",
    "path.write_text('x', encoding='utf-8')",
    "path.write_bytes(b'x')",
    "path.touch()",
    "path.mkdir(parents=True)",
    "path.unlink()",
    "path.rename(target)",
    "path.replace(target)",
    "path.copy(target)",
    "path.copy_into(target)",
    "path.move(target)",
    "path.move_into(target)",
    "os.replace(source, target)",
    "os.rename(source, target)",
    "os.remove(path)",
    "os.makedirs(path)",
    "os.open(path, os.O_WRONLY | os.O_CREAT)",
    "os.open(path, flags)",
    "os.open(path)",
    "os.open(path, *flags)",
    "os.open(path, os.O_RDONLY | extra)",
    "shutil.copyfile(source, target)",
    "tempfile.mkstemp()",
    "sqlite3.connect(path)",
    "sqlite3.Connection(path)",
    "logging.FileHandler(path)",
    "logging.handlers.RotatingFileHandler(path)",
    "logging.handlers.TimedRotatingFileHandler(path)",
    "logging.handlers.WatchedFileHandler(path)",
    "logging.basicConfig(filename=path)",
    "logging.basicConfig(**options)",
    "OUT.write_text('x', encoding='utf-8')",
    "OUT.write_bytes(b'x')",
    "OUT.mkdir()",
    "OUT.unlink()",
    "OUT.rename(target)",
    "OUT.replace(target)",
    "OUT.open('w')",
    "OUT.open(mode='ab')",
    "OUT.open(mode)",
    "OUT.parent.mkdir(parents=True)",
    "p.OUT.write_bytes(b'')",
    "p.OUT.open('wb')",
    "p.open(target, 'w')",
    "p.open(target, mode)",
    "Path.write_text(target, 'x')",
    "getattr(path, 'write_text')('x')",
    "getattr(path, 'replace')(target)",
    "getattr(OUT, 'open')('w')",
    "getattr(path, 'open')('w')",
    "getattr(OUT, 'open')",
    "getattr(path, 'mkdir')",
    "getattr(os, 'remove')(path)",
    "getattr(io, 'FileIO')(path, 'w')",
    "getattr(np, 'memmap')(path, mode='r')",
    "operator.methodcaller('write_text', 'x')(path)",
    "operator.methodcaller('open', 'w')",
    "operator.methodcaller('move', target)",
    "operator.attrgetter('parent.mkdir')(path)()",
    "operator.attrgetter('open')(OUT)",
    "operator.attrgetter('open')(path)('w')",
    "operator.attrgetter('write_text')",
    "writer = open",
    "writer = io.FileIO",
    "writer = os.open",
    "writer = os.remove",
    "writer = logging.basicConfig",
    "writer = path.write_text",
    "writer = path.replace",
    "writer = path.copy",
    "writer = path.tofile",
    "writer = Path(name).open",
    "writer = OUT.open",
    "writer = p.OUT.open",
    "writer = (OUT / 'x').open",
    "writer = Path.open",
    "writer = zipfile.ZipFile(path).open",
    "writer = OUT.move",
    "functools.partial(open, mode='w')",
)
"""Every row is one write. ``writer = path.open`` on the unbound ``path`` is no row: it has the
syntax of ``price = bar.open`` and is the stated FIELD_NAMES limit, pinned by
test_lab6_states_its_field_name_value_limit."""


def test_the_lab6_fixture_head_has_only_its_two_module_findings() -> None:
    assert _hits(_HEAD) == _HEAD_FINDINGS
    assert len(_HEAD_LINES) + 1 == _ROW


@pytest.mark.parametrize("call", WRITES)
def test_lab6_refuses_a_write_everywhere_but_the_bundle(call: str) -> None:
    source = f"{_HEAD}{call}\n"
    assert _hits(source, REPLAY) == [*_HEAD_FINDINGS, (_ROW, "LAB-6")]
    assert _hits(source, f"{LAB_ROOT}/runner.py") == [*_HEAD_FINDINGS, (_ROW, "LAB-6")]
    assert _hits(source, BUNDLE) == []


_CLEAN_HEAD: Final = (
    "import bz2\nimport codecs\nimport copy\nimport dataclasses\nimport gzip\nimport io\n"
    "import logging\nimport lzma\nimport numpy as np\nimport operator\nimport os\n"
    "import sqlite3\nimport tarfile\nimport zipfile\nimport trader_lab.paths as p\n"
    "import compression.gzip\nimport compression.zstd\n"
    "from trader_lab.paths import NAME, OUT, STAMP\n"
)


@pytest.mark.parametrize(
    "call",
    [
        "open(path, encoding='utf-8')",
        "open(path, 'rb')",
        "open(path, mode='rt')",
        "open(path, 'r', **options)",
        "io.FileIO(path)",
        "io.FileIO(path, 'rb')",
        "codecs.open(path, 'r', 'utf-8')",
        "gzip.open(path, 'rb')",
        "gzip.GzipFile(path, 'rb')",
        "bz2.BZ2File(path)",
        "lzma.LZMAFile(path, 'rb')",
        "tarfile.open(path, 'r:xz')",
        "tarfile.open(path)",
        "zipfile.ZipFile(path)",
        "zipfile.ZipFile(path, 'r')",
        "os.fdopen(fd)",
        "path.open()",
        "path.open('rb')",
        "path.read_text(encoding='utf-8')",
        "archive.open('data.txt', 'r')",
        "archive.open('data.txt')",
        "archive.read('data.txt')",
        "buffer.write('x')",
        "text.replace('a', 'b')",
        "moment.replace(tzinfo=None)",
        "row.copy()",
        "copy.copy(row)",
        "copy.replace(row)",
        "np.copy(rows)",
        "dataclasses.replace(row)",
        "dataclasses.replace(row, size=1)",
        "os.open(path, os.O_RDONLY | os.O_CLOEXEC)",
        "os.open(path, flags=os.O_RDONLY)",
        "os.path.join(path, 'x')",
        "logging.basicConfig(level=logging.INFO)",
        "logging.getLogger(name)",
        "sqlite3.Row",
        "getattr(row, 'name')",
        "operator.attrgetter('name')(row)",
        "OUT.open()",
        "OUT.open('rb')",
        "OUT.open(mode='rt')",
        "OUT.read_text(encoding='utf-8')",
        "OUT.read_bytes()",
        "p.OUT.open('r')",
        "p.open(target, 'rb')",
        "p.open('data.txt')",
        "NAME.replace('a', 'b')",
        "STAMP.replace(tzinfo=None)",
        "compression.gzip.GzipFile(path, 'rb')",
        "compression.zstd.open(path)",
        "compression.zstd.ZstdFile(path, mode='r')",
        "tarfile.TarFile.open(path, 'r:gz')",
        "tarfile.TarFile.gzopen(path)",
        "tarfile.TarFile.zstopen(path, 'r')",
        "zipfile.ZipFile(path).read(name)",
        "tarfile.open(path).extractfile(name)",
        "np.load(path)",
        "np.load(path, mmap_mode=None)",
        "np.load(path, mmap_mode='r')",
        "np.load(path, 'c')",
        "np.memmap(path, mode='r')",
        "np.memmap(path, np.float64, 'c')",
        "np.memmap(path, mode='readonly')",
        "np.lib.format.open_memmap(path, mode='copyonwrite')",
        "np.array(rows).sum()",
        "getattr(row, 'open')",
        "getattr(row, 'open')()",
        "operator.attrgetter('open')(row)",
        "operator.methodcaller('open')",
        "operator.methodcaller('replace', 'a', 'b')",
        "operator.methodcaller('write', 'x')",
        "OUT.open().read()",
    ],
)
def test_lab6_leaves_reads_and_value_copies_alone(call: str) -> None:
    assert _hits(f"{_CLEAN_HEAD}{call}\n") == []


L0_FIELD_READS: Final = (
    ("value = event.open\n", "open", 1),
    ("low = min(bar.open, bar.close)\n", "open", 1),
    ("label = LabelReference(p_ref=bar.open)\n", "open", 1),
    ("if gates.open:\n    use(gates)\n", "open", 1),
    ("codes = gates.codes if not gates.open else early\n", "open", 1),
    ("loss = stress.move\n", "move", 1),
    ("moves = {(row.coin, row.side): row.move for row in rows}\n", "move", 1),
    ("import operator\nrows = sorted(bars, key=operator.attrgetter('open'))\n", "open", 2),
    ("value = getattr(bar, 'open')\n", "open", 1),
    ("def run(self):\n    return self.bar.open\n", "open", 2),
    ("from trader_domain.candles import Candle\nvalue = Candle.open\n", "open", 2),
)
"""The read shapes of the real L0 fields: CandleData.open (replay_events.py), Candle.open,
KlineBar.open, the GateReport.open property (risk_evaluate.py reads ``gates.open``),
StressPosition.move and _Stress.move (risk_replay.py reads ``row.move``)."""


@pytest.mark.parametrize(("source", "field", "line"), L0_FIELD_READS)
def test_lab6_leaves_a_read_of_an_l0_data_field_alone(
    source: str, field: str, line: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _hits(source) == []
    assert _hits(source, f"{LAB_ROOT}/lab_venue.py") == []
    _drop(monkeypatch, "FIELD_NAMES", field)
    assert _hits(source) == [(line, "LAB-6")]


@pytest.mark.parametrize("field", PINNED_FIELD_NAMES)
def test_lab6_each_field_name_row_bites(field: str, monkeypatch: pytest.MonkeyPatch) -> None:
    head = "import operator\nfrom trader_lab.paths import OUT\n"
    legal = (
        f"{head}value = bar.{field}\n",
        f"{head}value = getattr(bar, '{field}')\n",
        f"{head}key = operator.attrgetter('{field}')\n",
    )
    refused = (
        f"{head}value = OUT.{field}\n",
        f"{head}value = getattr(OUT, '{field}')\n",
        f"{head}bar.{field}(target)\n",
    )
    assert [_hits(source) for source in legal] == [[], [], []]
    assert [_hits(source) for source in refused] == [[(3, "LAB-6")]] * 3
    _drop(monkeypatch, "FIELD_NAMES", field)
    assert [_hits(source) for source in legal] == [[(3, "LAB-6")]] * 3


@pytest.mark.parametrize(
    ("source", "line"),
    [
        ("from trader_lab.paths import OUT\nwriter = OUT.open\n", 2),
        ("import trader_lab.paths as p\nwriter = p.OUT.parent.open\n", 2),
        ("from pathlib import Path\nwriter = Path.open\n", 2),
        ("from pathlib import Path\nwriter = Path(name).open\n", 2),
        ("from pathlib import Path\nfolder = Path(name)\nwriter = folder.open\n", 3),
        (
            (
                "from pathlib import Path\nfolder: Path = Path(name)\nnested = folder\n"
                "writer = nested.open\n"
            ),
            4,
        ),
        ("from trader_lab.paths import OUT\nwriter = (OUT / 'x').open\n", 2),
        ("import zipfile\nwriter = zipfile.ZipFile(path).open\n", 2),
        ("import zipfile\nwith zipfile.ZipFile(path) as archive:\n    writer = archive.open\n", 3),
        ("from trader_lab.paths import OUT\nvalue = OUT.move\n", 2),
        ("from trader_lab.paths import OUT\nvalue = getattr(OUT, 'move')\n", 2),
        (
            (
                "import operator\nfrom trader_lab.paths import OUT\n"
                "writer = operator.attrgetter('open')(OUT)\n"
            ),
            3,
        ),
    ],
)
def test_lab6_refuses_a_field_name_taken_from_a_path_like_receiver(
    source: str, line: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _hits(source) == [(line, "LAB-6")]
    monkeypatch.setattr(lab_static, "_path_like", lambda *_: False)
    assert _hits(source) == []


@pytest.mark.parametrize("module", PINNED_PATH_MODULES)
def test_lab6_each_path_module_row_bites(module: str, monkeypatch: pytest.MonkeyPatch) -> None:
    source = f"import {module}\nwriter = {module}.Path(name).open\n"
    assert _hits(source) == [(2, "LAB-6")]
    _drop(monkeypatch, "PATH_MODULES", module)
    assert _hits(source) == []


def test_lab6_reads_a_field_of_an_l0_name_and_refuses_it_of_another_import(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    l0 = "from trader_domain.candles import Candle\nvalue = Candle.open\n"
    other = "from trader_lab.fixtures import BAR\nvalue = BAR.open\n"
    assert [_hits(l0), _hits(other)] == [[], [(2, "LAB-6")]]
    monkeypatch.setattr(lab_static, "L0_PACKAGE", "trader_domain_mutant")
    assert _hits(l0) == [(2, "LAB-6")]


@pytest.mark.parametrize(
    "source",
    [
        "def run(param):\n    writer = param.open\n    return writer\n",
        "def run(self):\n    return self.out.move\n",
    ],
)
def test_lab6_states_its_field_name_value_limit(
    source: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stated limit: a FIELD_NAMES value on a receiver of unknown type is not refused."""
    assert _hits(source) == []
    monkeypatch.setattr(lab_static, "_path_like", lambda *_: True)
    assert _hits(source) == [(2, "LAB-6")]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("value = getattr(bar, 'open')('w')\n", [(1, "LAB-6")]),
        ("value = getattr(bar, 'open')()\n", []),
        ("value = getattr(bar, 'move')(target)\n", [(1, "LAB-6")]),
        ("value = getattr(text, 'replace')('a', 'b')\n", []),
        ("import operator\nvalue = operator.attrgetter('open')(bar)('w')\n", [(2, "LAB-6")]),
        ("import operator\nvalue = operator.attrgetter('open')(bar)\n", []),
        ("import operator\nvalue = operator.attrgetter('open', 'close')(bar)\n", []),
        ("import operator\nvalue = operator.methodcaller('open', mode='a')\n", [(2, "LAB-6")]),
        ("import operator\nvalue = operator.methodcaller('open')\n", []),
        ("import operator\nvalue = operator.methodcaller('replace', target)\n", [(2, "LAB-6")]),
        ("import operator\nvalue = operator.methodcaller('replace', 'a', 'b')\n", []),
        ("import operator\nvalue = operator.methodcaller('extractall', target)\n", [(2, "LAB-6")]),
    ],
)
def test_lab6_judges_a_name_lookup_called_in_place_like_the_call(
    source: str, expected: _Hits, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _hits(source) == expected
    detail = None if expected else ".x() (mutant)"
    monkeypatch.setattr(lab_static, "_called_method", lambda *_: detail)
    assert _hits(source) != expected


@pytest.mark.parametrize("module", PINNED_WRITE_MODULES)
def test_lab6_each_write_module_row_bites(module: str, monkeypatch: pytest.MonkeyPatch) -> None:
    sources = (
        (f"import {module}\n", [(1, "LAB-6")]),
        (f"import {module}\nvalue = {module}.anything(path)\n", [(1, "LAB-6"), (2, "LAB-6")]),
        (f"from {module} import anything as alias\nalias(path)\n", [(1, "LAB-6"), (2, "LAB-6")]),
    )
    assert [_hits(source) for source, _ in sources] == [expected for _, expected in sources]
    _drop(monkeypatch, "WRITE_MODULES", module)
    assert [_hits(source) for source, _ in sources] == [[], [], []]


@pytest.mark.parametrize("writer", PINNED_ALWAYS_WRITERS)
def test_lab6_each_always_writer_row_bites(writer: str, monkeypatch: pytest.MonkeyPatch) -> None:
    module, member = writer.rsplit(".", 1)
    sources = (
        f"from {module} import {member}\n{member}(path)\n",
        f"from {module} import {member}\nwriter = {member}\n",
    )
    assert [_hits(source) for source in sources] == [[(2, "LAB-6")], [(2, "LAB-6")]]
    _drop(monkeypatch, "ALWAYS_WRITERS", writer)
    assert [_hits(source) for source in sources] == [[], []]


def test_lab6_refuses_a_subclass_of_a_file_handler() -> None:
    assert _hits("import logging\nclass Handler(logging.FileHandler):\n    pass\n") == [
        (2, "LAB-6")
    ]


@pytest.mark.parametrize("opener", PINNED_MODE_OPENERS)
def test_lab6_each_mode_opener_row_bites(opener: str, monkeypatch: pytest.MonkeyPatch) -> None:
    if "." in opener:
        module, member = opener.rsplit(".", 1)
        head = f"from {module} import {member}\n"
    else:
        head, member = "import builtins\n", opener
    write, read, bare = (
        f"{head}{member}(path, 'w')\n",
        f"{head}{member}(path)\n",
        f"{head}writer = {member}\n",
    )
    assert [_hits(write), _hits(read), _hits(bare)] == [[(2, "LAB-6")], [], [(2, "LAB-6")]]
    _drop(monkeypatch, "MODE_OPENERS", opener)
    assert [_hits(write), _hits(bare)] == [[], []]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import zipfile\narchive = zipfile.ZipFile(path)\narchive.write(name)\n", [(3, "LAB-6")]),
        (
            "import zipfile\nwith zipfile.ZipFile(path) as archive:\n    archive.write(name)\n",
            [(3, "LAB-6")],
        ),
        (
            "import zipfile\narchive: object = zipfile.ZipFile(path)\narchive.write(name)\n",
            [(3, "LAB-6")],
        ),
        (
            (
                "import zipfile\nwith zipfile.ZipFile(path, 'w') as archive:\n"
                "    archive.writestr('a.txt', 'x')\n"
            ),
            [(2, "LAB-6"), (3, "LAB-6")],
        ),
        ("import io\nbuffer = io.StringIO()\nbuffer.write('x')\n", []),
    ],
)
def test_lab6_judges_write_on_a_zip_bound_in_the_module(source: str, expected: _Hits) -> None:
    assert _hits(source) == expected


@pytest.mark.parametrize("constructor", PINNED_ZIP_CONSTRUCTORS)
def test_lab6_each_zip_constructor_row_bites(
    constructor: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    module, member = constructor.rsplit(".", 1)
    source = f"from {module} import {member}\narchive = {member}(path)\narchive.write(name)\n"
    assert _hits(source) == [(3, "LAB-6")]
    _drop(monkeypatch, "ZIP_CONSTRUCTORS", constructor)
    assert _hits(source) == []


@pytest.mark.parametrize(
    ("table", "method"),
    [
        *(("WRITE_METHODS", method) for method in PINNED_WRITE_METHODS),
        *(("TARGET_METHODS", method) for method in PINNED_TARGET_METHODS),
    ],
)
def test_lab6_each_write_method_row_bites(
    table: str, method: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Called on any receiver; as a value on any receiver, a FIELD_NAMES row on a path."""
    owner = "OUT" if method in PINNED_FIELD_NAMES else "path"
    head = "import operator\nfrom trader_lab.paths import OUT\n"
    sources = (
        f"{head}path.{method}(target)\n",
        f"{head}writer = {owner}.{method}\n",
        f"{head}getattr(path, '{method}')(target)\n",
        f"{head}writer = getattr({owner}, '{method}')\n",
        f"{head}operator.methodcaller('{method}', target)\n",
    )
    assert [_hits(source) for source in sources] == [[(3, "LAB-6")]] * 5
    _drop(monkeypatch, table, method)
    assert [_hits(source) for source in sources] == [[]] * 5


@pytest.mark.parametrize("opener", PINNED_MEMMAP_OPENERS)
def test_lab6_each_memmap_opener_row_bites(opener: str, monkeypatch: pytest.MonkeyPatch) -> None:
    position, keyword, default = PINNED_MEMMAP_OPENERS[opener]
    module, member = opener.rsplit(".", 1)
    head = f"from {module} import {member}\n"
    before = "path, " + "kind, " * (position - 1)
    write = (f"{head}{member}({before}'w+')\n", f"{head}{member}(path, {keyword}='r+')\n")
    read = (f"{head}{member}({before}'r')\n", f"{head}{member}(path, {keyword}='c')\n")
    bare, absent = f"{head}writer = {member}\n", f"{head}{member}(path)\n"
    assert [_hits(source) for source in (*write, bare)] == [[(2, "LAB-6")]] * 3
    assert [_hits(source) for source in read] == [[], []]
    assert _hits(absent) == ([] if default is None else [(2, "LAB-6")])
    _drop_memmap(monkeypatch, opener)
    assert [_hits(source) for source in (*write, bare, absent)] == [[]] * 4


@pytest.mark.parametrize("mode", PINNED_MEMMAP_READ_MODES)
def test_lab6_each_memmap_read_mode_row_bites(mode: str, monkeypatch: pytest.MonkeyPatch) -> None:
    sources = (
        f"import numpy as np\nnp.memmap(path, mode='{mode}')\n",
        f"import numpy as np\nnp.load(path, mmap_mode='{mode}')\n",
    )
    assert [_hits(source) for source in sources] == [[], []]
    _drop(monkeypatch, "MEMMAP_READ_MODES", mode)
    assert [_hits(source) for source in sources] == [[(2, "LAB-6")]] * 2


@pytest.mark.parametrize(
    "source",
    [
        "from compression.zstd import open\nopen(path, 'w')\n",
        "from compression.zstd import open as zopen\nzopen(path, mode='wb')\n",
        "from compression.gzip import GzipFile\nGzipFile(path, 'a')\n",
        "from tarfile import TarFile\nTarFile.zstopen(path, 'w')\n",
        "from numpy import memmap\nmemmap(path, kind, mode='w+')\n",
        "import numpy\nnumpy.lib.format.open_memmap(path, 'r+')\n",
    ],
)
def test_lab6_refuses_a_writer_reached_through_a_from_import(source: str) -> None:
    assert _hits(source) == [(2, "LAB-6")]


def test_lab6_refuses_json_dump_with_the_dump_row_and_leaves_dumps_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ndarray.dump takes a path; json.dump shares the name and writes a file object."""
    dump, dumps = "import json\njson.dump(row, handle)\n", "import json\ntext = json.dumps(row)\n"
    assert [_hits(dump), _hits(dumps)] == [[(2, "LAB-6")], []]
    _drop(monkeypatch, "WRITE_METHODS", "dump")
    assert _hits(dump) == []


@pytest.mark.parametrize(
    ("table", "name"),
    [
        *(("VALUE_REPLACES", name) for name in PINNED_VALUE_REPLACES),
        *(("VALUE_COPIES", name) for name in PINNED_VALUE_COPIES),
    ],
)
def test_lab6_each_value_copy_row_bites(
    table: str, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = f"import {name.split('.', maxsplit=1)[0]}\nvalue = {name}(row)\n"
    assert _hits(source) == []
    _drop(monkeypatch, table, name)
    assert _hits(source) == [(2, "LAB-6")]


@pytest.mark.parametrize("flag", PINNED_OS_READ_FLAGS)
def test_lab6_each_os_read_flag_row_bites(flag: str, monkeypatch: pytest.MonkeyPatch) -> None:
    source = f"import os\nfd = os.open(path, os.O_RDONLY | os.{flag})\n"
    assert _hits(source) == []
    _drop(monkeypatch, "OS_READ_FLAGS", flag)
    assert _hits(source) == [(2, "LAB-6")]


@pytest.mark.parametrize("getter", PINNED_NAME_GETTERS)
def test_lab6_each_name_getter_row_bites(getter: str, monkeypatch: pytest.MonkeyPatch) -> None:
    source = f"import operator\nwriter = {getter}('write_text')\n"
    assert _hits(source) == [(2, "LAB-6")]
    _drop(monkeypatch, "NAME_GETTERS", getter)
    assert _hits(source) == []


def test_lab6_allows_exactly_the_bundle_module() -> None:
    assert frozenset({BUNDLE}) == WRITE_HOMES
    source = "path.write_text('x', encoding='utf-8')\n"
    for label in (f"{LAB_ROOT}/bundles.py", f"{LAB_ROOT}/sub/bundle.py", "src/trader/bundle.py"):
        assert _hits(source, label) == [(1, "LAB-6")]


def test_the_bundle_is_exempt_from_lab6_alone() -> None:
    source = "import random\ndef psr():\n    return 1\nvalue = cfg['bench.x']\nopen(p, 'w')\n"
    assert _hits(source, BUNDLE) == [(1, "LAB-1"), (2, "LAB-3"), (4, "LAB-5")]
    assert _hits(source, REPLAY) == [(1, "LAB-1"), (2, "LAB-3"), (4, "LAB-5"), (5, "LAB-6")]


# Guard mutants ------------------------------------------------------------------------------

_R1_BENCH: Final = re.compile(r"(?<![A-Za-z0-9_])bench(?![A-Za-z0-9_])", re.IGNORECASE)
_ORIGINAL_ALLOW_LISTED: Final = lab_static._allow_listed
_ORIGINAL_JUDGE_OPENER: Final = lab_static._judge_opener
_ORIGINAL_JUDGE_MODE: Final = lab_static._judge_mode


def _r1_is_bench(text: str) -> bool:
    """The r1 string test: 'bench' between non-word characters only."""
    return bool(_R1_BENCH.search(text))


def _r4b_method_value(attr: str, *_: object) -> str | None:
    """The r4b value test: every write-method name refused on any receiver, data fields too."""
    return (
        f".{attr} used other than as a direct call" if attr in lab_static._method_names() else None
    )


def _r1_sorted_anywhere(
    call: ast.Call, parents: dict[ast.AST, ast.AST], resolver: Resolver
) -> bool:
    """The r1 listing test: an argument of ``sorted(...)`` at any depth."""
    child: ast.AST = call
    while (parent := parents.get(child)) is not None:
        if isinstance(parent, ast.stmt):
            return False
        if (
            isinstance(parent, ast.Call)
            and child is not parent.func
            and resolver.qualified(parent.func) in {"sorted", "builtins.sorted"}
        ):
            return True
        child = parent
    return False


MUTANTS: Final[tuple[tuple[str, Callable[..., object], str, _Hits], ...]] = (
    ("_literal_power", lambda _node: True, "value = 2.0 ** 0.5\n", [(1, "LAB-1")]),
    ("_literal_power", lambda _node: False, "value = 10 ** 8\n", []),
    ("_star_import", lambda _node: False, "from math import *\n", [(1, "LAB-1")]),
    ("_banned_builtin", lambda _name: None, "value = hash(row)\n", [(1, "LAB-1")]),
    (
        "_allow_listed",
        lambda name, **_: _ORIGINAL_ALLOW_LISTED(name, as_value=False),
        "import math\nm = math\n",
        [(2, "LAB-1")],
    ),
    ("_lookup_name", lambda *_: None, "import os\nv = getattr(os, 'urandom')(8)\n", [(2, "LAB-1")]),
    (
        "_sorted_directly",
        _r1_sorted_anywhere,
        "import os\nnames = sorted([next(iter(os.listdir(folder)))])\n",
        [(2, "LAB-1")],
    ),
    ("_is_set", lambda *_: False, "for x in {1, 2}:\n    use(x)\n", [(1, "LAB-1")]),
    (
        "_iterated",
        lambda node, _resolver: [node.iter] if isinstance(node, ast.For) else [],
        "values = [x for x in {1, 2}]\n",
        [(1, "LAB-1")],
    ),
    ("_is_method", lambda *_: False, "class Report:\n    def psr(self):\n        return 0\n", []),
    (
        "_builds_callable",
        lambda value, _scope: isinstance(value, ast.Lambda),
        "def impl(values):\n    return 0\npsr = impl\n",
        [(3, "LAB-3")],
    ),
    ("_kernel_imports", lambda *_: [], "from mylib import fast as psr\n", [(1, "LAB-3")]),
    ("_is_bench", _r1_is_bench, "value = settingsBench\n", [(1, "LAB-5")]),
    (
        "_texts",
        lambda node: [value for _, value in ast.iter_fields(node) if isinstance(value, str)],
        "def run():\n    global bench\n    return 1\n",
        [(2, "LAB-5")],
    ),
    (
        "_constant_text",
        lambda node: node.value if isinstance(node.value, str) else None,
        "value = b'bench.daily'\n",
        [(1, "LAB-5")],
    ),
    (
        "_docstrings",
        lambda _tree: set(),
        "def run():\n    '''bench.* is never read (LAB-5).'''\n    return 1\n",
        [],
    ),
    (
        "_judge_opener",
        lambda name, call: None if call is None else _ORIGINAL_JUDGE_OPENER(name, call),
        "writer = open\n",
        [(1, "LAB-6")],
    ),
    ("_hides_mode", lambda *_: False, "open(path, **options)\n", [(1, "LAB-6")]),
    (
        "_ambiguous_open",
        lambda call: _ORIGINAL_JUDGE_MODE(call, 0),
        "archive.open('out.json', 'w')\n",
        [(1, "LAB-6")],
    ),
    (
        "_os_open_writes",
        lambda _call: False,
        "import os\nos.open(path, os.O_WRONLY)\n",
        [(2, "LAB-6")],
    ),
    (
        "_basic_config_writes",
        lambda _call: None,
        "import logging\nlogging.basicConfig(filename=path)\n",
        [(2, "LAB-6")],
    ),
    ("_copy_or_replace", lambda *_: None, "path.replace(target)\n", [(1, "LAB-6")]),
    (
        "_zip_receiver",
        lambda *_: False,
        "import zipfile\nzipfile.ZipFile(path).write(name)\n",
        [(2, "LAB-6")],
    ),
    ("_write_lookup", lambda *_: None, "getattr(path, 'write_text')('x')\n", [(1, "LAB-6")]),
    (
        "_method_value",
        _r4b_method_value,
        "low = min(bar.open, bar.close)\nloss = stress.move\n",
        [],
    ),
    ("_method_value", lambda *_: None, "writer = path.write_text\n", [(1, "LAB-6")]),
    ("_called_method", lambda *_: None, "path.write_text('x')\n", [(1, "LAB-6")]),
    ("_path_like", lambda *_: True, "value = event.open\n", []),
    (
        "_path_like",
        lambda *_: False,
        "from trader_lab.paths import OUT\nwriter = OUT.open\n",
        [(2, "LAB-6")],
    ),
    (
        "_path_names",
        lambda *_: frozenset(),
        "from pathlib import Path\nfolder = Path(name)\nwriter = folder.open\n",
        [(3, "LAB-6")],
    ),
    (
        "_path_call",
        lambda *_: False,
        "from pathlib import Path\nwriter = Path(name).open\n",
        [(2, "LAB-6")],
    ),
    (
        "_base",
        lambda node: node,
        "import trader_lab.paths as p\nwriter = p.OUT.parent.open\n",
        [(2, "LAB-6")],
    ),
    ("_judge_memmap", lambda *_: None, "import numpy as np\nnp.memmap(path)\n", [(2, "LAB-6")]),
    ("_hides_mode", lambda *_: False, "import numpy as np\nnp.load(path, **kw)\n", [(2, "LAB-6")]),
    ("_getattr_write", lambda *_: None, "value = getattr(bar, 'open')('w')\n", [(1, "LAB-6")]),
    (
        "_attr_getter_write",
        lambda *_: None,
        "import operator\nwriter = operator.attrgetter('parent.mkdir')\n",
        [(2, "LAB-6")],
    ),
    (
        "_method_caller_write",
        lambda *_: None,
        "import operator\nwriter = operator.methodcaller('open', 'w')\n",
        [(2, "LAB-6")],
    ),
    (
        "_applied_receiver",
        lambda *_: None,
        (
            "import operator\nfrom trader_lab.paths import OUT\n"
            "writer = operator.attrgetter('open')(OUT)\n"
        ),
        [(3, "LAB-6")],
    ),
)


@pytest.mark.parametrize(("guard", "mutant", "source", "expected"), MUTANTS)
def test_each_guard_has_a_mutant_that_turns_its_control_red(
    guard: str,
    mutant: Callable[..., object],
    source: str,
    expected: _Hits,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _hits(source) == expected
    monkeypatch.setattr(lab_static, guard, mutant)
    assert _hits(source) != expected


# The actual tree ------------------------------------------------------------------------------


def _l0_sources() -> dict[str, str]:
    return {
        label_of(path): path.read_text(encoding="utf-8")
        for path in python_files(L0_ROOT)
        if path.parent.name == "trader_domain"
    }


def test_actual_l0_kernel_names_are_collected_and_not_empty() -> None:
    sources = _l0_sources()
    names = kernel_names_of(sources)
    for module in ("lab_stats", "lab_splits", "lab_rng", "cost_model", "latency_model"):
        assert f"{L0_ROOT}/{module}.py" in sources
    assert {
        "psr",
        "dsr",
        "pbo_cscv",
        "walk_forward_windows",
        "cpcv_splits",
        "estimate_cost",
        "matching_delay",
        "sample_latency",
        "SplitMix64Stream",
    } <= names
    # The generic names behind the LAB-3 method decision of the rules module docstring.
    assert {"evaluate", "decode", "rank", "mean", "encode", "to_record", "from_record"} <= names
    assert not any(name.startswith("_") for name in names)
    for name in ("psr", "estimate_cost", "SplitMix64Stream"):
        found = scan_text(lab_scanner(names), f"def {name}():\n    return 1", REPLAY)
        assert [(row.line, row.rule) for row in found] == [(1, "LAB-3")]


def _member_names(item: ast.stmt) -> list[str]:
    """The data members one class-body statement declares: field, attribute, property, slot."""
    if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
        return [item.target.id]
    if isinstance(item, ast.Assign):
        names = [target.id for target in item.targets if isinstance(target, ast.Name)]
        if "__slots__" not in names:
            return names
        slots = [
            text
            for node in ast.walk(item.value)
            if isinstance(node, ast.expr) and (text := lab_static._literal(node)) is not None
        ]
        return [*names, *slots]
    if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
        decorators = [ast.unparse(decorator) for decorator in item.decorator_list]
        return [item.name] if any(text.endswith("property") for text in decorators) else []
    return []


def _write_named_members(sources: Mapping[str, str]) -> dict[str, list[str]]:
    """Every class data member of ``sources`` named like a LAB-6 method, with where it is."""
    methods = lab_static._method_names()
    found: dict[str, list[str]] = {}
    for label in sorted(sources):
        for node in ast.walk(ast.parse(sources[label], filename=label)):
            if not isinstance(node, ast.ClassDef):
                continue
            for item in node.body:
                for name in (name for name in _member_names(item) if name in methods):
                    found.setdefault(name, []).append(f"{label}:{item.lineno} {node.name}")
    return found


def test_the_member_census_finds_fields_attributes_properties_and_slots_only() -> None:
    source = (
        "class Bar:\n"
        "    open: int\n"
        "    touch = 1\n"
        "    __slots__ = ('copy', 'weight')\n"
        "    @property\n"
        "    def move(self) -> int:\n"
        "        return 1\n"
        "    def rename(self) -> None:\n"
        "        return None\n"
    )
    assert _write_named_members({"x.py": source}) == {
        "open": ["x.py:2 Bar"],
        "touch": ["x.py:3 Bar"],
        "copy": ["x.py:4 Bar"],
        "move": ["x.py:6 Bar"],
    }


def test_actual_l0_data_members_named_like_a_write_method_are_the_field_names() -> None:
    """FIELD_NAMES is the measured census: a new L0 field named like a write method shows here."""
    members = _write_named_members(_l0_sources())
    assert frozenset(members) == lab_static.FIELD_NAMES, members
    assert f"{L0_ROOT}/replay_events.py" in {row.split(":")[0] for row in members["open"]}
    assert f"{L0_ROOT}/risk_stats.py" in {row.split(":")[0] for row in members["move"]}


def test_actual_lab_tree_obeys_the_lab_rules_after_the_breaking_fixtures() -> None:
    files = python_files(LAB_ROOT)
    assert f"{LAB_ROOT}/__init__.py" in {label_of(path) for path in files}
    findings = scan_files(lab_scanner(kernel_names_of(_l0_sources())), files)
    assert findings == [], "\n".join(row.render() for row in findings)
