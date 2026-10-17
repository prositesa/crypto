import json, collections
CLASS_KEYS = ("symbol","pair","contractType","status","contractStatus","underlyingType","baseAsset","quoteAsset","marginAsset")
FULL_KEYS = ("symbol","pair","contractType","deliveryDate","onboardDate","status","contractStatus","baseAsset","quoteAsset","marginAsset","underlyingType","contractSize")
FILT = {"PRICE_FILTER","LOT_SIZE","MIN_NOTIONAL","PERCENT_PRICE"}
SRC = {"fapi": "architect-module-plan/fapi_exchange_info.json", "dapi": "architect-module-plan/dapi_exchange_info.json"}
MUST = {"BTCUSDT","ETHUSDT","BTCUSDC","ETHBTC","BTCUSD1","ETHUSD1","BTCU","ETHU","DEFIUSDT","BTCDOMUSDT","ALLUSDT","GAIBUSDT","LGELECTRONICSUSDT","CSOPSKHYNIX2LUSDT","XAUUSDT","NVDAUSDT","NAVERUSDT","SPCXUSD1","BTCUSDT_261225","ETHUSDT_261225","BTCUSDT_270326","ETHUSDT_270326"}
out = {}
for label, src in SRC.items():
    d = json.load(open(".cache/design/" + src, encoding="utf-8"))
    syms = d["symbols"]
    rows = [{k: s[k] for k in CLASS_KEYS if k in s} for s in syms]
    chosen, seen = [], collections.Counter()
    for s in syms:
        st = s.get("status") or s.get("contractStatus")
        key = (s["contractType"], s["underlyingType"], st, s["quoteAsset"] if label == "fapi" else "")
        take = (not s["symbol"].isascii()) or s["symbol"] in MUST or (label == "dapi") or seen[key] < 1
        if take:
            seen[key] += 1
            r = {k: s[k] for k in FULL_KEYS if k in s}
            r["filters"] = [f for f in s["filters"] if f["filterType"] in FILT]
            chosen.append(r)
    doc = {"label": label, "captured_utc": "2026-10-10T08:10Z", "source": src, "rows": rows, "full_rows": chosen}
    text = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    path = f".cache/t5_exchange_rows_{label}.json"
    open(path, "w", encoding="utf-8", newline="\n").write(text + "\n")
    print(label, len(text.encode("utf-8")), len(rows), len(chosen))
missing = MUST - {r["symbol"] for r in json.load(open(".cache/t5_exchange_rows_fapi.json", encoding="utf-8"))["full_rows"]}
print("missing", missing)
