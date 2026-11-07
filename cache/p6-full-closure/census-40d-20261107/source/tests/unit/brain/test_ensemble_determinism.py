"""Determinism of the pool, the gate, routing, the discussion and the records (brain plan B4).

* Fifty deterministic input sets (``ensemble_sets``) give one golden SHA-256 in this process and
  in two child processes whose hash seeds differ (PYTHONHASHSEED 0 and 12345), so no set or dict
  order, no address and no process state reaches a byte (brain plan section 6).
* The two modules do no I/O, read no clock, draw no randomness, import nothing of ``trader`` and
  hold no float literal and no ``math`` (shares are exact fractions: mutation M44).
"""

import ast
import os
import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest

import trader_domain
from tests.conftest import PROJECT_ROOT
from tests.unit.brain.ensemble_sets import digest

GOLDEN_DIGEST: Final = "e992da1c35f19df75e608c704f186631ab14fe89d38b2231704959ffb52151e4"
"""The SHA-256 of the fifty sets (pinned; a change of any output byte changes it)."""

_CHILD: Final = """
from tests.unit.brain.ensemble_sets import digest
print(digest())
print("hash " + str(hash("brain")))
"""

# The child imports the very sources this process imported, whatever is installed.
_SOURCE_ROOT: Final = str(Path(trader_domain.__file__).resolve().parent.parent)


def _child_output(seed: str) -> list[str]:
    done = subprocess.run(
        [sys.executable, "-s", "-P", "-c", _CHILD],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=PROJECT_ROOT,
        env={
            "PYTHONHASHSEED": seed,
            "PYTHONPATH": os.pathsep.join((_SOURCE_ROOT, str(PROJECT_ROOT))),
        },
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.splitlines()


def test_fifty_sets_give_the_golden_digest_here() -> None:
    assert digest() == GOLDEN_DIGEST


def test_fifty_sets_give_the_same_digest_in_two_processes_with_different_hash_seeds() -> None:
    zero, other = _child_output("0"), _child_output("12345")
    assert zero[0] == other[0] == GOLDEN_DIGEST
    # The seeds really differed: the same string hashed differently in the two children.
    assert zero[1] != other[1]


_MODULES: Final = ("brain_ensemble.py", "brain_records.py")
_BANNED_MODULES: Final = frozenset(
    {
        "uuid", "random", "secrets", "os", "time", "datetime", "socket", "ssl", "subprocess",
        "pathlib", "io", "shutil", "tempfile", "asyncio", "threading", "logging", "trader", "math",
    }
)  # fmt: skip
_BANNED_CALLS: Final = frozenset(
    {"open", "print", "input", "exec", "eval", "__import__", "float", "pow", "hash", "id"}
)


@pytest.mark.parametrize("name", _MODULES)
def test_the_modules_do_no_io_read_no_clock_and_hold_no_float(name: str) -> None:
    path = PROJECT_ROOT / "src" / "trader_domain" / name
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    called: set[str] = set()
    floats = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            called.add(node.func.id)
        elif isinstance(node, ast.Constant) and isinstance(node.value, float):
            floats += 1
    assert not imported & _BANNED_MODULES, name
    assert not called & _BANNED_CALLS, name
    assert floats == 0, name
