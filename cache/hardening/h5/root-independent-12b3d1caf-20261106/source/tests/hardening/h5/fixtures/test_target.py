"""The killing tests of the H5 self-test rows; on the unmutated target every one passes.

test_harness_self.py runs them in child processes under the self-test rows' mutants; the
outer suite collects them too, as ordinary passing tests of the fixture target.
"""

import pytest

from tests.hardening.h5.fixtures import target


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
