"""Consumed default factory refusals; these are ordinary DATA/native Store controls."""

import asyncio
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import settings_at
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.runtime_inputs import RuntimeInputsUnavailableError
from trader_domain.clock import SystemClock


def test_default_factory_calls_actual_owner_and_keeps_missing_inputs_unavailable(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path)
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner = ProductionExecutionBootstrap(settings, store)

    async def scenario() -> None:
        execution = owner.factory.create(settings, store)
        assert execution.borrowed_store is store
        try:
            with pytest.raises(
                RuntimeInputsUnavailableError, match="EXISTING_NATIVE_FINANCIAL_INPUTS_REQUIRED"
            ):
                await execution.start()
            assert not bool(execution.disposal_ready)
        finally:
            # A missing prerequisite is not authority, but all actual pools still retire.
            await execution.reap()
            await owner.reap()
        assert execution.disposal_ready
        assert owner.workers_retired
        assert owner.disposal_ready
        assert owner.inputs is None

    try:
        asyncio.run(scenario())
    finally:
        store.close()


def test_revoked_default_owner_cannot_create_late_execution_inputs(tmp_path: Path) -> None:
    settings = settings_at(tmp_path)
    store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner = ProductionExecutionBootstrap(settings, store)
    owner.revoke()
    try:
        with pytest.raises(RuntimeInputsUnavailableError, match="EXECUTION_INPUT_OWNER_CHANGED"):
            owner.open_inputs(settings, store)
        assert owner.inputs is None
        assert owner.non_flat() is None
        assert owner.last_protect_verified_ns() is None
    finally:
        asyncio.run(owner.reap())
        store.close()
