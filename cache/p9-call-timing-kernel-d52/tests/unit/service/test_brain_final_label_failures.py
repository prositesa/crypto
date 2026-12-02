"""Original FINAL producer failures and maximum payload over real owned test resources.

The existing actual production driver issues every model request. Its external
answers/identity are public unit DATA, not paid/native or financial authority.
No Candidate, Decision or journal line is fabricated/re-chained by this leaf.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from tests.unit.binance_read.scripted import query_of, response
from tests.unit.brain import test_final_v2_production as ingress
from tests.unit.brain.score_builders import flat_minute
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Existing short owned Unix-path fixture.
from tests.unit.brain.test_candidate_discussion_production import production_world
from tests.unit.ctl.market_source_support import native_world
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing declared unit STATUS ownership profile.
from trader.agent.brain.final_labels import final_subjects, final_target_id, final_targets
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime
from trader.agent.brain.scores import ScoreBook
from trader.config.secret_scan import brain_output_has_secret, looks_like_prompt_secret
from trader.sys.service.brain_admin import SettingsFile, snapshot
from trader.sys.service.brain_final_labels import FinalHubSource, FinalLabelProducer
from trader.sys.service.brain_packs import PackStore
from trader.sys.service.brain_snapshots import daily_score_policy
from trader_domain.brain_records import (
    MAX_LINE_BYTES,
    JournalEntry,
    LabelKind,
    OutcomeLabelRecordV3,
)
from trader_domain.brain_targets import MAX_FILL_WINDOW_S, MAX_HOLD_S, MINUTE_MS, LabelPolicy
from trader_domain.candles import KLINE_MAX_LIMIT
from trader_domain.clock import NS_PER_MS
from trader_domain.clock_service import ObservedExchangeTime
from trader_domain.contract_family import ContractVenue

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable
    from pathlib import Path

    import pytest

    from tests.unit.ctl.market_source_support import NativeWorld
    from trader.adapters.base.transport import HttpRequest, HttpResponse
    from trader.agent.brain.final_labels import FinalLabelSubject
    from trader.config.settings import Settings
    from trader_domain.brain_final_label_state import FinalLabelTargetV1
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_records import JournalRecord


MINUTE_S = 60


@dataclass
class FinalWorld:
    world: NativeWorld
    journal: BrainJournal
    packs: PackStore
    files: SettingsFile
    runtime: BrainRuntime
    base: Settings
    owner: FinalLabelProducer
    subject: FinalLabelSubject
    targets: tuple[FinalLabelTargetV1, ...]
    original: tuple[JournalEntry, ...]
    directory: Path
    handler: Callable[[HttpRequest], HttpResponse]
    reads: list[tuple[int, int]]


@asynccontextmanager
async def final_world(  # noqa: PLR0915 -- One original production prefix and reopened native market/file lifetime.
    tmp_path: Path, root: Path, patch: pytest.MonkeyPatch, *, maximum: bool = False
) -> AsyncIterator[FinalWorld]:
    issued = tmp_path / "issued"
    issued.mkdir(mode=0o700)
    with patch.context() as ingress_patch:
        original_answer = ingress.final_v2_answer

        def answer(pack: EvidencePack, mode: ingress.FinalMode) -> dict[str, object]:
            result = original_answer(pack, mode)
            if maximum:
                result["horizon"] = {"timeframe": "1h", "max_hold_min": MAX_HOLD_S // MINUTE_S}
                entry = dict(cast("dict[str, object]", result["entry"]))
                entry["ttl_min"] = MAX_FILL_WINDOW_S // MINUTE_S
                result["entry"] = entry
                result["valid_for_min"] = MAX_FILL_WINDOW_S // MINUTE_S
                authority = dict(cast("dict[str, object]", result["authority"]))
                authority["valid_until_utc_ms"] = pack.as_of_exch_ms + MAX_FILL_WINDOW_S * 1000
                result["authority"] = authority
            return result

        ingress_patch.setattr(ingress, "final_v2_answer", answer)
        async with production_world(issued, root) as (given, cycle, pack, boundary):
            run = await ingress.drive(given, cycle, pack, boundary)
            decision = ingress.actual_decision(given.journal.replay(), run)
            original = given.journal.replay()
            selected = final_subjects(original, given.store.get)
            assert len(selected.subjects) == 1
            subject = selected.subjects[0]
            assert subject.decision == decision
            targets, _ = final_targets(subject)
            assert any(target.barrier is not None for target in targets)
            base = given.files._base
            ready = max(target.end_ms for target in targets) + LabelPolicy().embargo_s * 1000
    world = native_world()
    owner = files = runtime = None
    try:
        world.clock.advance_ns(ready * NS_PER_MS - world.clock.now_utc_ns())
        assert await world.hub._universe.read_once(ContractVenue.USD_M)
        assert await world.hub._universe.read_once(ContractVenue.COIN_M)
        report = await world.bundle.service.refresh_round()
        assert report.installed == report.attempted == world.bundle.service.policy.sample_count
        reads: list[tuple[int, int]] = []

        def bars(request: HttpRequest) -> HttpResponse:
            query = query_of(request)
            assert query["symbol"] == subject.answer.symbol
            assert query["interval"] == "1m"
            end, count = int(query["endTime"]) + 1, int(query["limit"])
            reads.append((end, count))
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
                    for bar in (
                        flat_minute(at) for at in range(end - count * MINUTE_MS, end, MINUTE_MS)
                    )
                ]
            )

        world.http.on("/fapi/v1/klines", bars)
        with (
            BrainJournal.open(
                issued / "journal", world.clock, state_digest=provider_state_digest
            ) as journal,
            PackStore(issued / "packs") as packs,
        ):
            assert journal.replay() == original
            files = SettingsFile(issued / "settings", journal, base)
            policy, models = snapshot(base)
            runtime = BrainRuntime(
                journal,
                world.clock,
                policy,
                {},
                models,
                prompt_guard=looks_like_prompt_secret,
                output_guard=brain_output_has_secret,
                charter_hash=None,
            )
            exchange = world.bundle.exchange_time
            assert isinstance(exchange, ObservedExchangeTime)
            active_files = files
            owner = FinalLabelProducer(
                journal,
                world.clock,
                load_pack=packs.get,
                source=FinalHubSource(world.hub, exchange),
                score_book=ScoreBook(
                    journal,
                    world.clock,
                    load_pack=packs.get,
                    policy=lambda: daily_score_policy(active_files),
                ),
            )
            try:
                yield FinalWorld(
                    world,
                    journal,
                    packs,
                    files,
                    runtime,
                    base,
                    owner,
                    subject,
                    targets,
                    original,
                    issued,
                    bars,
                    reads,
                )
            finally:
                owner.close()
                await runtime.close()
                files.close()
    finally:
        if owner is not None:
            owner.close()
        try:
            if runtime is not None:
                await runtime.close()
        finally:
            if files is not None:
                files.close()
            try:
                await world.hub.stop()
            finally:
                await world.streams.aclose()
                await world.http.aclose()
        assert world.hub.live_tasks == world.hub.leaked_tasks == 0


def final_entries(source: FinalWorld) -> tuple[JournalEntry, ...]:
    return tuple(
        entry for entry in source.journal.replay() if isinstance(entry.record, OutcomeLabelRecordV3)
    )


def test_actual_final_rest_failure_does_not_starve_other_mature_targets(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with final_world(tmp_path, owned_status_files, monkeypatch) as source:
            first, *healthy = source.targets
            assert first.direction is not None
            failed = (first.end_ms, first.horizon_s // MINUTE_S)
            attempts: list[tuple[int, int]] = []

            def answer(request: HttpRequest) -> HttpResponse:
                query = query_of(request)
                key = (int(query["endTime"]) + 1, int(query["limit"]))
                attempts.append(key)
                if key == failed:
                    return response(
                        {"code": -1000, "msg": "synthetic independent FINAL read fault"}, status=500
                    )
                return source.handler(request)

            source.world.http.on("/fapi/v1/klines", answer)
            result = await source.owner.advance()
            expected = {final_target_id(source.subject, target) for target in healthy}
            published = final_entries(source)
            assert {
                entry.record.label_id
                for entry in published
                if isinstance(entry.record, OutcomeLabelRecordV3)
            } == expected, (attempts, result.reason)
            assert set(result.record_hashes) == {entry.record_hash for entry in published}
            saved, read_count = tuple(entry.line() for entry in published), len(source.reads)
            repeated = await source.owner.advance()
            assert repeated.record_hashes == ()
            assert len(source.reads) == read_count
            assert tuple(entry.line() for entry in final_entries(source)) == saved
        with BrainJournal.open(
            source.directory / "journal", source.world.clock, state_digest=provider_state_digest
        ) as reopened:
            assert (
                tuple(
                    entry.line()
                    for entry in reopened.replay()
                    if isinstance(entry.record, OutcomeLabelRecordV3)
                )
                == saved
            )

    asyncio.run(run())


def test_actual_final_close_during_rest_failure_reports_closed_and_never_continues(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with final_world(tmp_path, owned_status_files, monkeypatch) as source:
            attempts = 0

            def answer(_request: HttpRequest) -> HttpResponse:
                nonlocal attempts
                attempts += 1
                source.owner.close()
                return response(
                    {"code": -1121, "msg": "synthetic terminal FINAL read fault"}, status=400
                )

            source.world.http.on("/fapi/v1/klines", answer)
            result = await source.owner.advance()
            assert result.reason == "FINAL_LABEL_CLOSED"
            assert attempts == 1
            assert result.record_hashes == ()
            assert final_entries(source) == ()
            again = await source.owner.advance()
            assert again.reason == "FINAL_LABEL_CLOSED"
            assert attempts == 1

    asyncio.run(run())


def test_actual_maximum_final_barrier_uses_two_pages_fits_line_and_reopens(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> None:
    async def run() -> None:
        async with final_world(tmp_path, owned_status_files, monkeypatch, maximum=True) as source:
            target = next(target for target in source.targets if target.barrier is not None)
            assert target.barrier is not None
            assert target.barrier.max_hold_s == MAX_HOLD_S
            assert target.barrier.fill_window_s == MAX_FILL_WINDOW_S
            minutes = (MAX_HOLD_S + MAX_FILL_WINDOW_S) // MINUTE_S
            append = source.journal.append
            measured: list[int] = []

            def measured_append(record: JournalRecord) -> JournalEntry:
                if (
                    isinstance(record, OutcomeLabelRecordV3)
                    and record.label_kind is LabelKind.BARRIER
                ):
                    size = len(JournalEntry.seal(source.journal.tip, record).line())
                    measured.append(size)
                    request.node.user_properties.append(
                        ("final_maximum_barrier_encoded_bytes", size)
                    )
                    assert size <= MAX_LINE_BYTES, (size, MAX_LINE_BYTES)
                return append(record)

            monkeypatch.setattr(source.journal, "append", measured_append)
            result = await source.owner.advance()
            assert result.reason is None
            barrier = next(
                entry
                for entry in final_entries(source)
                if isinstance(entry.record, OutcomeLabelRecordV3)
                and entry.record.label_kind is LabelKind.BARRIER
            )
            assert isinstance(barrier.record, OutcomeLabelRecordV3)
            pages = barrier.record.evidence.pages
            assert tuple(page.requested_limit for page in pages) == (
                KLINE_MAX_LIMIT,
                minutes - KLINE_MAX_LIMIT,
            )
            assert sum(len(page.bars) for page in pages) == minutes
            assert all((page.end_ms + 1, page.requested_limit) in source.reads for page in pages)
            assert len(barrier.record.evidence.completion_mono_ns) == len(pages)
            encoded = len(barrier.line())
            assert measured == [encoded]
            assert encoded <= MAX_LINE_BYTES, (encoded, MAX_LINE_BYTES)
            saved = barrier.line()
        with BrainJournal.open(
            source.directory / "journal", source.world.clock, state_digest=provider_state_digest
        ) as reopened:
            assert any(entry.line() == saved for entry in reopened.replay())

    asyncio.run(run())
