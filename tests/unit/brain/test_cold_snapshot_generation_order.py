"""One real-journal ordering control; roster input is declared unit DATA.

No runtime-ready/native/financial grant is supplied. Original cycle/answer
constructors provide chronological forecasts and labels; only Daily/WeightBook
publish snapshots. The baseline kernel does not consume the new retention input.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from tests.unit.brain import test_scores as inputs
from tests.unit.brain.pack_builders import AS_OF_MS
from tests.unit.brain.test_daily_snapshots import seed
from tests.unit.brain.test_original_timing_runtime import Observations
from trader.agent.brain.daily_snapshots import DailySnapshotIndex, DailySnapshots
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.scores import (
    ScorePolicy,
    WeightBook,
    forecast_roster_cells,
    score_books,
)
from trader_domain.brain_catalog import Role
from trader_domain.brain_records import (
    DAILY_DUE_UTC_NS,
    DAILY_UTC_DAY_NS,
    CalibrationSnapshotRecordV2,
    OutcomeLabelRecord,
    PredictionRecord,
    WeightSnapshotRecordV2,
)
from trader_domain.brain_weights import WeightPolicy
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.brain_scoring import ScoreCell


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


def test_next_daily_successor_keeps_real_generation_order_not_model_name_order(
    tmp_path: Path,
) -> None:
    history = inputs.world(
        [inputs.Answer(inputs.A, model=OPUS, cli_version=CLI, h1=(90, 5, 5), horizons=inputs.BOTH)],
        [inputs.Answer(inputs.A, model=OPUS, cli_version=CLI, h1=(90, 5, 5), horizons=inputs.BOTH)],
        [
            inputs.Answer(
                inputs.A, model=HAIKU, cli_version=CLI, h1=(60, 20, 20), horizons=inputs.BOTH
            )
        ],
    )
    parent_due = _next_due(inputs.ready_ms(2, inputs.FOUR_HOURS_S))
    clock = ManualClock(history.records[0].at_utc_ns)
    observations = Observations(clock)
    roster = CurrentRosterData(HAIKU)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        seed(journal, clock, history, parent_due)
        books = WeightBook(
            journal, clock, load_pack=history.packs.get, policy=lambda: POLICY, roster=roster.read
        )
        daily = DailySnapshots(journal, clock, books=books, observe=observations.observe)
        _assert_original_parent(daily)

        # Use a real later original cycle, never rewrite a prior prediction's model/time.
        successor_index = (parent_due // NS_PER_MS - AS_OF_MS) // inputs.CADENCE_MS + 1
        pack, successor_records = inputs.cycle_records(
            successor_index,
            [inputs.Answer(inputs.A, model=SONNET, cli_version=CLI, horizons=())],
        )
        assert not any(isinstance(row, OutcomeLabelRecord) for row in successor_records)
        assert {row.model_id for row in successor_records if isinstance(row, PredictionRecord)} == {
            SONNET
        }
        history.packs[pack.content_sha256()] = pack
        successor = inputs.World(tuple(successor_records), history.packs)
        next_due = _next_due(inputs.boundary(successor_index) + 4000)
        seed(journal, clock, successor, next_due)
        roster.model = SONNET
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

        # Existing independent path: no captured/retained-cell input is supplied.
        expected = score_books(
            original_prefix,
            load_pack=history.packs.get,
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
        assert (scored[OPUS].n_forecast, scored[HAIKU].n_forecast, scored[SONNET].n_forecast) == (
            2,
            1,
            0,
        )
        assert scored[OPUS].skill_all.mean != scored[HAIKU].skill_all.mean
        expected_weight = next(
            row.snapshot for row in expected.weights if row.snapshot.horizon_s == inputs.HOUR_S
        )
        (immediate_predecessor_oracle,) = expected_weight.members
        assert immediate_predecessor_oracle.model_id == SONNET
        assert immediate_predecessor_oracle.cli_major == 2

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
