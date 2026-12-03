"""Actual generated decisions and native entry prefixes survive capture and sealing.

The existing synthetic native fixture uses the original constructors and kernels.
These controls create no context publication, pair role, classifier, P4 answer,
fill or return. The independent source cap is separate from events and output.
"""

from collections.abc import Callable
from dataclasses import dataclass

import pytest
from pydantic import TypeAdapter

from tests.unit.lab.management_case import (
    ManagementEntryCase,
    management_entry_case,
    management_exit_case,
)
from tests.unit.lab.test_financial_document import references
from tests.unit.lab.test_generated_worker import generated_batch
from tests.unit.lab.test_management_close import controller
from trader_domain.candles import Timeframe, bucket_open_ms
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.crp3_plan import Crp3Setup
from trader_domain.lab_bundle import JobBundle, decode_bundle
from trader_domain.lab_financial_document import parse_financial_episode_document
from trader_domain.latency_model import Profile
from trader_domain.native_wire import decode_native_wire, native_wire
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_records import content_hash
from trader_domain.venue_content import core_content
from trader_domain.venue_core import CoreOrder
from trader_lab.episode_source import EpisodeDecisionSource, EpisodeSourceMissing
from trader_lab.finance import (
    ReferenceEpisodeCaptureSource,
    ReferenceFinance,
    ReferenceFinanceSnapshot,
)
from trader_lab.financial_document import financial_episode_document, financial_episode_record
from trader_lab.lifecycle import bind_reference_closure_candidate, reference_lifecycle_prefix
from trader_lab.plan_source import GeneratedPlanFire
from trader_lab.runner import RunnerExecutionError

SOURCE_CAP = 16 * 1024 * 1024
SOURCE_CODEC = TypeAdapter(ReferenceEpisodeCaptureSource)


@dataclass(frozen=True, slots=True)
class CapturedEntry:
    case: ManagementEntryCase
    before: tuple[tuple[EpisodeDecisionSource, ReferenceFinanceSnapshot], ...]


@pytest.fixture(scope="module")
def captured() -> CapturedEntry:
    observations: list[tuple[EpisodeDecisionSource, ReferenceFinanceSnapshot]] = []
    original = ReferenceFinance.retain_episode_decision

    def observe(finance: ReferenceFinance, source: EpisodeDecisionSource) -> None:
        # Transparent original-method observer: no financial/kernel result is
        # substituted. Inspect this profile before original acceptance can run.
        before = next(row for row in finance.snapshots() if row.profile is source.profile)
        observations.append((source, before))
        original(finance, source)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ReferenceFinance, "retain_episode_decision", observe)
        case = management_entry_case(episode_source_bytes=SOURCE_CAP)
    return CapturedEntry(case, tuple(observations))


def test_original_decision_precedes_acceptance_and_keeps_original_setup_fire_and_risk(
    captured: CapturedEntry,
) -> None:
    case = captured.case
    assert tuple(source.profile for source, _ in captured.before) == (Profile.BASE, Profile.STRESS)
    for source, before in captured.before:
        assert before.accepted == ()
        assert before.engine.orders == ()
        assert before.engine.fills == ()
        assert before.episode_decisions == ()
        assert before.episode_entries == ()
        assert source.intent == case.produced.intent
        assert source.registration.job == case.runner.job
        assert source.registration.batch_id == generated_batch(case.runner.job).batch_id
        assert decode_native_wire(TypeAdapter(Crp3Setup), source.original_setup_json) == case.setup
        assert decode_native_wire(TypeAdapter(GeneratedPlanFire), source.original_fire_json) == (
            case.produced.fire
        )
        assert source.context_publication is None
        assert source.pairing_ref is None
        assert EpisodeSourceMissing.CONTEXT in source.missing
        assert EpisodeSourceMissing.PAIR in source.missing
        assert source.risk_publication is not None
        risk_inputs = RiskInputs.model_validate_json(
            source.risk_publication.inputs_json, strict=True
        )
        assert risk_inputs == case.facts.inputs
        assert risk_inputs.markets[0].mark is not None
        assert risk_inputs.markets[0].mark.as_of_utc_ns < source.fire_available_ns
        assert source.regime_v0 is None
        assert source.liquidity_tercile is None
        assert source.evidence_source is None


def test_initial_unfilled_source_and_actual_first_fill_source_remain_separate(
    captured: CapturedEntry,
) -> None:
    case = captured.case
    assert case.runner.finance is not None
    for snapshot, result in zip(case.runner.finance.snapshots(), case.completed, strict=True):
        (decision,) = snapshot.episode_decisions
        initial, filled = snapshot.episode_entries
        assert result.financial is not None
        assert result.financial.episode_entries == (initial,)
        assert initial.decision == filled.decision == decision
        assert initial.first_entry_fill_ns is None
        assert initial.first_entry_fill_hour_ns is None
        assert initial.first_entry_fill_sha256 is None
        assert EpisodeSourceMissing.ENTRY_FILL in initial.missing
        assert EpisodeSourceMissing.ENTRY_FILL not in filled.missing
        initial_order = decode_native_wire(TypeAdapter(CoreOrder), initial.original_order_json)
        filled_order = decode_native_wire(TypeAdapter(CoreOrder), filled.original_order_json)
        assert initial_order.fills == ()
        assert filled_order.fills == snapshot.engine.fills
        assert initial_order.order_id == filled_order.order_id == initial.native_order_id
        assert filled.native_order_id == filled_order.order_id
        assert initial.approval == filled.approval == snapshot.accepted[0].approval
        assert filled.verdict == snapshot.accepted[0].verdict
        assert filled.instrument == snapshot.accepted[0].instrument
        (fill,) = snapshot.engine.fills
        assert filled.first_entry_fill_sha256 == content_hash(core_content(fill))
        assert filled.first_entry_fill_ns == fill.utc_ns == case.filled_at.exchange_ns
        assert decision.trigger_event_ns == case.fired_at.exchange_ns
        assert decision.trigger_event_ns < filled.first_entry_fill_ns
        assert decision.trigger_hour_ns == (
            bucket_open_ms(case.fired_at.exchange_ns // NS_PER_MS, Timeframe.H1) * NS_PER_MS
        )
        assert filled.first_entry_fill_hour_ns == (
            bucket_open_ms(fill.utc_ns // NS_PER_MS, Timeframe.H1) * NS_PER_MS
        )


def test_total_job_source_usage_matches_public_native_collection_codec(
    captured: CapturedEntry,
) -> None:
    finance = captured.case.runner.finance
    assert finance is not None
    snapshots = finance.snapshots()
    collection = ReferenceEpisodeCaptureSource(
        tuple(source for row in snapshots for source in row.episode_decisions),
        tuple(source for row in snapshots for source in row.episode_entries),
        tuple(source for row in snapshots for source in row.report_marks),
    )
    wire = native_wire(SOURCE_CODEC, collection)
    assert finance.episode_source_bytes == len(wire.encode("utf-8"))
    assert finance.episode_source_bytes <= SOURCE_CAP
    assert len(collection.decisions) == 2
    assert len(collection.accepted) == 4
    assert decode_native_wire(SOURCE_CODEC, wire) == collection


def test_tiny_independent_source_cap_refuses_before_any_native_acceptance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed: list[ReferenceFinance] = []
    original = ReferenceFinance.configure_episode_sources

    def observe(finance: ReferenceFinance, cap: int, checkpoint: Callable[[], None]) -> None:
        original(finance, cap, checkpoint)
        observed.append(finance)

    monkeypatch.setattr(ReferenceFinance, "configure_episode_sources", observe)
    with pytest.raises(ValueError, match=r"allocation.*exhausted"):
        management_entry_case(episode_source_bytes=1)
    (finance,) = observed
    assert finance.episode_source_bytes == 0
    for row in finance.snapshots():
        assert row.episode_decisions == ()
        assert row.episode_entries == ()
        assert row.accepted == ()
        assert row.engine.orders == ()
        assert row.engine.fills == ()


def test_exact_first_decision_boundary_retains_real_source_and_native_error_prefix(
    captured: CapturedEntry,
) -> None:
    # This deliberately measured exact-boundary control is separate from the
    # independent ordinary SOURCE_CAP. It admits the original decision only;
    # the later accepted-entry source must refuse without erasing that prefix.
    first = captured.before[0][0]
    prefix = ReferenceEpisodeCaptureSource((first,), ())
    exact_cap = len(native_wire(SOURCE_CODEC, prefix).encode("utf-8"))
    with pytest.raises(RunnerExecutionError) as caught:
        management_entry_case(episode_source_bytes=exact_cap)
    error = caught.value
    assert isinstance(error.cause, ValueError)
    base, stress = error.finance
    assert base.episode_decisions == (first,)
    assert base.episode_entries == ()
    assert len(base.accepted) == 1
    assert len(base.engine.orders) == 1
    assert base.engine.fills == ()
    assert stress.episode_decisions == ()
    assert stress.accepted == ()
    assert stress.engine.orders == ()
    assert len(error.completed) == 1
    # The earlier approval is an actual original P4 result, never a new grant
    # invented by the allocation error. It and the native order stay visible.
    assert error.completed[0].answer.approval == base.accepted[0].approval
    assert base.engine.orders[0].request.dispatch_key.intent_id == first.intent.intent_id


def test_close_seal_and_reopen_copy_episode_sources_and_original_financial_outputs() -> None:
    case = management_exit_case(additional_financial_boundaries=4, episode_source_bytes=SOURCE_CAP)
    driver = controller(case)
    for profile in (Profile.BASE, Profile.STRESS):
        driver.manage_at(profile, case.boundary)
    finance = case.entry.runner.finance
    assert finance is not None
    job = case.entry.runner.job
    batch = generated_batch(job)
    records = []
    for sequence, snapshot in enumerate(finance.snapshots()):
        prefix = reference_lifecycle_prefix(snapshot)
        assert prefix.issues == ()
        (source,) = prefix.closed
        instrument = source.accepted.instrument
        assert instrument is not None
        bound = bind_reference_closure_candidate(
            source,
            snapshot,
            job=job,
            batch_id=batch.batch_id,
            instrument=instrument,
        )
        assert bound is not None
        document = financial_episode_document(job, bound, snapshot, references())
        assert document.episode_source_wire is not None
        copied = decode_native_wire(SOURCE_CODEC, document.episode_source_wire)
        assert copied.decisions == snapshot.episode_decisions
        assert copied.accepted == snapshot.episode_entries
        assert len(copied.accepted) == 2
        assert copied.decisions[0].registration.batch_id == batch.batch_id
        assert copied.decisions[0].pairing_ref is None
        assert copied.decisions[0].context_publication is None
        assert document.management_source_wire is not None
        assert document.original_risk == bound.original_risk
        assert document.native_cash_change == bound.native_cash_change
        assert document.net_r == bound.net_r
        assert parse_financial_episode_document(document.canonical_bytes()) == document
        records.append(financial_episode_record(document, sequence=sequence))
    bundle = JobBundle.build(job, records)
    wire = b"".join(bundle.lines())
    reopened = decode_bundle(wire, max_bytes=16 * 1024 * 1024, max_records=2)
    assert reopened == bundle
    assert reopened.seal.verify(job, reopened.manifest, reopened.records)
    assert all(row.kind == "FINANCIAL_EPISODE" for row in reopened.records)


def test_legacy_none_cap_keeps_sources_absent_and_omits_optional_episode_wire() -> None:
    case = management_exit_case(additional_financial_boundaries=4, episode_source_bytes=None)
    driver = controller(case)
    driver.manage_at(Profile.BASE, case.boundary)
    finance = case.entry.runner.finance
    assert finance is not None
    snapshot = finance.snapshots()[0]
    assert finance.episode_source_bytes == 0
    assert snapshot.episode_decisions == ()
    assert snapshot.episode_entries == ()
    (source,) = reference_lifecycle_prefix(snapshot).closed
    instrument = source.accepted.instrument
    assert instrument is not None
    job = case.entry.runner.job
    batch = generated_batch(job)
    bound = bind_reference_closure_candidate(
        source,
        snapshot,
        job=job,
        batch_id=batch.batch_id,
        instrument=instrument,
    )
    assert bound is not None
    document = financial_episode_document(job, bound, snapshot, references())
    assert document.episode_source_wire is None
    original_wire = loads_strict(document.canonical_bytes())
    assert isinstance(original_wire, dict)
    assert "episode_source_wire" not in original_wire
    reopened = parse_financial_episode_document(document.canonical_bytes())
    assert reopened == document
    assert reopened.canonical_bytes() == document.canonical_bytes()
