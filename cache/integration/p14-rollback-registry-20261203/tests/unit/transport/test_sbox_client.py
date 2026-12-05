"""E7 keyless client: strict DATA codecs/framing, closed admission and actual wrong-peer check.

Synthetic phase/profile data never proves acceptance or authentication. Framing tests enter
only _roundtrip (no peer claim); real SI5/PA1 positive interop remains a separate obligation.
"""

import asyncio
import contextlib
import json
import struct
from collections.abc import Awaitable
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.config.support import valid_bootstrap
from trader.adapters.base import sbox_client
from trader.adapters.base.license import SoftwareAdmission, software_phase_check
from trader.adapters.base.sbox_client import (
    ChannelFailureError,
    ChannelLimits,
    ChannelPhase,
    ChannelProfile,
    ClientRefusedError,
    ImagePeerPin,
    PeerMode,
    ProtocolRefusedError,
    SignedVenueClient,
    decode_reply,
    request_frame,
)
from trader.adapters.binance.license import SoftwareLiveLock, software_live_lock
from trader.config import Settings, build_settings
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_domain.guard_wire import GateOutcome, GateOutcomeKind, WriteRequest, decode


def _golden() -> dict[str, object]:
    return cast(
        "dict[str, object]",
        json.loads(
            (PROJECT_ROOT / "tests/fixtures/sbox_gate_write_v1.json").read_text(encoding="utf-8")
        ),
    )


def _request() -> WriteRequest:
    outer = cast("dict[str, object]", _golden()["request_outer"])
    return decode(WriteRequest, canonical_bytes(outer["payload"]))


def _reply() -> bytes:
    return canonical_bytes(_golden()["reply_outer"])


class SoftwarePhaseData:
    async def passed_phases(self, *, deadline_ns: int) -> tuple[int, ...]:
        assert deadline_ns > 0
        return tuple(range(1, 20))


class SettingsData:
    async def current_settings(self, *, deadline_ns: int) -> Settings:
        assert deadline_ns > 0
        return build_settings(valid_bootstrap())


def _admission() -> SoftwareLiveLock | None:
    return software_live_lock(
        software_phase_check(SoftwarePhaseData(), live_requires=19), SettingsData()
    )


class ProfileData:
    def __init__(self, value: object) -> None:
        self.value = value
        self.calls = 0

    async def channel_profile(self, *, deadline_ns: int) -> ChannelProfile | None:
        assert deadline_ns > 0
        self.calls += 1
        if isinstance(self.value, Exception):
            raise self.value
        return cast("ChannelProfile | None", self.value)


def _client(profile: ProfileData | None = None) -> SignedVenueClient:
    return SignedVenueClient(
        ManualClock(0),
        profile_source=profile,
        live_lock=_admission(),
    )


def test_shared_golden_uses_existing_public_wire_without_new_payload_fields() -> None:
    data, request_id = request_frame(_request())
    assert data == canonical_bytes(_golden()["request_outer"])
    outcome = decode_reply(_reply(), request_id)
    assert type(outcome) is GateOutcome
    assert outcome.outcome is GateOutcomeKind.REFUSED
    assert outcome.refusal is not None
    assert outcome.refusal.code.value == "GUARD.ALLOWLIST"
    assert request_id == "SYNTHETIC_E7_REQUEST"
    assert _golden()["fixture_kind"] == "SYNTHETIC_DATA_NOT_AUTHORITY"


@pytest.mark.parametrize(
    "fault", ["bool_version", "version", "verb", "extra", "peer_claim", "missing", "payload", "id"]
)
def test_reply_outer_is_closed_and_inner_id_is_bound(fault: str) -> None:
    outer = cast("dict[str, object]", json.loads(_reply()))
    if fault == "bool_version":
        outer["v"] = True
    elif fault == "version":
        outer["v"] = 2
    elif fault == "verb":
        outer["verb"] = "status"
    elif fault == "extra":
        outer["request_id"] = "SYNTHETIC_E7_REQUEST"
    elif fault == "peer_claim":
        outer["peer"] = {"uid": 1010}
    elif fault == "missing":
        del outer["v"]
    elif fault == "payload":
        outer["payload"] = []
    else:
        cast("dict[str, object]", outer["payload"])["request_id"] = "FOREIGN_REQUEST"
    with pytest.raises(ProtocolRefusedError, match=r"^SBOX_REPLY_REFUSED$"):
        decode_reply(canonical_bytes(outer), "SYNTHETIC_E7_REQUEST")


@pytest.mark.parametrize(
    "raw",
    [
        b'{"v":1,"v":1,"verb":"gate.write","payload":{}}',
        b'{"v":1.0,"verb":"gate.write","payload":{}}',
        b"[]",
        b"\xff",
    ],
)
def test_malformed_or_duplicate_wire_data_never_echoes_payload(raw: bytes) -> None:
    with pytest.raises(ProtocolRefusedError) as caught:
        decode_reply(raw, "SYNTHETIC_E7_REQUEST")
    assert str(caught.value) == "SBOX_REPLY_REFUSED"
    assert caught.value.__context__ is None


def test_request_is_a_native_fresh_mapping_snapshot_with_size_guard() -> None:
    params = dict(_request().params)
    request = replace(_request(), params=params)
    data, _ = request_frame(request)
    params["symbol"] = "SYNTHETIC_CHANGED"
    assert b"SYNTHETIC_CHANGED" not in data
    params["symbol"] = "x" * 65536
    with pytest.raises(ProtocolRefusedError, match="OVERSIZE"):
        request_frame(request)
    with pytest.raises(ProtocolRefusedError):
        request_frame(cast("WriteRequest", {"request_id": "SYNTHETIC_E7_REQUEST"}))


@pytest.mark.parametrize("value", [True, 0, -1, "1"])
def test_limits_require_native_positive_integers(value: object) -> None:
    with pytest.raises(ClientRefusedError, match="LIMITS_REFUSED"):
        ChannelLimits(cast("int", value), 1000, 65536)
    with pytest.raises(ClientRefusedError):
        ChannelLimits(1, cast("int", value), 65536)
    with pytest.raises(ClientRefusedError):
        ChannelLimits(1, 1000, cast("int", value))


@pytest.mark.parametrize(("frame", "reply"), [(1001, 65536), (1000, 65537)])
def test_limits_cannot_exceed_normative_frame_or_client_allocation_guard(
    frame: int, reply: int
) -> None:
    with pytest.raises(ClientRefusedError):
        ChannelLimits(100, frame, reply)


@pytest.mark.parametrize(
    ("mode", "uid"),
    [("uid", 1010), (PeerMode.UID, True), (PeerMode.UID, 1000), (PeerMode.UID, 65534)],
)
def test_image_pin_data_does_not_accept_spoofed_or_overflow_identity(
    mode: object, uid: object
) -> None:
    with pytest.raises(ClientRefusedError):
        ImagePeerPin(cast("PeerMode", mode), cast("int", uid))


@pytest.mark.parametrize(
    "value",
    [
        None,
        {},
        ChannelProfile(None, None),
        ChannelProfile(ImagePeerPin(PeerMode.UID, 1010), None),
        ChannelProfile(ImagePeerPin(PeerMode.KEY, 1010), ChannelLimits(100, 1000, 65536)),
        ChannelProfile(ImagePeerPin(PeerMode.TLS, 1010), ChannelLimits(100, 1000, 65536)),
        ValueError("SYNTHETIC_PRIVATE_PROFILE_DETAIL"),
    ],
)
def test_unknown_profile_or_unimplemented_peer_mode_refuses_before_connection(
    value: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    async def prohibited_connect(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        calls.append(path)
        raise AssertionError("no connection permitted: " + path)

    monkeypatch.setattr(asyncio, "open_unix_connection", prohibited_connect)
    client = _client(ProfileData(value))
    with pytest.raises(ClientRefusedError) as caught:
        asyncio.run(client.write(_request(), send_by_ns=1000000000, deadline_ns=1000000000))
    assert calls == []
    assert "SYNTHETIC_PRIVATE" not in str(caught.value)
    assert caught.value.__context__ is None


def test_missing_profile_and_software_lock_are_closed_before_socket(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def prohibited_connect(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        raise AssertionError("no connection permitted: " + path)

    monkeypatch.setattr(asyncio, "open_unix_connection", prohibited_connect)
    with pytest.raises(ClientRefusedError, match="PROFILE_PRODUCER_MISSING"):
        asyncio.run(_client().write(_request(), send_by_ns=1000000000, deadline_ns=1000000000))
    client = SignedVenueClient(ManualClock(0), profile_source=None, live_lock=None)
    with pytest.raises(ClientRefusedError, match="SOFTWARE_LOCK_MISSING"):
        asyncio.run(client.write(_request(), send_by_ns=1000000000, deadline_ns=1000000000))


def test_connect_failure_is_local_not_a_forged_remote_outcome(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    paths: list[str] = []

    async def unavailable(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        paths.append(path)
        raise OSError("SYNTHETIC_PRIVATE_PATH")

    monkeypatch.setattr(asyncio, "open_unix_connection", unavailable)
    profile = ProfileData(
        ChannelProfile(ImagePeerPin(PeerMode.UID, 1010), ChannelLimits(100, 1000, 65536))
    )
    with pytest.raises(ChannelFailureError) as caught:
        asyncio.run(
            _client(profile).write(_request(), send_by_ns=1000000000, deadline_ns=1000000000)
        )
    assert paths == ["/run/trader-sbox/sbox.sock"]
    assert caught.value.phase is ChannelPhase.CONNECT
    assert caught.value.may_have_reached_gate is False
    assert str(caught.value) == "SBOX_CHANNEL_CONNECT_IO"
    assert caught.value.__context__ is None


def test_clock_regression_and_expired_deadline_refuse_without_phase_claim() -> None:
    clock = ManualClock(0, 10)
    client = SignedVenueClient(clock, profile_source=None, live_lock=None)
    assert client._remaining(100) > 0
    clock._monotonic_ns = 9
    with pytest.raises(TimeoutError):
        client._remaining(100)
    with pytest.raises(TimeoutError):
        _client()._remaining(0)


def test_actual_unix_kernel_wrong_peer_is_rejected_before_any_bytes(tmp_path: Path) -> None:
    async def check() -> None:
        readers: list[asyncio.StreamReader] = []
        writers: list[asyncio.StreamWriter] = []
        accepted = asyncio.Event()

        async def server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            readers.append(reader)
            writers.append(writer)
            accepted.set()

        path = tmp_path / "wrong-peer.sock"
        listener = await asyncio.start_unix_server(server, path=str(path))
        writer: asyncio.StreamWriter | None = None
        try:
            _, writer = await asyncio.open_unix_connection(str(path))
            await asyncio.wait_for(accepted.wait(), timeout=1)
            with pytest.raises(ClientRefusedError, match="PEER_REFUSED"):
                SignedVenueClient._check_peer(writer, ImagePeerPin(PeerMode.UID, 1010))
            writer.close()
            await writer.wait_closed()
            writer = None
            assert await asyncio.wait_for(readers[0].read(), timeout=1) == b""
        finally:
            if writer is not None:
                writer.close()
                await writer.wait_closed()
            for peer in writers:
                peer.close()
                await peer.wait_closed()
            listener.close()
            await listener.wait_closed()

    asyncio.run(check())


def test_full_write_path_refuses_a_wrong_peer_before_any_request_byte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PA1 / ABI v1: SO_PEERCRED is checked before ANY byte is sent, on the real write() path
    (lock open, complete UID-1010 profile), not only by calling _check_peer directly."""

    async def check() -> None:
        seen: list[bytes] = []
        done = asyncio.Event()

        async def server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                seen.append(await reader.read())
            finally:
                writer.close()
                await writer.wait_closed()
                done.set()

        path = tmp_path / "sbox.sock"
        listener = await asyncio.start_unix_server(server, path=str(path))
        monkeypatch.setattr(sbox_client, "_SOCKET_PATH", str(path))
        profile = ProfileData(
            ChannelProfile(ImagePeerPin(PeerMode.UID, 1010), ChannelLimits(100, 1000, 65536))
        )
        try:
            with pytest.raises(ClientRefusedError, match="PEER_REFUSED") as caught:
                await _client(profile).write(
                    _request(), send_by_ns=2000000000, deadline_ns=2000000000
                )
            await asyncio.wait_for(done.wait(), timeout=2)
            assert seen == [b""]
            assert profile.calls == 1
            assert caught.value.__context__ is None
        finally:
            listener.close()
            await listener.wait_closed()

    asyncio.run(check())


def test_reply_frame_ceiling_bites_long_before_a_long_caller_deadline(tmp_path: Path) -> None:
    """ABI v1: a reply frame completes within frame_timeout_ms of its first byte, however far
    away the caller deadline is (10 ms frame limit against a 30 s caller deadline)."""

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
            call = _client()._roundtrip(
                reader,
                writer,
                data,
                request_id,
                ChannelLimits(100, 10, 65536),
                30000000000,
                send_by_ns=30000000000,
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


async def _ends_with_timeout_within(seconds: float, call: Awaitable[object]) -> None:
    """The call itself raised TimeoutError before ``seconds``; an outer wait never decides."""
    task = asyncio.ensure_future(call)
    done, _ = await asyncio.wait({task}, timeout=seconds)
    if not done:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    assert task in done, "the frame ceiling did not bite"
    assert isinstance(task.exception(), TimeoutError)


def test_reply_frame_ceiling_starts_at_the_first_byte_without_a_socket() -> None:
    """The same ceiling on _receive alone: one byte arrives, then nothing for 30 s."""

    async def check() -> None:
        reader = asyncio.StreamReader()
        reader.feed_data(b"\x00")
        receive = _client()._receive(reader, ChannelLimits(100, 10, 65536), 30000000000)
        await _ends_with_timeout_within(3, receive)

    asyncio.run(check())


def test_request_frame_ceiling_bites_long_before_a_long_caller_deadline() -> None:
    """_send has the same min(frame_timeout_ms, remaining) bound: a peer that never drains is
    cut at 10 ms, not at the 30 s caller deadline."""

    class StalledWriter:
        def __init__(self) -> None:
            self.data: list[bytes] = []

        def write(self, data: bytes) -> None:
            self.data.append(data)

        async def drain(self) -> None:
            await asyncio.Event().wait()

    async def check() -> None:
        stalled = StalledWriter()
        data, _ = request_frame(_request())
        send = _client()._send(
            cast("asyncio.StreamWriter", stalled), data, ChannelLimits(100, 10, 65536), 30000000000
        )
        await _ends_with_timeout_within(3, send)
        assert stalled.data == [struct.pack("!I", len(data)) + data]

    asyncio.run(check())


async def _serve_frame(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    fault: str,
    seen: list[bytes],
    release: asyncio.Event,
    server_done: asyncio.Event,
) -> None:
    try:
        size = struct.unpack("!I", await reader.readexactly(4))[0]
        seen.append(await reader.readexactly(size))
        reply = _reply()
        if fault == "wrong_id":
            reply = reply.replace(b"SYNTHETIC_E7_REQUEST", b"FOREIGN_REQUEST")
        if fault == "duplicate":
            reply = b'{"v":1,"v":1}'
        if fault == "first_timeout":
            await release.wait()
        elif fault == "frame_timeout":
            writer.write(b"\x00")
            await writer.drain()
            await release.wait()
        elif fault == "oversize":
            writer.write(struct.pack("!I", 65537))
            await writer.drain()
        elif fault == "zero":
            writer.write(struct.pack("!I", 0))
            await writer.drain()
        elif fault == "truncated":
            writer.write(struct.pack("!I", len(reply)) + reply[:5])
            await writer.drain()
        else:
            writer.write(struct.pack("!I", len(reply)) + reply)
            await writer.drain()
    finally:
        writer.close()
        await writer.wait_closed()
        server_done.set()


@pytest.mark.parametrize(
    "fault",
    [
        "valid",
        "wrong_id",
        "duplicate",
        "oversize",
        "zero",
        "truncated",
        "first_timeout",
        "frame_timeout",
    ],
)
def test_actual_unix_framing_and_after_send_unknown_semantics(fault: str, tmp_path: Path) -> None:
    """Framing DATA harness only: enters after the authentication seam, no fake peer proof."""

    async def check() -> None:
        seen: list[bytes] = []
        server_done = asyncio.Event()
        release = asyncio.Event()

        async def server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            await _serve_frame(reader, writer, fault, seen, release, server_done)

        listener = await asyncio.start_unix_server(server, path=str(tmp_path / "frame.sock"))
        writer: asyncio.StreamWriter | None = None
        try:
            reader, writer = await asyncio.open_unix_connection(str(tmp_path / "frame.sock"))
            data, request_id = request_frame(_request())
            # The caller deadline bounds idle reply; the frame deadline starts at FIRST byte.
            call = _client()._roundtrip(
                reader,
                writer,
                data,
                request_id,
                ChannelLimits(100, 10, 65536),
                100000000,
                send_by_ns=100000000,
            )
            if fault == "valid":
                assert (await call).outcome is GateOutcomeKind.REFUSED
            else:
                with pytest.raises(ChannelFailureError) as caught:
                    await call
                assert caught.value.phase is ChannelPhase.READ
                assert caught.value.may_have_reached_gate is True
                assert caught.value.reason == (
                    "DEADLINE"
                    if fault in {"first_timeout", "frame_timeout"}
                    else "IO"
                    if fault == "truncated"
                    else "PROTOCOL"
                )
                assert caught.value.__context__ is None
            assert seen == [data]
        finally:
            release.set()
            if writer is not None:
                writer.close()
                await writer.wait_closed()
            await asyncio.wait_for(server_done.wait(), timeout=1)
            listener.close()
            await listener.wait_closed()

    asyncio.run(check())


@pytest.mark.parametrize("deadline", [True, 0, -1, "100"])
def test_invalid_native_deadline_refuses_before_producers(deadline: object) -> None:
    profile = ProfileData(None)
    with pytest.raises(ClientRefusedError, match="DEADLINE_REFUSED"):
        asyncio.run(
            _client(profile).write(_request(), send_by_ns=1, deadline_ns=cast("int", deadline))
        )
    assert profile.calls == 0


def test_profile_source_timeout_refuses_before_rpc_and_has_no_payload_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class BlockedProfile:
        async def channel_profile(self, *, deadline_ns: int) -> ChannelProfile | None:
            assert deadline_ns > 0
            await asyncio.Event().wait()
            raise AssertionError("unreachable")

    async def no_connection(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        raise AssertionError("RPC must not start: " + path)

    monkeypatch.setattr(asyncio, "open_unix_connection", no_connection)
    client = SignedVenueClient(
        ManualClock(0),
        profile_source=BlockedProfile(),
        live_lock=_admission(),
    )
    with pytest.raises(ClientRefusedError, match="PRODUCER_DEADLINE") as caught:
        asyncio.run(client.write(_request(), send_by_ns=10000000, deadline_ns=10000000))
    assert caught.value.__context__ is None


def test_incomplete_native_profile_and_request_are_closed_not_echoed() -> None:
    profile = object.__new__(ChannelProfile)
    with pytest.raises(ClientRefusedError, match="PIN_OR_LIMITS_REFUSED"):
        asyncio.run(_client(ProfileData(profile))._profile(100))
    request = object.__new__(WriteRequest)
    with pytest.raises(ProtocolRefusedError, match="REQUEST_REFUSED"):
        request_frame(request)


@pytest.mark.parametrize(
    "value", [False, None, 1, "true", ValueError("SYNTHETIC_PRIVATE_ADMISSION_DETAIL")]
)
def test_non_native_or_failed_admission_producer_refuses_before_any_socket(
    value: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    class AdmissionData:
        async def require_open(self, *, deadline_ns: int) -> bool:
            assert deadline_ns > 0
            if isinstance(value, Exception):
                raise value
            return cast("bool", value)

    attempts: list[str] = []

    async def no_connection(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        attempts.append(path)
        raise AssertionError("RPC must not start")

    monkeypatch.setattr(asyncio, "open_unix_connection", no_connection)
    client = SignedVenueClient(ManualClock(0), profile_source=None, live_lock=AdmissionData())
    with pytest.raises(ClientRefusedError, match="SOFTWARE_LOCK_CLOSED") as caught:
        asyncio.run(client.write(_request(), send_by_ns=1000000000, deadline_ns=1000000000))
    assert attempts == []
    assert "SYNTHETIC_PRIVATE" not in str(caught.value)
    assert caught.value.__context__ is None


def test_missing_admission_method_is_closed_before_profile_or_socket() -> None:
    client = SignedVenueClient(
        ManualClock(0), profile_source=None, live_lock=cast("SoftwareAdmission", object())
    )
    with pytest.raises(ClientRefusedError, match="SOFTWARE_LOCK_CLOSED"):
        asyncio.run(client.write(_request(), send_by_ns=1000000000, deadline_ns=1000000000))


@pytest.mark.parametrize("variant", ["whitespace", "member_order", "escape"])
def test_noncanonical_outer_reply_is_local_refusal_without_payload_echo(variant: str) -> None:
    canonical = _reply()
    if variant == "whitespace":
        raw = b" " + canonical + b"\n"
    elif variant == "member_order":
        outer = json.loads(canonical)
        raw = json.dumps(
            dict(reversed(tuple(outer.items()))), separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    else:
        raw = canonical.replace(b"SYNTHETIC_E7_REQUEST", b"\\u0053YNTHETIC_E7_REQUEST")
    # All variants are valid JSON with exactly the same native object. Refusal
    # must therefore come from the canonical-byte contract, not a parse error.
    assert json.loads(raw) == json.loads(canonical)
    assert raw != canonical
    assert decode_reply(canonical, "SYNTHETIC_E7_REQUEST").request_id == "SYNTHETIC_E7_REQUEST"
    with pytest.raises(ProtocolRefusedError, match=r"^SBOX_REPLY_REFUSED$") as caught:
        decode_reply(raw, "SYNTHETIC_E7_REQUEST")
    assert caught.value.__context__ is None


@pytest.mark.parametrize("send_by", [True, 0, -1, "100", 1000000001])
def test_invalid_or_late_send_cutoff_refuses_before_producers(send_by: object) -> None:
    """The frame-write cutoff is a native int in (0, deadline]; anything else is refused."""
    profile = ProfileData(None)
    with pytest.raises(ClientRefusedError, match="DEADLINE_REFUSED"):
        asyncio.run(
            _client(profile).write(
                _request(), send_by_ns=cast("int", send_by), deadline_ns=1000000000
            )
        )
    assert profile.calls == 0


def test_send_cutoff_reached_in_the_producers_opens_no_socket(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """P5 6/T3: the producers end at the frame-write cutoff, not at the reply deadline. A
    cutoff reached while the profile is read is a CONNECT failure before any byte (NOT_SENT)."""
    clock = ManualClock(0)
    attempts: list[str] = []

    class LateProfile:
        async def channel_profile(self, *, deadline_ns: int) -> ChannelProfile:
            assert deadline_ns == 50_000_000
            clock.advance_ns(50_000_000)
            return ChannelProfile(ImagePeerPin(PeerMode.UID, 1010), ChannelLimits(100, 1000, 65536))

    async def no_connection(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        attempts.append(path)
        raise AssertionError("no connection after the send cutoff")

    monkeypatch.setattr(asyncio, "open_unix_connection", no_connection)
    client = SignedVenueClient(clock, profile_source=LateProfile(), live_lock=_admission())
    with pytest.raises(ChannelFailureError) as caught:
        asyncio.run(client.write(_request(), send_by_ns=50_000_000, deadline_ns=10_000_000_000))
    assert attempts == []
    assert caught.value.phase is ChannelPhase.CONNECT
    assert caught.value.reason == "DEADLINE"
    assert caught.value.may_have_reached_gate is False


def test_send_cutoff_reached_while_connecting_writes_no_request_byte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The peer is checked, then the cutoff once more, BEFORE the first frame byte."""
    clock = ManualClock(0)

    def checked_late(writer: asyncio.StreamWriter, pin: ImagePeerPin) -> None:
        assert writer.get_extra_info("socket") is not None
        assert pin.uid == 1010
        clock.advance_ns(50_000_000)

    async def check() -> None:
        seen: list[bytes] = []
        done = asyncio.Event()

        async def server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                seen.append(await reader.read())
            finally:
                writer.close()
                await writer.wait_closed()
                done.set()

        path = tmp_path / "sbox.sock"
        listener = await asyncio.start_unix_server(server, path=str(path))
        monkeypatch.setattr(sbox_client, "_SOCKET_PATH", str(path))
        monkeypatch.setattr(SignedVenueClient, "_check_peer", staticmethod(checked_late))
        profile = ProfileData(
            ChannelProfile(ImagePeerPin(PeerMode.UID, 1010), ChannelLimits(100, 1000, 65536))
        )
        client = SignedVenueClient(clock, profile_source=profile, live_lock=_admission())
        try:
            with pytest.raises(ChannelFailureError) as caught:
                await client.write(_request(), send_by_ns=50_000_000, deadline_ns=10_000_000_000)
            await asyncio.wait_for(done.wait(), timeout=2)
            assert seen == [b""]
            assert caught.value.phase is ChannelPhase.CONNECT
            assert caught.value.may_have_reached_gate is False
        finally:
            listener.close()
            await listener.wait_closed()

    asyncio.run(check())


def test_frame_write_that_does_not_drain_by_the_send_cutoff_is_cut_there() -> None:
    """The frame write is bounded by the cutoff (50 ms here), not by the 1 s frame ceiling or the
    30 s reply deadline; bytes may already be out, so the failure is WRITE (unknown)."""

    class StalledWriter:
        def __init__(self) -> None:
            self.data: list[bytes] = []

        def write(self, data: bytes) -> None:
            self.data.append(data)

        async def drain(self) -> None:
            await asyncio.Event().wait()

    async def check() -> None:
        stalled = StalledWriter()
        data, request_id = request_frame(_request())
        call = _client()._roundtrip(
            asyncio.StreamReader(),
            cast("asyncio.StreamWriter", stalled),
            data,
            request_id,
            ChannelLimits(100, 1000, 65536),
            30_000_000_000,
            send_by_ns=50_000_000,
        )
        task = asyncio.ensure_future(call)
        done, _ = await asyncio.wait({task}, timeout=0.5)
        if not done:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        assert task in done, "the send cutoff did not bound the frame write"
        error = task.exception()
        assert isinstance(error, ChannelFailureError)
        assert (error.phase, error.reason) == (ChannelPhase.WRITE, "DEADLINE")
        assert error.may_have_reached_gate is True
        assert stalled.data == [struct.pack("!I", len(data)) + data]

    asyncio.run(check())


def test_reply_after_the_send_cutoff_but_before_the_deadline_is_still_read(
    tmp_path: Path,
) -> None:
    """Only the frame write ends at the cutoff: the gate answers after it (it may sign until
    cutoff + its timeout) and the client still decodes that answer. The answer comes 200 ms
    after a 50 ms cutoff, both on the monotonic clock and in real time."""
    clock = ManualClock(0)

    async def check() -> None:
        seen: list[bytes] = []
        server_done = asyncio.Event()

        async def server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                size = struct.unpack("!I", await reader.readexactly(4))[0]
                seen.append(await reader.readexactly(size))
                await asyncio.sleep(0.2)
                clock.advance_ns(200_000_000)  # past the 50 ms cutoff, before the 3 s deadline
                reply = _reply()
                writer.write(struct.pack("!I", len(reply)) + reply)
                await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()
                server_done.set()

        listener = await asyncio.start_unix_server(server, path=str(tmp_path / "late.sock"))
        writer: asyncio.StreamWriter | None = None
        try:
            reader, writer = await asyncio.open_unix_connection(str(tmp_path / "late.sock"))
            data, request_id = request_frame(_request())
            client = SignedVenueClient(clock, profile_source=None, live_lock=_admission())
            outcome = await client._roundtrip(
                reader,
                writer,
                data,
                request_id,
                ChannelLimits(100, 1000, 65536),
                3_000_000_000,
                send_by_ns=50_000_000,
            )
            assert outcome.outcome is GateOutcomeKind.REFUSED
            assert seen == [data]
        finally:
            if writer is not None:
                writer.close()
                await writer.wait_closed()
            await asyncio.wait_for(server_done.wait(), timeout=2)
            listener.close()
            await listener.wait_closed()

    asyncio.run(check())
