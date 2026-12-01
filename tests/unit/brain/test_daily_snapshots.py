"""Real daily journal/restart and point-in-time DATA controls, no router claim."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import test_scores as inputs
from tests.unit.brain.test_original_timing_runtime import Observations
from trader.agent.brain.daily_snapshots import DailySnapshots
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.readviews import BrainReadProjection
from trader.agent.brain.scores import ScorePolicy, WeightBook
from trader_domain.brain_records import (
    CalibrationSnapshotRecordV2,
    DailySnapshotPlannedRecord,
    WeightSnapshotRecordV2,
)
from trader_domain.brain_weights import WeightPolicy
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.brain_records import JournalEntry, JournalRecord
    from trader_domain.clock_service import OwnedExchangeObservation

DAY_NS = 86_400 * NS_PER_S
DUE_NS = (
    inputs.ready_ms(0, inputs.FOUR_HOURS_S) * NS_PER_MS // DAY_NS + 1
) * DAY_NS + 1800 * NS_PER_S
POLICY = ScorePolicy(cadence_s=900, weights=WeightPolicy(), parent=Decimal("0.1"))


def source() -> inputs.World:
    return inputs.world([inputs.Answer(inputs.A, horizons=inputs.BOTH)])


def seed(journal: BrainJournal, given: inputs.World) -> None:
    for record in given.records:
        journal.append(record)


def test_due_uses_actual_host_point_but_asof_requires_its_exchange_observation(
    tmp_path: Path,
) -> None:
    given = source()
    clock = ManualClock(DUE_NS - 1)
    observations = Observations(clock, offset_ns=37 * NS_PER_S)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        seed(journal, given)
        books = WeightBook(journal, clock, load_pack=given.packs.get, policy=lambda: POLICY)
        daily = DailySnapshots(journal, clock, books=books, observe=observations.observe)
        before = journal.replay()
        assert daily.tick().state == "NOT_DUE"
        assert journal.replay() == before
        clock.advance_ns(1)
        observations.unavailable = True
        held = daily.tick()
        assert held.state == "HOLD"
        assert held.reason == "DAILY_EXCHANGE_TIME_UNAVAILABLE"
        assert journal.replay() == before
        observations.unavailable = False
        result = daily.tick()
        assert result.state == "COMPLETE"
        plan = next(
            e.record for e in journal.replay() if isinstance(e.record, DailySnapshotPlannedRecord)
        )
        assert plan.utc_day == DUE_NS // DAY_NS
        assert plan.as_of_ms == (DUE_NS + observations.offset_ns) // NS_PER_MS
        assert plan.observed == result.observed
        assert plan.policy.cadence_s == POLICY.cadence_s
        assert plan.policy.parent == POLICY.parent
        assert plan.policy.weights.to_policy() == POLICY.weights
        prefix = tuple(e.line() for e in journal.replay())
        assert daily.tick().state == "COMPLETE"
        assert tuple(e.line() for e in journal.replay()) == prefix


def test_partial_restart_keeps_original_prefix_policy_and_actual_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    given = source()
    clock = ManualClock(DUE_NS)
    observations = Observations(clock)
    policy = [POLICY]
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        seed(journal, given)
        projection = BrainReadProjection(journal.replay())
        original_count = len(journal.replay())
        books = WeightBook(journal, clock, load_pack=given.packs.get, policy=lambda: policy[0])
        daily = DailySnapshots(journal, clock, books=books, observe=observations.observe)
        append = journal.append
        published = 0

        def interrupted(record: JournalRecord) -> JournalEntry:
            nonlocal published
            if isinstance(record, (WeightSnapshotRecordV2, CalibrationSnapshotRecordV2)):
                published += 1
                if published == 2:
                    raise OSError("declared second daily append failure")
            return append(record)

        with monkeypatch.context() as patch:
            patch.setattr(journal, "append", interrupted)
            with pytest.raises(OSError, match="declared second daily append failure"):
                daily.tick()
        partial = journal.replay()
        (planned,) = [e for e in partial if isinstance(e.record, DailySnapshotPlannedRecord)]
        (first,) = [e for e in partial if isinstance(e.record, WeightSnapshotRecordV2)]
        assert isinstance(planned.record, DailySnapshotPlannedRecord)
        original_asof = planned.record.as_of_ms
        projection.extend(partial[original_count:])
        assert projection.scoreboard_view(as_of_ms=original_asof).weights == ()
        assert projection.calibration_view(as_of_ms=original_asof).snapshot is None
        policy[0] = replace(POLICY, weights=replace(POLICY.weights, w_clim_initial=Decimal("0.4")))
    clock.advance_ns(600 * NS_PER_S)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        restored = DailySnapshots(
            journal,
            clock,
            books=WeightBook(journal, clock, load_pack=given.packs.get, policy=lambda: policy[0]),
            observe=observations.observe,
        )
        result = restored.tick()
        assert result.state == "COMPLETE"
        assert result.plan_record_hash == planned.record_hash
        entries = journal.replay()
        assert tuple(e.line() for e in entries[: len(partial)]) == tuple(e.line() for e in partial)
        outputs = [
            e
            for e in entries
            if isinstance(e.record, (WeightSnapshotRecordV2, CalibrationSnapshotRecordV2))
        ]
        assert len(outputs) == 3
        assert sum(e.record_hash == first.record_hash for e in outputs) == 1
        assert all(e.record.snapshot.as_of_ms == original_asof for e in outputs)
        assert all(
            e.record.at_utc_ns == clock.now_utc_ns()
            for e in outputs
            if e.record_hash != first.record_hash
        )
        assert all(
            e.record.snapshot.w_clim == POLICY.weights.w_clim_initial
            for e in outputs
            if isinstance(e.record, WeightSnapshotRecordV2)
        )
        projection.extend(entries[len(partial) :])
        restart_view = BrainReadProjection(entries)
        assert projection.scoreboard_view(as_of_ms=original_asof) == restart_view.scoreboard_view(
            as_of_ms=original_asof
        )
        assert projection.scoreboard_view(as_of_ms=original_asof).weights == ()
        cut = clock.now_utc_ns() // NS_PER_MS
        assert len(projection.scoreboard_view(as_of_ms=cut).weights) == 2
        assert projection.calibration_view(as_of_ms=cut).snapshot is not None


def test_unknown_publication_is_not_repaired_by_retimestamping_it(tmp_path: Path) -> None:
    given = source()
    clock = ManualClock(DUE_NS)
    observations = Observations(clock)
    captures = 0

    def observe() -> OwnedExchangeObservation:
        nonlocal captures
        captures += 1
        observations.unavailable = captures > 1
        return observations.observe()

    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        seed(journal, given)
        books = WeightBook(journal, clock, load_pack=given.packs.get, policy=lambda: POLICY)
        daily = DailySnapshots(journal, clock, books=books, observe=observe)
        result = daily.tick()
        assert result.state == "HOLD"
        assert result.reason == "DAILY_PUBLICATION_UNKNOWN"
        before = tuple(e.line() for e in journal.replay())
        observations.unavailable = False
        restored = DailySnapshots(journal, clock, books=books, observe=observations.observe)
        assert restored.tick().reason == "DAILY_PUBLICATION_UNKNOWN"
        assert tuple(e.line() for e in journal.replay()) == before
        projection = BrainReadProjection(journal.replay())
        assert projection.scoreboard_view(as_of_ms=DUE_NS // NS_PER_MS + 1000).weights == ()
        assert projection.calibration_view(as_of_ms=DUE_NS // NS_PER_MS + 1000).snapshot is None
