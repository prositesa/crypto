"""The endpoint allow-list of the safe box: rows, DENY and the canonical request builders.

Owner document: .cache/si-design/PLAN.md section 4.6 (the endpoint rows of the four venues, the
    refused-by-name list, the rule on the sets), 4.5 G1 and G18, 4.4 (gate.write, gate.read),
    6.D (the Kraken rows) and SI AMENDMENT FV; task SI2.
Filled in: task SI2 of the SAFE BOX plan (cache candidate; no signing, no network).

Public names (SI2):
* ``build(venue, segment, endpoint_id, params)``: the ``CanonicalRequest`` of a WRITE row
  ({method, host, path, query, body, nonsecret_headers}), or ``AllowlistRefusedError``;
* ``build_read(venue, segment, path_or_read_id, params)``: always GET for a path; an exact READ row
  keeps its method and closed schema; a WRITE row is refused;
* ``read_allowed(venue, method, path)``: true only for GET under a listed prefix or for an exact
  READ row, never for a path refused by name;
* ``DENY``: the refused-by-name list of every venue, checked before the allow rows;
* ``Row``, ``ParamSchema`` and ``ProtectForm`` (``trader_safebox.venues.common``).
"""

from collections.abc import Iterable, Mapping
from functools import cache
from typing import Final

from trader_safebox.venues import binance, bybit, kraken, okx
from trader_safebox.venues.common import (
    GUARD_ROLES,
    OWN_CLIENT_ID_RE,
    AllowList,
    AllowlistDataError,
    AllowlistRefusedError,
    CanonicalRequest,
    DenyList,
    Encoder,
    Kind,
    Minter,
    ParamSchema,
    ProtectForm,
    Reason,
    Row,
    read_document,
)
from trader_safebox.wire import Venue

__all__ = (
    "DENY",
    "GUARD_ROLES",
    "OWN_CLIENT_ID_RE",
    "AllowList",
    "AllowlistDataError",
    "AllowlistRefusedError",
    "CanonicalRequest",
    "Kind",
    "Minter",
    "ParamSchema",
    "ProtectForm",
    "Reason",
    "Row",
    "build",
    "build_read",
    "read_allowed",
    "table",
)


def _encoder(venue: Venue, document: Mapping[str, object]) -> Encoder:
    if venue is Venue.KRAKEN:
        raw = document["constants"]
        if not isinstance(raw, Mapping):
            raise AllowlistDataError("constants: an object is required")
        return kraken.encoder_for(raw)
    return {Venue.BINANCE: binance.ENCODER, Venue.BYBIT: bybit.ENCODER, Venue.OKX: okx.ENCODER}[
        venue
    ]


@cache
def table(venue: Venue) -> AllowList:
    """The allow-list of ``venue``, read once from its data file (a defect refuses it)."""
    document = read_document(venue)
    return AllowList.from_document(venue, document, _encoder(venue, document))


def build(
    venue: Venue,
    segment: str,
    endpoint_id: str,
    params: Mapping[str, str] | Iterable[tuple[str, str]],
    *,
    host: str | None = None,
    minter: Minter = Minter.CORE,
) -> CanonicalRequest:
    """The canonical request of a WRITE row of ``venue`` (4.6), or ``AllowlistRefusedError``."""
    return table(venue).build(segment, endpoint_id, params, host=host, minter=minter)


def build_read(
    venue: Venue,
    segment: str,
    target: str,
    params: Mapping[str, str] | Iterable[tuple[str, str]],
    *,
    host: str | None = None,
) -> CanonicalRequest:
    """The canonical signed read of ``venue`` (4.4 gate.read), or ``AllowlistRefusedError``."""
    return table(venue).build_read(segment, target, params, host=host)


def read_allowed(venue: Venue, method: str, path: str) -> bool:
    """True only for GET under a listed prefix or for an exact READ row of ``venue`` (4.6)."""
    return table(venue).read_allowed(method, path)


DENY: Final = DenyList(table)
"""The refused-by-name list of every venue (4.6), read from the data files."""
