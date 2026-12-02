"""Ordinary labels through the actual service market owner, over synthetic DATA.

The forecast fixture supplies original compiled-call/target DATA. The existing
Hub, metered REST parser and bundle clock supply the actual label read and its
availability. No model, paid request, session calendar or producer is replaced.
"""

from __future__ import annotations

import asyncio
import os
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.scripted import query_of, response
from tests.unit.brain import score_builders
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Same actual private Unix-socket fixture.
from tests.unit.brain.test_original_timing_labels import timed_forecast_chain
from tests.unit.brain.test_pack_builder import COUNTS
from tests.unit.config.support import valid_bootstrap
from tests.unit.ctl.market_source_support import native_world
from tests.unit.marketdata.candlekit import make_history_settings
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.labels import plan_labels
from trader.agent.brain.pack import PackPolicy
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime
from trader.config.secret_scan import looks_like_prompt_secret
from trader.config.settings import build_settings
from trader.marketdata.events import MarketEvent, MarketEventKind
from trader.sys.service.brain import BrainService
from trader.sys.service.brain_admin import SettingsFile, snapshot
from trader.sys.service.brain_packs import PackStore
from trader.sys.service.server import BRAIN_PARENT_MODE, BrainServer
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    CycleFinishedRecord,
    CycleStartedRecordV3,
    ExchangeTimingV1,
    OutcomeLabelRecord,
    OutcomeLabelRecordV2,
)
from trader_domain.brain_targets import (
    MINUTE_MS,
    SECOND_MS,
    LabelPolicy,
    LabelStatus,
    reference_open_ms,
)
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.clock import NS_PER_MS
from trader_domain.clock_service import ObservedExchangeTime
from trader_domain.contract_family import ContractFamily

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from trader.adapters.base.transport import HttpRequest, HttpResponse


WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


class Log:
    def emit(self, event: str, **fields: str | int | None) -> None:
        del event, fields


async def market_turn(event: asyncio.Event, owner: asyncio.Task[None]) -> None:
    """Await a real owner boundary, surfacing its original error immediately."""
    waiting = asyncio.create_task(event.wait())
    try:
        completed, _ = await asyncio.wait(
            (waiting, owner), timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
        )
        assert completed, "actual market owner did not reach its next event receive"
        if owner in completed:
            owner.result()
            raise AssertionError("actual market owner ended before its next event receive")
        assert waiting.result()
    finally:
        if not waiting.done():
            waiting.cancel()
        await asyncio.gather(waiting, return_exceptions=True)


def test_actual_market_wake_labels_closed_ordinary_forecasts_and_reopens(  # noqa: PLR0915 -- One original eligibility/market-owner/durable-reopen causal.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    declaration = timed_forecast_chain()
    world = native_world(history=make_history_settings())
    # Fixed forecast unit DATA precede this actual bundle lifetime. This moves
    # the test clock only; availability below comes from its actual owned read.
    world.clock.advance_ns(declaration.finish.record.at_utc_ns - world.clock.now_utc_ns())
    world.load()
    journal_dir, pack_dir, settings_dir, endpoint = (
        tmp_path / name for name in ("journal", "packs", "settings", "endpoint")
    )
    for directory in (journal_dir, pack_dir, settings_dir):
        directory.mkdir(mode=0o700)
    endpoint.mkdir(mode=BRAIN_PARENT_MODE)
    endpoint.chmod(BRAIN_PARENT_MODE)

    async def run() -> None:  # noqa: PLR0915 -- One original journal/service/Hub ownership lifetime.
        service: BrainService | None = None
        files: SettingsFile | None = None
        try:
            report = await world.bundle.service.refresh_round()
            assert report.installed == report.attempted == world.bundle.service.policy.sample_count
            exchange = world.bundle.exchange_time
            assert isinstance(exchange, ObservedExchangeTime)
            with (
                BrainJournal.open(
                    journal_dir, world.clock, state_digest=provider_state_digest
                ) as journal,
                PackStore(pack_dir) as packs,
            ):
                original = timed_forecast_chain(journal=journal)
                assert original.entries == journal.replay()
                actual = {entry.record_hash: entry for entry in journal.replay()}
                for entry in (
                    original.start,
                    original.plan,
                    original.dispatch,
                    original.call,
                    original.finish,
                ):
                    assert actual[entry.record_hash] == entry
                assert isinstance(original.start.record, CycleStartedRecordV3)
                assert isinstance(original.plan.record, AiCallPlannedRecord)
                assert isinstance(original.dispatch.record, AiDispatchRecordV3)
                assert isinstance(original.call.record, AiCallRecordV3)
                assert isinstance(original.finish.record, CycleFinishedRecord)
                assert original.plan.record.started_record_hash == original.start.record_hash
                assert original.dispatch.record.planned_record_hash == original.plan.record_hash
                assert original.call.record.dispatch_record_hash == original.dispatch.record_hash
                assert original.finish.record.started_record_hash == original.start.record_hash
                assert (
                    original.finish.record.requests[0].result_record_hash
                    == original.call.record_hash
                )
                label_policy = LabelPolicy()
                start = reference_open_ms(original.predictions[0].receipt_exch_ms)
                horizons = original.start.record.horizons_s
                ends = {start + horizon * SECOND_MS: horizon // 60 for horizon in horizons}
                ready = max(ends) + label_policy.embargo_s * SECOND_MS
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
                service.bind_market(world.hub, PackPolicy(COUNTS), exchange)
                events = service._events
                assert events is not None
                original_get = events.get
                entered, advanced = asyncio.Event(), asyncio.Event()
                receives = 0

                async def traced_get() -> MarketEvent:
                    nonlocal receives
                    receives += 1
                    (entered if receives == 1 else advanced).set()
                    return await original_get()

                # Observe the SAME subscription's next receive after the owner
                # finishes one real notification turn; do not supply its event.
                monkeypatch.setattr(events, "get", traced_get)
                await service.start()
                owner = service._event_task
                assert owner is not None
                await market_turn(entered, owner)
                assert runtime.forecast_routes() == ()
                assert not any(
                    isinstance(entry.record, (OutcomeLabelRecord, OutcomeLabelRecordV2))
                    for entry in journal.replay()
                )
                before = ExchangeTimingV1.from_owned(exchange.observe())
                assert before.exchange_ms is not None
                assert before.exchange_ms < ready
                world.clock.advance_ns((ready - before.exchange_ms) * NS_PER_MS)
                await world.bundle.service.refresh_round()

                def answer(request: HttpRequest) -> HttpResponse:
                    query = query_of(request)
                    assert query["symbol"] in original.pack.symbol_names()
                    assert query["interval"] == "1m"
                    end = int(query["endTime"]) + 1
                    count = ends[end]
                    assert int(query["limit"]) == count
                    bars = tuple(
                        score_builders.flat_minute(at) for at in range(start, end, MINUTE_MS)
                    )
                    assert len(bars) == count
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
                            for bar in bars
                        ]
                    )

                world.http.on("/fapi/v1/klines", answer)
                captured: dict[str, tuple[Candle, ...]] = {}
                for symbol in original.pack.symbol_names():
                    listing = world.hub.view.symbol(symbol)
                    assert listing is not None
                    assert listing.record.family is ContractFamily.CRYPTO_PERPETUAL
                    page, completed = await world.hub.label_klines_snapshot(
                        symbol, end_ms=max(ends) - 1, limit=ends[max(ends)]
                    )
                    available = ExchangeTimingV1.from_owned(exchange.observe())
                    assert available.observation is not None
                    assert completed <= available.observation.monotonic_ns
                    assert available.exchange_ms is not None
                    assert available.exchange_ms >= ready
                    captured[symbol] = tuple(
                        Candle.from_bar(
                            symbol=symbol,
                            timeframe=Timeframe.M1,
                            kind=CandleKind.TRADE,
                            source=CandleSource.REST,
                            bar=bar,
                            closed=True,
                        )
                        for bar in page.bars
                    )
                available = ExchangeTimingV1.from_owned(exchange.observe())
                assert available.exchange_ms is not None
                # Pure eligibility proof only: these source bars are not given
                # to a replacement producer and no label is manually appended.
                expected = plan_labels(
                    journal.replay(),
                    load_pack=packs.get,
                    candles=lambda symbol, first, last: tuple(
                        bar for bar in captured[symbol] if first <= bar.open_time_ms < last
                    ),
                    now_ms=available.exchange_ms,
                    at_utc_ns=world.clock.now_utc_ns(),
                    policy=label_policy,
                )
                assert len(expected) == len(original.predictions) * len(horizons)
                assert all(label.status is LabelStatus.RESOLVED for label in expected)
                assert (
                    world.hub._broker.publish(
                        MarketEvent(
                            kind=MarketEventKind.INVALIDATED,
                            as_of_mono_ns=world.clock.monotonic_ns(),
                            detail="ordinary-label-maturity-control",
                        )
                    )
                    == 1
                )
                await market_turn(advanced, owner)
                labels = tuple(
                    entry
                    for entry in journal.replay()
                    if isinstance(entry.record, (OutcomeLabelRecord, OutcomeLabelRecordV2))
                )
                assert {
                    entry.record.label_id
                    for entry in labels
                    if isinstance(entry.record, (OutcomeLabelRecord, OutcomeLabelRecordV2))
                } == {label.label_id for label in expected}, (
                    "actual market owner must durably label the mature original predictions"
                )
                saved = tuple(entry.line() for entry in labels)
                await service.close()
                service = None
            with BrainJournal.open(
                journal_dir, world.clock, state_digest=provider_state_digest
            ) as reopened:
                assert (
                    tuple(
                        entry.line()
                        for entry in reopened.replay()
                        if isinstance(entry.record, (OutcomeLabelRecord, OutcomeLabelRecordV2))
                    )
                    == saved
                )
        finally:
            try:
                if service is not None:
                    await service.close()
            finally:
                if files is not None:
                    files.close()
                try:
                    await world.hub.stop()
                finally:
                    await world.streams.aclose()
                    await world.http.aclose()
                assert world.hub.live_tasks == world.hub.leaked_tasks == 0
                assert world.streams.live_sessions == ()

    asyncio.run(run())
