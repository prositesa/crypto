import json, statistics
from pathlib import Path
rows = [json.loads(l) for l in Path("cap/f_market.jsonl").read_text(encoding="utf-8").splitlines()]
ft = {r["symbol"]: r for r in json.load(open("rest/fapi_24hr.json"))}
for sym in ["btcusdt", "solusdt", "dogeusdt"]:
    ev = []
    for r in rows:
        if "m" not in r: continue
        d = json.loads(r["m"])
        if d.get("stream") == f"{sym}@aggTrade":
            x = d["data"]; ev.append((r["rt"], x["E"], x["T"], x["l"] - x["f"] + 1))
    et = [e - t for _, e, t, _ in ev]
    # frames arriving within 5 ms of each other (batched pushes)
    rts = [a for a, *_ in ev]
    close = sum(1 for a, b in zip(rts, rts[1:]) if b - a < 5)
    trades = sum(n for *_, n in ev)
    span = (rts[-1] - rts[0]) / 1000
    print(sym, "aggTrade frames", len(ev), "trades in them", trades, "E-T ms p50/max", statistics.median(et), max(et),
          "pairs <5ms apart", close, "24h avg trades/s", round(int(ft[sym.upper()]["count"]) / 86400, 1), "observed trades/s", round(trades / span, 1))
