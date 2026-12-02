"""Actual FULL Store claim/result/restart controls; no exchange or HUMAN acceptance."""

import asyncio
import hashlib
import json
from collections.abc import Callable, Iterator
from concurrent.futures import Future
from pathlib import Path
from threading import Event
from typing import Final

import pytest

import trader.store.migrate as migration_module
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.manual.test_manual_order import (
    AT_UTC_NS,
    OTHER_REQUEST_ID,
    _context,
    _form,
)
from tests.unit.risk.input_support import make_spec
from tests.unit.risk.support import make_limits
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.base import RepositoryConflictError, RepositoryError
from trader.store.repos.manual_requests import (
    ManualRateRefusedError,
    ManualRequestActor,
    ManualRequestRecord,
    ManualRequestRepository,
    ManualRequestState,
)
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.manual_order import ManualOrderForm, MappedManualOrder, map_form_to_intent

DEVICE: Final = "a" * 64
OTHER_DEVICE: Final = "b" * 64
MAX_PER_MIN: Final = 20


def actor(
    form: ManualOrderForm | None = None,
    *,
    device: str = DEVICE,
    verb: str = "orders.manual.submit",
) -> ManualRequestActor:
    """Explicit synthetic native-request metadata; never HUMAN/session acceptance."""
    body = json.dumps(_form() if form is None else form.model_dump(mode="json")).encode("utf-8")
    return ManualRequestActor.model_validate(
        {
            "peer_uid": 1002,
            "device_digest": device,
            "verb": verb,
            "body_sha256": hashlib.sha256(body).hexdigest(),
        }
    )


def outcome(record: ManualRequestRecord, status: str) -> bytes:
    return canonical_bytes(
        {"request_id": record.request_id, "intent_id": record.intent.intent_id, "status": status}
    )


@pytest.fixture
def manual_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    """Disclosed unit-only registration; production registration remains the P6 proposal."""
    current = migration_module._MIGRATIONS["core.db"]
    monkeypatch.setitem(
        migration_module._MIGRATIONS,
        "core.db",
        (*current, (10, "0010_manual_requests.sql")),
    )


@pytest.fixture
def manual_owner(tmp_path: Path, manual_schema: None) -> Iterator[WriterThread]:
    del manual_schema
    owner = WriterThread(
        core_database_settings(tmp_path, busy_timeout_ms=500), ManualClock(AT_UTC_NS)
    )
    try:
        yield owner
    finally:
        owner.close()


def mapped(form: ManualOrderForm) -> MappedManualOrder:
    result = map_form_to_intent(form, make_spec(), make_limits(), context=_context())
    assert isinstance(result, MappedManualOrder)
    return result


@pytest.mark.asyncio
async def test_concurrent_same_uuid_has_one_committed_claim(manual_owner: WriterThread) -> None:
    repository = ManualRequestRepository(manual_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    form = ManualOrderForm.model_validate(_form())
    mapping = mapped(form)
    deadline = manual_owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    claims = await asyncio.gather(
        *(
            repository.claim(
                form,
                _context(),
                mapping,
                actor=actor(form),
                deadline_ns=deadline,
                max_per_min=MAX_PER_MIN,
            )
            for _ in range(8)
        )
    )
    assert sum(claim.acquired for claim in claims) == 1
    assert len({claim.record.request_sha256 for claim in claims}) == 1
    assert manual_owner.call(
        lambda writer: writer.query("SELECT COUNT(*) FROM manual_request")
    ) == [(1,)]
    assert manual_owner.call(
        lambda writer: writer.query(
            "SELECT COUNT(*) FROM audit_log WHERE action='MANUAL_REQUEST_STARTED'"
        )
    ) == [(1,)]


@pytest.mark.asyncio
async def test_content_or_device_reuse_conflicts_without_second_claim(
    manual_owner: WriterThread,
) -> None:
    repository = ManualRequestRepository(manual_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    form = ManualOrderForm.model_validate(_form())
    await repository.claim(
        form, _context(), mapped(form), actor=actor(form), deadline_ns=1, max_per_min=MAX_PER_MIN
    )
    changed = ManualOrderForm.model_validate(_form(price="126.0"))
    for request, device in ((changed, DEVICE), (form, OTHER_DEVICE)):
        with pytest.raises(RepositoryConflictError, match="MANUAL_UUID_ALREADY_BOUND"):
            await repository.lookup(request, actor=actor(request, device=device))
    retained = await repository.lookup(form, actor=actor(form))
    assert retained is not None
    assert retained.deadline_mono_ns == 1
    assert retained.form == form


@pytest.mark.asyncio
async def test_original_context_and_completed_result_survive_writer_restart(
    manual_owner: WriterThread,
) -> None:
    repository = ManualRequestRepository(manual_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    form = ManualOrderForm.model_validate(_form())
    first = await repository.claim(
        form, _context(), mapped(form), actor=actor(form), deadline_ns=1, max_per_min=MAX_PER_MIN
    )
    result = outcome(first.record, "REFUSED")
    await repository.finish(first.record, result, state=ManualRequestState.COMPLETE)
    await asyncio.to_thread(manual_owner.close)
    reopened = await asyncio.to_thread(WriterThread, manual_owner.settings, manual_owner.clock)
    try:
        after = await ManualRequestRepository(
            reopened, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        ).lookup(form, actor=actor(form))
        assert after is not None
        assert after.result == result
        assert after.state is ManualRequestState.COMPLETE
        assert after.context == first.record.context
        assert after.intent == first.record.intent
        assert after.deadline_mono_ns == 1
        assert reopened.call(lambda writer: AuditLog(writer, reopened.clock).verify().sequence) == 2
    finally:
        await asyncio.to_thread(reopened.close)


@pytest.mark.asyncio
async def test_started_request_is_not_reclaimed_or_given_a_new_context(
    manual_owner: WriterThread,
) -> None:
    repository = ManualRequestRepository(manual_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    form = ManualOrderForm.model_validate(_form())
    first = await repository.claim(
        form, _context(), mapped(form), actor=actor(form), deadline_ns=1, max_per_min=MAX_PER_MIN
    )
    later_context = _context(created_utc_ns=AT_UTC_NS + 1)
    later = map_form_to_intent(form, make_spec(), make_limits(), context=later_context)
    assert isinstance(later, MappedManualOrder)
    replay = await repository.claim(
        form, later_context, later, actor=actor(form), deadline_ns=100, max_per_min=MAX_PER_MIN
    )
    assert replay.acquired is False
    assert replay.record == first.record
    assert replay.record.result is None
    assert replay.record.state is ManualRequestState.STARTED


@pytest.mark.asyncio
async def test_terminal_outcome_is_retained_and_cannot_be_overwritten(
    manual_owner: WriterThread,
) -> None:
    repository = ManualRequestRepository(manual_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    form = ManualOrderForm.model_validate(_form())
    first = await repository.claim(
        form, _context(), mapped(form), actor=actor(form), deadline_ns=1, max_per_min=MAX_PER_MIN
    )
    result = outcome(first.record, "UNKNOWN_OUTCOME")
    retained = await repository.finish(first.record, result, state=ManualRequestState.UNKNOWN)
    assert (
        await repository.finish(first.record, result, state=ManualRequestState.UNKNOWN) == retained
    )
    with pytest.raises(RepositoryConflictError, match="MANUAL_RESULT_ALREADY_RETAINED"):
        await repository.finish(
            first.record, outcome(first.record, "FILLED"), state=ManualRequestState.COMPLETE
        )


@pytest.mark.asyncio
async def test_new_uuid_rate_cap_does_not_charge_replays(manual_owner: WriterThread) -> None:
    repository = ManualRequestRepository(manual_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    form = ManualOrderForm.model_validate(_form())
    await repository.claim(
        form, _context(), mapped(form), actor=actor(form), deadline_ns=1, max_per_min=1
    )
    replay = await repository.claim(
        form, _context(), mapped(form), actor=actor(form), deadline_ns=1, max_per_min=1
    )
    assert replay.acquired is False
    another = ManualOrderForm.model_validate(_form(request_id=OTHER_REQUEST_ID))
    with pytest.raises(ManualRateRefusedError, match="MANUAL_RATE_CAPPED"):
        await repository.claim(
            another, _context(), mapped(another), actor=actor(another), deadline_ns=1, max_per_min=1
        )
    assert manual_owner.call(
        lambda writer: writer.query("SELECT COUNT(*) FROM manual_request")
    ) == [(1,)]


@pytest.mark.asyncio
async def test_wrong_result_identity_cannot_become_a_terminal_request(
    manual_owner: WriterThread,
) -> None:
    repository = ManualRequestRepository(manual_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    form = ManualOrderForm.model_validate(_form())
    claimed = await repository.claim(
        form, _context(), mapped(form), actor=actor(form), deadline_ns=1, max_per_min=MAX_PER_MIN
    )
    wrong = canonical_bytes(
        {
            "request_id": OTHER_REQUEST_ID,
            "intent_id": claimed.record.intent.intent_id,
            "status": "RECORDED",
        }
    )
    with pytest.raises(RepositoryError, match="MANUAL_RESULT_BINDING_REQUIRED"):
        await repository.finish(claimed.record, wrong, state=ManualRequestState.COMPLETE)
    retained = await repository.lookup(form, actor=actor(form))
    assert retained is not None
    assert retained.state is ManualRequestState.STARTED
    assert retained.result is None


@pytest.mark.asyncio
async def test_audit_records_supplied_observed_native_uid_without_human_default(
    manual_owner: WriterThread,
) -> None:
    repository = ManualRequestRepository(manual_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    form = ManualOrderForm.model_validate(_form())
    native = ManualRequestActor.model_validate({**actor(form).model_dump(), "peer_uid": 0})
    await repository.claim(
        form, _context(), mapped(form), actor=native, deadline_ns=1, max_per_min=MAX_PER_MIN
    )
    assert manual_owner.call(
        lambda writer: writer.query(
            "SELECT actor FROM audit_log WHERE action='MANUAL_REQUEST_STARTED'"
        )
    ) == [("uid-0",)]


@pytest.mark.asyncio
async def test_cancellation_joins_the_original_queued_claim_and_retains_its_late_commit(
    manual_owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Observe the original queue admission; no operation, result or authority is replaced."""
    repository = ManualRequestRepository(manual_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    form = ManualOrderForm.model_validate(_form())
    entered, release, queued = Event(), Event(), Event()
    wait_s = FUNCTIONAL_JOURNAL_WAIT_MS / 1000

    def blocked(writer: WriterConnection) -> None:
        assert writer.query("SELECT 1") == [(1,)]
        entered.set()
        if not release.wait(wait_s):
            raise TimeoutError("synthetic queue barrier did not retire")

    blocker = asyncio.create_task(manual_owner.run(blocked))
    claim_task: asyncio.Task[object] | None = None
    try:
        assert await asyncio.to_thread(entered.wait, wait_s)
        original_submit = manual_owner._submit_work

        def observe_admission[T](operation: Callable[[WriterConnection], T]) -> Future[T]:
            future = original_submit(operation)
            queued.set()
            return future

        monkeypatch.setattr(manual_owner, "_submit_work", observe_admission)
        claim_task = asyncio.create_task(
            repository.claim(
                form,
                _context(),
                mapped(form),
                actor=actor(form),
                deadline_ns=1,
                max_per_min=MAX_PER_MIN,
            )
        )
        assert await asyncio.to_thread(queued.wait, wait_s)
        claim_task.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await claim_task
    finally:
        release.set()
        await blocker
        if claim_task is not None and not claim_task.done():
            await claim_task
    retained = await repository.lookup(form, actor=actor(form))
    assert retained is not None
    assert retained.state is ManualRequestState.STARTED
    assert retained.result is None
    assert manual_owner.call(
        lambda writer: writer.query(
            "SELECT COUNT(*) FROM audit_log WHERE action='MANUAL_REQUEST_STARTED'"
        )
    ) == [(1,)]
