"""Actual service and disabled Cycle lifetimes over declared market/clock DATA."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Existing bounded private socket fixture.
from tests.unit.brain.test_baseline_original import OriginalUnitExchangeTime
from tests.unit.brain.test_pack_builder import COUNTS
from tests.unit.service.test_brain_daily_snapshots import service_world
from trader.agent.brain.pack import PackBuild, PackPolicy
from trader.agent.brain.runtime import BrainRuntime
from trader.sys.service.brain import BrainService
from trader.sys.service.brain_cycle import cycle_policy
from trader.sys.service.brain_packs import PackStoreError
from trader_domain.brain_records import RecordKind
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.cycle import BrainCycleEngine
    from trader.sys.service.brain_admin import SettingsFile
    from trader_domain.clock import ManualClock


WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
FAILURE = "declared baseline pack build IO failure"


def advance_to_actual_due(clock: ManualClock, files: SettingsFile) -> None:
    policy = cycle_policy(files)
    assert policy.enabled is False
    now = clock.now_utc_ns() // NS_PER_MS
    period = policy.cadence_s * 1000
    due = now // period * period + policy.cycle_offset_s * 1000
    if due < now:
        due += period
    clock.advance_ns((due - now) * NS_PER_MS)


def assert_retired(
    service: BrainService, cycle: BrainCycleEngine, pump: asyncio.Task[None]
) -> None:
    assert cycle._closed
    assert cycle._task is None
    assert pump.done()
    assert cycle._idle.is_set()
    assert cycle._batch == []
    assert not cycle._requests
    assert service.server.closing
    assert service.runtime._closed
    assert service._packs is not None
    with pytest.raises(PackStoreError):
        service._packs.get("f" * 64)


def test_actual_disabled_baseline_pump_error_survives_service_close_and_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        manager = service_world(tmp_path)
        given = await manager.__aenter__()
        service = given.service
        marker = OSError(FAILURE)
        entered = asyncio.Event()
        observed = False
        try:

            def failed_build(_cut: int, _symbols: tuple[str, ...]) -> PackBuild:
                entered.set()
                raise marker

            # The factory captures the actual service callback before starting
            # its original Cycle task. Only this build's IO error is injected.
            monkeypatch.setattr(service, "build_pack", failed_build)
            service.bind_market(
                given.hub.hub, PackPolicy(COUNTS), OriginalUnitExchangeTime(given.hub.clock)
            )
            files = service._settings_file
            cycle = service._cycle
            assert files is not None
            assert cycle is not None
            advance_to_actual_due(given.hub.clock, files)
            await service.start()
            pump = cycle._task
            assert pump is not None
            await asyncio.wait_for(entered.wait(), WAIT_S)
            with pytest.raises(OSError, match=FAILURE) as task_error:
                await asyncio.wait_for(asyncio.shield(pump), WAIT_S)
            assert task_error.value is marker
            observed = True
            assert not any(
                entry.record.kind
                in {RecordKind.AI_DISPATCH, RecordKind.AI_CALL, RecordKind.AI_INVOCATION}
                for entry in service.runtime.journal.replay()
            )

            try:
                with pytest.raises(OSError, match=FAILURE) as close_error:
                    await asyncio.wait_for(service.close(), WAIT_S)
            finally:
                assert_retired(service, cycle, pump)
            assert close_error.value is marker
            # The public retained close owns the same terminal result for every
            # caller; a completed task fault must not turn into later success.
            with pytest.raises(OSError, match=FAILURE) as repeated:
                await asyncio.wait_for(service.close(), WAIT_S)
            assert repeated.value is marker
        finally:
            try:
                await manager.__aexit__(None, None, None)
            except OSError as cleanup:
                # A duplicate of the already observed owned error is expected
                # on fixture retirement; unrelated cleanup errors stay visible.
                if not observed or cleanup is not marker:
                    raise

    asyncio.run(run())


def test_original_pump_error_keeps_runtime_cleanup_error_as_cause(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cleanup_marker = OSError("declared secondary runtime cleanup IO failure")
    original_runtime_close = BrainRuntime.close
    original_service_close = BrainService._close_existing_components
    observed: list[BaseException] = []
    cleanup_calls = 0

    async def failed_runtime_close(runtime: BrainRuntime) -> None:
        nonlocal cleanup_calls
        cleanup_calls += 1
        await original_runtime_close(runtime)
        assert runtime._closed
        raise cleanup_marker

    async def traced_existing_close(service: BrainService) -> None:
        try:
            await original_service_close(service)
        except OSError as primary:
            observed.append(primary)
            raise

    monkeypatch.setattr(BrainRuntime, "close", failed_runtime_close)
    monkeypatch.setattr(BrainService, "_close_existing_components", traced_existing_close)
    # Reuse the unchanged actual service/pump causal, including original marker
    # identity, complete owner cleanup and the public retained close result.
    test_actual_disabled_baseline_pump_error_survives_service_close_and_cleanup(
        tmp_path, monkeypatch
    )
    assert cleanup_calls == 1
    assert len(observed) == 1
    assert str(observed[0]) == FAILURE
    assert observed[0].__cause__ is cleanup_marker
