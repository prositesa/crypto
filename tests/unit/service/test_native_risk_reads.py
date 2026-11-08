"""Actual FULL Store and native publication; fixture consent/market/clock are DATA.

Ported from PR87 (head 9397474c91b3b95b9ce6547ce2c2c3f9c2eaadb5) and repaired after its review:
the read is bounded (a real held publication lock ends at the registered wait), off the event
loop (the core writer's own ReaderThread) and queues nothing on the writer. Stored damage that
needs a dropped append-only trigger restores the trigger's exact SQL, so the schema stays the
same and the read's own checks, not the schema guard, are what refuse it. Tampering with the
newest row is an integrity event (the audit chain names every row); a valid head that names
another digest is UNAVAILABLE without one. A publication whose COMMIT lands after the read's
snapshot began is read from one fresh snapshot inside the same registered wait.
"""

from __future__ import annotations

import asyncio
import hashlib
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Event, Lock, current_thread
from typing import TYPE_CHECKING, Any, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_reservations_handoff import (
    approve,
    clock_config,
    handoff_rig,
    live_world,
)
from tests.unit.store.support import timeout_s
from trader.store import audit_db, core_database_settings
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import ReaderConnection, WriterConnection
from trader.store.reader_thread import ReaderThread
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.admin_composition import compose_admin
from trader.sys.service.admin_reads import StoreAdminReads
from trader.sys.service.native_risk_reads import NativeRiskReads
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.admin_wire import ReadReply, RiskStatusRequest
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import empty_ledger

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from tests.unit.execution.test_reservations_handoff import HandoffRig
    from trader.risk.durable_repository import DurableRiskRepository
    from trader_domain.risk_records import JsonObject
    from trader_domain.risk_state import RiskState

# The product's registered wait (exec.journal.db_timeout_ms) where the wait IS the subject.
PRODUCT_WAIT_MS = 500
# One turn of a test loop that waits for a store thread. Never asyncio.sleep(0): a loop that only
# re-enters select(0) drops and re-takes the GIL on every turn, and each drop wakes a thread that
# waits for the GIL and restarts its switch-interval timer, so it never forces a switch; it gets the
# GIL only when it wins the race against the loop thread. On the router's arm64 cores it almost
# never wins (rsdiag1: the reader took over 5 s from admission to its snapshot, which needs 10 ms
# with the loop idle; a 0.5 ms switch interval changed nothing), on x86 it often does (rsdiag-x86:
# 50 ms). A real timer sleep releases the GIL for the whole tick and still runs the loop.
LOOP_TICK_S = 0.001


def states(reads: NativeRiskReads) -> tuple[RiskState, ...] | None:
    return asyncio.run(reads.states())


def clock_of(rig: HandoffRig) -> ManualClock:
    clock = rig.runtime.clock
    assert type(clock) is ManualClock
    return clock


def risk_message(request_id: str = "risk-read") -> RiskStatusRequest:
    return RiskStatusRequest(v=1, request_id=request_id, verb="risk.status")


async def reader_retired(runtime: ExecutionStoreRuntime) -> None:
    """The admitted reader operation has ended (a timed-out one finishes on its thread)."""
    async with asyncio.timeout(timeout_s()):
        while runtime.core_writer._reader._admission.locked():  # noqa: ASYNC110
            await asyncio.sleep(LOOP_TICK_S)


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


def test_valid_head_that_names_another_digest_is_unavailable_without_an_integrity_event(
    tmp_path: Path,
) -> None:
    """The in-memory owner names an older VALID row (as after an AuditWriteError whose COMMIT
    landed late): the verified newest row does not name the captured digest, so risk.status
    must not show that in-memory state, and nothing was tampered with."""
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        owner = rig.runtime.core_writer
        repository = rig.durable.repository
        rows = owner.call(
            lambda writer: writer.query("SELECT snapshot_sha256 FROM risk_publication ORDER BY seq")
        )
        assert len(rows) >= 2
        older, newest = rows[-2][0], rows[-1][0]
        assert type(older) is str
        seen: list[str] = []
        adapter = StoreAdminReads(
            owner, timeout_ms=rig.runtime.journal_timeout_ms, risk=reads, integrity=seen.append
        )
        with repository._publication:
            assert repository._digest == newest
            repository._digest = older
        try:
            assert states(reads) is None
            assert asyncio.run(adapter.read(risk_message("risk-older"))) is None
        finally:
            with repository._publication:
                repository._digest = newest
        assert seen == []
        assert states(reads) is not None


@pytest.mark.parametrize("case", ["rewrite", "non-ascii", "column-type"])
def test_tampered_newest_row_is_an_integrity_event_not_a_silent_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    with handoff_rig(tmp_path) as rig:
        reads = NativeRiskReads(rig.runtime, rig.durable)
        owner = rig.runtime.core_writer
        assert states(reads) is not None
        ((body,),) = owner.call(
            lambda writer: writer.query(
                "SELECT snapshot_json FROM risk_publication ORDER BY seq DESC LIMIT 1"
            )
        )
        assert type(body) is str
        if case == "column-type":
            # SQLite's STRICT table refuses this type in SQL; it models damage below SQLite.
            original = ReaderConnection.query

            def typed(reader: ReaderConnection, sql: str, params: Any = ()) -> Any:
                rows = original(reader, sql, params)
                if "FROM risk_publication" in sql and rows:
                    head = rows[0]
                    rows = [(*head[:5], str(head[5]), *head[6:])]
                return rows

            monkeypatch.setattr(ReaderConnection, "query", typed)
            refusal = "ADMIN_RISK_PUBLICATION_ROW_CHANGED"
        else:
            digit = next(char for char in body if char.isdigit())
            other = "7" if digit != "7" else "8"
            changed = body.replace(digit, "\u0661" if case == "non-ascii" else other, 1)
            assert changed != body
            # Self-consistent: the stored digest is the hash of the stored (changed) body.
            digest = hashlib.sha256(changed.encode("utf-8")).hexdigest()
            raw_damage(
                rig,
                "risk_publication_no_update",
                "UPDATE risk_publication SET snapshot_json=?,snapshot_sha256=? "
                "WHERE seq=(SELECT MAX(seq) FROM risk_publication)",
                (changed, digest),
            )
            refusal = (
                "ADMIN_RISK_PUBLICATION_BYTES_CHANGED"
                if case == "non-ascii"
                else "ADMIN_RISK_PUBLICATION_AUDIT_CHANGED"
            )
        with pytest.raises(AuditIntegrityError, match=refusal):
            states(reads)
        seen: list[str] = []
        adapter = StoreAdminReads(
            owner, timeout_ms=rig.runtime.journal_timeout_ms, risk=reads, integrity=seen.append
        )
        assert asyncio.run(adapter.read(risk_message("risk-tamper"))) is None
        assert seen == ["risk.status"]


def test_real_read_waits_for_the_held_publication_lock_off_the_core_event_loop(
    tmp_path: Path,
) -> None:
    """The actual NativeRiskReads through StoreAdminReads: while the real publication lock is
    held, the read's lock wait runs on the store reader thread and the loop keeps running.

    The loop turns on ``LOOP_TICK_S`` timer sleeps. Its earlier asyncio.sleep(0) spin starved the
    reader thread of the GIL on the router: the read ended ADMIN_READER_EXPIRED before its reader
    reached the lock with a 500 ms wait (train6c-arm), a 5 s wait (train6c2-arm) and a 5 s wait
    after a warm-up read (rs-warm-arm). That was the test's own loop, not the read path."""
    with handoff_rig(tmp_path) as rig:
        rig.runtime.journal_timeout_ms = PRODUCT_WAIT_MS  # The subject: the registered wait.
        reads = NativeRiskReads(rig.runtime, rig.durable)
        adapter = StoreAdminReads(rig.runtime.core_writer, timeout_ms=PRODUCT_WAIT_MS, risk=reads)
        repository = rig.durable.repository
        inner, waiting = repository._publication, Event()
        waiters: list[str] = []

        def reached() -> None:
            waiters.append(current_thread().name)
            waiting.set()

        async def scenario() -> tuple[object, int]:
            pending = asyncio.create_task(adapter.read(risk_message("risk-held")))
            ticks = 0
            async with asyncio.timeout(timeout_s()):
                while not waiting.is_set():  # noqa: ASYNC110 - the reader reached the lock
                    await asyncio.sleep(LOOP_TICK_S)
                while not pending.done():
                    ticks += 1  # Loop work keeps running during the read's lock wait.
                    await asyncio.sleep(LOOP_TICK_S)
            result = await pending
            return result, ticks

        real = SystemClock()
        repository._publication = SignalingLock(inner, reached)  # type: ignore[assignment]
        try:
            inner.acquire()
            try:
                started = real.monotonic_ns()
                result, ticks = asyncio.run(scenario())
                elapsed_ms = (real.monotonic_ns() - started) // NS_PER_MS
            finally:
                inner.release()
            asyncio.run(reader_retired(rig.runtime))
        finally:
            repository._publication = inner
        assert result is None
        assert ticks > 0
        assert waiters
        assert all(name.startswith("store-reader") for name in waiters)
        assert PRODUCT_WAIT_MS // 2 <= elapsed_ms < timeout_s() * 1000
        assert states(reads) is not None


@pytest.mark.parametrize("late", [False, True], ids=["in-wait", "past-wait"])
def test_publication_committed_after_the_snapshot_began_is_read_from_one_fresh_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, late: bool
) -> None:
    """A real engine publication holds the lock across its COMMIT; the read's first snapshot
    began before that COMMIT landed, so its head is older than the capture. One fresh snapshot,
    begun after the capture, names it. ManualClock moves only in the past-wait case, where the
    fresh snapshot ends after the registered wait and the read is UNAVAILABLE."""
    with handoff_rig(tmp_path) as rig:
        clock = clock_of(rig)
        reads = NativeRiskReads(rig.runtime, rig.durable)
        repository = rig.durable.repository
        wait_ns = rig.runtime.journal_timeout_ms * NS_PER_MS
        inserting, go, waiting = Event(), Event(), Event()
        original_execute = WriterConnection.execute

        def gated(writer: WriterConnection, sql: str, params: Any = ()) -> Any:
            if "INSERT INTO risk_publication" in sql and not inserting.is_set():
                inserting.set()  # The publisher holds the lock; its COMMIT has not landed.
                if not go.wait(timeout_s()):
                    raise TimeoutError("test scheduling release did not arrive")
            return original_execute(writer, sql, params)

        heads: list[int] = []
        original_query = ReaderConnection.query

        def observed(reader: ReaderConnection, sql: str, params: Any = ()) -> Any:
            result = original_query(reader, sql, params)
            if "FROM risk_publication" in sql:
                heads.append(len(result))
                if late:
                    clock.advance_ns(wait_ns * 3 // 4 if len(heads) == 1 else wait_ns // 2)
            return result

        def reached() -> None:
            if current_thread().name.startswith("store-reader"):
                waiting.set()

        monkeypatch.setattr(WriterConnection, "execute", gated)
        monkeypatch.setattr(ReaderConnection, "query", observed)
        inner = repository._publication
        repository._publication = SignalingLock(inner, reached)  # type: ignore[assignment]
        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                publication = pool.submit(approve, rig)
                read = None
                try:
                    assert inserting.wait(timeout_s())
                    read = pool.submit(states, reads)
                    # The read's snapshot has begun; its capture now waits for the lock.
                    assert waiting.wait(timeout_s())
                finally:
                    go.set()
                assert publication.result(timeout=timeout_s())
                assert read is not None
                current = read.result(timeout=timeout_s())
        finally:
            repository._publication = inner
        expected = repository.read(RiskBook.LIVE)
        assert expected is not None
        assert heads == [1, 1]  # The first snapshot's head, then exactly one fresh snapshot.
        assert current == (None if late else expected.states)


def test_real_clock_long_history_risk_status_keeps_the_registered_read_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real SystemClock/SQLite, the actual native publication and AdminApi through
    compose_admin(publication=...) at the registered 500 ms wait, over 20,000 audit rows."""
    world = live_world()
    clock = SystemClock()
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=PRODUCT_WAIT_MS)
    try:
        runtime.open_writer(
            core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
        )
        owner = runtime.core_writer
        durable = DurableRiskPublication(
            owner,
            states=(world.state,),
            ledgers=(empty_ledger(RiskBook.LIVE),),
            clock_config=clock_config(world),
        )

        def seed(writer: WriterConnection) -> None:
            audit = AuditLog(writer, clock)
            with writer.transaction():
                for index in range(20_000):
                    audit.append_pending(
                        "LONG_HISTORY",
                        {"index": index},
                        AuditContext("SYSTEM", "test.long-history"),
                    )

        owner.call(seed, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        expected = durable.repository.read(RiskBook.LIVE)
        assert expected is not None
        before = (
            RiskPublicationRepository(owner).load(),
            owner.call(lambda writer: AuditLog(writer, clock).head()),
        )
        original = audit_db._body
        checked: list[object] = []

        def rows(values: dict[str, object]) -> JsonObject:
            checked.append(values["seq"])
            return original(values)

        monkeypatch.setattr(audit_db, "_body", rows)
        api = compose_admin(runtime, publication=durable)
        assert runtime.journal_timeout_ms == PRODUCT_WAIT_MS
        reply = asyncio.run(api.handle(1002, risk_message("risk-long-history")))
        assert isinstance(reply, ReadReply)
        assert [(dict(row)["scope"], dict(row)["status"]) for row in reply.rows] == [
            (state.scope.kind.value, state.status.value) for state in expected.states
        ]
        assert len(checked) == 1  # One complete anchor body: the verified prefix is reused.
        after = (
            RiskPublicationRepository(owner).load(),
            owner.call(lambda writer: AuditLog(writer, clock).head()),
        )
        assert after == before
    finally:
        runtime.close()
