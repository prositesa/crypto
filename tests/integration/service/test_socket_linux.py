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

from tests.integration.marketdata.recording import load_recording
from tests.integration.marketdata.replay import Replay
from tests.unit.service.test_server import FakePublicHub, health, receive

from trader.sys.service.server import CORE_PEER_UIDS, CoreServer, peer_identity
from trader_domain.clock import NS_PER_MS
from trader_domain.health_wire import (
    HealthReply,
    HealthRequest,
    SnapshotReply,
    SnapshotRequest,
    encode_request,
)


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
