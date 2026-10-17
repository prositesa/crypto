"""MV1: trim the LA-MV1 captures to the instrument fields the risk-input tests read.

Reads .cache/mv-design/fixtures/{bybit,okx} (keyless public captures of 2026-10-15) and writes
tests/unit/risk/data/venue_risk_rows_mv1.json with values unedited (tests never read .cache).

    C:/Python314/python.exe -I .cache/mv-impl/MV1/trim_fixtures.py
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / ".cache" / "mv-design" / "fixtures"
TARGET = ROOT / "tests" / "unit" / "risk" / "data" / "venue_risk_rows_mv1.json"

BYBIT_FIELDS = (
    "symbol", "contractType", "status", "baseCoin", "quoteCoin", "settleCoin", "launchTime",
    "deliveryTime", "fundingInterval",
)  # fmt: skip
BYBIT_LOT = ("maxOrderQty", "minOrderQty", "qtyStep", "maxMktOrderQty", "minNotionalValue")
OKX_FIELDS = (
    "instId", "instType", "ctType", "ctVal", "ctMult", "ctValCcy", "settleCcy", "instCategory",
    "listTime", "lotSz", "minSz", "maxLmtSz", "maxMktSz", "tickSz", "state",
)  # fmt: skip


def body(path: Path) -> object:
    document = json.loads(path.read_text(encoding="utf-8"))
    return document.get("body", document)


def bybit_row(symbol: str) -> dict[str, object]:
    name = "bybit/instruments_linear_all_selected.json"
    rows = body(SOURCE / name)["result"]["list"]  # type: ignore[index]
    row = next(item for item in rows if item["symbol"] == symbol)
    kept: dict[str, object] = {"source": name}
    kept.update({key: row[key] for key in BYBIT_FIELDS})
    kept["priceFilter"] = {"tickSize": row["priceFilter"]["tickSize"]}
    kept["lotSizeFilter"] = {key: row["lotSizeFilter"][key] for key in BYBIT_LOT}
    return kept


def okx_row() -> dict[str, object]:
    name = "okx/instruments_swap_btc.json"
    row = body(SOURCE / name)["data"][0]  # type: ignore[index]
    kept: dict[str, object] = {"source": name}
    kept.update({key: row[key] for key in OKX_FIELDS})
    return kept


def main() -> None:
    document = {
        "about": (
            "Trimmed copies of LA-MV1 captures (2026-10-15, keyless public GETs; the unedited "
            "files are .cache/mv-design/fixtures/<source>). Only the fields the MV1 risk-input "
            "tests read; values unedited."
        ),
        "bybit_linear": [bybit_row("BTCUSDT")],
        "okx_swap": [okx_row()],
    }
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_bytes((json.dumps(document, indent=1, ensure_ascii=True) + "\n").encode("ascii"))
    print(TARGET, TARGET.stat().st_size)


if __name__ == "__main__":
    main()
