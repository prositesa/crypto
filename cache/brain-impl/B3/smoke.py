import json
import sys
import time
import warnings
from decimal import Decimal as D
from fractions import Fraction as F

warnings.simplefilter("error")
sys.path.insert(0, r"C:/Users/NSDAA/CRYPTO-brain/src")

from trader_domain import brain_calibration as bc
from trader_domain import brain_scoring as bs
from trader_domain import brain_targets as bt
from trader_domain import brain_weights as bw
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_pack import OutcomeClass
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe

RAW = r"C:/Users/NSDAA/CRYPTO/.cache/p4-design/techniques/raw/kl_%s_1h.json"


def candle(sym, tf, row):
    return Candle(
        symbol=sym, timeframe=tf, kind=CandleKind.TRADE, source=CandleSource.REST,
        open_time_ms=row[0], close_time_ms=row[0] + tf.milliseconds - 1,
        open=D(row[1]), high=D(row[2]), low=D(row[3]), close=D(row[4]), volume=D(row[5]),
        quote_volume=D(0), trades=0, taker_buy_volume=D(0), taker_buy_quote_volume=D(0),
        closed=True,
    )


for sym in ("BTCUSDT", "ETHUSDT", "XAUUSDT"):
    rows = json.load(open(RAW % sym))
    bars = [candle(sym, Timeframe.H1, r) for r in rows]
    as_of = bars[-1].open_time_ms + 3_600_000
    t0 = time.perf_counter()
    ft = bt.frozen_targets_of(bars, as_of)
    t1 = time.perf_counter()
    print(sym, round(t1 - t0, 3), ft.regime if ft else None)
    if ft:
        print("  ", {k: str(v) for k, v in ft.stats.model_dump().items()})

# scoring basics
third = (F(1, 3), F(1, 3), F(1, 3))
print("brier 1/3", bs.brier3(third, OutcomeClass.UP), "ll", bs.log_loss3(third, OutcomeClass.UP))
print("floor", bs.log_loss3((F(0), F(1, 2), F(1, 2)), OutcomeClass.UP))
print("wilson", bs.wilson_interval(5, 10))
print("decay", bs.decay_weight(30 * 86_400_000, 30))
pa = bc.power_map((F(70, 100), F(20, 100), F(10, 100)), D("0.5"))
print("power", [float(x) for x in pa])
