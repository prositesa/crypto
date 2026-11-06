"""Read-channel ordinary controls; raw peer tuples are DATA, not native UID proof."""

import asyncio
import socket
import struct
from typing import cast

import pytest

from trader.adapters.base.sbox_client import (
    ChannelProfile,
    ImagePeerPin,
    PeerMode,
)
from trader.adapters.base.sbox_verbs import (
    GateReadRequest,
    LinkFailureError,
    LinkPhase,
    SboxGateReader,
    VerbRefusedError,
)
from trader.sys.service import sbox_channel
from trader.sys.service.sbox_channel import NativeReadOpener
from trader_domain.clock import SystemClock
from trader_domain.venues import VenueId


class ProfileData:
    """No IMAGE authority: an explicitly absent profile with an observable barrier."""

    def __init__(self, entered: asyncio.Event, release: asyncio.Event) -> None:
        self.entered, self.release, self.calls = entered, release, 0

    async def channel_profile(self, *, deadline_ns: int) -> ChannelProfile | None:
        assert type(deadline_ns) is int
        assert deadline_ns > 0
        self.calls += 1
        self.entered.set()
        await self.release.wait()
        return None


@pytest.mark.parametrize("purpose", ["gate.write", "halt", "", "GATE.READ"])
def test_only_exact_read_or_stream_purpose_can_be_constructed(purpose: str) -> None:
    with pytest.raises(VerbRefusedError, match="SBOX_READ_PURPOSE_REFUSED"):
        NativeReadOpener(SystemClock(), profile_source=None, purpose=purpose)


def test_missing_protected_profile_opens_nothing_and_retires_owned_task() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        owner = NativeReadOpener(clock, profile_source=None, purpose="gate.read")
        with pytest.raises(VerbRefusedError, match="SBOX_IMAGE_PROFILE_UNAVAILABLE"):
            await owner.open(deadline_ns=clock.monotonic_ns() + 1_000_000_000)
        await owner.close()
        assert owner.release_ready

    asyncio.run(scenario())


def test_cancelled_profile_observer_retains_exact_open_until_real_completion() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        entered, release = asyncio.Event(), asyncio.Event()
        source = ProfileData(entered, release)
        owner = NativeReadOpener(clock, profile_source=source, purpose="gate.read")
        operation = asyncio.create_task(
            owner.open(deadline_ns=clock.monotonic_ns() + 5_000_000_000)
        )
        closing = None
        try:
            await asyncio.wait_for(entered.wait(), timeout=5)
            operation.cancel()
            with pytest.raises(asyncio.CancelledError):
                await operation
            closing = asyncio.create_task(owner.close())
            await asyncio.sleep(0)
            assert not closing.done()
            assert not owner.release_ready
            assert source.calls == 1
        finally:
            release.set()
            if closing is None:
                await owner.close()
            else:
                await closing
        assert source.calls == 1
        assert owner.release_ready

    asyncio.run(scenario())


class RawPeerData:
    """An isolated bytes parser port, never an actual socket or peer admission."""

    def __init__(self, raw: bytes) -> None:
        self.raw = raw

    def getsockopt(self, level: int, option: int, size: int) -> bytes:
        assert level == socket.SOL_SOCKET
        assert option == socket.SO_PEERCRED
        assert size == 12
        return self.raw


class WriterData:
    def __init__(self, raw: bytes) -> None:
        self.peer = RawPeerData(raw)

    def get_extra_info(self, name: str) -> RawPeerData:
        assert name == "socket"
        return self.peer


@pytest.mark.parametrize("pid", [0, 120])
def test_peer_tuple_parser_does_not_invent_positive_cross_container_pid(pid: int) -> None:
    writer = WriterData(struct.pack("=iII", pid, 1010, 1010))
    sbox_channel._peer(cast("asyncio.StreamWriter", writer), ImagePeerPin(PeerMode.UID, 1010))


@pytest.mark.parametrize("uid", [0, 1000, 1001, 1120])
def test_peer_tuple_parser_refuses_foreign_uid_even_with_positive_pid(uid: int) -> None:
    writer = WriterData(struct.pack("=iII", 120, uid, uid))
    with pytest.raises(VerbRefusedError, match="SBOX_PEER_REFUSED"):
        sbox_channel._peer(cast("asyncio.StreamWriter", writer), ImagePeerPin(PeerMode.UID, 1010))


def test_peer_tuple_parser_refuses_malformed_native_bytes() -> None:
    writer = WriterData(b"short")
    with pytest.raises(VerbRefusedError, match="SBOX_PEER_UNOBSERVED"):
        sbox_channel._peer(cast("asyncio.StreamWriter", writer), ImagePeerPin(PeerMode.UID, 1010))


def test_actual_keyless_reader_classifies_missing_profile_before_sending() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        opener = NativeReadOpener(clock, profile_source=None, purpose="gate.read")
        reader = SboxGateReader(opener, clock)
        request = GateReadRequest("read1", VenueId.BINANCE, "BINANCE_USDM", "BX-ACC-01", {})
        try:
            with pytest.raises(LinkFailureError) as failure:
                await reader.read(request, deadline_ns=clock.monotonic_ns() + 1_000_000_000)
            assert failure.value.phase is LinkPhase.CONNECT
            assert reader.connections == 0
        finally:
            await opener.close()
        assert opener.release_ready

    asyncio.run(scenario())
