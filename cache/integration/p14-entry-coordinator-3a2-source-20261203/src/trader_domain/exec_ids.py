"""Deterministic execution identities (Phase 5 E1, C-01 and section 6).

AMEND4 fixes the wire form at 32 characters without a dash and binds the listing
segment, not just the exchange. AMEND5 adds three guard-owned recognition roles;
core never mints them. Exchange-generated ownership comes from each adapter's
native fields, so the common classifier recognizes only our exact wire shape.

An OWN-shaped id is not send, adoption or guard-SENT authority. Durable dispatch
and reconciliation still have to establish those facts (N1-N7 and AMEND5).
This module has no clock, entropy, I/O or mutable dispatch counter.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader_domain.canonical_json import CONTENT_ID_CHARS, canonical_sha256, crockford_base32
from trader_domain.contract_family import ContractVenue


class ClientIdRole(StrEnum):
    """C-01's original roles, then AMEND4's two and AMEND5's three guard roles."""

    ENT = "ent"
    ADD = "add"
    RPL = "rpl"
    RED = "red"
    CLS = "cls"
    STP = "stp"
    TKP = "tkp"
    TRL = "trl"
    EMG = "emg"
    BKP = "bkp"
    BRC = "brc"
    LQR = "lqr"
    XSC = "xsc"
    KFL = "kfl"
    MAN = "man"
    DRL = "drl"
    LGU = "lgu"
    GPS = "gps"
    GFL = "gfl"
    GFD = "gfd"


class BookLetter(StrEnum):
    """Section 6's wire letters; the existing risk book remains its own type."""

    LIVE = "L"
    PAPER = "P"
    SIMULATION = "S"
    BACKTEST = "B"


class DispatchPurpose(StrEnum):
    """The complete section 6 dispatch-key purpose catalogue, in original order."""

    PRIMARY = "PRIMARY"
    PROTECT_STOP = "PROTECT_STOP"
    PROTECT_TP = "PROTECT_TP"
    PROTECT_TRAIL = "PROTECT_TRAIL"
    AMEND = "AMEND"
    CANCEL_ENTRY = "CANCEL_ENTRY"
    CLEANUP = "CLEANUP"
    SETTING_MARGIN = "SETTING_MARGIN"
    SETTING_LEVERAGE = "SETTING_LEVERAGE"
    EMERGENCY = "EMERGENCY"
    OUTAGE_CLOSE = "OUTAGE_CLOSE"
    KILL_FLATTEN = "KILL_FLATTEN"
    LIQ_REDUCE = "LIQ_REDUCE"
    EXCESS_CLOSE = "EXCESS_CLOSE"
    MANAGEMENT_CLOSE = "MANAGEMENT_CLOSE"
    MANAGEMENT_REDUCE = "MANAGEMENT_REDUCE"


class Ownership(StrEnum):
    """Common ownership vocabulary; exchange facts are set by venue adapters."""

    OWN = "OWN"
    FOREIGN = "FOREIGN"
    EXCHANGE_LIQUIDATION = "EXCHANGE_LIQUIDATION"
    EXCHANGE_ADL = "EXCHANGE_ADL"
    EXCHANGE_SETTLEMENT = "EXCHANGE_SETTLEMENT"


_CROCKFORD: Final = r"[0-9A-HJKMNP-TV-Z]"
_INTENT: Final = re.compile(rf"ti_{_CROCKFORD}{{26}}")
_MAX_ATTEMPT: Final = 99  # The two decimal digits in AMEND4's physical wire form.
_GUARD_ROLES: Final = frozenset({ClientIdRole.GPS, ClientIdRole.GFL, ClientIdRole.GFD})
_ROLE_ALTERNATIVES: Final = "|".join(role.value for role in ClientIdRole)
OWN_CLIENT_ID_RE: Final = re.compile(
    rf"\A(?:{_ROLE_ALTERNATIVES})[LPSB][0-9]{{2}}{_CROCKFORD}{{26}}\Z"
)
"""AMEND4/5 exact ownership shape, including guard roles, without legacy dashes."""


def _nonnegative_integer(value: object, field: str) -> None:
    if type(value) is not int:
        raise TypeError(f"{field} must be a plain integer")
    if value < 0:
        raise ValueError(f"{field} must be nonnegative")


@dataclass(frozen=True, slots=True)
class DispatchKey:
    """Section 6's immutable key; database uniqueness and dispatch are later layers."""

    intent_id: str
    purpose: DispatchPurpose
    attempt: int
    slice: int

    def __post_init__(self) -> None:
        if not isinstance(self.intent_id, str):
            raise TypeError("intent_id must be text")
        if _INTENT.fullmatch(self.intent_id) is None:
            raise ValueError("intent_id must be ti_ followed by 26 Crockford characters")
        if not isinstance(self.purpose, DispatchPurpose):
            raise TypeError("purpose must be a DispatchPurpose")
        _nonnegative_integer(self.attempt, "attempt")
        if self.attempt > _MAX_ATTEMPT:
            raise ValueError("attempt must fit the two decimal digits of the client id")
        _nonnegative_integer(self.slice, "slice")


def client_id(
    key: DispatchKey,
    role: ClientIdRole,
    book: BookLetter,
    venue: ContractVenue,
    revision: int,
) -> str:
    """C-01/AMEND4: role3 + book + attempt2 + 26 Crockford SHA-256 characters.

    Every hash field is explicit. The existing canonical JSON/base32 implementation
    supplies the bytes and codec. Re-derivation after a restart has no new state.
    Core refuses AMEND5 guard-role minting even though their shape is recognized.
    """
    if not isinstance(key, DispatchKey):
        raise TypeError("key must be a DispatchKey")
    # Revalidate at the call boundary, including a key forged outside its constructor.
    DispatchKey.__post_init__(key)
    if not isinstance(role, ClientIdRole):
        raise TypeError("role must be a ClientIdRole")
    if role in _GUARD_ROLES:
        raise ValueError("role must be a core-mintable ClientIdRole")
    if not isinstance(book, BookLetter):
        raise TypeError("book must be a BookLetter")
    if not isinstance(venue, ContractVenue):
        raise TypeError("venue must be a ContractVenue listing segment")
    _nonnegative_integer(revision, "revision")
    digest = canonical_sha256(
        {
            "v": 1,
            "ti": key.intent_id,
            "revision": revision,
            "purpose": key.purpose.value,
            "attempt": key.attempt,
            "slice": key.slice,
            "venue": venue.value,
            "book": book.value,
        }
    )
    suffix = crockford_base32(bytes.fromhex(digest))[:CONTENT_ID_CHARS]
    return f"{role.value}{book.value}{key.attempt:02d}{suffix}"


def classify_client_id(value: str | None) -> Ownership:
    """Recognize wire shape only; native exchange ownership belongs to adapters.

    Missing, malformed, legacy dashed and unrecognized client ids are FOREIGN.
    Recognized guard ids still require a matching actual guard-SENT journal row;
    this function neither proves origin nor authorizes adoption.
    """
    if isinstance(value, str) and OWN_CLIENT_ID_RE.fullmatch(value) is not None:
        return Ownership.OWN
    return Ownership.FOREIGN
