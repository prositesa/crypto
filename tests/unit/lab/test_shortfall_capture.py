"""Original rule/risk/native fills supply economic operands without report claims.

All observations here are explicitly synthetic inputs declared before replay.
The actual kernels create FIRE, approval, matching, protection, cash and closure.
No current/fill price repairs a missing original observation or conversion.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest
from pydantic import TypeAdapter

from tests.unit.lab import FAMILY, KEY
from tests.unit.lab.management_case import FRAME, ManagementEntryCase, management_entry_case
from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE
from tests.unit.lab.test_crp3_plan import MINUTES, composer_case
from tests.unit.lab.test_financial_document import closure, references
from tests.unit.lab.test_generated_worker import generated_batch
from tests.unit.lab.test_reference_finance import finance_case
from tests.unit.lab.test_reference_lifecycle import closed_source
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.lab_bundle import JobBundle, decode_bundle
from trader_domain.lab_financial_document import LabFinancialEpisodeDocument
from trader_domain.latency_model import Profile
from trader_domain.learn_records import shortfall
from trader_domain.native_wire import decode_native_wire, native_wire
from trader_domain.replay_events import AggTradePrint, ReplayEvent, event_order_key
from trader_domain.replay_merge import ReplayClock, ReplayLoop
from trader_domain.risk_records import content_hash
from trader_domain.venue_content import core_content
from trader_domain.venue_core import LiquidityLevel, MarketFrame, VenueCore
from trader_lab import report_source
from trader_lab.finance import (
    ReferenceBook,
    ReferenceEpisodeCaptureSource,
    ReferenceFinance,
    ReferenceFinanceSnapshot,
)
from trader_lab.financial_document import financial_episode_document, financial_episode_record
from trader_lab.lifecycle import bind_reference_closure_candidate, reference_lifecycle_prefix
from trader_lab.report_marks import ReportArrivalMark, ReportExitMark
from trader_lab.runner import RunnerCancelledError, RunnerDeadlineError
from trader_lab.shortfall_capture import compile_report_shortfall

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from trader_domain.learn_records import Shortfall, ShortfallInput
    from trader_lab.episode_source import EpisodeAcceptedSource

D = Decimal
EPISODE_SOURCE_CAP = 16 * 1024 * 1024
COMPILED_SOURCE_CAP = 16 * 1024 * 1024


def prepared_entry(
    *,
    capture: bool = True,
    processing: ManualClock | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[ManagementEntryCase, tuple[ReplayEvent, ...]]:
    setup_ns = composer_case(timeframe=FRAME, warm=False).events[-1].available_ns
    events = tuple(
        AggTradePrint(
            exchange_ns=setup_ns + offset * NS_PER_MS,
            available_ns=setup_ns + offset * NS_PER_MS,
            key=KEY,
            family=FAMILY,
            epoch_id="synthetic-original-epoch",
            source_ref=f"synthetic-original-shortfall-{name}",
            seq=MINUTES + 20 + index,
            trade_id=f"synthetic-original-shortfall-{name}",
            price=price,
            quantity=D(1),
            buyer_maker=True,
        )
        for index, (offset, name, price) in enumerate(
            ((5, "stop", D("97.97")), (7, "tail", D(104)))
        )
    )
    stop = ReferenceBook(
        event_order_key(events[0]),
        MarketFrame(
            4,
            events[0].available_ns,
            D("97.97"),
            D("97.97"),
            (LiquidityLevel(D("97.98"), D(100)),),
            (LiquidityLevel(D("98.00"), D(100)),),
        ),
        503,
    )
    entry = management_entry_case(
        future_events=events,
        future_books=(stop,),
        # Two public inputs, one book and one scheduled child-ready call per
        # world. These are structural call units, not elapsed-time headroom.
        additional_financial_boundaries=2 * len(events) + 2 + 2,
        entry_decision_mark=D("103.01"),
        entry_ready_mark=D("103.03"),
        entry_fill_mark=D("103.07"),
        entry_fill_delay_ns=2 * NS_PER_MS,
        native_latency_ns=NS_PER_MS,
        episode_source_bytes=EPISODE_SOURCE_CAP if capture else None,
        processing_clock=processing,
        cancelled=cancelled,
    )
    assert entry.runner.finance is not None
    for snapshot in entry.runner.finance.snapshots():
        state = entry.runner.finance.management_state(snapshot.profile)
        assert state is not None
        assert state.stop_active
        assert stop.frame.mark_price < state.stop
        assert snapshot.engine.quantity > 0
        assert all(fill.price == D(103) for fill in snapshot.engine.fills)
    return entry, events


def finish_entry(entry: ManagementEntryCase, events: tuple[ReplayEvent, ...]) -> None:
    for event in ReplayLoop((events,), entry.runner.clock):
        entry.runner.ingest_replay_event(event, entry.completed)


def original_document(
    entry: ManagementEntryCase, snapshot: ReferenceFinanceSnapshot
) -> tuple[LabFinancialEpisodeDocument, EpisodeAcceptedSource | None]:
    job = entry.runner.job
    batch = generated_batch(job)
    prefix = reference_lifecycle_prefix(snapshot)
    assert not prefix.issues
    assert prefix.open_episode is None
    (source,) = prefix.closed
    instrument = source.accepted.instrument
    assert instrument is not None
    bound = bind_reference_closure_candidate(
        source, snapshot, job=job, batch_id=batch.batch_id, instrument=instrument
    )
    assert bound is not None
    document = financial_episode_document(
        job, bound, snapshot, replace(references(), registration_source=batch.source)
    )
    decisions = tuple(
        row
        for row in snapshot.episode_entries
        if row.native_order_id == source.entry_order_id and row.first_entry_fill_ns is not None
    )
    return document, None if not decisions else decisions[-1]


@pytest.fixture(scope="module")
def completed() -> tuple[ManagementEntryCase, tuple[ReferenceFinanceSnapshot, ...]]:
    entry, events = prepared_entry()
    finish_entry(entry, events)
    assert entry.runner.finance is not None
    snapshots = entry.runner.finance.snapshots()
    assert all(row.engine.quantity == 0 and not row.report_mark_errors for row in snapshots)
    return entry, snapshots


@pytest.mark.parametrize("profile", [Profile.BASE, Profile.STRESS])
def test_real_ready_and_trigger_operands_compile_once_without_price_substitution(
    profile: Profile,
    completed: tuple[ManagementEntryCase, tuple[ReferenceFinanceSnapshot, ...]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry, snapshots = completed
    snapshot = next(row for row in snapshots if row.profile is profile)
    document, decision = original_document(entry, snapshot)
    calls = 0
    original = shortfall

    def count(value: ShortfallInput) -> Shortfall:
        nonlocal calls
        calls += 1
        return original(value)

    monkeypatch.setattr(report_source, "shortfall", count)
    result = compile_report_shortfall(
        document,
        snapshot,
        decision=decision,
        max_source_bytes=COMPILED_SOURCE_CAP,
        checkpoint=lambda: entry.runner.checkpoint(entry.completed),
    )
    assert not result.missing
    assert result.source is not None
    source = result.source
    assert calls == 1
    assert source.execution.decision_mark == D("103.01")
    assert {row.arrival_mark for row in source.execution.entries} == {D("103.03")}
    assert {row.fill_price for row in source.execution.entries} == {D(103)}
    assert {row.decision_mark for row in source.execution.exits} == {D("97.97")}
    assert {row.fill_price for row in source.execution.exits} == {D("97.98")}
    assert source.decomposition.observed_net_r == document.net_r
    assert source.financial == document
    assert document.episode_source_wire is not None
    retained = decode_native_wire(
        TypeAdapter(ReferenceEpisodeCaptureSource), document.episode_source_wire
    )
    assert any(isinstance(row, ReportArrivalMark) for row in retained.marks)
    assert any(isinstance(row, ReportExitMark) for row in retained.marks)
    assert all(row.profile is profile for row in retained.marks)


def test_missing_original_mark_capture_keeps_real_closed_cash_without_shortfall() -> None:
    entry, events = prepared_entry(capture=False)
    finish_entry(entry, events)
    assert entry.runner.finance is not None
    for snapshot in entry.runner.finance.snapshots():
        document, decision = original_document(entry, snapshot)
        result = compile_report_shortfall(
            document,
            snapshot,
            decision=decision,
            max_source_bytes=COMPILED_SOURCE_CAP,
            checkpoint=lambda: entry.runner.checkpoint(entry.completed),
        )
        assert result.source is None
        assert result.missing
        assert snapshot.engine.quantity == 0
        assert snapshot.engine.fills
        bound = bind_reference_closure_candidate(
            reference_lifecycle_prefix(snapshot).closed[0],
            snapshot,
            job=entry.runner.job,
            batch_id=document.batch_id,
            instrument=entry.facts.inputs.instruments[0],
        )
        assert bound is not None
        assert document.net_r == bound.net_r


def test_a_late_enable_cannot_treat_a_later_frame_as_the_original_arrival() -> None:
    entry, events = prepared_entry(capture=False)
    assert entry.runner.finance is not None
    entry.runner.finance.configure_episode_sources(
        EPISODE_SOURCE_CAP, lambda: entry.runner.checkpoint(entry.completed)
    )
    finish_entry(entry, events)
    for snapshot in entry.runner.finance.snapshots():
        assert not any(isinstance(row, ReportArrivalMark) for row in snapshot.report_marks)
        assert any(isinstance(row, ReportExitMark) for row in snapshot.report_marks)
        document, decision = original_document(entry, snapshot)
        result = compile_report_shortfall(
            document,
            snapshot,
            decision=decision,
            max_source_bytes=COMPILED_SOURCE_CAP,
            checkpoint=lambda: entry.runner.checkpoint(entry.completed),
        )
        assert result.source is None
        assert "ORIGINAL_ARRIVAL_MARK_UNAVAILABLE_OR_AMBIGUOUS" in result.missing


def test_foreign_commission_fact_needs_an_original_conversion(
    completed: tuple[ManagementEntryCase, tuple[ReferenceFinanceSnapshot, ...]],
) -> None:
    entry, snapshots = completed
    document, decision = original_document(entry, snapshots[0])
    # A declared unsupported cash-asset input, not a foreign-fee engine claim.
    foreign = LabFinancialEpisodeDocument(
        **(document.model_dump(mode="python") | {"commission_asset": "BNB"})
    )
    result = compile_report_shortfall(
        foreign,
        snapshots[0],
        decision=decision,
        max_source_bytes=COMPILED_SOURCE_CAP,
        checkpoint=lambda: entry.runner.checkpoint(entry.completed),
    )
    assert result.source is None
    assert result.missing == ("ORIGINAL_COMMISSION_CONVERSION_UNAVAILABLE",)
    assert snapshots[0].engine.quantity == 0


@pytest.mark.parametrize("stop", ["cancel", "deadline"])
def test_retained_base_trigger_mark_survives_original_stop_before_stress_book(
    stop: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    finance: ReferenceFinance | None = None
    processing = ManualClock(0)
    fired = False
    configure = ReferenceFinance.configure_episode_sources

    def observe(self: ReferenceFinance, maximum: int, checkpoint: Callable[[], None]) -> None:
        nonlocal finance
        finance = self
        configure(self, maximum, checkpoint)

    def cancelled() -> bool:
        nonlocal fired
        if finance is None or fired:
            return False
        base = finance.snapshots()[0]
        if not any(isinstance(row, ReportExitMark) for row in base.report_marks):
            return False
        fired = True
        if stop == "cancel":
            return True
        processing.advance_ns(PROCESSING_DEADLINE - processing.monotonic_ns())
        return False

    monkeypatch.setattr(ReferenceFinance, "configure_episode_sources", observe)
    entry, events = prepared_entry(processing=processing, cancelled=cancelled)
    error_type = RunnerCancelledError if stop == "cancel" else RunnerDeadlineError
    with pytest.raises(error_type) as caught:
        finish_entry(entry, events)
    assert fired
    assert finance is not None
    error = caught.value
    assert isinstance(error, RunnerCancelledError | RunnerDeadlineError)
    base, stress = finance.snapshots()
    assert error.completed == entry.completed
    assert error.finance == (base, stress)
    assert any(isinstance(row, ReportExitMark) for row in base.report_marks)
    assert not any(isinstance(row, ReportExitMark) for row in stress.report_marks)
    assert all(
        any(isinstance(row, ReportArrivalMark) for row in snapshot.report_marks)
        for snapshot in (base, stress)
    )


@pytest.mark.parametrize("stop", ["cancel", "deadline"])
def test_completed_economic_source_is_retained_before_the_next_processing_stop(
    stop: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    processing = ManualClock(0)
    observed = False

    def cancelled() -> bool:
        return observed if stop == "cancel" else False

    entry, events = prepared_entry(processing=processing, cancelled=cancelled)
    finish_entry(entry, events)
    assert entry.runner.finance is not None
    snapshot = entry.runner.finance.snapshots()[0]
    document, decision = original_document(entry, snapshot)
    calls = 0

    def after_original(value: ShortfallInput) -> Shortfall:
        nonlocal calls, observed
        answer = shortfall(value)
        calls += 1
        observed = True
        if stop == "deadline":
            processing.advance_ns(PROCESSING_DEADLINE - processing.monotonic_ns())
        return answer

    monkeypatch.setattr(report_source, "shortfall", after_original)
    retained = [
        compile_report_shortfall(
            document,
            snapshot,
            decision=decision,
            max_source_bytes=COMPILED_SOURCE_CAP,
            checkpoint=lambda: entry.runner.checkpoint(entry.completed),
        )
    ]
    assert observed
    source = retained[0].source
    assert source is not None
    encoded = source.canonical_bytes()
    error_type = RunnerCancelledError if stop == "cancel" else RunnerDeadlineError
    with pytest.raises(error_type):
        entry.runner.checkpoint(entry.completed)
    assert calls == 1
    assert retained[0].source is source
    assert source.canonical_bytes() == encoded
    assert source.financial == document


def test_actual_legacy_native_risk_and_financial_document_reopen_under_original_seal(
    tmp_path: Path,
) -> None:
    job, instrument, snapshots = closed_source()
    _, _, _, original = finance_case()
    records = []
    for index, snapshot in enumerate(snapshots):
        assert all(row.execution_times is None for row in snapshot.engine.fills)
        codec = TypeAdapter(ReferenceFinanceSnapshot)
        wire = native_wire(codec, snapshot)
        assert '"execution_times"' not in wire
        path = tmp_path / f"original-legacy-native-{index}.json"
        path.write_bytes(wire.encode("ascii"))
        loaded = decode_native_wire(codec, path.read_text(encoding="ascii"))
        clock = ReplayClock(original.initial_state.last_observed_ns)
        clock.advance_to(loaded.engine.last_time_ns)
        restored = VenueCore.restore_snapshot(
            loaded.engine,
            clock,
            initial_wallet=original.seed.starting_equity_usd,
            initial_collateral=original.isolated_collateral,
            initial_leverage=original.leverage,
        )
        assert restored.export_state() == loaded.engine
        reopened = replace(loaded, engine=restored.export_state())
        bound = closure(job, instrument, reopened)
        document = financial_episode_document(job, bound, reopened, references())
        assert document.original_risk.snapshot_sha256 == content_hash(core_content(reopened.engine))
        assert document.original_risk.entry_fills[0].fill_sha256 == content_hash(
            core_content(reopened.management_states[0].first_fill)
        )
        assert reopened.management_states[0].first_fill_sha256 == (
            document.original_risk.entry_fills[0].fill_sha256
        )
        records.append(financial_episode_record(document, sequence=index))
    bundle = JobBundle.build(job, records)
    raw = b"".join(bundle.lines())
    reopened_bundle = decode_bundle(raw, max_bytes=len(raw), max_records=len(records))
    assert reopened_bundle == bundle
    assert reopened_bundle.seal.verify(job, reopened_bundle.manifest, reopened_bundle.records)
