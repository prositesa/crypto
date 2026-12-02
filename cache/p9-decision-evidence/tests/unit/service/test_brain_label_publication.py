"""Actual Hub arrival, durable ordinary labels and point-in-time learning controls."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.scripted import query_of, response
from tests.unit.brain.score_builders import flat_minute
from tests.unit.brain.test_original_timing_labels import timed_forecast_chain
from tests.unit.config.support import valid_bootstrap
from tests.unit.ctl.market_source_support import native_world
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.labels import plan_labels
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime
from trader.agent.brain.scores import scored_join
from trader.config.secret_scan import looks_like_prompt_secret
from trader.config.settings import build_settings
from trader.sys.service.brain_admin import SettingsFile, snapshot
from trader.sys.service.brain_labels import OrdinaryLabelOwner, production_labels
from trader.sys.service.brain_packs import PackStore
from trader_domain.brain_calibration_cohort import reduce_original_calibration_records
from trader_domain.brain_records import (
    JournalEntry,
    OutcomeLabelRecord,
    OutcomeLabelRecordV2,
    ScoreRecord,
    read_entry,
)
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


@dataclass
class LabelWorld:
    world: NativeWorld
    original: TimedForecastChain
    journal: BrainJournal
    packs: PackStore
    owner: OrdinaryLabelOwner
    ready_ms: int
    reads: list[tuple[str, int]]


@asynccontextmanager
async def labelled_world(tmp_path: Path) -> AsyncIterator[LabelWorld]:
    declaration = timed_forecast_chain()
    world = native_world()
    world.clock.advance_ns(declaration.finish.record.at_utc_ns - world.clock.now_utc_ns())
    # ``load`` owns a loop; use the same original universe producers in this loop.
    assert await world.hub._universe.read_once(ContractVenue.USD_M)
    assert await world.hub._universe.read_once(ContractVenue.COIN_M)
    journal_dir, pack_dir, settings_dir = (
        tmp_path / name for name in ("journal", "packs", "settings")
    )
    for path in (journal_dir, pack_dir, settings_dir):
        path.mkdir(mode=0o700)
    files = None
    owner = None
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
            exchange = world.bundle.exchange_time
            assert isinstance(exchange, ObservedExchangeTime)
            owner = production_labels(runtime, files, packs, world.hub, exchange)
            start = reference_open_ms(original.predictions[0].receipt_exch_ms)
            ready = start + 14400 * 1000 + LabelPolicy().embargo_s * 1000
            reads: list[tuple[str, int]] = []

            def answer(request: HttpRequest) -> HttpResponse:
                query = query_of(request)
                end, count = int(query["endTime"]) + 1, int(query["limit"])
                assert query["symbol"] in original.pack.symbol_names()
                assert query["interval"] == "1m"
                assert count in (60, 240)
                assert end == start + count * MINUTE_MS
                reads.append((query["symbol"], count))
                bars = tuple(flat_minute(at) for at in range(start, end, MINUTE_MS))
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
            yield LabelWorld(world, original, journal, packs, owner, ready, reads)
    finally:
        if owner is not None:
            owner.close()
        if files is not None:
            files.close()
        try:
            await world.hub.stop()
        finally:
            await world.streams.aclose()
            await world.http.aclose()
        assert world.hub.live_tasks == world.hub.leaked_tasks == 0
        assert world.streams.live_sessions == ()


async def mature(source: LabelWorld) -> None:
    # Supplied test clock movement is DATA. Availability comes from the actual
    # refreshed owner and its post-response observation, never from this value.
    source.world.clock.advance_ns(
        source.ready_ms * NS_PER_MS + 50_000 * NS_PER_MS - source.world.clock.now_utc_ns()
    )
    report = await source.world.bundle.service.refresh_round()
    assert report.installed == report.attempted == source.world.bundle.service.policy.sample_count


def test_actual_arrival_is_learning_cut_and_survives_reopen(tmp_path: Path) -> None:
    async def run() -> None:
        async with labelled_world(tmp_path) as source:
            before = await source.owner.advance()
            assert before.reason == "LABEL_EXCHANGE_OBSERVATION_UNAVAILABLE"
            assert source.reads == []
            await mature(source)
            result = await source.owner.advance()
            assert result.reason is None
            assert len(result.label_ids) == 4
            entries = source.journal.replay()
            published = tuple(
                entry for entry in entries if isinstance(entry.record, OutcomeLabelRecordV2)
            )
            assert len(published) == 4
            by_hash = {entry.record_hash: entry for entry in entries}
            cuts: list[int] = []
            expected: dict[tuple[str, int], int] = {}
            for entry in published:
                label = entry.record
                assert isinstance(label, OutcomeLabelRecordV2)
                assert read_entry(entry.line()) == entry
                assert label.available.exchange_ms is not None
                assert label.available.observation is not None
                assert label.available.exchange_ms > label.ready_ms
                assert label.evidence.completion_mono_ns <= label.available.observation.monotonic_ns
                assert by_hash[label.prediction_record_hash].record in source.original.predictions
                cuts.append(label.available.exchange_ms)
                expected[label.subject_id, label.horizon_s] = label.available.exchange_ms
            assert (
                scored_join(entries, load_pack=source.packs.get, as_of_ms=min(cuts) - 1).rows == ()
            )
            joined = scored_join(entries, load_pack=source.packs.get, as_of_ms=max(cuts))
            assert len(joined.rows) == 4
            assert all(
                row.row.resolved_ms == expected[row.prediction.prediction_id, row.cell.horizon_s]
                for row in joined.rows
            )
            assert any(isinstance(entry.record, ScoreRecord) for entry in entries)
            cell = joined.rows[0].cell
            audit = reduce_original_calibration_records(
                tuple(entry.line() for entry in entries),
                (source.original.pack,),
                expected_head_sha256=entries[-1].record_hash,
                cell=cell,
                cutoff_utc_ns=source.world.clock.now_utc_ns(),
            )
            assert len(audit.labels) == 4
            for item in audit.labels:
                variants = dict(item.facts)["recorded_variants"]
                assert isinstance(variants, tuple)
                for facts in variants:
                    assert isinstance(facts, tuple)
                    assert ("availability", "RECORDED") in facts
            reads = tuple(source.reads)
            score_lines = tuple(
                entry.line() for entry in entries if isinstance(entry.record, ScoreRecord)
            )
            source.world.clock.advance_ns(10 * NS_PER_MS)
            again = await source.owner.advance()
            assert again.label_ids == again.record_hashes == ()
            assert again.reason is None
            assert tuple(source.reads) == reads
            assert (
                tuple(
                    entry.line()
                    for entry in source.journal.replay()
                    if isinstance(entry.record, ScoreRecord)
                )
                == score_lines
            )
            saved = tuple(entry.line() for entry in published)
        with BrainJournal.open(
            tmp_path / "journal", source.world.clock, state_digest=provider_state_digest
        ) as reopened:
            assert (
                tuple(
                    entry.line()
                    for entry in reopened.replay()
                    if isinstance(entry.record, OutcomeLabelRecordV2)
                )
                == saved
            )

    asyncio.run(run())


def test_legacy_label_stays_readable_with_unknown_learning_availability(tmp_path: Path) -> None:
    async def run() -> None:
        async with labelled_world(tmp_path) as source:
            await mature(source)
            await source.owner.advance()
            entries = source.journal.replay()
            published = next(
                entry.record for entry in entries if isinstance(entry.record, OutcomeLabelRecordV2)
            )
            assert isinstance(published, OutcomeLabelRecordV2)
            assert published.available.exchange_ms is not None
            legacy = plan_labels(
                source.original.entries,
                load_pack=source.packs.get,
                candles=lambda symbol, first, last: tuple(
                    bar
                    for bar in published.evidence.page.candles()
                    if bar.symbol == symbol and first <= bar.open_time_ms < last
                ),
                now_ms=published.available.exchange_ms,
                at_utc_ns=source.world.clock.now_utc_ns(),
            )
            # Explicit historical pure-kernel DATA. No V2 source time is inserted
            # into a legacy record, and no label is appended to the actual owner.
            sealed = list(source.original.entries)
            for label in legacy:
                sealed.append(JournalEntry.seal(sealed[-1].record_hash, label))
            assert legacy
            assert all(type(label) is OutcomeLabelRecord for label in legacy)
            assert all(read_entry(entry.line()) == entry for entry in sealed)
            assert (
                scored_join(
                    tuple(sealed),
                    load_pack=source.packs.get,
                    as_of_ms=published.available.exchange_ms,
                ).rows
                == ()
            )
            cell = (
                scored_join(
                    entries, load_pack=source.packs.get, as_of_ms=published.available.exchange_ms
                )
                .rows[0]
                .cell
            )
            audit = reduce_original_calibration_records(
                tuple(entry.line() for entry in sealed),
                (source.original.pack,),
                expected_head_sha256=sealed[-1].record_hash,
                cell=cell,
                cutoff_utc_ns=source.world.clock.now_utc_ns(),
            )
            assert len(audit.labels) == len(legacy)
            for item in audit.labels:
                variants = dict(item.facts)["recorded_variants"]
                assert isinstance(variants, tuple)
                for facts in variants:
                    assert isinstance(facts, tuple)
                    assert ("availability", "UNKNOWN") in facts
                    assert ("available_ms", None) in facts

    asyncio.run(run())


def test_cancel_keeps_completed_labels_and_restarts_remaining_original_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with labelled_world(tmp_path) as source:
            await mature(source)
            original = source.world.hub.label_klines_snapshot
            entered, release = asyncio.Event(), asyncio.Event()
            calls = 0

            async def gated(symbol: str, *, end_ms: int, limit: int) -> tuple[KlinePage, int]:
                nonlocal calls
                calls += 1
                if calls == 2:
                    entered.set()
                    await release.wait()
                return await original(symbol, end_ms=end_ms, limit=limit)

            monkeypatch.setattr(source.world.hub, "label_klines_snapshot", gated)
            task = asyncio.create_task(source.owner.advance())
            try:
                await asyncio.wait_for(entered.wait(), WAIT_S)
                assert len(source.owner.last_run.label_ids) == 0
                first = tuple(
                    entry
                    for entry in source.journal.replay()
                    if isinstance(entry.record, OutcomeLabelRecordV2)
                )
                assert len(first) == 1
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert source.owner.last_run.record_hashes == (first[0].record_hash,)
                assert source.owner.last_run.reason == "LABEL_CANCELLED"
                release.set()
                remaining = await source.owner.advance()
                assert remaining.reason is None
                assert len(remaining.label_ids) == 3
                final = tuple(
                    entry
                    for entry in source.journal.replay()
                    if isinstance(entry.record, OutcomeLabelRecordV2)
                )
                assert len(final) == 4
                assert final[0] == first[0]
                assert len(source.reads) == 4
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
