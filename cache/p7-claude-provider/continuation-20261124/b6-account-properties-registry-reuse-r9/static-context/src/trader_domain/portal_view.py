"""Pure display arithmetic and freshness contracts for the Phase 17 portal (FN0).

Owner document: .cache/p17-design/PLAN.md FN0, with P17 AMENDMENT 2 and AMENDMENT FV
(the portal is multi-venue). Signed quantities and contracts are positive for LONG and
negative for SHORT. Linear PnL is in the quote asset; inverse PnL is in coin and
``coin_value_usd`` converts it at an explicitly supplied index.

A venue-native position quantity is not always a base-coin amount
(``trader_domain.contract_family.QuantityUnit``): BASE on Binance USD-M, Bybit linear and
Kraken PF; CONTRACT_LINEAR on OKX swaps (contracts of ``contract_value`` coin, ``ctVal x
ctMult``); CONTRACT_INVERSE on Binance COIN-M (contracts of ``contract_size`` USD). ``upnl``
takes the unit and returns the amount together with its denomination, and refuses a missing,
stray or unknown size; ``upnl_linear`` and ``upnl_inverse`` are its kernels and take a
base-coin quantity and a contract count respectively.

Money enters and leaves as finite ``Decimal`` values. Calculations use exact rational
intermediates, never binary floats or the ambient Decimal context. Terminating results
are exact. A non-terminating result is converted once with ROUND_HALF_EVEN to at least
``CALCULATION_PRECISION`` significant digits; this is display arithmetic, not a risk or
execution rounding rule.

This bounded preparation slice has no I/O, host-clock read, configuration, network,
database, exchange adapter, or execution authority. UTC timestamps are inputs, not reads.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Final, Literal, Self, assert_never

from trader_domain.contract_family import QuantityUnit

CALCULATION_PRECISION: Final = 80
"""Engineering display bound, not a financial rounding or exchange-precision rule."""

DAY_MS: Final = 86_400_000


def _finite(value: object, what: str) -> Decimal:
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError(f"{what} must be a native finite Decimal")
    return value


def _positive(value: object, what: str) -> Fraction:
    number = _finite(value, what)
    if number <= 0:
        raise ValueError(f"{what} must be above zero")
    return Fraction(number)


def _not_negative(value: object, what: str) -> Fraction:
    number = _finite(value, what)
    if number < 0:
        raise ValueError(f"{what} must not be negative")
    return Fraction(number)


def _integer(value: object, what: str, *, minimum: int | None = 0) -> int:
    if type(value) is not int or (minimum is not None and value < minimum):
        bound = "unbounded" if minimum is None else f"at least {minimum}"
        raise ValueError(f"{what} must be a native integer, {bound}")
    return value


def _decimal(value: Fraction) -> Decimal:
    precision = max(
        CALCULATION_PRECISION,
        len(str(abs(value.numerator))),
        len(str(value.denominator)),
    )
    context = Context(prec=precision, rounding=ROUND_HALF_EVEN)
    return context.divide(Decimal(value.numerator), Decimal(value.denominator))


def _linear(quantity: Fraction, entry: Decimal, mark: Decimal) -> Decimal:
    entry_price = _positive(entry, "entry")
    mark_price = _positive(mark, "mark")
    return _decimal(quantity * (mark_price - entry_price))


def upnl_linear(qty: Decimal, entry: Decimal, mark: Decimal) -> Decimal:
    """Signed ``qty * (mark - entry)`` in the quote asset, exactly when representable.

    ``qty`` is in the BASE coin. A venue-native contract count (an OKX swap position) goes
    through ``upnl`` with its ``QuantityUnit`` and ``contract_value`` instead.
    """
    return _linear(Fraction(_finite(qty, "qty")), entry, mark)


def upnl_inverse(
    contracts: Decimal, contract_size: Decimal, entry: Decimal, mark: Decimal
) -> Decimal:
    """Signed inverse PnL in coin: ``N * CS * (1 / entry - 1 / mark)``."""
    count = Fraction(_finite(contracts, "contracts"))
    size = _positive(contract_size, "contract_size")
    entry_price = _positive(entry, "entry")
    mark_price = _positive(mark, "mark")
    return _decimal(count * size * (1 / entry_price - 1 / mark_price))


class PnlDenomination(StrEnum):
    """The asset an unrealized PnL amount is counted in.

    QUOTE: the quote and settlement asset of a linear contract (USDT, USDC or USD).
    COIN: the margin coin of an inverse contract; ``coin_value_usd`` converts it.
    """

    QUOTE = "QUOTE"
    COIN = "COIN"


@dataclass(frozen=True, slots=True)
class UnrealizedPnl:
    """A signed unrealized PnL amount with the asset it is counted in."""

    amount: Decimal
    denomination: PnlDenomination

    def __post_init__(self) -> None:
        _finite(self.amount, "amount")
        if type(self.denomination) is not PnlDenomination:
            raise TypeError("a native PnlDenomination is required")


def _no_size(value: object, what: str, unit: QuantityUnit) -> None:
    if value is not None:
        raise ValueError(f"a {unit.value} quantity takes no {what}")


def upnl(
    unit: QuantityUnit,
    qty: Decimal,
    entry: Decimal,
    mark: Decimal,
    *,
    contract_size: Decimal | None = None,
    contract_value: Decimal | None = None,
) -> UnrealizedPnl:
    """Signed unrealized PnL of a venue-native quantity ``qty`` in ``unit``.

    BASE: ``qty`` base coin, linear, in QUOTE; no size argument.
    CONTRACT_LINEAR: ``qty`` contracts of ``contract_value`` coin each (OKX swap), linear on
        ``qty * contract_value``, in QUOTE; ``contract_value`` is required.
    CONTRACT_INVERSE: ``qty`` contracts of ``contract_size`` USD each (COIN-M), inverse, in
        COIN; ``contract_size`` is required.

    Raises:
        TypeError: ``unit`` is not a native ``QuantityUnit``.
        ValueError: the size the unit needs is missing or invalid, a size the unit does not
            take is supplied, or a money value is outside its domain.
    """
    value: object = unit
    if type(value) is not QuantityUnit:
        raise TypeError("a native QuantityUnit is required")
    match unit:
        case QuantityUnit.BASE:
            _no_size(contract_size, "contract_size", unit)
            _no_size(contract_value, "contract_value", unit)
            return UnrealizedPnl(upnl_linear(qty, entry, mark), PnlDenomination.QUOTE)
        case QuantityUnit.CONTRACT_LINEAR:
            _no_size(contract_size, "contract_size", unit)
            if contract_value is None:
                raise ValueError("a CONTRACT_LINEAR quantity requires contract_value")
            coins = Fraction(_finite(qty, "qty")) * _positive(contract_value, "contract_value")
            return UnrealizedPnl(_linear(coins, entry, mark), PnlDenomination.QUOTE)
        case QuantityUnit.CONTRACT_INVERSE:
            _no_size(contract_value, "contract_value", unit)
            if contract_size is None:
                raise ValueError("a CONTRACT_INVERSE quantity requires contract_size")
            amount = upnl_inverse(qty, contract_size, entry, mark)
            return UnrealizedPnl(amount, PnlDenomination.COIN)
        case _:
            assert_never(unit)


def coin_value_usd(coin_amount: Decimal, index_price: Decimal) -> Decimal:
    """USD value of a signed coin amount at the explicit positive index price."""
    amount = Fraction(_finite(coin_amount, "coin_amount"))
    return _decimal(amount * _positive(index_price, "index_price"))


def roe(upnl: Decimal, initial_margin: Decimal) -> Decimal:
    """Return on initial margin as a ratio; multiply by 100 only when displaying percent."""
    pnl = Fraction(_finite(upnl, "upnl"))
    return _decimal(pnl / _positive(initial_margin, "initial_margin"))


def margin_ratio(maint_margin: Decimal, margin_balance: Decimal) -> Decimal:
    """Maintenance margin divided by positive margin balance, as a ratio."""
    maintenance = _not_negative(maint_margin, "maint_margin")
    return _decimal(maintenance / _positive(margin_balance, "margin_balance"))


def r_multiple(pnl: Decimal, risk_at_entry: Decimal) -> Decimal:
    """Signed PnL in units of the strictly positive risk accepted at entry."""
    result = Fraction(_finite(pnl, "pnl"))
    return _decimal(result / _positive(risk_at_entry, "risk_at_entry"))


@dataclass(frozen=True, slots=True)
class NetPnl:
    """Net PnL split: costs are non-negative; funding is a signed cash flow.

    Positive funding is received and negative funding is paid. Therefore net is
    ``gross - commission + funding - slippage`` in the same asset as every input.
    """

    gross: Decimal
    commission: Decimal
    funding: Decimal
    slippage: Decimal

    def __post_init__(self) -> None:
        _finite(self.gross, "gross")
        _not_negative(self.commission, "commission")
        _finite(self.funding, "funding")
        _not_negative(self.slippage, "slippage")

    @property
    def net(self) -> Decimal:
        """Gross result after commission and slippage, including signed funding."""
        value = (
            Fraction(self.gross)
            - Fraction(self.commission)
            + Fraction(self.funding)
            - Fraction(self.slippage)
        )
        return _decimal(value)


def trading_day_bounds(exchange_ms: int) -> tuple[int, int]:
    """Half-open UTC day ``[start_ms, end_ms)`` containing the supplied exchange time."""
    moment = _integer(exchange_ms, "exchange_ms")
    start = (moment // DAY_MS) * DAY_MS
    return start, start + DAY_MS


class AgeStatus(StrEnum):
    """Freshness of a displayed fact; FUTURE is a clock/data problem, never current."""

    FRESH = "FRESH"
    STALE = "STALE"
    FUTURE = "FUTURE"


@dataclass(frozen=True, slots=True)
class AgeState:
    """Age and freshness at one supplied instant; ``age_ms`` may be negative."""

    as_of_ms: int
    age_ms: int
    stale_ms: int
    status: AgeStatus

    def __post_init__(self) -> None:
        _integer(self.as_of_ms, "as_of_ms")
        _integer(self.age_ms, "age_ms", minimum=None)
        _integer(self.stale_ms, "stale_ms", minimum=1)
        if self.status is not _status_of(self.age_ms, self.stale_ms):
            raise ValueError("status does not follow from age and stale_ms")

    @classmethod
    def of(cls, as_of_ms: int, now_ms: int, stale_ms: int) -> Self:
        """Classify at ``now_ms``; staleness begins exactly at ``stale_ms``."""
        source = _integer(as_of_ms, "as_of_ms")
        now = _integer(now_ms, "now_ms")
        threshold = _integer(stale_ms, "stale_ms", minimum=1)
        age = now - source
        return cls(
            as_of_ms=source, age_ms=age, stale_ms=threshold, status=_status_of(age, threshold)
        )

    @property
    def is_current(self) -> bool:
        """Only FRESH data may be rendered as current; STALE and FUTURE are greyed."""
        return self.status is AgeStatus.FRESH


def _status_of(age_ms: int, stale_ms: int) -> AgeStatus:
    if age_ms < 0:
        return AgeStatus.FUTURE
    if age_ms >= stale_ms:
        return AgeStatus.STALE
    return AgeStatus.FRESH


@dataclass(frozen=True, slots=True)
class FormattedNumber:
    """Printable ASCII number and the required bidi-isolation boundary marker."""

    text: str
    isolate: Literal[True] = True

    def __post_init__(self) -> None:
        if (
            type(self.text) is not str
            or not self.text
            or not self.text.isascii()
            or not self.text.isprintable()
        ):
            raise ValueError("text must be non-empty printable ASCII")
        if self.isolate is not True:
            raise ValueError("isolate must remain True")


def fmt_signed(value: Decimal, places: int) -> FormattedNumber:
    """Fixed-point signed display text; zero and negative zero have no sign.

    Positive values carry ``+`` and negative values ``-``. No grouping or locale
    conversion is done here. Rounding is ROUND_HALF_EVEN to ``places`` decimal places.
    """
    number = _finite(value, "value")
    decimals = _integer(places, "places")
    quantum = Decimal((0, (1,), -decimals))
    digits = number.as_tuple()
    exponent = digits.exponent
    if type(exponent) is not int:
        raise ValueError("value exponent must be a native integer")
    precision = max(CALCULATION_PRECISION, len(digits.digits) + decimals + abs(exponent))
    rounded = Context(prec=precision, rounding=ROUND_HALF_EVEN).quantize(number, quantum)
    if rounded.is_zero():
        text = format(abs(rounded), f".{decimals}f")
    else:
        text = format(rounded, f"+.{decimals}f")
    return FormattedNumber(text=text, isolate=True)
