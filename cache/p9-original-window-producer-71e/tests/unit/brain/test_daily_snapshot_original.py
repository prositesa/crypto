"""Original WeightBook limitations measured without changing its legacy contract.

These account-free controls use actual later journal append times, an actual
append outage and restart. They supply no fabricated publication receipt.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import test_scores as inputs
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.readviews import BrainReadProjection
from trader.agent.brain.scores import ScorePolicy, WeightBook
from trader_domain.brain_records import CalibrationSnapshotRecord, WeightSnapshotRecord
from trader_domain.brain_weights import WeightPolicy
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.brain_records import JournalEntry, JournalRecord

DAY_NS = 86_400 * NS_PER_S
AS_OF_NS = (
    inputs.ready_ms(0, inputs.FOUR_HOURS_S) * NS_PER_MS // DAY_NS + 1
) * DAY_NS + 1800 * NS_PER_S
POLICY = ScorePolicy(cadence_s=900, weights=WeightPolicy(), parent=Decimal("0.1"))


def seed(journal: BrainJournal, clock: ManualClock, given: inputs.World) -> None:
    for record in given.records:
        assert record.at_utc_ns >= clock.now_utc_ns()
        clock.advance_ns(record.at_utc_ns - clock.now_utc_ns())
        journal.append(record)


def test_original_partial_batch_changed_policy_restart_is_held_without_original_plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    given = inputs.world([inputs.Answer(inputs.A, horizons=inputs.BOTH)])
    clock = ManualClock(given.records[0].at_utc_ns)
    current = [POLICY]
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        seed(journal, clock, given)
        clock.advance_ns(AS_OF_NS - clock.now_utc_ns())
        books = WeightBook(journal, clock, load_pack=given.packs.get, policy=lambda: current[0])
        original_append = journal.append
        output_count = 0

        def append_outage(record: JournalRecord) -> JournalEntry:
            nonlocal output_count
            if isinstance(record, (WeightSnapshotRecord, CalibrationSnapshotRecord)):
                output_count += 1
                if output_count == 2:
                    raise OSError("original second snapshot append outage")
            return original_append(record)

        with monkeypatch.context() as patch:
            patch.setattr(journal, "append", append_outage)
            with pytest.raises(OSError, match="original second snapshot append outage"):
                books.publish(AS_OF_NS // NS_PER_MS)
        partial = tuple(entry.line() for entry in journal.replay())
        weights = [
            entry.record
            for entry in journal.replay()
            if isinstance(entry.record, WeightSnapshotRecord)
        ]
        assert len(weights) == 1
        assert weights[0].at_utc_ns == clock.now_utc_ns()
        assert weights[0].snapshot.as_of_ms == AS_OF_NS // NS_PER_MS
        assert not any(
            isinstance(entry.record, CalibrationSnapshotRecord) for entry in journal.replay()
        )
    clock.advance_ns(600 * NS_PER_S)
    current[0] = replace(POLICY, weights=replace(POLICY.weights, w_clim_initial=Decimal("0.4")))
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        books = WeightBook(journal, clock, load_pack=given.packs.get, policy=lambda: current[0])
        held = books.publish(AS_OF_NS // NS_PER_MS)
        assert held.reason == "SCORE_REPLAY_BINDING_REFUSED"
        assert held.record_hashes == ()
        assert tuple(entry.line() for entry in journal.replay()) == partial


def test_original_actual_late_v1_append_is_visible_by_payload_asof_only(tmp_path: Path) -> None:
    given = inputs.world([inputs.Answer(inputs.A, horizons=inputs.BOTH)])
    clock = ManualClock(given.records[0].at_utc_ns)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        seed(journal, clock, given)
        clock.advance_ns(AS_OF_NS + 600 * NS_PER_S - clock.now_utc_ns())
        projection = BrainReadProjection(journal.replay())
        cursor = len(journal.replay())
        cut = AS_OF_NS // NS_PER_MS
        assert projection.scoreboard_view(as_of_ms=cut).weights == ()
        books = WeightBook(journal, clock, load_pack=given.packs.get, policy=lambda: POLICY)
        assert books.publish(cut).reason is None
        tail = journal.replay()[cursor:]
        outputs = [
            entry
            for entry in tail
            if isinstance(entry.record, (WeightSnapshotRecord, CalibrationSnapshotRecord))
        ]
        assert len(outputs) == 3
        assert all(entry.record.at_utc_ns == clock.now_utc_ns() for entry in tail)
        assert all(entry.record.at_utc_ns > AS_OF_NS for entry in tail)
        projection.extend(tail)
        # This is the retained V1 behavior, not a genuine historical publication proof.
        assert len(projection.scoreboard_view(as_of_ms=cut).weights) == 2
        assert projection.calibration_view(as_of_ms=cut).snapshot is not None
