"""Actual issued FINAL → physical journal → native Hub reader → hypothetical truth.

Providers, identity and model replies are declared public unit DATA from the
existing production driver. No Decision/Candidate/Prediction is inserted here;
no paid/native execution, protected credential or source authority is claimed.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.scripted import query_of, response
from tests.unit.brain import pack_builders as packs
from tests.unit.brain import test_final_v2_production as ingress
from tests.unit.brain.score_builders import flat_minute
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Same private short Unix-path fixture.
from tests.unit.brain.test_candidate_discussion_production import production_world
from tests.unit.ctl.market_source_support import native_world
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing explicitly synthetic STATUS profile.
from trader.agent.brain.final_labels import final_subjects, final_targets
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.scores import ScoreBook, score_books
from trader.sys.service.brain_final_labels import FinalHubSource, FinalLabelProducer
from trader.sys.service.brain_packs import PackStore
from trader.sys.service.brain_snapshots import daily_score_policy
from trader_domain.brain_catalog import Role
from trader_domain.brain_final_label_state import FINAL_MAX_PAGE_COUNT
from trader_domain.brain_ids import final_label_id_of, label_id_of
from trader_domain.brain_records import LabelKind, OutcomeLabelRecordV3, ScoreRecord, read_entry
from trader_domain.brain_targets import CLIMATOLOGY_HORIZONS_S, MINUTE_MS, LabelPolicy
from trader_domain.clock import NS_PER_MS
from trader_domain.clock_service import ObservedExchangeTime
from trader_domain.contract_family import ContractVenue

if TYPE_CHECKING:
    from pathlib import Path

    from trader.adapters.base.transport import HttpRequest, HttpResponse
    from trader.agent.brain.final_labels import FinalLabelSubject
    from trader_domain.brain_final_label_state import FinalLabelEvidenceV1, FinalLabelTargetV1
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_records import ExchangeTimingV1


HOUR_S = 3600
FOUR_HOURS_S = 14400


@pytest.mark.parametrize(
    ("mode", "delay", "conditional", "cancel"),
    [
        ("entry", False, False, False),
        ("no_trade", False, False, False),
        ("no_trade", True, False, False),
        ("entry", False, True, False),
        ("secret", False, False, False),
        ("entry", False, False, True),
    ],
)
def test_actual_final_is_labelled_after_real_source_arrival_and_reopens(  # noqa: C901, PLR0915 -- One original production/restart/market prefix supplies all source cases.
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: ingress.FinalMode,
    *,
    delay: bool,
    conditional: bool,
    cancel: bool,
) -> None:
    async def run() -> None:  # noqa: C901, PLR0912, PLR0915 -- Same actual source and cleanup through cancellation and reopen, without a donated Decision.
        original_answer = ingress.final_v2_answer
        async with production_world(tmp_path, owned_status_files) as (given, cycle, pack, boundary):
            delayed = False

            def answer(pack: EvidencePack, mode: ingress.FinalMode) -> dict[str, object]:
                nonlocal delayed
                if delay and not delayed:
                    given.clock.advance_ns(MINUTE_MS * NS_PER_MS)
                    delayed = True
                result = original_answer(pack, mode)
                if conditional:
                    result["triggers"] = [
                        packs.trigger(
                            "PRICE_CROSS",
                            direction="ABOVE",
                            level="67000",
                            price_source="LAST",
                            confirm="TOUCH",
                        )
                    ]
                return result

            monkeypatch.setattr(ingress, "final_v2_answer", answer)
            produced = await ingress.drive(given, cycle, pack, boundary, mode=mode)
            decision = ingress.actual_decision(given.journal.replay(), produced)
            original = given.journal.replay()
            before_bytes = tuple(entry.line() for entry in original)
            selected = final_subjects(original, given.store.get)
            policy = daily_score_policy(given.files)
            if mode == "secret":
                assert selected.subjects == ()
                assert selected.unavailable
                ready_ms = pack.as_of_exch_ms + FOUR_HOURS_S * 1000
            else:
                assert len(selected.subjects) == 1
                subject = selected.subjects[0]
                assert subject.decision == decision
                targets, unavailable = final_targets(subject)
                assert [target.horizon_s for target in targets if target.direction is not None] == [
                    HOUR_S,
                    FOUR_HOURS_S,
                ]
                if mode == "no_trade" or conditional:
                    assert all(target.barrier is None for target in targets)
                    assert unavailable
                ready_ms = max(target.end_ms for target in targets) + LabelPolicy().embargo_s * 1000
        # The original Runtime and file owners have really closed. Reopening with
        # this market owner's clock is a restart, not a re-chained copied journal.
        source = native_world()
        owner = None
        reads: list[tuple[int, int]] = []
        try:
            source.clock.advance_ns(ready_ms * NS_PER_MS - source.clock.now_utc_ns())
            assert await source.hub._universe.read_once(ContractVenue.USD_M)
            assert await source.hub._universe.read_once(ContractVenue.COIN_M)

            def bars(request: HttpRequest) -> HttpResponse:
                query = query_of(request)
                assert query["symbol"] == "BTCUSDT"
                assert query["interval"] == "1m"
                end, count = int(query["endTime"]) + 1, int(query["limit"])
                reads.append((end, count))
                rows = tuple(
                    flat_minute(at) for at in range(end - count * MINUTE_MS, end, MINUTE_MS)
                )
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
                        for bar in rows
                    ]
                )

            source.http.on("/fapi/v1/klines", bars)
            report = await source.bundle.service.refresh_round()
            assert report.installed == report.attempted == source.bundle.service.policy.sample_count
            exchange = source.bundle.exchange_time
            assert isinstance(exchange, ObservedExchangeTime)
            with (
                BrainJournal.open(
                    tmp_path / "journal", source.clock, state_digest=provider_state_digest
                ) as journal,
                PackStore(tmp_path / "packs") as stored,
            ):
                assert tuple(entry.line() for entry in journal.replay()) == before_bytes
                book = ScoreBook(journal, source.clock, load_pack=stored.get, policy=lambda: policy)
                reader = FinalHubSource(source.hub, exchange)
                owner = FinalLabelProducer(
                    journal,
                    source.clock,
                    load_pack=stored.get,
                    source=reader,
                    score_book=book,
                )
                if cancel:
                    read = reader.read
                    entered, release = asyncio.Event(), asyncio.Event()
                    attempts = 0

                    async def held_read(
                        subject: FinalLabelSubject, target: FinalLabelTargetV1
                    ) -> tuple[FinalLabelEvidenceV1, ExchangeTimingV1] | None:
                        nonlocal attempts
                        attempts += 1
                        if attempts == len(CLIMATOLOGY_HORIZONS_S):
                            entered.set()
                            await release.wait()
                        return await read(subject, target)

                    monkeypatch.setattr(reader, "read", held_read)
                    running = asyncio.create_task(owner.advance())
                    try:
                        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            await entered.wait()
                        running.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await running
                    finally:
                        release.set()
                        if not running.done():
                            running.cancel()
                        await asyncio.gather(running, return_exceptions=True)
                    assert owner.last_run.reason == "FINAL_LABEL_CANCELLED"
                    assert len(owner.last_run.label_ids) == 1
                    assert (
                        len(
                            tuple(
                                entry
                                for entry in journal.replay()
                                if isinstance(entry.record, OutcomeLabelRecordV3)
                            )
                        )
                        == 1
                    )
                result = await owner.advance()
                assert result.reason is None
                labels = tuple(
                    entry.record
                    for entry in journal.replay()
                    if isinstance(entry.record, OutcomeLabelRecordV3)
                )
                assert all(label.subject_id == decision.decision_id for label in labels)
                assert (
                    tuple(entry.line() for entry in journal.replay()[: len(original)])
                    == before_bytes
                )
                if mode == "secret":
                    assert labels == ()
                    assert reads == []
                    assert owner.scored == ()
                    assert owner.paired == ()
                else:
                    direction = tuple(
                        label for label in labels if label.label_kind is LabelKind.DIRECTION
                    )
                    assert tuple(label.horizon_s for label in direction) == CLIMATOLOGY_HORIZONS_S
                    assert len(owner.scored) == len(direction)
                    assert all(row.cell.role is Role.FINAL for row in owner.scored)
                    assert all(row.label.available.exchange_ms is not None for row in owner.scored)
                    assert all(
                        pair.reason == ("UNPAIRED_EVENT_REFERENCE" if delay else None)
                        for pair in owner.paired
                    )
                    assert owner.last_score is not None
                    assert owner.last_score.reason is None
                    assert any(
                        isinstance(entry.record, ScoreRecord)
                        and entry.record.score.cell.role is Role.FINAL
                        for entry in journal.replay()
                    )
                    actual_cut = reader.observe().exchange_ms
                    assert actual_cut is not None
                    computed = score_books(
                        journal.replay(),
                        load_pack=stored.get,
                        as_of_ms=actual_cut,
                        at_utc_ns=source.clock.now_utc_ns(),
                        policy=policy,
                    )
                    assert computed.calibration is not None
                    assert any(
                        cell.cell.role is Role.FINAL for cell in computed.calibration.snapshot.cells
                    )
                    if mode == "entry" and not conditional:
                        assert any(label.label_kind is LabelKind.BARRIER for label in labels)
                        assert any(
                            row.reason == "FINAL_BARRIER_PROBABILITY_SEMANTICS_UNAVAILABLE"
                            for row in owner.unavailable
                        )
                    assert all(read_entry(entry.line()) == entry for entry in journal.replay())
                    for label in labels:
                        assert label.label_id != label_id_of(
                            label.subject_id, label.horizon_s, label.target_version
                        )
                        assert label.interpretation == "HYPOTHETICAL"
                before = journal.replay()
                read_count = len(reads)
                repeat = await owner.advance()
                assert repeat.label_ids == repeat.record_hashes == ()
                assert journal.replay() == before
                assert len(reads) == read_count
                owner.close()
                again = await owner.advance()
                assert again.reason == "FINAL_LABEL_CLOSED"
            with BrainJournal.open(
                tmp_path / "journal", source.clock, state_digest=provider_state_digest
            ) as reopened:
                assert reopened.replay() == before
        finally:
            if owner is not None:
                owner.close()
            try:
                await source.hub.stop()
            finally:
                await source.streams.aclose()
                await source.http.aclose()
        assert source.hub.live_tasks == source.hub.leaked_tasks == 0

    asyncio.run(run())


def test_direction_and_barrier_ids_never_alias_legacy_at_the_same_horizon() -> None:
    from trader_domain.brain_ids import decision_id_of, episode_id_of  # noqa: PLC0415 -- These are pure existing ID helpers, not an execution fixture.

    subject = decision_id_of(episode_id_of(packs.CYCLE, "BTCUSDT"))
    direction = final_label_id_of(subject, "DIRECTION", HOUR_S, 1)
    barrier = final_label_id_of(subject, "BARRIER", HOUR_S, 1)
    assert direction != barrier
    assert direction != label_id_of(subject, HOUR_S, 1)
    assert FINAL_MAX_PAGE_COUNT == 2
