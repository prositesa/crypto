"""The venue vocabulary of the multi-venue build (L0): which account, which listing segment, which
instrument, which unit, which coin, which margin arithmetic and which credential.

"Where does this contract trade, and what does one unit of it mean?" Four venues trade futures for
the program (``VenueId``): Binance (USD-M and COIN-M), Bybit (USDT linear perpetuals), OKX (USDT
swaps) and Kraken (Kraken Derivatives multi-collateral linear perpetuals, settled in USD). A venue
is the ACCOUNT identity: one key, one wallet, one reconciliation, one clock estimator, one
rate-pool family, one kill or pause state and one NAV ledger. A listing segment
(``ContractVenue``, defined in ``contract_family``) is one host family of one venue. Every table
here is TOTAL over its enum, and tests/unit/domain/test_venues.py pins each one.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md section 4.1
    "Identity", section 4.4 "Liquidation estimates", conflict C1, task MV0 and the ADDENDUM on
    non-ASCII symbols); the Phase 4 plan of 2026-10-15, P4 AMENDMENT 5 (task R4: "the liquidation
    estimate, the cost to open and the funding estimate take a MarginModel").
Filled in: Phase 4 (AR-P-04), task R4: ``MarginModel``, because the R4 margin arithmetic
    (``risk_money``) takes it and the user's decision of 2026-10-16 (multi-venue question Q22) ran
    R4 before the multi-venue task MV0. MV0 appended the rest: ``VenueId``, ``venue_of``,
    ``SEGMENTS_OF``, ``BINANCE_SEGMENTS``, ``require_binance_segment``, ``InstrumentKey``,
    ``CoinKey``, ``margin_model_of``, ``CredentialKind``, ``VenueDescriptor`` and
    ``VENUE_DESCRIPTORS``. ``ContractVenue``, ``QuantityUnit`` and ``quantity_unit_of`` are defined
    in ``contract_family`` (which this module imports; the other way round would be a cycle) and
    exported from here as well. Members are appended only; none is ever renamed. The Kraken plan
    of 2026-10-16 (.cache/kr-design/PLAN.md section 4.1 "Identity" and task KR0, with the FV
    hand-off H-FV9 of .cache/fv-design/PLAN.md section 9.1) appended the fourth venue:
    ``VenueId.KRAKEN``, its segment ``KRAKEN_PF``, ``MarginModel.KRAKEN_PF``,
    ``CredentialKind.HMAC_SHA512`` and the rows of every table here. Its risk arithmetic is a
    fail-closed placeholder until task KR1.

Decisions:

* ``require_binance_segment`` is the guard of every Binance-only code path (plan check K1: a branch
  ``X if venue is USD_M else Y`` written for two members would send a Bybit or OKX segment to the
  COIN-M side). It raises before anything is read, chosen or sent.
* ``InstrumentKey(segment, symbol)`` is the only key of a per-instrument fact. Its text form is
  ``<SEGMENT>:<SYMBOL>`` (``BYBIT_LINEAR:BTCUSDT``); the symbol is the venue's own (an OKX
  ``instId`` such as ``BTC-USDT-SWAP`` included) and obeys ``exchange_models.Symbol``.
* NON-ASCII SYMBOLS (the plan's ADDENDUM of 2026-10-16): Binance lists USD-M perpetuals named in
  Chinese (LIVE archive: ``币安人生USDT``, ``哈基米USDT``). They are ACCEPTED for market data, the
  scanner and every key here; the existing liquidity limits of the risk engine decide whether one
  is ever traded. ``Symbol`` already accepts them (BX-ENV-07), and ``CoinKey`` accepts upper case
  ASCII letters, digits and the CJK ideographs U+3400-U+4DBF and U+4E00-U+9FFF (the base asset of
  ``币安人生USDT`` is ``币安人生``), 1 to 20 characters.
* ``VenueDescriptor.credential_kinds`` are the kinds the PROGRAM uses, preferred first (plan 4.6):
  Binance an Ed25519 key pair made in core; Bybit an RSA-2048 key pair made in the router, or an
  HMAC key through the sealed form; OKX an HMAC key with its passphrase (the only kind OKX
  offers); Kraken an API key with its base64 private key, HMAC-SHA512 (the only kind Kraken
  Derivatives offers; Kraken plan 4.7).
* The Kraken MAIN account (the account ``VenueId.KRAKEN`` trades) is margined per symbol in the
  derivatives flex wallet: never a Unified Wallet, never portfolio-margined, and options are never
  enabled on it (FV hand-off H-FV9; the user's decision Q-FV-31). Kraken options belong to a
  separate derivatives subaccount, which is not this venue's account.

No I/O, no clock, no configuration value.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from enum import property as enum_property
from types import CellType, CodeType, DynamicClassAttribute, FunctionType, MappingProxyType
from typing import Annotated, Final

from pydantic import AfterValidator, StrictStr, TypeAdapter, ValidationError

from trader_domain.contract_family import ContractVenue, QuantityUnit, quantity_unit_of
from trader_domain.exchange_models import Symbol

__all__ = [
    "BINANCE_SEGMENTS",
    "COIN_KEY_MAX_LENGTH",
    "COIN_KEY_PATTERN",
    "INSTRUMENT_KEY_SEPARATOR",
    "SEGMENTS_OF",
    "VENUE_DESCRIPTORS",
    "CoinKey",
    "ContractVenue",
    "CredentialKind",
    "InstrumentKey",
    "MarginModel",
    "QuantityUnit",
    "VenueDescriptor",
    "VenueId",
    "coin_key",
    "margin_model_of",
    "quantity_unit_of",
    "require_binance_segment",
    "venue_of",
]


# ---------------------------------------------------------------------------------------------
# The venues and their listing segments
# ---------------------------------------------------------------------------------------------


class VenueId(StrEnum):
    """The venue, that is the trading ACCOUNT (multi-venue plan 4.1). Members are appended only.

    The member order is the fixed order of the routing tie rule (plan conflict C18): Binance, then
    Bybit, then OKX, then Kraken (Kraken plan 4.1: appended by task KR0, last in every tie).
    """

    BINANCE = "BINANCE"
    BYBIT = "BYBIT"
    OKX = "OKX"
    KRAKEN = "KRAKEN"


_VENUE_OF_SEGMENT: Final = MappingProxyType(
    {
        ContractVenue.USD_M: VenueId.BINANCE,
        ContractVenue.COIN_M: VenueId.BINANCE,
        ContractVenue.BYBIT_LINEAR: VenueId.BYBIT,
        ContractVenue.OKX_SWAP: VenueId.OKX,
        ContractVenue.KRAKEN_PF: VenueId.KRAKEN,
    }
)

SEGMENTS_OF: Final[Mapping[VenueId, tuple[ContractVenue, ...]]] = MappingProxyType(
    {
        VenueId.BINANCE: (ContractVenue.USD_M, ContractVenue.COIN_M),
        VenueId.BYBIT: (ContractVenue.BYBIT_LINEAR,),
        VenueId.OKX: (ContractVenue.OKX_SWAP,),
        VenueId.KRAKEN: (ContractVenue.KRAKEN_PF,),
    }
)
"""The listing segments of each venue, in member order: the inverse of ``venue_of`` (total)."""

BINANCE_SEGMENTS: Final[tuple[ContractVenue, ...]] = (ContractVenue.USD_M, ContractVenue.COIN_M)
"""The two Binance listing segments, USD-M then COIN-M. Every Binance-only iteration uses this
tuple, never ``ContractVenue`` itself (tests/architecture/test_venue_static.py)."""


def _segment(value: object) -> ContractVenue:
    if not isinstance(value, ContractVenue):
        raise TypeError("not a listing segment")
    return value


def venue_of(segment: ContractVenue) -> VenueId:
    """The venue whose account trades ``segment`` (a total table).

    Raises:
        TypeError: ``segment`` is not a ``ContractVenue``.
    """
    return _VENUE_OF_SEGMENT[_segment(segment)]


def require_binance_segment(segment: ContractVenue) -> ContractVenue:
    """``segment`` itself when it is one of ``BINANCE_SEGMENTS``: the guard of a Binance-only path.

    Every function written for USD-M and COIN-M calls it first (multi-venue plan K1 and task MV0),
    so a Bybit, OKX or Kraken segment is refused before anything is read, chosen or sent, instead
    of being taken down the COIN-M arm of a two-way branch or reaching a lookup table that has no
    row for it.

    Raises:
        TypeError: ``segment`` is not a ``ContractVenue``.
        ValueError: ``segment`` is the listing segment of another venue.
    """
    checked = _segment(segment)
    if checked not in BINANCE_SEGMENTS:
        raise ValueError(
            f"the listing segment {checked.value} belongs to {venue_of(checked).value}, "
            "not to Binance: this path serves the Binance segments only"
        )
    return checked


# ---------------------------------------------------------------------------------------------
# The key of an instrument, and the coin under it
# ---------------------------------------------------------------------------------------------

INSTRUMENT_KEY_SEPARATOR: Final = ":"
"""Between the segment and the symbol in the text form of an ``InstrumentKey``."""
_SYMBOL: Final = TypeAdapter(Symbol)


@dataclass(frozen=True, slots=True, order=True)
class InstrumentKey:
    """The key of one listed instrument: its listing segment and the venue's own symbol.

    The only key of a per-instrument fact, in L0 and in the Store (multi-venue plan 4.1): two
    venues list ``BTCUSDT`` and a bare symbol cannot tell them apart. Frozen, hashable, ordered by
    (segment, symbol). The text form is ``<SEGMENT>:<SYMBOL>``; ``parse`` reads it back exactly.

    Raises (on construction):
        TypeError: ``segment`` is not a ``ContractVenue``.
        ValueError: ``symbol`` is not a valid exchange symbol (``exchange_models.Symbol``).
    """

    segment: ContractVenue
    symbol: str

    def __post_init__(self) -> None:
        """Refuse a key that is not a segment and a symbol."""
        _segment(self.segment)
        try:
            _SYMBOL.validate_python(self.symbol, strict=True)
        except ValidationError:
            raise ValueError("not a valid exchange symbol") from None

    @property
    def venue(self) -> VenueId:
        """The venue of the segment."""
        return venue_of(self.segment)

    @property
    def text(self) -> str:
        """``<SEGMENT>:<SYMBOL>``, for example ``OKX_SWAP:BTC-USDT-SWAP``."""
        return f"{self.segment.value}{INSTRUMENT_KEY_SEPARATOR}{self.symbol}"

    def __str__(self) -> str:
        """The text form."""
        return self.text

    @classmethod
    def parse(cls, text: str) -> "InstrumentKey":
        """The key whose text form is ``text``; the segment ends at the first separator.

        Raises:
            TypeError: ``text`` is not a string.
            ValueError: ``text`` is not of the form ``<SEGMENT>:<SYMBOL>`` with a known segment
                and a valid symbol.
        """
        value: object = text
        if not isinstance(value, str):
            raise TypeError("an instrument key is a text <SEGMENT>:<SYMBOL>")
        name, separator, symbol = value.partition(INSTRUMENT_KEY_SEPARATOR)
        if not separator:
            raise ValueError("an instrument key is a text <SEGMENT>:<SYMBOL>")
        try:
            segment = ContractVenue(name)
        except ValueError:
            raise ValueError("an instrument key names an unknown listing segment") from None
        return cls(segment, symbol)


COIN_KEY_MAX_LENGTH: Final = 20
COIN_KEY_PATTERN: Final = r"^[A-Z0-9\u3400-\u4DBF\u4E00-\u9FFF]{1,20}$"
"""The coin key: 1 to 20 upper case ASCII letters, digits or CJK ideographs (U+3400-U+4DBF and
U+4E00-U+9FFF), the plan's ADDENDUM on non-ASCII symbols. No separator, no lower case, no space."""
_COIN_KEY: Final = re.compile(COIN_KEY_PATTERN)


def _valid_coin_key(value: str) -> str:
    if _COIN_KEY.fullmatch(value) is None:
        raise ValueError("not a coin key")
    return value


CoinKey = Annotated[StrictStr, AfterValidator(_valid_coin_key)]
"""The underlying coin (multi-venue plan 4.1): Binance ``baseAsset``, Bybit ``baseCoin`` with any
multiplier stripped, OKX ``ctValCcy``. One coin on two venues is one bet (plan conflict C8)."""
_COIN: Final = TypeAdapter(CoinKey)


def coin_key(text: str) -> str:
    """``text`` itself when it is a valid ``CoinKey``.

    Raises:
        ValueError: it is not one (not a string, empty, too long, a character outside the set).
    """
    try:
        return _COIN.validate_python(text, strict=True)
    except ValidationError:
        raise ValueError("not a coin key") from None


# ---------------------------------------------------------------------------------------------
# The margin arithmetic of a segment
# ---------------------------------------------------------------------------------------------


class MarginModel(StrEnum):
    """The margin arithmetic of a contract: how its liquidation price, its cost to open and its
    funding are computed (multi-venue plan 4.1). Members are appended only.

    BINANCE_USDM: linear, sized in the base asset, margined in the quote asset; the liquidation
        formula is VERIFIED (a LIVE reproduction of the exchange's FAQ example).
    BINANCE_COINM: inverse, sized in contracts of a fixed USD value, margined in the coin; the
        formula is DERIVED and UNVERIFIED until Phase 5 compares the exchange's own price.
    BYBIT_LINEAR: linear USDT perpetual, sized in the base asset; ISOLATED formula of the venue's
        help centre, an ESTIMATE until Phase 5 compares the venue's ``liqPrice``.
    OKX_SWAP: linear USDT swap, sized in contracts of ``contract_value`` coin each (CONTRACT_LINEAR,
        ``ctVal x ctMult``); ISOLATED formula of the venue's help page, an ESTIMATE until Phase 5
        compares the venue's ``liqPx``.
    KRAKEN_PF: Kraken Derivatives multi-collateral linear perpetual (``PF_``), sized in the base
        coin (one contract is one base unit), quoted, margined and settled in USD in the flex
        wallet of the MAIN account, ISOLATED per symbol through its ``maxLeverage`` preference.
        That account is never a Unified Wallet and never portfolio-margined, and options are never
        enabled on it (FV hand-off H-FV9): a margin model outside this isolated one is not this
        row. Kraken plan task KR0 appended the member with NO formula: ``risk_money`` answers
        CALC_FAILURE for its liquidation estimate and refuses its cost and funding until task KR1
        gives the row its line (``kraken_isolated_line``, an ESTIMATE until Phase 5 compares the
        venue's own liquidation threshold).
    """

    BINANCE_USDM = "BINANCE_USDM"
    BINANCE_COINM = "BINANCE_COINM"
    BYBIT_LINEAR = "BYBIT_LINEAR"
    OKX_SWAP = "OKX_SWAP"
    KRAKEN_PF = "KRAKEN_PF"


_MARGIN_MODELS: Final = MappingProxyType(
    {
        ContractVenue.USD_M: MarginModel.BINANCE_USDM,
        ContractVenue.COIN_M: MarginModel.BINANCE_COINM,
        ContractVenue.BYBIT_LINEAR: MarginModel.BYBIT_LINEAR,
        ContractVenue.OKX_SWAP: MarginModel.OKX_SWAP,
        ContractVenue.KRAKEN_PF: MarginModel.KRAKEN_PF,
    }
)


def margin_model_of(segment: ContractVenue) -> MarginModel:
    """The margin arithmetic of the contracts of ``segment`` (a total table).

    Raises:
        TypeError: ``segment`` is not a ``ContractVenue``.
    """
    return _MARGIN_MODELS[_segment(segment)]


# ---------------------------------------------------------------------------------------------
# Credentials and the descriptor of a venue
# ---------------------------------------------------------------------------------------------


class CredentialKind(StrEnum):
    """The kind of an API credential (multi-venue plan 4.6). Members are appended only.

    KEYPAIR_ED25519: an Ed25519 key pair made by the program; only the public key leaves.
    KEYPAIR_RSA2048: an RSA-2048 key pair made by the program (PKCS#1 v1.5, SHA-256).
    HMAC: an API key and its secret (HMAC-SHA256).
    HMAC_PASSPHRASE: an API key, its secret and its passphrase (HMAC-SHA256).
    HMAC_SHA512: a Kraken Derivatives API key and its base64 private key; Authent =
        base64(HMAC-SHA512(b64decode(secret), SHA256(postData + nonce + endpointPath))) (Kraken
        plan 4.7 and task KR0). The documented private key is 88 base64 characters (66 bytes);
        the signer never assumes a length.
    """

    KEYPAIR_ED25519 = "KEYPAIR_ED25519"
    KEYPAIR_RSA2048 = "KEYPAIR_RSA2048"
    HMAC = "HMAC"
    HMAC_PASSPHRASE = "HMAC_PASSPHRASE"  # noqa: S105 - a kind name, not a credential
    HMAC_SHA512 = "HMAC_SHA512"


@dataclass(frozen=True, slots=True)
class VenueDescriptor:
    """What the program knows of a venue without asking it: its name, its segments and the kinds
    of credential it uses there (preferred first). No host, no path and no number: those are the
    adapter's settings.

    Raises (on construction):
        ValueError: the segments are not exactly ``SEGMENTS_OF[venue]``, the name is empty, or the
            credential kinds are empty or repeat one.
    """

    venue: VenueId
    display_name: str
    segments: tuple[ContractVenue, ...]
    credential_kinds: tuple[CredentialKind, ...]

    def __post_init__(self) -> None:
        """Refuse a descriptor that disagrees with the segment table."""
        if not isinstance(self.venue, VenueId):
            raise TypeError("not a venue")
        if self.segments != SEGMENTS_OF[self.venue]:
            raise ValueError("the segments of a venue are those of SEGMENTS_OF")
        if not self.display_name or not self.display_name.isprintable():
            raise ValueError("a venue has a printable display name")
        kinds = self.credential_kinds
        if (
            not kinds
            or len(set(kinds)) != len(kinds)
            or not all(isinstance(kind, CredentialKind) for kind in kinds)
        ):
            raise ValueError("a venue has distinct credential kinds, at least one")


VENUE_DESCRIPTORS: Final[Mapping[VenueId, VenueDescriptor]] = MappingProxyType(
    {
        VenueId.BINANCE: VenueDescriptor(
            venue=VenueId.BINANCE,
            display_name="Binance",
            segments=(ContractVenue.USD_M, ContractVenue.COIN_M),
            credential_kinds=(CredentialKind.KEYPAIR_ED25519,),
        ),
        VenueId.BYBIT: VenueDescriptor(
            venue=VenueId.BYBIT,
            display_name="Bybit",
            segments=(ContractVenue.BYBIT_LINEAR,),
            credential_kinds=(CredentialKind.KEYPAIR_RSA2048, CredentialKind.HMAC),
        ),
        VenueId.OKX: VenueDescriptor(
            venue=VenueId.OKX,
            display_name="OKX",
            segments=(ContractVenue.OKX_SWAP,),
            credential_kinds=(CredentialKind.HMAC_PASSPHRASE,),
        ),
        VenueId.KRAKEN: VenueDescriptor(
            venue=VenueId.KRAKEN,
            display_name="Kraken",
            segments=(ContractVenue.KRAKEN_PF,),
            credential_kinds=(CredentialKind.HMAC_SHA512,),
        ),
    }
)
"""The descriptor of each venue (a total table, in ``VenueId`` order)."""


type _SegmentSupplierMetadata = tuple[
    FunctionType,
    CodeType,
    dict[str, object],
    tuple[CellType, ...] | None,
    tuple[object, ...],
    tuple[object, ...] | None,
    dict[str, object] | None,
]


type _NativeSegmentEnumShape = tuple[
    type[object], tuple[type[object], ...], tuple[tuple[type[object], str, object], ...]
]
type _NativeSegmentMemberShape = tuple[object, tuple[tuple[str, object], ...]]


def _native_segment_enum_snapshot() -> tuple[
    tuple[_NativeSegmentEnumShape, ...], tuple[_SegmentSupplierMetadata, ...], object
]:
    """Snapshot only enum slots/property functions consumed by the existing vocabulary."""
    class_field = type.__getattribute__
    missing = object()
    names = (
        "__getattribute__",
        "__getattr__",
        "__instancecheck__",
        "__get__",
        "__set__",
        "__delete__",
        "__hash__",
        "__eq__",
        "__ne__",
        "__dict__",
        "value",
    )
    enums = tuple(
        (
            kind,
            class_field(kind, "__mro__"),
            tuple(
                (base, name, class_field(base, "__dict__").get(name, missing))
                for base in (*class_field(kind, "__mro__"), *class_field(type(kind), "__mro__"))
                for name in (
                    *names,
                    *(
                        kind.__members__
                        if base is kind and kind in (ContractVenue, VenueId, MarginModel)
                        else ()
                    ),
                )
            ),
        )
        for kind in (ContractVenue, VenueId, MarginModel, enum_property, DynamicClassAttribute)
    )
    functions = tuple(
        (
            operation,
            operation.__code__,
            operation.__globals__,
            operation.__closure__,
            tuple(cell.cell_contents for cell in operation.__closure__ or ()),
            operation.__defaults__,
            operation.__kwdefaults__,
        )
        for _kind, _mro, fields in enums
        for _base, _name, value in fields
        for operation in (
            value.fget if isinstance(value, (property, DynamicClassAttribute)) else value,
        )
        if type(operation) is FunctionType
    )
    return enums, functions, missing


def _native_segment_member_snapshot(
    descriptors: tuple[DynamicClassAttribute, ...],
) -> tuple[tuple[_NativeSegmentMemberShape, ...], object]:
    own_field = object.__getattribute__
    missing = object()
    members: tuple[_NativeSegmentMemberShape, ...] = tuple(
        (
            member,
            tuple(
                (name, own_field(member, "__dict__").get(name, missing))
                for name in ("_value_", "_name_", "__objclass__")
            ),
        )
        for kind in (ContractVenue, VenueId, MarginModel)
        for member in kind
    )
    members += tuple(
        (
            descriptor,
            tuple(
                (name, own_field(descriptor, "__dict__").get(name, missing))
                for name in (
                    "fget",
                    "fset",
                    "fdel",
                    "member",
                    "_attr_type",
                    "_cls_type",
                    "name",
                    "clsname",
                )
            ),
        )
        for descriptor in descriptors
    )
    return members, missing


def _complete_native_segment_enum_checks(
    enum_snapshot: tuple[
        tuple[_NativeSegmentEnumShape, ...], tuple[_SegmentSupplierMetadata, ...], object
    ],
    member_snapshot: Callable[
        [tuple[DynamicClassAttribute, ...]], tuple[tuple[_NativeSegmentMemberShape, ...], object]
    ],
) -> Callable[[], None]:
    enums, functions, absent_slot = enum_snapshot
    descriptors = tuple(
        value
        for _kind, _mro, fields in enums
        for _base, _name, value in fields
        if isinstance(value, DynamicClassAttribute)
    )
    members, absent_member = member_snapshot(descriptors)
    class_field, own_field = type.__getattribute__, object.__getattribute__
    length_of, pairwise, every = len, zip, all
    error = ValueError

    def check() -> None:
        for operation, code, scope, cells, values, defaults, keyword_defaults in functions:
            if (
                operation.__code__ is not code
                or operation.__globals__ is not scope
                or operation.__closure__ is not cells
                or operation.__defaults__ is not defaults
                or operation.__kwdefaults__ is not keyword_defaults
                or length_of(operation.__closure__ or ()) != length_of(values)
                or not every(
                    cell.cell_contents is value
                    for cell, value in pairwise(operation.__closure__ or (), values, strict=True)
                )
            ):
                raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        for kind, mro, fields in enums:
            if class_field(kind, "__mro__") is not mro or not every(
                class_field(base, "__dict__").get(name, absent_slot) is value
                for base, name, value in fields
            ):
                raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        for member, member_fields in members:
            if not every(
                own_field(member, "__dict__").get(name, absent_member) is value
                for name, value in member_fields
            ):
                raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")

    return check


def _complete_native_segment_supplier(
    enum_check: Callable[[], None],
) -> tuple[
    _SegmentSupplierMetadata,
    Callable[
        [], tuple[Callable[[ContractVenue], ContractVenue], Callable[[ContractVenue], MarginModel]]
    ],
]:
    """Retain only the existing guard/model and their actually consumed operands."""
    home = globals()
    kind_of, function_kind = type, FunctionType
    length_of, pairwise, every = len, zip, all
    error = ValueError
    missing = object()
    functions = tuple(
        (
            name,
            operation,
            operation.__code__,
            operation.__globals__,
            operation.__closure__,
            tuple(cell.cell_contents for cell in operation.__closure__ or ()),
            operation.__defaults__,
            operation.__kwdefaults__,
        )
        for name, operation in (
            ("_segment", _segment),
            ("venue_of", venue_of),
            (require_binance_segment.__name__, require_binance_segment),
            ("margin_model_of", margin_model_of),
        )
    )
    operands = tuple(
        (name, home.get(name, missing))
        for name in (
            "ContractVenue",
            "VenueId",
            "MarginModel",
            "BINANCE_SEGMENTS",
            "_VENUE_OF_SEGMENT",
            "_MARGIN_MODELS",
            "isinstance",
            "TypeError",
            "ValueError",
        )
    )
    builtins_scope = object.__getattribute__(require_binance_segment, "__builtins__")
    builtin_operands = tuple(
        (name, builtins_scope.get(name, missing))
        for name in ("isinstance", "TypeError", "ValueError")
    )
    tables = tuple((table, tuple(table.items())) for table in (_VENUE_OF_SEGMENT, _MARGIN_MODELS))
    if not isinstance(enum_check, FunctionType):
        raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
    enum_shape = (
        enum_check,
        enum_check.__code__,
        enum_check.__globals__,
        enum_check.__closure__,
        tuple(cell.cell_contents for cell in enum_check.__closure__ or ()),
        enum_check.__defaults__,
        enum_check.__kwdefaults__,
    )
    operations = (require_binance_segment, margin_model_of)
    declaration: list[_SegmentSupplierMetadata] = []

    def current() -> tuple[
        Callable[[ContractVenue], ContractVenue], Callable[[ContractVenue], MarginModel]
    ]:
        if (
            length_of(declaration) != 1
            or home.get("_NATIVE_SEGMENT_SUPPLIER") is not declaration[0]
            or home.get("_native_segment_operations") is not declaration[0][0]
        ):
            raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        for name, operation, code, scope, cells, values, defaults, keyword_defaults in functions:
            if (
                home.get(name) is not operation
                or kind_of(operation) is not function_kind
                or operation.__code__ is not code
                or operation.__globals__ is not scope
                or operation.__closure__ is not cells
                or operation.__defaults__ is not defaults
                or operation.__kwdefaults__ is not keyword_defaults
                or length_of(operation.__closure__ or ()) != length_of(values)
                or not every(
                    cell.cell_contents is value
                    for cell, value in pairwise(operation.__closure__ or (), values, strict=True)
                )
            ):
                raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        if not every(home.get(name, missing) is value for name, value in operands):
            raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        if not every(
            builtins_scope.get(name, missing) is value for name, value in builtin_operands
        ):
            raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        if (
            enum_check.__code__ is not enum_shape[1]
            or enum_check.__globals__ is not enum_shape[2]
            or enum_check.__closure__ is not enum_shape[3]
            or enum_check.__defaults__ is not enum_shape[5]
            or enum_check.__kwdefaults__ is not enum_shape[6]
            or not every(
                cell.cell_contents is value
                for cell, value in pairwise(
                    enum_check.__closure__ or (), enum_shape[4], strict=True
                )
            )
        ):
            raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        enum_check()
        for table, rows in tables:
            if length_of(table) != length_of(rows) or not every(
                table.get(key, missing) is value for key, value in rows
            ):
                raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        return operations

    if not isinstance(current, FunctionType):
        raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
    declaration.append(
        (
            current,
            current.__code__,
            current.__globals__,
            current.__closure__,
            tuple(cell.cell_contents for cell in current.__closure__ or ()),
            current.__defaults__,
            current.__kwdefaults__,
        )
    )
    return declaration[0], current


_NATIVE_SEGMENT_SUPPLIER, _native_segment_operations = _complete_native_segment_supplier(
    _complete_native_segment_enum_checks(
        _native_segment_enum_snapshot(), _native_segment_member_snapshot
    )
)
del (
    _complete_native_segment_supplier,
    _complete_native_segment_enum_checks,
    _native_segment_enum_snapshot,
    _native_segment_member_snapshot,
)
