"""The guard's own native crypto-perpetual and quantity-unit metadata.

This reads public instrument rows only. Wrapper validation, pagination and the
configured-symbol match belong to the caller. It imports no Core classifier.
Classification follows the existing native rules in coin_map and the approved
Kraken KR0/KC4 category decision; names alone never establish crypto eligibility.
"""

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import Final

from trader_safebox.guard.closed_results import AllocationHoldError, Instrument
from trader_safebox.wire import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT, Family, Venue

_STABLE: Final = frozenset({"USDT", "USDC"})
_CRYPTO_BYBIT: Final = frozenset({"", "innovation"})
_GOLD_RWA: Final = frozenset({"XAUT", "PAXG"})
_MULTIPLIERS: Final = ("1000000", "100000", "10000", "1000", "100", "10")
_CRYPTO_KRAKEN: Final = frozenset(
    {
        "DeFi",
        "Layer 1",
        "Layer 2",
        "Meme",
        "Community",
        "Gaming",
        "AI",
        "Web3",
        "Privacy",
        "Utility",
        "DePIN",
        "DEX",
        "Infrastructure",
    }
)


def _text(row: Mapping[str, object], key: str, *, empty: bool = False) -> str:
    value = row.get(key)
    if type(value) is not str or "\x00" in value or (not value and not empty):
        raise AllocationHoldError(f"NATIVE_INSTRUMENT_FIELD_REQUIRED:{key}")
    return value


def _positive(row: Mapping[str, object], key: str) -> Fraction:
    value = row.get(key)
    if not isinstance(value, (str, int, Decimal)) or isinstance(value, bool):
        raise AllocationHoldError(f"NATIVE_INSTRUMENT_NUMBER_REQUIRED:{key}")
    try:
        number = Decimal(value)
    except (ValueError, InvalidOperation) as error:
        raise AllocationHoldError(f"NATIVE_INSTRUMENT_NUMBER_REQUIRED:{key}") from error
    if (
        not number.is_finite()
        or number <= 0
        or len(number.as_tuple().digits) > DECIMAL_MAX_DIGITS
        or abs(number.adjusted()) > DECIMAL_MAX_EXPONENT
    ):
        raise AllocationHoldError(f"NATIVE_INSTRUMENT_NUMBER_BOUND_CHANGED:{key}")
    return Fraction(number)


def _rwa(base: str) -> bool:
    # The canonical coin-map's pinned gold/RWA rows, including its exact multiplier grammar.
    return (
        base in _GOLD_RWA
        or any(
            base == multiplier + coin or base == coin + multiplier
            for coin in _GOLD_RWA
            for multiplier in _MULTIPLIERS
        )
        or any(base == "1M" + coin for coin in _GOLD_RWA)
    )


def _binance(row: Mapping[str, object]) -> tuple[str, str, Fraction]:
    symbol = _text(row, "symbol")
    _text(row, "baseAsset")
    quote, margin = _text(row, "quoteAsset"), _text(row, "marginAsset")
    if (
        row.get("contractType") != "PERPETUAL"
        or _text(row, "underlyingType") not in {"COIN", "INDEX"}
        or quote not in _STABLE
        or margin != quote
        or ("pair" in row and row["pair"] != symbol)
    ):
        raise AllocationHoldError("BINANCE_CRYPTO_LINEAR_PERPETUAL_REQUIRED")
    # USD-M orders use the native base quantity, including a native 1000SHIB base unit.
    return symbol, margin, Fraction(1)


def _bybit(row: Mapping[str, object]) -> tuple[str, str, Fraction]:
    symbol, base = _text(row, "symbol"), _text(row, "baseCoin")
    quote, settle = _text(row, "quoteCoin"), _text(row, "settleCoin")
    symbol_type = _text(row, "symbolType", empty=True)
    if (
        row.get("contractType") != "LinearPerpetual"
        or symbol_type not in _CRYPTO_BYBIT
        or _rwa(base)
        or settle not in _STABLE
        or quote != settle
    ):
        raise AllocationHoldError("BYBIT_CRYPTO_LINEAR_PERPETUAL_REQUIRED")
    # category is a response-wrapper field. LinearPerpetual proves the row's linear kind.
    return symbol, settle, Fraction(1)


def _okx(row: Mapping[str, object]) -> tuple[str, str, Fraction]:
    symbol, base = _text(row, "instId"), _text(row, "ctValCcy")
    settle, family = _text(row, "settleCcy"), _text(row, "instFamily")
    if (
        row.get("instType") != "SWAP"
        or row.get("ctType") != "linear"
        or row.get("instCategory") != "1"
        or _rwa(base)
        or settle not in _STABLE
        or family != base + "-" + settle
        or _text(row, "uly") != family
        or symbol != family + "-SWAP"
    ):
        raise AllocationHoldError("OKX_CRYPTO_BASE_DENOMINATED_SWAP_REQUIRED")
    # baseCcy/quoteCcy are empty for actual SWAP rows; ctValCcy is the contract's native unit.
    for name, expected in (("baseCcy", base), ("quoteCcy", settle)):
        if name in row and _text(row, name, empty=True) not in {"", expected}:
            raise AllocationHoldError("OKX_CONTRACT_VALUE_UNIT_MISMATCH")
    return symbol, settle, _positive(row, "ctVal") * _positive(row, "ctMult")


def _kraken(row: Mapping[str, object]) -> tuple[str, str, Fraction]:
    """PF plus native category/type facts, not the misleading tradfi flag alone.

    https://docs.kraken.com/api-reference/instrument-details/get-instruments
    https://support.mtf.kraken.com/hc/en-us/articles/25499987607837-Linear-Contract-Specifications
    PF denotes perpetuals; their size is in base currency with no contract multiplier.
    """
    symbol, base = _text(row, "symbol"), _text(row, "base")
    quote = _text(row, "quote")
    pair = _text(row, "pair").split(":")
    aliases = {base, "XBT"} if base == "BTC" else {base, "BTC"} if base == "XBT" else {base}
    if (
        row.get("type") != "flexible_futures"
        or row.get("tradfi") is not False
        or row.get("isExpired") is not False
        or _text(row, "category") not in _CRYPTO_KRAKEN
        or quote != "USD"
        or not symbol.startswith("PF_")
        or row.get("lastTradingTime") not in (None, "")
        or pair not in [[name, quote] for name in aliases]
        or symbol not in {"PF_" + name + quote for name in aliases}
    ):
        raise AllocationHoldError("KRAKEN_CRYPTO_LINEAR_PERPETUAL_REQUIRED")
    # The native contractSize is observed, not defaulted. A different unit needs actual proof.
    size = _positive(row, "contractSize")
    if size != 1:
        raise AllocationHoldError("KRAKEN_BASE_QUANTITY_UNIT_UNPROVEN")
    return symbol, "USD", size


_SEGMENTS: Final = {
    Venue.BINANCE: "USD_M",
    Venue.BYBIT: "BYBIT_LINEAR",
    Venue.OKX: "OKX_SWAP",
    Venue.KRAKEN: "KRAKEN_PF",
}
_PARSERS: Final = {
    Venue.BINANCE: _binance,
    Venue.BYBIT: _bybit,
    Venue.OKX: _okx,
    Venue.KRAKEN: _kraken,
}


def normalize_instrument(venue: Venue, row: Mapping[str, object]) -> Instrument:
    """Require served positive product/unit facts; unknown native metadata stays HOLD."""
    if type(venue) is not Venue or not isinstance(row, Mapping):
        raise AllocationHoldError("NATIVE_INSTRUMENT_SCOPE_REQUIRED")
    symbol, settle, multiplier = _PARSERS[venue](row)
    return Instrument(
        venue=venue,
        segment=_SEGMENTS[venue],
        symbol=symbol,
        settle_asset=settle,
        quantity_multiplier=multiplier,
        family=Family.CRYPTO_PERPETUAL,
    )
