import sys, tracemalloc
from decimal import Decimal
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
tracemalloc.start()
base = tracemalloc.take_snapshot()
bars = []
for i in range(20000):
    o = 60_000_000 + i * 3_600_000
    bars.append(Candle(symbol="BTCUSDT", timeframe=Timeframe.H1, kind=CandleKind.TRADE, source=CandleSource.REST,
        open_time_ms=o - o % 3_600_000, close_time_ms=o - o % 3_600_000 + 3_599_999,
        open=Decimal("82784.30"), high=Decimal("82790.10"), low=Decimal("82780.00"), close=Decimal("82785.50"),
        volume=Decimal("1234.567"), quote_volume=Decimal("102134567.8901"), trades=5678,
        taker_buy_volume=Decimal("600.123"), taker_buy_quote_volume=Decimal("49000000.12345"), closed=True))
cur, peak = tracemalloc.get_traced_memory()
print("bytes per Candle", cur / 20000)
