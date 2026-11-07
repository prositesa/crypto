"""E17 actual AuthorityState/Store DATA reads; no LIVE grant, peer or factory proof.

The existing E4 owner is a real local core.db writer. RecordingFallback is an
<<<<<<< HEAD
explicit DATA reducing-fallback port; no safe-box consent or venue permission exists.
The one restored lva_ below is fixture DATA built by the original minting function and
admitted only through AuthorityState.restore, never by a GO LIVE press.
Ported from PR89 (head cba0d47a45c69c9ee6c73ae7dc1d04db8f8baa2d) with its review fixes.
=======
explicit DATA reducing-fallback port; no consent, permission or authorization is minted.
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
"""

import asyncio
from typing import cast

import pytest

<<<<<<< HEAD
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
=======
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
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
<<<<<<< HEAD
from trader.sys.control import authority as authority_module
from trader.sys.control.authority import AuthorityState, ConsentRecord, VoidReason
=======
from trader.sys.control.authority import AuthorityState, VoidReason
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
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

<<<<<<< HEAD
WAIT_MS = FUNCTIONAL_JOURNAL_WAIT_MS  # Functional rigs: the read/audit wait is not the subject.
CONSENT = "con_01LIVESTATUS"

=======
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429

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
<<<<<<< HEAD
        audit=StoreControlAudit(owner, timeout_ms=WAIT_MS),
=======
        audit=StoreControlAudit(owner, timeout_ms=500),
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
        fallback=RecordingFallback(),
        clock=owner.clock,
    )


def _api(owner: WriterThread, adapter: StoreAdminReads) -> AdminApi:
    return AdminApi(
        AdminPorts(
            reads=adapter,
<<<<<<< HEAD
            audit=StoreControlAudit(owner, timeout_ms=WAIT_MS),
=======
            audit=StoreControlAudit(owner, timeout_ms=500),
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
            desk=None,
            resumer=None,
            limits=None,
            recon=None,
            run_id=None,
            safebox_keys=ceiling_bound_limit_keys(),
            mono_ns=owner.clock.monotonic_ns,
        )
    )


<<<<<<< HEAD
def _flags(*, live: bool, stop: bool, emergency: bool) -> tuple[tuple[str, bool], ...]:
    return (
        ("live_authorized", live),
        ("stop_live_this_process", stop),
        ("emergency_this_process", emergency),
    )


=======
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
@pytest.mark.parametrize("reason", [VoidReason.STOP_LIVE, VoidReason.EMERGENCY_STOP])
def test_actual_authority_flags_are_observed_without_grant_or_read_write(
    owner: WriterThread,
    reason: VoidReason,
) -> None:
    state = _authority(owner)
<<<<<<< HEAD
    adapter = StoreAdminReads(owner, timeout_ms=WAIT_MS, authority=state)
    before = _changes(owner)
    result = asyncio.run(adapter.read(_message()))
    assert result is not None
    assert result.rows == (_flags(live=False, stop=False, emergency=False),)
=======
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
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
    assert result.as_of_utc_ns == owner.clock.now_utc_ns()
    assert _changes(owner) == before
    denied = state.void(reason, actor="unit.DATA")
    assert denied.outcome.audited is True
    assert denied.outcome.fallback_noted is False
    after_deny_event = _changes(owner)
    stopped = asyncio.run(adapter.read(_message()))
    assert stopped is not None
    assert stopped.rows == (
<<<<<<< HEAD
        _flags(live=False, stop=True, emergency=reason is VoidReason.EMERGENCY_STOP),
=======
        (
            ("live_authorized", False),
            ("stop_live", True),
            ("emergency", reason is VoidReason.EMERGENCY_STOP),
        ),
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
    )
    assert _changes(owner) == after_deny_event
    assert state.live_authorized is False


<<<<<<< HEAD
def test_restored_actual_lva_is_observed_as_authorized_without_projecting_it(
    owner: WriterThread,
) -> None:
    state = _authority(owner)
    adapter = StoreAdminReads(owner, timeout_ms=WAIT_MS, authority=state)
    consent = ConsentRecord(
        consent_id=CONSENT,
        package_sha256="a" * 64,
        ceiling_set_sha256="c" * 64,
        pressed_utc_ns=owner.clock.now_utc_ns(),
    )
    record = authority_module._mint_lva(consent, owner.clock.now_utc_ns())
    assert state.restore(record, recovery_passed=True, current_consent_id=CONSENT) is True
    assert state.live_authorized is True
    restored = _changes(owner)
    result = asyncio.run(adapter.read(_message()))
    assert result is not None
    assert result.rows == (_flags(live=True, stop=False, emergency=False),)
    projected = repr(result.rows)
    for private in (record.lva_id, record.consent_id, record.record_sha256, "lva_"):
        assert private not in projected
    assert _changes(owner) == restored
    assert state.live_authorized is True
    state.void(VoidReason.STOP_LIVE, actor="unit.DATA")
    stopped = asyncio.run(adapter.read(_message()))
    assert stopped is not None
    assert stopped.rows == (_flags(live=False, stop=True, emergency=False),)


def test_missing_authority_is_unavailable_and_other_state_is_not_inferred(
    owner: WriterThread,
) -> None:
    DbJournal(owner, timeout_ms=WAIT_MS).reserve(make_record())
    adapter = StoreAdminReads(owner, timeout_ms=WAIT_MS)
=======
def test_missing_authority_is_unavailable_and_other_state_is_not_inferred(
    owner: WriterThread,
) -> None:
    DbJournal(owner, timeout_ms=500).reserve(make_record())
    adapter = StoreAdminReads(owner, timeout_ms=500)
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
    before = _changes(owner)
    assert asyncio.run(adapter.read(_message())) is None
    # Direct UID argument is API DATA, never native SO_PEERCRED evidence.
    reply = asyncio.run(_api(owner, adapter).handle(1002, _message()))
    assert reply == RefusedReply(
        v=1, request_id="status-DATA", verb="refused", code=RefusalCode.UNAVAILABLE
    )
<<<<<<< HEAD
    with_authority = StoreAdminReads(owner, timeout_ms=WAIT_MS, authority=_authority(owner))
=======
    with_authority = StoreAdminReads(owner, timeout_ms=500, authority=_authority(owner))
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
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
<<<<<<< HEAD
    api = _api(owner, StoreAdminReads(owner, timeout_ms=WAIT_MS, authority=state))
    reply = asyncio.run(api.handle(1002, _message()))
    assert isinstance(reply, ReadReply)
    assert decode_reply(encode_reply(reply)) == reply
    assert reply.rows == (_flags(live=False, stop=False, emergency=False),)
=======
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
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
    assert all(type(value) is bool for _, value in reply.rows[0])
    assert reply.as_of_utc_ns == owner.clock.now_utc_ns()
    assert _changes(owner) == before
    assert state.live_authorized is False


def test_untyped_authority_cannot_supply_claimed_flags(owner: WriterThread) -> None:
    with pytest.raises(ValueError, match="ADMIN_AUTHORITY_OWNER_REQUIRED"):
<<<<<<< HEAD
        StoreAdminReads(owner, timeout_ms=WAIT_MS, authority=cast("AuthorityState", object()))


@pytest.mark.parametrize("flag", ["_stop_live", "_emergency"])
def test_non_boolean_flag_is_unavailable_not_projected(owner: WriterThread, flag: str) -> None:
    state = _authority(owner)
    setattr(state, flag, 1)  # Damaged DATA inside the owner; never a product transition.
    adapter = StoreAdminReads(owner, timeout_ms=WAIT_MS, authority=state)
    assert asyncio.run(adapter.read(_message())) is None
=======
        StoreAdminReads(owner, timeout_ms=500, authority=cast("AuthorityState", object()))
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429


@pytest.mark.parametrize("bad", [True, 2, "1"])
def test_live_status_revalidates_unsafe_request_before_observing_authority(
    owner: WriterThread,
    bad: object,
) -> None:
    state = _authority(owner)
    before = _changes(owner)
    malformed = _message().model_copy(update={"v": bad})
    assert (
<<<<<<< HEAD
        asyncio.run(StoreAdminReads(owner, timeout_ms=WAIT_MS, authority=state).read(malformed))
        is None
=======
        asyncio.run(StoreAdminReads(owner, timeout_ms=500, authority=state).read(malformed)) is None
>>>>>>> 8bc0a96ed397ee34605542d6b701c1c892122429
    )
    assert _changes(owner) == before
    assert state.live_authorized is False
