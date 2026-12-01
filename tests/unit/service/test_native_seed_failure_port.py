"""The native bootstrap receives its actual halt-on-seed-failure port once."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import settings_at
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.repos.account_seed import AccountSeedError


def test_bootstrap_binds_the_actual_seed_failure_port_once(tmp_path: Path) -> None:
    clock = SystemClock()
    settings = settings_at(tmp_path)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner = ProductionExecutionBootstrap(settings, store)
    observed: list[AccountSeedError] = []
    try:
        owner.bind_account_seed_failure(observed.append)
        with pytest.raises(ValueError, match="NATIVE_ACCOUNT_SEED_FAILURE_PORT_REQUIRED"):
            owner.bind_account_seed_failure(observed.append)
        assert observed == []
    finally:
        asyncio.run(owner.reap())
        store.close()
    with pytest.raises(ValueError, match="NATIVE_ACCOUNT_SEED_FAILURE_PORT_REQUIRED"):
        owner.bind_account_seed_failure(observed.append)
