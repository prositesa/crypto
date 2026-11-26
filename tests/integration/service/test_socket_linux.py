"""L8 native Linux sockets. Actual UID selects allow/refuse; no identity patch or skip.

Ordinary gate UID1000 MUST refuse. ROOT also runs this exact source in its
separate real allowed-UID packet before claiming positive authentication.
The recorded-stream case keeps the actual Phase3 MarketHub running over its
recorded transport, then crosses a real local AF_UNIX client connection.
"""

import asyncio
import json
import logging
import os
import socket
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, cast

from tests.integration.marketdata.recording import load_recording
from tests.integration.marketdata.replay import Replay
from tests.unit.service.test_server import FakePublicHub, health, receive
from trader.sys.service.server import CORE_PEER_UIDS, CoreServer, peer_identity
from trader_domain.clock import NS_PER_MS
from trader_domain.health_wire import (
    FRAME_HEADER_BYTES,
    MAX_FRAME_BYTES,
    HealthReply,
    HealthRequest,
    SnapshotReply,
    SnapshotRequest,
    encode_request,
)

if TYPE_CHECKING:
    from trader.sys.service.tool_intake import ToolIntake


def test_socketpair_observes_real_kernel_pid_uid_and_gid() -> None:
    left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        observed = peer_identity(left)
        assert observed.pid == os.getpid()
        assert observed.uid == os.geteuid()
        assert observed.gid == os.getegid()
        assert peer_identity(right) == observed
    finally:
        left.close()
        right.close()


async def refusal(reader: asyncio.StreamReader) -> None:
    try:
        async with asyncio.timeout(2):
            data = await reader.read()
    except ConnectionResetError:
        data = b""
    assert data == b""


def test_actual_kernel_uid_controls_health_before_any_request_body(tmp_path: Path) -> None:
    async def case() -> None:
        hub = FakePublicHub()
        service = CoreServer(hub, health, path=tmp_path / "core.sock", socket_gid=os.getegid())
        await service.start()
        writer: asyncio.StreamWriter | None = None
        try:
            reader, writer = await asyncio.open_unix_connection(service.path)
            allowed = os.geteuid() in CORE_PEER_UIDS
            if allowed:
                writer.write(encode_request(HealthRequest(v=1, request_id="native", verb="health")))
                await writer.drain()
                reply = await receive(reader)
                assert isinstance(reply, HealthReply)
                assert reply.health == health()
                assert hub.health_reads == 1
            else:
                # Send no body. Kernel refusal must close without waiting for a header.
                await refusal(reader)
                assert hub.health_reads == 0
                assert hub.view_reads == 0
            logging.getLogger(__name__).info(
                "CORE-IPC-NATIVE-PEER %s",
                json.dumps(
                    {
                        "pid": os.getpid(),
                        "uid": os.geteuid(),
                        "gid": os.getegid(),
                        "allowed": allowed,
                        "health_calls": hub.health_reads,
                        "body_sent": allowed,
                    }
                ),
            )
        finally:
            if writer is not None:
                writer.close()
                with suppress(ConnectionResetError):
                    await writer.wait_closed()
            await service.close()
            assert service.active_clients == 0
            assert not service.path.exists()

    asyncio.run(case())


def test_phase3_recorded_frames_reach_the_actual_local_socket_client(tmp_path: Path) -> None:
    recording = load_recording("weekend").restricted({"BTCUSDT", "ETHUSDT"})
    replay = Replay(recording, until_ms=6_000)

    async def case() -> None:
        rig = replay.rig
        hub = rig.hub
        service = CoreServer(hub, health, path=tmp_path / "core.sock", socket_gid=os.getegid())
        await hub.start()
        writer: asyncio.StreamWriter | None = None
        try:
            index = 0
            for target in range(0, 6_001, 250):
                await rig.driver.advance((target - replay.now_ms) * NS_PER_MS)
                while index < len(replay.frames) and replay.frames[index].t_ms <= target:
                    replay.deliver(replay.frames[index])
                    index += 1
            await rig.driver.settle()
            assert replay.delivered > 0
            native = hub.view.symbol("BTCUSDT")
            assert native is not None
            assert native.top is not None
            await service.start()
            reader, writer = await asyncio.open_unix_connection(service.path)
            allowed = os.geteuid() in CORE_PEER_UIDS
            if allowed:
                writer.write(
                    encode_request(
                        SnapshotRequest(
                            v=1, request_id="recorded", verb="market.snapshot", symbols=("BTCUSDT",)
                        )
                    )
                )
                await writer.drain()
                reply = await receive(reader)
                assert isinstance(reply, SnapshotReply)
                assert reply.rows[0].snapshot == native
                assert reply.rows[0].snapshot is not None
                assert reply.rows[0].snapshot.top == native.top
                assert reply.rows[0].verdict == hub.view.verdict("BTCUSDT")
                assert reply.global_verdict == hub.view.global_verdict()
            else:
                await refusal(reader)
            logging.getLogger(__name__).info(
                "CORE-IPC-RECORDED %s",
                json.dumps(
                    {
                        "uid": os.geteuid(),
                        "allowed": allowed,
                        "delivered_recorded_frames": replay.delivered,
                        "actual_native_top": native.top.update_id,
                        "positive_socket_data_proven": allowed,
                    }
                ),
            )
        finally:
            if writer is not None:
                writer.close()
                with suppress(ConnectionResetError):
                    await writer.wait_closed()
            await service.close()
            await hub.stop()
            assert hub.live_tasks == 0
            assert service.active_clients == 0

    asyncio.run(case())


def _run_e18_core_endpoints(control: socket.socket, ready: int, base: Path) -> None:
    """Fixed broker child after actual Core1001 drop; no provider/risk/Store is created."""
    import stat  # noqa: PLC0415 -- Native fixture only, after UID drop.

    from scripts.linux_uid_peer_fixture import E18_CASE, _send  # noqa: PLC0415

    from trader.sys.service.server import ToolServer  # noqa: PLC0415

    class UnusedIntake:
        calls = 0
        closed = False

        async def handle(self, _request: object) -> object:
            self.calls += 1
            raise AssertionError("UID/DAC fixture must not reach risk or provider admission")

        def close(self) -> None:
            self.closed = True

    async def case() -> None:
        assert os.getresuid() == os.getresgid() == (1001, 1001, 1001)
        assert os.getgroups() == [1004]
        hub, intake = FakePublicHub(), UnusedIntake()
        core = CoreServer(hub, health, path=base / "core/core.sock", socket_gid=1004)
        tool = ToolServer(
            hub, health, path=base / "tool/tool.sock", intake=cast("ToolIntake", intake)
        )
        try:
            await core.start()
            await tool.start()
            for path, uid, gid, mode in (
                (core.path.parent, 1001, 1004, 0o750),
                (core.path, 1001, 1004, 0o660),
                (tool.path.parent, 1001, 1001, 0o711),
                (tool.path, 1001, 1001, 0o666),
            ):
                info = path.lstat()
                assert (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (uid, gid, mode)
            os.write(ready, b"R")
            os.close(ready)
            # Positional-only socket API. Nonblocking await of only the owned control channel.
            control.setblocking(False)  # noqa: FBT003
            assert await asyncio.get_running_loop().sock_recv(control, 1) == b""
        finally:
            try:
                await tool.close()
            finally:
                await core.close()
        assert core.active_clients == tool.active_clients == 0
        assert not core.path.exists()
        assert not tool.path.exists()
        assert hub.health_reads == 1  # Root positive health only.
        assert hub.view_reads == 0
        assert intake.calls == 0
        assert intake.closed
        # Positional-only socket API. Blocking final receipt on only the owned control channel.
        control.setblocking(True)  # noqa: FBT003
        _send(
            control,
            {
                "case": E18_CASE,
                "closed": True,
                "health_reads": hub.health_reads,
                "intake_calls": intake.calls,
                "active_clients": 0,
            },
        )

    asyncio.run(case())


# Keep one native case, its primary failure, and the same owned retirement together.
def test_real_uid1000_reaches_core_owned_tool_but_not_core_socket() -> None:  # noqa: PLR0915
    """Original C4/E18: real pathname DAC and SO_PEERCRED, never abstract peer credit."""
    import errno  # noqa: PLC0415 -- Linux native fixture.
    import stat  # noqa: PLC0415

    import pytest  # noqa: PLC0415
    from scripts.linux_uid_peer_fixture import (  # noqa: PLC0415
        E18_DIRECTORY,
        start_e18_endpoints,
    )

    from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: PLC0415
    from trader_domain.tool_wire import ToolErrorCode, decode_reply  # noqa: PLC0415

    assert os.getresuid() == os.getresgid() == (1000, 1000, 1000)
    assert os.getgroups() == []
    assert 1004 not in os.getgroups()
    owner = start_e18_endpoints()
    primary: BaseException | None = None
    try:
        pid = owner.ready()  # Root has already made a real successful Core health request.
        tool = E18_DIRECTORY / "tool/tool.sock"
        info = tool.parent.lstat()
        assert (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (1001, 1001, 0o711)
        with pytest.raises(PermissionError) as denied:
            os.open(tool.parent / "forbidden-create", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        assert denied.value.errno == errno.EACCES

        async def probe() -> None:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                reader, writer = await asyncio.open_unix_connection(tool)
                try:
                    native = cast("socket.socket", writer.get_extra_info("socket"))
                    observed = peer_identity(native)
                    assert (observed.pid, observed.uid, observed.gid) == (pid, 1001, 1001)
                    # Valid original framing, foreign verb: the real TOOL codec answers.
                    # UID1000 crossed DAC and actual kernel admission.
                    # No backend is needed for this transport check.
                    writer.write(
                        encode_request(HealthRequest(v=1, request_id="tool-dac", verb="health"))
                    )
                    await writer.drain()
                    header = await reader.readexactly(FRAME_HEADER_BYTES)
                    size = int.from_bytes(header, "big")
                    assert 0 < size <= MAX_FRAME_BYTES
                    reply = decode_reply(header + await reader.readexactly(size))
                    assert reply.error is ToolErrorCode.BAD_REQUEST
                    assert reply.risk is None
                    assert reply.execution is None
                finally:
                    writer.close()
                    await writer.wait_closed()

        asyncio.run(probe())
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as forbidden:
            forbidden.settimeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            with pytest.raises(PermissionError) as denied:
                forbidden.connect(str(E18_DIRECTORY / "core/core.sock"))
            assert denied.value.errno == errno.EACCES  # Not ENOENT/ECONNREFUSED or application EOF.
    except BaseException as error:
        primary = error
        raise
    finally:
        try:
            closed = owner.close()
            assert closed is not None
            assert closed["health_reads"] == 1
            assert closed["intake_calls"] == 0
            assert (
                not E18_DIRECTORY.exists()
            )  # Root reaped the child and removed only its namespace.
        except BaseException as error:
            if primary is not None:
                raise BaseExceptionGroup(
                    "E18 primary and owned retirement failures", [primary, error]
                ) from None
            raise
