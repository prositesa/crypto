"""E17 actual AuthorityState/Store DATA reads; no production LIVE, peer or factory proof.

The existing E4 owner is a real local core.db writer. RecordingFallback is an
explicit DATA reducing-fallback port; no safe-box consent or venue permission exists.
The restored lva_ fixture now first uses the actual public GO_LIVE audit producer
with a declared DATA package/consent, then restores over the same committed grant and
same DATA fallback. This is no authenticated HUMAN, peer or production LIVE proof.
Ported from PR89 (head cba0d47a45c69c9ee6c73ae7dc1d04db8f8baa2d) with its review fixes.
"""

import asyncio
from collections.abc import Mapping
from pathlib import Path
from threading import Event, Thread
from typing import cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.control.support import RecordingFallback, consent, package
from tests.unit.execution.test_journal_model import make_record
from tests.unit.store.conftest import clock as clock  # noqa: PLC0414 - fixture registration
from tests.unit.store.conftest import data_dir as data_dir  # noqa: PLC0414 - fixture registration
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - fixture registration
from trader.admin.api.api import AdminApi, AdminPorts
from trader.risk.inputs import ceiling_bound_limit_keys
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.store.connection import WriterConnection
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
from trader_domain.clock import SystemClock

WAIT_MS = FUNCTIONAL_JOURNAL_WAIT_MS  # Functional rigs: the read/audit wait is not the subject.
CONSENT = "con_01LIVESTATUS"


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
        audit=StoreControlAudit(owner, timeout_ms=WAIT_MS),
        fallback=RecordingFallback(),
        clock=owner.clock,
    )


def _api(owner: WriterThread, adapter: StoreAdminReads) -> AdminApi:
    return AdminApi(
        AdminPorts(
            reads=adapter,
            audit=StoreControlAudit(owner, timeout_ms=WAIT_MS),
            desk=None,
            resumer=None,
            limits=None,
            recon=None,
            run_id=None,
            safebox_keys=ceiling_bound_limit_keys(),
            mono_ns=owner.clock.monotonic_ns,
        )
    )


def _flags(*, live: bool, stop: bool, emergency: bool) -> tuple[tuple[str, bool], ...]:
    return (
        ("live_authorized", live),
        ("stop_live_this_process", stop),
        ("emergency_this_process", emergency),
    )


@pytest.mark.parametrize("reason", [VoidReason.STOP_LIVE, VoidReason.EMERGENCY_STOP])
def test_actual_authority_flags_are_observed_without_grant_or_read_write(
    owner: WriterThread,
    reason: VoidReason,
) -> None:
    state = _authority(owner)
    adapter = StoreAdminReads(owner, timeout_ms=WAIT_MS, authority=state)
    before = _changes(owner)
    result = asyncio.run(adapter.read(_message()))
    assert result is not None
    assert result.rows == (_flags(live=False, stop=False, emergency=False),)
    assert result.as_of_utc_ns == owner.clock.now_utc_ns()
    assert _changes(owner) == before
    denied = state.void(reason, actor="unit.DATA")
    assert denied.outcome.audited is True
    assert denied.outcome.fallback_noted is False
    after_deny_event = _changes(owner)
    stopped = asyncio.run(adapter.read(_message()))
    assert stopped is not None
    assert stopped.rows == (
        _flags(live=False, stop=True, emergency=reason is VoidReason.EMERGENCY_STOP),
    )
    assert _changes(owner) == after_deny_event
    assert state.live_authorized is False


def test_restored_actual_lva_is_observed_as_authorized_without_projecting_it(
    owner: WriterThread,
) -> None:
    state = _authority(owner)
    adapter = StoreAdminReads(owner, timeout_ms=WAIT_MS, authority=state)
    # Public fixture DATA now supplies the real committed own grant/prefix prerequisite.
    built = package()
    record = state.go_live(
        consent=consent(built, consent_id=CONSENT, pressed_ns=owner.clock.now_utc_ns()),
        package=built,
        actor="HUMAN",
    )
    state.end_lifetime()
    state = AuthorityState(audit=state._audit, fallback=state._fallback, clock=owner.clock)
    adapter = StoreAdminReads(owner, timeout_ms=WAIT_MS, authority=state)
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
    before = _changes(owner)
    assert asyncio.run(adapter.read(_message())) is None
    # Direct UID argument is API DATA, never native SO_PEERCRED evidence.
    reply = asyncio.run(_api(owner, adapter).handle(1002, _message()))
    assert reply == RefusedReply(
        v=1, request_id="status-DATA", verb="refused", code=RefusalCode.UNAVAILABLE
    )
    with_authority = StoreAdminReads(owner, timeout_ms=WAIT_MS, authority=_authority(owner))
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
    api = _api(owner, StoreAdminReads(owner, timeout_ms=WAIT_MS, authority=state))
    reply = asyncio.run(api.handle(1002, _message()))
    assert isinstance(reply, ReadReply)
    assert decode_reply(encode_reply(reply)) == reply
    assert reply.rows == (_flags(live=False, stop=False, emergency=False),)
    assert all(type(value) is bool for _, value in reply.rows[0])
    assert reply.as_of_utc_ns == owner.clock.now_utc_ns()
    assert _changes(owner) == before
    assert state.live_authorized is False


def test_untyped_authority_cannot_supply_claimed_flags(owner: WriterThread) -> None:
    with pytest.raises(ValueError, match="ADMIN_AUTHORITY_OWNER_REQUIRED"):
        StoreAdminReads(owner, timeout_ms=WAIT_MS, authority=cast("AuthorityState", object()))


@pytest.mark.parametrize("flag", ["_stop_live", "_emergency"])
def test_non_boolean_flag_is_unavailable_not_projected(owner: WriterThread, flag: str) -> None:
    state = _authority(owner)
    setattr(state, flag, 1)  # Damaged DATA inside the owner; never a product transition.
    adapter = StoreAdminReads(owner, timeout_ms=WAIT_MS, authority=state)
    assert asyncio.run(adapter.read(_message())) is None


@pytest.mark.parametrize("bad", [True, 2, "1"])
def test_live_status_revalidates_unsafe_request_before_observing_authority(
    owner: WriterThread,
    bad: object,
) -> None:
    state = _authority(owner)
    before = _changes(owner)
    malformed = _message().model_copy(update={"v": bad})
    assert (
        asyncio.run(StoreAdminReads(owner, timeout_ms=WAIT_MS, authority=state).read(malformed))
        is None
    )
    assert _changes(owner) == before
    assert state.live_authorized is False


def test_real_clock_long_history_blocked_native_grant_keeps_live_status_and_loop_nonblocking(  # noqa: C901, PLR0915 -- One native grant/writer/loop-retirement schedule.
    tmp_path: Path,
) -> None:
    """Real SQLite/audit/lock and SystemClock; consent/package/fallback remain public DATA.

    This is no authenticated GO LIVE, native peer, deployed factory or PAPER issuer proof.
    The 500 ms reader budget is the subject. Functional writer calls use the shared wait.
    """
    directory = tmp_path / "native-status"
    directory.mkdir(mode=0o700)
    native = WriterThread(core_database_settings(directory), SystemClock())
    wait_s = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    append_entered, writer_entered, release_writer = Event(), Event(), Event()
    errors: list[BaseException] = []

    def seed(writer: WriterConnection) -> int:
        with writer.transaction():
            audit = AuditLog(writer, native.clock)
            for index in range(20_000):
                audit.append_pending(
                    "public.status.history", {"index": index}, AuditContext("unit.DATA", "status")
                )
            return audit.verify().sequence

    class ObservedAudit(StoreControlAudit):
        def append(self, action: str, payload: Mapping[str, object], actor: str) -> None:
            append_entered.set()
            assert writer_entered.wait(wait_s), "native writer hold did not enter"
            super().append(action, payload, actor)

    state = AuthorityState(
        audit=ObservedAudit(native, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        fallback=RecordingFallback(),
        clock=native.clock,
    )
    built = package()

    def grant() -> None:
        try:
            state.go_live(
                consent=consent(built, pressed_ns=native.clock.now_utc_ns()),
                package=built,
                actor="HUMAN",
            )
        except BaseException as error:  # noqa: BLE001 -- Retain the actual native grant result for the owning test.
            errors.append(error)

    def block(writer: WriterConnection) -> None:
        assert writer is native._writer
        writer_entered.set()
        assert release_writer.wait(wait_s), "native writer hold was not released"

    def hold_writer() -> None:
        try:
            native.call(block, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        except BaseException as error:  # noqa: BLE001 -- No worker failure may be lost during cleanup.
            errors.append(error)

    worker, blocker = Thread(target=grant, daemon=True), Thread(target=hold_writer, daemon=True)
    try:
        assert native.call(seed, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) >= 20_000
        before = _changes(native)
        adapter = StoreAdminReads(  # guard-ok: 500ms read is subject
            native, timeout_ms=500, authority=state
        )
        api = _api(native, adapter)
        worker.start()
        assert append_entered.wait(wait_s)
        blocker.start()
        assert writer_entered.wait(wait_s)

        async def scenario() -> None:
            ticks: list[int] = []

            async def pulse() -> None:
                for count in range(32):
                    ticks.append(count)
                    await asyncio.sleep(  # guard-ok: 32 turns; heartbeat only
                        0
                    )

            reading = asyncio.create_task(api.handle(1002, _message()))
            beating = asyncio.create_task(pulse())
            reply, _ = await asyncio.wait_for(asyncio.gather(reading, beating), timeout=5)
            assert reply == RefusedReply(
                v=1, request_id="status-DATA", verb="refused", code=RefusalCode.UNAVAILABLE
            )
            assert ticks == list(range(32))
            assert worker.is_alive()
            assert blocker.is_alive()
            assert not release_writer.is_set()
            assert state.status_nowait() is None

        asyncio.run(scenario())
        assert errors == []
        assert not release_writer.is_set()
        release_writer.set()
        worker.join(wait_s)
        blocker.join(wait_s)
        assert not worker.is_alive()
        assert not blocker.is_alive()
        assert errors == []
        assert state.status_nowait() == (True, False, False)
        after_grant = _changes(native)
        before_head, after_head = before[1], after_grant[1]
        assert type(before_head) is AuditHead
        assert type(after_head) is AuditHead
        assert after_head.sequence == before_head.sequence + 1
        assert after_grant[2] == before[2]
        result = asyncio.run(adapter.read(_message()))
        assert result is not None
        assert result.rows == (_flags(live=True, stop=False, emergency=False),)
        assert _changes(native) == after_grant
        state.end_lifetime()
        ended = asyncio.run(adapter.read(_message()))
        assert ended is not None
        assert ended.rows == (_flags(live=False, stop=False, emergency=False),)
        assert _changes(native) == after_grant
    finally:
        release_writer.set()
        if worker.ident is not None:
            worker.join(wait_s)
        if blocker.ident is not None:
            blocker.join(wait_s)
        state.end_lifetime()
        native.close()
