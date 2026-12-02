"""Original training-table pagination; controlled rows confer no PAPER quality authority."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.learn.runtime.test_training_runtime import external_example, record
from tests.unit.learn.test_records import training_example
from trader.learn.record.observations import PaperObservationReader
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.errors import StoreError
from trader.store.repos.learn_training import LearnTrainingRepository
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection
    from trader.store.repos.learn_training import StoredTraining
    from trader.store.writer_thread import WriterThread
    from trader_domain.paper_results import PaperResultBatch
    from trader_domain.venue_models import VenueScope

__all__ = ["owner"]


def _deadline(owner: WriterThread) -> int:
    return owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def _record(
    repo: LearnTrainingRepository, ordinal: int, *, excluded: bool = False
) -> StoredTraining:
    raw = loads_strict(training_example().canonical_bytes())
    assert isinstance(raw, dict)
    assert isinstance(raw["identity"], dict)
    example = external_example(
        example_id="tex_" + str(ordinal).zfill(26),
        identity=raw["identity"] | {"trade_id": f"original-trade-{ordinal}"},
    )
    return record(
        repo,
        example,
        event_id=f"original-completion-{ordinal}",
        exclusions=("PAPER_INCOMPLETE",) if excluded else (),
    )


class _MissingOriginalPaper:
    def __init__(self) -> None:
        self.reads: list[tuple[VenueScope, int, int]] = []
        self.deadlines: list[int | None] = []

    def result_batches(
        self, scope: VenueScope, *, after: int, limit: int, deadline_ns: int | None = None
    ) -> tuple[PaperResultBatch, ...]:
        self.reads.append((scope, after, limit))
        self.deadlines.append(deadline_ns)
        return ()


def test_all_filtered_page_retains_raw_cursor_and_reaches_the_next_original_row(
    owner: WriterThread,
) -> None:
    repo = LearnTrainingRepository(owner)
    first, second = _record(repo, 1, excluded=True), _record(repo, 2)
    page = repo.paper_observations_page_as_of(
        deadline_ns=_deadline(owner), book=RiskBook.PAPER, as_of_ns=second.recorded_ns, limit=1
    )
    assert page.observations == ()
    assert page.scanned_count == 1
    assert page.next_cursor == first.example.example_id
    assert page.has_more
    next_page = repo.paper_observations_page_as_of(
        deadline_ns=_deadline(owner),
        book=RiskBook.PAPER,
        as_of_ns=page.as_of_ns,
        after_id=page.next_cursor,
        limit=1,
        training_audit_highwater=page.training_audit_highwater,
    )
    assert tuple(row.example_id for row in next_page.observations) == (second.example.example_id,)
    assert next_page.next_cursor == second.example.example_id
    assert not next_page.has_more
    assert next_page.scanned_count == 1
    assert next_page.training_audit_highwater == page.training_audit_highwater
    # Existing tuple readers retain their prior eligible-row API.
    assert repo.training_as_of(book=RiskBook.PAPER, as_of_ns=page.as_of_ns) == (second,)


def test_training_highwater_excludes_later_backdated_insert_and_unrelated_audit(
    owner: WriterThread,
) -> None:
    repo = LearnTrainingRepository(owner)
    first, third = _record(repo, 1), _record(repo, 3)
    page = repo.training_page_as_of(
        deadline_ns=_deadline(owner), book=RiskBook.PAPER, as_of_ns=third.recorded_ns, limit=1
    )
    assert page.rows == (first,)
    second = _record(repo, 2)
    assert second.recorded_ns == page.as_of_ns
    owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            "UNRELATED_READ_TEST", {}, AuditContext("SYSTEM", "unit.unrelated")
        )
    )
    resumed = repo.training_page_as_of(
        deadline_ns=_deadline(owner),
        book=RiskBook.PAPER,
        as_of_ns=page.as_of_ns,
        after_id=page.next_cursor,
        training_audit_highwater=page.training_audit_highwater,
    )
    assert resumed.rows == (third,)
    fresh = repo.training_page_as_of(
        deadline_ns=_deadline(owner), book=RiskBook.PAPER, as_of_ns=page.as_of_ns
    )
    assert fresh.rows == (first, second, third)
    assert fresh.training_audit_highwater > page.training_audit_highwater
    training_max = owner.call(
        lambda writer: writer.query("SELECT MAX(audit_seq) FROM training_example")[0][0]
    )
    assert fresh.training_audit_highwater == training_max
    audit_head = owner.call(lambda writer: AuditLog(writer, owner.clock).head().sequence)
    assert audit_head > fresh.training_audit_highwater


def test_missing_actual_paper_quality_filters_every_page_without_losing_raw_progress(
    owner: WriterThread,
) -> None:
    repo = LearnTrainingRepository(owner)
    first, second = _record(repo, 1), _record(repo, 2)
    paper = _MissingOriginalPaper()
    reader = PaperObservationReader(repo, paper)
    page = reader.paper_observations_page_as_of(
        deadline_ns=_deadline(owner), book=RiskBook.PAPER, as_of_ns=second.recorded_ns, limit=1
    )
    assert page.observations == ()
    assert page.next_cursor == first.example.example_id
    assert page.has_more
    assert len(paper.reads) == 1
    resumed = reader.paper_observations_page_as_of(
        deadline_ns=_deadline(owner),
        book=RiskBook.PAPER,
        as_of_ns=page.as_of_ns,
        after_id=page.next_cursor,
        limit=1,
        training_audit_highwater=page.training_audit_highwater,
    )
    assert resumed.observations == ()
    assert resumed.next_cursor == second.example.example_id
    assert not resumed.has_more
    assert resumed.scanned_count == 1
    assert len(paper.reads) == 2


def test_empty_page_preserves_cursor_and_zero_table_highwater(owner: WriterThread) -> None:
    repo = LearnTrainingRepository(owner)
    page = repo.training_page_as_of(
        deadline_ns=_deadline(owner),
        book=RiskBook.PAPER,
        as_of_ns=owner.clock.now_utc_ns(),
        after_id="last-original-row",
    )
    assert page.rows == ()
    assert page.next_cursor == "last-original-row"
    assert page.scanned_count == 0
    assert not page.has_more
    assert page.training_audit_highwater == 0


def test_original_deadline_expiring_during_row_read_stops_before_the_next_row(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = LearnTrainingRepository(owner)
    first, second = _record(repo, 1), _record(repo, 2)
    original = repo._training
    horizon = _deadline(owner)
    seen = []
    clock = owner.clock
    assert isinstance(clock, ManualClock)

    def expires(
        writer: WriterConnection, example_id: str, *, abort_check: Callable[[], None] | None = None
    ) -> StoredTraining | None:
        seen.append(example_id)
        clock.advance_ns(horizon - clock.monotonic_ns())
        return original(writer, example_id, abort_check=abort_check)

    monkeypatch.setattr(repo, "_training", expires)
    with pytest.raises(TimeoutError, match="LEARN_ORIGINAL_DEADLINE_EXPIRED"):
        repo.training_page_as_of(
            book=RiskBook.PAPER, as_of_ns=second.recorded_ns, deadline_ns=horizon
        )
    assert seen == [first.example.example_id]
    # Deadline cancellation is not an audit-integrity failure or an abandoned lease.
    monkeypatch.setattr(repo, "_training", original)
    recovered = repo.training_page_as_of(
        book=RiskBook.PAPER, as_of_ns=second.recorded_ns, deadline_ns=_deadline(owner)
    )
    assert recovered.rows == (first, second)


def test_multi_page_quality_reader_passes_the_unchanged_deadline_and_never_renews_it(
    owner: WriterThread,
) -> None:
    repo = LearnTrainingRepository(owner)
    first, second = _record(repo, 1), _record(repo, 2)
    source = _MissingOriginalPaper()
    reader = PaperObservationReader(repo, source)
    horizon = _deadline(owner)
    page = reader.paper_observations_page_as_of(
        book=RiskBook.PAPER, as_of_ns=second.recorded_ns, limit=1, deadline_ns=horizon
    )
    assert page.next_cursor == first.example.example_id
    resumed = reader.paper_observations_page_as_of(
        book=RiskBook.PAPER,
        as_of_ns=page.as_of_ns,
        after_id=page.next_cursor,
        training_audit_highwater=page.training_audit_highwater,
        deadline_ns=horizon,
    )
    assert resumed.next_cursor == second.example.example_id
    assert source.deadlines == [horizon, horizon]
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    clock.advance_ns(horizon - clock.monotonic_ns())
    with pytest.raises(TimeoutError, match="PAPER_OBSERVATION_ORIGINAL_DEADLINE_ENDED"):
        reader.paper_observations_page_as_of(
            book=RiskBook.PAPER, as_of_ns=page.as_of_ns, deadline_ns=horizon
        )
    assert source.deadlines == [horizon, horizon]


def test_training_page_does_not_replace_an_existing_foreign_read_budget(
    owner: WriterThread,
) -> None:
    repo = LearnTrainingRepository(owner)
    calls = []

    def read(writer: WriterConnection) -> None:
        with writer.read_budget(lambda: calls.append("original-caller-budget")):
            with pytest.raises(StoreError, match="WRITER_READ_BUDGET_OWNERSHIP_REQUIRED"):
                repo.training_page_as_of(
                    book=RiskBook.PAPER,
                    as_of_ns=owner.clock.now_utc_ns(),
                    deadline_ns=_deadline(owner),
                )
            before = len(calls)
            writer.query("SELECT 1")
            assert len(calls) > before

    owner.call(read)
