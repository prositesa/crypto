"""Original deadline reaches real PAPER SQL; joined examples remain controlled context DATA."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.learn.runtime.test_autopsy_native import retained
from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.learn.runtime.test_learning_runtime import (
    BATCH_LIMIT,
    checkpoint_count,
    horizon,
    joined_context,
    original_cut,
    pending_children,
    publish,
    training_count,
)
from tests.unit.learn.test_records import policy
from tests.unit.paper import rig
from trader.learn.memory.native_source import NativeAutopsySource
from trader.learn.memory.native_store import original_deadline
from trader.learn.record.recorder import TrainingRecorder
from trader.learn.runtime import _DeadlinePaper
from trader.store.repos.events import Outbox
from trader.store.repos.learn_training import LearnTrainingRepository
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from tests.unit.paper import Rig
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.venue_models import VenueScope

__all__ = ["owner"]

PHYSICAL_DEADLINE = "PAPER_RESULT_ORIGINAL_READ_DEADLINE_EXPIRED"


@dataclass(slots=True)
class _PhysicalRead:
    active: bool = False
    checks: int = 0
    finished: bool = False


def _expire_during_original_sql(
    paper: Rig, monkeypatch: pytest.MonkeyPatch, deadline_ns: int
) -> _PhysicalRead:
    """Keep the original replay, then expire in its real Writer's SQLite VM progress."""
    clock = paper.clock
    assert isinstance(clock, ManualClock)
    original_sync, original_mono = paper.repo._sync, clock.monotonic_ns
    assert original_mono() < deadline_ns
    observed = _PhysicalRead()

    def measured_clock() -> int:
        if observed.active:
            observed.checks += 1
            # query() checks before SQLite starts. Check 2 is its physical VM
            # progress callback, so a before/after-only wrapper cannot stop it.
            if observed.checks == 2:
                clock.advance_ns(deadline_ns - original_mono())
        return original_mono()

    def physical_read(writer: WriterConnection, scopes: Iterable[VenueScope]) -> None:
        original_sync(writer, scopes)
        observed.active = True
        try:
            writer.query(
                "WITH RECURSIVE original_read(n) AS "
                "(VALUES(1) UNION ALL SELECT n+1 FROM original_read WHERE n<1000000) "
                "SELECT sum(n) FROM original_read"
            )
            observed.finished = True
        finally:
            observed.active = False

    monkeypatch.setattr(clock, "monotonic_ns", measured_clock)
    monkeypatch.setattr(paper.repo, "_sync", physical_read)
    return observed


def _assert_original_sql_was_interrupted(
    paper: Rig, core: WriterThread, observed: _PhysicalRead, deadline_ns: int
) -> None:
    assert observed.checks == 2
    assert not observed.finished
    assert paper.clock.monotonic_ns() == deadline_ns
    # The Core observer's before/after checks have not expired. The observed
    # failure therefore came from the actual source I/O budget, not that wrapper.
    assert core.clock.monotonic_ns() < deadline_ns
    assert paper.owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]


def test_runtime_paper_wrapper_forwards_the_original_horizon_into_source_sql(
    owner: WriterThread, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "wrapper-source-deadline") as paper:
            cut = await original_cut(paper, owner)
            deadline_ns = horizon(owner)
            observed = _expire_during_original_sql(paper, monkeypatch, deadline_ns)
            source = _DeadlinePaper(paper.repo, lambda: original_deadline(owner.clock, deadline_ns))
            with pytest.raises(TimeoutError, match=PHYSICAL_DEADLINE):
                source.result_batches(
                    paper.settings.scope,
                    after=cut.saved.sequence - 1,
                    limit=1,
                    deadline_ns=deadline_ns,
                )
            _assert_original_sql_was_interrupted(paper, owner, observed, deadline_ns)

    asyncio.run(scenario())


def test_training_recorder_passes_its_unchanged_horizon_before_record_or_ack(
    owner: WriterThread, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "recorder-source-deadline") as paper:
            cut = await original_cut(paper, owner)
            publish(paper.owner, "TRADE_COMPLETED", joined_context(cut))
            repository = LearnTrainingRepository(owner)
            source = Outbox(paper.owner)
            recorder = TrainingRecorder(source, repository, paper.repo)
            before = source.cursor(recorder.consumer)
            deadline_ns = horizon(owner)
            observed = _expire_during_original_sql(paper, monkeypatch, deadline_ns)
            with pytest.raises(TimeoutError, match=PHYSICAL_DEADLINE):
                recorder.consume_once(deadline_ns=deadline_ns, limit=BATCH_LIMIT)
            _assert_original_sql_was_interrupted(paper, owner, observed, deadline_ns)
            assert source.cursor(recorder.consumer) == before
            assert training_count(owner) == 0

    asyncio.run(scenario())


def test_autopsy_original_source_preserves_horizon_during_actual_paper_quality_read(
    owner: WriterThread, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with rig(tmp_path / "autopsy-source-deadline") as paper:
            cut = await original_cut(paper, owner)
            repository = LearnTrainingRepository(owner)
            saved = retained(repository, cut=cut)
            source = NativeAutopsySource(
                repository, paper.repo, win_sample_rate=Decimal(1), policy=policy()
            )
            deadline_ns = horizon(owner)
            observed = _expire_during_original_sql(paper, monkeypatch, deadline_ns)
            with pytest.raises(TimeoutError, match=PHYSICAL_DEADLINE):
                await source.prepare(saved.example.example_id, deadline_ns=deadline_ns)
            _assert_original_sql_was_interrupted(paper, owner, observed, deadline_ns)
            assert repository.get_training(saved.example.example_id) == saved
            assert checkpoint_count(owner) == 0
            assert pending_children() == []

    asyncio.run(scenario())
