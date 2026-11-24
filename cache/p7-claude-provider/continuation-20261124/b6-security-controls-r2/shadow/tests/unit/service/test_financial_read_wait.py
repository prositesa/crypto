"""Blocked real writer witnesses; native DB/business evidence is synthetic DATA.

The 1s watchdog only observes the fixture's existing 500ms DbJournal caller wait.
It is not a new financial deadline. Finally releases/reaps every real worker;
no submitted transaction is cancelled or claimed rolled back by a timeout.
"""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor, wait
from contextlib import contextmanager
from dataclasses import replace
from threading import Event
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.execution.test_native_oms_outcome import (
    NativeFillRig,
    assert_current,
    financial_count,
    partial,
)
from tests.unit.execution.test_native_oms_outcome import (
    native_created_rig as patient_created_rig,
)
from tests.unit.execution.test_native_oms_outcome import (
    native_fill_rig as patient_fill_rig,
)
from tests.unit.execution.test_oms import audit_head, outbox, stored_order
from trader.execution.oms import OMS, OmsConflictError
from trader.store.journal_db import DbJournal
from trader.sys.service.oms_publication import NativeOmsPublication
from trader_domain.exec_machine import LocalAction, LocalEvidence

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread


@contextmanager
def _read_subject(current: NativeFillRig) -> Iterator[NativeFillRig]:
    """Patient native setup is complete; this actual reader's subject is 500ms.

    Build the real OMS with its own original budget capture. No private-field
    seed, shared fixture change, write budget increase or oracle change occurs.
    """
    journal = DbJournal(  # guard-ok: 500ms read is subject
        current.fill.journal.owner, timeout_ms=500
    )
    oms = OMS(journal)
    fill = replace(current.fill, journal=journal, oms=oms)
    yield NativeFillRig(current.risk, fill, NativeOmsPublication(oms, current.risk.durable))


@contextmanager
def native_fill_rig(tmp_path: Path) -> Iterator[NativeFillRig]:
    with patient_fill_rig(tmp_path) as current, _read_subject(current) as subject:
        yield subject


@contextmanager
def native_created_rig(tmp_path: Path) -> Iterator[NativeFillRig]:
    with patient_created_rig(tmp_path) as current, _read_subject(current) as subject:
        yield subject


def blocked_read_must_timeout(owner: WriterThread, operation: Callable[[], object]) -> None:
    entered, release, returned = Event(), Event(), Event()

    def hold(_writer: WriterConnection) -> None:
        entered.set()
        release.wait()

    with ThreadPoolExecutor(max_workers=2) as pool:
        blocker = pool.submit(owner.call, hold)
        reader: Future[object] | None = None
        try:
            assert entered.wait(1)
            reader = pool.submit(operation)
            reader.add_done_callback(lambda _done: returned.set())
            assert returned.wait(1)  # Old unbounded call fails here while the writer is still held.
            assert reader.done()
            assert not release.is_set()
            with pytest.raises(TimeoutError):
                reader.result()
        finally:
            release.set()
            futures = [cast("Future[object]", blocker)]  # Read-only observation of its None result.
            if reader is not None:
                futures.append(reader)
            _, pending = wait(futures, timeout=1)
            assert not pending
            assert blocker.exception() is None
            if reader is not None:
                reader.exception()  # Retrieve either the expected timeout or old baseline result.


def test_existing_oms_prepare_cannot_wait_forever_on_real_blocked_writer(tmp_path: Path) -> None:
    """Test-first selector works against unchanged original source, with no new API."""
    with native_fill_rig(tmp_path) as current:
        assert current.fill.journal.timeout_ms == 500
        previous = stored_order(current.fill), audit_head(current.fill), outbox(current.fill)
        snapshot = current.risk.durable.repository.financial_snapshot()
        evidence = partial(current)
        try:
            blocked_read_must_timeout(
                current.fill.journal.owner,
                lambda: current.fill.oms.prepare_fill(
                    current.fill.dispatch.key, current.fill.order, evidence
                ),
            )
        finally:
            assert (
                stored_order(current.fill),
                audit_head(current.fill),
                outbox(current.fill),
            ) == previous
            assert current.risk.durable.repository.financial_snapshot() == snapshot
            assert_current(current)


@pytest.mark.parametrize("kind", ["outcome", "head", "load"])
def test_explicit_read_only_waits_return_without_publication_or_row_effects(
    tmp_path: Path, kind: str
) -> None:
    with native_created_rig(tmp_path) as current:
        owner, repo = current.fill.journal.owner, current.risk.durable._store
        budget = current.fill.journal.timeout_ms
        assert budget == 500
        previous = stored_order(current.fill), audit_head(current.fill), outbox(current.fill)
        snapshot = current.risk.durable.repository.financial_snapshot()
        count = financial_count(current)

        def operation() -> object:
            if kind == "outcome":
                return current.fill.oms.prepare_order_outcome(
                    current.fill.dispatch.key,
                    current.fill.order,
                    LocalEvidence(LocalAction.NOT_SENT, 11_000_000_000),
                )
            if kind == "head":
                return repo.head_digest(wait_timeout_ms=budget)
            return repo.load(wait_timeout_ms=budget)

        blocked_read_must_timeout(owner, operation)
        assert (
            stored_order(current.fill),
            audit_head(current.fill),
            outbox(current.fill),
        ) == previous
        assert current.risk.durable.repository.financial_snapshot() == snapshot
        assert financial_count(current) == count
        assert_current(current)


@pytest.mark.parametrize("bad", [True, 0, -1, "500"])
def test_read_budget_is_native_positive_and_never_a_default_or_boolean(
    tmp_path: Path, bad: object
) -> None:
    with native_fill_rig(tmp_path) as current:
        repo = current.risk.durable._store
        previous = stored_order(current.fill), audit_head(current.fill), outbox(current.fill)
        with pytest.raises(ValueError, match="native positive"):
            repo.head_digest(wait_timeout_ms=cast("int", bad))
        with pytest.raises(ValueError, match="native positive"):
            current.fill.oms.verify_native_owner(wait_timeout_ms=cast("int", bad))
        assert (
            stored_order(current.fill),
            audit_head(current.fill),
            outbox(current.fill),
        ) == previous
        assert_current(current)


def test_bounded_reads_match_legacy_and_zero_argument_native_fences_still_publish(
    tmp_path: Path,
) -> None:
    with native_fill_rig(tmp_path) as current:
        repo = current.risk.durable._store
        budget = current.fill.journal.timeout_ms
        assert repo.head_digest(wait_timeout_ms=budget) == repo.head_digest()
        assert repo.load(wait_timeout_ms=budget) == repo.load()
        binding = current.risk.durable.repository._store
        assert binding.head() == repo.head_digest()
        count = financial_count(current)
        result = current.publisher.fill(
            current.fill.dispatch.key, current.fill.order, partial(current)
        )
        assert financial_count(current) == count + 1
        assert repo.head_digest(wait_timeout_ms=budget) == binding.head()
        assert current.publisher.fill(
            current.fill.dispatch.key, result.order, partial(current)
        ).duplicate
        assert financial_count(current) == count + 1
        assert_current(current)


@pytest.mark.parametrize("drift", [None, 5000])
def test_prepare_refuses_journal_wait_drift_before_real_held_writer_io(
    tmp_path: Path, drift: int | None
) -> None:
    with native_fill_rig(tmp_path) as current:
        journal, oms = current.fill.journal, current.fill.oms
        original = journal.timeout_ms
        assert original == 500
        evidence = partial(current)
        previous = stored_order(current.fill), audit_head(current.fill), outbox(current.fill)
        snapshot = current.risk.durable.repository.financial_snapshot()
        entered, release, returned = Event(), Event(), Event()

        def hold(_writer: WriterConnection) -> None:
            entered.set()
            release.wait()

        with ThreadPoolExecutor(max_workers=2) as pool:
            blocker = pool.submit(journal.owner.call, hold)
            reader: Future[object] | None = None
            try:
                assert entered.wait(1)
                journal.timeout_ms = cast("int", drift)  # Negative public mutable-field DATA.

                def prepare() -> object:
                    return oms.prepare_fill(current.fill.dispatch.key, current.fill.order, evidence)

                reader = pool.submit(prepare)
                reader.add_done_callback(lambda _done: returned.set())
                assert returned.wait(1)
                assert reader.done()
                assert not release.is_set()
                with pytest.raises(OmsConflictError, match="OMS_READ_WAIT_CHANGED"):
                    reader.result()
            finally:
                journal.timeout_ms = original
                release.set()
                futures = [cast("Future[object]", blocker)]
                if reader is not None:
                    futures.append(reader)
                _, pending = wait(futures, timeout=1)
                assert not pending
                assert blocker.exception() is None
                if reader is not None:
                    reader.exception()
                assert (
                    stored_order(current.fill),
                    audit_head(current.fill),
                    outbox(current.fill),
                ) == previous
                assert current.risk.durable.repository.financial_snapshot() == snapshot
                assert_current(current)


def test_constructor_budget_capture_does_not_add_zero_argument_write_fence_value_checks(
    tmp_path: Path,
) -> None:
    with native_fill_rig(tmp_path) as current:
        journal, oms = current.fill.journal, current.fill.oms
        original = journal.timeout_ms
        captured = oms._read_timeout_ms
        assert captured == original == 500
        previous = stored_order(current.fill), audit_head(current.fill), outbox(current.fill)
        try:
            for invalid in (None, True):
                journal.timeout_ms = cast("int", invalid)
                with pytest.raises(ValueError, match="native positive"):
                    OMS(journal)
            journal.timeout_ms = cast("int", None)
            oms._read_timeout_ms = cast("int", None)  # Negative private-field DATA.
            oms.verify_native_owner()  # Zeroarg fences do not inspect budgets.
        finally:
            journal.timeout_ms = original
            oms._read_timeout_ms = captured
        assert (
            stored_order(current.fill),
            audit_head(current.fill),
            outbox(current.fill),
        ) == previous
        count = financial_count(current)
        result = current.publisher.fill(
            current.fill.dispatch.key, current.fill.order, partial(current)
        )
        assert not result.duplicate
        assert financial_count(current) == count + 1
        assert_current(current)


@pytest.mark.parametrize("kind", ["fill", "outcome"])
def test_native_publication_reaches_bounded_prepare_before_any_commit_fence(
    tmp_path: Path, kind: str
) -> None:
    fixture = native_fill_rig if kind == "fill" else native_created_rig
    with fixture(tmp_path) as current:
        assert current.fill.journal.timeout_ms == 500
        previous = stored_order(current.fill), audit_head(current.fill), outbox(current.fill)
        financial = current.risk.durable.repository.financial_snapshot()

        def publish() -> object:
            if kind == "fill":
                return current.publisher.fill(
                    current.fill.dispatch.key, current.fill.order, partial(current)
                )
            return current.publisher.outcome(
                current.fill.dispatch.key,
                current.fill.order,
                LocalEvidence(LocalAction.NOT_SENT, 0),
            )

        try:
            blocked_read_must_timeout(current.fill.journal.owner, publish)
        finally:
            assert (
                stored_order(current.fill),
                audit_head(current.fill),
                outbox(current.fill),
            ) == previous
            assert current.risk.durable.repository.financial_snapshot() == financial
            assert_current(current)
