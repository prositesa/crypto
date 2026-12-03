"""The native bootstrap receives its single actual runtime-failure port once."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_production_execution_inputs import VaultStateData
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from pathlib import Path


def test_bootstrap_binds_the_actual_runtime_failure_port_once(tmp_path: Path) -> None:
    clock = SystemClock()
    settings = settings_at(tmp_path)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner = ProductionExecutionBootstrap(settings, store)
    observed: list[BaseException] = []
    try:
        owner.bind_runtime_failure(observed.append)
        with pytest.raises(ValueError, match="NATIVE_RUNTIME_FAILURE_PORT_REQUIRED"):
            owner.bind_runtime_failure(observed.append)
        assert observed == []
    finally:
        asyncio.run(owner.reap())
        store.close()
    with pytest.raises(ValueError, match="NATIVE_RUNTIME_FAILURE_PORT_REQUIRED"):
        owner.bind_runtime_failure(observed.append)


def test_runtime_failure_port_cannot_be_bound_after_real_preflight_starts(tmp_path: Path) -> None:
    clock = SystemClock()
    settings = settings_at(tmp_path)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner = ProductionExecutionBootstrap(settings, store)
    vault = VaultStateData()
    observed: list[BaseException] = []

    async def scenario() -> None:
        task = asyncio.create_task(owner.prepare(vault))
        try:
            assert await asyncio.to_thread(vault.entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            with pytest.raises(ValueError, match="NATIVE_RUNTIME_FAILURE_PORT_REQUIRED"):
                owner.bind_runtime_failure(observed.append)
        finally:
            vault.release.set()
            try:
                await task
            finally:
                await owner.reap()
        assert owner.workers_retired

    try:
        asyncio.run(scenario())
    finally:
        store.close()
