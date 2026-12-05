"""Fixtures of the hub tests: a manual clock and a world built from the registry defaults."""

import pytest

from tests.unit.marketdata.support import World, make_clock, make_world
from trader_domain.clock import ManualClock


@pytest.fixture
def clock() -> ManualClock:
    return make_clock()


@pytest.fixture
def world() -> World:
    return make_world()
