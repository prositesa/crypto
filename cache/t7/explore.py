import gzip, json, glob, os, sys, re
sys.path.insert(0, ".")
from inventory_lib import iter_texts
want = {}
def note(key, src, text, limit=400):
    if key not in want:
        want[key] = (src, text[:limit])
for src, t, text in iter_texts():
    try:
        o = json.loads(text)
    except Exception:
        continue
    if not (isinstance(o, dict) and "stream" in o):
        continue
    s = o["stream"]; d = o["data"]
    if isinstance(d, list):
        continue
    e = d.get("e")
    if "_2" in s and e in ("markPriceUpdate", "kline"):
        note(("quarterly", e), src, text)
    if "usd_perp" in s and e == "kline":
        note(("coinm-kline",), src, text)
    if e in ("forceOrder","continuous_kline","compositeIndex","IndexUpdate","24hrTicker","24hrMiniTicker","aggTrade"):
        note((e, d.get("st")), src, text, 300)
    if e in ("markPriceUpdate",) and d.get("s","").startswith(("XAU","NVDA")):
        note(("tradfi-mark",), src, text)
    if e == "kline" and d.get("s","") in ("XAUUSDT","NVDAUSDT","NAVERUSDT"):
        note(("tradfi-kline",), src, text)
    if any(ord(c) > 127 for c in d.get("s","") if isinstance(d.get("s"), str)):
        note(("chinese", e, s[:6]), src, text, 300)
    if e == "kline" and d["k"].get("f") == -1:
        note(("kline-empty",), src, text)
    if e == "kline" and d["k"].get("x") is True:
        note(("kline-closed", d["s"][:3]), src, text)
for k, (src, text) in want.items():
    print(k, src); print("   ", text)
