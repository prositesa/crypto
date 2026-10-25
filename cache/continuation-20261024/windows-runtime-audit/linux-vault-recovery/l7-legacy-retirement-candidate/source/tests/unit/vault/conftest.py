"""Shared portable Vault fixtures: deterministic clock and isolated test namespaces."""

import secrets

import pytest

from tests.unit.vault.support import STEP_1B_NS
from trader_domain.clock import ManualClock

TEST_NAMESPACE_PREFIX = "trader-test-"
NAMESPACE_RANDOM_BYTES = 8


@pytest.fixture
def clock() -> ManualClock:
    """A deterministic clock showing the day of the start of Phase 2."""
    return ManualClock(STEP_1B_NS)


@pytest.fixture
def test_namespace() -> str:
    """A fresh random namespace that no real entry can share."""
    return f"{TEST_NAMESPACE_PREFIX}{secrets.token_hex(NAMESPACE_RANDOM_BYTES)}"



