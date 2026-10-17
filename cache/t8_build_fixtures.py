"""Scratch: build the trimmed REST fixtures of T8 from the unedited captures (not product code)."""

import json
from pathlib import Path
from typing import Any

ROOT = Path("C:/Users/NSDAA/CRYPTO")
D = ROOT / ".cache" / "design"
OUT = ROOT / "tests" / "unit" / "binance_market" / "rest_data"
OUT.mkdir(exist_ok=True)


def load(path: str) -> Any:
    return json.loads((D / path).read_text(encoding="utf-8"))


def dump(name: str, document: Any) -> None:
    text = json.dumps(document, ensure_ascii=False, separators=(",", ":"))
    (OUT / name).write_text(text, encoding="utf-8", newline="\n")
    print(f"{name}: {len(text.encode('utf-8'))} bytes")


# 1. exchangeInfo, USD-M: the 35 symbols the T5 data names, FULL raw entries.
full_rows = json.loads((ROOT / "tests/unit/domain/data/exchange_rows_fapi.json").read_text("utf-8"))[
    "full_rows"
]
wanted = [row["symbol"] for row in full_rows]
raw = load("usdm-rest/out/02_exchangeInfo.json")
by_symbol = {entry["symbol"]: entry for entry in raw["symbols"]}
body = {key: value for key, value in raw.items() if key != "symbols"}
body["symbols"] = [by_symbol[name] for name in wanted]
dump("exchange_info_fapi.json", body)

# 2. exchangeInfo, COIN-M: the whole body (30 symbols).
dump("exchange_info_dapi.json", load("coinm/dapi_exchangeInfo.json"))

# 3. depth
dump("depth_btcusdt_l100.json", load("usdm-rest/out/16_depth_btc_l100_m1.json"))
naver = json.loads((ROOT / "tests/unit/domain/data/ob_naverusdt_single_id.json").read_text("utf-8"))
dump("depth_naverusdt_thin_l1000.json", naver["snapshot"])
dump("depth_btcusd_perp_l5.json", load("coinm/out/36_CM_depth.json"))
dump("depth_btcusd_260925_expired.json", load("coinm/out/54_expired_depth.json"))
dump("depth_btcusdt_261225_l5.json", load("usdm-rest/out/26_depth_btcq_l5.json"))

# 4. klines: the last 40 rows of the 499-bar page (the last one is the forming bar), COIN-M, expired
klines = load("usdm-rest/out/05_klines_btc_1m_l499.json")
dump("klines_btcusdt_1m_last40.json", klines[-40:])
dump("klines_btcusd_perp_1m_l3.json", load("coinm/out/12_klines_perp.json"))
dump("klines_btcusd_260925_1d_expired.json", load("coinm/out/55_expired_klines.json"))
dump("klines_error_invalid_symbol.json", load("coinm/out/13_klines_pairname.json"))

# 5. bookTicker
book = load("usdm-rest/out/31_bookTicker_all.json")
keep = {
    "BTCUSDT",
    "ETHUSDT",
    "BTCUSDT_260925",
    "ETHUSDT_260925",
    "BTCUSDT_261225",
    "XAUUSDT",
    "NVDAUSDT",
    "NAVERUSDT",
    "LGELECTRONICSUSDT",
    "BTCUSDC",
    "币安人生USDT",
    "我踏马来了USDT",
    "龙虾USDT",
    "牛来USDT",
    "哈基米USDT",
}
rows = [row for row in book if row["symbol"] in keep]
assert len(rows) == len(keep), (len(rows), len(keep))
dump("book_tickers_fapi.json", rows)
dump("book_tickers_dapi.json", load("coinm/out/08_bookTicker_all.json"))

# 6. premiumIndex
prem = load("usdm-rest/out/30_premIdx_all.json")
keep_prem = {
    "BTCUSDT",
    "ETHUSDT",
    "BTCUSDT_261225",
    "BTCUSDT_270326",
    "XAUUSDT",
    "NVDAUSDT",
    "EOSUSDT",
    "FRONTUSDT",
    "MATICUSDT",
    "PUFFERUSDT",
    "GAIBUSDT",
    "币安人生USDT",
}
rows = [row for row in prem if row["symbol"] in keep_prem]
print(len(rows), keep_prem - {r["symbol"] for r in rows})
dump("premium_index_fapi.json", rows)
dump("premium_index_fapi_single.json", load("usdm-rest/out/34_premIdx_btc.json"))
dump("premium_index_dapi.json", load("coinm/out/10_premiumIndex_all.json"))
dump("premium_index_dapi_single.json", load("coinm/out/27_premiumIndex_sym.json"))

# 7. tradingSchedule and time
dump("trading_schedule.json", load("usdm-rest/out/43_tradingSchedule.json"))
dump("server_time.json", load("coinm/out/01_time.json"))

# 8. the CloudFront HTML 404 (a removed path), as bytes
html = (D / "usdm-rest/out/59_allForceOrders_public.json").read_bytes()
(OUT / "html_404_cloudfront.html").write_bytes(html)
print("html_404_cloudfront.html:", len(html), "bytes")

print("total:", sum(path.stat().st_size for path in OUT.iterdir()))
