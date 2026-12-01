"""The MANAGE pack of one book: the document a brain position review is asked about, its
``pack_ref`` and ``pack_sha256``, and the ``ReviewPackIndex`` its reply is validated against (L0).

"What exactly does the POSITION_MANAGER see about the open trades of one book, and which index
does its ReviewV1 reply have to match?" ``manage_pack_of`` answers both from ONE set of rows:

* per open position (plan OP17, the M§22 list): ``trade_ref``, the instrument, the side, the
  thesis reference, the entry, R (the price distance ``d_stop`` and the open quantity), MFE and
  MAE in R with their marks and times, the ``state_ver`` the review must answer, the ExitProfile
  summary (the stop in force, the take-profit ladder and how many targets are used up, the
  break-even trigger, the trail and whether its exchange order is placed, the hard time stop in
  force and the soft one) and the caller's context records: structure, momentum, liquidity,
  volatility, funding, OI, opposing signals, the regime at entry and now, and the BTC state;
* each context field is a ``ContextFact`` (the caller's reading and the data reference it came
  from) or the explicit ``UNKNOWN``: the pack invents nothing, so a fact the caller does not have
  is written as ``"UNKNOWN"``, never filled in;
* the document lists the M§23 exit reasons the reply may give, pinned to ``ExitCategory``.

The document is written with ``canonical_json.canonical_bytes``; ``pack_sha256`` is the SHA-256
of those bytes and ``pack_ref`` is ``content_id(PACK_REF_PREFIX, document)`` (GLOSSARY 2.13, the
convention ``trader.plans.review`` uses for its batch references), so both follow from the bytes.
The positions are sorted by ``trade_ref``: the same trades in any order give the same bytes.
The ``ReviewPackIndex`` is read back from those bytes (``index_of_document``), so the validator
checks a reply against exactly what was packed, never against a second copy of the rows.

Refusals raise ``ManagePackError`` (a ``ValueError``) with a ``PackRefusalCode``: an empty trade
set, a repeated ``trade_ref``, more positions than one reply may list
(``manage_review.MAX_REVIEW_POSITIONS``), a closed position, a position of another book, and a
malformed value.

Readings (conservative, NOT decisions; the brain lead confirms or changes them):

* MFE and MAE in R are rounded half-even to ``R_PLACES`` (an engineering bound for display: R is a
  rational that need not end); the exact marks and times are carried next to them.
* The soft time stop is written as ``soft_at_ns``, the first whole nanosecond at which
  ``now >= t_fill + rho H`` holds (``manage_eval.time_stop_due``), with ``rho`` and ``mu``.

Owner document: the Phase 10-11 plan of 2026-10-15 (``.cache/p10-design/PLAN.md``) task OP17
    ("The MANAGE pack carries, per position (the M§22 list): thesis, entry, R, MFE and MAE,
    ExitProfile, structure, momentum, liquidity, volatility, funding, OI, opposing signals, regime
    at entry and now, BTC state") and section 6.10 (ReviewV1, ``pack_ref``); master-prompt M§22
    and M§23; GLOSSARY 2.13 (content ids).
Filled in: Phase 11 (AR-P-11), task OP17, the L0 pack content. The brain call and its wiring
    (``trader.agent.brain``) are not part of this module.

Pure L0: no I/O, no clock, no randomness, no float.
"""

import hashlib
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, fields
from decimal import ROUND_HALF_EVEN, Decimal, Inexact, localcontext
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from trader_domain.canonical_json import (
    CONTENT_ID_CHARS,
    CROCKFORD_ALPHABET,
    CanonicalJsonError,
    canonical_bytes,
    content_id,
    loads_strict,
)
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_eval import hard_deadline, r_multiple, risk_distance
from trader_domain.manage_review import (
    MAX_REF_CHARS,
    MAX_REVIEW_POSITIONS,
    PackedPosition,
    ReviewPackIndex,
)
from trader_domain.manage_vocab import ExitCategory, ExitProfile, ManageState
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey

SCHEMA: Final = "manage.pack.v1"
"""The ``schema`` value of a MANAGE pack document."""
PACK_REF_PREFIX: Final = "mpk_"
"""The ``content_id`` prefix of a MANAGE pack reference (GLOSSARY 2.13 grammar)."""
UNKNOWN: Final = "UNKNOWN"
"""How a context field the caller does not have is written: explicitly, never filled in."""
R_PLACES: Final = Decimal("0.0001")
"""Engineering bound, no document id: MFE and MAE in R are rounded half-even to this step."""

M23_EXIT_REASONS: Final = (
    "THESIS_INVALIDATED",
    "REGIME_CHANGE",
    "TARGET_REACHED",
    "MOMENTUM_EXHAUSTION",
    "REVERSAL",
    "RISK_INCREASE",
    "LIQUIDITY_CHANGE",
    "BETTER_OPPORTUNITY",
    "PORTFOLIO_RISK",
    "EMERGENCY",
)
"""Master-prompt M§23, verbatim and in its order; must equal ``ExitCategory`` (checked below)."""

if tuple(category.value for category in ExitCategory) != M23_EXIT_REASONS:
    raise RuntimeError("manage_pack's M§23 exit reasons differ from manage_vocab.ExitCategory")

DOCUMENT_KEYS: Final = ("schema", "book", "as_of_ns", "exit_reasons", "positions")
POSITION_KEYS: Final = (
    "trade_ref",
    "instrument",
    "side",
    "thesis_ref",
    "state_ver",
    "entry",
    "r",
    "mfe",
    "mae",
    "exit_profile",
    "context",
)
CONTEXT_KEYS: Final = (
    "structure",
    "momentum",
    "liquidity",
    "volatility",
    "funding",
    "oi",
    "opposing_signals",
    "regime_at_entry",
    "regime_now",
    "btc_state",
)
"""The context records of plan OP17, in its order (the document sorts its keys anyway)."""

_TRADE_REF: Final = re.compile(f"trd_[{CROCKFORD_ALPHABET}]{{{CONTENT_ID_CHARS}}}")
_REF: Final = re.compile(r"[!-~]+")


class PackRefusalCode(StrEnum):
    """Why a MANAGE pack is not built."""

    EMPTY = "EMPTY"
    DUPLICATE_TRADE = "DUPLICATE_TRADE"
    TOO_MANY_POSITIONS = "TOO_MANY_POSITIONS"
    CLOSED_POSITION = "CLOSED_POSITION"
    BOOK_MISMATCH = "BOOK_MISMATCH"
    MALFORMED = "MALFORMED"
    """A value outside the pack's grammar, or a document that does not read back."""


class ManagePackError(ValueError):
    """A MANAGE pack is refused; ``code`` says why."""

    def __init__(self, code: PackRefusalCode, detail: str) -> None:
        super().__init__(f"{code.value}: {detail}")
        self.code = code


def _malformed(detail: str) -> ManagePackError:
    return ManagePackError(PackRefusalCode.MALFORMED, detail)


def _is_ref(value: object) -> bool:
    return type(value) is str and len(value) <= MAX_REF_CHARS and _REF.fullmatch(value) is not None


@dataclass(frozen=True, slots=True, kw_only=True)
class ContextFact:
    """One context record the caller supplies: its reading (a bounded printable token, in the
    caller's own words, for example ``HIGHER_LOWS`` or ``0.00012``) and the data reference it
    came from (a review may cite it in ``data_used``).

    Raises:
        ManagePackError: MALFORMED, a reading or reference outside the printable bound.
    """

    reading: str
    data_ref: str

    def __post_init__(self) -> None:
        if not (_is_ref(self.reading) and _is_ref(self.data_ref)):
            raise _malformed("a context fact is a printable reading and data reference")


class Unknown(StrEnum):
    """The explicit absence of a context fact."""

    UNKNOWN = UNKNOWN


Context = ContextFact | Unknown


@dataclass(frozen=True, slots=True, kw_only=True)
class PositionContext:
    """The caller's context records of one position (plan OP17); each one known or UNKNOWN.

    Raises:
        ManagePackError: MALFORMED, a field that is neither a ``ContextFact`` nor UNKNOWN.
    """

    structure: Context
    momentum: Context
    liquidity: Context
    volatility: Context
    funding: Context
    oi: Context
    opposing_signals: Context
    regime_at_entry: Context
    regime_now: Context
    btc_state: Context

    def __post_init__(self) -> None:
        for field in fields(self):
            value: object = getattr(self, field.name)
            if not (type(value) is ContextFact or value is Unknown.UNKNOWN):
                raise _malformed(f"context {field.name} is a ContextFact or UNKNOWN")


def unknown_context() -> PositionContext:
    """A context in which the caller knows nothing: every record is UNKNOWN."""
    return PositionContext(**dict.fromkeys(CONTEXT_KEYS, Unknown.UNKNOWN))


@dataclass(frozen=True, slots=True, kw_only=True)
class PackPosition:
    """One position offered to the pack: its book, trade, instrument, thesis reference, the
    profile fixed at entry, the current management state, whether it is closed, and its context.

    Raises:
        ManagePackError: MALFORMED, a value of the wrong type or outside its grammar.
    """

    book: RiskBook
    trade_ref: str
    instrument: InstrumentKey
    thesis_ref: str
    profile: ExitProfile
    state: ManageState
    closed: bool
    context: PositionContext

    def __post_init__(self) -> None:
        trade: object = self.trade_ref
        checks = (
            type(self.book) is RiskBook,
            type(trade) is str and _TRADE_REF.fullmatch(self.trade_ref) is not None,
            type(self.instrument) is InstrumentKey,
            _is_ref(self.thesis_ref),
            type(self.profile) is ExitProfile,
            type(self.state) is ManageState,
            type(self.closed) is bool,
            type(self.context) is PositionContext,
        )
        if not all(checks):
            raise _malformed("a pack position is outside the MANAGE pack")


@dataclass(frozen=True, slots=True)
class ManagePack:
    """A built pack: its reference, the SHA-256 of its bytes, the bytes, and the index read back
    from those bytes."""

    pack_ref: str
    pack_sha256: str
    document: bytes
    index: ReviewPackIndex


# ---------------------------------------------------------------------------------------------
# Rows
# ---------------------------------------------------------------------------------------------


def _exact(value: Fraction) -> Decimal:
    """The Decimal of a rational whose denominator divides a power of ten (else MALFORMED)."""
    with localcontext() as context:
        context.prec = 200
        context.traps[Inexact] = True
        try:
            return Decimal(value.numerator) / Decimal(value.denominator)
        except Inexact:
            raise _malformed("a price difference that does not end") from None


def _in_r(value: Fraction) -> Decimal:
    """``value`` (R) rounded half-even to ``R_PLACES``."""
    with localcontext() as context:
        context.prec = 200
        quotient = Decimal(value.numerator) / Decimal(value.denominator)
        return quotient.quantize(R_PLACES, rounding=ROUND_HALF_EVEN)


def _excursion(profile: ExitProfile, mark: Decimal, at_ns: int) -> dict[str, object]:
    return {"r": _in_r(r_multiple(profile, mark)), "mark": mark, "at_ns": at_ns}


def _exit_profile_row(profile: ExitProfile, state: ManageState) -> dict[str, object]:
    spec = profile.time_stop
    soft = Fraction(state.fill_ns) + Fraction(spec.soft_fraction) * spec.hard_hold_ns
    return {
        "entry_stop": profile.stop,
        "stop_in_force": state.stop,
        "take_profits": [
            {
                "kind": target.kind.value,
                "value": target.value,
                "fraction": target.fraction,
                "used": number < state.tp_filled,
            }
            for number, target in enumerate(profile.take_profits)
        ],
        "break_even_r": profile.break_even.trigger_r,
        "trail": {
            "start_r": profile.trail.start_r,
            "atr_multiple": profile.trail.atr_multiple,
            "exchange_trail": profile.trail.exchange_trail,
            "placed": state.exchange_trail_placed,
        },
        "time_stop": {
            "fill_ns": state.fill_ns,
            "hard_at_ns": hard_deadline(profile, state),
            "soft_at_ns": math.ceil(soft),
            "soft_fraction": spec.soft_fraction,
            "soft_mfe_r": spec.soft_mfe_r,
        },
    }


def _context_row(context: PositionContext) -> dict[str, object]:
    row: dict[str, object] = {}
    for key in CONTEXT_KEYS:
        value: Context = getattr(context, key)
        if isinstance(value, ContextFact):
            row[key] = {"reading": value.reading, "data_ref": value.data_ref}
        else:
            row[key] = UNKNOWN
    return row


def _row_of(position: PackPosition) -> dict[str, object]:
    """The document row of one open position (plan OP17, the M§22 list)."""
    profile = position.profile
    state = position.state
    return {
        "trade_ref": position.trade_ref,
        "instrument": position.instrument.text,
        "side": profile.side.value,
        "thesis_ref": position.thesis_ref,
        "state_ver": state.state_ver,
        "entry": profile.entry_price,
        "r": {
            "distance": _exact(risk_distance(profile)),
            "quantity_entry": profile.quantity,
            "quantity_open": state.quantity,
        },
        "mfe": _excursion(profile, state.best_mark, state.best_at_ns),
        "mae": _excursion(profile, state.worst_mark, state.worst_at_ns),
        "exit_profile": _exit_profile_row(profile, state),
        "context": _context_row(position.context),
    }


def _checked(book: RiskBook, positions: Sequence[PackPosition]) -> list[PackPosition]:
    if type(book) is not RiskBook:
        raise _malformed("the pack's book is a RiskBook")
    rows = list(positions)
    if not rows:
        raise ManagePackError(PackRefusalCode.EMPTY, "a pack holds at least one open position")
    if any(type(row) is not PackPosition for row in rows):
        raise _malformed("pack positions are PackPosition values")
    if len(rows) > MAX_REVIEW_POSITIONS:
        raise ManagePackError(
            PackRefusalCode.TOO_MANY_POSITIONS, f"at most {MAX_REVIEW_POSITIONS} positions"
        )
    trades = [row.trade_ref for row in rows]
    if len(set(trades)) != len(trades):
        raise ManagePackError(PackRefusalCode.DUPLICATE_TRADE, "a trade is packed once")
    if any(row.book is not book for row in rows):
        raise ManagePackError(PackRefusalCode.BOOK_MISMATCH, "every position is of the book")
    if any(row.closed for row in rows):
        raise ManagePackError(PackRefusalCode.CLOSED_POSITION, "only open positions are packed")
    return sorted(rows, key=lambda row: row.trade_ref)


def document_of(
    book: RiskBook, positions: Iterable[PackPosition], *, as_of_ns: int
) -> dict[str, object]:
    """The pack document of the open ``positions`` of ``book`` at ``as_of_ns`` (the caller's
    exchange-corrected time), positions sorted by ``trade_ref``.

    Raises:
        ManagePackError: EMPTY, DUPLICATE_TRADE, TOO_MANY_POSITIONS, BOOK_MISMATCH,
            CLOSED_POSITION or MALFORMED.
    """
    if type(as_of_ns) is not int or as_of_ns < 0:
        raise _malformed("as_of_ns is a whole number of nanoseconds")
    rows = _checked(book, tuple(positions))
    return {
        "schema": SCHEMA,
        "book": book.value,
        "as_of_ns": as_of_ns,
        "exit_reasons": list(M23_EXIT_REASONS),
        "positions": [_row_of(row) for row in rows],
    }


# ---------------------------------------------------------------------------------------------
# The index, read back from the bytes
# ---------------------------------------------------------------------------------------------


def _mapping(value: object, keys: Sequence[str], what: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping) or set(value) != set(keys):
        raise _malformed(f"{what} does not hold exactly its fields")
    return value


def _packed_of_row(row: Mapping[str, object]) -> PackedPosition:
    """What the validator needs of one document row: ``state_ver``, side and stop in force."""
    version = row["state_ver"]
    side = row["side"]
    profile = row["exit_profile"]
    if not isinstance(profile, Mapping) or type(version) is not int or type(side) is not str:
        raise _malformed("a row's state_ver, side or exit profile does not read back")
    stop = profile.get("stop_in_force")
    if type(stop) is not str:
        raise _malformed("a row's stop in force does not read back")
    try:
        return PackedPosition(version, PositionDirection(side), Decimal(stop))
    except (ValueError, ArithmeticError):
        raise _malformed("a row's packed position does not read back") from None


def index_of_document(document: bytes, pack_ref: str) -> ReviewPackIndex:
    """The ``ReviewPackIndex`` of the pack ``document`` (its canonical bytes) named ``pack_ref``.

    Raises:
        ManagePackError: MALFORMED, bytes that are not a pack document.
    """
    try:
        record = loads_strict(document)
    except CanonicalJsonError:
        raise _malformed("the pack document is not strict JSON") from None
    body = _mapping(record, DOCUMENT_KEYS, "the pack document")
    rows = body["positions"]
    if body["schema"] != SCHEMA or not isinstance(rows, list):
        raise _malformed("the pack document is not a MANAGE pack")
    packed: dict[str, PackedPosition] = {}
    for item in rows:
        row = _mapping(item, POSITION_KEYS, "a pack row")
        trade = row["trade_ref"]
        if type(trade) is not str or trade in packed:
            raise _malformed("a pack row's trade_ref does not read back")
        packed[trade] = _packed_of_row(row)
    try:
        return ReviewPackIndex(pack_ref, MappingProxyType(packed))
    except ValueError:
        raise _malformed("the pack index is outside the MANAGE pack") from None


def manage_pack_of(
    book: RiskBook, positions: Iterable[PackPosition], *, as_of_ns: int
) -> ManagePack:
    """The MANAGE pack of the open ``positions`` of ``book``: its canonical bytes, their SHA-256,
    its ``pack_ref`` and the ``ReviewPackIndex`` read back from the same bytes.

    Raises:
        ManagePackError: EMPTY, DUPLICATE_TRADE, TOO_MANY_POSITIONS, BOOK_MISMATCH,
            CLOSED_POSITION or MALFORMED.
    """
    document = document_of(book, positions, as_of_ns=as_of_ns)
    try:
        data = canonical_bytes(document)
        pack_ref = content_id(PACK_REF_PREFIX, document)
    except CanonicalJsonError:
        raise _malformed("the pack document has no canonical form") from None
    return ManagePack(
        pack_ref=pack_ref,
        pack_sha256=hashlib.sha256(data).hexdigest(),
        document=data,
        index=index_of_document(data, pack_ref),
    )
