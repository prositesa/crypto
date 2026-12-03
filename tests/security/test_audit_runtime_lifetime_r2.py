"""FN21 R2 genuine Store/API/server lifecycle DATA, not native authentication.

The original MemoryWriter and private _answer_admin use direct UID1002 policy
DATA. Clients are explicitly registered in the original server sets solely to
exercise its unmodified cancel/gather barrier; _accept, transport, SO_PEERCRED,
HUMAN authority and installed IMAGE custody are not asserted.
"""

import asyncio
import os
from pathlib import Path
from threading import Event
from typing import cast

import pytest

from tests.security.test_audit_runtime_binding import _retire, _seed
from tests.security.test_manual_audit_verify import command, tamper
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_production_execution_inputs import VaultStateData
from tests.unit.service.test_server import FakePublicHub, MemoryWriter, health
from trader.admin.audit.audit import AuditHead, AuditIntegrityError
from trader.admin.audit.verification import (
    DAILY_OFFSET_NS,
    DAY_NS,
    AuditVerification,
    VerificationBusyError,
    VerificationReceipt,
)
from trader.config.keys import PHASE_5_JOURNAL_KEYS
from trader.store.audit_db import AuditLog
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.admin_composition import compose_admin
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.server import CoreServer
from trader_domain.admin_wire import ReadReply, RefusalCode, RefusedReply, decode_reply
from trader_domain.clock import ManualClock

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _completed(verifier: AuditVerification) -> VerificationReceipt | None:
    """Read the same mutable owner's receipt afresh across an await."""
    return verifier.last_completed


def _owners(
    directory: Path,
) -> tuple[ProductionExecutionBootstrap, ExecutionStoreRuntime, VaultStateData, Path]:
    settings = settings_at(directory)
    journal_key = next(
        key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms"
    )
    journal_ms = settings.get(journal_key)
    assert type(journal_ms) is int
    # Reuse the original fixture's distinct explicit SQL budget, never a production calibration.
    assert 0 < journal_ms < FUNCTIONAL_JOURNAL_WAIT_MS
    store = ExecutionStoreRuntime(
        ManualClock(DAY_NS + DAILY_OFFSET_NS), journal_timeout_ms=journal_ms
    )
    bootstrap = ProductionExecutionBootstrap(settings, store)
    anchors = directory / "anchors"
    anchors.mkdir()
    bootstrap.configure_audit(
        verify_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        anchor_directory=anchors,
        anchor_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        mail_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    vault = VaultStateData()
    vault.release.set()
    return bootstrap, store, vault, anchors


def _client(server: CoreServer) -> tuple[asyncio.Task[None], MemoryWriter]:
    """Original private handler/sets only; no accepted/native peer is fabricated."""
    writer = MemoryWriter()
    stream = cast("asyncio.StreamWriter", writer)
    task = asyncio.create_task(server._answer_admin(stream, 1002, command()))
    server._tasks.add(task)
    task.add_done_callback(server._tasks.discard)
    server._writers.add(stream)
    return task, writer


def test_manual_full_read_uses_same_verifier_budget_beyond_distinct_sql_deadline(  # noqa: PLR0915 -- Preserve the original causal async body under the synchronous test driver.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- One actual Store/API/server budget and cleanup lifetime.
        bootstrap, store, vault, _anchors = _owners(tmp_path)
        entered, release = Event(), Event()
        original = AuditLog._checked_row

        def held(audit: AuditLog, head: AuditHead, values: tuple[object, ...]) -> AuditHead:
            entered.set()
            if not release.wait(WAIT_S):
                raise TimeoutError("synthetic audit release absent")
            return original(audit, head, values)

        server: CoreServer | None = None
        client: asyncio.Task[None] | None = None
        timer: asyncio.TimerHandle | None = None
        try:
            await bootstrap.prepare(vault)
            verifier = bootstrap.metadata_audit()
            assert type(verifier) is AuditVerification
            writer = verifier.core_owner
            assert writer is await asyncio.to_thread(lambda: store.core_writer)
            await asyncio.to_thread(_seed, writer)
            api = await asyncio.to_thread(compose_admin, store, audit=verifier)
            server = CoreServer(
                FakePublicHub(),
                health,
                path=tmp_path / "audit.sock",
                socket_gid=os.getgid(),
                admin=api,
            )
            server.before_disposal(bootstrap.reap)
            monkeypatch.setattr(AuditLog, "_checked_row", held)
            client, output = _client(server)
            assert await asyncio.to_thread(entered.wait, WAIT_S)
            # The exact original J expires before release. Old outer-J cancellation
            # completes the real read but converts its valid result to UNAVAILABLE.
            sql_deadline = asyncio.Event()
            timer = asyncio.get_running_loop().call_later(
                store.journal_timeout_ms / 1000, sql_deadline.set
            )
            await asyncio.wait_for(sql_deadline.wait(), timeout=WAIT_S)
            assert not client.done()
            assert _completed(verifier) is None
            release.set()
            await asyncio.wait_for(asyncio.shield(client), timeout=WAIT_S)
            reply = decode_reply(b"".join(output.data))
            assert type(reply) is ReadReply
            receipt = verifier.last_completed
            assert receipt is not None
            assert receipt.full
            assert dict(reply.rows[0])["row_hash"] == receipt.head.row_hash
            assert reply.as_of_utc_ns == receipt.verified_utc_ns
            assert verifier.retained_failure is None
            assert verifier is bootstrap.metadata_audit()
            await server.close()
            assert output.closed
            assert server.active_clients == 0
            assert not server.shutdown_debt
            assert bootstrap.workers_retired
        finally:
            if timer is not None:
                timer.cancel()
            release.set()
            if client is not None:
                await asyncio.gather(client, return_exceptions=True)
            try:
                if server is not None:
                    await server.close()
            finally:
                await _retire(bootstrap, store)

    asyncio.run(scenario())


def test_original_client_gather_drains_and_reap_observes_one_sticky_actual_failure(  # noqa: PLR0915 -- Preserve the original causal async body under the synchronous test driver.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- One actual cancelled client, physical read and retained owner retirement.
        bootstrap, store, vault, _anchors = _owners(tmp_path)
        entered, release = Event(), Event()
        original = AuditLog._checked_row
        checked: list[int] = []

        def held(audit: AuditLog, head: AuditHead, values: tuple[object, ...]) -> AuditHead:
            checked.append(head.sequence)
            entered.set()
            if not release.wait(WAIT_S):
                raise TimeoutError("synthetic audit release absent")
            return original(audit, head, values)

        server: CoreServer | None = None
        client: asyncio.Task[None] | None = None
        close: asyncio.Task[None] | None = None
        close_failure: BaseExceptionGroup[BaseException] | None = None
        try:
            await bootstrap.prepare(vault)
            verifier = bootstrap.metadata_audit()
            assert type(verifier) is AuditVerification
            writer = verifier.core_owner
            await asyncio.to_thread(_seed, writer)
            previous = await verifier.verify(full=True)
            await asyncio.to_thread(tamper, writer)
            seen: list[str] = []
            api = await asyncio.to_thread(
                compose_admin, store, audit=verifier, integrity=seen.append
            )
            server = CoreServer(
                FakePublicHub(),
                health,
                path=tmp_path / "audit.sock",
                socket_gid=os.getgid(),
                admin=api,
            )
            server.before_disposal(bootstrap.reap)
            monkeypatch.setattr(AuditLog, "_checked_row", held)
            client, output = _client(server)
            assert await asyncio.to_thread(entered.wait, WAIT_S)
            close = asyncio.create_task(server.close())
            # Exactly two scheduler turns let close create its retained cleanup task
            # and that original task cancel clients before it awaits their gather.
            await asyncio.sleep(0)  # guard-ok: one fixed server-close scheduling turn.
            await asyncio.sleep(0)  # guard-ok: one fixed retained-cleanup scheduling turn.
            assert client.cancelling()
            assert not close.done()
            assert not writer.closed
            release.set()
            with pytest.raises(BaseExceptionGroup) as observed:
                await asyncio.wait_for(asyncio.shield(close), timeout=WAIT_S)
            close_failure = observed.value
            retained = verifier.retained_failure
            assert retained is not None
            assert len(retained.exceptions) == 2
            assert isinstance(retained.exceptions[0], asyncio.CancelledError)
            assert isinstance(retained.exceptions[1], AuditIntegrityError)
            assert seen == ["audit.verify"]
            assert client.done()
            assert client.exception() is retained
            assert output.closed
            assert output.data == []
            assert server.active_clients == 0
            assert server.shutdown_debt
            assert close_failure.subgroup(AuditIntegrityError) is not None
            assert close_failure.subgroup(asyncio.CancelledError) is not None
            assert bootstrap.workers_retired
            assert verifier.last_completed is previous
            before = tuple(checked)
            for _ in range(3):
                refused = await api.handle(1002, command())
                assert type(refused) is RefusedReply
                assert refused.code is RefusalCode.UNAVAILABLE
                with pytest.raises(
                    VerificationBusyError, match="AUDIT_VERIFICATION_RETIREMENT_REQUIRED"
                ):
                    await verifier.verify(full=True)
                assert verifier.retained_failure is retained
                assert tuple(checked) == before
                assert len(retained.exceptions) == 2
            assert not writer.closed
        finally:
            release.set()
            if client is not None:
                await asyncio.gather(client, return_exceptions=True)
            if close is not None:
                await asyncio.gather(close, return_exceptions=True)
            try:
                if server is not None:
                    if close_failure is None:
                        await server.close()
                    else:
                        with pytest.raises(BaseExceptionGroup) as again:
                            await server.close()
                        assert again.value is close_failure
            finally:
                if close_failure is None:
                    await _retire(bootstrap, store)
                else:
                    with pytest.raises(BaseExceptionGroup) as retirement:
                        await _retire(bootstrap, store)
                    assert retirement.value.subgroup(AuditIntegrityError) is not None

    asyncio.run(scenario())
