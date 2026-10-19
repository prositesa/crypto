"""MV2: trim the LIVE instrument captures and a few ticker rows into tests/unit/venues/data.

Reads (read-only) the main tree's git-ignored captures and writes trimmed copies into THIS tree
(tests never read .cache):

* Binance USD-M and COIN-M exchangeInfo of 2026-10-15
  (.cache/p4-design/binance-risk-mechanics/{fapi,dapi}_exchangeInfo.json);
* Bybit instruments-info category=linear of 2026-10-15 (projection already made by LA-MV1:
  .cache/mv-design/fixtures/bybit/instruments_linear_all_rules.json);
* OKX public/instruments instType=SWAP of 2026-10-15 (LA-MV1 projection:
  .cache/mv-design/fixtures/okx/instruments_swap_all_rules.json);
* selected rows of the full Bybit linear tickers (.cache/mv-design/bybit-v5/tickers_linear.json)
  and OKX SWAP tickers (.cache/mv-design/okx-v5/live/tickers_swap.json) of 2026-10-15.

Values are unedited; only columns and rows are dropped. Each file stays under 100 KB.

    C:/Python314/python.exe -I .cache/mv-impl/MV2/trim_fixtures.py
"""

import json
from pathlib import Path

LANE = Path(__file__).resolve().parents[3]
MAIN_CACHE = Path("C:/Users/NSDAA/CRYPTO/.cache")
TARGET = LANE / "tests" / "unit" / "venues" / "data"
LIMIT = 100_000

STATUS_ALIASES = {"status": "contractStatus"}
"""COIN-M rows say contractStatus where USD-M rows say status (BX-FLT-04); kept as status."""
BINANCE_COLUMNS = ("symbol", "contractType", "status", "baseAsset", "quoteAsset", "underlyingType")
BYBIT_COLUMNS = ("symbol", "contractType", "status", "baseCoin", "quoteCoin", "symbolType", "tags")
OKX_COLUMNS = (
    "instId", "settleCcy", "ctType", "state", "ruleType", "instCategory", "ctValCcy", "ctVal",
    "ctMult",
)  # fmt: skip
BYBIT_TICKERS = (
    "BTCUSDT", "ETHUSDT", "SHIB1000USDT", "1000PEPEUSDT", "QNTUSDT", "BBUSDT", "MNTUSDT",
    "OKBUSDT", "PUMPFUNUSDT", "RAYDIUMUSDT", "1000000MOGUSDT", "10000SATSUSDT",
)  # fmt: skip
OKX_TICKERS = (
    "BTC-USDT-SWAP", "ETH-USDT-SWAP", "SHIB-USDT-SWAP", "PEPE-USDT-SWAP", "QNT-USDT-SWAP",
    "BB-USDT-SWAP", "OKB-USDT-SWAP", "PUMP-USDT-SWAP", "RAY-USDT-SWAP",
)  # fmt: skip


def load(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def dump(name: str, document: dict[str, object]) -> None:
    text = json.dumps(document, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
    size = len(text.encode("utf-8"))
    if size >= LIMIT:
        raise SystemExit(f"{name}: {size} bytes, over the limit")
    (TARGET / name).write_text(text + "\n", encoding="utf-8", newline="\n")
    print(f"{name}: {size} bytes")


def binance() -> None:
    folder = MAIN_CACHE / "p4-design" / "binance-risk-mechanics"
    rows: dict[str, list[list[object]]] = {}
    times: dict[str, object] = {}
    for label, file in (("USD_M", "fapi_exchangeInfo.json"), ("COIN_M", "dapi_exchangeInfo.json")):
        doc = load(folder / file)
        assert isinstance(doc, dict)
        times[label] = doc["serverTime"]
        rows[label] = [
            [row.get(column, row.get(STATUS_ALIASES.get(column, column))) for column in BINANCE_COLUMNS]
            for row in doc["symbols"]
        ]
    dump(
        "binance_instruments_mv2.json",
        {
            "about": (
                "Binance exchangeInfo of 2026-10-15 (keyless public GETs of the Phase 4 risk "
                "research: .cache/p4-design/binance-risk-mechanics/fapi_exchangeInfo.json and "
                "dapi_exchangeInfo.json); every symbol row, only these columns, values unedited "
                "(a COIN-M row's contractStatus is kept in the status column)."
            ),
            "server_time_ms": times,
            "columns": list(BINANCE_COLUMNS),
            "rows": rows,
        },
    )


def projection(venue: str, file: str, columns: tuple[str, ...], about: str, name: str) -> None:
    doc = load(MAIN_CACHE / "mv-design" / "fixtures" / venue / file)
    assert isinstance(doc, dict)
    source_columns = doc["columns"]
    index = [source_columns.index(column) for column in columns]
    dump(
        name,
        {
            "about": about,
            "captured_utc": doc["header"]["captured_utc"],
            "columns": list(columns),
            "rows": [[row[i] for i in index] for row in doc["rows"]],
        },
    )


def tickers() -> None:
    bybit = load(MAIN_CACHE / "mv-design" / "bybit-v5" / "tickers_linear.json")
    okx = load(MAIN_CACHE / "mv-design" / "okx-v5" / "live" / "tickers_swap.json")
    assert isinstance(bybit, dict)
    assert isinstance(okx, dict)
    bybit_rows = {row["symbol"]: row for row in bybit["result"]["list"]}
    okx_rows = {row["instId"]: row for row in okx["data"]}
    dump(
        "tickers_mv2.json",
        {
            "about": (
                "Selected rows of two full ticker captures of 2026-10-15 (keyless public GETs): "
                "Bybit /v5/market/tickers?category=linear (.cache/mv-design/bybit-v5/"
                "tickers_linear.json, result.time below) and OKX /api/v5/market/tickers?"
                "instType=SWAP (.cache/mv-design/okx-v5/live/tickers_swap.json, ts per row). "
                "Bybit markPrice and OKX last (the OKX tickers carry no mark), values unedited."
            ),
            "bybit_time_ms": bybit["time"],
            "bybit_mark": {symbol: bybit_rows[symbol]["markPrice"] for symbol in BYBIT_TICKERS},
            "okx_ts_ms": {inst: int(okx_rows[inst]["ts"]) for inst in OKX_TICKERS},
            "okx_last": {inst: okx_rows[inst]["last"] for inst in OKX_TICKERS},
        },
    )


def main() -> None:
    TARGET.mkdir(parents=True, exist_ok=True)
    binance()
    projection(
        "bybit",
        "instruments_linear_all_rules.json",
        BYBIT_COLUMNS,
        (
            "Bybit /v5/market/instruments-info?category=linear&limit=1000 of 2026-10-15 (LA-MV1 "
            "projection .cache/mv-design/fixtures/bybit/instruments_linear_all_rules.json, all "
            "906 rows), only these columns, values unedited."
        ),
        "bybit_instruments_mv2.json",
    )
    projection(
        "okx",
        "instruments_swap_all_rules.json",
        OKX_COLUMNS,
        (
            "OKX /api/v5/public/instruments?instType=SWAP of 2026-10-15 (LA-MV1 projection "
            ".cache/mv-design/fixtures/okx/instruments_swap_all_rules.json, all 505 rows), only "
            "these columns, values unedited."
        ),
        "okx_instruments_mv2.json",
    )
    tickers()


if __name__ == "__main__":
    main()
