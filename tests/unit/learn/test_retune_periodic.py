"""Original Store/PAPER-reader cuts and honest partial periodic evidence.

Training contexts are explicitly controlled synthetic DATA, joined to actual
PAPER repository quality. They are not a native trade-capture producer or a
100-physical-trade witness. That producer remains a separate integration seam.
No test sets COMPLETE quality or substitutes a PAPER result/gate implementation.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.learn.runtime.test_learning_runtime import horizon, original_cut
from tests.unit.learn.runtime.test_paper_observations import quality_bytes
from tests.unit.learn.runtime.test_training_runtime import external_example
from tests.unit.learn.test_records import training_example
from tests.unit.learn.test_retune_history import complete, study_batch
from tests.unit.paper import DEADLINE, order, rig
from trader.learn.record.observations import PaperObservationReader
from trader.learn.retune import restore_retune_run
from trader.learn.retune_history import history_for_verified_cut
from trader.learn.retune_periodic import (
    NativeNewPlanCandidate,
    PeriodicRetuneIncomplete,
    PeriodicRetuneResume,
    produce_periodic_retune,
)
from trader.store.repos.lab import LabRepository
from trader.store.repos.learn_events import LearnEventsRepository
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.exchange_models import Side
from trader_domain.lab_retune_design import RetuneStudyDesign
from trader_domain.lab_retune_grid import RetuneAxis, RetuneGridPolicy
from trader_domain.lab_retune_schedule import RetuneReason, RetuneSchedulePolicy, latest_slot_ns
from trader_domain.venue_ports import DispatchToken

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from tests.unit.paper import Rig
    from trader.learn.retune_history import RetuneHistory
    from trader.store.repos.learn_training import StoredTraining
    from trader_domain.paper_results import PaperResultBatch

__all__ = ["owner"]

_LINEAGE = "crp3_channel_breakout"
_WEEK_NS = 604_800 * NS_PER_S


class UnreadAxes:
    def __iter__(self) -> Iterator[RetuneAxis]:
        raise AssertionError("incomplete or registered evidence must not expand a new grid")


def fixture_clock(current: WriterThread) -> ManualClock:
    clock = current.clock
    assert isinstance(clock, ManualClock)
    return clock


async def captured_history(current: WriterThread) -> RetuneHistory:
    cut = await LearnEventsRepository(current).capture(deadline_ns=horizon(current))
    return history_for_verified_cut(
        LabRepository(current),
        _LINEAGE,
        cut=cut,
        max_history_batches=16,
        deadline_ns=horizon(current),
    )


def controlled_row(
    repository: LearnTrainingRepository,
    paper_cut: PaperResultBatch,
    ordinal: int,
    *,
    excluded: str | None = None,
    lineage: str | None = _LINEAGE,
) -> StoredTraining:
    """A disclosed component context, never a forged native close/capture claim."""
    raw = loads_strict(training_example().canonical_bytes())
    assert isinstance(raw, dict)
    assert isinstance(raw["identity"], dict)
    assert isinstance(raw["outcome"], dict)
    identity = raw["identity"] | {
        "trade_id": f"controlled-original-periodic-trade-{ordinal}",
        "lineage_id": lineage,
    }
    outcome = raw["outcome"]
    if excluded is not None:
        outcome = outcome | {"excluded_from_learning": True}
        if excluded == "manual":
            identity = identity | {"origin": "MANUAL"}
        else:
            outcome = outcome | {"quality_flags": ["CONTROLLED_ORIGINAL_QUALITY_FLAG"]}
    example = external_example(
        example_id="tex_" + str(ordinal).zfill(26), identity=identity, outcome=outcome
    )
    return repository.record_training(
        example,
        source_event_id=f"controlled-original-periodic-context-{ordinal}",
        source_json=canonical_bytes(
            {
                "training_example": loads_strict(example.canonical_bytes()),
                "paper_result_event_id": paper_cut.saved.event_id,
                "paper_result_sequence": paper_cut.saved.sequence,
            }
        ),
        quality_json=quality_bytes(paper_cut),
        exclusions=(),
        deadline_ns=horizon(repository.owner),
    )


def periodic(
    history: RetuneHistory,
    reader: PaperObservationReader,
    *,
    at_ns: int,
    max_rows: int = 32,
) -> object:
    return produce_periodic_retune(
        history,
        reader,
        lineage_id=_LINEAGE,
        at_ns=at_ns,
        axes=UnreadAxes(),
        design=RetuneStudyDesign(),
        grid_policy=RetuneGridPolicy(),
        schedule_policy=RetuneSchedulePolicy(),
        max_scanned_rows=max_rows,
        page_size=1,
        deadline_ns=horizon(reader.repository.owner),
    )


def next_slot(current: WriterThread) -> int:
    clock = fixture_clock(current)
    slot = latest_slot_ns(clock.now_utc_ns(), RetuneSchedulePolicy()) + _WEEK_NS
    clock.step_utc_ns(slot - clock.now_utc_ns())
    return slot


async def native_close(paper: Rig, ordinal: int) -> PaperResultBatch:
    """Two real venue orders close one position; supplied training context stays synthetic."""
    profile = paper.settings.profiles[0]
    opening = order(profile, serial=2 * ordinal - 1, quantity="0.1")
    await paper.venue.submit_order(
        DispatchToken(opening.dispatch_key), opening, deadline_ns=DEADLINE
    )
    paper.inputs.publish()
    await paper.venue.refresh()
    opened = paper.repo.result_batches(paper.settings.scope, after=0, limit=256)[-1]
    assert opened.saved.transition.state.engines[0].quantity != 0
    closing = order(profile, serial=2 * ordinal, quantity="0.1", reduce_only=True, side=Side.SELL)
    await paper.venue.submit_order(
        DispatchToken(closing.dispatch_key), closing, deadline_ns=DEADLINE
    )
    paper.inputs.publish()
    await paper.venue.refresh()
    closed = paper.repo.result_batches(paper.settings.scope, after=0, limit=256)[-1]
    assert closed.saved.transition.state.engines[0].quantity == 0
    assert closed.saved.event_id != opened.saved.event_id
    return closed


def test_two_native_close_cuts_reach_threshold_despite_an_old_pending_run(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "periodic-positive-two") as paper:
            await original_cut(paper, owner)
            at_ns = next_slot(owner)
            repository = LearnTrainingRepository(owner)
            first_cut = await native_close(paper, 1)
            first = controlled_row(repository, first_cut, 1)
            second_cut = await native_close(paper, 2)
            second = controlled_row(repository, second_cut, 2)
            assert first_cut.saved.event_id != second_cut.saved.event_id
            old = LabRepository(owner).register(
                study_batch(at_ns - _WEEK_NS, weekly=True, lineage_id=_LINEAGE)
            )
            history = await captured_history(owner)
            result = produce_periodic_retune(
                history,
                PaperObservationReader(repository, paper.repo),
                lineage_id=_LINEAGE,
                at_ns=at_ns,
                axes=(
                    RetuneAxis(
                        "clv_min", Decimal("0.6"), Decimal("0.1"), Decimal("0.4"), Decimal("0.8")
                    ),
                ),
                design=RetuneStudyDesign(),
                grid_policy=RetuneGridPolicy(),
                schedule_policy=RetuneSchedulePolicy(min_new_trades=2),
                max_scanned_rows=2,
                page_size=1,
                deadline_ns=horizon(owner),
            )
            assert isinstance(result, NativeNewPlanCandidate)
            assert result.plan.reason is RetuneReason.TRADES
            assert result.plan.window_end_ns == at_ns
            assert result.plan.slot_start_ns == at_ns
            assert result.plan.source_event_ref is None
            assert len(result.witness.trades) == 2
            assert tuple(row.observation.trade_id for row in result.witness.trades) == (
                first.example.identity.trade_id,
                second.example.identity.trade_id,
            )
            assert tuple(row.observation.paper_cut.event_id for row in result.witness.trades) == (
                first_cut.saved.event_id,
                second_cut.saved.event_id,
            )
            assert result.witness.scanned_rows == 2
            assert tuple(item.run.batch for item in result.history.registrations) == (old,)

    asyncio.run(scenario())


def test_exhausted_empty_training_cut_is_incomplete_not_a_quiet_or_not_enough_claim(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "periodic-empty") as paper:
            await original_cut(paper, owner)
            reader = PaperObservationReader(LearnTrainingRepository(owner), paper.repo)
            at_ns = next_slot(owner)
            result = periodic(await captured_history(owner), reader, at_ns=at_ns)
            assert isinstance(result, PeriodicRetuneIncomplete)
            assert result.witness.trades == ()
            assert result.witness.scanned_rows == 0
            assert result.witness.training_cut_exhausted
            assert not result.allocation_exhausted

    asyncio.run(scenario())


def test_raw_budget_manual_flags_missing_lineage_and_idempotent_trade_replay_stay_partial(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "periodic-filtered") as paper:
            cut = await original_cut(paper, owner)
            repository = LearnTrainingRepository(owner)
            controlled_row(repository, cut, 1, excluded="manual")
            controlled_row(repository, cut, 2, excluded="flag")
            original = controlled_row(repository, cut, 3)
            assert controlled_row(repository, cut, 3) == original
            controlled_row(repository, cut, 4, lineage=None)
            reader = PaperObservationReader(repository, paper.repo)
            at_ns = next_slot(owner)
            history = await captured_history(owner)
            bounded = periodic(history, reader, at_ns=at_ns, max_rows=2)
            assert isinstance(bounded, PeriodicRetuneIncomplete)
            assert bounded.witness.trades == ()
            assert bounded.witness.scanned_rows == 2
            assert bounded.allocation_exhausted
            assert not bounded.witness.training_cut_exhausted
            exhausted = periodic(history, reader, at_ns=at_ns)
            assert isinstance(exhausted, PeriodicRetuneIncomplete)
            assert exhausted.witness.scanned_rows == 4
            assert exhausted.witness.training_cut_exhausted
            assert tuple(row.observation.trade_id for row in exhausted.witness.trades) == (
                original.example.identity.trade_id,
            )

    asyncio.run(scenario())


def test_late_closed_utc_is_not_counted_for_the_original_earlier_calendar_slot(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "periodic-late") as paper:
            cut = await original_cut(paper, owner)
            repository = LearnTrainingRepository(owner)
            original = controlled_row(repository, cut, 1)
            clock = fixture_clock(owner)
            clock.step_utc_ns(-NS_PER_S)
            history = await captured_history(owner)
            result = periodic(
                history, PaperObservationReader(repository, paper.repo), at_ns=clock.now_utc_ns()
            )
            assert isinstance(result, PeriodicRetuneIncomplete)
            assert result.slot_start_ns < original.closed_utc_ns
            assert result.witness.trades == ()
            assert result.witness.scanned_rows == 1
            assert repository.get_training(original.example.example_id) == original

    asyncio.run(scenario())


def test_original_verified_cut_and_partial_witness_survive_later_row_and_core_reopen(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "periodic-reopen") as paper:
            paper_cut = await original_cut(paper, owner)
            repository = LearnTrainingRepository(owner)
            first = controlled_row(repository, paper_cut, 1)
            at_ns = next_slot(owner)
            history = await captured_history(owner)
            reader = PaperObservationReader(repository, paper.repo)
            before = periodic(history, reader, at_ns=at_ns)
            assert isinstance(before, PeriodicRetuneIncomplete)
            late = controlled_row(repository, paper_cut, 2)
            assert late.audit_sequence is not None
            assert late.audit_sequence > history.cut.audit.sequence
            assert periodic(history, reader, at_ns=at_ns) == before
            settings, clock = owner.settings, fixture_clock(owner)
            owner.close()
            reopened = WriterThread(settings, clock)
            try:
                after = periodic(
                    history,
                    PaperObservationReader(LearnTrainingRepository(reopened), paper.repo),
                    at_ns=at_ns,
                )
                assert after == before
                assert tuple(row.observation.example_id for row in before.witness.trades) == (
                    first.example.example_id,
                )
            finally:
                reopened.close()

    asyncio.run(scenario())


def test_actual_current_paper_gap_removes_the_old_eligible_component_observation(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "periodic-gap") as paper:
            await original_cut(paper, owner)
            profile = paper.settings.profiles[0]
            opening = order(profile, serial=1, quantity="0.1")
            await paper.venue.submit_order(
                DispatchToken(opening.dispatch_key), opening, deadline_ns=DEADLINE
            )
            paper.inputs.publish()
            await paper.venue.refresh()
            paper_cut = paper.repo.result_batches(paper.settings.scope, after=0, limit=256)[-1]
            exposed = paper_cut.saved.transition.state.engines[0]
            assert exposed.quantity != 0
            assert paper_cut.coverage_complete
            assert paper_cut.quality.value == "COMPLETE"
            assert paper_cut.unreplayed_gaps == ()
            clock = fixture_clock(owner)
            clock.step_utc_ns(paper.clock.now_utc_ns() - clock.now_utc_ns())
            repository = LearnTrainingRepository(owner)
            saved = controlled_row(repository, paper_cut, 1)
            at_ns = next_slot(owner)
            history = await captured_history(owner)
            before = periodic(history, PaperObservationReader(repository, paper.repo), at_ns=at_ns)
            assert isinstance(before, PeriodicRetuneIncomplete)
            assert len(before.witness.trades) == 1
            paper.restart()
            paper.repo.result_baseline()
            paper.clock.advance_ns(NS_PER_S)
            restart_ns = paper.clock.now_utc_ns()
            await asyncio.to_thread(
                paper.repo.record_restart_results,
                restart_ns,
                deadline_ns=horizon(paper.owner),
            )
            (current,) = paper.repo.result_batches(
                paper.settings.scope, after=paper_cut.saved.sequence - 1, limit=1
            )
            assert current.saved == paper_cut.saved
            assert current.quality.value == "INCOMPLETE"
            assert (current.from_utc_ns, current.through_utc_ns) == (
                paper_cut.from_utc_ns,
                restart_ns,
            )
            assert current.unreplayed_gaps
            for gap in current.unreplayed_gaps:
                assert (gap.scope, gap.key) == (paper.settings.scope, profile.key)
                assert (gap.saved_event_id, gap.saved_sequence, gap.saved_revision) == (
                    paper_cut.saved.event_id,
                    paper_cut.saved.sequence,
                    paper_cut.saved.revision,
                )
                assert (gap.processed_utc_ns, gap.restart_utc_ns) == (
                    exposed.last_time_ns,
                    restart_ns,
                )
                assert gap.processed_utc_ns < current.through_utc_ns
                assert gap.restart_utc_ns > current.from_utc_ns
            after = periodic(history, PaperObservationReader(repository, paper.repo), at_ns=at_ns)
            assert isinstance(after, PeriodicRetuneIncomplete)
            assert after.witness.trades == ()
            assert after.witness.scanned_rows == 1
            assert repository.get_training(saved.example.example_id) == saved

    asyncio.run(scenario())


@pytest.mark.parametrize("completed", [False, True])
def test_only_current_slot_registration_returns_the_original_run_for_resume(
    owner: WriterThread, tmp_path: Path, *, completed: bool
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "periodic-resume") as paper:
            await original_cut(paper, owner)
            at_ns = next_slot(owner)
            repository = LabRepository(owner)
            batch = repository.register(study_batch(at_ns, weekly=True, lineage_id=_LINEAGE))
            if completed:
                complete(repository, batch)
            history = await captured_history(owner)
            result = periodic(
                history,
                PaperObservationReader(LearnTrainingRepository(owner), paper.repo),
                at_ns=at_ns,
            )
            assert isinstance(result, PeriodicRetuneResume)
            assert tuple(run.batch for run in result.runs) == (batch,)
            assert result.reason is (RetuneReason.SLOT_ALREADY_RUN if completed else None)
            assert result.runs[0].plan == restore_retune_run(batch).plan

    asyncio.run(scenario())


def test_arbitrary_old_pending_registration_is_visible_without_a_new_global_hold(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "periodic-old-pending") as paper:
            await original_cut(paper, owner)
            at_ns = next_slot(owner)
            repository = LabRepository(owner)
            old = repository.register(
                study_batch(at_ns - _WEEK_NS, weekly=True, lineage_id=_LINEAGE)
            )
            history = await captured_history(owner)
            result = periodic(
                history,
                PaperObservationReader(LearnTrainingRepository(owner), paper.repo),
                at_ns=at_ns,
            )
            assert isinstance(result, PeriodicRetuneIncomplete)
            assert tuple(item.run.batch for item in result.history.registrations) == (old,)

    asyncio.run(scenario())


def test_raw_close_interval_uses_the_audit_latest_ingest_even_after_utc_backstep(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "periodic-ingest-backstep") as paper:
            paper_cut = await original_cut(paper, owner)
            training = LearnTrainingRepository(owner)
            original = controlled_row(training, paper_cut, 1)
            clock = fixture_clock(owner)
            slot = latest_slot_ns(clock.now_utc_ns(), RetuneSchedulePolicy()) + _WEEK_NS
            repository = LabRepository(owner)
            first = repository.register(
                study_batch(slot - _WEEK_NS, weekly=True, lineage_id=_LINEAGE)
            )
            complete(repository, first)
            equal_history = await captured_history(owner)
            reader = PaperObservationReader(training, paper.repo)
            equal = periodic(equal_history, reader, at_ns=slot)
            assert isinstance(equal, PeriodicRetuneIncomplete)
            assert equal.witness.trades == ()
            assert equal.witness.closed_after_utc_ns == original.closed_utc_ns
            clock.step_utc_ns(-NS_PER_S)
            second = repository.register(
                study_batch(slot - 2 * _WEEK_NS, weekly=True, lineage_id=_LINEAGE)
            )
            complete(repository, second)
            history = await captured_history(owner)
            result = periodic(history, reader, at_ns=slot)
            assert isinstance(result, PeriodicRetuneIncomplete)
            assert result.history.latest_completed is not None
            assert result.history.latest_completed.run.batch == second
            assert result.witness.closed_after_utc_ns == original.closed_utc_ns - NS_PER_S
            assert tuple(row.observation.trade_id for row in result.witness.trades) == (
                original.example.identity.trade_id,
            )

    asyncio.run(scenario())


def test_original_monotonic_deadline_is_not_renewed_before_the_first_read(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "periodic-deadline") as paper:
            await original_cut(paper, owner)
            history = await captured_history(owner)
            reader = PaperObservationReader(LearnTrainingRepository(owner), paper.repo)
            with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
                produce_periodic_retune(
                    history,
                    reader,
                    lineage_id=_LINEAGE,
                    at_ns=owner.clock.now_utc_ns(),
                    axes=UnreadAxes(),
                    design=RetuneStudyDesign(),
                    grid_policy=RetuneGridPolicy(),
                    schedule_policy=RetuneSchedulePolicy(),
                    max_scanned_rows=10,
                    page_size=1,
                    deadline_ns=owner.clock.monotonic_ns(),
                )

    asyncio.run(scenario())
