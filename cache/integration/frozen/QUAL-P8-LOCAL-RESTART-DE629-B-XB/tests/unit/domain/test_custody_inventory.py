"""Independent literal custody metadata contracts; no producer or authority claim."""

import json
from typing import cast

import pytest

from trader_domain.custody_inventory import (
    CUSTODY_READ_ID,
    CustodyInventory,
    CustodyInventoryError,
    CustodyState,
    VenueCustody,
    decode_inventory,
    encode_inventory,
)
from trader_domain.venues import VenueId

_WIRE = (
    b'{"kind":"custody.inventory","request_id":"custody:1","venues":['
    b'{"state":"CONFIGURED","venue":"BINANCE"},'
    b'{"state":"ABSENT","venue":"BYBIT"},'
    b'{"state":"UNKNOWN","venue":"OKX"},'
    b'{"state":"UNKNOWN","venue":"KRAKEN"}],"version":1}'
)


def _inventory(request_id: str) -> CustodyInventory:
    return CustodyInventory(
        request_id,
        (
            VenueCustody(VenueId.BINANCE, CustodyState.CONFIGURED),
            VenueCustody(VenueId.BYBIT, CustodyState.ABSENT),
            VenueCustody(VenueId.OKX, CustodyState.UNKNOWN),
            VenueCustody(VenueId.KRAKEN, CustodyState.UNKNOWN),
        ),
    )


def test_closed_v1_literal_round_trip_preserves_each_distinct_observation() -> None:
    inventory = _inventory("custody:1")
    assert CUSTODY_READ_ID == "CORE-CUSTODY-V1"
    assert encode_inventory(inventory) == _WIRE
    assert decode_inventory(_WIRE, "custody:1") == inventory
    assert inventory.venues[1].state is CustodyState.ABSENT
    assert inventory.venues[2].state is CustodyState.UNKNOWN


@pytest.mark.parametrize("state", [CustodyState.ABSENT, CustodyState.UNKNOWN])
def test_all_absent_and_all_unknown_remain_different_data(state: CustodyState) -> None:
    inventory = CustodyInventory(
        "same-request",
        tuple(
            VenueCustody(venue, state)
            for venue in (VenueId.BINANCE, VenueId.BYBIT, VenueId.OKX, VenueId.KRAKEN)
        ),
    )
    raw = encode_inventory(inventory)
    restored = decode_inventory(raw, "same-request")
    assert restored == inventory
    assert all(row.state is state for row in restored.venues)


def test_read_request_id_accepts_original_safe_64_character_boundary() -> None:
    request_id = "Aa09_.:-" * 8
    inventory = _inventory(request_id)
    assert len(request_id) == 64
    assert decode_inventory(encode_inventory(inventory), request_id) == inventory


@pytest.mark.parametrize("request_id", ["", "x" * 65, "space id", "line\n", "أ©", True, 1, None])
def test_constructor_refuses_unsafe_or_nontext_request_ids(request_id: object) -> None:
    with pytest.raises(CustodyInventoryError, match=r"^CUSTODY_INVENTORY_REFUSED$"):
        _inventory(cast("str", request_id))


@pytest.mark.parametrize("fault", ["missing", "duplicate", "reordered", "list"])
def test_constructor_requires_the_complete_declared_venue_order(fault: str) -> None:
    original = _inventory("custody:1").venues
    if fault == "missing":
        rows = original[:-1]
    elif fault == "duplicate":
        rows = (*original[:-1], original[0])
    elif fault == "reordered":
        rows = (original[1], original[0], *original[2:])
    else:
        rows = cast("tuple[VenueCustody, ...]", list(original))
    with pytest.raises(CustodyInventoryError, match=r"^CUSTODY_INVENTORY_REFUSED$"):
        CustodyInventory("custody:1", rows)


@pytest.mark.parametrize(
    ("venue", "state"), [("BINANCE", CustodyState.CONFIGURED), (VenueId.BINANCE, "CONFIGURED")]
)
def test_constructor_requires_native_venue_and_state_enums(venue: object, state: object) -> None:
    with pytest.raises(CustodyInventoryError, match=r"^CUSTODY_INVENTORY_REFUSED$"):
        VenueCustody(cast("VenueId", venue), cast("CustodyState", state))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("approved", True),
        ("kind", "custody.inventory.other"),
        ("version", 2),
        ("version", True),
        ("version", "1"),
        ("request_id", "another-request"),
        ("request_id", "x" * 65),
        ("venues", {}),
    ],
)
def test_decoder_refuses_changed_or_extra_top_fields(field: str, value: object) -> None:
    document = json.loads(_WIRE)
    document[field] = value
    raw = json.dumps(document, sort_keys=True, separators=(",", ":")).encode("ascii")
    with pytest.raises(CustodyInventoryError, match=r"^CUSTODY_INVENTORY_REFUSED$"):
        decode_inventory(raw, "custody:1")


@pytest.mark.parametrize("field", ["kind", "version", "request_id", "venues"])
def test_decoder_refuses_missing_top_fields(field: str) -> None:
    document = json.loads(_WIRE)
    document.pop(field)
    raw = json.dumps(document, sort_keys=True, separators=(",", ":")).encode("ascii")
    with pytest.raises(CustodyInventoryError, match=r"^CUSTODY_INVENTORY_REFUSED$"):
        decode_inventory(raw, "custody:1")


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "extra",
        "duplicate",
        "reordered",
        "venue",
        "state",
        "extra_field",
        "missing_field",
        "scalar",
        "bool",
    ],
)
def test_decoder_refuses_closed_row_schema_changes_without_unknown_fallback(fault: str) -> None:
    document = json.loads(_WIRE)
    rows = document["venues"]
    if fault == "missing":
        rows.pop()
    elif fault == "extra":
        rows.append({"venue": "NEW", "state": "UNKNOWN"})
    elif fault == "duplicate":
        rows[3] = dict(rows[0])
    elif fault == "reordered":
        rows[0], rows[1] = rows[1], rows[0]
    elif fault == "venue":
        rows[0]["venue"] = "NEW"
    elif fault == "state":
        rows[0]["state"] = "READY"
    elif fault == "extra_field":
        rows[0]["key"] = "not-accepted"
    elif fault == "missing_field":
        rows[0].pop("state")
    elif fault == "scalar":
        rows[0] = None
    else:
        rows[0]["state"] = True
    raw = json.dumps(document, sort_keys=True, separators=(",", ":")).encode("ascii")
    with pytest.raises(CustodyInventoryError, match=r"^CUSTODY_INVENTORY_REFUSED$"):
        decode_inventory(raw, "custody:1")


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"{}",
        b"[]",
        b"true",
        b"null",
        b"not-json",
        b"\xff",
        b"\xef\xbb\xbf" + _WIRE,
        b" " + _WIRE,
        _WIRE + b"\n",
        _WIRE.replace(b'"version":1', b'"version":1,"version":1'),
        _WIRE.replace(b'"state":"ABSENT"', b'"state":"ABSENT","state":"UNKNOWN"'),
        b" " * 2049,
    ],
)
def test_decoder_refuses_invalid_or_noncanonical_wire(raw: bytes) -> None:
    with pytest.raises(CustodyInventoryError, match=r"^CUSTODY_INVENTORY_REFUSED$"):
        decode_inventory(raw, "custody:1")


def test_decoder_correlates_the_expected_request_without_relabeling() -> None:
    with pytest.raises(CustodyInventoryError, match=r"^CUSTODY_INVENTORY_REFUSED$"):
        decode_inventory(_WIRE, "another-request")
