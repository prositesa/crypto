"""Shared helpers of the candle tests (Phase 3, task T6): captured klines and small builders.

The captured pages are public ``klines`` bodies of both Binance Futures hosts, taken on Saturday
2026-10-10 between 08:00 and 08:15 UTC (tests/unit/domain/data, described in its README). This
module turns a captured row into the domain objects and does nothing else. It repeats, in a few
lines, what the REST parser of task T8 does for a kline row; the tests do not depend on that parser.
"""

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.market_models import KlineBar

DATA_DIR: Final = Path(__file__).resolve().parent / "data"
TEST_SYMBOL: Final = "BTCUSDT"
BASE_OPEN_MS: Final = 1_791_619_680_000
"""2026-10-10 08:08:00 UTC: a minute boundary near the captured klines."""
FETCH_MS: Final = 1_791_619_231_865
"""08:00:31.865 UTC: when the captured BTCUSDT 1m page (limit 499) was fetched; its last row,
which opens at 08:00:00, is the forming bar."""
MINUTE_MS: Final = 60_000
HOUR_MS: Final = 3_600_000
DAY_MS: Final = 86_400_000
TICK: Final = Decimal("0.1")
TOLERANCE: Final = Decimal("0.001")


def utc_ms(year: int, month: int, day: int, hour: int = 0, minute: int = 0, second: int = 0) -> int:
    """Milliseconds since the epoch of a UTC wall-clock time (an oracle independent of the code)."""
    return int(datetime(year, month, day, hour, minute, second, tzinfo=UTC).timestamp()) * 1000


def load_klines(name: str) -> dict[str, Any]:
    """The captured file ``klines_<name>.json``: the case description and its ``rows``."""
    loaded: dict[str, Any] = json.loads(
        (DATA_DIR / f"klines_{name}.json").read_text(encoding="utf-8")
    )
    return loaded


def bar_of_row(row: list[Any]) -> KlineBar:
    """The ``KlineBar`` of one 12-slot REST row (slot 11 is ignored by the exchange)."""
    return KlineBar(
        open_time_ms=row[0],
        close_time_ms=row[6],
        open=Decimal(row[1]),
        high=Decimal(row[2]),
        low=Decimal(row[3]),
        close=Decimal(row[4]),
        volume=Decimal(row[5]),
        quote_volume=Decimal(row[7]),
        trades=row[8],
        taker_buy_volume=Decimal(row[9]),
        taker_buy_quote_volume=Decimal(row[10]),
    )


def bars_of(name: str) -> tuple[KlineBar, ...]:
    """Every row of a captured page as a ``KlineBar`` (the forming row included)."""
    return tuple(bar_of_row(row) for row in load_klines(name)["rows"])


def candles_of(
    name: str,
    *,
    source: CandleSource = CandleSource.REST,
    closed_before_ms: int | None = None,
) -> list[Candle]:
    """The captured page as candles; ``closed_before_ms`` marks later-closing rows as forming.

    A row is closed when its close time is below ``closed_before_ms`` (None: all rows are closed).
    """
    case = load_klines(name)
    timeframe = Timeframe(case["interval"])
    kind = CandleKind(case["kind"])
    return [
        Candle(
            symbol=case["symbol"],
            timeframe=timeframe,
            kind=kind,
            source=source,
            open_time_ms=row[0],
            close_time_ms=row[6],
            open=Decimal(row[1]),
            high=Decimal(row[2]),
            low=Decimal(row[3]),
            close=Decimal(row[4]),
            volume=Decimal(row[5]),
            quote_volume=Decimal(row[7]),
            trades=row[8],
            taker_buy_volume=Decimal(row[9]),
            taker_buy_quote_volume=Decimal(row[10]),
            closed=closed_before_ms is None or row[6] < closed_before_ms,
        )
        for row in case["rows"]
    ]


def make_candle(**overrides: Any) -> Candle:
    """A valid BTCUSDT 1m REST candle at ``BASE_OPEN_MS``; ``overrides`` replace any field.

    The close time follows the open time and the timeframe unless it is given.
    """
    fields: dict[str, Any] = {
        "symbol": TEST_SYMBOL,
        "timeframe": Timeframe.M1,
        "kind": CandleKind.TRADE,
        "source": CandleSource.REST,
        "open_time_ms": BASE_OPEN_MS,
        "open": Decimal("100.0"),
        "high": Decimal("101.0"),
        "low": Decimal("99.0"),
        "close": Decimal("100.5"),
        "volume": Decimal("10.000"),
        "quote_volume": Decimal("1005.000"),
        "trades": 7,
        "taker_buy_volume": Decimal("4.000"),
        "taker_buy_quote_volume": Decimal("402.000"),
        "closed": True,
    }
    fields.update(overrides)
    if "close_time_ms" not in fields:
        fields["close_time_ms"] = fields["open_time_ms"] + fields["timeframe"].milliseconds - 1
    return Candle(**fields)


def minute_candles(
    first_open_ms: int,
    count: int,
    *,
    symbol: str = TEST_SYMBOL,
    kind: CandleKind = CandleKind.TRADE,
) -> list[Candle]:
    """``count`` consecutive 1m candles with distinct, deterministic numbers.

    Minute ``i`` opens at ``100 + i`` and closes at ``100 + i + 1``; the high is ``close + 3``, the
    low is ``open - 2 - i % 5`` and the volume is ``1 + i % 7`` (with three decimals).
    """
    result: list[Candle] = []
    for index in range(count):
        opened = Decimal(100 + index)
        closed = opened + 1
        result.append(
            make_candle(
                symbol=symbol,
                kind=kind,
                open_time_ms=first_open_ms + index * MINUTE_MS,
                open=opened,
                close=closed,
                high=closed + 3,
                low=opened - 2 - index % 5,
                volume=Decimal(1 + index % 7) + Decimal("0.125"),
                quote_volume=Decimal(10 + index),
                trades=index % 11,
                taker_buy_volume=Decimal(index % 3),
                taker_buy_quote_volume=Decimal(index % 4) + Decimal("0.5"),
            )
        )
    return result
