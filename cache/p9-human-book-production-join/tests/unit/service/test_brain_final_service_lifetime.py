"""Actual service FINAL caller and its original retained market-task lifetime."""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Existing private short Unix-path fixture.
from tests.unit.brain.test_pack_builder import COUNTS
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing synthetic STATUS profile for actual issued FINAL history.
from tests.unit.service.test_brain_final_label_failures import FinalWorld, final_world
from tests.unit.service.test_brain_label_service_lifetime import Log
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackPolicy
from trader.agent.brain.providers_state import provider_state_digest
from trader.sys.service.brain import BrainService
from trader.sys.service.brain_admin import BrainAdmin
from trader.sys.service.brain_labels import production_labels
from trader.sys.service.server import BRAIN_PARENT_MODE, BrainServer
from trader_domain.brain_records import OutcomeLabelRecordV3
from trader_domain.clock_service import ObservedExchangeTime

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader_domain.market_models import KlinePage


WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@dataclass
class FinalServiceWorld:
    original: FinalWorld
    service: BrainService
    endpoint: Path
    observed_failure: OSError | None = None


@asynccontextmanager
async def final_service_world(
    path: Path, root: Path, patch: pytest.MonkeyPatch
) -> AsyncIterator[FinalServiceWorld]:
    async with final_world(path, root, patch) as original:
        exchange = original.world.bundle.exchange_time
        assert isinstance(exchange, ObservedExchangeTime)
        # Finish the actual ordinary rows first. The first later service HTTP
        # read must belong to FINAL, not to an unrelated earlier forecast row.
        prime = production_labels(
            original.runtime, original.files, original.packs, original.world.hub, exchange
        )
        primed = await prime.advance()
        prime.close()
        assert primed.reason is None
        assert primed.record_hashes
        endpoint = path / "endpoint"
        endpoint.mkdir(mode=BRAIN_PARENT_MODE)
        endpoint.chmod(BRAIN_PARENT_MODE)
        service = BrainService(
            original.runtime,
            BrainServer(original.runtime, path=endpoint / "brain.sock", socket_gid=os.getegid()),
            original.journal,
            Log(),
            packs=original.packs,
            admin=BrainAdmin(original.base, original.runtime, original.files),
            settings_file=original.files,
        )
        given = FinalServiceWorld(original, service, endpoint)
        try:
            yield given
        finally:
            try:
                await service.close()
            except OSError as error:
                if error is not given.observed_failure:
                    raise


def bind_market(given: FinalServiceWorld) -> None:
    original = given.original
    exchange = original.world.bundle.exchange_time
    assert isinstance(exchange, ObservedExchangeTime)
    given.service.bind_market(original.world.hub, PackPolicy(COUNTS), exchange)
    assert given.service._labels is not None
    assert given.service._final_labels is not None
    assert given.service._final_labels._scores is given.service._labels._scores


def assert_retired_without_final_label(given: FinalServiceWorld) -> None:
    service, original = given.service, given.original
    assert service.runtime._closed
    assert service.runtime._task is None
    assert service.server.closing
    assert service._event_task is None
    assert service._labels is not None
    assert service._labels._closed
    assert service._final_labels is not None
    assert service._final_labels._closed
    assert service.runtime.journal._file_fd is service.runtime.journal._dir_fd is None
    assert service._packs is not None
    assert service._packs._fd is None
    assert service._settings_file is not None
    assert service._settings_file._fd is None
    assert not (given.endpoint / "brain.sock").exists()
    with BrainJournal.open(
        original.directory / "journal", original.world.clock, state_digest=provider_state_digest
    ) as reopened:
        entries = reopened.replay()
        assert not any(isinstance(entry.record, OutcomeLabelRecordV3) for entry in entries)
        assert entries[: len(original.original)] == original.original


@pytest.mark.parametrize("schedule", ["cancel_start", "external_close", "late_bind"])
def test_actual_final_initial_read_remains_in_the_original_market_close_task(  # noqa: PLR0915 -- Same initial read, original retirement and two concurrent joiners.
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, schedule: str
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- Observe actual task/FD retirement across legitimate start and late binding.
        async with final_service_world(tmp_path, owned_status_files, monkeypatch) as given:
            service, world = given.service, given.original.world
            original_read = world.hub.label_klines_snapshot
            entered, release = asyncio.Event(), asyncio.Event()
            callers: list[asyncio.Task[object] | None] = []

            async def observed_read(
                symbol: str, *, end_ms: int, limit: int
            ) -> tuple[KlinePage, int]:
                callers.append(asyncio.current_task())
                try:
                    return await original_read(symbol, end_ms=end_ms, limit=limit)
                finally:
                    entered.set()
                    await release.wait()

            monkeypatch.setattr(world.hub, "label_klines_snapshot", observed_read)
            world.http.hold = asyncio.Event()
            world.http.arrived.clear()
            starter = None
            closers: list[asyncio.Task[None]] = []
            if schedule == "late_bind":
                await service.start()
                bind_market(given)
            else:
                bind_market(given)
                starter = asyncio.create_task(service.start())
            try:
                await asyncio.wait_for(world.http.arrived.wait(), WAIT_S)
                assert world.http.requests[-1].path == "/fapi/v1/klines"
                market = service._event_task
                assert market is not None
                assert callers == [market]
                assert service._final_labels is not None
                assert service._final_labels._running
                assert service._labels is not None
                assert not service._labels._running
                assert not service._cycle_started
                assert service.daily_snapshot_result is None
                if starter is not None:
                    assert not starter.done()
                if schedule == "cancel_start":
                    assert starter is not None
                    starter.cancel()
                else:
                    closers.append(asyncio.create_task(service.close()))
                await asyncio.wait_for(entered.wait(), WAIT_S)
                retirement = service._closing_task
                assert retirement is not None
                assert not retirement.done()
                assert not market.done()
                assert not service.runtime._closed
                assert service._final_labels._closed
                joined = asyncio.Event()

                async def join_close() -> None:
                    joined.set()
                    await service.close()

                closers.append(asyncio.create_task(join_close()))
                await asyncio.wait_for(joined.wait(), WAIT_S)
                assert service._closing_task is retirement
                assert all(not closer.done() for closer in closers)
                release.set()
                for closer in closers:
                    await asyncio.wait_for(asyncio.shield(closer), WAIT_S)
                if starter is not None:
                    with pytest.raises(asyncio.CancelledError):
                        await asyncio.wait_for(asyncio.shield(starter), WAIT_S)
                assert market.done()
                assert market.cancelled()
                assert service._final_labels.last_run.reason == "FINAL_LABEL_CANCELLED"
                await service.close()
                assert_retired_without_final_label(given)
            finally:
                release.set()
                assert world.http.hold is not None
                world.http.hold.set()
                if starter is not None and not starter.done():
                    starter.cancel()
                await asyncio.gather(
                    *closers, *((starter,) if starter is not None else ()), return_exceptions=True
                )

    asyncio.run(run())


@pytest.mark.parametrize("secondary_failure", [False, True])
def test_actual_final_oserror_and_secondary_cleanup_retain_exact_primary(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    secondary_failure: bool,
) -> None:
    async def run() -> None:
        async with final_service_world(tmp_path, owned_status_files, monkeypatch) as given:
            service, world = given.service, given.original.world
            primary = OSError("declared original FINAL source terminal")
            secondary = OSError("declared distinct FINAL runtime cleanup terminal")
            original_read, original_close = world.hub.label_klines_snapshot, service.runtime.close
            callers: list[asyncio.Task[object] | None] = []
            retired = asyncio.Event()

            async def failed_read(symbol: str, *, end_ms: int, limit: int) -> tuple[KlinePage, int]:
                callers.append(asyncio.current_task())
                await original_read(symbol, end_ms=end_ms, limit=limit)
                raise primary

            async def runtime_close() -> None:
                await original_close()
                retired.set()
                if secondary_failure:
                    raise secondary

            with monkeypatch.context() as faults:
                faults.setattr(world.hub, "label_klines_snapshot", failed_read)
                faults.setattr(service.runtime, "close", runtime_close)
                bind_market(given)
                with pytest.raises(
                    OSError, match="declared original FINAL source terminal"
                ) as seen:
                    await asyncio.wait_for(service.start(), WAIT_S)
                assert seen.value is primary
                given.observed_failure = primary
                assert callers
                assert len(callers) == 1
                assert callers[0] is not None
                assert callers[0].done()
                assert callers[0].exception() is primary
                assert retired.is_set()
                assert primary.__cause__ is (secondary if secondary_failure else None)
                assert primary.__cause__ is not primary
                for _ in range(2):
                    with pytest.raises(
                        OSError, match="declared original FINAL source terminal"
                    ) as repeated:
                        await service.close()
                    assert repeated.value is primary
                assert_retired_without_final_label(given)

    asyncio.run(run())
