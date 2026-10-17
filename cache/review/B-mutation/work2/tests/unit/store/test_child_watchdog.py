"""A Store helper process that nobody releases ends itself (review finding SWSC-16).

``support.py`` bounds every wait of the PARENT. This file covers the net under it: the helper has
a lifetime of its own, so a hung or killed test run cannot leave a process behind that holds a
writer lock for ever.
"""

import sys
from pathlib import Path

import pytest

from tests.unit.store.support import CHILD_SCRIPT, Child, spawn, windows_only

pytestmark = windows_only

# Lifetimes handed to the helper in these tests, in seconds as the helper takes them. The short
# one is long enough for an ``idle`` helper to print READY (it opens nothing) and short enough to
# keep the test quick; the test then waits for the helper to END, an event wait with the bound of
# ``support.py``, not a sleep.
SHORT_LIFETIME = "2"
LONG_LIFETIME = "120"
WATCHDOG_EXIT_CODE = 3  # child_writer.WATCHDOG_EXIT_CODE (the script cannot be imported: -I)
USAGE_EXIT_CODE = 2  # child_writer.USAGE_EXIT_CODE
WAIT_BOUND_S = 60


def _start(mode: str, data_dir: Path, *lifetime: str) -> Child:
    return spawn([sys.executable, "-I", str(CHILD_SCRIPT), mode, str(data_dir), *lifetime])


def test_a_helper_that_is_never_released_ends_itself(data_dir: Path, children: list[Child]) -> None:
    child = _start("idle", data_dir, SHORT_LIFETIME)
    children.append(child)
    child.read_ready()  # it waits for its stdin to close; nobody closes it
    assert child.process.wait(timeout=WAIT_BOUND_S) == WATCHDOG_EXIT_CODE


def test_a_helper_that_is_released_in_time_exits_normally(
    data_dir: Path, children: list[Child]
) -> None:
    child = _start("idle", data_dir, LONG_LIFETIME)
    children.append(child)
    child.read_ready()
    child.release()
    assert child.process.returncode == 0


def test_the_lifetime_is_optional(data_dir: Path, children: list[Child]) -> None:
    child = _start("try-open", data_dir)
    children.append(child)
    assert child.read_line() == "OPENED"
    child.release()
    assert child.process.returncode == 0


@pytest.mark.parametrize("lifetime", ["abc", "0", "-1", "nan", "inf", ""])
def test_a_bad_lifetime_is_refused_with_the_usage_line(
    data_dir: Path, children: list[Child], lifetime: str
) -> None:
    child = _start("try-open", data_dir, lifetime)
    children.append(child)
    assert child.read_line().startswith("usage:")
    child.release()
    assert child.process.returncode == USAGE_EXIT_CODE


def test_an_extra_argument_is_refused_with_the_usage_line(
    data_dir: Path, children: list[Child]
) -> None:
    child = _start("try-open", data_dir, LONG_LIFETIME, "extra")
    children.append(child)
    assert child.read_line().startswith("usage:")
    child.release()
    assert child.process.returncode == USAGE_EXIT_CODE
