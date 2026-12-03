"""Original Core FULL/audit/outbox DATA, not an adopted recovery producer or receipt."""

from __future__ import annotations

import asyncio
import hashlib
import sqlite3
from dataclasses import replace
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Native fixture registration.
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import ReaderConnection
from trader.store.reader_thread import ReaderThread
from trader.store.repos import portal_recovery as subject
from trader.store.repos.base import outbox_pending
from trader.store.repos.events import read_events
from trader.store.repos.portal_recovery import (
    PortalRecoveryLimitError,
    PortalRecoveryReadError,
    PortalRecoveryRepository,
    RecoveryReadCursor,
    RecoveryReadCut,
    RecoveryReadQuery,
)
from trader.sys.power.recovery_record import (
    RecoveryObservation,
    decode_recovery_observation,
    recovery_observation_payload,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.health_wire import MAX_FRAME_BYTES
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import GENESIS_HASH, canonical_json

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.audit_db import AuditHead
    from trader.store.connection import WriterConnection
    from trader.store.repos.events import OutboxEvent
    from trader.store.repos.portal_recovery import RecoveryPublication, _Metadata
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import ManualClock

_KIND = "RECOVERY_OBSERVATION"
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _deadline(owner: WriterThread) -> int:
    return owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def _repository(owner: WriterThread) -> PortalRecoveryRepository:
    return PortalRecoveryRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def _publish(
    owner: WriterThread,
    identity: str = "opaque recovery",
    *,
    context: AuditContext | None = None,
    kinds: tuple[str, ...] = (_KIND,),
) -> tuple[int, tuple[str, ...], bytes]:
    """Original audit/outbox operations with public DATA; not the absent P19 service."""
    payload = recovery_observation_payload(
        RecoveryObservation(recovery_id=identity, power=None, publication_id="opaque association")
    )
    actual_context = (
        AuditContext("Core", "recovery", RiskBook.PAPER) if context is None else context
    )

    def write(writer: WriterConnection) -> tuple[int, tuple[str, ...], bytes]:
        with writer.transaction():
            head = AuditLog(writer, owner.clock).append_pending(_KIND, payload, actual_context)
            events = tuple(
                outbox_pending(writer, owner.clock, actual_context, kind, payload, head.sequence)
                for kind in kinds
            )
        return head.sequence, events, canonical_json(payload).encode("ascii")

    return owner.call(write, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def _census(owner: WriterThread) -> tuple[AuditHead, tuple[object, ...], tuple[object, ...]]:
    return owner.call(
        lambda writer: (
            AuditLog(writer, owner.clock).head(),
            tuple(writer.query("SELECT * FROM event_outbox ORDER BY seq")),
            tuple(writer.query("SELECT * FROM event_cursor ORDER BY consumer")),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def test_original_publications_preserve_exact_bytes_refs_and_read_without_effects(
    owner: WriterThread, clock: ManualClock
) -> None:
    async def scenario() -> None:
        audit_seq, events, expected = _publish(owner, "معرّف مبهم")
        clock.advance_ns(NS_PER_MS)
        before = _census(owner)
        page = await _repository(owner).read(RecoveryReadQuery(), deadline_ns=_deadline(owner))
        assert len(page.rows) == 1
        row = page.rows[0]
        assert row.outbox_sequence == 1
        assert row.event_id == events[0]
        assert row.audit_sequence == audit_seq
        assert row.audit_row_hash == before[0].row_hash
        assert row.payload == expected
        assert row.payload_sha256 == hashlib.sha256(expected).hexdigest()
        assert row.audit_utc_ns == row.outbox_utc_ns < page.as_of_utc_ns
        decoded = decode_recovery_observation(row.payload, max_bytes=MAX_FRAME_BYTES)
        assert decoded.recovery_id == "معرّف مبهم"
        assert decoded.power is None
        assert decoded.outage is None
        assert page.next_cursor is None
        assert _census(owner) == before

    asyncio.run(scenario())


def test_known_empty_is_only_a_verified_empty_publication_list(owner: WriterThread) -> None:
    async def scenario() -> None:
        page = await _repository(owner).read(RecoveryReadQuery(), deadline_ns=_deadline(owner))
        assert page.rows == ()
        assert page.cut == RecoveryReadCut(0, GENESIS_HASH, 0)
        assert page.next_cursor is None
        _publish(owner, kinds=("OTHER_OBSERVATION",))
        page = await _repository(owner).read(RecoveryReadQuery(), deadline_ns=_deadline(owner))
        assert page.rows == ()
        assert page.cut.audit_sequence == page.cut.outbox_sequence == 1

    asyncio.run(scenario())


def test_dual_cut_seq_paging_retains_ties_and_opaque_duplicates_across_new_events(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        first = _publish(owner, "same opaque ID")
        tied = _publish(owner, "same opaque ID", kinds=("OTHER_OBSERVATION", _KIND))
        last = _publish(owner, "same opaque ID")
        repository = _repository(owner)
        one = await repository.read(RecoveryReadQuery(1), deadline_ns=_deadline(owner))
        assert one.rows[0].event_id == first[1][0]
        assert one.cut.outbox_sequence == 4
        assert one.cut.audit_sequence == last[0]
        assert one.next_cursor is not None
        _publish(owner, "after original cut")
        two = await repository.read(
            RecoveryReadQuery(1, one.next_cursor), deadline_ns=_deadline(owner)
        )
        assert two.rows[0].outbox_sequence == 3
        assert two.rows[0].event_id == tied[1][1]
        assert two.rows[0].audit_sequence == tied[0]
        assert two.next_cursor is not None
        three = await repository.read(
            RecoveryReadQuery(1, two.next_cursor), deadline_ns=_deadline(owner)
        )
        assert three.rows[0].event_id == last[1][0]
        assert three.next_cursor is None
        assert one.cut == two.cut == three.cut
        fresh = await repository.read(RecoveryReadQuery(), deadline_ns=_deadline(owner))
        assert len(fresh.rows) == 4
        assert fresh.cut.outbox_sequence == 5

    asyncio.run(scenario())


def test_native_verified_prefix_is_reused_instead_of_full_replay_each_page(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        _publish(owner, "first")
        _publish(owner, "second")
        original = AuditLog.verify
        full_reader_calls: list[bool] = []

        def verify(audit: AuditLog) -> AuditHead:
            if type(audit.handle) is ReaderConnection:
                full_reader_calls.append(True)
            return original(audit)

        monkeypatch.setattr(AuditLog, "verify", verify)
        repository = _repository(owner)
        first = await repository.read(RecoveryReadQuery(1), deadline_ns=_deadline(owner))
        assert first.next_cursor is not None
        await repository.read(RecoveryReadQuery(1, first.next_cursor), deadline_ns=_deadline(owner))
        assert full_reader_calls == []

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "context",
    [
        AuditContext("HUMAN", "recovery", RiskBook.PAPER),
        AuditContext("Core", "other", RiskBook.PAPER),
        AuditContext("Core", "recovery", RiskBook.LIVE),
        AuditContext("Core", "recovery", None),
        AuditContext("Core", "recovery", RiskBook.PAPER, user="someone"),
    ],
)
def test_audited_foreign_book_or_context_never_becomes_recovery_source(
    owner: WriterThread, context: AuditContext
) -> None:
    async def scenario() -> None:
        _publish(owner, context=context)
        with pytest.raises(AuditIntegrityError) as changed:
            await _repository(owner).read(RecoveryReadQuery(), deadline_ns=_deadline(owner))
        assert changed.value.args == ("PORTAL_RECOVERY_PUBLICATION_CONTEXT_CHANGED",)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("fault", "code"),
    [
        ("hash", "OUTBOX_PAYLOAD_CHANGED"),
        ("event", "OUTBOX_ID_CHANGED"),
        ("association", "OUTBOX_AUDIT_BINDING_CHANGED"),
    ],
)
def test_native_outbox_decoder_refuses_admitted_malformed_stored_rows(
    owner: WriterThread, fault: str, code: str
) -> None:
    async def scenario() -> None:
        payload = recovery_observation_payload(
            RecoveryObservation(recovery_id="fault DATA", power=None)
        )
        context = AuditContext("Core", "recovery", RiskBook.PAPER)

        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                head = AuditLog(writer, owner.clock).append_pending(
                    _KIND,
                    {"different": "actual audited DATA"} if fault == "association" else payload,
                    context,
                )
                if fault == "association":
                    outbox_pending(writer, owner.clock, context, _KIND, payload, head.sequence)
                else:
                    body = canonical_json(payload)
                    digest = (
                        "f" * 64 if fault == "hash" else hashlib.sha256(body.encode()).hexdigest()
                    )
                    writer.execute(
                        "INSERT INTO event_outbox(seq,event_id,kind,book,ts_utc_ns,payload_json,"
                        "payload_hash,audit_seq) VALUES(1,?,?,?, ?,?,?,?)",
                        (
                            "a" * 64,
                            _KIND,
                            "PAPER",
                            owner.clock.now_utc_ns(),
                            body,
                            digest,
                            head.sequence,
                        ),
                    )

        owner.call(write)
        with pytest.raises(AuditIntegrityError) as refused:
            await _repository(owner).read(RecoveryReadQuery(), deadline_ns=_deadline(owner))
        assert refused.value.args == (code,)

    asyncio.run(scenario())


def test_original_append_only_outbox_trigger_stays_enforced(owner: WriterThread) -> None:
    _publish(owner)
    with pytest.raises(sqlite3.IntegrityError) as refused:
        owner.call(lambda writer: writer.execute("UPDATE event_outbox SET book='LIVE' WHERE seq=1"))
    assert refused.value.args == ("append-only row",)


def test_body_and_complete_source_page_limits_precede_native_outbox_decode(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        _publish(owner, "x" * MAX_FRAME_BYTES)
        original = read_events
        reads: list[int] = []

        def observed(
            reader: ReaderConnection, *, after: int, limit: int
        ) -> tuple[OutboxEvent, ...]:
            reads.append(after)
            return original(reader, after=after, limit=limit)

        monkeypatch.setattr(subject, "read_events", observed)
        with pytest.raises(PortalRecoveryLimitError) as limit:
            await _repository(owner).read(RecoveryReadQuery(1), deadline_ns=_deadline(owner))
        assert limit.value.args == ("PORTAL_RECOVERY_LIMIT",)
        assert reads == []

    asyncio.run(scenario())


def test_resource_limit_can_be_reduced_at_the_same_original_cursor(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        _publish(owner, "first")
        _publish(owner, "a" * 140000)
        _publish(owner, "b" * 140000)
        repository = _repository(owner)
        first = await repository.read(RecoveryReadQuery(1), deadline_ns=_deadline(owner))
        assert first.next_cursor is not None
        with pytest.raises(PortalRecoveryLimitError):
            await repository.read(
                RecoveryReadQuery(2, first.next_cursor), deadline_ns=_deadline(owner)
            )
        second = await repository.read(
            RecoveryReadQuery(1, first.next_cursor), deadline_ns=_deadline(owner)
        )
        assert second.rows[0].outbox_sequence == 2
        assert second.cut == first.cut
        assert second.next_cursor is not None

    asyncio.run(scenario())


@pytest.mark.parametrize("limit", [True, 0, -1, 65])
def test_query_resource_values_are_native_and_bounded(limit: int) -> None:
    with pytest.raises(PortalRecoveryReadError):
        RecoveryReadQuery(limit)


def test_cursor_binds_both_native_cuts_and_its_exact_last_outbox_audit_pair(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        _publish(owner, "first")
        _publish(owner, "second")
        repository = _repository(owner)
        page = await repository.read(RecoveryReadQuery(1), deadline_ns=_deadline(owner))
        assert page.next_cursor is not None
        cursor = page.next_cursor
        wrong_hash = replace(cursor, cut=replace(cursor.cut, row_hash="f" * 64))
        wrong_highwater = replace(cursor, cut=replace(cursor.cut, outbox_sequence=3))
        wrong_pair = replace(cursor, after_audit_sequence=2)
        for bad, code in (
            (wrong_hash, "PORTAL_RECOVERY_CUT_CHANGED"),
            (wrong_highwater, "PORTAL_RECOVERY_CUT_UNAVAILABLE"),
            (wrong_pair, "PORTAL_RECOVERY_CURSOR_BINDING_CHANGED"),
        ):
            with pytest.raises(PortalRecoveryReadError) as refused:
                await repository.read(RecoveryReadQuery(1, bad), deadline_ns=_deadline(owner))
            assert refused.value.args == (code,)
        with pytest.raises(PortalRecoveryReadError):
            RecoveryReadCursor(cursor.cut, after_outbox_sequence=True, after_audit_sequence=1)
        with pytest.raises(PortalRecoveryReadError):
            RecoveryReadCut(0, "f" * 64, 0)

    asyncio.run(scenario())


def test_original_absolute_deadline_is_checked_after_genuine_native_decode(
    owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        _publish(owner)
        original = PortalRecoveryRepository._load
        deadline = clock.monotonic_ns() + 1
        decoded: list[bool] = []

        def late(reader: ReaderConnection, meta: _Metadata) -> RecoveryPublication:
            result = original(reader, meta)
            decoded.append(True)
            clock.advance_ns(1)
            return result

        monkeypatch.setattr(PortalRecoveryRepository, "_load", staticmethod(late))
        with pytest.raises(TimeoutError):
            await _repository(owner).read(RecoveryReadQuery(), deadline_ns=deadline)
        assert decoded == [True]

    asyncio.run(scenario())


@pytest.mark.parametrize("late_failure", [False, True])
def test_caller_cancel_settles_same_actual_reader_and_preserves_late_audit_identity(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, late_failure: bool
) -> None:
    async def scenario() -> None:
        _publish(owner)
        entered, release, retired = Event(), Event(), Event()
        original_verify, original_work = AuditLog.verify_new, ReaderThread._work
        failure = AuditIntegrityError("actual read late audit DATA fault")

        def held(audit: AuditLog) -> AuditHead:
            result = original_verify(audit)
            entered.set()
            assert release.wait(_WAIT_S), "native read hold was not released"
            if late_failure:
                raise failure
            return result

        def work(
            reader: ReaderThread,
            operation: Callable[[ReaderConnection, Callable[[], None]], object],
            deadline_ns: int,
            cancelled: Event,
            admitted_mono_ns: int,
        ) -> tuple[object, Callable[[], None]]:
            try:
                return original_work(reader, operation, deadline_ns, cancelled, admitted_mono_ns)
            finally:
                retired.set()

        monkeypatch.setattr(AuditLog, "verify_new", held)
        monkeypatch.setattr(ReaderThread, "_work", work)
        repository = _repository(owner)
        pending = asyncio.create_task(
            repository.read(RecoveryReadQuery(), deadline_ns=_deadline(owner))
        )
        try:
            assert await asyncio.to_thread(entered.wait, _WAIT_S)
            pending.cancel("original caller cancellation")
            await asyncio.sleep(0)
            assert not pending.done()
            assert not retired.is_set()
            release.set()
            if late_failure:
                with pytest.raises(BaseExceptionGroup) as grouped:
                    await pending
                cancelled, observed = grouped.value.exceptions
                assert isinstance(cancelled, asyncio.CancelledError)
                assert cancelled.args == ("original caller cancellation",)
                assert observed is failure
            else:
                with pytest.raises(asyncio.CancelledError) as cancelled_error:
                    await pending
                assert cancelled_error.value.args == ("original caller cancellation",)
            assert retired.is_set()
        finally:
            release.set()
            await asyncio.gather(pending, return_exceptions=True)
        monkeypatch.setattr(AuditLog, "verify_new", original_verify)
        assert (await repository.read(RecoveryReadQuery(), deadline_ns=_deadline(owner))).rows

    asyncio.run(scenario())


def test_actual_owner_close_retires_reader_before_its_error_returns(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        _publish(owner)
        entered, release, closing = Event(), Event(), Event()
        original_verify, original_close = AuditLog.verify_new, owner._reader.close

        def held(audit: AuditLog) -> AuditHead:
            result = original_verify(audit)
            entered.set()
            assert release.wait(_WAIT_S), "native read hold was not released"
            return result

        def close() -> None:
            assert owner.closed
            closing.set()
            original_close()

        monkeypatch.setattr(AuditLog, "verify_new", held)
        monkeypatch.setattr(owner._reader, "close", close)
        pending = asyncio.create_task(
            _repository(owner).read(RecoveryReadQuery(), deadline_ns=_deadline(owner))
        )
        shutdown: asyncio.Task[None] | None = None
        try:
            assert await asyncio.to_thread(entered.wait, _WAIT_S)
            shutdown = asyncio.create_task(asyncio.to_thread(owner.close))
            assert await asyncio.to_thread(closing.wait, _WAIT_S)
            release.set()
            with pytest.raises(TimeoutError):
                await pending
            await shutdown
            assert owner.closed
        finally:
            release.set()
            await asyncio.gather(pending, return_exceptions=True)
            if shutdown is not None:
                await shutdown

    asyncio.run(scenario())
