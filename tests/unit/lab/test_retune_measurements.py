"""LE12 mathematical goldens on explicitly synthetic native financial DATA.

Sixteen small declared fill/ledger inputs exercise the original Shortfall and
statistical kernels. Opaque candidate references are synthetic DATA, not Risk
approval, a FIRE, native lifecycle execution, 100 closes or an eligible Report.
No completed source is relabelled or retimed into another registered job.
"""

from __future__ import annotations

from asyncio import CancelledError
from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import TYPE_CHECKING

import pytest

from tests.unit.lab import make_job
from trader.learn.retune import prepare_retune_batch
from trader_domain.contract_family import ContractVenue
from trader_domain.cost_model import CostPolicy
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.lab_bundle import JobBundle, decode_bundle
from trader_domain.lab_financial_document import (
    FinancialEpisodeFill,
    FinancialEpisodeMissing,
    LabFinancialEpisodeDocument,
)
from trader_domain.lab_ledger import FailedTrial, StatisticalPolicy
from trader_domain.lab_records import FinancialEpisodeRecord
from trader_domain.lab_retune_design import RetuneStudyDesign
from trader_domain.lab_retune_grid import RetuneAxis, RetuneGridPolicy, retune_grid
from trader_domain.lab_retune_grid_codec import grid_sha256
from trader_domain.lab_retune_plan import RetuneStudyPlan, plan_retune_study
from trader_domain.lab_retune_schedule import NS_PER_DAY, RetuneSchedulePolicy
from trader_domain.lab_risk_unit import (
    FilledOriginalRiskUnitCandidate,
    OriginalEntryFill,
    OriginalRiskUnitCandidate,
)
from trader_domain.lab_spec import ExperimentSpec, TimeWindow
from trader_domain.lab_splits import CpcvSpec, cpcv_design
from trader_domain.lab_stats import bootstrap_estimate
from trader_domain.latency_model import Profile
from trader_domain.learn_records import CashEvent, EntryLeg, ExactRatio, ExitLeg, ShortfallInput
from trader_domain.risk_intent import WorkingType
from trader_domain.venues import InstrumentKey, margin_model_of
from trader_lab import retune_measurements as measurements
from trader_lab.financial_document import FinancialEpisodeReferences
from trader_lab.report_source import native_fee_ref, report_shortfall_source
from trader_lab.retune_measurements import (
    RetuneBootstrapPolicy,
    RetuneCandidateMeasurements,
    RetuneCandidateSources,
    RetuneEpisodeSources,
    RetuneFoldGroup,
    RetuneMeasurementCancelledError,
    RetuneMeasurementError,
    RetuneMeasurements,
    RetuneMeasurementStoppedError,
    RetunePair,
    RetunePairedSources,
    RetuneReplayCoverage,
    SourceOutcome,
    measure_retune_study,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from trader.store.repos.lab import RegisteredBatch
    from trader_domain.lab_retune_grid import RetuneGrid
    from trader_domain.lab_rng import SplitMix64Stream
    from trader_domain.lab_spec import JobSpec, RegistrationSource
    from trader_domain.lab_stats import BootstrapEstimate

D = Decimal
SLOT_NS = 1_767_488_400_000_000_000
OPAQUE = "1" * 64
RAW_EXITS_CASH = (
    (D(110), D(20)),
    (D(120), D(40)),
    (D(130), D(60)),
    (D(140), D(80)),
    (D(150), D(100)),
    (D(160), D(120)),
    (D(170), D(140)),
    (D(180), D(160)),
)


@dataclass(frozen=True)
class Case:
    plan: RetuneStudyPlan
    grid: RetuneGrid
    batch: RegisteredBatch
    registration_source: RegistrationSource
    cost: CostPolicy
    cpcv: CpcvSpec
    windows: tuple[TimeWindow, ...]
    bootstrap: RetuneBootstrapPolicy
    outcomes: tuple[SourceOutcome, ...]
    sources: tuple[RetuneCandidateSources, ...]


def episode(  # noqa: PLR0913 -- Independent declared native operands, not inferred risk approval.
    job: JobSpec,
    *,
    batch_id: str,
    registration: FinancialEpisodeReferences,
    index: int,
    entry_ns: int,
    quantity: Decimal,
    stop: Decimal,
    exit_price: Decimal,
    cash: Decimal,
) -> RetuneEpisodeSources:
    key = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
    exit_ns = entry_ns + 3_600_000_000_000
    order_id = f"synthetic-order-{index}"
    risk = ExactRatio.of((Fraction(100) - Fraction(stop)) * Fraction(quantity))
    original = OriginalRiskUnitCandidate(
        job_sha256=job.digest(),
        batch_id=batch_id,
        profile=Profile.STRESS,
        decision_ns=entry_ns - 1,
        key=key,
        side=Side.BUY,
        intent_id=f"synthetic-intent-{index}",
        intent_sha256=OPAQUE,
        verdict_hash=OPAQUE,
        approval_hash=OPAQUE,
        inputs_hash=OPAQUE,
        limit_set_hash=job.context.limit_set_hash,
        instrument_sha256=OPAQUE,
        instrument_as_of_ns=entry_ns - 2,
        planned_entry=D(100),
        initial_stop=stop,
        initial_stop_working_type=WorkingType.MARK_PRICE,
        approved_entry=D(100),
        approved_stop=stop,
        approved_quantity=quantity,
        contract_multiplier=D(1),
        settlement_asset="USDT",
    )
    entry = OriginalEntryFill(
        fill_index=0, fill_sha256=OPAQUE, exchange_ns=entry_ns, quantity=quantity, price=D(100)
    )
    filled = FilledOriginalRiskUnitCandidate(
        original=original,
        order_id=order_id,
        request_sha256=OPAQUE,
        engine_profile_ref="SYNTHETIC-MATH-STRESS",
        snapshot_sha256=OPAQUE,
        entry_fills=(entry,),
        actual_entry_quantity=ExactRatio.of(Fraction(quantity)),
        risk_unit=risk,
    )
    fills = (
        FinancialEpisodeFill(
            source_fill_index=0,
            fill_sha256=OPAQUE,
            order_id=order_id,
            exchange_ns=entry_ns,
            quantity=quantity,
            price=D(100),
            maker=False,
            commission=D(0),
            realized_pnl=D(0),
        ),
        FinancialEpisodeFill(
            source_fill_index=1,
            fill_sha256=OPAQUE,
            order_id=f"synthetic-exit-{index}",
            exchange_ns=exit_ns,
            quantity=quantity,
            price=exit_price,
            maker=False,
            commission=D(0),
            realized_pnl=cash,
        ),
    )
    document = LabFinancialEpisodeDocument(
        schema_version=1,
        kind="LAB_CLOSED_FINANCIAL_EPISODE",
        job=job,
        batch_id=batch_id,
        profile=Profile.STRESS,
        registration_source=registration.registration_source,
        original_risk=filled,
        entry_quantity=filled.actual_entry_quantity,
        exit_quantity=filled.actual_entry_quantity,
        native_cash_change=ExactRatio.of(Fraction(cash)),
        net_r=ExactRatio.of(Fraction(cash) / risk.fraction()),
        cash_settlement_currency="USDT",
        commission_asset="USDT",
        trade_ref=None,
        first_boundary=0,
        last_boundary=1,
        entry_fill_indices=(0,),
        exit_fill_indices=(1,),
        funding_indices=(),
        fills=fills,
        funding=(),
        opening_wallet=ExactRatio.of(Fraction(1_000)),
        ending_wallet=ExactRatio.of(Fraction(1_000) + Fraction(cash)),
        paired_result_ref=registration.paired_result_ref,
        registered_pair_ref=registration.registered_pair_ref,
        registered_pair_role_ref=registration.registered_pair_role_ref,
        matched_stratum_ref=registration.matched_stratum_ref,
        cluster_ref=registration.cluster_ref,
        dependence_lags=registration.dependence_lags,
        fee_source_ref="synthetic-observed-zero-fees",
        funding_source_ref="synthetic-observed-empty-funding",
        cost_policy_ref=registration.cost_policy_ref,
        source_ref=registration.source_ref,
        source_sha256=registration.source_sha256,
        missing_bindings=(),
        missing_facts=(FinancialEpisodeMissing.TRADE_REFERENCE, *registration.missing_facts()),
    )
    execution = ShortfallInput(
        margin_model=margin_model_of(key.segment),
        side=PositionDirection.LONG,
        settlement_asset="USDT",
        contract_multiplier=D(1),
        planned_entry=D(100),
        planned_stop=stop,
        decision_mark=D(100),
        entries=(
            EntryLeg(
                quantity=quantity, fill_price=D(100), arrival_mark=D(100), exchange_ns=entry_ns
            ),
        ),
        exits=(
            ExitLeg(
                quantity=quantity,
                fill_price=exit_price,
                decision_mark=exit_price,
                exchange_ns=exit_ns,
            ),
        ),
        fees=tuple(
            CashEvent(
                event_ref=native_fee_ref(row),
                asset="USDT",
                amount=D(0),
                at_ns=row.exchange_ns,
                liquidity="TAKER",
            )
            for row in fills
        ),
        funding=(),
        observed_net_pnl=cash,
        observed_ledger_ref="synthetic-observed-ledger",
    )
    source = report_shortfall_source(
        document, execution, decision=None, max_source_bytes=1_048_576, checkpoint=lambda: None
    )
    record = FinancialEpisodeRecord(
        experiment_ref=job.experiment.experiment_ref,
        trial_ref=job.trial_ref,
        sequence=index,
        context=job.context,
        document=document,
    )
    return RetuneEpisodeSources(record=record, shortfall=source)


def case(
    *,
    quantity: Decimal,
    stop: Decimal,
    exits_cash: tuple[tuple[Decimal, Decimal], ...],
    cost_ref: str | None,
) -> Case:
    axes = (RetuneAxis("risk_fraction", D(1), D(1), D(0), D(2)),)
    design = RetuneStudyDesign(max_candidates=3, cpcv_groups=4, cpcv_test_groups=2, cscv_blocks=4)
    grid_policy = RetuneGridPolicy(max_params=1, max_candidates=3)
    grid = retune_grid(axes, grid_policy)
    plan = plan_retune_study(
        lineage_id="synthetic-math-lineage",
        at_ns=SLOT_NS,
        last_run_ns=SLOT_NS - 7 * NS_PER_DAY,
        new_trades=100,
        throttle=False,
        axes=axes,
        design=design,
        schedule_policy=RetuneSchedulePolicy(),
        grid_policy=grid_policy,
    )
    assert isinstance(plan, RetuneStudyPlan)
    template = make_job()
    experiment = ExperimentSpec.model_validate(
        {
            **template.experiment.model_dump(mode="json"),
            "experiment_ref": plan.study_id,
            "grid_sha256": grid_sha256(grid),
            "window": {"start_ns": plan.window_start_ns, "end_ns": plan.window_end_ns},
        }
    )
    batch = prepare_retune_batch(
        plan=plan,
        grid=grid,
        experiment=experiment,
        context=template.context,
        shard=template.shard,
        statistical_policy=StatisticalPolicy(minimum_candidates=16, cash_dominance_max=D("0.5")),
        deadline_utc_ns=SLOT_NS + NS_PER_DAY,
    )
    assert batch.source is not None
    registration_source = batch.source
    cost = CostPolicy(
        policy_ref="synthetic-math-2x",
        stress_multiple=D(2),
        max_row_age_ns=1,
        own_decay_ns=1,
        impact_y=D("0.1"),
    )
    coverage = RetuneReplayCoverage(
        window=experiment.window, through_ns=experiment.window.end_ns, source=registration_source
    )
    cpcv = CpcvSpec(
        groups=4,
        test_groups=2,
        min_groups=2,
        max_hold_ns=3_600_000_000_000,
        feature_lookback_ns=3_600_000_000_000,
    )
    split = cpcv_design(experiment.window, cpcv)
    windows = split.groups
    jobs = {job.trial_ref: job for job in batch.jobs}
    variant = jobs[plan.candidate_ids[0]]
    quo = jobs[plan.status_quo_id]
    references = FinancialEpisodeReferences(
        registration_source=registration_source,
        paired_result_ref=None,
        registered_pair_ref=None,
        registered_pair_role_ref=None,
        matched_stratum_ref=None,
        cluster_ref=None,
        dependence_lags=None,
        cost_policy_ref=cost_ref,
        source_ref=None,
        source_sha256=None,
    )
    variant_rows: list[RetuneEpisodeSources] = []
    quo_rows: list[RetuneEpisodeSources] = []
    for index, (exit_price, cash) in enumerate(exits_cash):
        at_ns = windows[index // 2].start_ns + (index % 2 + 1) * NS_PER_DAY
        variant_rows.append(
            episode(
                variant,
                batch_id=batch.batch_id,
                registration=references,
                index=index,
                entry_ns=at_ns,
                quantity=quantity,
                stop=stop,
                exit_price=exit_price,
                cash=cash,
            )
        )
        quo_rows.append(
            episode(
                quo,
                batch_id=batch.batch_id,
                registration=references,
                index=index,
                entry_ns=at_ns,
                quantity=D(1),
                stop=D(90),
                exit_price=D(100),
                cash=D(0),
            )
        )

    def groups(rows: tuple[RetuneEpisodeSources, ...]) -> tuple[RetuneFoldGroup, ...]:
        return tuple(
            RetuneFoldGroup(
                fold_index=fold,
                group_index=group,
                coverage=RetuneReplayCoverage(
                    window=windows[group],
                    through_ns=windows[group].end_ns,
                    source=registration_source,
                ),
                episodes=(rows[2 * group + (fold + group) % 2],),
            )
            for fold, selected in enumerate(split.test_combinations)
            for group in selected
        )

    variant_episodes, quo_episodes = tuple(variant_rows), tuple(quo_rows)
    paired = RetunePairedSources(
        registration=batch.source,
        variant_role_ref=variant.trial_ref,
        status_quo_role_ref=quo.trial_ref,
        coverage=coverage,
        pairs=tuple(
            RetunePair(variant=left, status_quo=right)
            for left, right in zip(variant_episodes, quo_episodes, strict=True)
        ),
    )
    sources = (
        RetuneCandidateSources(
            job=variant,
            coverage=coverage,
            episodes=variant_episodes,
            fold_groups=groups(variant_episodes),
            paired=paired,
        ),
        RetuneCandidateSources(
            job=quo,
            coverage=coverage,
            episodes=quo_episodes,
            fold_groups=groups(quo_episodes),
            paired=None,
        ),
    )
    bundles = tuple(
        JobBundle.build(source.job, tuple(row.record for row in source.episodes))
        for source in sources
    )
    decoded = tuple(
        decode_bundle(b"".join(bundle.lines()), max_bytes=1_048_576, max_records=32)
        for bundle in bundles
    )
    failed = FailedTrial(
        job=jobs[plan.candidate_ids[-1]], outcome="ABORTED", reason="original-source-cancelled"
    )
    bootstrap = RetuneBootstrapPolicy(
        draws=64,
        alpha=D("0.1"),
        min_block_length=1,
        max_block_length=3,
        purpose="synthetic-le12-paired",
        max_observations=256,
    )
    return Case(
        plan,
        grid,
        batch,
        registration_source,
        cost,
        cpcv,
        windows,
        bootstrap,
        (*decoded, failed),
        sources,
    )


def ordinary_case() -> Case:
    return case(quantity=D(2), stop=D(90), exits_cash=RAW_EXITS_CASH, cost_ref="synthetic-math-2x")


def measure(value: Case) -> RetuneMeasurements:
    return measure_retune_study(
        value.plan,
        value.grid,
        value.batch.registration,
        outcomes=value.outcomes,
        sources=value.sources,
        cpcv_policy=value.cpcv,
        cscv_windows=value.windows,
        bootstrap_policy=value.bootstrap,
        cost_policy=value.cost,
        checkpoint=lambda: None,
    )


def test_actual_path_assembly_exact_units_and_retune_roles_without_pattern_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    value = ordinary_case()
    seen: list[tuple[Decimal, ...]] = []
    original = bootstrap_estimate

    def observed(
        values: Sequence[Decimal],
        *,
        draws: int,
        block_length: int,
        alpha: Decimal,
        stream: SplitMix64Stream,
    ) -> BootstrapEstimate | None:
        seen.append(tuple(values))
        return original(values, draws=draws, block_length=block_length, alpha=alpha, stream=stream)

    monkeypatch.setattr(measurements, "bootstrap_estimate", observed)
    result = measure(replace(value, outcomes=tuple(reversed(value.outcomes))))
    variant = result.candidates[0]
    assert isinstance(variant, RetuneCandidateMeasurements)
    assert variant.path_means == (D("4.75"), D("4.75"), D("4.5"))
    assert variant.j == D("4.5")
    assert variant.blocks is not None
    assert variant.blocks.scores == (D("1.5"), D("3.5"), D("5.5"), D("7.5"))
    assert tuple(row.fraction() for row in variant.paired_differences) == tuple(
        Fraction(n) for n in (1, 2, 3, 4, 5, 6, 7, 8)
    )
    assert seen == [tuple(D(n) for n in (1, 2, 3, 4, 5, 6, 7, 8))]
    assert variant.paired is not None
    assert D(1) <= variant.paired.mean_lcb <= D(8)
    assert variant.paired.draws == 64
    assert variant.unavailable == ()
    assert variant.sources is value.sources[0]
    assert variant.sources.episodes[0].record.document.original_risk.risk_unit.fraction() == 20
    assert value.sources[1].episodes[0].record.document.original_risk.risk_unit.fraction() == 10
    assert all(row.record.document.registered_pair_ref is None for row in variant.sources.episodes)
    assert isinstance(result.candidates[-1], FailedTrial)
    assert result.candidates[-1].reason == "original-source-cancelled"
    assert tuple(row.job.trial_ref for row in result.outcomes) == value.plan.candidate_ids


def test_nonterminating_financial_ratios_survive_the_original_statistical_boundary() -> None:
    value = case(
        quantity=D(3), stop=D(97), exits_cash=((D(101), D(3)),) * 8, cost_ref="synthetic-math-2x"
    )
    with localcontext() as context:
        context.prec = 6
        result = measure(value)
    variant = result.candidates[0]
    assert isinstance(variant, RetuneCandidateMeasurements)
    assert variant.j is not None
    assert abs(Fraction(variant.j) - Fraction(1, 3)) <= Fraction(1, 10**33)
    assert variant.paired_differences[0].fraction() == Fraction(1, 3)
    assert variant.sources is not None
    assert variant.sources.episodes[0].record.document.net_r.fraction() == Fraction(1, 3)
    assert variant.sources.episodes[0].shortfall.decomposition.risk_unit.fraction() == 9
    assert variant.paired is None
    assert any(
        row.reason == "ORIGINAL_PAIRED_BLOCK_LENGTH_UNAVAILABLE" for row in variant.unavailable
    )


def test_absent_fold_empty_group_and_unmatured_source_never_become_zero_returns() -> None:
    value = ordinary_case()
    first = value.sources[0]
    missing = replace(first, fold_groups=first.fold_groups[1:])
    empty = replace(
        first, fold_groups=(replace(first.fold_groups[0], episodes=()), *first.fold_groups[1:])
    )
    early = RetuneReplayCoverage(
        window=value.windows[0],
        through_ns=value.windows[0].start_ns,
        source=value.registration_source,
    )
    immature = replace(
        first, fold_groups=(replace(first.fold_groups[0], coverage=early), *first.fold_groups[1:])
    )
    for source, reason in (
        (missing, "ORIGINAL_FOLD_GROUP_UNAVAILABLE"),
        (empty, "ORIGINAL_EMPTY_GROUP_MEAN_UNAVAILABLE"),
        (immature, "ORIGINAL_MATURITY_UNAVAILABLE"),
    ):
        measured = measure(replace(value, sources=(source, value.sources[1]))).candidates[0]
        assert isinstance(measured, RetuneCandidateMeasurements)
        assert measured.j is None
        assert any(row.reason == reason for row in measured.unavailable)
        assert measured.blocks is not None


def test_missing_original_cost_source_keeps_numeric_evidence_unavailable() -> None:
    value = case(quantity=D(2), stop=D(90), exits_cash=RAW_EXITS_CASH, cost_ref=None)
    row = measure(value).candidates[0]
    assert isinstance(row, RetuneCandidateMeasurements)
    assert row.j is None
    assert row.paired is None
    assert row.blocks is None
    assert {item.component for item in row.unavailable} == {"CPCV", "PAIRED", "BLOCKS"}
    assert any(item.reason == "ORIGINAL_COST_POLICY_UNAVAILABLE" for item in row.unavailable)


def test_original_retune_role_ids_and_chronological_pairs_are_required() -> None:
    value = ordinary_case()
    source = value.sources[0]
    assert source.paired is not None
    bad_role = replace(
        source, paired=replace(source.paired, variant_role_ref=value.plan.candidate_ids[-1])
    )
    reversed_time = replace(
        source, paired=replace(source.paired, pairs=tuple(reversed(source.paired.pairs)))
    )
    for changed, reason in (
        (bad_role, "RETUNE_MEASUREMENT_RETUNE_ROLES_MISMATCH"),
        (reversed_time, "RETUNE_MEASUREMENT_PAIRED_CHRONOLOGY_REQUIRED"),
    ):
        with pytest.raises(RetuneMeasurementStoppedError) as caught:
            measure(replace(value, sources=(changed, value.sources[1])))
        assert isinstance(caught.value.__cause__, RetuneMeasurementError)
        assert str(caught.value.__cause__) == reason
        assert caught.value.result.outcomes == value.outcomes


def test_sources_from_another_original_bundle_are_not_candidate_observations() -> None:
    value = ordinary_case()
    source = value.sources[0]
    unrelated = value.sources[1].episodes[0]
    crossed = replace(
        source,
        fold_groups=(
            replace(source.fold_groups[0], episodes=(unrelated,)),
            *source.fold_groups[1:],
        ),
    )
    with pytest.raises(RetuneMeasurementStoppedError) as caught:
        measure(replace(value, sources=(crossed, value.sources[1])))
    assert str(caught.value.__cause__) == "RETUNE_MEASUREMENT_ORIGINAL_RECORD_REQUIRED"


def test_actual_observation_allocation_refuses_before_numeric_kernels() -> None:
    value = ordinary_case()
    smaller = replace(value.bootstrap, max_observations=1)
    with pytest.raises(
        RetuneMeasurementError, match="RETUNE_MEASUREMENT_OBSERVATION_ALLOCATION_EXHAUSTED"
    ):
        measure(replace(value, bootstrap=smaller))


def test_cancellation_retains_current_completed_numeric_components(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    value = ordinary_case()
    cancelled = False

    def completed(
        values: Sequence[Decimal],
        *,
        draws: int,
        block_length: int,
        alpha: Decimal,
        stream: SplitMix64Stream,
    ) -> BootstrapEstimate | None:
        nonlocal cancelled
        result = bootstrap_estimate(
            values, draws=draws, block_length=block_length, alpha=alpha, stream=stream
        )
        cancelled = True
        return result

    def checkpoint() -> None:
        if cancelled:
            raise CancelledError("original numerical-source cancellation")

    monkeypatch.setattr(measurements, "bootstrap_estimate", completed)
    with pytest.raises(RetuneMeasurementCancelledError) as caught:
        measure_retune_study(
            value.plan,
            value.grid,
            value.batch.registration,
            outcomes=value.outcomes,
            sources=value.sources,
            cpcv_policy=value.cpcv,
            cscv_windows=value.windows,
            bootstrap_policy=value.bootstrap,
            cost_policy=value.cost,
            checkpoint=checkpoint,
        )
    partial = caught.value.result
    assert partial.outcomes == value.outcomes
    assert len(partial.candidates) == 1
    row = partial.candidates[0]
    assert isinstance(row, RetuneCandidateMeasurements)
    assert row.j == D("4.5")
    assert row.paired is not None
    assert tuple(item.fraction() for item in row.paired_differences) == tuple(
        Fraction(n) for n in (1, 2, 3, 4, 5, 6, 7, 8)
    )
    assert row.blocks is None
    assert any(
        item.component == "BLOCKS" and item.reason == "MEASUREMENT_NOT_REACHED"
        for item in row.unavailable
    )
    assert isinstance(caught.value.__cause__, CancelledError)
