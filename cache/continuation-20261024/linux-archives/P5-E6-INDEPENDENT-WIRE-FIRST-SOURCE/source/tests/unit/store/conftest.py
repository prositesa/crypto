"""Fixtures of the Store tests (Step 1b)."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.unit.store.support import STEP_1B_NS, Child
from trader.store import DatabaseSettings, core_database_settings, market_database_settings
from trader_domain.clock import ManualClock


@pytest.fixture
def clock() -> ManualClock:
    """A deterministic clock showing the day of Step 1b."""
    return ManualClock(STEP_1B_NS)


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    """A fresh directory on the test volume that plays the role of the data directory."""
    target = tmp_path / "data"
    target.mkdir()
    return target


@pytest.fixture
def core_settings(data_dir: Path) -> DatabaseSettings:
    """``core.db`` settings: ``synchronous=FULL``."""
    return core_database_settings(data_dir)


@pytest.fixture
def market_settings(data_dir: Path) -> DatabaseSettings:
    """``market.db`` settings: ``synchronous=NORMAL``."""
    return market_database_settings(data_dir)


@pytest.fixture
def children() -> Iterator[list[Child]]:
    """Collects started children so that none outlives its test."""
    started: list[Child] = []
    yield started
    for child in started:
        child.dispose()
