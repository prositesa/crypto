"""Actual Store transactions with explicit source DATA, not native producer acceptance."""

from __future__ import annotations

import sqlite3
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.learn.test_records import training_example
from trader.learn.record.recorder import TrainingRecorder
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.base import RepositoryConflictError, outbox_pending
from trader.store.repos.events import Outbox
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.learn_records import TrainingExample
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader.store.repos.learn_training import StoredTraining
    from trader_domain.paper_results import PaperResultBatch
    from trader_domain.venue_models import VenueScope

__all__ = ["owner"]

CLOSED_NS = 50


def record(
    repo: LearnTrainingRepository,
    example: TrainingExample | None = None,
    *,
    event_id: str = "original-close",
    closed_ns: int = CLOSED_NS,
    exclusions: tuple[str, ...] = (),
    deadline_ns: int | None = None,
) -> StoredTraining:
    data = training_example() if example is None else example
    source = {
        "training_example": loads_strict(data.canonical_bytes()),
        "paper_result_event_id": "paper-cut",
        "paper_result_sequence": 1,
    }
    quality = {
        "event_id": "paper-cut",
        "sequence": 1,
        "revision": 1,
        "closed_utc_ns": closed_ns,
        "coverage_complete": not exclusions,
        "quality": "COMPLETE" if not exclusions else "INCOMPLETE",
        "unreplayed_gaps": [],
    }
    return repo.record_training(
        data,
        source_event_id=event_id,
        source_json=canonical_bytes(source),
        quality_json=canonical_bytes(quality),
        exclusions=exclusions,
        deadline_ns=(repo.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)
        if deadline_ns is None
        else deadline_ns,
    )


def external_example(**fields: object) -> TrainingExample:
    value = loads_strict(training_example().canonical_bytes())
    assert isinstance(value, dict)
    value.update(fields)
    return TrainingExample.from_bytes(canonical_bytes(value))


def head(owner: WriterThread) -> int:
    return owner.call(lambda writer: AuditLog(writer, owner.clock).head().sequence)


def test_committed_training_is_original_and_idempotent(owner: WriterThread) -> None:
    repo = LearnTrainingRepository(owner)
    saved = record(repo)
    committed = head(owner)
    assert record(repo) == saved
    assert head(owner) == committed
    assert repo.get_training(saved.example.example_id) == saved
    assert saved.source_sha256
    original = loads_strict(saved.source_json)
    assert isinstance(original, dict)
    assert original["training_example"] == loads_strict(saved.example.canonical_bytes())


def test_training_labels_are_invisible_before_the_durable_cut(owner: WriterThread) -> None:
    repo = LearnTrainingRepository(owner)
    saved = record(repo)
    assert repo.training_as_of(book=RiskBook.PAPER, as_of_ns=saved.recorded_ns - 1) == ()
    assert repo.training_as_of(book=RiskBook.PAPER, as_of_ns=saved.recorded_ns) == (saved,)


def test_native_close_cut_is_not_the_exchange_event_clock(owner: WriterThread) -> None:
    raw = loads_strict(training_example().canonical_bytes())
    assert isinstance(raw, dict)
    assert isinstance(raw["timing"], dict)
    timing = raw["timing"] | {"last_fill_t": owner.clock.now_utc_ns() + 1}
    example = external_example(timing=timing)
    saved = record(LearnTrainingRepository(owner), example)
    assert saved.closed_utc_ns == CLOSED_NS
    assert saved.example.timing.last_fill_t > saved.recorded_ns


def test_independent_native_close_is_not_ordered_against_core_recording(
    owner: WriterThread,
) -> None:
    repo = LearnTrainingRepository(owner)
    original_close = owner.clock.now_utc_ns() + 1
    saved = record(repo, closed_ns=original_close)
    assert saved.closed_utc_ns == original_close
    assert saved.recorded_ns == owner.clock.now_utc_ns()
    assert saved.closed_utc_ns > saved.recorded_ns
    assert repo.get_training(saved.example.example_id) == saved
    # The original temporal API still requires both observations within its cut.
    assert repo.training_as_of(book=RiskBook.PAPER, as_of_ns=saved.recorded_ns) == ()


def test_paper_incompleteness_is_retained_and_excluded(owner: WriterThread) -> None:
    repo = LearnTrainingRepository(owner)
    saved = record(repo, exclusions=("PAPER_INCOMPLETE",))
    assert repo.get_training(saved.example.example_id) == saved
    assert repo.training_as_of(book=RiskBook.PAPER, as_of_ns=saved.recorded_ns) == ()


def test_one_trade_cannot_be_replaced_by_different_original_context(owner: WriterThread) -> None:
    repo = LearnTrainingRepository(owner)
    saved = record(repo)
    replacement = external_example(release_id="different-original-release")
    with pytest.raises(RepositoryConflictError) as caught:
        record(repo, replacement, event_id="different-close")
    assert caught.value.args == ("TRAINING_TRADE_CONTENT_CONFLICT",)
    assert repo.get_training(saved.example.example_id) == saved


def test_failed_insert_rolls_back_the_pending_audit_and_outbox(owner: WriterThread) -> None:
    repo = LearnTrainingRepository(owner)
    saved = record(repo)
    initial = head(owner)
    value = loads_strict(saved.example.canonical_bytes())
    assert isinstance(value, dict)
    assert isinstance(value["identity"], dict)
    other = external_example(identity=value["identity"] | {"trade_id": "second-trade"})
    with pytest.raises(sqlite3.IntegrityError):
        record(repo, other, event_id="second-close")
    assert head(owner) == initial
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM training_example")) == [
        (1,)
    ]
    assert repo.get_training(saved.example.example_id) == saved


def test_restart_reads_the_same_training_and_audit(owner: WriterThread) -> None:
    repo = LearnTrainingRepository(owner)
    saved = record(repo)
    settings, clock = owner.settings, owner.clock
    owner.close()
    restarted = WriterThread(settings, clock)
    try:
        assert LearnTrainingRepository(restarted).get_training(saved.example.example_id) == saved
    finally:
        restarted.close()


class UnusedPaperSource:
    def result_batches(
        self,
        scope: VenueScope,
        *,
        after: int,
        limit: int,
        deadline_ns: int | None = None,
    ) -> tuple[PaperResultBatch, ...]:
        del scope, after, limit, deadline_ns
        raise AssertionError("missing context must hold before any quality lookup")


def test_missing_original_context_holds_the_actual_outbox_cursor(owner: WriterThread) -> None:
    def publish(writer: WriterConnection) -> str:
        with writer.transaction():
            payload = {"original_trade_ref": "closed-with-context-still-unavailable"}
            context = AuditContext("SYSTEM", "test.original", RiskBook.PAPER)
            audit = AuditLog(writer, owner.clock).append_pending(
                "TRADE_COMPLETED", payload, context
            )
            return outbox_pending(
                writer,
                owner.clock,
                context,
                "TRADE_COMPLETED",
                payload,
                audit.sequence,
            )

    event_id = owner.call(publish)
    source = Outbox(owner)
    recorder = TrainingRecorder(source, LearnTrainingRepository(owner), UnusedPaperSource())
    progress = recorder.consume_once(deadline_ns=1)
    assert progress.held_event_id == event_id
    assert progress.hold_reason == "ORIGINAL_TRAINING_CONTEXT_UNAVAILABLE"
    assert progress.recorded == ()
    assert source.cursor(recorder.consumer) is None
