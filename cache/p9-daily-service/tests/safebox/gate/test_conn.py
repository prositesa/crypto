"""Native bounded frames and the exact Core DATA golden, no production cross-import."""

import json
import os
import socket
import sys
from pathlib import Path

import pytest

from tests.safebox.gate.test_admission import native_peer
from trader_domain import guard_wire
from trader_safebox import wire
from trader_safebox.gate.admission import Admission, AdmissionError
from trader_safebox.gate.conn import FrameError, decode_write, read_write
from trader_safebox.vault.clock import SystemClock


def golden() -> bytes:
    path = Path(__file__).resolve().parents[3] / "tests/fixtures/sbox_gate_write_v1.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    assert document["fixture_kind"] == "SYNTHETIC_DATA_NOT_AUTHORITY"
    return json.dumps(document["request_outer"], sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )


def framed(body: bytes) -> bytes:
    return len(body).to_bytes(4, "big") + body


def test_exact_golden_uses_independent_codecs_without_production_cross_import() -> None:
    body = golden()
    value = decode_write(body)
    native = wire.encode(value)
    mirrored = guard_wire.decode(guard_wire.WriteRequest, native)
    assert guard_wire.encode(mirrored) == native
    assert value.request_id == "SYNTHETIC_E7_REQUEST"
    assert value.params["origClientOrderId"] == "SYNTHETIC_E7_CID"
    assert body == b'{"payload":' + native + b',"v":1,"verb":"gate.write"}'


@pytest.mark.parametrize(
    "body",
    [
        b'{"v":true,"verb":"gate.write","payload":{}}',
        b'{"v":2,"verb":"gate.write","payload":{}}',
        b'{"v":1,"v":1,"verb":"gate.write","payload":{}}',
        b'{"v":1,"verb":"key.activate","payload":{}}',
        b'{"v":1,"verb":"gate.read","payload":{}}',
        b'{"v":1,"verb":"gate.write","payload":{},"peer":"core"}',
        b'{"v":1,"verb":"gate.write","payload":{},"request_id":"outer"}',
        b'{"v":1,"verb":"gate.write","payload":{"n":NaN}}',
        b'{"v":1,"verb":"gate.write","payload":{"x":1,"x":2}}',
        b"\xef\xbb\xbf{}",
        b"\xff",
        b"[]",
        b"{}",
    ],
)
def test_invalid_v1_shapes_are_refused(body: bytes) -> None:
    with pytest.raises(FrameError, match="invalid gate\\.write frame"):
        decode_write(body)


def test_outer_and_payload_bytes_must_be_canonical() -> None:
    with pytest.raises(FrameError):
        decode_write(b" " + golden())
    changed = json.loads(golden())
    changed["payload"]["actor"] = "core"
    with pytest.raises(FrameError):
        decode_write(json.dumps(changed, sort_keys=True, separators=(",", ":")).encode())


native = pytest.mark.skipif(sys.platform != "linux", reason="Linux raw socket prerequisite")


@native
def test_split_prefix_and_two_frames_never_prefetch_the_next_frame() -> None:
    body = golden()
    data = framed(body)
    pool = Admission("sbox.sock", peer_auth="uid")
    with (
        native_peer(1001, data[:1], later=[(0.01, data[1:3]), (0.01, data[3:] + data)]) as (raw, _),
        pool.accept(raw) as lease,
    ):
        first = read_write(lease, clock=SystemClock())
        assert first.request_id == "SYNTHETIC_E7_REQUEST"
        with socket.socket(fileno=os.dup(raw.fileno())) as observer:
            assert observer.recv(len(data), socket.MSG_PEEK) == data
        assert read_write(lease, clock=SystemClock()) == first
    assert pool.connection_count == 0


@native
@pytest.mark.parametrize("length", [0, 65537, 2**32 - 1])
def test_oversize_prefix_refuses_before_reading_or_allocating_body(length: int) -> None:
    pool = Admission("sbox.sock", peer_auth="uid")
    marker = b"body must remain queued"
    with (
        native_peer(1001, length.to_bytes(4, "big") + marker) as (raw, _),
        socket.socket(fileno=os.dup(raw.fileno())) as observer,
    ):
        lease = pool.accept(raw)
        with pytest.raises(FrameError, match="length refused"):
            read_write(lease, clock=SystemClock())
        assert lease.closed
        assert observer.recv(len(marker), socket.MSG_PEEK) == marker
    assert pool.connection_count == 0


@native
@pytest.mark.parametrize("data", [b"", b"\x00", b"\x00\x00\x00\x10abc"])
def test_eof_at_every_frame_phase_closes_and_releases(data: bytes) -> None:
    pool = Admission("sbox.sock", peer_auth="uid")
    with native_peer(1001, data, finish_write=True) as (raw, _):
        lease = pool.accept(raw)
        with pytest.raises(FrameError, match="incomplete"):
            read_write(lease, clock=SystemClock())
        assert lease.closed
    assert pool.connection_count == 0


@native
def test_deadline_starts_at_first_prefix_byte_and_never_resets_for_body() -> None:
    pool = Admission("sbox.sock", peer_auth="uid")
    data = framed(golden())
    with native_peer(1001, data[:1], later=[(0.6, data[1:4]), (0.6, data[4:])]) as (raw, _):
        lease = pool.accept(raw)
        with pytest.raises(FrameError, match=r"frame read failed|deadline exceeded"):
            read_write(lease, clock=SystemClock())
        assert lease.closed
    assert pool.connection_count == 0


@native
def test_allowed_noncore_peer_cannot_use_write_and_reads_zero_bytes() -> None:
    pool = Admission("sbox.sock", peer_auth="uid")
    data = framed(golden())
    with (
        native_peer(1002, data) as (raw, _),
        socket.socket(fileno=os.dup(raw.fileno())) as observer,
    ):
        lease = pool.accept(raw)
        with pytest.raises(AdmissionError, match="verb unavailable"):
            read_write(lease, clock=SystemClock())
        assert observer.recv(len(data), socket.MSG_PEEK) == data
    assert pool.connection_count == 0


@native
def test_invalid_body_closes_native_connection_and_releases_slot() -> None:
    pool = Admission("sbox.sock", peer_auth="uid")
    with native_peer(1001, framed(b'{"peer":"core"}')) as (raw, _):
        lease = pool.accept(raw)
        with pytest.raises(FrameError):
            read_write(lease, clock=SystemClock())
        assert lease.closed
    assert pool.connection_count == 0


@native
def test_exact_64kib_body_is_accepted_without_raising_the_cap() -> None:
    data = json.loads(golden())
    data["payload"]["params"]["padding"] = ""
    empty = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("ascii")
    data["payload"]["params"]["padding"] = "x" * (65536 - len(empty))
    body = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("ascii")
    assert len(body) == 65536
    pool = Admission("sbox.sock", peer_auth="uid")
    with native_peer(1001, framed(body)) as (raw, _), pool.accept(raw) as lease:
        value = read_write(lease, clock=SystemClock())
        assert len(value.params["padding"]) == 65536 - len(empty)
    assert pool.connection_count == 0


@native
def test_idle_wait_before_first_byte_does_not_spend_frame_deadline() -> None:
    pool = Admission("sbox.sock", peer_auth="uid")
    with (
        native_peer(1001, framed(golden()), before_first=1.1) as (raw, _),
        pool.accept(raw) as lease,
    ):
        assert read_write(lease, clock=SystemClock()).request_id == "SYNTHETIC_E7_REQUEST"
    assert pool.connection_count == 0


class RewindingClock:
    def __init__(self, values: list[int]) -> None:
        self.values = iter(values)

    def now_utc_ns(self) -> int:
        return 0

    def monotonic_ns(self) -> int:
        return next(self.values)


@native
@pytest.mark.parametrize("values", [[100, 101, 99], [0, 0, 1000000000]])
def test_rewinding_or_exactly_expired_clock_refuses_and_releases(values: list[int]) -> None:
    pool = Admission("sbox.sock", peer_auth="uid")
    with native_peer(1001, framed(golden())) as (raw, _):
        lease = pool.accept(raw)
        with pytest.raises(FrameError, match="deadline exceeded"):
            read_write(lease, clock=RewindingClock(values))
        assert lease.closed
    assert pool.connection_count == 0


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("verb", "key.activate"),
        ("verb", "gate.read"),
        ("v", True),
        ("v", 2),
        ("peer", "core"),
        ("uid", 1001),
        ("key", "unlisted"),
    ],
    ids=[
        "human-verb",
        "read-verb",
        "bool-version",
        "unknown-version",
        "outer-peer",
        "outer-uid",
        "outer-key",
    ],
)
def test_valid_golden_payload_cannot_authorize_other_outer_metadata(
    field: str, value: object
) -> None:
    original = golden()
    baseline = json.loads(original)
    changed = json.loads(original)
    payload = json.dumps(baseline["payload"], sort_keys=True, separators=(",", ":")).encode("ascii")
    independent = guard_wire.decode(guard_wire.WriteRequest, payload)
    assert guard_wire.encode(independent) == payload
    assert independent.request_id == "SYNTHETIC_E7_REQUEST"
    assert decode_write(original).request_id == independent.request_id
    changed[field] = value
    differences = {
        key
        for key in changed
        if key not in baseline
        or type(changed[key]) is not type(baseline[key])
        or changed[key] != baseline[key]
    }
    assert differences == {field}
    assert set(baseline) <= set(changed)
    changed_payload = json.dumps(changed["payload"], sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    assert changed_payload == payload
    altered = json.dumps(changed, sort_keys=True, separators=(",", ":")).encode("ascii")
    assert altered != original
    with pytest.raises(FrameError, match=r"invalid gate\.write frame"):
        decode_write(altered)
