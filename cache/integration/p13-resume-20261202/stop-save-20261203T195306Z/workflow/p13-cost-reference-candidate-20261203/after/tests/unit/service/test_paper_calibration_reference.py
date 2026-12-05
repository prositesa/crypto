"""Actual Core FULL model-registration custody; no native cost/reference/calibration claim."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.test_calibration_reference import PAYLOAD_BYTES, reference
from tests.unit.learn.runtime.test_calibration_custody import owner
from trader.store.connection import WriterConnection
from trader.store.writer_thread import WriterThread
from trader.sys.service.paper_calibration_reference import (
    PAPER_COST_REFERENCE_V1,
    PaperCalibrationReferences,
)
from trader_domain.calibration_reference import ProspectiveCostReference
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Iterator


# Imported original fixture binds actual Core WriterThread, no fake ACK.
__all__ = ["owner"]
WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


async def bounded[T](operation: Awaitable[T]) -> T:
    async with asyncio.timeout(WAIT_SECONDS):
        return await operation


def horizon(current: WriterThread) -> int:
    return current.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def counts(current: WriterThread) -> tuple[int, int]:
    def read(writer: WriterConnection) -> tuple[int, int]:
        audit = writer.query("SELECT COUNT(*) FROM audit_log WHERE action=?", (PAPER_COST_REFERENCE_V1,))[0][0]
        steps = writer.query("SELECT COUNT(*) FROM exec_step")[0][0]
        assert type(audit) is int and type(steps) is int
        return audit, steps
    return current.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_original_core_full_reference_and_exact_operands_survive_reopen(owner: WriterThread) -> None:
    original = reference()
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    deadline = horizon(owner)
    saved = asyncio.run(bounded(publisher.register_before_dispatch(original, deadline_ns=deadline)))
    assert saved.reference == original and saved.audit_sequence > 0
    assert counts(owner) == (1, 0)  # No calibration step/model activation is claimed.
    settings, clock = owner.settings, owner.clock
    owner.close()
    reopened = WriterThread(settings, clock)
    try:
        reader = PaperCalibrationReferences(reopened, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
        loaded = asyncio.run(bounded(reader.read(original.reference_id, deadline_ns=horizon(reopened))))
        assert loaded == saved
        replay = asyncio.run(bounded(reader.register_before_dispatch(original, deadline_ns=horizon(reopened))))
        assert replay == saved and counts(reopened) == (1, 0)
    finally:
        reopened.close()


def test_changed_duplicate_refuses_without_second_audit_or_step(owner: WriterThread) -> None:
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    original = reference()
    saved = asyncio.run(bounded(publisher.register_before_dispatch(original, deadline_ns=horizon(owner))))
    changed = ProspectiveCostReference.model_validate({**dict(original), "bucket": None}, strict=True)
    with pytest.raises(ValueError, match="changed duplicate"):
        asyncio.run(bounded(publisher.register_before_dispatch(changed, deadline_ns=horizon(owner))))
    assert publisher.receipt == saved and counts(owner) == (1, 0)


def test_completed_same_receipt_is_retained_before_new_clock_check(owner: WriterThread) -> None:
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    original = reference()
    saved = asyncio.run(bounded(publisher.register_before_dispatch(original, deadline_ns=horizon(owner))))
    replay = asyncio.run(bounded(publisher.register_before_dispatch(original, deadline_ns=0)))
    assert replay == saved and counts(owner) == (1, 0)


def hold_original_transaction(
    monkeypatch: pytest.MonkeyPatch, *, before_final_check: bool,
) -> tuple[Event, Event]:
    entered, release = Event(), Event()
    native_transaction = WriterConnection.transaction

    @contextmanager
    def held(writer: WriterConnection, *, check: Callable[[], None] | None = None) -> Iterator[None]:
        with native_transaction(writer, check=check):
            if before_final_check:
                yield
                entered.set()
                assert release.wait(WAIT_SECONDS)
            else:
                entered.set()
                assert release.wait(WAIT_SECONDS)
                yield
    monkeypatch.setattr(WriterConnection, "transaction", held)
    return entered, release


def test_expiry_inside_original_transaction_rolls_back_the_new_data(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch,
) -> None:
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    entered, release = hold_original_transaction(monkeypatch, before_final_check=True)
    deadline = horizon(owner)
    async def scenario() -> None:
        task = asyncio.create_task(publisher.register_before_dispatch(reference(), deadline_ns=deadline))
        try:
            assert await asyncio.to_thread(entered.wait, WAIT_SECONDS)
            assert isinstance(owner.clock, ManualClock)
            owner.clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)
        finally:
            release.set()
        with pytest.raises(TimeoutError):
            await task
    asyncio.run(bounded(scenario()))
    assert publisher.receipt is None and not publisher.pending
    assert counts(owner) == (0, 0)


def test_cancellation_settles_same_full_and_retains_its_ack(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch,
) -> None:
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    entered, release = hold_original_transaction(monkeypatch, before_final_check=False)
    deadline = horizon(owner)
    async def scenario() -> None:
        task = asyncio.create_task(publisher.register_before_dispatch(reference(), deadline_ns=deadline))
        try:
            assert await asyncio.to_thread(entered.wait, WAIT_SECONDS)
            task.cancel()
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
    asyncio.run(bounded(scenario()))
    assert publisher.receipt is not None and not publisher.pending
    assert counts(owner) == (1, 0)


def test_closed_original_owner_cannot_supply_registration_or_read(owner: WriterThread) -> None:
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    owner.close()
    with pytest.raises(RuntimeError):
        asyncio.run(bounded(publisher.read("unit-reference", deadline_ns=horizon(owner))))
    assert publisher.receipt is None
