"""Scratch probe 2 (2026-10-15): which delisted symbols does exchangeInfo still list? Two public GETs, weight 2."""
import json, time, urllib.request
from pathlib import Path
out = {}
for name, url in (("um", "https://fapi.binance.com/fapi/v1/exchangeInfo"), ("cm", "https://dapi.binance.com/dapi/v1/exchangeInfo")):
    time.sleep(3)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "p12-sim-fidelity-probe/1"}), timeout=20) as r:
        info = json.loads(r.read()); w = r.headers.get("X-MBX-USED-WEIGHT-1M")
    syms = info["symbols"]
    st = {}
    for s in syms:
        k = (s.get("contractStatus") or s.get("status"), s.get("contractType"))
        st[str(k)] = st.get(str(k), 0) + 1
    settling = sorted((s["deliveryDate"], s["symbol"]) for s in syms if (s.get("status") or s.get("contractStatus")) != "TRADING" and s.get("contractType") in ("PERPETUAL",))
    out[name] = {"used_weight": w, "count": len(syms), "status_by_type": st,
                 "has_LUNAUSDT": any(s["symbol"] == "LUNAUSDT" for s in syms),
                 "has_FTTUSDT": any(s["symbol"] == "FTTUSDT" for s in syms),
                 "has_SRMUSDT": any(s["symbol"] == "SRMUSDT" for s in syms),
                 "earliest_delisted_perp": settling[:5], "latest_delisted_perp": settling[-5:],
                 "liquidationFee_sample": [(s["symbol"], s.get("liquidationFee"), s.get("contractSize")) for s in syms[:4]]}
Path("probe_survivorship.out.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1)[:4000])
