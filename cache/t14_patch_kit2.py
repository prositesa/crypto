import pathlib

p = pathlib.Path("tests/unit/marketdata/candlekit.py")
t = p.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global t
    assert old in t, old[:100]
    t = t.replace(old, new, 1)


rep(
    '''def coarse_bar(timeframe: Timeframe, open_ms: int) -> KlineBar:''',
    '''def cheap_bar(timeframe: Timeframe, open_ms: int) -> KlineBar:
    """A synthetic bar of any frame computed from its own number (no minutes behind it).

    The long histories of the bootstrap tests are made of these: 6,986 bars of one watch symbol
    would need millions of minute bars if each coarse bar were aggregated.
    """
    length = timeframe.milliseconds
    index = open_ms // length
    opened = Decimal(1000) + Decimal(index % 211) / 4
    closed = opened + Decimal(index % 7) / 10 - Decimal("0.3")
    volume = Decimal(10 + index % 17) + Decimal("0.5")
    return KlineBar(
        open_time_ms=open_ms,
        close_time_ms=open_ms + length - 1,
        open=opened,
        high=max(opened, closed) + Decimal("0.5"),
        low=min(opened, closed) - Decimal("0.4"),
        close=closed,
        volume=volume,
        quote_volume=(volume * opened).quantize(Decimal("0.00001")),
        trades=10 + index % 23,
        taker_buy_volume=(volume / 2).quantize(Decimal("0.001")),
        taker_buy_quote_volume=(volume * opened / 2).quantize(Decimal("0.00001")),
    )


def coarse_bar(timeframe: Timeframe, open_ms: int) -> KlineBar:''',
)
rep(
    '''    ignore_end: bool = False
    """Answer every read as if it had no end time (a client or an exchange that ignores it)."""''',
    '''    ignore_end: bool = False
    """Answer every read as if it had no end time (a client or an exchange that ignores it)."""
    fail_at: dict[int, MarketRestError] = field(default_factory=dict)
    """Errors by call number (1 is the first read): that read raises it."""
    exact_since_ms: int = DAY_START_MS
    """Bars that open from here on are aggregated from the minutes (exactly what the store builds);
    older bars are ``cheap_bar`` values, so that a long history costs no minute bars."""''',
)
rep(
    '''        replacement = self.replaced.get((timeframe, open_ms))
        if replacement is not None:
            return replacement
        return minute_bar(open_ms) if timeframe is Timeframe.M1 else coarse_bar(timeframe, open_ms)''',
    '''        replacement = self.replaced.get((timeframe, open_ms))
        if replacement is not None:
            return replacement
        if timeframe is Timeframe.M1:
            return minute_bar(open_ms)
        if open_ms >= self.exact_since_ms:
            return coarse_bar(timeframe, open_ms)
        return cheap_bar(timeframe, open_ms)''',
)
rep(
    '''        if self.broken is not None:
            raise self.broken
        if self.failures:
            raise self.failures.pop(0)''',
    '''        if self.broken is not None:
            raise self.broken
        if len(self.calls) in self.fail_at:
            raise self.fail_at[len(self.calls)]
        if self.failures:
            raise self.failures.pop(0)''',
)
# the registry values of the history keys
rep(
    '''from trader.marketdata.candle_store import (''',
    '''from trader.config.keys import PHASE_3_HISTORY_KEYS
from trader.marketdata.candle_store import (''',
)
rep(
    '''from trader.marketdata.state import Receipt
''',
    '''from trader.marketdata.history import HistorySettings
from trader.marketdata.state import Receipt
''',
)
rep(
    '''def last_closed(open_ms_now: int, timeframe: Timeframe) -> int:''',
    '''def make_history_settings(**overrides: int) -> HistorySettings:
    """The history settings of the registry defaults, with any field replaced by keyword."""
    values: dict[str, object] = {
        key.name: key.default.value
        for key in PHASE_3_HISTORY_KEYS
        if key.default.kind.value == "VALUE"
    }
    base = HistorySettings.from_values(values)
    return HistorySettings.model_validate({**base.model_dump(), **overrides})


def last_closed(open_ms_now: int, timeframe: Timeframe) -> int:''',
)
p.write_text(t, encoding="utf-8", newline="\n")
print("ok")
