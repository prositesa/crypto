import sys, pathlib, time
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from rest import get
F = "https://fapi.binance.com"; D = "https://dapi.binance.com"
steps = [
 (f"{F}/fapi/v1/klines?symbol=BTCUSD_PERP&interval=1m&limit=1", "x_fapi_klines_coinm.json"),
 (f"{F}/fapi/v1/depth?symbol=BTCUSD_PERP&limit=5", "x_fapi_depth_coinm.json"),
 (f"{F}/fapi/v1/ticker/bookTicker?symbol=BTCUSD_PERP", "x_fapi_book_coinm.json"),
 (f"{F}/fapi/v1/premiumIndex?symbol=BTCUSD_PERP", "x_fapi_premium_coinm.json"),
 (f"{F}/fapi/v1/openInterest?symbol=BTCUSD_PERP", "x_fapi_oi_coinm.json"),
 (f"{D}/dapi/v1/klines?symbol=BTCUSDT&interval=1m&limit=1", "x_dapi_klines_usdm.json"),
 (f"{F}/fapi/v1/fundingInfo", "x_fapi_fundinginfo.json"),
]
for url, save in steps:
    get(url, save); time.sleep(0.8)
