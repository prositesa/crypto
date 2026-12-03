"""Admission resources on the actual owned Writer, with no shared hooks installed."""

from __future__ import annotations

import asyncio
import threading
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Actual Writer fixture.
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.raw_read_admission import admit_raw_read, raw_read_admission
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock, ManualClock


class DeclaredBudgetError(ValueError):
    """The test caller's typed byte-budget outcome, not an audit failure."""


@dataclass
class Budget:
    limit: int
    used: int = 0
    checks: list[int] = field(default_factory=list)
    charges: list[int] = field(default_factory=list)

    def check(self, byte_count: int) -> None:
        self.checks.append(byte_count)
        if self.used + byte_count > self.limit:
            raise DeclaredBudgetError("declared caller raw-source limit")

    def charge(self, byte_count: int) -> None:
        self.used += byte_count
        self.charges.append(byte_count)


@contextmanager
def read_scope(writer: WriterConnection, clock: Clock) -> Iterator[int]:
    deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

    def check() -> None:
        if clock.monotonic_ns() >= deadline:
            raise TimeoutError("original declared read H expired")

    with writer.read_budget(check):
        yield deadline


def append(owner: WriterThread) -> int:
    return owner.call(
        lambda writer: (
            AuditLog(writer, owner.clock)
            .append(
                "RAW_READ_PRIMITIVE",
                {"original": "actual owned FULL payload"},
                AuditContext("SYSTEM", "raw.read.control"),
            )
            .sequence
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def lengths(writer: WriterConnection, sequence: int) -> tuple[object, ...]:
    return tuple(
        row[0]
        for row in writer.query(
            "SELECT COALESCE(length(CAST(payload_json AS BLOB)),0) FROM audit_log WHERE seq=?",
            (sequence,),
        )
    )


def raw(writer: WriterConnection, sequence: int) -> str:
    rows = writer.query("SELECT payload_json FROM audit_log WHERE seq=?", (sequence,))
    assert len(rows) == 1
    assert type(rows[0][0]) is str
    return rows[0][0]


def never_measure() -> Iterable[object]:
    raise AssertionError("inactive raw scope must not run metadata SQL")


def test_legacy_no_scope_does_not_measure_or_require_a_new_read_lease(owner: WriterThread) -> None:
    owner.call(
        lambda writer: admit_raw_read(writer, never_measure),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def test_actual_payload_is_admitted_and_each_real_repeated_read_is_charged(
    owner: WriterThread,
) -> None:
    sequence = append(owner)

    def scenario(writer: WriterConnection) -> None:
        with read_scope(writer, owner.clock):
            measured = lengths(writer, sequence)
            size = measured[0]
            assert type(size) is int
            budget = Budget(size * 2)
            values: list[str] = []
            with raw_read_admission(writer, budget):
                for _ in range(2):
                    admit_raw_read(writer, lambda: lengths(writer, sequence))
                    values.append(raw(writer, sequence))
                with pytest.raises(DeclaredBudgetError):
                    admit_raw_read(writer, lambda: lengths(writer, sequence))
            assert values[0] == values[1]
            assert budget.used == size * 2
            assert budget.charges == [size, size]
            admit_raw_read(writer, never_measure)

    owner.call(scenario, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_same_counter_reentered_is_charged_once_and_equal_distinct_resources_both_charge(
    owner: WriterThread,
) -> None:
    sequence = append(owner)

    def scenario(writer: WriterConnection) -> None:
        with read_scope(writer, owner.clock):
            size = lengths(writer, sequence)[0]
            assert type(size) is int
            one = Budget(size)
            with raw_read_admission(writer, one), raw_read_admission(writer, one):
                admit_raw_read(writer, lambda: lengths(writer, sequence))
                assert raw(writer, sequence)
            assert one.charges == [size]
            first, second = Budget(size), Budget(size)
            assert first == second
            with raw_read_admission(writer, first), raw_read_admission(writer, second):
                admit_raw_read(writer, lambda: lengths(writer, sequence))
                assert raw(writer, sequence)
            assert first.charges == second.charges == [size]

    owner.call(scenario, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_child_rejection_does_not_debit_parent_and_child_exit_restores_parent(
    owner: WriterThread,
) -> None:
    sequence = append(owner)

    def scenario(writer: WriterConnection) -> None:
        with read_scope(writer, owner.clock):
            size = lengths(writer, sequence)[0]
            assert type(size) is int
            assert size > 0
            parent, child = Budget(size), Budget(size - 1)
            with raw_read_admission(writer, parent):

                def _guarded_read_attempt_4() -> None:
                    with raw_read_admission(writer, child):
                        admit_raw_read(writer, lambda: lengths(writer, sequence))
                        raise AssertionError("denied raw fetch was admitted")

                with pytest.raises(DeclaredBudgetError):
                    _guarded_read_attempt_4()
                assert parent.used == child.used == 0
                assert parent.charges == child.charges == []
                admit_raw_read(writer, lambda: lengths(writer, sequence))
                assert raw(writer, sequence)
            assert parent.charges == [size]
            assert child.charges == []

    owner.call(scenario, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


@pytest.mark.parametrize("invalid", [True, False, -1, None, "4", 1.0])
def test_invalid_metadata_never_charges_a_resource(owner: WriterThread, invalid: object) -> None:
    def scenario(writer: WriterConnection) -> None:
        budget = Budget(100)
        with (
            read_scope(writer, owner.clock),
            raw_read_admission(writer, budget),
            pytest.raises(ValueError, match=r"^RAW_READ_NATIVE_NONNEGATIVE_LENGTH_REQUIRED$"),
        ):
            admit_raw_read(writer, lambda: (3, invalid))
        assert budget.used == 0
        assert budget.charges == []
        admit_raw_read(writer, never_measure)

    owner.call(scenario, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


@pytest.mark.parametrize(
    "marker", [ValueError("declared metadata failure"), asyncio.CancelledError()]
)
def test_metadata_exception_or_cancellation_restores_scope_before_same_writer_is_reused(
    owner: WriterThread,
    marker: BaseException,
) -> None:
    budget = Budget(100)

    def fail() -> Iterable[object]:
        raise marker

    def scenario(writer: WriterConnection) -> None:
        with read_scope(writer, owner.clock):

            def _guarded_read_attempt_3() -> None:
                with raw_read_admission(writer, budget):
                    admit_raw_read(writer, fail)

            with pytest.raises(type(marker)) as caught:
                _guarded_read_attempt_3()
            assert caught.value is marker
            admit_raw_read(writer, never_measure)
        assert budget.used == 0

    owner.call(scenario, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner.call(
        lambda writer: admit_raw_read(writer, never_measure),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def test_original_h_bounds_lazy_metadata_and_no_counter_is_debited_on_expiry(
    owner: WriterThread,
    clock: ManualClock,
) -> None:
    sequence = append(owner)
    budget = Budget(100)

    def scenario(writer: WriterConnection) -> None:
        def _guarded_read_attempt_1() -> None:
            with read_scope(writer, clock) as deadline, raw_read_admission(writer, budget):

                def expire_then_measure() -> Iterable[object]:
                    clock.advance_ns(deadline - clock.monotonic_ns())
                    return lengths(writer, sequence)

                admit_raw_read(writer, expire_then_measure)

        with pytest.raises(TimeoutError):
            _guarded_read_attempt_1()
        assert budget.used == 0
        assert budget.charges == []
        admit_raw_read(writer, never_measure)

    owner.call(scenario, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner.call(
        lambda writer: admit_raw_read(writer, never_measure),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def test_new_resource_scope_requires_the_existing_physical_read_lease(owner: WriterThread) -> None:
    def scenario(writer: WriterConnection) -> None:
        def _guarded_read_attempt_2() -> None:
            with raw_read_admission(writer, Budget(100)):
                raise AssertionError("resource scope admitted without original H lease")

        with pytest.raises(ValueError, match=r"^RAW_READ_ORIGINAL_READ_SCOPE_REQUIRED$"):
            _guarded_read_attempt_2()
        admit_raw_read(writer, never_measure)

    owner.call(scenario, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


async def retained_read(job: asyncio.Task[str], waiting: asyncio.Event) -> str:
    waiting.set()
    try:
        return await asyncio.shield(job)
    except asyncio.CancelledError:
        await asyncio.shield(job)  # Await actual settlement, never a future.done() certificate.
        raise


def test_actual_caller_cancel_settles_same_owned_job_then_restores_worker_context(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        sequence = append(owner)
        loop = asyncio.get_running_loop()
        entered, waiting = asyncio.Event(), asyncio.Event()
        release = threading.Event()
        budget = Budget(1024)

        def operation(writer: WriterConnection) -> str:
            with read_scope(writer, owner.clock), raw_read_admission(writer, budget):
                admit_raw_read(writer, lambda: lengths(writer, sequence))
                value = raw(writer, sequence)
                loop.call_soon_threadsafe(entered.set)
                if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    raise TimeoutError("declared functional raw read was not released")
                return value

        job = asyncio.create_task(owner.run(operation))
        caller: asyncio.Task[str] | None = None
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await entered.wait()
                caller = asyncio.create_task(retained_read(job, waiting))
                await waiting.wait()
                caller.cancel()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await caller
                assert await job
                await owner.run(lambda writer: admit_raw_read(writer, never_measure))
                assert len(budget.charges) == 1
                assert budget.used > 0
        finally:
            release.set()
            await asyncio.shield(job)
            if caller is not None:
                caller.cancel()
                with suppress(asyncio.CancelledError):
                    await caller

    asyncio.run(scenario())
