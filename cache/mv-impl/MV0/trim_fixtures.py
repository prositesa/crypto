"""MV0: copy trimmed instrument rows of the LA-MV1 captures into tests/unit/domain/data.

Tests never read .cache: this script copies the few fields the MV0 tests use, unedited, from the
captured public answers, and names the source of each row. Run from the repository root:
    C:/Python314/python.exe -I .cache/mv-impl/MV0/trim_fixtures.py
"""

import json
from pathlib import Path

FIXTURES = Path(".cache/mv-design/fixtures")
TARGET = Path("tests/unit/domain/data/venue_instruments_mv0.json")
OKX_FIELDS = (
    "instId", "instType", "ctType", "ctVal", "ctMult", "ctValCcy", "settleCcy", "minSz", "lotSz",
    "tickSz", "state",
)
BYBIT_TOP = ("symbol", "contractType", "status", "baseCoin", "quoteCoin", "settleCoin")


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def main() -> None:
    okx_all = _load("okx/instruments_swap_all_selected.json")
    okx_rows = {row["instId"]: row for row in okx_all["body"]["data"]}
    okx_btc = _load("okx/instruments_swap_btc.json")["body"]["data"][0]
    bybit = _load("bybit/instruments_linear_all_selected.json")
    bybit_rows = {row["symbol"]: row for row in bybit["body"]["result"]["list"]}
    okx = [
        {"source": "okx/instruments_swap_btc.json", **{k: okx_btc[k] for k in OKX_FIELDS}},
        *(
            {"source": "okx/instruments_swap_all_selected.json",
             **{k: okx_rows[name][k] for k in OKX_FIELDS}}
            for name in ("ETH-USDT-SWAP", "PEPE-USDT-SWAP", "YFI-USDT-SWAP")
        ),
    ]  # fmt: skip
    bybit_out = []
    for name in ("BTCUSDT", "SHIB1000USDT"):
        row = bybit_rows[name]
        bybit_out.append(
            {
                "source": "bybit/instruments_linear_all_selected.json",
                **{k: row[k] for k in BYBIT_TOP},
                "tickSize": row["priceFilter"]["tickSize"],
                "qtyStep": row["lotSizeFilter"]["qtyStep"],
                "minOrderQty": row["lotSizeFilter"]["minOrderQty"],
                "minNotionalValue": row["lotSizeFilter"]["minNotionalValue"],
            }
        )
    document = {
        "about": (
            "Trimmed copies of LA-MV1 captures (2026-10-15, keyless public GETs; the unedited files "
            "are .cache/mv-design/fixtures/<source>). Only the fields the MV0 tests use; values "
            "unedited."
        ),
        "okx_swap": okx,
        "bybit_linear": bybit_out,
    }
    TARGET.write_text(json.dumps(document, indent=1, ensure_ascii=True) + "\n", encoding="utf-8")
    print(f"wrote {TARGET} ({TARGET.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
