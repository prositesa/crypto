"""BT0: the LAB-1, LAB-3, LAB-5 and LAB-6 fixtures bite before the actual lab tree is scanned.

Every control runs the real rule on a concrete source string and compares the findings it
actually returns. The fixtures are strings: nothing here writes a file, opens account
material or changes the source policy being inspected.
"""

from typing import Final

import pytest

from tests.architecture.rules.lab_static import (
    L0_ROOT,
    LAB_ROOT,
    WRITE_HOMES,
    kernel_names_of,
    lab_scanner,
)
from tests.architecture.rules.sources import label_of, python_files, scan_files, scan_text

REPLAY: Final = f"{LAB_ROOT}/replay.py"
BUNDLE: Final = f"{LAB_ROOT}/bundle.py"
KERNELS: Final = frozenset({"psr", "estimate_cost", "SplitMix64Stream"})
"""The kernel names of the fixtures; the real set is collected from the tree below."""

CLEAN: Final = (
    '"""A clean lab module: bench.* is never read here (a docstring is not a read)."""\n'
    "import math\n"
    "from decimal import Decimal\n"
    "from pathlib import Path\n"
    "from trader_domain.lab_stats import psr\n"
    "def chunk_names(folder: Path) -> list[str]:\n"
    "    return sorted(path.name for path in folder.iterdir())\n"
    "def score(values: list[float], text: str) -> float:\n"
    "    with open(text.replace('a', 'b'), encoding='utf-8') as handle:\n"
    "        handle.read()\n"
    "    return math.sqrt(math.fsum(values)) + float(Decimal(2).ln())\n"
    "class Benchmarks:\n"
    "    def evaluate(self, row: object) -> object:\n"
    "        return psr(row)\n"
)


def _hits(source: str, label: str = REPLAY) -> list[tuple[int, str]]:
    """(line, rule) of every finding the real scanner returns for ``source``."""
    return [(row.line, row.rule) for row in scan_text(lab_scanner(KERNELS), source, label)]


def _rules(source: str, label: str = REPLAY) -> set[str]:
    return {rule for _, rule in _hits(source, label)}


def test_the_clean_module_has_no_finding_under_any_rule() -> None:
    assert _hits(CLEAN) == []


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
        "import importlib\nimportlib.import_module('random')",
        "import importlib as loader\nloader.import_module(name)",
        "__import__('uuid')",
    ],
)
def test_lab1_refuses_every_banned_module_form(source: str) -> None:
    assert _rules(source) == {"LAB-1"}


@pytest.mark.parametrize(
    "source",
    [
        "key = hash(row)",
        "key = id(row)",
        "rows.sort(key=id)",
        "make = hash\nmake(row)",
        "import builtins\nbuiltins.hash(row)",
        "key = row.__hash__()",
        "import math\nmath.exp(1.0)",
        "import math as m\nm.log(2.0)",
        "from math import pow as power\npower(2.0, 3.0)",
        "import math\nmath.erf(0.5)",
        "import math\nmath.log1p(0.5)",
        "import statistics\nstatistics.NormalDist()",
        "from statistics import NormalDist",
        "import os\nos.urandom(8)",
    ],
)
def test_lab1_refuses_every_banned_call_and_alias(source: str) -> None:
    assert _rules(source) == {"LAB-1"}


@pytest.mark.parametrize(
    "call",
    [
        "os.listdir(folder)",
        "os.scandir(folder)",
        "os.walk(folder)",
        "glob.glob(pattern)",
        "folder.iterdir()",
        "folder.glob('*.json')",
        "folder.rglob('*.json')",
        "Path(folder).iterdir()",
    ],
)
def test_lab1_accepts_a_listing_only_inside_sorted(call: str) -> None:
    head = "import glob\nimport os\nfrom pathlib import Path\n"
    assert _hits(f"{head}for entry in {call}:\n    use(entry)") == [(4, "LAB-1")]
    assert _hits(f"{head}names = list({call})") == [(4, "LAB-1")]
    assert _hits(f"{head}names = {call}\nnames = sorted(names)") == [(4, "LAB-1")]
    assert _hits(f"{head}names = sorted({call})") == []
    assert _hits(f"{head}names = sorted(str(entry) for entry in {call})") == []


def test_lab1_reports_each_banned_use_at_its_own_line() -> None:
    source = "import math\nx = math.sqrt(2.0)\ny = math.exp(x)\nz = hash(y)\n"
    assert _hits(source) == [(3, "LAB-1"), (4, "LAB-1")]


@pytest.mark.parametrize(
    "source",
    [
        "def psr(values):\n    return 0",
        "async def estimate_cost(request):\n    return None",
        "class SplitMix64Stream:\n    seed = 1",
        "def run():\n    def psr(values):\n        return 0\n    return psr",
        "class Report:\n    @staticmethod\n    def psr(values):\n        return 0",
        "class Report:\n    class SplitMix64Stream:\n        seed = 1",
        "psr = lambda values: 0",
    ],
)
def test_lab3_refuses_a_second_definition_of_a_kernel_name(source: str) -> None:
    assert _rules(source) == {"LAB-3"}


@pytest.mark.parametrize(
    "source",
    [
        "from trader_domain.lab_stats import psr\nvalue = psr(rows)",
        "from trader_domain import lab_stats\npsr = lab_stats.psr",
        "def psr_report(values):\n    return 0",
        "class Report:\n    def psr(self):\n        return self.value",
        "class Report:\n    @classmethod\n    def psr(cls):\n        return cls",
    ],
)
def test_lab3_leaves_imports_other_names_and_methods_alone(source: str) -> None:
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


@pytest.mark.parametrize(
    "source",
    [
        "import bench",
        "import bench.targets as goals",
        "from bench import daily_target",
        "from trader.config import bench",
        "from trader import bench as goals",
        "value = settings['bench.daily_target_usd']",
        "value = settings.get('bench')",
        "value = settings.get('risk.bench.daily')",
        "value = settings.bench.daily_target_usd",
        "value = bench_target",
        "value = load(BENCH)",
        "def run(bench):\n    return 1",
        "run(bench=1)",
        "value = f'{prefix}.bench.daily'",
        "def bench_view():\n    return 1",
    ],
)
def test_lab5_refuses_every_bench_import_name_and_key(source: str) -> None:
    assert _rules(source) == {"LAB-5"}


@pytest.mark.parametrize(
    "source",
    [
        "from trader_lab import benchmarks",
        "value = settings['benchmarks.hold']",
        "workbench = 1",
        "value = 'workbench.x'",
        "def run():\n    '''bench.* is never read (LAB-5).'''\n    return 1",
    ],
)
def test_lab5_leaves_benchmarks_and_docstrings_alone(source: str) -> None:
    assert _hits(source) == []


WRITES: Final = (
    "open(path, 'w', encoding='utf-8')",
    "open(path, 'ab')",
    "open(path, mode='x')",
    "open(path, 'r+')",
    "open(path, mode)",
    "io.open(path, 'wb')",
    "gzip.open(path, 'wt')",
    "path.open('w')",
    "path.open(mode='a')",
    "Path(name).open('wb')",
    "path.write_text('x', encoding='utf-8')",
    "path.write_bytes(b'x')",
    "path.touch()",
    "path.mkdir(parents=True)",
    "path.unlink()",
    "path.rename(target)",
    "path.replace(target)",
    "os.replace(source, target)",
    "os.rename(source, target)",
    "os.remove(path)",
    "os.makedirs(path)",
    "os.open(path, os.O_WRONLY | os.O_CREAT)",
    "os.open(path, flags)",
    "shutil.copyfile(source, target)",
    "tempfile.mkstemp()",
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
    "tarfile.open(target, 'w:gz')",
)
_HEAD: Final = (
    "import gzip\nimport io\nimport os\nimport shutil\nimport tempfile\nfrom pathlib import Path\n"
    "import tarfile\nimport trader_lab.paths as p\nfrom trader_lab.paths import OUT\n"
)
"""``OUT`` and ``p.OUT`` are imported path constants: an imported receiver is no excuse."""
_HEAD_FINDINGS: Final = [(4, "LAB-6"), (5, "LAB-6")]
"""The shutil and tempfile imports of the fixture head are themselves LAB-6 findings."""


@pytest.mark.parametrize("call", WRITES)
def test_lab6_refuses_a_write_everywhere_but_the_bundle(call: str) -> None:
    source = f"{_HEAD}{call}\n"
    assert _hits(source, REPLAY) == [*_HEAD_FINDINGS, (10, "LAB-6")]
    assert _hits(source, f"{LAB_ROOT}/runner.py") == [*_HEAD_FINDINGS, (10, "LAB-6")]
    assert _hits(source, BUNDLE) == []


@pytest.mark.parametrize(
    "call",
    [
        "open(path, encoding='utf-8')",
        "open(path, 'rb')",
        "open(path, mode='rt')",
        "path.open()",
        "path.open('rb')",
        "gzip.open(path, 'rb')",
        "path.read_text(encoding='utf-8')",
        "text.replace('a', 'b')",
        "moment.replace(tzinfo=None)",
        "os.open(path, os.O_RDONLY | os.O_CLOEXEC)",
        "os.path.join(path, 'x')",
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
        "dataclasses.replace(row)",
        "tarfile.open(path, 'r:xz')",
        "tarfile.open(path)",
    ],
)
def test_lab6_leaves_reads_and_string_replace_alone(call: str) -> None:
    head = (
        "import dataclasses\nimport gzip\nimport os\nimport tarfile\nimport trader_lab.paths as p\n"
        "from trader_lab.paths import NAME, OUT, STAMP\n"
    )
    assert _hits(f"{head}{call}\n") == []


def test_lab6_allows_exactly_the_bundle_module() -> None:
    assert frozenset({BUNDLE}) == WRITE_HOMES
    source = "path.write_text('x', encoding='utf-8')\n"
    for label in (f"{LAB_ROOT}/bundles.py", f"{LAB_ROOT}/sub/bundle.py", "src/trader/bundle.py"):
        assert _hits(source, label) == [(1, "LAB-6")]


def test_the_bundle_is_exempt_from_lab6_alone() -> None:
    source = "import random\ndef psr():\n    return 1\nvalue = cfg['bench.x']\nopen(p, 'w')\n"
    assert _hits(source, BUNDLE) == [(1, "LAB-1"), (2, "LAB-3"), (4, "LAB-5")]
    assert _hits(source, REPLAY) == [(1, "LAB-1"), (2, "LAB-3"), (4, "LAB-5"), (5, "LAB-6")]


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
    assert not any(name.startswith("_") for name in names)
    for name in ("psr", "estimate_cost", "SplitMix64Stream"):
        found = scan_text(lab_scanner(names), f"def {name}():\n    return 1", REPLAY)
        assert [(row.line, row.rule) for row in found] == [(1, "LAB-3")]


def test_actual_lab_tree_obeys_the_lab_rules_after_the_breaking_fixtures() -> None:
    files = python_files(LAB_ROOT)
    assert f"{LAB_ROOT}/__init__.py" in {label_of(path) for path in files}
    findings = scan_files(lab_scanner(kernel_names_of(_l0_sources())), files)
    assert findings == [], "\n".join(row.render() for row in findings)
