"""Review-only Linux witness tests (scratch; never committed).

They drive the whole SignedVenueClient.write path, which the existing tests enter only
in parts. They pass on the original PR20 source.
"""

import asyncio
import struct
from pathlib import Path

import pytest

from tests.unit.adapters.binance.test_trade_face import declared, expected_order, rig
from tests.unit.config.support import valid_bootstrap
from tests.unit.execution.test_venue_models import order
from tests.unit.transport.test_sbox_client import ProfileData, _admission, _reply, _request
from trader.adapters.base import sbox_client
from trader.adapters.base.license import software_phase_check
from trader.adapters.base.sbox_client import (
    ChannelFailureError,
    ChannelLimits,
    ChannelPhase,
    ChannelProfile,
    ClientRefusedError,
    ImagePeerPin,
    PeerMode,
    SignedVenueClient,
    request_frame,
)
from trader.adapters.binance.license import software_live_lock
from trader.config import Settings, build_settings
from trader_domain.clock import ManualClock
from trader_domain.outcomes import OutcomeClass


def _profile() -> ProfileData:
    return ProfileData(
        ChannelProfile(ImagePeerPin(PeerMode.UID, 1010), ChannelLimits(100, 1000, 65536))
    )


def test_w7_full_write_path_refuses_wrong_peer_before_any_request_byte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def check() -> None:
        seen: list[bytes] = []
        done = asyncio.Event()

        async def server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                header = await reader.read(4)
                seen.append(header)
                if len(header) == 4:
                    seen.append(await reader.read(struct.unpack("!I", header)[0]))
            finally:
                writer.close()
                await writer.wait_closed()
                done.set()

        path = tmp_path / "sbox.sock"
        listener = await asyncio.start_unix_server(server, path=str(path))
        monkeypatch.setattr(sbox_client, "_SOCKET_PATH", str(path))
        try:
            client = SignedVenueClient(
                ManualClock(0), profile_source=_profile(), live_lock=_admission()
            )
            with pytest.raises(ClientRefusedError, match="PEER_REFUSED"):
                await client.write(_request(), deadline_ns=2000000000)
            await asyncio.wait_for(done.wait(), timeout=2)
            assert seen == [b""]
        finally:
            listener.close()
            await listener.wait_closed()

    asyncio.run(check())


def test_w8_reply_frame_ceiling_bites_long_before_a_long_caller_deadline(tmp_path: Path) -> None:
    async def check() -> None:
        release = asyncio.Event()
        done = asyncio.Event()

        async def server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                size = struct.unpack("!I", await reader.readexactly(4))[0]
                await reader.readexactly(size)
                writer.write(b"\x00")
                await writer.drain()
                await release.wait()
            finally:
                writer.close()
                await writer.wait_closed()
                done.set()

        path = tmp_path / "frame.sock"
        listener = await asyncio.start_unix_server(server, path=str(path))
        writer: asyncio.StreamWriter | None = None
        try:
            reader, writer = await asyncio.open_unix_connection(str(path))
            data, request_id = request_frame(_request())
            call = SignedVenueClient(
                ManualClock(0), profile_source=None, live_lock=None
            )._roundtrip(
                reader, writer, data, request_id, ChannelLimits(100, 10, 65536), 30000000000
            )
            with pytest.raises(ChannelFailureError) as caught:
                await asyncio.wait_for(call, timeout=3)
            assert caught.value.phase is ChannelPhase.READ
            assert caught.value.reason == "DEADLINE"
        finally:
            release.set()
            if writer is not None:
                writer.close()
                await writer.wait_closed()
            await asyncio.wait_for(done.wait(), timeout=2)
            listener.close()
            await listener.wait_closed()

    asyncio.run(check())


def test_w9_lg6_with_a_real_profile_and_first_five_phases_never_connects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FirstFive:
        async def passed_phases(self, *, deadline_ns: int) -> tuple[int, ...]:
            assert deadline_ns > 0
            return (1, 2, 3, 4, 5)

    class NativeSettings:
        async def current_settings(self, *, deadline_ns: int) -> Settings:
            assert deadline_ns > 0
            return build_settings(valid_bootstrap())

    attempts: list[str] = []

    async def no_connection(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        attempts.append(path)
        raise AssertionError("closed software lock cannot open socket")

    monkeypatch.setattr(asyncio, "open_unix_connection", no_connection)
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    admission = software_live_lock(
        software_phase_check(FirstFive(), live_requires=19), NativeSettings()
    )
    data.face._gate = SignedVenueClient(
        ManualClock(0), profile_source=_profile(), live_lock=admission
    )
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1000000000))
    assert result.outcome.outcome_class is OutcomeClass.NOT_SENT
    assert attempts == []


def test_w0_reply_golden_still_decodes() -> None:
    assert _reply()
