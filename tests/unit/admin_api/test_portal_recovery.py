"""Original Core read/projection controls; public recovery DATA is no service receipt."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.test_portal_recovery_wire import _request
from tests.unit.store.conftest import clock as clock  # noqa: PLC0414 -- Original fixture registration.
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414 -- Original fixture registration.
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Original Writer fixture.
from tests.unit.store.test_portal_recovery import _census, _deadline, _publish
from trader.admin.api.portal_recovery import PortalRecoveryDispatcher, PortalRecoveryReadApi
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos.portal_recovery import PortalRecoveryRepository, RecoveryReadQuery
from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.portal_recovery_wire import (
    RecoveryReadRefusedV2,
    RecoveryReadReplyV2,
    decode_recovery_reply,
    encode_recovery_reply,
)
from trader_domain.recovery_record import encode_recovery_observation

if TYPE_CHECKING:
    from trader.store.repos.portal_recovery import RecoveryReadPage
    from trader.store.writer_thread import WriterThread
    from trader_domain.portal_recovery_wire import RecoveryReadRequestV2, RecoveryReadResponseV2

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def _api(owner: WriterThread) -> PortalRecoveryReadApi:
    return PortalRecoveryReadApi(
        PortalRecoveryRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    )


def test_original_full_rows_project_exact_payload_refs_without_writes(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        sequence, events, payload = _publish(owner, "تعافٍ مقروء")
        before = _census(owner)
        request = _request()
        reply = await _api(owner).handle(1002, request, deadline_ns=_deadline(owner))
        assert isinstance(reply, RecoveryReadReplyV2)
        assert reply.query == request.query
        assert len(reply.rows) == 1
        row = reply.rows[0]
        assert row.audit_sequence == sequence
        assert row.event_id == events[0]
        assert row.audit_row_hash == before[0].row_hash
        assert row.observation.power is None
        assert row.observation.outage is None
        assert encode_recovery_observation(row.observation, max_bytes=262144) == payload
        assert decode_recovery_reply(encode_recovery_reply(reply)) == reply
        assert _census(owner) == before

    asyncio.run(scenario())


def test_native_dual_cut_and_audit_ties_continue_after_new_publication(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        _publish(owner, "same opaque ID")
        tied = _publish(owner, "same opaque ID", kinds=("OTHER", "RECOVERY_OBSERVATION"))
        service = _api(owner)
        first = await service.handle(0, _request(limit=1), deadline_ns=_deadline(owner))
        assert isinstance(first, RecoveryReadReplyV2)
        assert first.next_cursor is not None
        _publish(owner, "outside retained cut")
        last = await service.handle(
            0, _request(limit=64, cursor=first.next_cursor), deadline_ns=_deadline(owner)
        )
        assert isinstance(last, RecoveryReadReplyV2)
        assert last.cut == first.cut
        assert len(last.rows) == 1
        assert last.rows[0].outbox_sequence == 3
        assert last.rows[0].event_id == tied[1][1]
        assert last.next_cursor is None

    asyncio.run(scenario())


@pytest.mark.parametrize("uid", [1000, 1001, 1003, -1, True])
def test_peer_refusal_precedes_any_closed_store_access(owner: WriterThread, uid: int) -> None:
    async def scenario() -> None:
        service = _api(owner)
        owner.close()
        response = await service.handle(uid, _request(), deadline_ns=_deadline(owner))
        assert isinstance(response, RecoveryReadRefusedV2)
        assert response.code is PortalRefusalCode.PEER_REFUSED

    asyncio.run(scenario())


def test_empty_verified_list_and_unavailable_owner_are_different(owner: WriterThread) -> None:
    async def scenario() -> None:
        service = _api(owner)
        empty = await service.handle(1002, _request(), deadline_ns=_deadline(owner))
        assert isinstance(empty, RecoveryReadReplyV2)
        assert empty.rows == ()
        owner.close()
        unavailable = await service.handle(1002, _request(), deadline_ns=_deadline(owner))
        assert isinstance(unavailable, RecoveryReadRefusedV2)
        assert unavailable.detail == "SOURCE_UNAVAILABLE"

    asyncio.run(scenario())


def test_original_source_size_refuses_complete_page(owner: WriterThread) -> None:
    async def scenario() -> None:
        _publish(owner, "x" * 262144)
        response = await _api(owner).handle(1002, _request(), deadline_ns=_deadline(owner))
        assert isinstance(response, RecoveryReadRefusedV2)
        assert response.code is PortalRefusalCode.LIMIT

    asyncio.run(scenario())


class GroupFailureRepository(PortalRecoveryRepository):
    def __init__(self, owner: WriterThread, failure: BaseExceptionGroup) -> None:
        super().__init__(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        self.failure = failure

    async def read(self, query: RecoveryReadQuery, *, deadline_ns: int) -> RecoveryReadPage:
        del query, deadline_ns
        raise self.failure


@pytest.mark.parametrize("observer_fails", [False, True])
def test_late_integrity_group_and_observer_error_remain_visible(
    owner: WriterThread, observer_fails: bool
) -> None:
    async def scenario() -> None:
        cancelled = asyncio.CancelledError("original cancellation")
        audit = AuditIntegrityError("original late integrity failure")
        original = BaseExceptionGroup("original settled snapshot", [cancelled, audit])
        observer_error = LookupError("original observer failure")
        observed: list[str] = []

        def observe(verb: str) -> None:
            observed.append(verb)
            if observer_fails:
                raise observer_error

        service = PortalRecoveryReadApi(GroupFailureRepository(owner, original), integrity=observe)
        with pytest.raises(BaseExceptionGroup) as failure:
            await service.handle(1002, _request(), deadline_ns=_deadline(owner))
        if observer_fails:
            assert failure.value.exceptions == (original, observer_error)
        else:
            assert failure.value is original
        assert observed == ["recovery.observations"]

    asyncio.run(scenario())


class LateApi(PortalRecoveryReadApi):
    async def handle(
        self, uid: int, request: RecoveryReadRequestV2, *, deadline_ns: int
    ) -> RecoveryReadResponseV2:
        reply = await super().handle(uid, request, deadline_ns=deadline_ns)
        assert isinstance(reply, RecoveryReadReplyV2)
        source_clock = self.repository.owner.clock
        assert isinstance(source_clock, ManualClock)
        source_clock.advance_ns(deadline_ns - source_clock.monotonic_ns())
        return reply


def test_dispatcher_preserves_original_deadline_and_closed_lifetime(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        repository = PortalRecoveryRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        dispatcher = PortalRecoveryDispatcher(LateApi(repository), request_wait_ns=_WAIT_NS)
        before = owner.clock.monotonic_ns()
        response = await dispatcher.handle_recovery_v2(1002, _request())
        assert owner.clock.monotonic_ns() == before + _WAIT_NS
        assert isinstance(response, RecoveryReadRefusedV2)
        assert response.detail == "SOURCE_UNAVAILABLE"
        dispatcher.close()
        response = await dispatcher.handle_recovery_v2(1002, _request())
        assert isinstance(response, RecoveryReadRefusedV2)
        assert response.detail == "SOURCE_UNAVAILABLE"

    asyncio.run(scenario())
