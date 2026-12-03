"""Actual native closures bind to ONE packet/batch without inventing a GEN success.

The financial fixture executes an original manual test intent through the real
runner on the packet's job. It tests the financial caller, not fresh strategy
generation; the separate worker controls exercise the actual no-signal GEN route.
"""

import hashlib
import os
import select
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE
from tests.unit.lab.test_generated_worker import (
    generated_batch,
    generated_descriptors,
    generated_packet,
)
from tests.unit.lab.test_reference_fast import fast_case
from tests.unit.lab.test_reference_finance import finance_case, next_case
from tests.unit.lab.test_worker import observations
from trader.learn.lab.process import WorkerPipeConsumer
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_plan import RemainderPolicy
from trader_domain.lab_bundle import JobBundle, decode_bundle
from trader_domain.lab_financial_document import (
    FinancialEpisodeMissing,
    LabFinancialEpisodeDocument,
)
from trader_domain.lab_input import GeneratedJobInput
from trader_domain.lab_ledger import IngestCode, TrialDelivery, ingest_verdict
from trader_domain.lab_records import FinancialEpisodeRecord
from trader_domain.lab_spec import JobSpec
from trader_domain.lab_worker import WorkerOutput
from trader_domain.latency_model import Profile
from trader_domain.replay_events import FundingSettled, event_order_key
from trader_domain.risk_evaluate import decide
from trader_domain.risk_money import FundingModel
from trader_domain.risk_records import content_hash
from trader_domain.venue_core import LiquidityLevel, MarketFrame
from trader_lab import financial_bundle as bundle_module
from trader_lab.bundle import emit_worker_output
from trader_lab.finance import ReferenceBook, ReferenceFinanceInput, ReferenceFinanceSnapshot
from trader_lab.financial_bundle import (
    FinancialBindingError,
    FinancialOutputBudgetError,
    FinancialSourceBindingError,
    GeneratedFinancialBundle,
)
from trader_lab.financial_document import FinancialEpisodeReferences, financial_episode_document
from trader_lab.job import recorded_wire
from trader_lab.lifecycle import BoundReferenceClosureCandidate, reference_lifecycle_prefix
from trader_lab.runner import (
    AddressedCase,
    BacktestMode,
    BacktestRunner,
    KernelResult,
    ReplayResult,
    RunnerCancelledError,
    RunnerDeadlineError,
)
from trader_lab.worker import financial_worker_output

D = Decimal


def worker_evidence(packet: GeneratedJobInput, result: ReplayResult) -> WorkerOutput:
    """Original worker-result codec on fixed native results, with no invented plan/GEN facts."""
    return WorkerOutput(
        job_sha256=packet.job.digest(),
        recipe_sha256=hashlib.sha256(packet.canonical_bytes()).hexdigest(),
        deadline_utc_ns=10 * PROCESSING_DEADLINE,
        deadline_mono_ns=PROCESSING_DEADLINE,
        delivery_deadline_mono_ns=20 * PROCESSING_DEADLINE,
        status="INCOMPLETE",
        phase="EXECUTE",
        job_verified=True,
        recipe_verified=True,
        resources=observations(),
        execution_wire=None,
        completed_cases_wire=recorded_wire(TypeAdapter(tuple[KernelResult, ...]), result.cases),
        recorded_plans_wire=None,
        remaining_bindings=result.remaining_bindings,
        error_type=None,
        finance_wire=recorded_wire(
            TypeAdapter(tuple[ReferenceFinanceSnapshot, ...]), result.financial
        ),
    )


def actual_closures(
    root: Path,
    clock: ManualClock,
    *,
    cancelled: Callable[[], bool] | None = None,
    maker_partial: bool = False,
) -> tuple[GeneratedJobInput, BacktestRunner, ReplayResult]:
    packet, events = generated_packet(root)
    _, event, operands, original = finance_case()
    partial = None
    if maker_partial:
        maker = fast_case()
        event, operands, original = maker.event, maker.operands, maker.original
        assert operands.intent.sizing is not None
        intent = operands.intent.model_copy(
            update={
                "sizing": operands.intent.sizing.model_copy(
                    update={"value": format(D(operands.intent.sizing.value) * 3, "f")}
                )
            }
        )
        operands = replace(
            operands,
            intent=intent,
            execution=replace(
                operands.execution,
                dispatch_key=replace(operands.execution.dispatch_key, intent_id=intent.intent_id),
                remainder_policy=RemainderPolicy.KEEP_UNTIL_EXPIRY,
            ),
        )
        approval = decide(
            operands.intent,
            operands.inputs,
            operands.limits,
            operands.state,
            operands.derived,
            operands.policy,
        ).approval
        assert approval is not None
        original = replace(original, leverage=approval.target_leverage)
        step = original.base.quantity_step
        assert step < approval.quantity
        partial = maker.filled_at.model_copy(
            update={"quantity": original.books[0].frame.bids[0].quantity + step}
        )
    assert event_order_key(event) == event_order_key(events[0])
    assert operands.limits is not None
    assert packet.job.context.limit_set_hash == operands.limits.content_hash
    following, _ = next_case(event, operands)
    assert operands.intent.protection is not None
    assert operands.intent.protection.stop is not None
    stop = D(operands.intent.protection.stop.trigger_price)
    tick = original.base.price_tick
    frame = MarketFrame(
        2,
        following.available_ns,
        stop - tick,
        stop - tick,
        (LiquidityLevel(stop - 2 * tick, D(1)),),
        (LiquidityLevel(stop, D(1)),),
    )
    original = replace(
        original, books=(*original.books, ReferenceBook(event_order_key(following), frame, 501))
    )
    packet = packet.model_copy(
        update={"finance_json": recorded_wire(TypeAdapter(ReferenceFinanceInput), original)}
    )
    funding = FundingSettled(
        exchange_ns=event.exchange_ns + NS_PER_S // 2,
        available_ns=event.available_ns + NS_PER_S // 2,
        key=event.key,
        family=event.family,
        epoch_id=event.epoch_id,
        source_ref="synthetic-original-financial-caller-income",
        seq=event.seq + 1,
        rate=D("0.001"),
        interval_ns=8 * 3600 * NS_PER_S,
        funding_model=FundingModel.DISCRETE,
    )
    assert operands.intent.sizing is not None
    bounded = BacktestRunner(
        packet.job,
        BacktestMode.REFERENCE,
        clock,
        bar_capacity=60,
        reference_risk_fraction=D(operands.intent.sizing.value),
        deadline_mono_ns=PROCESSING_DEADLINE,
        cancelled=cancelled,
        finance=original,
        financial_boundary_limit=32,
    )
    stream = (
        (events[0], funding, following)
        if partial is None
        else (events[0], partial, funding, following)
    )
    result = bounded.replay(
        (stream,),
        (AddressedCase(event_order_key(events[0]), operands),),
    )
    return packet, bounded, result


def decoded(builder: GeneratedFinancialBundle) -> JobBundle:
    assert builder.wire is not None
    raw = builder.wire.encode("utf-8")
    return decode_bundle(raw, max_bytes=len(raw), max_records=2)


def test_actual_closed_financial_rows_use_registered_batch_and_original_accepted_spec(
    tmp_path: Path,
) -> None:
    packet, bounded, result = actual_closures(tmp_path, ManualClock(0))
    builder = GeneratedFinancialBundle(
        packet,
        envelope=worker_evidence(packet, result),
        max_bytes=1_000_000,
        checkpoint=bounded.checkpoint,
    )
    builder.build(result.financial)
    bundle = decoded(builder)
    assert bundle.job == packet.job
    assert bundle.seal.verify(bundle.job, bundle.manifest, bundle.records)
    assert len(bundle.records) == 2
    for index, (record, snapshot) in enumerate(zip(bundle.records, result.financial, strict=True)):
        assert isinstance(record, FinancialEpisodeRecord)
        document = record.document
        assert record.sequence == index
        assert document.batch_id == generated_batch(packet.job).batch_id
        assert snapshot.accepted[0].instrument is not None
        assert document.original_risk.original.instrument_sha256 == content_hash(
            snapshot.accepted[0].instrument
        )
        assert document.registration_source == packet.registered_batch_source
        assert document.profile is snapshot.profile
        assert document.paired_result_ref is None
        assert document.registered_pair_role_ref is None
        assert FinancialEpisodeMissing.REGISTERED_PAIR_ROLE_REFERENCE in document.missing_facts
        assert FinancialEpisodeMissing.MATCHED_STRATUM_REFERENCE in document.missing_facts
        assert tuple(row.commission for row in document.fills) == tuple(
            row.commission for row in snapshot.engine.fills
        )
        assert tuple(row.amount for row in document.funding) == tuple(
            row.amount for row in snapshot.engine.income
        )
    delivery = TrialDelivery(
        job=bundle.job, manifest=bundle.manifest, records=bundle.records, seal=bundle.seal
    )
    assert (
        ingest_verdict(generated_batch(packet.job).registration, delivery)
        is IngestCode.TRIAL_COUNT_MISMATCH
    )


def test_later_legacy_missing_spec_preserves_earlier_sealed_profile_and_native_finance(
    tmp_path: Path,
) -> None:
    packet, bounded, result = actual_closures(tmp_path, ManualClock(0))
    base, stress = result.financial
    legacy = replace(stress, accepted=(replace(stress.accepted[0], instrument=None),))
    builder = GeneratedFinancialBundle(
        packet,
        envelope=worker_evidence(packet, result),
        max_bytes=1_000_000,
        checkpoint=bounded.checkpoint,
    )
    with pytest.raises(
        FinancialSourceBindingError, match="ORIGINAL_ACCEPTED_INSTRUMENT_UNAVAILABLE"
    ):
        builder.build((base, legacy))
    bundle = decoded(builder)
    assert len(bundle.records) == 1
    assert isinstance(bundle.records[0], FinancialEpisodeRecord)
    assert bundle.records[0].document.profile is Profile.BASE
    assert bounded.finance is not None
    assert bounded.finance.snapshots() == result.financial


def test_actual_closed_partial_with_live_native_entry_remainder_stays_unbound(
    tmp_path: Path,
) -> None:
    packet, bounded, result = actual_closures(tmp_path, ManualClock(0), maker_partial=True)
    for snapshot in result.financial:
        assert snapshot.engine.quantity == 0
        assert snapshot.engine.orders[0].status is OrderStatus.PARTIALLY_FILLED
        prefix = reference_lifecycle_prefix(snapshot)
        assert not prefix.issues
        assert len(prefix.closed) == 1
        assert "ORIGINAL_ENTRY_REMAINDER_NOT_TERMINAL" in prefix.closed[0].missing_bindings
    builder = GeneratedFinancialBundle(
        packet,
        envelope=worker_evidence(packet, result),
        max_bytes=1_000_000,
        checkpoint=bounded.checkpoint,
    )
    with pytest.raises(FinancialSourceBindingError, match="ORIGINAL_CLOSED_RISK_UNIT_UNAVAILABLE"):
        builder.build(result.financial)
    assert builder.wire is None


@pytest.mark.parametrize("stop", ["deadline", "cancel"])
def test_processing_stop_after_actual_next_document_keeps_the_previous_sealed_financial_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stop: str
) -> None:
    clock, cancelled = ManualClock(0), False
    packet, bounded, result = actual_closures(tmp_path, clock, cancelled=lambda: cancelled)
    produced: list[Profile] = []

    def after_document(
        job: JobSpec,
        closure: BoundReferenceClosureCandidate,
        snapshot: ReferenceFinanceSnapshot,
        references: FinancialEpisodeReferences,
    ) -> LabFinancialEpisodeDocument:
        nonlocal cancelled
        document = financial_episode_document(job, closure, snapshot, references)
        produced.append(snapshot.profile)
        if snapshot.profile is Profile.STRESS:
            if stop == "deadline":
                clock.advance_ns(PROCESSING_DEADLINE)
            else:
                cancelled = True
        return document

    monkeypatch.setattr(bundle_module, "financial_episode_document", after_document)
    builder = GeneratedFinancialBundle(
        packet,
        envelope=worker_evidence(packet, result),
        max_bytes=1_000_000,
        checkpoint=lambda: bounded.checkpoint(result.cases),
    )
    expected = RunnerDeadlineError if stop == "deadline" else RunnerCancelledError
    with pytest.raises(expected) as caught:
        builder.build(result.financial)
    assert isinstance(caught.value, (RunnerDeadlineError, RunnerCancelledError))
    assert caught.value.completed == result.cases
    assert caught.value.finance == result.financial
    assert produced == [Profile.BASE, Profile.STRESS]
    bundle = decoded(builder)
    assert len(bundle.records) == 1
    assert isinstance(bundle.records[0], FinancialEpisodeRecord)
    assert bundle.records[0].document.profile is Profile.BASE


def test_financial_serialization_stays_within_original_byte_bound_and_retains_prior_seal(
    tmp_path: Path,
) -> None:
    packet, bounded, result = actual_closures(tmp_path, ManualClock(0))
    base, stress = result.financial
    legacy = replace(stress, accepted=(replace(stress.accepted[0], instrument=None),))
    envelope = worker_evidence(packet, result)
    first = GeneratedFinancialBundle(
        packet, envelope=envelope, max_bytes=1_000_000, checkpoint=bounded.checkpoint
    )
    with pytest.raises(FinancialSourceBindingError):
        first.build((base, legacy))
    assert first.wire is not None
    prefix_error = envelope.model_copy(
        update={
            "status": "ERROR",
            "error_type": FinancialOutputBudgetError.__name__,
            "financial_bundle_wire": first.wire,
        }
    )
    measured_prefix_bytes = len(prefix_error.canonical_bytes()) + 1
    limited = GeneratedFinancialBundle(
        packet, envelope=envelope, max_bytes=measured_prefix_bytes, checkpoint=bounded.checkpoint
    )
    with pytest.raises(ValueError, match="original output byte allocation"):
        limited.build(result.financial)
    assert limited.wire == first.wire


@pytest.mark.parametrize("failure", ["budget", "binding"])
def test_actual_full_worker_envelope_keeps_base_and_visible_failure_through_original_pipe(
    tmp_path: Path,
    failure: str,
) -> None:
    packet, bounded, result = actual_closures(tmp_path, ManualClock(0))
    base, stress = result.financial
    legacy = replace(stress, accepted=(replace(stress.accepted[0], instrument=None),))
    fixed = result.financial if failure == "budget" else (base, legacy)
    evidence = replace(result, financial=fixed)
    wait_s = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    wait_ns = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    with generated_descriptors(tmp_path, packet, result.events_consumed) as (original, read_fd):
        request = original.model_copy(
            update={
                "max_cases": len(result.cases),
                "delivery_deadline_mono_ns": max(original.delivery_deadline_mono_ns, wait_ns),
            }
        )
        envelope = worker_evidence(packet, evidence).model_copy(
            update={"delivery_deadline_mono_ns": request.delivery_deadline_mono_ns}
        )
        first = GeneratedFinancialBundle(
            packet,
            envelope=envelope,
            max_bytes=original.max_output_bytes,
            checkpoint=bounded.checkpoint,
        )
        with pytest.raises(
            FinancialSourceBindingError, match="ORIGINAL_ACCEPTED_INSTRUMENT_UNAVAILABLE"
        ):
            first.build((base, legacy))
        assert first.wire is not None
        original_prefix = envelope.model_copy(
            update={
                "status": "ERROR",
                "error_type": FinancialOutputBudgetError.__name__,
                "financial_bundle_wire": first.wire,
            }
        )
        actual_cap = len(original_prefix.canonical_bytes()) + 1
        request = request.model_copy(update={"max_output_bytes": actual_cap})
        assert len(envelope.canonical_bytes()) + 1 < actual_cap
        if failure == "budget":
            full = GeneratedFinancialBundle(
                packet,
                envelope=envelope,
                max_bytes=original.max_output_bytes,
                checkpoint=bounded.checkpoint,
            )
            full.build(fixed)
            assert full.wire is not None
            # The former raw-only admission accepted both profiles at this cap.
            assert len(full.wire.encode("utf-8")) < actual_cap
            oversized = envelope.model_copy(update={"financial_bundle_wire": full.wire})
            assert len(oversized.canonical_bytes()) + 1 > actual_cap
        output = financial_worker_output(
            envelope, packet, bounded, fixed, max_bytes=request.max_output_bytes
        )
        assert output.status == "ERROR"
        expected = FinancialOutputBudgetError if failure == "budget" else FinancialBindingError
        assert output.error_type == expected.__name__
        assert FinancialSourceBindingError is FinancialBindingError
        assert output.financial_bundle_wire == first.wire
        assert output.completed_cases_wire == envelope.completed_cases_wire
        assert output.finance_wire == envelope.finance_wire
        assert len(output.canonical_bytes()) + 1 <= actual_cap
        wire = output.canonical_bytes() + b"\n"
        with (
            WorkerPipeConsumer(
                request,
                os.dup(read_fd),
                None,
                max_stderr_bytes=128,
                cleanup_deadline_mono_ns=request.delivery_deadline_mono_ns + wait_ns,
            ) as consumer,
            ThreadPoolExecutor(max_workers=1) as pool,
        ):
            delivery = pool.submit(
                emit_worker_output,
                request.output_fd,
                wire,
                max_bytes=request.max_output_bytes,
                deadline_mono_ns=request.delivery_deadline_mono_ns,
                clock=ManualClock(0),
            )
            while consumer.snapshot().output is None:
                ready, _, _ = select.select(consumer.filenos, [], [], wait_s)
                assert ready
                for descriptor in ready:
                    consumer.on_readable(descriptor)
                assert not consumer.snapshot().errors
            delivery.result(timeout=wait_s)
            capture = consumer.snapshot()
        assert capture.output_bound
        assert capture.output == output
        assert not capture.errors
