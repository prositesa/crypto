"""Trim the captured exchangeInfo answers of 2026-10-15 to the rows the R3 tests use (no value edited)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / ".cache" / "p4-design" / "binance-risk-mechanics"
TARGET = ROOT / "tests" / "unit" / "adapters" / "binance" / "data"
WANTED = {
    "fapi_exchangeInfo.json": (
        "exchange_info_risk_fapi.json",
        {"BTCUSDT", "ETHUSDT", "BTCUSDC", "BTCUSDT_261225", "BTCUSDT_270326", "TSLAUSDT",
         "XAUUSDT", "USDBRLUSDT"},
    ),
    "dapi_exchangeInfo.json": (
        "exchange_info_risk_dapi.json",
        {"BTCUSD_PERP", "ETHUSD_PERP", "BTCUSD_261225"},
    ),
}


def no_float(value: object) -> None:
    if isinstance(value, float):
        raise SystemExit("a float in the capture")
    if isinstance(value, dict):
        for item in value.values():
            no_float(item)
    if isinstance(value, list):
        for item in value:
            no_float(item)


for source, (target, symbols) in WANTED.items():
    text = (SOURCE / source).read_text(encoding="utf-8")
    body = json.loads(text)
    no_float(body)
    rows = [row for row in body["symbols"] if row["symbol"] in symbols]
    assert {row["symbol"] for row in rows} == symbols, source
    body["symbols"] = rows
    out = json.dumps(body, separators=(",", ":"), ensure_ascii=False)
    (TARGET / target).write_bytes(out.encode("utf-8"))
    print(target, len(out), [row["symbol"] for row in rows])
