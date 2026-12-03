"""The killing tests of the H5 self-test rows; on the unmutated target every one passes.

test_harness_self.py runs them in child processes under the self-test rows' mutants; the
outer suite collects them too, as ordinary passing tests of the fixture target.
"""

import os
from pathlib import Path
from typing import Final

import pytest

from tests.hardening.h5.fixtures import target

RUNS_ENV: Final = "H5SELF_RUNS"
"""A self-test's run counter file: set, the counted test fails from its third run on."""
RED_FROM_RUN: Final = 3


@pytest.fixture
def limit() -> int:
    """The limit, checked in the setup phase (a mutant failing here earns no kill credit)."""
    assert target.within(target.LIMIT)
    return target.LIMIT


def test_the_limit_is_inside() -> None:
    assert target.within(target.LIMIT)


def test_a_value_above_the_limit_is_outside() -> None:
    assert not target.within(target.LIMIT + 1)


def test_a_negative_value_is_refused() -> None:
    with pytest.raises(ValueError, match="outside"):
        target.checked(-1)


def test_the_fixture_hands_out_the_limit(limit: int) -> None:
    assert limit == target.LIMIT


def test_the_limit_holds_until_a_counted_run() -> None:
    """Passes, except in a child of a self-test that set H5SELF_RUNS: each such run adds one to
    the counter file and the third run fails (a red baseline before or after, on demand)."""
    counter = os.environ.get(RUNS_ENV)
    runs = 0
    if counter:
        path = Path(counter)
        runs = 1 + (int(path.read_text(encoding="utf-8")) if path.exists() else 0)
        path.write_text(str(runs), encoding="utf-8")
    assert target.within(target.LIMIT)
    assert runs < RED_FROM_RUN
