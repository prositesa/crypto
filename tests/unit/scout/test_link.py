"""Closed canonical Scout transport and the real Core validation boundary."""

import json
from typing import cast

import pytest
from pydantic import ValidationError

from tests.unit.intel.test_scan_projection import T0, observation, offset, receipt
from tests.unit.scout.test_engine import BINANCE, BYBIT, coordinates, push, state, warm
from trader.sys.scout.engine import ScoutCoordinates
from trader.sys.scout.link import (
    CoreFeed,
    FrameKind,
    FrameLimits,
    HealthBody,
    ScoutFrame,
    SnapshotBody,
    decode_frame,
    encode_frame,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.scan_vocab import ScanFamily

LIMITS = FrameLimits(max_frame_bytes=1_000_000, max_symbols=100)


def frame(*, seq: int = 7, at_ms: int = T0, with_history: bool = False) -> ScoutFrame:
    scout = state({BINANCE: ScanFamily.CRYPTO, BYBIT: ScanFamily.CRYPTO}, top_n=2)
    if with_history:
        warm(scout, BINANCE)
        warm(scout, BYBIT)
    push(scout, BINANCE, price="1.000000000123456789", at_ms=at_ms)
    push(scout, BYBIT, price="2", at_ms=at_ms)
    return ScoutFrame(
        kind=FrameKind.SCAN_SNAPSHOT,
        seq=seq,
        as_of_exch_ms=at_ms,
        body=scout.snapshot(coordinates(BINANCE, BYBIT, at_ms=at_ms), inputs={}),
    )


def external(value: dict[str, object]) -> bytes:
    payload = canonical_bytes(value)
    return len(payload).to_bytes(4, "big") + payload


def document(original: ScoutFrame) -> dict[str, object]:
    return cast("dict[str, object]", json.loads(original.canonical_bytes()))


def test_original_projection_roundtrips_in_one_canonical_big_endian_frame() -> None:
    original = frame(with_history=True)
    encoded = encode_frame(original, limits=LIMITS)
    assert int.from_bytes(encoded[:4], "big") == len(encoded) - 4
    assert encoded[4:] == original.canonical_bytes()
    assert set(document(original)) == {"kind", "seq", "as_of_exch_ms", "body"}
    restored = decode_frame(encoded, limits=LIMITS)
    assert restored == original
    assert isinstance(restored.body, SnapshotBody)
    assert len({row.key for row in restored.body.rows}) == 2
    assert b'"close":"1.000000000123456789"' in encoded
    assert b'"numbers":' in encoded


@pytest.mark.parametrize("where", ["envelope", "body", "row"])
def test_core_refuses_unknown_fields_at_every_transport_layer(where: str) -> None:
    value = document(frame(with_history=where == "row"))
    if where == "envelope":
        value["unknown"] = True
    else:
        body = cast("dict[str, object]", value["body"])
        if where == "body":
            body["unknown"] = True
        else:
            rows = cast("list[dict[str, object]]", body["rows"])
            rows[0]["unknown"] = True
    with pytest.raises(ValidationError):
        decode_frame(external(value), limits=LIMITS)


@pytest.mark.parametrize("data", [b"", b"\x00", b"\x00\x00\x00", b"\x00\x00\x00\x00"])
def test_partial_or_empty_length_prefix_is_refused(data: bytes) -> None:
    with pytest.raises(ValueError, match=r"prefix|size"):
        decode_frame(data, limits=LIMITS)


@pytest.mark.parametrize("change", ["truncated", "trailing", "oversize"])
def test_length_allocation_bound_is_independent_of_the_payload(change: str) -> None:
    data = encode_frame(frame(), limits=LIMITS)
    if change == "truncated":
        data = data[:-1]
    elif change == "trailing":
        data += b"\n"
    else:
        data = (LIMITS.max_frame_bytes + 1).to_bytes(4, "big") + data[4:]
    with pytest.raises(ValueError, match="size"):
        decode_frame(data, limits=LIMITS)


def test_noncanonical_or_duplicate_json_is_refused_at_core() -> None:
    original = frame()
    payload = json.dumps(document(original), indent=1).encode("ascii")
    with pytest.raises(ValueError, match="canonical"):
        decode_frame(len(payload).to_bytes(4, "big") + payload, limits=LIMITS)
    payload = original.canonical_bytes().replace(b'"seq":7', b'"seq":7,"seq":7')
    with pytest.raises(ValueError, match="a key occurs twice"):
        decode_frame(len(payload).to_bytes(4, "big") + payload, limits=LIMITS)


def test_core_uses_its_own_admitted_symbol_and_byte_caps() -> None:
    data = encode_frame(frame(), limits=LIMITS)
    with pytest.raises(ValueError, match="universe bound"):
        decode_frame(data, limits=FrameLimits(max_frame_bytes=1_000_000, max_symbols=1))
    with pytest.raises(ValueError, match="max_frame_bytes"):
        encode_frame(frame(), limits=FrameLimits(max_frame_bytes=10, max_symbols=100))


@pytest.mark.parametrize(
    ("at_ms", "now_ms", "stale"),
    [(T0, T0 + 1000, False), (T0, T0 + 1001, True), (T0 + 1, T0, False)],
)
def test_core_age_boundary_uses_original_asof_and_existing_future_clamp(
    at_ms: int, now_ms: int, stale: bool
) -> None:
    feed = CoreFeed(limits=LIMITS, max_age_ms=1000)
    read = feed.receive(encode_frame(frame(at_ms=at_ms), limits=LIMITS), now_exch_ms=now_ms)
    assert read.stale is stale
    assert read.degraded_scan is stale
    assert not read.sequence_gap


def test_sequence_gap_is_visible_even_when_frame_is_fresh() -> None:
    feed = CoreFeed(limits=LIMITS, max_age_ms=1000)
    first = feed.receive(encode_frame(frame(seq=10), limits=LIMITS), now_exch_ms=T0)
    second = feed.receive(encode_frame(frame(seq=11), limits=LIMITS), now_exch_ms=T0)
    skipped = feed.receive(encode_frame(frame(seq=13), limits=LIMITS), now_exch_ms=T0)
    assert not first.degraded_scan
    assert not second.degraded_scan
    assert skipped.sequence_gap
    assert skipped.degraded_scan
    assert not skipped.stale


def test_missing_clock_health_roundtrips_with_null_not_a_zero_snapshot() -> None:
    scout = state()
    received = receipt()
    missing = offset(missing=True).project(
        host_utc_ns=received.utc_ns, monotonic_ns=received.mono_ns
    )
    body = scout.snapshot(
        ScoutCoordinates(publication=missing, venues={BINANCE.segment: observation()}), inputs={}
    )
    assert isinstance(body, HealthBody)
    original = ScoutFrame(kind=FrameKind.HEALTH, seq=0, as_of_exch_ms=None, body=body)
    encoded = encode_frame(original, limits=LIMITS)
    assert b'"as_of_exch_ms":null' in encoded
    read = CoreFeed(limits=LIMITS, max_age_ms=1000).receive(encoded, now_exch_ms=T0)
    assert read.degraded_scan
    assert read.stale
    assert read.frame.kind is FrameKind.HEALTH


@pytest.mark.parametrize("change", ["kind", "null", "venue", "duplicate"])
def test_real_payload_variant_and_instrument_joins_are_validated(change: str) -> None:
    value = document(frame(with_history=change in {"venue", "duplicate"}))
    if change == "kind":
        value["kind"] = "SURGE_ALARM"
    elif change == "null":
        value["as_of_exch_ms"] = None
    else:
        body = cast("dict[str, object]", value["body"])
        rows = cast("list[dict[str, object]]", body["rows"])
        if change == "venue":
            rows[0]["venue"] = "KRAKEN"
        else:
            rows.append(dict(rows[0]))
    with pytest.raises(ValidationError):
        decode_frame(external(value), limits=LIMITS)
