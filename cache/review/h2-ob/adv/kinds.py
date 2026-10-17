import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/adv")
import _boot  # noqa: E402,F401
from trader.adapters.binance.stream_names import kind_of  # noqa: E402
import trader.adapters.binance.stream_names as sn  # noqa: E402

print(sn.__file__)
for n in [
    "btcusdt@depth",
    "btcusdt@depth@100ms",
    "btcusdt@depth@250ms",
    "btcusdt@depth@500ms",
    "btcusdt@depth5",
    "btcusdt@depth5@100ms",
    "btcusdt@depth20@500ms",
    "btcusdt@depth@0ms",
    "btcusdt@rpiDepth@500ms",
    "BTCUSDT@depth@100ms",
    "btcusd@depth@100ms",
]:
    print(n, kind_of(n))
