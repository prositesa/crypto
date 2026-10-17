import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).parent))
import time, json, urllib.parse
from rest import get
F = "https://fapi.binance.com"; D = "https://dapi.binance.com"
steps = [
 (f"{F}/fapi/v1/depth?symbol=BTCUSDT&limit=1000", "fapi_depth_btcusdt.json"),
 (f"{D}/dapi/v1/depth?symbol=BTCUSD_PERP&limit=1000", "dapi_depth_btcusd_perp.json"),
 (f"{F}/fapi/v1/klines?symbol=BTCUSDT&interval=1m&limit=3", "fapi_klines.json"),
 (f"{D}/dapi/v1/klines?symbol=BTCUSD_PERP&interval=1m&limit=3", "dapi_klines.json"),
 (f"{F}/fapi/v1/premiumIndex?symbol=BTCUSDT", "fapi_premium.json"),
 (f"{D}/dapi/v1/premiumIndex?symbol=BTCUSD_PERP", "dapi_premium.json"),
 (f"{F}/fapi/v1/openInterest?symbol=BTCUSDT", "fapi_oi.json"),
 (f"{D}/dapi/v1/openInterest?symbol=BTCUSD_PERP", "dapi_oi.json"),
 (f"{F}/fapi/v1/fundingRate?symbol=BTCUSDT&limit=2", "fapi_funding.json"),
 (f"{D}/dapi/v1/fundingRate?symbol=BTCUSD_PERP&limit=2", "dapi_funding.json"),
 (f"{F}/fapi/v1/ticker/bookTicker?symbol=XAUUSDT", "fapi_book_xau.json"),
 (f"{D}/dapi/v1/ticker/bookTicker?symbol=BTCUSD_PERP", "dapi_book.json"),
 (f"{F}/fapi/v1/ticker/bookTicker?symbol=" + urllib.parse.quote("币安人生USDT"), "fapi_book_cn.json"),
 (f"{F}/fapi/v1/premiumIndex?symbol=BTCUSDT_261225", "fapi_premium_q.json"),
 (f"{F}/fapi/v1/depth?symbol=BTCUSDT_261225&limit=100", "fapi_depth_q.json"),
]
for url, save in steps:
    get(url, save)
    time.sleep(0.7)
