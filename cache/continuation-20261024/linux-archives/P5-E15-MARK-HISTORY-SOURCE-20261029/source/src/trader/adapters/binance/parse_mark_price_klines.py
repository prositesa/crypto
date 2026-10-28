"""P5 E15 unsigned mark-price history; only documented price/time slots are facts.

Binance markPriceKlines on fapi/dapi (official docs, checked 2026-10-29)
returns twelve slots. Slots5/7/8/9/10/11 are IGNORE; never create volume,
trade-count, contract-price or executable-liquidity evidence from them.
"""

import re
from decimal import Decimal
from typing import Final

from trader.adapters.binance.parsing import ParseFailure, as_array
from trader_domain.candles import parse_timeframe
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT
from trader_domain.mark_price_klines import MarkPriceBar
from trader_domain.market_models import MAX_INT64

# 0. + at most29 leading fractional zeros +40 coefficient digits (GL 0.5).
_PRICE_TEXT_MAX_CHARS: Final = 2 + DECIMAL_MAX_EXPONENT + DECIMAL_MAX_DIGITS - 1
_SLOTS: Final = 12
_NUMBER: Final = re.compile(r"[0-9]+(?:\.[0-9]+)?", re.ASCII)


def _price(value: object, where: str) -> Decimal:
    if (
        type(value) is not str
        or len(value) > _PRICE_TEXT_MAX_CHARS
        or _NUMBER.fullmatch(value) is None
    ):
        raise ParseFailure(where, "not_plain_price_text")
    return Decimal(value)


def _time(value: object, where: str) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ParseFailure(where, "not_int64_time")
    return value


def parse_mark_price_klines(body: object, *, interval: str) -> tuple[MarkPriceBar, ...]:
    """Fail the whole page on malformed prices/time/order; never silently fill a gap."""
    frame = parse_timeframe(interval)
    if frame is None:
        raise ParseFailure("markPriceKlines", "unsupported_interval")
    bars: list[MarkPriceBar] = []
    for index, raw in enumerate(as_array(body, "markPriceKlines")):
        where = f"markPriceKlines[{index}]"
        row = as_array(raw, where)
        if len(row) != _SLOTS:
            raise ParseFailure(where, "not_12_slots")
        try:
            bar = MarkPriceBar(
                open_time_ms=_time(row[0], where + ".openTime"),
                open=_price(row[1], where + ".open"),
                high=_price(row[2], where + ".high"),
                low=_price(row[3], where + ".low"),
                close=_price(row[4], where + ".close"),
                close_time_ms=_time(row[6], where + ".closeTime"),
            )
        except ValueError:
            raise ParseFailure(where, "inconsistent_mark_bar") from None
        if bar.open_time_ms % frame.milliseconds or (
            bar.close_time_ms != bar.open_time_ms + frame.milliseconds - 1
        ):
            raise ParseFailure(where, "inconsistent_mark_bar")
        if bars and bar.open_time_ms <= bars[-1].open_time_ms:
            raise ParseFailure(where, "open_times_not_ascending")
        bars.append(bar)
    return tuple(bars)
