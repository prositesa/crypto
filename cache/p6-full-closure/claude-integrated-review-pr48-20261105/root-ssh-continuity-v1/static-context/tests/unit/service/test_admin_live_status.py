"""E17 actual AuthorityState/Store DATA reads; no LIVE grant, peer or factory proof.

The existing E4 owner is a real local core.db writer. RecordingFallback is an
explicit DATA reducing-fallback port; no consent, permission or authorization is minted.
"""

import asyncio
from typing import cast

import pytest

from tests.unit.control.support import RecordingFallback
from tests.unit.execution.test_journal_model import make_record
from tests.unit.store.conftest import clock as clock  # noqa: PLC0414 - fixture registration
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414 - fixture registration
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - fixture registration
from trader.admin.api.api import AdminApi, AdminPorts
from trader.risk.inputs import ceiling_bound_limit_keys
from trader.store.audit_db import AuditLog
from trader.store.journal_db import DbJournal
from trader.store.writer_thread import WriterThread
from trader.sys.control.authority import AuthorityState, VoidReason
from trader.sys.service.admin_reads import StoreAdminReads
from trader.sys.service.admin_wiring import StoreControlAudit
from trader_domain.admin_wire import (
    LiveStatusRequest,
    ReadReply,
    RefusalCode,
    RefusedReply,
    RiskStatusRequest,
    decode_reply,
    encode_reply,
)


def _message() -> LiveStatusRequest:
    return LiveStatusRequest(v=1, request_id="status-DATA", verb="live.status")


def _changes(owner: WriterThread) -> tuple[object, ...]:
    return owner.call(
        lambda writer: (
            writer.query("SELECT total_changes()"),
            AuditLog(writer, owner.clock).head(),
            writer.query("SELECT COUNT(*) FROM event_outbox"),
        )
    )


def _authority(owner: WriterThread) -> AuthorityState:
    return AuthorityState(
        audit=StoreControlAudit(owner, timeout_ms=500),
        fallback=RecordingFallback(),
        clock=owner.clock,
    )


def _api(owner: WriterThread, adapter: StoreAdminReads) -> AdminApi:
    return AdminApi(
        AdminPorts(
            reads=adapter,
            audit=StoreControlAudit(owner, timeout_ms=500),
            desk=None,
            resumer=None,
            limits=None,
            recon=None,
            run_id=None,
            safebox_keys=ceiling_bound_limit_keys(),
            mono_ns=owner.clock.monotonic_ns,
        )
    )


@pytest.mark.parametrize("reason", [VoidReason.STOP_LIVE, VoidReason.EMERGENCY_STOP])
def test_actual_authority_flags_are_observed_without_grant_or_read_write(
    owner: WriterThread,
    reason: VoidReason,
) -> None:
    state = _authority(owner)
    adapter = StoreAdminReads(owner, timeout_ms=500, authority=state)
    before = _changes(owner)
    result = asyncio.run(adapter.read(_message()))
    assert result is not None
    assert result.rows == (
        (
            ("live_authorized", False),
            ("stop_live", False),
            ("emergency", False),
        ),
    )
    assert result.as_of_utc_ns == owner.clock.now_utc_ns()
    assert _changes(owner) == before
    denied = state.void(reason, actor="unit.DATA")
    assert denied.outcome.audited is True
    assert denied.outcome.fallback_noted is False
    after_deny_event = _changes(owner)
    stopped = asyncio.run(adapter.read(_message()))
    assert stopped is not None
    assert stopped.rows == (
        (
            ("live_authorized", False),
            ("stop_live", True),
            ("emergency", reason is VoidReason.EMERGENCY_STOP),
        ),
    )
    assert _changes(owner) == after_deny_event
    assert state.live_authorized is False


def test_missing_authority_is_unavailable_and_other_state_is_not_inferred(
    owner: WriterThread,
) -> None:
    DbJournal(owner, timeout_ms=500).reserve(make_record())
    adapter = StoreAdminReads(owner, timeout_ms=500)
    before = _changes(owner)
    assert asyncio.run(adapter.read(_message())) is None
    # Direct UID argument is API DATA, never native SO_PEERCRED evidence.
    reply = asyncio.run(_api(owner, adapter).handle(1002, _message()))
    assert reply == RefusedReply(
        v=1, request_id="status-DATA", verb="refused", code=RefusalCode.UNAVAILABLE
    )
    with_authority = StoreAdminReads(owner, timeout_ms=500, authority=_authority(owner))
    assert (
        asyncio.run(
            with_authority.read(RiskStatusRequest(v=1, request_id="risk-DATA", verb="risk.status"))
        )
        is None
    )
    assert _changes(owner) == before


def test_api_emits_only_three_actual_boolean_fields_without_authority_mutation(
    owner: WriterThread,
) -> None:
    state = _authority(owner)
    before = _changes(owner)
    api = _api(owner, StoreAdminReads(owner, timeout_ms=500, authority=state))
    reply = asyncio.run(api.handle(1002, _message()))
    assert isinstance(reply, ReadReply)
    assert decode_reply(encode_reply(reply)) == reply
    assert reply.rows == (
        (
            ("live_authorized", False),
            ("stop_live", False),
            ("emergency", False),
        ),
    )
    assert all(type(value) is bool for _, value in reply.rows[0])
    assert reply.as_of_utc_ns == owner.clock.now_utc_ns()
    assert _changes(owner) == before
    assert state.live_authorized is False


def test_untyped_authority_cannot_supply_claimed_flags(owner: WriterThread) -> None:
    with pytest.raises(ValueError, match="ADMIN_AUTHORITY_OWNER_REQUIRED"):
        StoreAdminReads(owner, timeout_ms=500, authority=cast("AuthorityState", object()))


@pytest.mark.parametrize("bad", [True, 2, "1"])
def test_live_status_revalidates_unsafe_request_before_observing_authority(
    owner: WriterThread,
    bad: object,
) -> None:
    state = _authority(owner)
    before = _changes(owner)
    malformed = _message().model_copy(update={"v": bad})
    assert (
        asyncio.run(StoreAdminReads(owner, timeout_ms=500, authority=state).read(malformed)) is None
    )
    assert _changes(owner) == before
    assert state.live_authorized is False
