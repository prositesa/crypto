"""Actual bootstrap owns its keyless write client and original Unix cleanup.

Declared same-UID local replies prove transport lifetime only. Missing actual
software/custody producers keep LIVE closed; no signer or venue order is claimed.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_paper_profiles import _core
from tests.unit.transport.test_sbox_client import _request
from tests.unit.transport.test_sbox_close_owner import _rpc, _turn
from trader.adapters.base.sbox_client import ClientRefusedError, SignedVenueClient
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.sbox_channel import NativeGateWriteProfile
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from pathlib import Path


def test_bootstrap_binds_one_original_write_owner_without_opening_live(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(0)
    with _core(tmp_path, clock) as (settings, store):
        owner = ProductionExecutionBootstrap(settings, store)
        before_binding = owner._write_client
        assert before_binding is None
        failures: list[BaseException] = []
        owner.bind_runtime_failure(failures.append)
        client = owner._write_client
        assert type(client) is SignedVenueClient
        profile = client._profile_source
        assert type(profile) is NativeGateWriteProfile
        assert profile._metadata is owner._profile
        assert profile._clock is client._clock is store.clock
        assert profile._settings is settings
        assert client._live_lock is None
        assert client._on_retirement_failure == failures.append
        with pytest.raises(ValueError, match="NATIVE_RUNTIME_FAILURE_PORT_REQUIRED"):
            owner.bind_runtime_failure(failures.append)
        assert owner._write_client is client

        async def forbidden_connection(*_args: object, **_kwargs: object) -> None:
            pytest.fail("missing actual LIVE producers reached the socket")

        monkeypatch.setattr(asyncio, "open_unix_connection", forbidden_connection)

        async def scenario() -> None:
            deadline = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            try:
                with pytest.raises(ClientRefusedError, match="SBOX_SOFTWARE_LOCK_MISSING"):
                    await client.write(_request(), send_by_ns=deadline, deadline_ns=deadline)
                assert owner._profile._job is None
                assert owner._paper_startup is None
            finally:
                await owner.reap()
            assert client.release_ready
            assert owner.workers_retired
            assert owner._profile.release_ready
            assert failures == []

        asyncio.run(scenario())


def test_bootstrap_retains_the_actual_write_cleanup_before_its_borrowed_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _core(tmp_path, ManualClock(0)) as (settings, store):
        owner = ProductionExecutionBootstrap(settings, store)
        failures: list[BaseException] = []
        owner.bind_runtime_failure(failures.append)
        client = owner._write_client
        assert type(client) is SignedVenueClient

        async def scenario() -> None:
            close_entered = asyncio.Event()
            original_close = SignedVenueClient.close

            async def observe_close(actual: SignedVenueClient) -> None:
                if actual is client:
                    close_entered.set()
                await original_close(actual)

            monkeypatch.setattr(SignedVenueClient, "close", observe_close)
            async with _rpc(tmp_path, monkeypatch, phase="close", client=client) as case:
                operation = case.start()
                await asyncio.wait_for(case.entered.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                retirement = asyncio.create_task(owner.reap())
                try:
                    await asyncio.wait_for(close_entered.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                    assert not retirement.done()
                    retained_before = owner.workers_retired
                    assert not retained_before
                    assert not owner._profile.closed_now()
                    retirement.cancel("only the bootstrap close observer")
                    with pytest.raises(asyncio.CancelledError):
                        await retirement
                    retirement = asyncio.create_task(owner.reap())
                    await _turn()
                    assert not retirement.done()
                    assert not owner._profile.closed_now()
                finally:
                    case.release.set()
                    result = await operation
                    await retirement
                assert case.outcomes == [result]
                assert case.writers[0].finished
                assert case.writers[0].close_calls == case.writers[0].wait_calls == 1
                assert client.release_ready
                assert owner._profile.release_ready
                assert owner.workers_retired
                assert failures == []
                await owner.reap()

        asyncio.run(scenario())


def test_original_write_failure_holds_bootstrap_metadata_and_keeps_the_same_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    failure = OSError("declared fault after actual original close acknowledgement")
    with _core(tmp_path, ManualClock(0)) as (settings, store):
        owner = ProductionExecutionBootstrap(settings, store)
        failures: list[BaseException] = []
        owner.bind_runtime_failure(failures.append)
        client = owner._write_client
        assert type(client) is SignedVenueClient

        async def scenario() -> None:
            try:
                async with _rpc(
                    tmp_path, monkeypatch, phase="none", close_failure=failure, client=client
                ) as case:
                    result = await case.start()
                    assert case.outcomes == [result]
                    assert case.writers[0].finished
                    assert client.retirement_failure is failure
                    assert failures == [failure]
                    with pytest.raises(
                        BaseExceptionGroup, match="NATIVE_INPUT_WORKER_RETIREMENT_UNCONFIRMED"
                    ) as first:
                        await owner.reap()
                    assert first.value.exceptions == (failure,)
                    assert not owner._profile.closed_now()
                    assert not owner.workers_retired
                    with pytest.raises(
                        BaseExceptionGroup, match="NATIVE_INPUT_WORKER_RETIREMENT_UNCONFIRMED"
                    ) as repeated:
                        await owner.reap()
                    assert repeated.value is first.value
                    assert case.writers[0].close_calls == case.writers[0].wait_calls == 1
            finally:
                # The declared fault follows a real completed close. This fixture
                # disposes unused metadata only; it never clears the owner's debt.
                await owner._profile.close()
            assert not client.release_ready
            assert not owner.workers_retired

        asyncio.run(scenario())
