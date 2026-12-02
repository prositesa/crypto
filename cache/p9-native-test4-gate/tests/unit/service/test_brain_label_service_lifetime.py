"""Actual initial label I/O belongs to the service's retained market lifetime.

The seeded ``timed_forecast_chain`` is declared compiler/codec unit DATA. It is
no actual paid/native forecast, Source-custody proof or financial grant. Actual
label reads below use the existing Hub REST, bundle clock and service lifetime.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.scripted import query_of, response
from tests.unit.brain.score_builders import flat_minute
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Existing private short Unix-socket path fixture.
from tests.unit.brain.test_original_timing_labels import timed_forecast_chain
from tests.unit.brain.test_pack_builder import COUNTS
from tests.unit.config.support import valid_bootstrap
from tests.unit.ctl.market_source_support import native_world
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackPolicy
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime
from trader.config.secret_scan import looks_like_prompt_secret
from trader.config.settings import build_settings
from trader.sys.service.brain import BrainService
from trader.sys.service.brain_admin import SettingsFile, snapshot
from trader.sys.service.brain_packs import PackStore
from trader.sys.service.server import BRAIN_PARENT_MODE, BrainServer
from trader_domain.brain_records import OutcomeLabelRecordV2
from trader_domain.brain_targets import MINUTE_MS, LabelPolicy, reference_open_ms
from trader_domain.clock import NS_PER_MS
from trader_domain.clock_service import ObservedExchangeTime
from trader_domain.contract_family import ContractVenue

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from tests.unit.brain.test_original_timing_labels import TimedForecastChain
    from tests.unit.ctl.market_source_support import NativeWorld
    from trader.adapters.base.transport import HttpRequest, HttpResponse
    from trader_domain.market_models import KlinePage


WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


class Log:
    def emit(self, event: str, **fields: str | int | None) -> None:
        del event, fields


@dataclass
class LabelServiceWorld:
    service: BrainService
    world: NativeWorld
    original: TimedForecastChain
    journal_dir: Path
    endpoint: Path
    observed_failure: OSError | None = None


@asynccontextmanager
async def label_service_world(  # noqa: PLR0915 -- One original service/REST/clock/descriptor lifetime, including failed setup retirement.
    tmp_path: Path,
) -> AsyncIterator[LabelServiceWorld]:
    world = native_world()
    declared = timed_forecast_chain()
    world.clock.advance_ns(declared.finish.record.at_utc_ns - world.clock.now_utc_ns())
    assert await world.hub._universe.read_once(ContractVenue.USD_M)
    assert await world.hub._universe.read_once(ContractVenue.COIN_M)
    journal_dir, pack_dir, settings_dir, endpoint = (
        tmp_path / name for name in ("journal", "packs", "settings", "endpoint")
    )
    for path in (journal_dir, pack_dir, settings_dir):
        path.mkdir(mode=0o700)
    endpoint.mkdir(mode=BRAIN_PARENT_MODE)
    endpoint.chmod(BRAIN_PARENT_MODE)
    files = None
    given = None
    try:
        with (
            BrainJournal.open(
                journal_dir, world.clock, state_digest=provider_state_digest
            ) as journal,
            PackStore(pack_dir) as packs,
        ):
            original = timed_forecast_chain(journal=journal)
            packs.put(original.pack)
            base = build_settings(valid_bootstrap())
            policy, models = snapshot(base)
            runtime = BrainRuntime(
                journal,
                world.clock,
                policy,
                {},
                models,
                prompt_guard=looks_like_prompt_secret,
                charter_hash=None,
            )
            files = SettingsFile(settings_dir, journal, base)
            service = BrainService(
                runtime,
                BrainServer(runtime, path=endpoint / "brain.sock", socket_gid=os.getegid()),
                journal,
                Log(),
                packs=packs,
                settings_file=files,
            )
            given = LabelServiceWorld(service, world, original, journal_dir, endpoint)
            start = reference_open_ms(original.predictions[0].receipt_exch_ms)
            mature = start + 14400 * 1000 + LabelPolicy().embargo_s * 1000 + 50_000
            # Unit clock movement is declared DATA; label availability below is
            # the actual refreshed owner's post-response observation.
            world.clock.advance_ns(mature * NS_PER_MS - world.clock.now_utc_ns())
            report = await world.bundle.service.refresh_round()
            assert report.installed == report.attempted == world.bundle.service.policy.sample_count

            def answer(request: HttpRequest) -> HttpResponse:
                query = query_of(request)
                count, end = int(query["limit"]), int(query["endTime"]) + 1
                assert query["symbol"] in original.pack.symbol_names()
                assert query["interval"] == "1m"
                assert count in (60, 240)
                assert end == start + count * MINUTE_MS
                return response(
                    [
                        [
                            bar.open_time_ms,
                            str(bar.open),
                            str(bar.high),
                            str(bar.low),
                            str(bar.close),
                            str(bar.volume),
                            bar.close_time_ms,
                            str(bar.quote_volume),
                            bar.trades,
                            str(bar.taker_buy_volume),
                            str(bar.taker_buy_quote_volume),
                            "0",
                        ]
                        for bar in (flat_minute(at) for at in range(start, end, MINUTE_MS))
                    ]
                )

            world.http.on("/fapi/v1/klines", answer)
            try:
                yield given
            finally:
                try:
                    await given.service.close()
                except OSError as failure:
                    # Only the exact error already observed by the control is
                    # acknowledged; every other cleanup error escapes.
                    if failure is not given.observed_failure:
                        raise
    finally:
        try:
            if files is not None:
                files.close()
        finally:
            try:
                await world.hub.stop()
            finally:
                await world.streams.aclose()
                await world.http.aclose()
            assert world.hub.live_tasks == world.hub.leaked_tasks == 0
            assert world.streams.live_sessions == ()


def bind_market(given: LabelServiceWorld) -> None:
    exchange = given.world.bundle.exchange_time
    assert isinstance(exchange, ObservedExchangeTime)
    given.service.bind_market(given.world.hub, PackPolicy(COUNTS), exchange)


def assert_closed_and_no_label(given: LabelServiceWorld) -> None:
    service = given.service
    assert service.runtime._closed
    assert service.server.closing
    assert service._event_task is None
    assert service.runtime.journal._file_fd is service.runtime.journal._dir_fd is None
    assert service._packs is not None
    assert service._packs._fd is None
    assert not (given.endpoint / "brain.sock").exists()
    with BrainJournal.open(
        given.journal_dir, given.world.clock, state_digest=provider_state_digest
    ) as reopened:
        entries = reopened.replay()
        assert not any(isinstance(entry.record, OutcomeLabelRecordV2) for entry in entries)
        assert all(entry in entries for entry in given.original.entries)


@pytest.mark.parametrize("schedule", ["cancel_start", "external_close", "late_bind"])
def test_initial_label_io_is_joined_before_start_or_close_retires(  # noqa: PLR0915 -- Keep the actual blocked read, both close joiners and terminal descriptor proof in one control.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, schedule: str
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- Same retained task and actual source cleanup across three entry schedules.
        async with label_service_world(tmp_path) as given:
            service, world = given.service, given.world
            original_read = world.hub.label_klines_snapshot
            cleanup_entered, cleanup_release = asyncio.Event(), asyncio.Event()
            callers: list[asyncio.Task[object] | None] = []

            async def observed_read(
                symbol: str, *, end_ms: int, limit: int
            ) -> tuple[KlinePage, int]:
                callers.append(asyncio.current_task())
                try:
                    return await original_read(symbol, end_ms=end_ms, limit=limit)
                finally:
                    cleanup_entered.set()
                    await cleanup_release.wait()

            monkeypatch.setattr(world.hub, "label_klines_snapshot", observed_read)
            world.http.hold = asyncio.Event()
            world.http.arrived.clear()
            starter = None
            if schedule == "late_bind":
                await service.start()
                bind_market(given)
            else:
                bind_market(given)
                starter = asyncio.create_task(service.start())
            closers: list[asyncio.Task[None]] = []
            market = None
            try:
                await asyncio.wait_for(world.http.arrived.wait(), WAIT_S)
                assert world.http.requests[-1].path == "/fapi/v1/klines"
                market = service._event_task
                assert market is not None
                assert callers == [market]
                assert service.daily_snapshot_result is None
                assert not service._cycle_started
                assert service.ordinary_label_result is not None
                assert service.ordinary_label_result.record_hashes == ()
                if starter is not None:
                    assert not starter.done()
                if schedule == "cancel_start":
                    assert starter is not None
                    starter.cancel()
                else:
                    closers.append(asyncio.create_task(service.close()))
                await asyncio.wait_for(cleanup_entered.wait(), WAIT_S)
                assert not market.done()
                retirement = service._closing_task
                assert retirement is not None
                assert not retirement.done()
                assert not service.runtime._closed
                assert service._labels is not None
                assert service._labels._closed
                joined = asyncio.Event()

                async def join_close() -> None:
                    joined.set()
                    await service.close()

                closers.append(asyncio.create_task(join_close()))
                await asyncio.wait_for(joined.wait(), WAIT_S)
                assert service._closing_task is retirement
                assert all(not task.done() for task in closers)
                if starter is not None:
                    assert not starter.done()
                cleanup_release.set()
                for closer in closers:
                    await asyncio.wait_for(asyncio.shield(closer), WAIT_S)
                if starter is not None:
                    with pytest.raises(asyncio.CancelledError):
                        await asyncio.wait_for(asyncio.shield(starter), WAIT_S)
                assert market.done()
                assert market.cancelled()
                assert service.ordinary_label_result.reason == "LABEL_CANCELLED"
                await service.close()
                assert_closed_and_no_label(given)
            finally:
                cleanup_release.set()
                assert world.http.hold is not None
                world.http.hold.set()
                if starter is not None and not starter.done():
                    starter.cancel()
                await asyncio.gather(
                    *closers,
                    *((starter,) if starter is not None else ()),
                    return_exceptions=True,
                )

    asyncio.run(run())


@pytest.mark.parametrize("secondary_failure", [False, True])
def test_initial_actual_read_error_and_secondary_cleanup_keep_original_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, secondary_failure: bool
) -> None:
    async def run() -> None:
        async with label_service_world(tmp_path) as given:
            service, world = given.service, given.world
            primary = OSError("declared original label read terminal")
            secondary = OSError("declared distinct runtime cleanup terminal")
            original_read, original_close = world.hub.label_klines_snapshot, service.runtime.close
            callers: list[asyncio.Task[object] | None] = []
            runtime_retired = asyncio.Event()

            async def failed_read(symbol: str, *, end_ms: int, limit: int) -> tuple[KlinePage, int]:
                callers.append(asyncio.current_task())
                await original_read(symbol, end_ms=end_ms, limit=limit)
                raise primary

            async def retired_runtime() -> None:
                await original_close()
                runtime_retired.set()
                if secondary_failure:
                    raise secondary

            monkeypatch.setattr(world.hub, "label_klines_snapshot", failed_read)
            monkeypatch.setattr(service.runtime, "close", retired_runtime)
            bind_market(given)
            with pytest.raises(OSError, match="declared original label read terminal") as observed:
                await asyncio.wait_for(service.start(), WAIT_S)
            assert observed.value is primary
            given.observed_failure = primary
            assert len(callers) == 1
            assert callers[0] is not None
            assert callers[0].done()
            assert callers[0].exception() is primary
            assert runtime_retired.is_set()
            assert primary.__cause__ is (secondary if secondary_failure else None)
            assert primary.__cause__ is not primary
            for _ in range(2):
                with pytest.raises(
                    OSError, match="declared original label read terminal"
                ) as repeated:
                    await service.close()
                assert repeated.value is primary
            assert_closed_and_no_label(given)

    asyncio.run(run())
