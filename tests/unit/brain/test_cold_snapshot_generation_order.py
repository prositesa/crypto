"""One real-journal ordering control; source/roster inputs are declared unit DATA.

Fresh closed START2/call/prediction/FINISH history feeds the ORIGINAL observed
label publisher. No persisted V1 history is promoted. Only Daily/WeightBook
publish snapshots. The independent oracle supplies no retention input.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

from tests.unit.brain import test_scores as inputs
from tests.unit.brain.pack_builders import AS_OF_MS
from tests.unit.brain.test_labels import Cycle, bars
from tests.unit.brain.test_original_timing_runtime import Observations
from trader.agent.brain.daily_snapshots import DailySnapshotIndex, DailySnapshots
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.labels import LabelSubject, label_subjects
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.scores import (
    ForecastCells,
    ScorePolicy,
    WeightBook,
    forecast_roster_cells,
    score_books,
    scored_join,
)
from trader.sys.service.brain_labels import published_label
from trader_domain.brain_baseline_state import BaselineLabelEvidenceV1, BaselinePageV1
from trader_domain.brain_calibration import (
    CalibrationSource,
    calibrate_cell,
    successor_calibration_prior,
)
from trader_domain.brain_catalog import Role
from trader_domain.brain_ids import cycle_id_of
from trader_domain.brain_pack import PackSession
from trader_domain.brain_records import (
    DAILY_DUE_UTC_NS,
    DAILY_UTC_DAY_NS,
    AiCallRecord,
    CalibrationSnapshotRecordV2,
    CycleFinishedRecord,
    CycleFinishState,
    CycleRequestFinish,
    CycleRequestState,
    CycleStartedRecordV2,
    ExchangeTimingV1,
    OutcomeLabelRecord,
    OutcomeLabelRecordV2,
    PredictionRecord,
    WeightSnapshotRecordV2,
)
from trader_domain.brain_targets import DEFAULT_LABEL_POLICY, reference_open_ms
from trader_domain.brain_weights import WeightPolicy
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractFamily
from trader_domain.market_models import KlineBar, KlinePage

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_scoring import ScoreCell
    from trader_domain.brain_weights import WeightSnapshot


CLI = "2.1.292"
OPUS, HAIKU, SONNET = "opus", "haiku", "sonnet"
POLICY = ScorePolicy(cadence_s=inputs.CADENCE_MS // 1000, weights=WeightPolicy())


def _next_due(after_ms: int) -> int:
    return (after_ms * NS_PER_MS // DAILY_UTC_DAY_NS + 1) * DAILY_UTC_DAY_NS + DAILY_DUE_UTC_NS


@dataclass
class CurrentRosterData:
    """The public WeightBook input boundary, not a runtime readiness producer."""

    model: str

    def read(self) -> tuple[ScoreCell, ...]:
        return forecast_roster_cells(inputs.A, self.model, CLI)


def _append_generation(
    journal: BrainJournal,
    clock: ManualClock,
    packs: dict[str, EvidencePack],
    index: int,
    answer: inputs.Answer,
) -> tuple[PredictionRecord, ...]:
    # Fresh original call/prediction constructors; no legacy label is ever appended.
    assert answer.horizons == ()
    pack, rows = inputs.cycle_records(index, [answer])
    assert not any(isinstance(row, OutcomeLabelRecord) for row in rows)
    packs[pack.content_sha256()] = pack
    boundary = inputs.boundary(index)
    clock.advance_ns(boundary * NS_PER_MS - clock.now_utc_ns())
    start = journal.append(
        CycleStartedRecordV2(
            at_utc_ns=clock.now_utc_ns(),
            cycle_id=cycle_id_of(boundary),
            boundary_exch_ms=boundary,
            pack_sha256=pack.content_sha256(),
            pack_ref=pack.pack_ref,
            symbols=pack.symbol_names(),
            providers=(answer.provider,),
            horizons_s=(inputs.HOUR_S,),
            pool_min_ok=1,
        )
    )
    predictions: list[PredictionRecord] = []
    call_hash: str | None = None
    call_id: str | None = None
    for row in rows:
        if isinstance(row, (AiCallRecord, PredictionRecord)):
            clock.advance_ns(row.at_utc_ns - clock.now_utc_ns())
            entry = journal.append(row)
            if isinstance(row, AiCallRecord):
                call_hash, call_id = entry.record_hash, row.request_id
            else:
                predictions.append(row)
    assert call_hash is not None
    assert call_id is not None
    receipt_ms = max(row.receipt_exch_ms for row in predictions)
    clock.advance_ns(receipt_ms * NS_PER_MS - clock.now_utc_ns())
    journal.append(
        CycleFinishedRecord(
            at_utc_ns=clock.now_utc_ns(),
            cycle_id=cycle_id_of(boundary),
            started_record_hash=start.record_hash,
            pack_sha256=pack.content_sha256(),
            state=CycleFinishState.COMPLETE,
            requests=(
                CycleRequestFinish(
                    provider_id=answer.provider,
                    request_id=call_id,
                    attempt=0,
                    state=CycleRequestState.RESULT_RECORDED,
                    result_record_hash=call_hash,
                    reason_code=None,
                ),
            ),
            prediction_ids=tuple(sorted(row.prediction_id for row in predictions)),
        )
    )
    return tuple(predictions)


def _observed_evidence(
    subject: LabelSubject,
    clock: ManualClock,
    pack: EvidencePack,
) -> BaselineLabelEvidenceV1:
    start = reference_open_ms(subject.target.receipt_ms)
    end = start + subject.target.horizon_s * 1000
    first, level = (
        ("67000", "67335") if subject.prediction.symbol == "BTCUSDT" else ("2500", "2525")
    )
    candles = bars(
        subject.prediction.symbol,
        cycle=Cycle(boundary=subject.prediction.as_of_exch_ms, pack=pack),
        count=subject.target.horizon_s // 60,
        first_open=first,
        level=level,
    )
    assert candles[0].open_time_ms == start
    assert candles[-1].close_time_ms == end - 1
    page = KlinePage(
        venue=subject.facts.venue,
        symbol=subject.prediction.symbol,
        interval="1m",
        bars=tuple(
            KlineBar(**{name: getattr(c, name) for name in KlineBar.__dataclass_fields__})
            for c in candles
        ),
        forming_dropped=False,
        requested_limit=subject.target.horizon_s // 60,
        end_ms=end - 1,
        fetched_utc_ns=clock.now_utc_ns(),
    )
    continuous = (
        subject.facts.family.is_known
        and subject.facts.family is not ContractFamily.TRADIFI_PERPETUAL
        and subject.facts.session is PackSession.CONTINUOUS
    )
    assert continuous
    return BaselineLabelEvidenceV1(
        page=BaselinePageV1.of(page),
        completion_mono_ns=clock.monotonic_ns(),
        continuous=continuous,
        schedule=None,
        schedule_observed_mono_ns=None,
    )


def _publish_observed_labels(
    journal: BrainJournal,
    clock: ManualClock,
    packs: dict[str, EvidencePack],
    observations: Observations,
    models: tuple[str, ...],
    *,
    one_btc_only: bool = False,
) -> tuple[OutcomeLabelRecordV2, ...]:
    selected = tuple(
        subject
        for subject in label_subjects(
            journal.replay(),
            load_pack=packs.get,
            now_ms=clock.now_utc_ns() // NS_PER_MS,
            policy=DEFAULT_LABEL_POLICY,
        )
        if subject.prediction.model_id in models
        and (not one_btc_only or subject.prediction.symbol == "BTCUSDT")
    )
    if one_btc_only:
        assert len(selected) == 1
    published: list[OutcomeLabelRecordV2] = []
    for subject in selected:
        original = packs[
            next(
                entry.record.pack_sha256
                for entry in journal.replay()
                if isinstance(entry.record, CycleStartedRecordV2)
                and entry.record.cycle_id == subject.prediction.cycle_id
            )
        ]
        evidence = _observed_evidence(subject, clock, original)
        # Actual supplied owner observation AFTER completion; never ready_ms-as-proof.
        available = ExchangeTimingV1.from_owned(observations.observe())
        record = published_label(
            subject,
            evidence,
            available,
            policy=DEFAULT_LABEL_POLICY,
            at_utc_ns=clock.now_utc_ns(),
        )
        assert record is not None
        assert record.available.exchange_ms is not None
        assert record.available.exchange_ms <= clock.now_utc_ns() // NS_PER_MS
        assert (
            journal.replay()[
                next(
                    i
                    for i, entry in enumerate(journal.replay())
                    if entry.record_hash == record.prediction_record_hash
                )
            ].record
            == subject.prediction
        )
        journal.append(record)
        published.append(record)
    return tuple(published)


def _assert_original_parent(daily: DailySnapshots) -> None:
    parent_run = daily.tick()
    assert parent_run.state == "COMPLETE"
    assert parent_run.plan_record_hash is not None
    parent_prefix = daily.journal.replay()
    parent = DailySnapshotIndex(parent_prefix).published_batch(parent_run.plan_record_hash)
    assert parent.reason is None
    assert parent.plan.bootstrap is None
    assert all(
        len(entry.record.snapshot.members) == 1
        and entry.record.snapshot.members[0].model_id == HAIKU
        for entry in parent.outputs
        if isinstance(entry.record, WeightSnapshotRecordV2)
    )
    parent_calibration = next(
        entry.record
        for entry in parent.outputs
        if isinstance(entry.record, CalibrationSnapshotRecordV2)
    )
    assert {item.cell.model_id for item in parent_calibration.snapshot.cells} == {OPUS, HAIKU}


def _oracle(
    journal: BrainJournal,
    clock: ManualClock,
    packs: dict[str, EvidencePack],
) -> tuple[dict[str, int], WeightSnapshot]:
    original_prefix = journal.replay()
    actual_ages = {
        model: max(
            entry.record.as_of_exch_ms
            for entry in original_prefix
            if isinstance(entry.record, PredictionRecord) and entry.record.model_id == model
        )
        for model in (OPUS, HAIKU, SONNET)
    }
    assert actual_ages[OPUS] < actual_ages[HAIKU] < actual_ages[SONNET]
    assert sorted(actual_ages) != sorted(actual_ages, key=actual_ages.__getitem__)
    expected = score_books(
        original_prefix,
        load_pack=packs.get,
        as_of_ms=clock.now_utc_ns() // NS_PER_MS,
        at_utc_ns=clock.now_utc_ns(),
        policy=POLICY,
        forecasts=None,
    )
    scored = {
        row.score.cell.model_id: row.score
        for row in expected.scores
        if row.score.cell.role is Role.FORECASTER and row.score.cell.horizon_s == inputs.HOUR_S
    }
    assert set(scored) == {OPUS, HAIKU, SONNET}, (
        "GENERATION_HISTORY_SCORED_KEYS",
        sorted(scored),
        {key: value.n_forecast for key, value in scored.items()},
    )
    assert (scored[OPUS].n_forecast, scored[HAIKU].n_forecast, scored[SONNET].n_forecast) == (
        4,
        2,
        1,
    )
    assert scored[OPUS].skill_all.mean != scored[HAIKU].skill_all.mean
    expected_weight = next(
        row.snapshot for row in expected.weights if row.snapshot.horizon_s == inputs.HOUR_S
    )
    (immediate_predecessor_oracle,) = expected_weight.members
    assert immediate_predecessor_oracle.model_id == SONNET
    assert immediate_predecessor_oracle.cli_major == 2
    (unlabelled_horizon,) = next(
        row.snapshot for row in expected.weights if row.snapshot.horizon_s == inputs.FOUR_HOURS_S
    ).members
    assert unlabelled_horizon.n_eff == 0
    return actual_ages, expected_weight


def test_next_daily_successor_keeps_real_generation_order_not_model_name_order(
    tmp_path: Path,
) -> None:
    packs: dict[str, EvidencePack] = {}
    clock = ManualClock(inputs.boundary(0) * NS_PER_MS)
    observations = Observations(clock)
    roster = CurrentRosterData(HAIKU)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        for index, model in enumerate((OPUS, OPUS, HAIKU)):
            _append_generation(
                journal,
                clock,
                packs,
                index,
                inputs.Answer(
                    inputs.A,
                    model=model,
                    cli_version=CLI,
                    h1=(90, 5, 5) if model == OPUS else (60, 20, 20),
                    horizons=(),
                ),
            )
        historical_ready = inputs.ready_ms(2, inputs.HOUR_S)
        clock.advance_ns(historical_ready * NS_PER_MS - clock.now_utc_ns())
        historical_labels = _publish_observed_labels(
            journal,
            clock,
            packs,
            observations,
            (OPUS, HAIKU),
        )
        assert len(historical_labels) == 6
        parent_due = _next_due(historical_ready)
        clock.advance_ns(parent_due - clock.now_utc_ns())
        books = WeightBook(
            journal,
            clock,
            load_pack=packs.get,
            policy=lambda: POLICY,
            roster=roster.read,
        )
        daily = DailySnapshots(journal, clock, books=books, observe=observations.observe)
        _assert_original_parent(daily)
        successor_index = (parent_due // NS_PER_MS - AS_OF_MS) // inputs.CADENCE_MS + 1
        successor = _append_generation(
            journal,
            clock,
            packs,
            successor_index,
            inputs.Answer(inputs.A, model=SONNET, cli_version=CLI, horizons=()),
        )
        assert not any(isinstance(entry.record, OutcomeLabelRecord) for entry in journal.replay())
        assert not any(
            isinstance(entry.record, OutcomeLabelRecordV2)
            and entry.record.subject_id in {row.prediction_id for row in successor}
            for entry in journal.replay()
        )
        # Retain the originally declared next DAILY cut. Publish ONE genuine
        # successor outcome only after its real horizon and observation mature.
        next_due = _next_due(inputs.boundary(successor_index) + 4000)
        successor_ready = inputs.ready_ms(successor_index, inputs.HOUR_S)
        assert successor_ready * NS_PER_MS <= next_due
        clock.advance_ns(successor_ready * NS_PER_MS - clock.now_utc_ns())
        successor_label = _publish_observed_labels(
            journal,
            clock,
            packs,
            observations,
            (SONNET,),
            one_btc_only=True,
        )
        assert len(successor_label) == 1
        assert successor_label[0].available.exchange_ms is not None
        assert successor_label[0].available.exchange_ms * NS_PER_MS <= next_due
        clock.advance_ns(next_due - clock.now_utc_ns())
        roster.model = SONNET
        original_prefix = journal.replay()
        actual_ages, expected_weight = _oracle(journal, clock, packs)
        (immediate_predecessor_oracle,) = expected_weight.members
        result = daily.tick()
        assert result.state == "COMPLETE"
        assert result.plan_record_hash is not None
        entries = journal.replay()
        assert entries[: len(original_prefix)] == original_prefix
        current = DailySnapshotIndex(entries).published_batch(result.plan_record_hash)
        assert current.plan.bootstrap is None
        assert current.plan.as_of_ms == next_due // NS_PER_MS
        assert current.plan.source_tip_hash == original_prefix[-1].record_hash
        assert current.plan.forecast_cells == roster.read()
        actual_weight = next(
            entry.record.snapshot
            for entry in current.outputs
            if isinstance(entry.record, WeightSnapshotRecordV2)
            and entry.record.snapshot.horizon_s == inputs.HOUR_S
        )
        (actual_successor,) = actual_weight.members
        assert actual_successor.model_id == SONNET
        assert actual_successor.cli_major == 2
        assert actual_successor.n_eff == immediate_predecessor_oracle.n_eff, (
            "sonnet must inherit the immediately preceding chronological haiku, not lexical opus",
            actual_successor.n_eff,
            immediate_predecessor_oracle.n_eff,
            actual_ages,
        )
        assert actual_successor.skill == immediate_predecessor_oracle.skill


def test_retained_unobserved_cells_are_neutral_before_the_real_predecessor(
    tmp_path: Path,
) -> None:
    """A never-forecast membership cannot become an invented generation or vote."""
    packs: dict[str, EvidencePack] = {}
    clock = ManualClock(inputs.boundary(0) * NS_PER_MS)
    observations = Observations(clock)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        for index, model in enumerate((OPUS, HAIKU, SONNET)):
            _append_generation(
                journal,
                clock,
                packs,
                index,
                inputs.Answer(
                    inputs.A,
                    model=model,
                    cli_version=CLI,
                    h1=(90, 5, 5) if model == OPUS else (60, 20, 20),
                    horizons=(),
                ),
            )
        ready = inputs.ready_ms(2, inputs.HOUR_S)
        clock.advance_ns(ready * NS_PER_MS - clock.now_utc_ns())
        labels = _publish_observed_labels(journal, clock, packs, observations, (OPUS, HAIKU))
        assert len(labels) == 4
        prefix = journal.replay()
        as_of_ms = clock.now_utc_ns() // NS_PER_MS
        expected = score_books(
            prefix,
            load_pack=packs.get,
            as_of_ms=as_of_ms,
            at_utc_ns=clock.now_utc_ns(),
            policy=POLICY,
        )
        unknown_models = {"aa-never-forecast", "zz-never-forecast"}
        retained_unobserved = forecast_roster_cells(inputs.A, "zz-never-forecast", CLI)
        never_forecast = (
            *forecast_roster_cells(inputs.A, "aa-never-forecast", CLI),
            *retained_unobserved,
        )
        assert not any(
            isinstance(entry.record, PredictionRecord) and entry.record.model_id in unknown_models
            for entry in prefix
        )
        actual = score_books(
            prefix,
            load_pack=packs.get,
            as_of_ms=as_of_ms,
            at_utc_ns=clock.now_utc_ns(),
            policy=POLICY,
            forecasts=ForecastCells(
                current=forecast_roster_cells(inputs.A, SONNET, CLI),
                known=never_forecast,
                retained=retained_unobserved,
            ),
        )
        # The current Sonnet has a real received FORECAST but no outcome. Its
        # immediate predecessor's real evidence remains the only inherited prior.
        for observed, original in zip(actual.weights, expected.weights, strict=True):
            assert observed.snapshot == original.snapshot
            assert len(observed.snapshot.members) == 1
            assert observed.snapshot.members[0].model_id == SONNET
        assert actual.calibration is not None
        assert expected.calibration is not None
        actual_maps = {cell.cell: cell for cell in actual.calibration.snapshot.cells}
        # Compare complete original maps, including source/row/prior metadata:
        # an unknown retained membership must not rewrite a known cell's lineage.
        assert tuple(actual_maps[cell.cell] for cell in expected.calibration.snapshot.cells) == (
            expected.calibration.snapshot.cells
        )
        neutral = tuple(
            cell
            for cell in actual.calibration.snapshot.cells
            if cell.cell.model_id in unknown_models
        )
        assert {cell.cell for cell in neutral} == set(never_forecast)
        assert all(
            cell.source is CalibrationSource.IDENTITY
            and cell.a == 1
            and cell.n_eff == 0
            and cell.rows == 0
            and cell.eval_rows == 0
            and cell.gain_nats is None
            for cell in neutral
        )
        assert not any(row.score.cell.model_id in unknown_models for row in actual.scores)
        joined = scored_join(prefix, load_pack=packs.get, as_of_ms=as_of_ms)
        assert all(isinstance(age, int) for _, age in joined.seen)
        assert not any(cell.model_id in unknown_models for cell, _ in joined.seen)
        assert journal.replay() == prefix


def test_current_unobserved_cell_keeps_the_real_predecessors_calibration_prior(
    tmp_path: Path,
) -> None:
    """Actual current selection can borrow evidence before its first FORECAST."""
    packs: dict[str, EvidencePack] = {}
    clock = ManualClock(inputs.boundary(0) * NS_PER_MS)
    observations = Observations(clock)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        for index, model in enumerate((OPUS, HAIKU)):
            _append_generation(
                journal,
                clock,
                packs,
                index,
                inputs.Answer(
                    inputs.A,
                    model=model,
                    cli_version=CLI,
                    h1=(90, 5, 5) if model == OPUS else (60, 20, 20),
                    horizons=(),
                ),
            )
        ready = inputs.ready_ms(1, inputs.HOUR_S)
        clock.advance_ns(ready * NS_PER_MS - clock.now_utc_ns())
        labels = _publish_observed_labels(journal, clock, packs, observations, (OPUS, HAIKU))
        assert len(labels) == 4
        prefix = journal.replay()
        assert not any(
            isinstance(entry.record, PredictionRecord) and entry.record.model_id == SONNET
            for entry in prefix
        )
        as_of_ms = clock.now_utc_ns() // NS_PER_MS
        original = score_books(
            prefix,
            load_pack=packs.get,
            as_of_ms=as_of_ms,
            at_utc_ns=clock.now_utc_ns(),
            policy=POLICY,
        )
        assert original.calibration is not None
        parents = {
            cell.cell.horizon_s: cell
            for cell in original.calibration.snapshot.cells
            if cell.cell.model_id == HAIKU
        }
        current = forecast_roster_cells(inputs.A, SONNET, CLI)
        assert set(parents) == {cell.horizon_s for cell in current}
        actual = score_books(
            prefix,
            load_pack=packs.get,
            as_of_ms=as_of_ms,
            at_utc_ns=clock.now_utc_ns(),
            policy=POLICY,
            forecasts=ForecastCells(current=current),
        )
        assert actual.calibration is not None
        maps = {cell.cell: cell for cell in actual.calibration.snapshot.cells}
        assert set(maps) == {
            *(cell.cell for cell in original.calibration.snapshot.cells),
            *current,
        }
        for cell in current:
            expected = calibrate_cell(
                cell,
                (),
                n_eff=Decimal(0),
                as_of_ms=as_of_ms,
                prior=successor_calibration_prior(parents[cell.horizon_s]),
                min_n_eff=POLICY.weights.min_n_eff,
            )
            assert maps[cell] == expected
            assert maps[cell].source is CalibrationSource.PRIOR
            if cell.horizon_s == inputs.HOUR_S:
                assert maps[cell].n_eff > 0
        assert journal.replay() == prefix
