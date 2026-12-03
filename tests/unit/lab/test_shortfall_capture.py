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
from tests.unit.lab.management_case import (
    FRAME,
    MANAGEMENT_START_MS,
    EntryStudyBinding,
    ManagementEntryCase,
    management_entry_case,
    management_exit_case,
    management_exit_events,
)
from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE
from tests.unit.lab.test_crp3_plan import MINUTES, composer_case
from tests.unit.lab.test_financial_document import closure, references
from tests.unit.lab.test_generated_worker import generated_batch
from tests.unit.lab.test_management_close import controller
from tests.unit.lab.test_reference_finance import finance_case
from tests.unit.lab.test_reference_lifecycle import closed_source
from trader.learn.retune import prepare_retune_batch
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.cost_model import CostPolicy
from trader_domain.exchange_models import OrderStatus
from trader_domain.lab_bundle import JobBundle, decode_bundle
from trader_domain.lab_financial_document import LabFinancialEpisodeDocument
from trader_domain.lab_records import FinancialEpisodeRecord
from trader_domain.lab_retune_design import RetuneStudyDesign
from trader_domain.lab_retune_grid import RetuneAxis, RetuneGridPolicy, retune_grid
from trader_domain.lab_retune_grid_codec import grid_sha256
from trader_domain.lab_retune_plan import RetuneStudyPlan
from trader_domain.lab_retune_schedule import RetuneReason
from trader_domain.lab_spec import ExperimentSpec, RegistrationSource, TimeWindow
from trader_domain.lab_splits import CpcvSpec, cpcv_design
from trader_domain.lab_study_measurements import (
    RetuneBootstrapPolicy,
    StudyCandidateInput,
    StudyCandidateMeasurement,
    StudyEpisodeRef,
    StudyMeasurementAllocation,
    StudyMeasurementInput,
    StudyMeasurementSpec,
    StudySealedJobInput,
    build_study_measurement_delivery,
    decode_study_measurement_delivery,
)
from trader_domain.latency_model import Profile
from trader_domain.learn_records import shortfall
from trader_domain.market_quality import DataState
from trader_domain.native_wire import decode_native_wire, native_wire
from trader_domain.replay_events import AggTradePrint, ReplayEvent, event_order_key
from trader_domain.replay_merge import ReplayClock, ReplayLoop
from trader_domain.risk_inputs import (
    LiquidityFacts,
    LiquiditySource,
    MarketFacts,
    MarkSample,
    SymbolQuality,
)
from trader_domain.risk_records import content_hash
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.rule_specs import HOLD_MAX_BARS, STOP_ATR
from trader_domain.venue_content import core_content
from trader_domain.venue_core import LiquidityLevel, MarketFrame, VenueCore
from trader_lab import report_source, retune_measurement_wire
from trader_lab.finance import (
    ReferenceBook,
    ReferenceEpisodeCaptureSource,
    ReferenceFinance,
    ReferenceFinanceSnapshot,
)
from trader_lab.financial_document import financial_episode_document, financial_episode_record
from trader_lab.lifecycle import bind_reference_closure_candidate, reference_lifecycle_prefix
from trader_lab.report_marks import ReportArrivalMark, ReportDecisionMark, ReportExitMark
from trader_lab.report_source import ReportShortfallSource
from trader_lab.runner import RunnerCancelledError, RunnerDeadlineError
from trader_lab.shortfall_capture import CapturedShortfall, compile_report_shortfall

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from tests.unit.lab.management_case import EntryStudyBinder
    from trader_domain.data_manifest import DataManifest
    from trader_domain.lab_spec import JobSpec
    from trader_domain.lab_study_measurements import StudyMeasurementsProjection
    from trader_domain.learn_adapt import AdaptationSet, RuleVersion
    from trader_domain.learn_records import Shortfall, ShortfallInput
    from trader_domain.strategy_definition import CodeRuleDefinition
    from trader_lab.episode_source import EpisodeAcceptedSource

D = Decimal
EPISODE_SOURCE_CAP = 16 * 1024 * 1024
COMPILED_SOURCE_CAP = 16 * 1024 * 1024


def prepared_entry(
    *,
    capture: bool = True,
    processing: ManualClock | None = None,
    cancelled: Callable[[], bool] | None = None,
    bind_study: EntryStudyBinder | None = None,
) -> tuple[ManagementEntryCase, tuple[ReplayEvent, ...]]:
    setup_ns = (
        composer_case(timeframe=FRAME, warm=False, start_ms=MANAGEMENT_START_MS)
        .events[-1]
        .available_ns
    )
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
        bind_study=bind_study,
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
    batch = generated_batch(job) if entry.study is None else entry.study.batch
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


def _singleton_study(
    template: JobSpec, definition: CodeRuleDefinition, manifest: DataManifest
) -> tuple[EntryStudyBinding, CpcvSpec]:
    """Declare a clipped research roster before any replay, FIRE or financial DATA."""
    selected = next(row for row in definition.param_values if row.name == STOP_ATR)
    parameter = next(row for row in definition.param_specs if row.name == STOP_ATR)
    grid = retune_grid(
        (
            RetuneAxis(
                STOP_ATR, selected.value, parameter.grid_step, selected.value, selected.value
            ),
        ),
        RetuneGridPolicy(max_params=1, max_candidates=3),
    )
    plan = RetuneStudyPlan(
        lineage_id=definition.lineage_id,
        reason=RetuneReason.THROTTLE,
        slot_start_ns=None,
        window_end_ns=template.experiment.window.end_ns,
        design=RetuneStudyDesign(
            cpcv_groups=4, cpcv_test_groups=2, cscv_blocks=4, max_candidates=3
        ),
        candidate_ids=tuple(row.candidate_id for row in grid.candidates),
        status_quo_id=grid.status_quo.candidate_id,
    )
    family = RegistrationSource(
        kind="CODE_RULE_DEFINITION",
        ref=definition.rule_version_id,
        document_json=definition.content_bytes().decode("ascii"),
        sha256=definition.content_sha256(),
    )
    experiment = ExperimentSpec.model_validate(
        template.experiment.model_dump(mode="python")
        | {
            "experiment_ref": plan.study_id,
            "grid_sha256": grid_sha256(grid),
            "rule_spec_sha256": family.sha256,
            "window": TimeWindow(start_ns=plan.window_start_ns, end_ns=plan.window_end_ns),
        }
    )
    # The existing synthetic caller's declared admission DATA is reused before
    # execution. This is not a durable Core registration or worker admission.
    admission = generated_batch(template)
    batch = prepare_retune_batch(
        plan=plan,
        grid=grid,
        experiment=experiment,
        context=template.context,
        shard=template.shard,
        statistical_policy=admission.policy,
        deadline_utc_ns=admission.deadline_utc_ns,
        baseline_parameters=definition.param_values,
    )
    hold = next(row.value for row in definition.param_values if row.name == HOLD_MAX_BARS)
    policy = CpcvSpec(
        groups=4,
        test_groups=2,
        min_groups=2,
        max_hold_ns=int(hold) * definition.timeframe.milliseconds * NS_PER_MS,
        feature_lookback_ns=max(row.end_ns - row.start_ns for row in manifest.files),
    )
    (job,) = batch.jobs
    assert job.parameters_sha256 == content_hash(definition.param_values)
    return EntryStudyBinding(batch, job.trial_ref, family), policy


def _native_study_allocation() -> StudyMeasurementAllocation:
    """Independent engineering units, never inferred from the completed payload."""
    return StudyMeasurementAllocation(
        max_bundle_bytes=1_048_576,
        max_total_bundle_bytes=1_048_576,
        max_records_per_bundle=8,
        max_total_records=8,
        max_finance_wire_bytes=8_388_608,
        max_total_finance_wire_bytes=8_388_608,
        max_total_finance_snapshots=4,
        max_episode_references=64,
        max_fold_cells=64,
        max_cpcv_paths=32,
        max_shortfall_source_bytes=COMPILED_SOURCE_CAP,
        max_bootstrap_draws=256,
        max_resampled_points=65_536,
        max_projection_bytes=8_388_608,
    )


def _native_study_methods() -> tuple[RetuneBootstrapPolicy, CostPolicy, StudyMeasurementAllocation]:
    """Declare method/allocation inputs before replay, without inventing cost availability."""
    return (
        RetuneBootstrapPolicy(
            draws=64,
            alpha=D(".1"),
            min_block_length=1,
            max_block_length=3,
            purpose="synthetic-native-source-cache",
            max_observations=256,
        ),
        CostPolicy(
            policy_ref="synthetic-math-2x",
            stress_multiple=D(2),
            max_row_age_ns=1,
            own_decay_ns=1,
            impact_y=D(".1"),
        ),
        _native_study_allocation(),
    )


def _native_study_packet(
    entry: ManagementEntryCase,
    snapshots: tuple[ReferenceFinanceSnapshot, ...],
    policy: CpcvSpec,
    methods: tuple[RetuneBootstrapPolicy, CostPolicy, StudyMeasurementAllocation],
) -> tuple[StudyMeasurementSpec, StudyMeasurementInput, JobBundle]:
    assert entry.study is not None
    bootstrap, cost, allocation = methods
    records = tuple(
        financial_episode_record(original_document(entry, snapshot)[0], sequence=index)
        for index, snapshot in enumerate(snapshots)
    )
    bundle = JobBundle.build(entry.runner.job, records)
    spec = StudyMeasurementSpec(
        batch=entry.study.batch, measurement_code_version=entry.runner.job.context.code_version
    )
    stress = next(row for row in records if row.document.profile is Profile.STRESS)
    packet = StudyMeasurementInput(
        subject_sha256=spec.digest(),
        outcomes=(
            StudySealedJobInput(
                job=bundle.job.digest(),
                seal_sha256=bundle.seal.sha256,
                bundle_wire=b"".join(bundle.lines()).decode("utf-8"),
                finance_wire=native_wire(
                    TypeAdapter(tuple[ReferenceFinanceSnapshot, ...]), snapshots
                ),
            ),
        ),
        sources=(
            StudyCandidateInput(
                job=bundle.job.digest(),
                coverage=None,
                episodes=(StudyEpisodeRef(job=bundle.job.digest(), sequence=stress.sequence),),
                fold_groups=(),
                paired=None,
            ),
        ),
        cpcv_policy=policy,
        cscv_windows=cpcv_design(bundle.job.experiment.window, policy).groups,
        bootstrap_policy=bootstrap,
        cost_policy=cost,
        allocation=allocation,
    )
    return spec, packet, bundle


def _assert_native_source_cache(
    bundle: JobBundle,
    compiled: list[ReportShortfallSource],
    result: StudyMeasurementsProjection,
) -> None:
    assert len(compiled) == len(result.compiled_sources) == 2
    assert not result.source_unavailable
    for row, original in zip(result.compiled_sources, compiled, strict=True):
        source = ReportShortfallSource.from_bytes(row.source_wire.encode("ascii"))
        assert source == original
        assert row.ref.job == bundle.job.digest()
        record = bundle.records[row.ref.sequence]
        assert isinstance(record, FinancialEpisodeRecord)
        assert source.financial == record.document
        assert source.decomposition.observed_net_r == source.financial.net_r
        assert source.execution.decision_mark == D("103.01")
        assert {leg.arrival_mark for leg in source.execution.entries} == {D("103.03")}
        assert {leg.fill_price for leg in source.execution.entries} == {D(103)}
        assert {leg.decision_mark for leg in source.execution.exits} == {D("97.97")}
        assert {leg.fill_price for leg in source.execution.exits} == {D("97.98")}


def test_native_prebound_singleton_study_compiles_original_sources_and_seals_delivery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    studies: list[tuple[EntryStudyBinding, CpcvSpec]] = []
    compiled: list[ReportShortfallSource] = []

    def bind(
        job: JobSpec,
        definition: CodeRuleDefinition,
        _version: RuleVersion,
        _adaptation: AdaptationSet,
        manifest: DataManifest,
    ) -> EntryStudyBinding:
        study = _singleton_study(job, definition, manifest)
        studies.append(study)
        return study[0]

    def observe(
        document: LabFinancialEpisodeDocument,
        snapshot: ReferenceFinanceSnapshot,
        *,
        decision: EpisodeAcceptedSource | None,
        max_source_bytes: int,
        checkpoint: Callable[[], None],
    ) -> CapturedShortfall:
        result = compile_report_shortfall(
            document,
            snapshot,
            decision=decision,
            max_source_bytes=max_source_bytes,
            checkpoint=checkpoint,
        )
        assert not result.missing
        assert result.source is not None
        compiled.append(result.source)
        return result

    methods = _native_study_methods()
    entry, events = prepared_entry(bind_study=bind)
    (study,) = studies
    binding, policy = study
    assert entry.study is binding
    assert entry.runner.job is binding.batch.jobs[0]
    assert entry.source.job is entry.runner.job
    finish_entry(entry, events)
    assert entry.runner.finance is not None
    snapshots = entry.runner.finance.snapshots()
    assert {row.profile for row in snapshots} == {Profile.BASE, Profile.STRESS}
    assert all(row.engine.quantity == 0 and not row.report_mark_errors for row in snapshots)
    spec, packet, bundle = _native_study_packet(entry, snapshots, policy, methods)
    assert spec.batch is binding.batch
    monkeypatch.setattr(retune_measurement_wire, "compile_report_shortfall", observe)
    result = retune_measurement_wire.execute_study_measurements(
        spec, packet, checkpoint=lambda: entry.runner.checkpoint(entry.completed)
    )
    _assert_native_source_cache(bundle, compiled, result)
    assert all(row.financial.batch_id == binding.batch.batch_id for row in compiled)
    (candidate,) = result.candidates
    assert isinstance(candidate, StudyCandidateMeasurement)
    assert candidate.j is None
    assert candidate.paired is None
    assert candidate.blocks is None
    assert {row.component for row in candidate.unavailable} == {"CPCV", "PAIRED", "BLOCKS"}
    delivery = build_study_measurement_delivery(spec, packet, result, max_bytes=8_388_608)
    restored = decode_study_measurement_delivery(
        delivery.canonical_bytes(), spec=spec, packet=packet, max_bytes=8_388_608
    )
    assert restored == delivery
    assert restored.measurement.compiled_sources == result.compiled_sources
    assert restored.batch_id == binding.batch.batch_id
    assert restored.subject_sha256 == restored.seal.subject_sha256 == spec.digest()
    assert restored.recipe_sha256 == restored.seal.recipe_sha256 == packet.digest()
    assert tuple(row.job for row in restored.outcomes) == (bundle.job.digest(),)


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


def management_mark(query_ns: int, *, future: bool) -> MarketFacts:
    """Declare a partial native market input, without supplying entry health."""
    return MarketFacts(
        symbol=KEY.symbol,
        venue=KEY.segment,
        mark=MarkSample(
            mark_price=D("99.73"),
            index_price=D("99.73"),
            funding_rate=None,
            next_funding_ms=query_ns // NS_PER_MS + FRAME.milliseconds,
            as_of_utc_ns=query_ns + NS_PER_MS if future else query_ns,
        ),
        last_price=None,
        last_price_as_of_utc_ns=None,
        quality=SymbolQuality(
            symbol=KEY.symbol,
            venue=KEY.segment,
            state=DataState.UNKNOWN,
            excluded=False,
            provisional=False,
            gate_open=False,
            book_judged=False,
            ntc_codes=(),
            as_of_utc_ns=query_ns,
        ),
        liquidity=LiquidityFacts(
            symbol=KEY.symbol,
            source=LiquiditySource.MARKET_VIEW,
            volume=None,
            top=None,
            depth=None,
            impact=None,
        ),
        series=None,
        sessions=None,
        sessions_as_of_utc_ns=None,
        integrity=None,
    )


@pytest.mark.parametrize("future", [False, True])
def test_actual_management_close_preserves_future_mark_data_without_reporting_it(
    future: bool,
) -> None:
    query_ns = management_exit_events()[-1].available_ns
    market = management_mark(query_ns, future=future)
    case = management_exit_case(
        additional_financial_boundaries=4,
        episode_source_bytes=EPISODE_SOURCE_CAP,
        management_markets=(market,),
    )
    driver = controller(case)
    for profile in (Profile.BASE, Profile.STRESS):
        driver.manage_at(profile, case.boundary)
    finance = case.entry.runner.finance
    assert finance is not None
    for snapshot in finance.snapshots():
        (execution,) = snapshot.management_executions
        assert execution.decision.answer.verdict.decision is not VerdictDecision.REJECTED
        assert execution.error_type is None
        assert execution.native_order is not None
        assert execution.native_order.status is OrderStatus.FILLED
        assert snapshot.engine.quantity == 0
        marks = tuple(
            row
            for row in snapshot.report_marks
            if isinstance(row, ReportDecisionMark)
            and row.intent == execution.decision.produced.intent
        )
        (captured,) = marks
        assert captured.mark == market.mark
        assert captured.missing == ()
        assert captured.query_utc_ns == query_ns
        assert captured.risk_publication.available_ns <= query_ns
        document, decision = original_document(case.entry, snapshot)
        result = compile_report_shortfall(
            document,
            snapshot,
            decision=decision,
            max_source_bytes=COMPILED_SOURCE_CAP,
            checkpoint=lambda: case.entry.runner.checkpoint(case.entry.completed),
        )
        if future:
            assert result.source is None
            assert result.missing == ("ORIGINAL_DECISION_MARK_NOT_YET_CAUSAL",)
        else:
            assert result.source is not None
            assert result.missing == ()
            assert {row.decision_mark for row in result.source.execution.exits} == {D("99.73")}
        assert captured.mark == market.mark
        assert snapshot.engine.quantity == 0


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
