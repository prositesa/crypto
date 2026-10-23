"""LA-FV3 follow-up capture: five keyless Bybit GETs whose first answer in run1 was empty or not the best sample.

Usage: python -I followup.py <new empty raw dir>
- option delivery-price defaulted to settleCoin USDC (empty list); asked again with settleCoin=USDT;
- option historical-volatility period=7 returned an empty list; asked again with quoteCoin=USDT;
- the first spread picked (BTCUSDT_BTC/USDT) had an empty book; a PerpBasis combo is asked as well;
- the nearest BTC LinearFutures expired the same day; the ticker of the target expiry is asked as well.
Same pacing, headers and record format as capture.py.
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from capture import Capturer, utc_now  # noqa: E402


def main() -> int:
    raw = pathlib.Path(sys.argv[1])
    raw.mkdir(parents=True, exist_ok=False)
    c = Capturer(raw)
    c.selection["started_utc"] = utc_now()
    v = "bybit"
    b = "https://api.bybit.com"
    try:
        c.get(v, "Y22_option_delivery_price_BTC_USDT", b + "/v5/market/delivery-price", {"category": "option", "baseCoin": "BTC", "settleCoin": "USDT", "limit": "5"})
        c.get(v, "Y23_option_historical_volatility_BTC_USDT", b + "/v5/market/historical-volatility", {"category": "option", "baseCoin": "BTC", "quoteCoin": "USDT"})
        c.get(v, "Y24_spread_orderbook_perpbasis", b + "/v5/spread/orderbook", {"symbol": "BTCUSDT-30OCT26_BTCUSDT", "limit": "25"})
        c.get(v, "Y25_spread_tickers_perpbasis", b + "/v5/spread/tickers", {"symbol": "BTCUSDT-30OCT26_BTCUSDT"})
        c.get(v, "Y26_linear_tickers_future_target", b + "/v5/market/tickers", {"category": "linear", "symbol": "BTCUSDT-30OCT26"})
    finally:
        c.save()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
