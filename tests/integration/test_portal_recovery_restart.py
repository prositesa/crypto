"""UNRUN native child-PID Core restart/read; no S12, PAPER, S11 or epoch proof.

One parent portal/client/application/custody owner survives two actual Core
processes over the same DB. Original ordinary-UID role values are DATA; actual
path/FD/SO_PEERCRED/EOF, pidfds, owned descendants and paired revocation remain.
This does not qualify installed UID1002, TLS, PID1 or an installed Core image.
"""

from __future__ import annotations

import asyncio
import json
import os
import select
import socket
import struct
import sys
from contextlib import AsyncExitStack, contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import DescendantOwner, run_owned
from tests.unit.config.support import row
from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_core_accounts import client_quiescent
from tests.unit.service.test_admin_composition import native_admin_settings
from tests.unit.service.test_recovery_factory import binding, original_row
from tests.unit.service.test_server import FakePublicHub, health
from tests.unit.store.test_portal_recovery import _census, _publish
from trader.admin.api import portal_recovery as recovery_api
from trader.config import build_settings
from trader.config.bootstrap import BootstrapConfig
from trader.config.keys import PHASE_5_JOURNAL_KEYS
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import admin_composition as composition
from trader.sys.service import server
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader_dash import core as portal_core
from trader_dash.core import PortalCoreClient, PortalCoreRefusedError
from trader_dash.portal_recovery_http import RECOVERY_READ_PATH
from trader_domain import admin_wire
from trader_domain.clock import SystemClock
from trader_domain.portal_devices import token_digest
from trader_domain.portal_recovery_wire import (
    RecoveryCursorV2,
    RecoveryQueryV2,
    RecoveryReadReplyV2,
    RecoveryReadRequestV2,
)

if TYPE_CHECKING:
    from collections.abc import Iterator
    from subprocess import CompletedProcess
    from types import FrameType

    from trader.config.settings import Settings
    from trader.store.writer_thread import WriterThread

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Linux Core/Unix owners")
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_IPC_BYTES = 64 * 1024
_PEER = struct.Struct("3i")
_ROOT = Path(__file__).resolve().parents[2]
_CHILD = """import asyncio,sys
sys.path[:0]=[sys.argv[1],sys.argv[1]+'/src']
from tests.integration.test_portal_recovery_restart import _child_main
asyncio.run(_child_main(sys.argv[2],sys.argv[3],sys.argv[4]))
"""


def _request(
    identity: str, *, limit: int = 64, cursor: RecoveryCursorV2 | None = None
) -> RecoveryReadRequestV2:
    return RecoveryReadRequestV2(
        v=2,
        request_id=identity,
        verb="recovery.observations",
        book="PAPER",
        query=RecoveryQueryV2(limit=limit, cursor=cursor),
    )


def _object(value: object) -> dict[str, object]:
    assert type(value) is dict
    assert all(type(key) is str for key in value)
    return cast("dict[str, object]", value)


async def _receive(reader: asyncio.StreamReader) -> dict[str, object] | None:
    async with asyncio.timeout(_WAIT_S):
        raw = await reader.readline()
    if not raw:
        return None
    assert raw.endswith(b"\n")
    assert len(raw) <= _IPC_BYTES
    return _object(json.loads(raw))


async def _send(writer: asyncio.StreamWriter, value: dict[str, object]) -> None:
    raw = json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("ascii") + b"\n"
    assert len(raw) <= _IPC_BYTES
    writer.write(raw)
    async with asyncio.timeout(_WAIT_S):
        await writer.drain()


async def _close_stream(writer: asyncio.StreamWriter) -> None:
    writer.close()
    async with asyncio.timeout(_WAIT_S):
        await writer.wait_closed()


async def _close_store(store: ExecutionStoreRuntime) -> None:
    await asyncio.to_thread(store.close)


@dataclass
class _Core:
    store: ExecutionStoreRuntime
    writer: WriterThread
    service: server.CoreServer
    halted: asyncio.Event
    cleanup: AsyncExitStack
    retirement: asyncio.Task[None] | None = field(default=None, repr=False)

    async def retire(self) -> None:
        self.halted.set()
        if self.retirement is None:
            self.retirement = asyncio.create_task(self.cleanup.aclose())
        await asyncio.wait_for(asyncio.shield(self.retirement), _WAIT_S)


async def _start_core(settings: Settings, path: Path) -> _Core:
    async with AsyncExitStack() as cleanup:
        store = ExecutionStoreRuntime(SystemClock(), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        cleanup.push_async_callback(_close_store, store)
        # No coroutine cancellation can abandon an in-flight opener before its
        # returned owner is registered; the enclosing run_owned bounds this PID.
        store.open_writer(
            core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
        )
        writer = store.core_writer
        bootstrap = ProductionExecutionBootstrap(settings, store)
        cleanup.push_async_callback(bootstrap.reap)
        factory = composition.AdminServerFactory(store, settings=settings, bootstrap=bootstrap)
        cleanup.push_async_callback(factory.reap)
        halted = asyncio.Event()
        factory.bind_lifetime(halted)
        endpoint = factory(
            FakePublicHub(),
            health,
            path=path,
            socket_gid=os.getgid(),
            allowed_uids=server.CORE_PEER_UIDS,
        )
        cleanup.push_async_callback(endpoint.close)
        lifetime = factory._lifetime
        assert type(lifetime) is composition._AdminLifetime
        async with asyncio.timeout(_WAIT_S):
            await asyncio.shield(lifetime._startup)
            binding(lifetime, store)
            await endpoint.start()
        return _Core(store, writer, endpoint, halted, cleanup.pop_all())


@contextmanager
def _role_data() -> Iterator[None]:
    uid = os.geteuid()
    spec = admin_wire.PORTAL_VERB_SPECS[admin_wire.PortalVerb.RECOVERY_OBSERVATIONS]
    assert spec.peers == frozenset({0, 1002})
    with pytest.MonkeyPatch.context() as roles:
        # Expected ordinary UID values only; no native peer/auth/path operation changes.
        roles.setattr(server, "PORTAL_PEER_UID", uid)
        roles.setattr(server, "CORE_PEER_UIDS", server.CORE_PEER_UIDS | {uid})
        roles.setattr(admin_wire, "PORTAL_PEERS", admin_wire.PORTAL_PEERS | {uid})
        specs = {
            **admin_wire.PORTAL_VERB_SPECS,
            admin_wire.PortalVerb.RECOVERY_OBSERVATIONS: replace(spec, peers=spec.peers | {uid}),
        }
        roles.setattr(admin_wire, "PORTAL_VERB_SPECS", specs)
        roles.setattr(recovery_api, "PORTAL_VERB_SPECS", specs)
        yield


async def _child_main(control_path: str, core_path: str, generation: str) -> None:
    reader, channel = await asyncio.wait_for(
        asyncio.open_unix_connection(control_path, limit=_IPC_BYTES), _WAIT_S
    )
    async with AsyncExitStack() as cleanup:
        cleanup.push_async_callback(_close_stream, channel)
        initial = await _receive(reader)
        assert initial is not None
        assert set(initial) == {"bootstrap"}
        bootstrap_json = initial["bootstrap"]
        assert type(bootstrap_json) is str
        # Only the original fixture's validated path/IPC/release DATA crosses this
        # private channel. No protected bootstrap file or credential is read/copied.
        bootstrap = BootstrapConfig.model_validate_json(bootstrap_json)
        key = next(key for key in PHASE_5_JOURNAL_KEYS if key.name == "exec.journal.db_timeout_ms")
        settings = build_settings(bootstrap, (row(key, str(FUNCTIONAL_JOURNAL_WAIT_MS)),))
        cleanup.enter_context(_role_data())
        emergency = Path(core_path).parent / "recovery-safety-parent" / "absent"
        roles = cleanup.enter_context(pytest.MonkeyPatch.context())
        roles.setattr(composition, "EMERGENCY_DIRECTORY", emergency)
        core = await _start_core(settings, Path(core_path))
        cleanup.push_async_callback(core.retire)
        identities = (
            ("before-restart-a", "before-restart-b")
            if generation == "first"
            else ("after-restart-c",)
        )
        assert generation in {"first", "second"}
        seeds = [
            original_row(core.writer, _publish(core.writer, identity)) for identity in identities
        ]
        await _send(channel, {"rows": seeds, "database": str(core.writer.settings.path)})
        while True:
            command = await _receive(reader)
            if command is None:
                return  # Actual parent EOF still physically retires all original owners.
            if command == {"op": "census"}:
                await _send(channel, {"census": repr(_census(core.writer))})
            else:
                assert command == {"op": "stop"}
                await core.retire()
                assert core.writer.closed
                assert core.service.active_clients == 0
                assert not core.service._writers
                assert not await asyncio.to_thread(Path(core_path).exists)
                await _send(channel, {"retired": True})
                return


@dataclass
class _CoreProcess:
    owner: DescendantOwner = field(default_factory=DescendantOwner)
    job: asyncio.Task[CompletedProcess[str]] | None = None
    reader: asyncio.StreamReader | None = None
    channel: asyncio.StreamWriter | None = None
    streams: list[asyncio.StreamWriter] = field(default_factory=list)
    pid: int = -1
    pidfd: int = -1
    retirement: asyncio.Task[None] | None = None

    async def start(
        self, settings: Settings, core_path: Path, control_path: Path, generation: str
    ) -> list[dict[str, object]]:
        accepted: asyncio.Future[None] = asyncio.get_running_loop().create_future()

        def connected(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            self.streams.append(writer)
            if accepted.done():
                writer.close()
            else:
                self.reader, self.channel = reader, writer
                accepted.set_result(None)

        listener = await asyncio.start_unix_server(connected, path=control_path, limit=_IPC_BYTES)
        try:
            command = [
                sys.executable,
                "-I",
                "-X",
                "utf8",
                "-c",
                _CHILD,
                str(_ROOT),
                str(control_path),
                str(core_path),
                generation,
            ]
            self.job = asyncio.create_task(
                asyncio.to_thread(
                    run_owned,
                    command,
                    owner=self.owner,
                    timeout_s=_WAIT_S,
                )
            )
            done, _pending = await asyncio.wait(
                (accepted, self.job), timeout=_WAIT_S, return_when=asyncio.FIRST_COMPLETED
            )
            assert done, "owned Core child did not connect within the functional bound"
            if self.job in done:
                self.job.result().check_returncode()
                raise AssertionError("Core child exited before its private control connection")
            assert self.channel is not None
            native = self.channel.get_extra_info("socket")
            assert native is not None
            self.pid, uid, _gid = _PEER.unpack(
                native.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _PEER.size)
            )
            assert uid == os.geteuid()
            assert self.pid != os.getpid()
            self.pidfd = os.pidfd_open(self.pid)
            assert not select.select([self.pidfd], [], [], 0)[0]
            assert self.pid in _owned_pids(self.owner)
            await _send(self.channel, {"bootstrap": settings.bootstrap.model_dump_json()})
            response = await self.receive()
            assert response["database"] == str(
                core_database_settings(settings.bootstrap.data_path()).path
            )
            seeds = response["rows"]
            assert type(seeds) is list
            return [_object(seed) for seed in seeds]
        finally:
            listener.close()
            await listener.wait_closed()

    async def receive(self) -> dict[str, object]:
        assert self.reader is not None
        response = await _receive(self.reader)
        assert response is not None, "Core child closed its private control channel"
        return response

    async def census(self) -> object:
        assert self.channel is not None
        await _send(self.channel, {"op": "census"})
        response = await self.receive()
        assert set(response) == {"census"}
        return response["census"]

    async def retire(self) -> None:
        if self.retirement is None:
            self.retirement = asyncio.create_task(self._retire())
        await asyncio.shield(self.retirement)

    async def _retire(self) -> None:
        failures: list[BaseException] = []
        try:
            if self.job is not None and not self.job.done() and self.channel is not None:
                await _send(self.channel, {"op": "stop"})
                assert await self.receive() == {"retired": True}
                assert self.reader is not None
                async with asyncio.timeout(_WAIT_S):
                    assert await self.reader.read() == b""
        except BaseException as error:  # noqa: BLE001 -- Preserve protocol and all physical cleanup failures.
            failures.append(error)
        for stream in self.streams:
            try:
                await _close_stream(stream)
            except BaseException as error:  # noqa: BLE001 -- Every owned channel must still be attempted.
                failures.append(error)
        await self._join(failures)
        try:
            self.owner.close()
        except BaseException as error:  # noqa: BLE001 -- Preserve original owner cleanup failures.
            failures.append(error)
        finally:
            if self.pidfd >= 0:
                descriptor, self.pidfd = self.pidfd, -1
                try:
                    os.close(descriptor)
                except OSError as error:
                    failures.append(error)
        if failures:
            raise BaseExceptionGroup("owned Core process cleanup failures", failures)

    async def _join(self, failures: list[BaseException]) -> None:
        if failures and self.job is not None and not self.job.done():
            try:
                self.owner.stop()  # Original bounded cleanup after failed graceful stop.
            except BaseException as error:  # noqa: BLE001 -- Still observe the retained worker's actual result.
                failures.append(error)
        try:
            if self.job is not None:
                # run_owned owns its functional timer, captures, cleanup and real
                # wait. Never cancel this actual worker future.
                result = await asyncio.shield(self.job)
                result.check_returncode()
        except BaseException as error:  # noqa: BLE001 -- Original stdout/stderr and wait errors remain visible.
            failures.append(error)
        try:
            if self.pidfd >= 0:
                assert select.select([self.pidfd], [], [], 0)[0] == [self.pidfd]
            assert not _owned_pids(self.owner)
        except BaseException as error:  # noqa: BLE001 -- Terminal and custody failures cannot hide child errors.
            failures.append(error)


def _owned_pids(owner: DescendantOwner) -> set[int]:
    handles = owner.handles()
    try:
        return {
            int(line.split()[1])
            for fd in handles
            for line in Path(f"/proc/self/fdinfo/{fd}").read_text(encoding="ascii").splitlines()
            if line.startswith("Pid:\t")
        }
    finally:
        for descriptor in handles:
            os.close(descriptor)


@contextmanager
def _native_peers(observed: list[int]) -> Iterator[None]:
    previous = sys.getprofile()

    def returned(frame: FrameType, event: str, value: object) -> None:
        if (
            frame.f_code is portal_core._peer.__code__
            and event == "return"
            and type(value) is tuple
        ):
            pid = value[3]
            assert type(pid) is int
            observed.append(pid)

    sys.setprofile(returned)  # Observe the original SO_PEERCRED result; replace no auth operation.
    try:
        yield
    finally:
        sys.setprofile(previous)


def _assert_new_peers(peers: list[int], before: int, pid: int) -> int:
    assert peers[before:]
    assert set(peers[before:]) == {pid}
    return len(peers)


def _assert_seed_cut(reply: RecoveryReadReplyV2, seed: dict[str, object]) -> None:
    assert reply.cut.audit_sequence == seed["audit_sequence"]
    assert reply.cut.row_hash == seed["audit_row_hash"]
    assert reply.cut.outbox_sequence == seed["outbox_sequence"]
    assert reply.cut.audit_sequence != reply.cut.outbox_sequence


def test_same_portal_client_reconnects_after_core_restart_with_retained_dual_cut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    compile(_CHILD, "<portal-recovery-Core-child>", "exec")
    settings = native_admin_settings(tmp_path)
    parent = tmp_path / "recovery-safety-parent"
    parent.mkdir(mode=0o700)
    asyncio.run(_restart_case(tmp_path, monkeypatch, settings))


async def _restart_case(  # noqa: PLR0915 -- One actual child restart keeps the same portal, cut, peer and custody owners.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    cores: list[_CoreProcess] = []
    peers: list[int] = []
    async with reads.http_data(tmp_path, monkeypatch) as portal:
        await portal.native.service.close()
        client = portal.native.client
        assert type(client) is PortalCoreClient
        try:
            with _native_peers(peers):
                first = _CoreProcess()
                cores.append(first)
                expected_a, expected_b = await first.start(
                    settings, portal.native.path, tmp_path / "r0.sock", "first"
                )
                cookie, _csrf = await portal.pair()
                before = await first.census()
                page = await client.read_recovery(_request("before-stop", limit=1))
                assert isinstance(page, RecoveryReadReplyV2)
                assert [value.model_dump(mode="json") for value in page.rows] == [expected_a]
                _assert_seed_cut(page, expected_b)
                cursor = page.next_cursor
                assert cursor is not None
                assert cursor.after_outbox_sequence == expected_a["outbox_sequence"]
                assert cursor.after_audit_sequence == expected_a["audit_sequence"]
                assert cursor.after_audit_sequence != cursor.after_outbox_sequence
                assert peers
                assert set(peers) == {first.pid}
                first_peers = tuple(peers)
                assert await first.census() == before
                client_quiescent(client)

                await first.retire()
                assert first.job is not None
                assert first.job.done()
                assert first.owner.closed
                assert not portal.native.path.exists()
                assert portal.native.client is client
                assert not client._closed
                with pytest.raises(PortalCoreRefusedError):
                    await client.read_recovery(_request("core-gap", cursor=cursor))
                assert tuple(peers) == first_peers
                client_quiescent(client)

                second = _CoreProcess()
                cores.append(second)
                (expected_c,) = await second.start(
                    settings, portal.native.path, tmp_path / "r1.sock", "second"
                )
                # The old held pidfd was observed terminal before this launch;
                # numeric PID inequality is not needed (the kernel may reuse IDs).
                resumed_before = await second.census()
                peer_count = len(peers)
                continued = await client.read_recovery(
                    _request("retained-cut", limit=2, cursor=cursor)
                )
                assert isinstance(continued, RecoveryReadReplyV2)
                assert continued.cut == page.cut
                assert [value.model_dump(mode="json") for value in continued.rows] == [expected_b]
                assert continued.next_cursor is None
                peer_count = _assert_new_peers(peers, peer_count, second.pid)
                fresh = await client.read_recovery(_request("fresh-cut"))
                assert isinstance(fresh, RecoveryReadReplyV2)
                assert [value.model_dump(mode="json") for value in fresh.rows] == [
                    expected_a,
                    expected_b,
                    expected_c,
                ]
                _assert_seed_cut(fresh, expected_c)
                assert fresh.cut.outbox_sequence > page.cut.outbox_sequence
                assert fresh.rows[-1].observation.recovery_id == "after-restart-c"
                assert fresh.rows[-1].observation.publication_id == "opaque association"
                assert fresh.rows[-1].event_id == expected_c["event_id"]
                assert fresh.rows[-1].event_id != fresh.rows[-1].observation.publication_id
                peer_count = _assert_new_peers(peers, peer_count, second.pid)
                assert portal.native.client is client
                assert await second.census() == resumed_before
                client_quiescent(client)

                http = await reads.exchange(portal.application, RECOVERY_READ_PATH, cookie=cookie)
                assert http.status == 200
                assert json.loads(http.body)["data"]["rows"] == [expected_a, expected_b, expected_c]
                _assert_new_peers(peers, peer_count, second.pid)
                http_peers = tuple(peers)
                portal.custody.revoke(token_digest(cookie.split("=", 1)[1]))
                revoked_before = await second.census()
                revoked = await reads.exchange(
                    portal.application, RECOVERY_READ_PATH, cookie=cookie
                )
                assert revoked.status == 403
                assert b"after-restart-c" not in revoked.body
                assert tuple(peers) == http_peers
                assert await second.census() == revoked_before
                client_quiescent(client)
        finally:
            failures: list[BaseException] = []
            for core in reversed(cores):
                try:
                    await core.retire()
                except BaseException as error:  # noqa: BLE001 -- Join both actual process owners and preserve every failure.
                    failures.append(error)
            if failures:
                raise BaseExceptionGroup("Core restart cleanup failures", failures)
