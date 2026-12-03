"""Direct BT0 rule fixtures and the actual lab-tree check.

The approved simplification removes row pins, member censuses and guard-removal mutants.
These examples exercise prohibited source alongside the read-only forms the lab needs.
The existing architecture controls retain grant-widening and no-network/DB protection.
"""

from typing import Final

import pytest

from tests.architecture.rules.lab_static import L0_ROOT, LAB_ROOT, kernel_names_of, lab_scanner
from tests.architecture.rules.sources import label_of, python_files, scan_files, scan_text

REPLAY: Final = f"{LAB_ROOT}/replay.py"
BUNDLE: Final = f"{LAB_ROOT}/bundle.py"
KERNELS: Final = frozenset({"psr", "estimate_cost", "SplitMix64Stream"})


def _rules(source: str, label: str = REPLAY) -> set[str]:
    return {row.rule for row in scan_text(lab_scanner(KERNELS), source, label)}


@pytest.mark.parametrize(
    "source",
    [
        "import random\nvalue = random.random()",
        "from secrets import token_hex\nvalue = token_hex()",
        "import uuid\nvalue = uuid.uuid4()",
        "import numpy as np\nvalue = np.array([1])",
        "value = hash('key') + id(object())",
        "import math\nvalue = math.exp(1) + math.log(2) + math.pow(2, 3) + math.erf(1)",
        "from math import log as logarithm\nvalue = logarithm(2)",
        "from statistics import NormalDist\nvalue = NormalDist()",
        "value = 2.0 ** 3",
        "value = base ** exponent",
        "import importlib\nmodule = importlib.import_module(name)",
        "module = __import__('socket')",
        "value = eval(source)\nexec(source)",
        "import os\nvalues = os.listdir(folder)",
        "values = list(folder.iterdir())",
        "import os\nvalues = sorted(os.walk(folder))",
        "for value in {1, 2}:\n    output.append(value)",
        "values = tuple(set(items))",
        "value = f'{ {1, 2} }'",
    ],
)
def test_direct_s6_and_dynamic_code_hazards_are_refused(source: str) -> None:
    assert _rules(source) == {"LAB-1"}


def test_allowed_math_sorted_iteration_and_readonly_opens_stay_legal() -> None:
    source = (
        '"""bench.* is forbidden configuration, not a docstring read."""\n'
        "import math\n"
        "import os\n"
        "import statistics\n"
        "from dataclasses import replace\n"
        "from copy import copy\n"
        "from trader_domain.lab_stats import psr\n"
        "SCALE = 10 ** 8\n"
        "def replay_values(folder, context, row, cache):\n"
        "    names = [entry.name for entry in sorted(folder.iterdir())]\n"
        "    values = tuple(sorted({1, 2}))\n"
        "    cache.move_to_end('chunk')\n"
        "    text = 'data'.replace('a', 'b')\n"
        "    price = row.open\n"
        "    changed = replace(row, value=price)\n"
        "    duplicate = copy(changed)\n"
        "    with open(names[0], 'rb') as stream:\n"
        "        stream.read()\n"
        "    descriptor = os.open(names[0], os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)\n"
        "    with os.fdopen(descriptor, 'rb') as stream:\n"
        "        stream.read()\n"
        "    return math.sqrt(math.fsum(values)) + statistics.median(values)\n"
        "class Benchmarks:\n"
        "    def psr(self, rows):\n"
        "        return psr(rows)\n"
    )
    assert _rules(source) == set()


@pytest.mark.parametrize(
    "source",
    [
        "def psr():\n    return 1",
        "async def estimate_cost():\n    return 1",
        "class SplitMix64Stream:\n    pass",
    ],
)
def test_module_level_l0_kernel_definitions_are_refused(source: str) -> None:
    assert _rules(source) == {"LAB-3"}


def test_kernel_names_are_module_level_public_definitions_only() -> None:
    sources = {
        "l0.py": (
            "def psr():\n    return 1\n"
            "def _hidden():\n    return 2\n"
            "class Kernel:\n    def method(self):\n        return 3\n"
            "async def estimate_cost():\n    return 4\n"
        )
    }
    assert kernel_names_of(sources) == frozenset({"psr", "Kernel", "estimate_cost"})


@pytest.mark.parametrize(
    "source", ["value = settings['bench.daily']", "value = cfg.get('bench.goal')"]
)
def test_benchmark_configuration_keys_are_never_read(source: str) -> None:
    assert _rules(source) == {"LAB-5"}


@pytest.mark.parametrize(
    "source",
    [
        "with open(path, 'wb') as stream:\n    stream.write(data)",
        "path.write_text('data', encoding='utf-8')",
        "path.rename(target)",
        "path.replace(target)",
        "path.replace(target=destination)",
        "import os\nfd = os.open(path, os.O_WRONLY | os.O_CREAT)",
        "import os\nstream = os.fdopen(fd, 'r+')",
        "import os\nfd = os.open(path, flags)",
        "path.open(mode=mode)",
        "import tempfile\nfile = tempfile.NamedTemporaryFile()",
    ],
)
def test_direct_filesystem_writes_are_confined_to_bundle(source: str) -> None:
    assert _rules(source) == {"LAB-6"}
    assert _rules(source, BUNDLE) == set()


def test_bundle_remains_subject_to_determinism_and_other_lab_rules() -> None:
    source = (
        "import random\nwith open(path, 'wb') as stream:\n    stream.write(random.randbytes(4))"
    )
    assert _rules(source, BUNDLE) == {"LAB-1"}


def test_bundle_writer_does_not_grant_a_lab_database() -> None:
    source = "import sqlite3\nconnection = sqlite3.connect(path)"
    assert _rules(source) == {"LAB-6"}
    assert _rules(source, BUNDLE) == {"LAB-6"}


def test_readonly_descriptor_flags_and_stream_modes_are_admitted() -> None:
    source = (
        "import os\n"
        "root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)\n"
        "fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root_fd)\n"
        "with os.fdopen(fd, 'rb') as stream:\n"
        "    data = stream.read(limit + 1)\n"
        "os.close(root_fd)\n"
    )
    assert _rules(source) == set()


def test_actual_lab_tree_obeys_the_lab_rules_after_the_breaking_fixtures() -> None:
    l0_sources = {
        label_of(path): path.read_text(encoding="utf-8")
        for path in python_files(L0_ROOT)
        if path.parent.name == "trader_domain"
    }
    kernels = kernel_names_of(l0_sources)
    assert kernels
    files = python_files(LAB_ROOT)
    assert f"{LAB_ROOT}/__init__.py" in {label_of(path) for path in files}
    findings = scan_files(lab_scanner(kernels), files)
    assert findings == [], "\n".join(row.render() for row in findings)
