"""OKX swap admission, contract records and risk filters (MV8, amended FV law5).

Only USDT linear SWAP/live/normal is admitted; FV appends new rules rather than
widening this one. Category1 uses the MV2 coin classifier; other families remain
UNKNOWN. Sizes remain CONTRACT_LINEAR; ctVal*ctMult is coin per contract, not size.
Pending upcChg values and numeric instIdCode are retained for later consumers.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal, localcontext
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from pydantic import ValidationError

from trader.adapters.okx.parsing import (
    ParseFailure,
    Rejections,
    as_array,
    as_object,
    decimal_value,
    envelope,
    integer_value,
    optional_decimal,
    required,
    text_value,
    unique_symbol,
)
from trader_domain.coin_map import CoinListing, okx_underlying
from trader_domain.contract_family import ContractRecord, ContractVenue, quantity_unit_of
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, ContractType, SymbolStatus
from trader_domain.market_models import Listing
from trader_domain.risk_inputs import InstrumentRiskListing, InstrumentRiskSpec
from trader_domain.venues import InstrumentKey

SYMBOL_PATTERN: Final = re.compile(r"[A-Z0-9][A-Z0-9_-]{1,62}")
_ARITHMETIC_PRECISION: Final = 2 * DECIMAL_MAX_DIGITS + 20


def check_symbol(value: object) -> str:
    """Require a printable ASCII venue id; nonASCII is explicitly refused."""
    if not isinstance(value, str) or not SYMBOL_PATTERN.fullmatch(value):
        raise ValueError("invalid OKX instrument id (nonASCII is refused)")
    return value


class ExclusionReason(StrEnum):
    """Named, observable admission refusals, including the nonASCII addendum."""

    NOT_SWAP = "NOT_SWAP"
    NOT_USDT = "NOT_USDT"
    NOT_LINEAR = "NOT_LINEAR"
    NOT_LIVE = "NOT_LIVE"
    NOT_NORMAL = "NOT_NORMAL"
    NON_ASCII_SYMBOL = "NON_ASCII_SYMBOL"


def admission(row: Mapping[str, object]) -> ExclusionReason | None:
    """The one fixed MV8 parse rule, usable on the saved rules-only projection."""
    for field, word, refusal in (
        ("instType", "SWAP", ExclusionReason.NOT_SWAP),
        ("settleCcy", "USDT", ExclusionReason.NOT_USDT),
        ("ctType", "linear", ExclusionReason.NOT_LINEAR),
        ("state", "live", ExclusionReason.NOT_LIVE),
        ("ruleType", "normal", ExclusionReason.NOT_NORMAL),
    ):
        if row.get(field, "SWAP" if field == "instType" else None) != word:
            return refusal
    symbol = row.get("instId")
    return (
        ExclusionReason.NON_ASCII_SYMBOL
        if isinstance(symbol, str) and not symbol.isascii()
        else None
    )


def validated[T](where: str, build: Callable[[], T]) -> T:
    """Convert model/value failures into sanitized parse refusals."""
    try:
        return build()
    except (ValidationError, ValueError):
        raise ParseFailure(where, "invalid") from None


@dataclass(frozen=True, slots=True)
class PendingChange:
    """A declared future instrument change, preserved without applying it early."""

    effective_ms: int
    values: Mapping[str, str]

    def __post_init__(self) -> None:
        """Prevent callers from mutating the future change after parsing."""
        object.__setattr__(self, "values", MappingProxyType(dict(self.values)))


@dataclass(frozen=True, slots=True)
class OkxInstrument:
    """The native record/risk spec plus OKX facts that L0 cannot express."""

    record: ContractRecord
    risk: InstrumentRiskSpec
    inst_family: str
    inst_id_code: int
    category: str
    max_limit_amount: Decimal | None
    max_market_amount: Decimal | None
    leverage: Decimal
    pending_changes: tuple[PendingChange, ...]

    @property
    def symbol(self) -> str:
        """The venue's id, never the brain's reference symbol."""
        return self.record.symbol

    @property
    def key(self) -> InstrumentKey:
        """Segment-qualified identity."""
        return InstrumentKey(self.record.venue, self.symbol)

    def coin_listing(self) -> CoinListing:
        """MV2 takes the underlying from ctValCcy, retained as base_asset."""
        return CoinListing.of_record(self.record, special_treatment=False)


def _pending(row: Mapping[str, object]) -> tuple[PendingChange, ...]:
    changes: list[PendingChange] = []
    for raw in as_array(required(row, "upcChg"), "upcChg"):
        change = as_object(raw, "upcChg")
        effective = integer_value(required(change, "effTime"), "upcChg.effTime")
        values = {
            key: text_value(value, "upcChg.value", allow_empty=True)
            for key, value in change.items()
            if key != "effTime"
        }
        changes.append(PendingChange(effective, values))
    return tuple(changes)


def parse_instrument(row: Mapping[str, object], *, as_of_utc_ns: int) -> OkxInstrument:
    """Read a fully admitted instrument; never guess a missing contract value/filter."""
    if admission(row) is not None:
        raise ParseFailure("instrument", "not_admitted")
    if row.get("instType") != "SWAP":
        raise ParseFailure("instType", "not_swap")
    symbol = validated("instId", lambda: check_symbol(required(row, "instId")))
    base = text_value(required(row, "ctValCcy"), "ctValCcy")
    category = text_value(required(row, "instCategory"), "instCategory", allow_empty=True)
    underlying = okx_underlying(category, base)
    with localcontext() as context:
        context.prec = _ARITHMETIC_PRECISION
        value = decimal_value(required(row, "ctVal"), "ctVal") * decimal_value(
            required(row, "ctMult"), "ctMult"
        )
    tick = decimal_value(required(row, "tickSz"), "tickSz")
    step = decimal_value(required(row, "lotSz"), "lotSz")
    minimum = decimal_value(required(row, "minSz"), "minSz")
    maximum = decimal_value(required(row, "maxLmtSz"), "maxLmtSz")
    market_max = decimal_value(required(row, "maxMktSz"), "maxMktSz")
    onboard = integer_value(required(row, "listTime"), "listTime")
    record = validated(
        "record",
        lambda: ContractRecord(
            symbol=symbol,
            pair=symbol,
            venue=ContractVenue.OKX_SWAP,
            contract_type_raw=ContractType.PERPETUAL.value,
            status_raw=SymbolStatus.TRADING.value,
            underlying_raw=underlying.value,
            base_asset=base,
            quote_asset="USDT",
            margin_asset="USDT",
            tick_size=tick,
            step_size=step,
            min_price=Decimal(0),
            max_price=Decimal(0),
            contract_value=value,
            onboard_ms=onboard,
        ),
    )
    risk = validated(
        "risk",
        lambda: InstrumentRiskSpec(
            symbol=symbol,
            venue=ContractVenue.OKX_SWAP,
            quantity_unit=quantity_unit_of(ContractVenue.OKX_SWAP),
            family=record.family,
            base_asset=base,
            quote_asset="USDT",
            margin_asset="USDT",
            contract_size=None,
            contract_value=value,
            tick=tick,
            step=step,
            min_qty=minimum,
            max_qty=maximum,
            market_step=step,
            market_min_qty=minimum,
            market_max_qty=market_max,
            min_notional=None,
            percent_price_up=None,
            percent_price_down=None,
            market_take_bound=None,
            trigger_protect=None,
            liquidation_fee=None,
            underlying_type=underlying,
            underlying_sub_types=None,
            delivery_ms=None,
            onboard_ms=onboard,
            position_control_side=None,
            status_raw=SymbolStatus.TRADING.value,
            as_of_utc_ns=as_of_utc_ns,
        ),
    )
    return OkxInstrument(
        record,
        risk,
        text_value(required(row, "instFamily"), "instFamily"),
        integer_value(required(row, "instIdCode"), "instIdCode"),
        category,
        optional_decimal(row, "maxLmtAmt"),
        optional_decimal(row, "maxMktAmt"),
        decimal_value(required(row, "lever"), "lever"),
        _pending(row),
    )


@dataclass(frozen=True, slots=True)
class ExcludedRow:
    """An instrument named by the venue but outside this parser's fixed segment."""

    symbol: str
    reason: ExclusionReason


@dataclass(frozen=True, slots=True)
class OkxListing:
    """A single unpaginated instruments answer and every exclusion/refusal."""

    instruments: tuple[OkxInstrument, ...]
    excluded: tuple[ExcludedRow, ...]
    skipped_symbols: tuple[str, ...]
    rejected: int
    samples: tuple[str, ...]
    as_of_utc_ns: int

    @property
    def listing(self) -> Listing:
        """The shared Phase3 contract listing projection."""
        return Listing(
            venue=ContractVenue.OKX_SWAP,
            records=tuple(item.record for item in self.instruments),
            skipped_symbols=self.skipped_symbols,
            fetched_utc_ns=self.as_of_utc_ns,
        )

    @property
    def risk_listing(self) -> InstrumentRiskListing:
        """The native risk filters retain contract units and source read time."""
        return InstrumentRiskListing(
            venue=ContractVenue.OKX_SWAP,
            specs=tuple(item.risk for item in self.instruments),
            skipped_symbols=self.skipped_symbols,
            as_of_utc_ns=self.as_of_utc_ns,
        )


def parse_instruments(payload: object, *, as_of_utc_ns: int) -> OkxListing:
    """Read the complete public list; duplicate ids invalidate the whole snapshot."""
    instruments: list[OkxInstrument] = []
    excluded: list[ExcludedRow] = []
    skipped: list[str] = []
    seen: set[str] = set()
    rejected = Rejections()
    for index, raw in enumerate(envelope(payload)):
        symbol = f"row[{index}]"
        try:
            row = as_object(raw, symbol)
            symbol = text_value(required(row, "instId"), "instId")
            unique_symbol(seen, symbol)
            reason = admission(row)
            if reason is not None:
                excluded.append(ExcludedRow(symbol, reason))
            else:
                instruments.append(parse_instrument(row, as_of_utc_ns=as_of_utc_ns))
        except ParseFailure as failure:
            if failure.reason == "duplicate_symbol":
                raise
            rejected.note(symbol, failure)
            if symbol in seen:
                skipped.append(symbol)
    return OkxListing(
        tuple(instruments),
        tuple(excluded),
        tuple(skipped),
        rejected.count,
        rejected.samples,
        as_of_utc_ns,
    )
