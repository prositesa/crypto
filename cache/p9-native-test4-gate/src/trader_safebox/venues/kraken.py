"""Kraken Derivatives in the allow-list: the 6.D rows' encoding and the safe-box constants (SI2).

Owner document: .cache/si-design/PLAN.md section 6.D KRAKEN ROWS (the write rows KR-W1..KR-W5 and
    RS-KR with ``enabled`` false until KR15 builds and pins them, the signed-read rule, the refused
    list, the constants block of kraken.json; 6.D wins on Kraken), 4.5 Notation (f_v(KRAKEN) =
    F_V 0.0010, ATK2-02) and 4.6 (Kraken Derivatives).
Filled in: task SI2 of the SAFE BOX plan (cache candidate).

The rows are data (``data/allowlist/kraken.json``). A Kraken write is the URL-encoded postData:
the form body of POST and PUT while ``POST_BODY_FORM`` is FORM (U-KR-3, settled by RC-KR1), the
query otherwise; a GET is a query. The constants block is edited only on the safe-box page (6.D);
``f_v`` is CeilingView.f_v[KRAKEN], one source per venue (SI1).
"""

import ipaddress
import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
from typing import Final

from trader_safebox.venues.common import (
    DECIMAL_TEXT,
    AllowlistDataError,
    Encoder,
    Row,
    canonical_query,
    form_encoder,
    read_document,
)
from trader_safebox.wire import Venue

SEGMENTS: Final = ("KRAKEN_PF",)
"""The futures segment the designed rows license (FV LICENSED_AT_SEAM)."""
PATH_FORMS: Final = frozenset({"FULL", "SHORT"})
"""KRAKEN_AUTH_PATH_FORM and KRAKEN_HISTORY_PATH_FORM (U-KR-2)."""
BODY_FORMS: Final = frozenset({"FORM", "QUERY"})
"""POST_BODY_FORM (U-KR-3)."""
PLATFORM_TEXT: Final = re.compile(r"[a-z][a-z0-9_]{0,63}", re.ASCII)
"""KRAKEN_PLATFORM, the tier-table key (U-KR-7)."""


@dataclass(frozen=True, slots=True)
class KrakenConstants:
    """The constants block of kraken.json (6.D "Safe-box constants for KRAKEN")."""

    fixed_ip: str
    platform: str
    nonce_hwm_flush_s: int
    usdt_usd_basis_b: Decimal
    f_v: Decimal
    a: Decimal
    collar_margin: Decimal
    clock_max_uncertainty_ms: int
    clock_max_age_s: int
    auth_path_form: str
    history_path_form: str
    permission_fresh_s: int
    margin_view_max_age_s: int
    instruments_max_age_s: int
    post_body_form: str


_DECIMALS: Final = ("USDT_USD_BASIS_B", "F_V", "A", "COLLAR_MARGIN")
_INTEGERS: Final = (
    "NONCE_HWM_FLUSH_S", "KRAKEN_CLOCK_MAX_UNCERTAINTY_MS", "KRAKEN_CLOCK_MAX_AGE_S",
    "PERMISSION_FRESH_S", "MARGIN_VIEW_MAX_AGE_S", "INSTRUMENTS_MAX_AGE_S",
)  # fmt: skip
_TEXTS: Final = (
    "FIXED_IP", "KRAKEN_PLATFORM", "KRAKEN_AUTH_PATH_FORM", "KRAKEN_HISTORY_PATH_FORM",
    "POST_BODY_FORM",
)  # fmt: skip


def _decimal(raw: Mapping[str, object], key: str) -> Decimal:
    value = raw[key]
    if not isinstance(value, str) or not DECIMAL_TEXT.fullmatch(value):
        raise AllowlistDataError(f"constants.{key}: a Decimal string is required")
    return Decimal(value)


def _integer(raw: Mapping[str, object], key: str) -> int:
    value = raw[key]
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise AllowlistDataError(f"constants.{key}: a positive integer is required")
    return value


def _text(raw: Mapping[str, object], key: str) -> str:
    value = raw[key]
    if not isinstance(value, str) or not value:
        raise AllowlistDataError(f"constants.{key}: a string is required")
    return value


def parse_constants(raw: Mapping[str, object]) -> KrakenConstants:
    """The constants block, every key present and typed; anything else refuses it."""
    if set(raw) != {*_DECIMALS, *_INTEGERS, *_TEXTS}:
        raise AllowlistDataError(f"constants: keys {sorted(raw)}")
    fixed_ip = _text(raw, "FIXED_IP")
    try:
        address = ipaddress.ip_address(fixed_ip)
    except ValueError as error:
        raise AllowlistDataError("constants.FIXED_IP: an IPv4 address is required") from error
    if not isinstance(address, ipaddress.IPv4Address) or str(address) != fixed_ip:
        raise AllowlistDataError("constants.FIXED_IP: an IPv4 address is required")
    forms = (_text(raw, "KRAKEN_AUTH_PATH_FORM"), _text(raw, "KRAKEN_HISTORY_PATH_FORM"))
    if not set(forms) <= PATH_FORMS or _text(raw, "POST_BODY_FORM") not in BODY_FORMS:
        raise AllowlistDataError("constants: a path or body form outside its set")
    if not PLATFORM_TEXT.fullmatch(_text(raw, "KRAKEN_PLATFORM")):
        raise AllowlistDataError("constants.KRAKEN_PLATFORM: an identifier is required")
    return KrakenConstants(
        fixed_ip=fixed_ip,
        platform=_text(raw, "KRAKEN_PLATFORM"),
        nonce_hwm_flush_s=_integer(raw, "NONCE_HWM_FLUSH_S"),
        usdt_usd_basis_b=_decimal(raw, "USDT_USD_BASIS_B"),
        f_v=_decimal(raw, "F_V"),
        a=_decimal(raw, "A"),
        collar_margin=_decimal(raw, "COLLAR_MARGIN"),
        clock_max_uncertainty_ms=_integer(raw, "KRAKEN_CLOCK_MAX_UNCERTAINTY_MS"),
        clock_max_age_s=_integer(raw, "KRAKEN_CLOCK_MAX_AGE_S"),
        auth_path_form=forms[0],
        history_path_form=forms[1],
        permission_fresh_s=_integer(raw, "PERMISSION_FRESH_S"),
        margin_view_max_age_s=_integer(raw, "MARGIN_VIEW_MAX_AGE_S"),
        instruments_max_age_s=_integer(raw, "INSTRUMENTS_MAX_AGE_S"),
        post_body_form=_text(raw, "POST_BODY_FORM"),
    )


@cache
def constants() -> KrakenConstants:
    """The constants block of the shipped kraken.json."""
    raw = read_document(Venue.KRAKEN)["constants"]
    if not isinstance(raw, Mapping):
        raise AllowlistDataError("constants: an object is required")
    return parse_constants(raw)


def f_v() -> Decimal:
    """f_v(KRAKEN) = F_V, the guard's taker-fee ceiling (4.5 Notation, 6.D; 0.0010)."""
    return constants().f_v


def query_form(
    row: Row, params: Mapping[str, str]
) -> tuple[str, bytes, tuple[tuple[str, str], ...]]:
    """postData in the query (POST_BODY_FORM QUERY)."""
    del row
    return canonical_query(params), b"", ()


def encoder_for(raw_constants: Mapping[str, object]) -> Encoder:
    """The postData form the constants block names (6.D POST_BODY_FORM, U-KR-3)."""
    form = parse_constants(raw_constants).post_body_form
    return form_encoder if form == "FORM" else query_form
