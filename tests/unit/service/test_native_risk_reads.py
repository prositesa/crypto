"""Actual FULL Store and native publication; fixture consent/market/clock are DATA.

Ported from PR87 (head 9397474c91b3b95b9ce6547ce2c2c3f9c2eaadb5) and repaired after its review:
the read is bounded (a real held publication lock ends at the registered wait), off the event
loop (the core writer's own ReaderThread) and queues nothing on the writer. Stored damage that
needs a dropped append-only trigger restores the trigger's exact SQL, so the schema stays the
same and the read's own checks, not the schema guard, are what refuse it.
"""

from __future__ import annotations

import asyncio
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Event, Lock
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.store.support import timeout_s
from trader.store.audit_db import AuditIntegrityError
from trader.store.connection import ReaderConnection
from trader.store.reader_thread import ReaderThread
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.writer_thread import WriterThread
from trader.sys.service.admin_reads import StoreAdminReads
from trader.sys.service.native_risk_reads import NativeRiskReads
from trader_domain.admin_wire import RiskStatusRequest
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from tests.unit.execution.test_reservations_handoff import HandoffRig
    from trader.risk.durable_repository import DurableRiskRepository
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.risk_wiring import DurableRiskPublication
    from trader_domain.risk_state import RiskState

# The product's registered wait (exec.journal.db_timeout_ms) where the wait IS the subject.
PRODUCT_WAIT_MS = 500


def states(reads: NativeRiskReads) -> tuple[RiskState, ...] | None:
    return asyncio.run(reads.states())


def clock_of(rig: HandoffRig) -> ManualClock:
    clock = rig.runtime.clock
    assert type(clock) is ManualClock
    return clock


def raw_damage(
    rig: HandoffRig, trigger: str, statement: str, params: tuple[object, ...] = ()
) -> None:
    """Damage stored rows through a separate SQLite handle; the trigger SQL is restored."""
    with closing(sqlite3.connect(rig.runtime.core_writer.settings.path, autocommit=True)) as raw:
        (sql,) = raw.execute("SELECT sql FROM sqlite_schema WHERE name=?", (trigger,)).fetchone()
        raw.execute(f"DROP TRIGGER {trigger}")
        raw.execute(statement, params)
        raw.execute(sql)


def test_same_actual_published_states_are_detached_and_read_only(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        source = RiskPublicationRepository(rig.runtime.core_writer)
        before = source.load()
        expected = rig.durable.repository.read(RiskBook.LIVE)
        assert expected is not None
        current = states(reads)
        assert current == expected.states
        assert current is not expected.states
        assert current is not None
        assert current[0] is not expected.states[0]
        assert source.load() == before
        assert states(reads) == current


def test_closing_original_store_makes_captured_reader_unavailable(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        assert states(reads) is not None
        rig.runtime.close()
        assert states(reads) is None


def test_actual_foreign_writer_cannot_supply_service_risk_state(tmp_path: Path) -> None:
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    with handoff_rig(tmp_path / "one") as one, handoff_rig(tmp_path / "two") as two:
        before = RiskPublicationRepository(one.runtime.core_writer).load()
        with pytest.raises(ValueError, match="ADMIN_NATIVE_RISK_OWNER_REQUIRED"):
            NativeRiskReads(one.runtime, two.durable)
        assert RiskPublicationRepository(one.runtime.core_writer).load() == before


def test_replaced_store_writer_refuses_even_an_identical_foreign_financial_head(
    tmp_path: Path,
) -> None:
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    with handoff_rig(tmp_path / "one") as one, handoff_rig(tmp_path / "two") as two:
        reads = NativeRiskReads(one.runtime, one.durable)
        original = one.durable._store.owner  # Corrupt the actual owner binding.
        assert (
            one.durable.repository.financial_digest() == two.durable.repository.financial_digest()
        )
        one.durable._store.owner = two.runtime.core_writer
        try:
            assert states(reads) is None
        finally:
            one.durable._store.owner = original
        assert states(reads) is not None


@pytest.mark.parametrize("foreign", [None, True, object()])
def test_foreign_runtime_or_publication_refused(tmp_path: Path, foreign: object) -> None:
    with handoff_rig(tmp_path) as rig:
        with pytest.raises(ValueError, match="ADMIN_NATIVE_RISK_OWNER_REQUIRED"):
            NativeRiskReads(cast("ExecutionStoreRuntime", foreign), rig.durable)
        with pytest.raises(ValueError, match="ADMIN_NATIVE_RISK_OWNER_REQUIRED"):
            NativeRiskReads(rig.runtime, cast("DurableRiskPublication", foreign))


def test_changed_service_clock_and_replaced_publication_never_show_ready_data(
    tmp_path: Path,
) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        clock = rig.runtime.clock
        rig.runtime.clock = ManualClock(clock.now_utc_ns())
        try:
            assert states(reads) is None
            with pytest.raises(ValueError, match="ADMIN_NATIVE_RISK_OWNER_REQUIRED"):
                NativeRiskReads(rig.runtime, rig.durable)
        finally:
            rig.runtime.clock = clock
        repository = rig.durable.repository
        rig.durable.repository = cast("DurableRiskRepository", object())
        try:
            assert states(reads) is None
        finally:
            rig.durable.repository = repository
        assert states(reads) is not None


def test_actual_financial_head_deletion_refuses_old_ram_snapshot(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        assert states(reads) is not None
        raw_damage(rig, "risk_publication_no_delete", "DELETE FROM risk_publication")
        assert states(reads) is None


def test_stored_head_bytes_damage_is_an_integrity_failure_not_ready_data(
    tmp_path: Path,
) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        assert states(reads) is not None
        owner = rig.runtime.core_writer
        ((body,),) = owner.call(
            lambda writer: writer.query(
                "SELECT snapshot_json FROM risk_publication ORDER BY seq DESC LIMIT 1"
            )
        )
        assert type(body) is str
        digit = next(char for char in body if char.isdigit())
        changed = body.replace(digit, "7" if digit != "7" else "8", 1)
        assert len(changed) == len(body)
        assert changed != body
        raw_damage(
            rig,
            "risk_publication_no_update",
            "UPDATE risk_publication SET snapshot_json=? "
            "WHERE seq=(SELECT MAX(seq) FROM risk_publication)",
            (changed,),
        )
        with pytest.raises(AuditIntegrityError, match="ADMIN_RISK_PUBLICATION_BYTES_CHANGED"):
            states(reads)
        seen: list[str] = []
        adapter = StoreAdminReads(
            owner, timeout_ms=rig.runtime.journal_timeout_ms, risk=reads, integrity=seen.append
        )
        message = RiskStatusRequest(v=1, request_id="risk-tamper", verb="risk.status")
        assert asyncio.run(adapter.read(message)) is None
        assert seen == ["risk.status"]


def test_missing_financial_table_is_translated_inside_store(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        rig.runtime.core_writer.call(lambda writer: writer.execute("DROP TABLE risk_publication"))
        assert states(reads) is None


@pytest.mark.parametrize("changed", [True, 0, -1, None, "500", 501])
def test_wait_kind_or_value_drift_refuses_before_any_store_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, changed: object
) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        original = rig.runtime.journal_timeout_ms

        def unexpected_io(*_args: object, **_kwargs: object) -> object:
            pytest.fail("changed wait reached a Store call")

        rig.runtime.journal_timeout_ms = cast("int", changed)
        try:
            with monkeypatch.context() as patch:
                patch.setattr(WriterThread, "call", unexpected_io)
                patch.setattr(WriterThread, "read_snapshot", unexpected_io)
                assert states(reads) is None
                if type(changed) is not int or changed <= 0:
                    with pytest.raises(ValueError, match="ADMIN_NATIVE_RISK_WAIT_REQUIRED"):
                        NativeRiskReads(rig.runtime, rig.durable)
        finally:
            rig.runtime.journal_timeout_ms = original


def test_held_writer_neither_delays_nor_queues_behind_the_risk_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Old contract (PR87): a held writer made risk.status UNAVAILABLE after queueing reads on
    it. Repaired contract: the read uses the reader snapshot and leaves the writer alone."""
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        owner = rig.runtime.core_writer
        expected = rig.durable.repository.read(RiskBook.LIVE)
        assert expected is not None
        source = RiskPublicationRepository(owner)
        before = source.load()
        entered, release = Event(), Event()
        submitted: list[object] = []
        original_submit = owner._executor.submit

        def hold() -> None:
            entered.set()
            if not release.wait(timeout_s()):
                raise TimeoutError("test scheduling release did not arrive")

        def counted(*args: object, **kwargs: object) -> object:
            submitted.append(args[0])
            return original_submit(*args, **kwargs)  # type: ignore[arg-type]

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(owner.call, lambda _writer: hold())
            try:
                assert entered.wait(timeout_s())
                with monkeypatch.context() as patch:
                    patch.setattr(owner._executor, "submit", counted)
                    assert states(reads) == expected.states
                assert submitted == []  # Nothing queued behind the held writer job.
                assert not future.done()
            finally:
                release.set()
            assert future.result(timeout=timeout_s()) is None
        assert source.load() == before


def test_real_busy_publication_lock_never_outlives_the_registered_read_wait(
    tmp_path: Path,
) -> None:
    with handoff_rig(tmp_path) as rig:
        rig.runtime.journal_timeout_ms = PRODUCT_WAIT_MS  # The subject: the registered wait.
        reads = NativeRiskReads(rig.runtime, rig.durable)
        lock = rig.durable.repository._publication
        real = SystemClock()
        with ThreadPoolExecutor(max_workers=1) as pool:
            lock.acquire()
            try:
                started = real.monotonic_ns()
                future = pool.submit(states, reads)
                # The lock is released only after the read ended: an unbounded wait hangs here.
                assert future.result(timeout=timeout_s()) is None
                elapsed_ms = (real.monotonic_ns() - started) // NS_PER_MS
                assert lock.locked()
            finally:
                lock.release()
        assert PRODUCT_WAIT_MS // 2 <= elapsed_ms < timeout_s() * 1000
        assert states(reads) is not None


class SignalingLock:
    """The real publication lock, observed: a commit path still uses it as before."""

    def __init__(self, inner: Lock, on_acquire: Callable[[], None]) -> None:
        self._inner, self._on_acquire = inner, on_acquire

    def acquire(self, blocking: bool = True, timeout: float = -1) -> bool:
        self._on_acquire()
        return self._inner.acquire(blocking, timeout)

    def release(self) -> None:
        self._inner.release()

    def locked(self) -> bool:
        return self._inner.locked()

    def __enter__(self) -> bool:
        return self.acquire()

    def __exit__(self, *_exc: object) -> None:
        self.release()


def test_released_publication_lock_lets_the_waiting_read_finish(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        repository = rig.durable.repository
        expected = repository.read(RiskBook.LIVE)
        assert expected is not None
        inner, waiting = repository._publication, Event()
        repository._publication = SignalingLock(inner, waiting.set)  # type: ignore[assignment]
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                inner.acquire()
                try:
                    future = pool.submit(states, reads)
                    assert waiting.wait(timeout_s())
                finally:
                    inner.release()
                assert future.result(timeout=timeout_s()) == expected.states
        finally:
            repository._publication = inner


def test_deadline_spent_while_waiting_for_the_lock_is_unavailable(tmp_path: Path) -> None:
    """ManualClock moves only here: the wait for the lock consumed the whole budget."""
    with handoff_rig(tmp_path) as rig:
        clock = clock_of(rig)
        reads = NativeRiskReads(rig.runtime, rig.durable)
        repository = rig.durable.repository
        inner = repository._publication
        budget_ns = rig.runtime.journal_timeout_ms * NS_PER_MS
        repository._publication = SignalingLock(  # type: ignore[assignment]
            inner, lambda: clock.advance_ns(budget_ns)
        )
        try:
            assert states(reads) is None
            assert not inner.locked()  # The bounded capture released the real lock.
        finally:
            repository._publication = inner
        assert states(reads) is not None


def test_deadline_spent_inside_the_snapshot_query_is_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with handoff_rig(tmp_path) as rig:
        clock = clock_of(rig)
        reads = NativeRiskReads(rig.runtime, rig.durable)
        budget_ns = rig.runtime.journal_timeout_ms * NS_PER_MS
        original = ReaderConnection.query

        def late(reader: ReaderConnection, sql: str, params: object = ()) -> object:
            result = original(reader, sql, params)  # type: ignore[arg-type]
            if "FROM risk_publication" in sql:
                clock.advance_ns(budget_ns)
            return result

        monkeypatch.setattr(ReaderConnection, "query", late)
        assert states(reads) is None
        monkeypatch.setattr(ReaderConnection, "query", original)
        assert states(reads) is not None


def test_lock_wait_uses_only_the_remaining_registered_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Three quarters of a 2 s wait are spent before the read reaches the lock, which the
    test holds: the read must give up after the remaining quarter, not a fresh full wait."""
    wait_ms = 2_000
    with handoff_rig(tmp_path) as rig:
        clock = clock_of(rig)
        rig.runtime.journal_timeout_ms = wait_ms
        reads = NativeRiskReads(rig.runtime, rig.durable)
        original = ReaderThread._work

        def spent(self: ReaderThread, operation: object, deadline: int, *rest: object) -> object:
            clock.advance_ns(wait_ms * 3 // 4 * NS_PER_MS)
            # The reader's own deadline is moved back by the same amount: only the risk read's
            # remaining-wait arithmetic is under test, not the generic reader check.
            return original(self, operation, deadline + wait_ms * NS_PER_MS, *rest)  # type: ignore[arg-type]

        monkeypatch.setattr(ReaderThread, "_work", spent)
        lock = rig.durable.repository._publication
        real = SystemClock()
        with ThreadPoolExecutor(max_workers=1) as pool:
            lock.acquire()
            try:
                started = real.monotonic_ns()
                assert pool.submit(states, reads).result(timeout=timeout_s()) is None
                elapsed_ms = (real.monotonic_ns() - started) // NS_PER_MS
            finally:
                lock.release()
        assert wait_ms // 8 <= elapsed_ms < wait_ms * 3 // 4
