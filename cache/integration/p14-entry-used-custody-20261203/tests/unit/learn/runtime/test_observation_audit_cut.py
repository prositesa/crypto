"""Actual Core-prefix membership and original PAPER quality; no LAB cohort claim."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.learn.runtime.test_learning_deadline_forwarding import (
    PHYSICAL_DEADLINE,
    _assert_original_sql_was_interrupted,
    _expire_during_original_sql,
)
from tests.unit.learn.runtime.test_learning_runtime import (
    horizon,
    original_cut,
    original_working_cut,
)
from tests.unit.learn.runtime.test_observation_pages import _record
from tests.unit.learn.runtime.test_paper_observations import quality_bytes
from tests.unit.learn.runtime.test_training_runtime import external_example
from tests.unit.learn.test_records import training_example
from tests.unit.paper import rig
from trader.learn.record.observations import PaperObservationReader, stored_paper_observation
from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.store.repos.base import RepositoryError
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.learn_observations import project_paper_observation
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import GENESIS_HASH

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path
    from typing import Any

    from trader.store.connection import WriterConnection
    from trader.store.repos.learn_training import StoredTraining
    from trader_domain.paper_results import PaperResultBatch
    from trader_domain.venue_models import VenueScope

__all__ = ["owner"]
ORIGINAL_STRATEGY = "original-strategy-version-distinct-from-rule"
PHYSICAL_READ = (
    "WITH RECURSIVE original_training_read(n) AS "
    "(VALUES(1) UNION ALL SELECT n+1 FROM original_training_read WHERE n<1000000) "
    "SELECT sum(n) FROM original_training_read"
)


def head(current: WriterThread) -> AuditHead:
    return current.call(lambda writer: AuditLog(writer, current.clock).head())


def component_cut(current: WriterThread) -> AuditHead:
    """An actual unrelated Core audit coordinate, explicitly no original LAB receipt."""
    return current.call(
        lambda writer: AuditLog(writer, current.clock).append(
            "CONTROLLED_COMPONENT_TRAINING_CUT",
            {"component": "unit-only-no-lab-membership"},
            AuditContext("SYSTEM", "unit.training-cut"),
        )
    )


def original_paper_row(
    repository: LearnTrainingRepository,
    cut: PaperResultBatch,
    ordinal: int,
    *,
    excluded: bool = False,
) -> StoredTraining:
    """Controlled training context joined to the actual saved PAPER result/quality cut."""
    raw = loads_strict(training_example().canonical_bytes())
    assert isinstance(raw, dict)
    assert isinstance(raw["identity"], dict)
    example = external_example(
        example_id="tex_" + str(ordinal).zfill(26),
        identity=raw["identity"]
        | {
            "trade_id": f"original-audited-trade-{ordinal}",
            "strategy_version_id": ORIGINAL_STRATEGY,
        },
    )
    return repository.record_training(
        example,
        source_event_id=f"controlled-original-paper-context-{ordinal}",
        source_json=canonical_bytes(
            {
                "training_example": loads_strict(example.canonical_bytes()),
                "paper_result_event_id": cut.saved.event_id,
                "paper_result_sequence": cut.saved.sequence,
            }
        ),
        quality_json=quality_bytes(cut),
        exclusions=("PAPER_INCOMPLETE",) if excluded else (),
        deadline_ns=horizon(repository.owner),
    )


def test_actual_core_anchor_is_not_training_max_and_late_backdated_rows_stay_outside_cut(
    owner: WriterThread,
) -> None:
    repo = LearnTrainingRepository(owner)
    first = _record(repo, 1)
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    clock.step_utc_ns(-1)
    third = _record(repo, 3)
    assert third.recorded_ns < first.recorded_ns
    assert repo.training_as_of(book=RiskBook.PAPER, as_of_ns=third.recorded_ns) == (third,)
    cut = component_cut(owner)
    initial = repo.training_page_at_audit_cut(
        book=RiskBook.PAPER, through_audit=cut, deadline_ns=horizon(owner), limit=1
    )
    assert first.audit_sequence is not None
    assert third.audit_sequence is not None
    assert cut.sequence > third.audit_sequence
    assert initial.cut == cut
    assert initial.rows == (first,)
    assert initial.has_more
    assert initial.next_cursor == first.example.example_id
    assert initial.training_audit_highwater == third.audit_sequence
    clock.step_utc_ns(-1)
    second = _record(repo, 2)
    assert second.recorded_ns < third.recorded_ns
    assert second.audit_sequence is not None
    assert second.audit_sequence > cut.sequence
    later = component_cut(owner)
    resumed = repo.training_page_at_audit_cut(
        book=RiskBook.PAPER,
        through_audit=initial.cut,
        deadline_ns=horizon(owner),
        after_id=initial.next_cursor,
        limit=1,
    )
    assert resumed.rows == (third,)
    assert not resumed.has_more
    assert resumed.training_audit_highwater == initial.training_audit_highwater
    all_visible = repo.training_page_at_audit_cut(
        book=RiskBook.PAPER, through_audit=later, deadline_ns=horizon(owner)
    )
    assert all_visible.rows == (first, second, third)
    assert all_visible.training_audit_highwater == second.audit_sequence
    settings = owner.settings
    owner.close()
    reopened = WriterThread(settings, clock)
    try:
        restored = LearnTrainingRepository(reopened).training_page_at_audit_cut(
            book=RiskBook.PAPER, through_audit=cut, deadline_ns=horizon(reopened)
        )
        assert restored.rows == (first, third)
        assert restored.cut == cut
        assert restored.training_audit_highwater == third.audit_sequence
    finally:
        reopened.close()


def test_actual_paper_quality_filtered_page_keeps_raw_cursor_and_exact_core_strategy_provenance(
    owner: WriterThread, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "audited-observation-quality") as paper:
            paper_cut = await original_cut(paper, owner)
            clock = owner.clock
            assert isinstance(clock, ManualClock)
            clock.step_utc_ns(NS_PER_S)
            repo = LearnTrainingRepository(owner)
            first = original_paper_row(repo, paper_cut, 1, excluded=True)
            second = original_paper_row(repo, paper_cut, 2)
            cut = component_cut(owner)
            reader = PaperObservationReader(repo, paper.repo)
            original_results = paper.repo.result_batches
            deadlines: list[int | None] = []

            def retained_results(
                scope: VenueScope, *, after: int, limit: int, deadline_ns: int | None = None
            ) -> tuple[PaperResultBatch, ...]:
                deadlines.append(deadline_ns)
                return original_results(scope, after=after, limit=limit, deadline_ns=deadline_ns)

            unchanged_deadline = horizon(owner)
            with monkeypatch.context() as patch:
                patch.setattr(paper.repo, "result_batches", retained_results)
                empty = reader.paper_observations_page_at_audit_cut(
                    book=RiskBook.PAPER, through_audit=cut, deadline_ns=unchanged_deadline, limit=1
                )
                assert empty.observations == ()
                assert empty.next_cursor == first.example.example_id
                assert empty.scanned_count == 1
                assert empty.has_more
                following = reader.paper_observations_page_at_audit_cut(
                    book=RiskBook.PAPER,
                    through_audit=empty.cut,
                    deadline_ns=unchanged_deadline,
                    after_id=empty.next_cursor,
                    limit=1,
                )
            assert len(following.observations) == 1
            projected = following.observations[0]
            assert projected.core_training_audit_sequence == second.audit_sequence
            assert projected.strategy_version_id == ORIGINAL_STRATEGY
            assert projected.observation.rule_version == second.example.identity.rule_version
            assert projected.strategy_version_id != projected.observation.rule_version
            legacy = stored_paper_observation(second, as_of_ns=second.recorded_ns)
            assert legacy is not None
            assert projected.observation.canonical_bytes() == legacy.canonical_bytes()
            external_none: Any = None
            with pytest.raises(ValueError, match="observation cuts"):
                project_paper_observation(
                    second.example,
                    source_event_id=second.source_event_id,
                    source_sha256=second.source_sha256,
                    recorded_ns=second.recorded_ns,
                    closed_utc_ns=second.closed_utc_ns,
                    quality_json=second.quality_json,
                    exclusions=second.exclusions,
                    as_of_ns=external_none,
                )
            assert projected.observation.stress_net_r_2x is None
            assert projected.observation.stress_source_ref is None
            assert following.next_cursor == second.example.example_id
            assert following.scanned_count == 1
            assert not following.has_more
            assert following.cut == cut
            assert following.training_audit_highwater == second.audit_sequence
            assert deadlines == [unchanged_deadline]

    asyncio.run(scenario())


def test_later_actual_paper_gap_still_filters_original_core_membership_and_foreign_cut_is_refused(
    owner: WriterThread, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "audited-observation-gap") as paper:
            paper_cut = await original_working_cut(paper, owner)
            repo = LearnTrainingRepository(owner)
            stored = original_paper_row(repo, paper_cut, 1)
            cut = component_cut(owner)
            reader = PaperObservationReader(repo, paper.repo)
            visible = reader.paper_observations_page_at_audit_cut(
                book=RiskBook.PAPER, through_audit=cut, deadline_ns=horizon(owner)
            )
            assert len(visible.observations) == 1
            actual_foreign_cut = head(paper.owner)
            assert actual_foreign_cut.database_name == "paper.db"
            with pytest.raises(RepositoryError, match="TRAINING_CORE_AUDIT_CUT_REFUSED"):
                repo.training_page_at_audit_cut(
                    book=RiskBook.PAPER,
                    through_audit=actual_foreign_cut,
                    deadline_ns=horizon(owner),
                )
            paper.restart()
            paper.repo.result_baseline()
            paper.clock.advance_ns(NS_PER_S)
            await asyncio.to_thread(
                paper.repo.record_restart_results,
                paper.clock.now_utc_ns(),
                deadline_ns=horizon(paper.owner),
            )
            filtered = PaperObservationReader(
                repo, paper.repo
            ).paper_observations_page_at_audit_cut(
                book=RiskBook.PAPER, through_audit=cut, deadline_ns=horizon(owner)
            )
            assert filtered.cut == cut
            assert filtered.observations == ()
            assert filtered.next_cursor == stored.example.example_id
            assert filtered.scanned_count == 1
            assert not filtered.has_more
            assert repo.get_training(stored.example.example_id) == stored

    asyncio.run(scenario())


@pytest.mark.parametrize("invalid", ["hash", "database", "future", "bool-sequence", "zero-hash"])
def test_cut_must_be_the_specific_original_core_audit_coordinate(
    owner: WriterThread, invalid: str
) -> None:
    repo = LearnTrainingRepository(owner)
    stored = _record(repo, 1)
    actual = component_cut(owner)
    external = {
        "hash": AuditHead("core.db", actual.sequence, "0" * 64),
        "database": AuditHead("market.db", actual.sequence, actual.row_hash),
        "future": AuditHead("core.db", actual.sequence + 1, actual.row_hash),
        "bool-sequence": AuditHead("core.db", sequence=True, row_hash=actual.row_hash),
        "zero-hash": AuditHead("core.db", 0, actual.row_hash),
    }[invalid]
    with pytest.raises(RepositoryError, match="TRAINING_CORE_AUDIT_CUT_REFUSED"):
        repo.training_page_at_audit_cut(
            book=RiskBook.PAPER, through_audit=external, deadline_ns=horizon(owner)
        )
    assert repo.get_training(stored.example.example_id) == stored
    assert head(owner) == actual


def test_actual_genesis_cut_and_empty_raw_tail_preserve_zero_membership(
    owner: WriterThread,
) -> None:
    repo = LearnTrainingRepository(owner)
    genesis = head(owner)
    assert genesis == AuditHead("core.db", 0, GENESIS_HASH)
    stored = _record(repo, 1)
    empty = repo.training_page_at_audit_cut(
        book=RiskBook.PAPER,
        through_audit=genesis,
        deadline_ns=horizon(owner),
        after_id="last-original-row",
        limit=1,
    )
    assert empty.cut == genesis
    assert empty.rows == ()
    assert empty.next_cursor == "last-original-row"
    assert empty.scanned_count == 0
    assert not empty.has_more
    assert empty.training_audit_highwater == 0
    assert stored.audit_sequence is not None


@dataclass(slots=True)
class PhysicalRead:
    active: bool = False
    checks: int = 0
    completed: bool = False


def test_earlier_training_deadline_interrupts_sql_inside_the_original_parent_lease(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = LearnTrainingRepository(owner)
    first, second = _record(repo, 1), _record(repo, 2)
    cut = component_cut(owner)
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    original_clock, original_training = clock.monotonic_ns, repo._training
    parent_deadline = horizon(owner)
    child_deadline = original_clock() + (parent_deadline - original_clock()) // 2
    assert original_clock() < child_deadline < parent_deadline
    measured = PhysicalRead()
    entered: list[str] = []

    def parent_check() -> None:
        if original_clock() >= parent_deadline:
            raise TimeoutError("original parent training horizon ended")

    def measured_clock() -> int:
        if measured.active:
            measured.checks += 1
            if measured.checks == 2:
                clock.advance_ns(child_deadline - original_clock())
        return original_clock()

    def physical_training(
        writer: WriterConnection, example_id: str, *, abort_check: Callable[[], None] | None = None
    ) -> StoredTraining | None:
        entered.append(example_id)
        measured.active = True
        try:
            writer.query(PHYSICAL_READ)
            measured.completed = True
        finally:
            measured.active = False
        return original_training(writer, example_id, abort_check=abort_check)

    def existing_lease(writer: WriterConnection) -> None:
        with writer.read_budget(parent_check):
            token = writer._active_read_budget()
            with pytest.raises(TimeoutError, match="LEARN_ORIGINAL_DEADLINE_EXPIRED"):
                repo.training_page_at_audit_cut(
                    book=RiskBook.PAPER, through_audit=cut, deadline_ns=child_deadline
                )
            assert measured.checks == 2
            assert not measured.completed
            assert writer._active_read_budget() is token
            assert original_clock() == child_deadline
            assert original_clock() < parent_deadline
            assert writer.query("SELECT 1") == [(1,)]
        assert writer._active_read_budget() is None

    with monkeypatch.context() as patch:
        patch.setattr(clock, "monotonic_ns", measured_clock)
        patch.setattr(repo, "_training", physical_training)
        owner.call(existing_lease)
    assert entered == [first.example.example_id]
    assert repo.training_page_at_audit_cut(
        book=RiskBook.PAPER, through_audit=cut, deadline_ns=horizon(owner)
    ).rows == (first, second)
    assert head(owner) == cut


def test_original_deadline_interrupts_real_training_sql_and_restores_existing_writer(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = LearnTrainingRepository(owner)
    first, second = _record(repo, 1), _record(repo, 2)
    cut = component_cut(owner)
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    deadline_ns = horizon(owner)
    actual_clock, original_training = clock.monotonic_ns, repo._training
    measured = PhysicalRead()
    entered: list[str] = []

    def measured_clock() -> int:
        if measured.active:
            measured.checks += 1
            if measured.checks == 2:
                clock.advance_ns(deadline_ns - actual_clock())
        return actual_clock()

    def physical_training(
        writer: WriterConnection, example_id: str, *, abort_check: Callable[[], None] | None = None
    ) -> StoredTraining | None:
        entered.append(example_id)
        measured.active = True
        try:
            writer.query(PHYSICAL_READ)
            measured.completed = True
        finally:
            measured.active = False
        return original_training(writer, example_id, abort_check=abort_check)

    with monkeypatch.context() as patch:
        patch.setattr(clock, "monotonic_ns", measured_clock)
        patch.setattr(repo, "_training", physical_training)
        with pytest.raises(TimeoutError, match="LEARN_ORIGINAL_DEADLINE_EXPIRED"):
            repo.training_page_at_audit_cut(
                book=RiskBook.PAPER, through_audit=cut, deadline_ns=deadline_ns
            )
    assert entered == [first.example.example_id]
    assert measured.checks == 2
    assert not measured.completed
    assert owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]
    assert repo.training_page_at_audit_cut(
        book=RiskBook.PAPER, through_audit=cut, deadline_ns=horizon(owner)
    ).rows == (first, second)
    assert head(owner) == cut


def test_audit_observation_reader_carries_original_horizon_into_actual_paper_sql(
    owner: WriterThread, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "audited-observation-paper-deadline") as paper:
            paper_cut = await original_cut(paper, owner)
            repo = LearnTrainingRepository(owner)
            original_paper_row(repo, paper_cut, 1)
            cut = component_cut(owner)
            deadline_ns = horizon(owner)
            with monkeypatch.context() as patch:
                measured = _expire_during_original_sql(paper, patch, deadline_ns)
                with pytest.raises(TimeoutError, match=PHYSICAL_DEADLINE):
                    PaperObservationReader(repo, paper.repo).paper_observations_page_at_audit_cut(
                        book=RiskBook.PAPER, through_audit=cut, deadline_ns=deadline_ns
                    )
            _assert_original_sql_was_interrupted(paper, owner, measured, deadline_ns)
            assert head(owner) == cut

    asyncio.run(scenario())


def test_audit_page_preserves_parent_read_lease_but_rejects_pending_transaction(
    owner: WriterThread,
) -> None:
    repo = LearnTrainingRepository(owner)
    stored = _record(repo, 1)
    cut = component_cut(owner)
    deadline_ns = horizon(owner)
    checks: list[int] = []

    def parent_check() -> None:
        checks.append(owner.clock.monotonic_ns())
        if owner.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("original parent training page horizon ended")

    def existing_lease(writer: WriterConnection) -> None:
        with writer.read_budget(parent_check):
            lease = writer._active_read_budget()
            page = repo.training_page_at_audit_cut(
                book=RiskBook.PAPER, through_audit=cut, deadline_ns=deadline_ns
            )
            assert writer._active_read_budget() is lease
            assert page.rows == (stored,)
            assert page.cut == cut

    owner.call(existing_lease)
    assert checks

    def pending(writer: WriterConnection) -> None:
        with (
            writer.transaction(),
            pytest.raises(RepositoryError, match="TRAINING_COMMITTED_PAGE_REQUIRED"),
        ):
            repo.training_page_at_audit_cut(
                book=RiskBook.PAPER, through_audit=cut, deadline_ns=deadline_ns
            )

    owner.call(pending)
    assert head(owner) == cut
