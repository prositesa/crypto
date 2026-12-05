"""Actual synchronous P14 reads must keep the earliest borrowed SQL horizon.

Fixture reviews, definitions and registrations are controlled DATA on the real
Core Store. They grant no native caller, installed-code or trading authority.
Only supported synchronous reentrance is exercised: async realism always queues
a new owner job, so no donated cross-job read lease is invented for it here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn.runtime.test_memory_learning import reviewed_snapshot
from tests.unit.learn.runtime.test_registered_rules import stored
from tests.unit.paper import rig
from tests.unit.promo.test_strategy_registration import runtime
from trader.store.connection import WriterConnection
from trader.store.errors import StatementRefusedError
from trader.store.repos.learn_memory import LearnMemoryRepository
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from trader.store.connection import Params, Row
    from trader.store.runtime import ExecutionStoreRuntime

__all__ = ["runtime"]

WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
PHYSICAL_READ = (
    "WITH RECURSIVE nested_learning_read(n) AS "
    "(VALUES(1) UNION ALL SELECT n+1 FROM nested_learning_read WHERE n<1000000) "
    "SELECT sum(n) FROM nested_learning_read"
)
type ConsumerName = Literal[
    "memory-capture", "memory-lesson", "memory-sources", "rule-provenance", "registered-rule"
]
type HorizonCase = Literal[
    "child-earlier", "parent-earlier", "equal", "success", "child-then-parent"
]


@dataclass(frozen=True, slots=True)
class Consumer:
    read: Callable[[WriterConnection, int], object]
    query_fragment: str
    expected: object


@dataclass(slots=True)
class Measurement:
    started: bool = False
    inside_sql: bool = False
    completed: bool = False
    progress_checks: int = 0
    parent_checks: int = 0


async def consumer(store: ExecutionStoreRuntime, directory: Path, name: ConsumerName) -> Consumer:
    owner = store.core_writer
    if name in ("memory-capture", "memory-lesson", "memory-sources"):
        with rig(directory / "original-memory-paper") as paper:
            snapshot = await reviewed_snapshot(owner, paper)
        repository = LearnMemoryRepository(owner)
        original_memory = repository.compare_exchange(
            snapshot.snapshot_id,
            0,
            None,
            snapshot.canonical_bytes(),
            deadline_ns=store.clock.monotonic_ns() + WAIT_NS,
        )
        if name == "memory-capture":
            return Consumer(
                lambda _writer, deadline: repository.capture(
                    snapshot.snapshot_id, deadline_ns=deadline
                ),
                "FROM learn_memory_snapshot WHERE snapshot_id=?",
                original_memory,
            )
        if name == "memory-sources":
            assert snapshot.sources
            original_snapshot = snapshot.canonical_bytes()
            return Consumer(
                lambda writer, deadline: repository.sources.memory_sources_pending(
                    writer, original_snapshot, deadline_ns=deadline
                ),
                "FROM training_example WHERE example_id=?",
                None,
            )
        assert len(snapshot.lessons) == 1
        lesson_ref = snapshot.lessons[0].lesson_ref
        lesson = repository.get_lesson(lesson_ref, deadline_ns=store.clock.monotonic_ns() + WAIT_NS)
        assert lesson is not None
        return Consumer(
            lambda _writer, deadline: repository.get_lesson(lesson_ref, deadline_ns=deadline),
            "FROM lesson l JOIN learn_memory_snapshot",
            lesson,
        )
    original_registration = await stored(store)
    if name == "registered-rule":
        expected_registration = await original_registration.reader.resolve(
            version_id=original_registration.receipt.registration.strategy_version_id,
            expected=original_registration.definition,
            deadline_ns=store.clock.monotonic_ns() + WAIT_NS,
        )
        assert expected_registration.binding is not None
        return Consumer(
            lambda writer, deadline: original_registration.reader.resolve_pending(
                writer,
                version_id=original_registration.receipt.registration.strategy_version_id,
                expected=original_registration.definition,
                deadline_ns=deadline,
            ),
            "FROM strategy_version WHERE strategy_version_id=?",
            expected_registration,
        )

    def provenance(writer: WriterConnection, deadline: int) -> object:
        return original_registration.adaptation.rule_version_provenance_pending(
            writer,
            set_id=original_registration.manifest.adapt_set_id,
            rule_id=original_registration.rule.rule_version_id,
            deadline_ns=deadline,
        )

    def read_original(writer: WriterConnection) -> object:
        with writer.transaction():
            return provenance(writer, store.clock.monotonic_ns() + WAIT_NS)

    expected_provenance = owner.call(read_original, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert expected_provenance is not None
    return Consumer(provenance, "FROM learn_adapt_set WHERE adapt_set_id=?", expected_provenance)


def horizons(clock: ManualClock, case: HorizonCase) -> tuple[int, int]:
    first = clock.monotonic_ns() + WAIT_NS
    if case in ("child-earlier", "child-then-parent"):
        return first + WAIT_NS, first
    if case == "parent-earlier":
        return first, first + WAIT_NS
    return first, first


@pytest.mark.parametrize(
    "name",
    ["memory-capture", "memory-lesson", "memory-sources", "rule-provenance", "registered-rule"],
)
@pytest.mark.parametrize(
    "case", ["child-earlier", "parent-earlier", "equal", "success", "child-then-parent"]
)
async def test_actual_learning_read_keeps_nested_horizons_and_restores_the_parent(  # noqa: C901, PLR0915 -- Five causal horizons share one lexical native parent FULL and its cleanup.
    runtime: ExecutionStoreRuntime,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    name: ConsumerName,
    case: HorizonCase,
) -> None:
    selected = await consumer(runtime, tmp_path, name)
    clock = runtime.clock
    assert isinstance(clock, ManualClock)
    parent_horizon, child_horizon = horizons(clock, case)
    parent_failure = TimeoutError("the original parent learning horizon ended")
    measured = Measurement()
    original_query = WriterConnection.query

    def parent_check() -> None:
        measured.parent_checks += 1
        if measured.inside_sql:
            measured.progress_checks += 1
            # First is query's admission check; the next is the real SQLite VM
            # progress callback. Only that callback advances the original clock.
            if measured.progress_checks == 2 and case != "success":
                target = min(parent_horizon, child_horizon)
                clock.advance_ns(target - clock.monotonic_ns())
        if clock.monotonic_ns() >= parent_horizon:
            raise parent_failure

    def measured_query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if not measured.started and selected.query_fragment in sql:
            measured.started = True
            measured.inside_sql = True
            try:
                original_query(writer, PHYSICAL_READ)
                measured.completed = True
            finally:
                measured.inside_sql = False
        # The actual target query and its rows are preserved; the probe never
        # supplies substitute native DATA to the repository.
        return original_query(writer, sql, params)

    def owned_read(writer: WriterConnection) -> None:
        parent_expired = case in ("parent-earlier", "equal", "success", "child-then-parent")
        with writer.transaction():
            exit_failure: TimeoutError | None = None
            try:
                with writer.read_budget(parent_check):
                    token = writer._active_read_budget()
                    assert token is not None
                    observed: TimeoutError | None = None
                    result: object = None
                    try:
                        result = selected.read(writer, child_horizon)
                    except TimeoutError as error:
                        observed = error
                    assert measured.started
                    assert measured.progress_checks >= 2
                    if case == "success":
                        assert observed is None
                        assert measured.completed
                        assert result == selected.expected
                    else:
                        assert observed is not None
                        # A post-query Python timeout is insufficient: old
                        # nullcontext borrowing lets this actual SQL complete.
                        assert not measured.completed
                        if case in ("parent-earlier", "equal"):
                            assert observed is parent_failure
                        else:
                            assert observed is not parent_failure
                    assert writer._active_read_budget() is token
                    if case not in ("parent-earlier", "equal"):
                        before = measured.parent_checks
                        assert writer.query("SELECT 1") == [(1,)]
                        assert measured.parent_checks > before
                        # No rows could be changed even if a faulty child lost
                        # the parent's read-only authorizer.
                        with pytest.raises(StatementRefusedError):
                            writer.execute("DELETE FROM lesson WHERE 0")
                    if case in ("success", "child-then-parent"):
                        clock.advance_ns(parent_horizon - clock.monotonic_ns())
                    if parent_expired:
                        with pytest.raises(TimeoutError) as late:
                            writer.query("SELECT 1")
                        assert late.value is parent_failure
            except TimeoutError as error:
                # The original outer CM checks its own expired horizon on exit.
                exit_failure = error
            assert exit_failure is (parent_failure if parent_expired else None)
            assert writer._active_read_budget() is None
        assert writer.query("SELECT 1") == [(1,)]

    with monkeypatch.context() as patch:
        patch.setattr(WriterConnection, "query", measured_query)
        runtime.core_writer.call(owned_read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
