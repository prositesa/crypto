import json, sys
D = "C:/Users/NSDAA/CRYPTO/.cache/design"
T = "C:/Users/NSDAA/CRYPTO/tests/unit/domain/data"
for label, src in (("fapi", f"{D}/architect-module-plan/fapi_exchange_info.json"), ("dapi", f"{D}/architect-module-plan/dapi_exchange_info.json")):
    body = json.load(open(src, encoding="utf-8"))
    by = {r["symbol"]: r for r in body["symbols"]}
    fx = json.load(open(f"{T}/exchange_rows_{label}.json", encoding="utf-8"))
    print(label, "fixture keys", list(fx), "rows", len(fx["rows"]), "full_rows", len(fx["full_rows"]))
    bad = 0; missing = 0
    for row in fx["rows"]:
        src_row = by.get(row["symbol"])
        if src_row is None: missing += 1; continue
        for k, v in row.items():
            if src_row.get(k) != v:
                bad += 1; print("  DIFF rows", row["symbol"], k, v, src_row.get(k)); break
    badf = 0
    for row in fx["full_rows"]:
        src_row = by.get(row["symbol"])
        if src_row != row:
            badf += 1; print("  DIFF full_row", row["symbol"], [k for k in row if src_row.get(k) != row[k]][:5], [k for k in src_row if k not in row][:5])
    print("  missing", missing, "diff rows", bad, "diff full rows", badf, "symbols in body", len(by), "fixture rows cover", len(fx["rows"]))
