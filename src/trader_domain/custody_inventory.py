"""Closed nonsecret custody observation DATA, without endpoint or send authority.

Only the actual producer can distinguish an absent credential from unavailable
custody. This codec supplies no such producer, clock, key or permission.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.venues import VenueId

CUSTODY_READ_ID: Final = "CORE-CUSTODY-V1"
CUSTODY_PAYLOAD_CAP_BYTES: Final = 2048
"""Engineering byte bound for this four-venue metadata payload, never a deadline."""

_REQUEST_ID: Final = re.compile(r"[A-Za-z0-9_.:-]{1,64}", re.ASCII)
_VENUES: Final = (VenueId.BINANCE, VenueId.BYBIT, VenueId.OKX, VenueId.KRAKEN)
_KIND: Final = "custody.inventory"
_VERSION: Final = 1


class CustodyInventoryError(ValueError):
    """A fixed refusal which includes no untrusted payload or custody detail."""

    def __init__(self) -> None:
        super().__init__("CUSTODY_INVENTORY_REFUSED")


class CustodyState(StrEnum):
    CONFIGURED = "CONFIGURED"
    ABSENT = "ABSENT"
    UNKNOWN = "UNKNOWN"


def _request_id(value: object) -> str:
    if type(value) is not str or _REQUEST_ID.fullmatch(value) is None:
        raise CustodyInventoryError
    return value


@dataclass(frozen=True, slots=True)
class VenueCustody:
    venue: VenueId
    state: CustodyState

    def __post_init__(self) -> None:
        if type(self.venue) is not VenueId or type(self.state) is not CustodyState:
            raise CustodyInventoryError


@dataclass(frozen=True, slots=True)
class CustodyInventory:
    request_id: str
    venues: tuple[VenueCustody, ...]

    def __post_init__(self) -> None:
        _request_id(self.request_id)
        if (
            type(self.venues) is not tuple
            or len(self.venues) != len(_VENUES)
            or any(type(row) is not VenueCustody for row in self.venues)
            or tuple(row.venue for row in self.venues) != _VENUES
        ):
            raise CustodyInventoryError


def encode_inventory(value: CustodyInventory) -> bytes:
    """Encode one validated observation in the sole canonical byte form."""
    if type(value) is not CustodyInventory:
        raise CustodyInventoryError
    checked = CustodyInventory(value.request_id, value.venues)
    body = canonical_bytes(
        {
            "kind": _KIND,
            "version": _VERSION,
            "request_id": checked.request_id,
            "venues": [
                {"venue": row.venue.value, "state": row.state.value} for row in checked.venues
            ],
        }
    )
    if len(body) > CUSTODY_PAYLOAD_CAP_BYTES:
        raise CustodyInventoryError
    return body


def decode_inventory(raw: bytes, request_id: str) -> CustodyInventory:
    """Decode this exact request's canonical observation; malformed is never UNKNOWN."""
    expected = _request_id(request_id)
    if type(raw) is not bytes or not 0 < len(raw) <= CUSTODY_PAYLOAD_CAP_BYTES:
        raise CustodyInventoryError
    try:
        value = loads_strict(raw)
        if (
            type(value) is not dict
            or set(value) != {"kind", "version", "request_id", "venues"}
            or value["kind"] != _KIND
            or type(value["version"]) is not int
            or value["version"] != _VERSION
            or value["request_id"] != expected
            or type(value["venues"]) is not list
            or canonical_bytes(value) != raw
        ):
            raise CustodyInventoryError
        rows: list[VenueCustody] = []
        for row in value["venues"]:
            if (
                type(row) is not dict
                or set(row) != {"venue", "state"}
                or type(row["venue"]) is not str
                or type(row["state"]) is not str
            ):
                raise CustodyInventoryError
            rows.append(VenueCustody(VenueId(row["venue"]), CustodyState(row["state"])))
        return CustodyInventory(expected, tuple(rows))
    except (CanonicalJsonError, ValueError, TypeError):
        raise CustodyInventoryError from None
