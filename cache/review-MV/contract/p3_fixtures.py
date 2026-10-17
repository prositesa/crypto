"""Review probe (read-only): trimmed fixture rows equal their LA-MV1 source rows field by field."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FIX = ROOT / ".cache/mv-design/fixtures"


def rows_of(obj):
    if isinstance(obj, dict):
        for value in obj.values():
            yield from rows_of(value)
        if "instId" in obj or ("symbol" in obj and "contractType" in obj):
            yield obj
    elif isinstance(obj, list):
        for value in obj:
            yield from rows_of(value)


def check(path):
    trimmed = json.loads((ROOT / path).read_text(encoding="utf-8"))
    bad = 0
    total = 0
    for group, rows in trimmed.items():
        if not isinstance(rows, list):
            continue
        for row in rows:
            source = json.loads((FIX / row["source"]).read_text(encoding="utf-8"))
            ident = row.get("instId") or row.get("symbol")
            match = [r for r in rows_of(source) if (r.get("instId") or r.get("symbol")) == ident]
            if not match:
                print("NOT FOUND", path, ident); bad += 1; continue
            src = match[0]
            for key, value in row.items():
                if key == "source":
                    continue
                total += 1
                if src.get(key) != value:
                    print("DIFF", path, ident, key, value, src.get(key)); bad += 1
    print(path, "fields checked", total, "differences", bad)


check("tests/unit/domain/data/venue_instruments_mv0.json")
check("tests/unit/risk/data/venue_risk_rows_mv1.json")
