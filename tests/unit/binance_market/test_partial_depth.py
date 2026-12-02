"""Strict partial-depth stream names and literal Futures wire-shape goldens.

Payloads are checked-in literals/model controls, not a claimed new live capture.
Partial frames remain snapshots and never enter the diff DepthDelta constructor.
"""

import json
from decimal import Decimal
from typing import Any

import pytest

from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog, kind_of
from trader_domain.market_models import StreamHost, StreamKind
from trader_domain.market_ports import (
    DepthEvent,
    MalformedFrame,
    PartialDepthEvent,
    StreamEnvelopeReader,
    UnknownEvent,
)
from trader_domain.stream_seam import StreamRoute


def partial_payload() -> dict[str, Any]:
    return {
        "e": "depthUpdate",
        "E": 1_571_889_248_277,
        "T": 1_571_889_248_276,
        "s": "BTCUSDT",
        "U": 390_497_796,
        "u": 390_497_878,
        "pu": 390_497_794,
        "b": [["7403.89", "0.002"], ["7403.90", "3.906"]],
        "a": [["7405.96", "0.15"], ["7406.63", "1.013"]],
    }


def partial_wire(payload: dict[str, Any], *, stream: str = "btcusdt@depth20@100ms") -> str:
    return json.dumps({"stream": stream, "data": payload}, separators=(",", ":"))


@pytest.mark.parametrize(
    ("speed", "expected"), [(100, "btcusdt@depth20@100ms"), (500, "btcusdt@depth20@500ms")]
)
def test_approved_partial_templates_are_explicit_top20_public_streams(
    speed: int, expected: str
) -> None:
    catalog = BinanceStreamCatalog()
    name = catalog.build_partial_depth("BTCUSDT", speed)
    assert name == expected
    assert kind_of(name) is StreamKind.PARTIAL_DEPTH
    assert catalog.route_for(StreamHost.FSTREAM, StreamKind.PARTIAL_DEPTH) is StreamRoute.PUBLIC
    assert catalog.plan_frames((name,)) == ((name,),)
    assert catalog.build_depth("BTCUSDT", speed) != name


@pytest.mark.parametrize("speed", [True, 0, 250, 1000, 100.0, "100"])
def test_partial_speed_is_required_and_has_no_unapproved_default(speed: Any) -> None:
    with pytest.raises(ValueError, match="partial depth speed"):
        BinanceStreamCatalog().build_partial_depth("BTCUSDT", speed)


@pytest.mark.parametrize(
    "name",
    [
        "btcusdt@depth20",
        "btcusdt@depth20@250ms",
        "btcusdt@depth5@100ms",
        "btcusdt@depth10@500ms",
        "btcusdt@depth20@1000ms",
        "BTCUSDT@depth20@100ms",
    ],
)
def test_unrequested_partial_names_remain_unknown(name: str) -> None:
    assert kind_of(name) is None
    assert isinstance(
        BinanceStreamDecoder().decode(partial_wire(partial_payload(), stream=name)), UnknownEvent
    )


@pytest.mark.parametrize("speed", [100, 500])
def test_partial_wire_golden_retains_all_original_fields_without_float_conversion(
    speed: int,
) -> None:
    data = partial_payload()
    data.update(ps="BTCUSDT", st=1)
    result = BinanceStreamDecoder().decode(partial_wire(data, stream=f"btcusdt@depth20@{speed}ms"))
    assert isinstance(result, PartialDepthEvent)
    assert result.stream == f"btcusdt@depth20@{speed}ms"
    assert (result.pair, result.venue_tag) == ("BTCUSDT", 1)
    snapshot = result.snapshot
    assert snapshot.symbol == "BTCUSDT"
    assert (snapshot.event_ms, snapshot.tx_ms) == (1_571_889_248_277, 1_571_889_248_276)
    assert (snapshot.first_id, snapshot.last_id, snapshot.prev_id) == (
        390_497_796,
        390_497_878,
        390_497_794,
    )
    # Original row order is carried, not silently sorted to look like a healthy book.
    assert snapshot.bids == (
        (Decimal("7403.89"), Decimal("0.002")),
        (Decimal("7403.90"), Decimal("3.906")),
    )
    assert snapshot.asks == (
        (Decimal("7405.96"), Decimal("0.15")),
        (Decimal("7406.63"), Decimal("1.013")),
    )
    assert snapshot.bids[0][1].as_tuple().exponent == -3


def test_same_depth_event_type_keeps_partial_and_diff_constructors_separate() -> None:
    decoder = BinanceStreamDecoder()
    data = partial_payload()
    partial = decoder.decode(partial_wire(data))
    diff = decoder.decode(partial_wire(data, stream="btcusdt@depth@100ms"))
    assert isinstance(partial, PartialDepthEvent)
    assert isinstance(diff, DepthEvent)
    assert diff.delta.bids == partial.snapshot.bids
    assert diff.delta.asks == partial.snapshot.asks
    assert diff.delta.prev_id == 390_497_794


def test_supplied_partial_sequence_and_clock_movement_are_not_rewritten_or_joined() -> None:
    decoder = BinanceStreamDecoder()
    data = partial_payload()
    data.update(U=20, u=20, pu=900, E=1, T=2)
    result = decoder.decode(partial_wire(data))
    assert isinstance(result, PartialDepthEvent)
    assert (result.snapshot.first_id, result.snapshot.last_id, result.snapshot.prev_id) == (
        20,
        20,
        900,
    )
    assert (result.snapshot.event_ms, result.snapshot.tx_ms) == (1, 2)
    older = partial_payload()
    older.update(U=5, u=6, pu=3)
    previous = decoder.decode(partial_wire(older))
    assert isinstance(previous, PartialDepthEvent)
    assert (previous.snapshot.first_id, previous.snapshot.last_id, previous.snapshot.prev_id) == (
        5,
        6,
        3,
    )


@pytest.mark.parametrize("field", ["e", "s", "E", "T", "U", "u", "pu", "b", "a"])
def test_partial_frame_requires_every_original_wire_field(field: str) -> None:
    data = partial_payload()
    del data[field]
    result = BinanceStreamDecoder().decode(partial_wire(data))
    assert isinstance(result, MalformedFrame)
    assert result.stream == "btcusdt@depth20@100ms"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("e", "bookTicker"),
        ("s", "ETHUSDT"),
        ("E", True),
        ("T", "1571889248276"),
        ("U", -1),
        ("u", 1.5),
        ("pu", None),
        ("ps", 1),
        ("st", True),
        ("b", [["7403.89"]]),
        ("b", [[7403.89, "1"]]),
        ("b", [["7403.89", True]]),
        ("b", [["7403.89", "-1"]]),
        ("a", [["NaN", "1"]]),
        ("a", [["1e31", "1"]]),
    ],
)
def test_a_bad_original_row_refuses_the_frame_without_partial_success(
    field: str, value: Any
) -> None:
    data = partial_payload()
    data[field] = value
    assert isinstance(BinanceStreamDecoder().decode(partial_wire(data)), MalformedFrame)


def test_empty_sides_and_extensions_remain_original_data_not_invented_coverage() -> None:
    data = partial_payload()
    data.update(b=[], a=[], exchange_extension={"ignored": True})
    result = BinanceStreamDecoder().decode(partial_wire(data))
    assert isinstance(result, PartialDepthEvent)
    assert result.snapshot.bids == ()
    assert result.snapshot.asks == ()


def test_partial_depth20_refuses_an_oversized_side_and_an_array_envelope() -> None:
    data = partial_payload()
    data["b"] = [[str(100 - index), "1"] for index in range(21)]
    assert isinstance(BinanceStreamDecoder().decode(partial_wire(data)), MalformedFrame)
    array = json.dumps({"stream": "btcusdt@depth20@100ms", "data": [partial_payload()]})
    assert isinstance(BinanceStreamDecoder().decode(array), MalformedFrame)


def test_envelope_reader_is_optional_and_defers_to_the_original_strict_decoder() -> None:
    decoder = BinanceStreamDecoder()
    assert isinstance(decoder, StreamEnvelopeReader)
    wire = partial_wire(partial_payload())
    assert decoder.stream_name(wire) == "btcusdt@depth20@100ms"
    assert isinstance(decoder.decode(wire), PartialDepthEvent)
    bad = partial_payload()
    bad["b"] = [["not_a_decimal", "1"]]
    deferred = partial_wire(bad)
    # The reader returns the envelope, never a health fact or a partially decoded snapshot.
    assert decoder.stream_name(deferred) == "btcusdt@depth20@100ms"
    assert isinstance(decoder.decode(deferred), MalformedFrame)


@pytest.mark.parametrize(
    "document",
    [
        {"result": None, "id": 1},
        {"e": "depthUpdate", "s": "BTCUSDT"},
        {"stream": "btcusdt@depth20@100ms", "data": {}, "result": None},
        {"stream": "btcusdt@depth20@100ms", "data": {}, "error": {}},
        {"stream": "btcusdt@depth20@100ms", "data": None},
        {"stream": "", "data": {}},
        {"stream": "bad stream", "data": {}},
    ],
)
def test_envelope_reader_reuses_existing_control_and_shape_refusals(
    document: dict[str, Any],
) -> None:
    assert BinanceStreamDecoder().stream_name(json.dumps(document)) is None


def test_envelope_reader_does_not_invent_a_subscription_or_prefix_grammar() -> None:
    decoder = BinanceStreamDecoder()
    wire = partial_wire(partial_payload(), stream="btcusdt@depth5@100ms")
    assert decoder.stream_name(wire) == "btcusdt@depth5@100ms"
    assert kind_of(decoder.stream_name(wire)) is None
    assert isinstance(decoder.decode(wire), UnknownEvent)
    assert decoder.stream_name("not json") is None
    assert decoder.stream_name("[]") is None
