"""Actual Core FULL model-registration custody; no native cost/reference/calibration claim."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.test_calibration_reference import (
    DECISION_NS,
    PAYLOAD_BYTES,
    reference,
    result_data,
)
from tests.unit.learn.runtime.test_calibration_custody import owner
from trader.store.connection import WriterConnection
from trader.store.writer_thread import WriterThread
from trader.sys.service.paper_calibration_reference import (
    PAPER_COST_REFERENCE_V1,
    PaperCalibrationReferences,
)
from trader_domain.calibration_reference import (
    CalibrationSourceCut,
    CostReferenceReason,
    ProspectiveCostReference,
    join_cost_reference,
    prepare_cost_reference,
)
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.paper_ports import PaperSaved, PaperTransition
from trader_domain.paper_results import PaperResultBatch, PaperResultQuality

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Iterator

    from trader.store.connection import Params, Row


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
        audit = writer.query(
            "SELECT COUNT(*) FROM audit_log WHERE action=?", (PAPER_COST_REFERENCE_V1,)
        )[0][0]
        steps = writer.query("SELECT COUNT(*) FROM exec_step")[0][0]
        assert type(audit) is int
        assert type(steps) is int
        return audit, steps

    return current.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_original_core_full_reference_and_exact_operands_survive_reopen(
    owner: WriterThread,
) -> None:
    original = reference()
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    deadline = horizon(owner)
    saved = asyncio.run(bounded(publisher.register_before_dispatch(original, deadline_ns=deadline)))
    assert saved.reference == original
    assert saved.audit_sequence > 0
    assert counts(owner) == (1, 0)  # No calibration step/model activation is claimed.
    settings, clock = owner.settings, owner.clock
    owner.close()
    reopened = WriterThread(settings, clock)
    try:
        reader = PaperCalibrationReferences(reopened, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
        loaded = asyncio.run(
            bounded(reader.read(original.reference_id, deadline_ns=horizon(reopened)))
        )
        assert loaded == saved
        replay = asyncio.run(
            bounded(reader.register_before_dispatch(original, deadline_ns=horizon(reopened)))
        )
        assert replay == saved
        assert counts(reopened) == (1, 0)
    finally:
        reopened.close()


def test_changed_duplicate_refuses_without_second_audit_or_step(owner: WriterThread) -> None:
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    original = reference()
    saved = asyncio.run(
        bounded(publisher.register_before_dispatch(original, deadline_ns=horizon(owner)))
    )
    changed = ProspectiveCostReference.model_validate(
        {**dict(original), "bucket": None}, strict=True
    )
    with pytest.raises(ValueError, match="changed duplicate"):
        asyncio.run(
            bounded(publisher.register_before_dispatch(changed, deadline_ns=horizon(owner)))
        )
    assert publisher.receipt == saved
    assert counts(owner) == (1, 0)


def test_completed_same_receipt_is_retained_before_new_clock_check(owner: WriterThread) -> None:
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    original = reference()
    saved = asyncio.run(
        bounded(publisher.register_before_dispatch(original, deadline_ns=horizon(owner)))
    )
    replay = asyncio.run(bounded(publisher.register_before_dispatch(original, deadline_ns=0)))
    assert replay == saved
    assert counts(owner) == (1, 0)


def hold_original_transaction(
    monkeypatch: pytest.MonkeyPatch,
    *,
    before_final_check: bool,
) -> tuple[Event, Event]:
    entered, release = Event(), Event()
    native_transaction = WriterConnection.transaction

    @contextmanager
    def held(
        writer: WriterConnection, *, check: Callable[[], None] | None = None
    ) -> Iterator[None]:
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
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    entered, release = hold_original_transaction(monkeypatch, before_final_check=True)
    deadline = horizon(owner)

    async def scenario() -> None:
        task = asyncio.create_task(
            publisher.register_before_dispatch(reference(), deadline_ns=deadline)
        )
        try:
            assert await asyncio.to_thread(entered.wait, WAIT_SECONDS)
            assert isinstance(owner.clock, ManualClock)
            owner.clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)
        finally:
            release.set()
        with pytest.raises(TimeoutError):
            await task

    asyncio.run(bounded(scenario()))
    assert publisher.receipt is None
    assert not publisher.pending
    assert counts(owner) == (0, 0)


def test_cancellation_settles_same_full_and_retains_its_ack(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    entered, release = hold_original_transaction(monkeypatch, before_final_check=False)
    deadline = horizon(owner)

    async def scenario() -> None:
        task = asyncio.create_task(
            publisher.register_before_dispatch(reference(), deadline_ns=deadline)
        )
        try:
            assert await asyncio.to_thread(entered.wait, WAIT_SECONDS)
            task.cancel("register-original-cancellation")
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError) as caught:
            await task
        assert caught.value.args == ("register-original-cancellation",)

    asyncio.run(bounded(scenario()))
    assert publisher.receipt is not None
    assert not publisher.pending
    assert counts(owner) == (1, 0)


def test_closed_original_owner_cannot_supply_registration_or_read(owner: WriterThread) -> None:
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    owner.close()
    with pytest.raises(RuntimeError):
        asyncio.run(bounded(publisher.read("unit-reference", deadline_ns=horizon(owner))))
    assert publisher.receipt is None


def expire_after_original_worker_result(monkeypatch: pytest.MonkeyPatch) -> None:
    native_run = WriterThread.run

    async def late[T](current: WriterThread, operation: Callable[[WriterConnection], T]) -> T:
        result = await native_run(current, operation)
        assert isinstance(current.clock, ManualClock)
        current.clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)
        return result

    monkeypatch.setattr(WriterThread, "run", late)


def test_read_rechecks_same_h_after_original_worker_completion_and_retains_value(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    original = reference()
    saved = asyncio.run(
        bounded(publisher.register_before_dispatch(original, deadline_ns=horizon(owner)))
    )
    expire_after_original_worker_result(monkeypatch)
    operation = publisher.read(original.reference_id, deadline_ns=horizon(owner))
    with pytest.raises(TimeoutError) as caught:
        asyncio.run(bounded(operation.run()))
    assert operation.completed
    assert operation.result == saved
    assert operation.error is caught.value
    assert not operation.pending
    assert publisher.receipt is saved  # A read never replaces the actual FULL ACK slot.


def test_late_full_ack_is_installed_without_read_style_deadline_veto(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    expire_after_original_worker_result(monkeypatch)
    deadline = horizon(owner)
    saved = asyncio.run(
        bounded(publisher.register_before_dispatch(reference(), deadline_ns=deadline))
    )
    assert owner.clock.monotonic_ns() >= deadline
    assert publisher.receipt is saved
    assert counts(owner) == (1, 0)


def hold_original_read(monkeypatch: pytest.MonkeyPatch) -> tuple[Event, Event]:
    entered, release = Event(), Event()
    native_query = WriterConnection.query

    def held(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        result = native_query(writer, sql, params)
        if sql.startswith("SELECT seq,payload_json,payload_hash,actor FROM audit_log"):
            entered.set()
            assert release.wait(WAIT_SECONDS)
        return result

    monkeypatch.setattr(WriterConnection, "query", held)
    return entered, release


@pytest.mark.parametrize("expire_after_read", [False, True])
def test_read_cancellation_preserves_original_object_args_and_completed_value(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
    expire_after_read: bool,
) -> None:
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    original = reference()
    saved = asyncio.run(
        bounded(publisher.register_before_dispatch(original, deadline_ns=horizon(owner)))
    )
    entered, release = hold_original_read(monkeypatch)
    if expire_after_read:
        expire_after_original_worker_result(monkeypatch)
    native_shield = asyncio.shield
    interruptions: list[asyncio.CancelledError] = []

    async def observe_interruption[T](task: asyncio.Task[T]) -> T:
        try:
            return await native_shield(task)
        except asyncio.CancelledError as error:
            interruptions.append(error)
            raise

    monkeypatch.setattr(asyncio, "shield", observe_interruption)
    operation = publisher.read(original.reference_id, deadline_ns=horizon(owner))

    async def scenario() -> None:
        task = asyncio.create_task(operation.run())
        try:
            assert await asyncio.to_thread(entered.wait, WAIT_SECONDS)
            task.cancel("read-original-cancellation")
        finally:
            release.set()
        error: BaseException
        if expire_after_read:
            with pytest.raises(BaseExceptionGroup) as caught_group:
                await task
            error = caught_group.value
            assert len(error.exceptions) == 2
            assert error.exceptions[0] is interruptions[0]
            assert isinstance(error.exceptions[1], TimeoutError)
        else:
            with pytest.raises(asyncio.CancelledError) as caught_cancel:
                await task
            error = caught_cancel.value
            assert error is interruptions[0]
        assert interruptions[0].args == ("read-original-cancellation",)
        assert operation.error is error
        assert operation.completed
        assert operation.result == saved
        assert not operation.pending
        assert publisher.receipt is saved

    asyncio.run(bounded(scenario()))


def test_actual_core_preserves_exchange_label_without_cross_domain_pit_comparison(
    owner: WriterThread,
) -> None:
    original = reference()
    assert original.source_cut is not None
    cut = CalibrationSourceCut.model_validate(
        {**dict(original.source_cut), "exchange_ns": DECISION_NS + 1_000_000_000}
    )
    model = prepare_cost_reference(
        original.reference_id,
        original.intent,
        original.dispatch,
        original.inputs,
        source_cut=cut,
        bucket=original.bucket,
    )
    assert model.reasons == ()
    assert model.estimate is not None
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    saved = asyncio.run(
        bounded(publisher.register_before_dispatch(model, deadline_ns=horizon(owner)))
    )
    operation = publisher.read(model.reference_id, deadline_ns=horizon(owner))
    loaded = asyncio.run(bounded(operation.run()))
    assert operation.completed
    assert operation.error is None
    assert loaded == saved
    assert loaded is not None
    assert loaded.reference.source_cut == cut
    assert counts(owner) == (1, 0)


def test_stored_reference_does_not_borrow_complete_quality_from_a_later_window(
    owner: WriterThread,
) -> None:
    publisher = PaperCalibrationReferences(owner, actor="P13", max_payload_bytes=PAYLOAD_BYTES)
    saved = asyncio.run(
        bounded(publisher.register_before_dispatch(reference(), deadline_ns=horizon(owner)))
    )
    result = result_data(saved.reference)
    assert join_cost_reference(saved.reference, result, fill_index=0).fill is not None
    later_transition = PaperTransition.model_validate(
        {**dict(result.saved.transition), "utc_ns": DECISION_NS + 3}, strict=True
    )
    later_saved = PaperSaved.model_validate(
        {**dict(result.saved), "transition": later_transition}, strict=True
    )
    later = PaperResultBatch(
        saved=later_saved,
        from_utc_ns=DECISION_NS + 2,
        through_utc_ns=DECISION_NS + 3,
        coverage_complete=True,
        quality=PaperResultQuality.COMPLETE,
    )
    joined = join_cost_reference(saved.reference, later, fill_index=0)
    assert joined.fill is None
    assert joined.fill_audit is None
    assert CostReferenceReason.FILL_OUTSIDE_QUALITY_WINDOW in joined.reasons
    assert counts(owner) == (1, 0)
