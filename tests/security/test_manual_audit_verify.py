"""FN21 manual verification over real Store; direct UID calls are policy DATA.

No installed/native Root or portal authentication is asserted. The actual Unix
peer control retains official uid1000 refusal, without replacing SO_PEERCRED.
"""

import asyncio
import io
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from threading import Event

import pytest
from pydantic import ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_admin_composition import runtime as runtime  # noqa: PLC0414 -- Original owned Store fixture.
from tests.unit.service.test_server import FakePublicHub, health
from trader.admin.audit.audit import Audit, AuditContext, AuditHead, AuditIntegrityError
from trader.admin.audit.verification import AuditVerification
from trader.admin.ctl import core
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.repos.admin import AdminReadError
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.admin_composition import compose_admin
from trader.sys.service.admin_reads import StoreAdminReads
from trader.sys.service.server import CoreServer
from trader_domain.admin_wire import (
    AuditVerifyRequest,
    Confirmation,
    ReadReply,
    RefusalCode,
    RefusedReply,
    VerbKind,
    decode_reply,
    decode_request,
    encode_reply,
    encode_request,
    rule_of,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_domain.health_wire import FRAME_HEADER_BYTES, WireError

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@pytest.fixture
def audit_owner(runtime: ExecutionStoreRuntime) -> WriterThread:
    return runtime.core_writer


def command() -> AuditVerifyRequest:
    return AuditVerifyRequest(v=1, request_id="manual-audit", verb="audit.verify")


def append(owner: WriterThread, action: str) -> AuditHead:
    return owner.call(
        lambda writer: Audit(writer, owner.clock).append(
            action, {"synthetic": action}, AuditContext("SYSTEM", "test.manual_audit")
        )
    )


def changes(owner: WriterThread) -> object:
    return owner.call(lambda writer: writer.query("SELECT total_changes()"))


def tamper(owner: WriterThread) -> None:
    with closing(sqlite3.connect(owner.settings.path)) as raw, raw:
        raw.execute("DROP TRIGGER audit_log_no_update")
        raw.execute("UPDATE audit_log SET action='changed' WHERE seq=1")


def test_each_manual_request_rechecks_the_complete_fresh_real_chain(
    runtime: ExecutionStoreRuntime,
    audit_owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        for action in ("ONE", "TWO", "THREE"):
            await asyncio.to_thread(append, audit_owner, action)
        checked: list[int] = []
        original = AuditLog._checked_row

        def witness(audit: AuditLog, head: AuditHead, values: tuple[object, ...]) -> AuditHead:
            checked.append(head.sequence)
            return original(audit, head, values)

        monkeypatch.setattr(AuditLog, "_checked_row", witness)
        verifier = AuditVerification(audit_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert verifier.core_owner is audit_owner
        api = await asyncio.to_thread(compose_admin, runtime, audit=verifier)
        before = await asyncio.to_thread(changes, audit_owner)
        first = await api.handle(0, command())
        assert type(first) is ReadReply
        assert checked == [0, 1, 2]
        assert await asyncio.to_thread(changes, audit_owner) == before
        previous = verifier.last_completed
        assert previous is not None
        assert previous.full
        assert dict(first.rows[0]) == {
            "database_name": "core.db",
            "sequence": 3,
            "row_hash": previous.head.row_hash,
            "verified_utc_ns": previous.verified_utc_ns,
            "elapsed_ns": previous.elapsed_ns,
            "full": True,
        }
        assert decode_reply(encode_reply(first)) == first
        expected = await asyncio.to_thread(append, audit_owner, "FOUR")
        clock = audit_owner.clock
        assert type(clock) is ManualClock
        clock.advance_ns(1)
        checked.clear()
        before = await asyncio.to_thread(changes, audit_owner)
        again = await api.handle(1002, command())
        assert type(again) is ReadReply
        assert checked == [0, 1, 2, 3]
        assert dict(again.rows[0])["row_hash"] == expected.row_hash
        assert dict(again.rows[0])["sequence"] == expected.sequence
        assert again.as_of_utc_ns > first.as_of_utc_ns
        assert verifier.last_completed is not previous
        assert await asyncio.to_thread(changes, audit_owner) == before

    asyncio.run(scenario())


def test_absent_owner_is_unavailable_and_peer_rules_run_before_a_read(
    runtime: ExecutionStoreRuntime,
    audit_owner: WriterThread,
) -> None:
    async def scenario() -> None:
        before = await asyncio.to_thread(changes, audit_owner)
        absent = await asyncio.to_thread(compose_admin, runtime)
        reply = await absent.handle(0, command())
        assert type(reply) is RefusedReply
        assert reply.code is RefusalCode.UNAVAILABLE
        verifier = AuditVerification(audit_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        api = await asyncio.to_thread(compose_admin, runtime, audit=verifier)
        rule = rule_of("audit.verify")
        assert rule is not None
        assert (rule.kind, rule.peers, rule.confirmation) == (
            VerbKind.READ,
            frozenset({0, 1002}),
            Confirmation.NONE,
        )
        for uid in (1000, 1001, 1003, 1010, 65534):
            refused = await api.handle(uid, command())
            assert type(refused) is RefusedReply
            assert refused.code is RefusalCode.PEER_REFUSED
        assert verifier.last_completed is None
        assert await asyncio.to_thread(changes, audit_owner) == before

    asyncio.run(scenario())


def test_another_real_store_verifier_cannot_be_composed_as_the_same_owner(
    audit_owner: WriterThread,
    tmp_path: Path,
) -> None:
    directory = tmp_path / "other-store"
    directory.mkdir()
    other = WriterThread(
        core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        audit_owner.clock,
    )
    try:
        verifier = AuditVerification(other, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        with pytest.raises(AdminReadError, match="ADMIN_AUDIT_OWNER_REQUIRED"):
            StoreAdminReads(audit_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, audit=verifier)
    finally:
        other.close()


def test_busy_and_cancelled_manual_read_retains_actual_completion_and_retires(
    audit_owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        expected = await asyncio.to_thread(append, audit_owner, "ONE")
        entered, release = Event(), Event()
        original = AuditLog._checked_row

        def held(audit: AuditLog, head: AuditHead, values: tuple[object, ...]) -> AuditHead:
            entered.set()
            if not release.wait(WAIT_S):
                raise TimeoutError("synthetic audit release absent")
            return original(audit, head, values)

        monkeypatch.setattr(AuditLog, "_checked_row", held)
        verifier = AuditVerification(audit_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        reads = StoreAdminReads(audit_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, audit=verifier)
        task = asyncio.create_task(reads.read(command()))
        try:
            assert await asyncio.to_thread(entered.wait, WAIT_S)
            assert await reads.read(command()) is None
            task.cancel()
            assert await reads.read(command()) is None
            assert not task.done()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await task
        finally:
            release.set()
            if not task.done():
                with pytest.raises(asyncio.CancelledError):
                    await task
        completed = verifier.last_completed
        assert completed is not None
        assert completed.head == expected
        assert completed.full
        result = await reads.read(command())
        assert result is not None
        assert verifier.last_completed is not completed

    asyncio.run(scenario())


def test_actual_chain_integrity_failure_reaches_only_the_closed_observer(
    audit_owner: WriterThread,
) -> None:
    async def scenario() -> None:
        await asyncio.to_thread(append, audit_owner, "ONE")
        verifier = AuditVerification(audit_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        previous = await verifier.verify(full=True)
        await asyncio.to_thread(tamper, audit_owner)
        seen: list[str] = []
        reads = StoreAdminReads(
            audit_owner,
            timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            audit=verifier,
            integrity=seen.append,
        )
        assert await reads.read(command()) is None
        assert seen == ["audit.verify"]
        assert verifier.last_completed is previous

    asyncio.run(scenario())


def test_cancelled_actual_integrity_failure_stays_visible_and_notifies_observer(
    audit_owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        await asyncio.to_thread(append, audit_owner, "ONE")
        verifier = AuditVerification(audit_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        previous = await verifier.verify(full=True)
        await asyncio.to_thread(tamper, audit_owner)
        entered, release = Event(), Event()
        original = AuditLog._checked_row

        def held(audit: AuditLog, head: AuditHead, values: tuple[object, ...]) -> AuditHead:
            entered.set()
            if not release.wait(WAIT_S):
                raise TimeoutError("synthetic audit release absent")
            return original(audit, head, values)

        monkeypatch.setattr(AuditLog, "_checked_row", held)
        seen: list[str] = []
        reads = StoreAdminReads(
            audit_owner,
            timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            audit=verifier,
            integrity=seen.append,
        )
        task = asyncio.create_task(reads.read(command()))
        try:
            assert await asyncio.to_thread(entered.wait, WAIT_S)
            task.cancel()
            release.set()
            with pytest.raises(BaseExceptionGroup) as failure:
                await task
        finally:
            release.set()
            if not task.done():
                with pytest.raises(BaseExceptionGroup):
                    await task
        assert failure.value.subgroup(asyncio.CancelledError) is not None
        assert failure.value.subgroup(AuditIntegrityError) is not None
        assert seen == ["audit.verify"]
        assert verifier.last_completed is previous

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "extra", [{"full": False}, {"mode": "incremental"}, {"checkpoint": 1}, {"confirmed": True}]
)
def test_manual_request_never_accepts_caller_mode_or_checkpoint(extra: dict[str, object]) -> None:
    request = command()
    assert decode_request(encode_request(request)) == request
    assert set(request.model_dump()) == {"v", "request_id", "verb"}
    payload = canonical_bytes({**request.model_dump(), **extra})
    with pytest.raises(WireError):
        decode_request(len(payload).to_bytes(FRAME_HEADER_BYTES, "big") + payload)


def test_only_the_exact_full_result_fields_round_trip(audit_owner: WriterThread) -> None:
    async def scenario() -> None:
        await asyncio.to_thread(append, audit_owner, "ONE")
        verifier = AuditVerification(audit_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        reads = StoreAdminReads(audit_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, audit=verifier)
        result = await reads.read(command())
        assert result is not None
        reply = ReadReply(
            v=1,
            request_id="result",
            verb="audit.verify",
            as_of_utc_ns=result.as_of_utc_ns,
            rows=result.rows,
        )
        assert decode_reply(encode_reply(reply)) == reply
        for field, value in [
            ("full", False),
            ("sequence", True),
            ("database_name", "paper.db"),
            ("row_hash", "z" * 64),
            ("elapsed_ns", -1),
        ]:
            changed = tuple(
                (name, value if name == field else item) for name, item in result.rows[0]
            )
            with pytest.raises(ValidationError):
                ReadReply.model_validate({**reply.model_dump(), "rows": (changed,)})
        with pytest.raises(ValidationError):
            ReadReply.model_validate(
                {**reply.model_dump(), "rows": ((*result.rows[0], ("extra", "refused")),)}
            )
        with pytest.raises(ValidationError):
            ReadReply.model_validate(
                {**reply.model_dump(), "as_of_utc_ns": result.as_of_utc_ns + 1}
            )

    asyncio.run(scenario())


def test_original_ctl_parser_and_renderer_use_a_genuine_fresh_full_result(
    audit_owner: WriterThread,
) -> None:
    async def scenario() -> None:
        await asyncio.to_thread(append, audit_owner, "ONE")
        arguments = core._parser().parse_args(
            ["--socket", "/run/trader/core.sock", "audit", "verify"]
        )
        request = core.build_request(arguments, "ctl-audit")
        assert type(request) is AuditVerifyRequest
        verifier = AuditVerification(audit_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        reads = StoreAdminReads(audit_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS, audit=verifier)
        result = await reads.read(request)
        assert result is not None
        reply = ReadReply(
            v=1,
            request_id=request.request_id,
            verb="audit.verify",
            as_of_utc_ns=result.as_of_utc_ns,
            rows=result.rows,
        )
        lines, status = core.render(decode_reply(encode_reply(reply)))
        assert status == core.EXIT_DONE
        assert len(lines) == 1
        assert "database_name=core.db" in lines[0]
        assert "full=yes" in lines[0]
        for words in (
            ["audit"],
            ["audit", "verify", "--full"],
            ["audit", "verify", "--checkpoint", "1"],
        ):
            assert (
                core.main(["--socket", "/run/trader/core.sock", *words], out=io.StringIO())
                == core.EXIT_USAGE
            )

    asyncio.run(scenario())


def test_actual_trader_peer_cannot_invoke_manual_verification_over_original_server(
    runtime: ExecutionStoreRuntime,
    audit_owner: WriterThread,
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        assert os.geteuid() == 1000
        verifier = AuditVerification(audit_owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        api = await asyncio.to_thread(compose_admin, runtime, audit=verifier)
        server = CoreServer(
            FakePublicHub(), health, path=tmp_path / "audit.sock", socket_gid=os.getgid(), admin=api
        )
        await server.start()
        try:
            with pytest.raises(
                (asyncio.IncompleteReadError, ConnectionResetError, BrokenPipeError)
            ):
                await core.exchange(server.path, command())
            assert verifier.last_completed is None
        finally:
            await server.close()
        assert not server.path.exists()

    asyncio.run(scenario())
