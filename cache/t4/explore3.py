import json, gzip
from decimal import Decimal
D = "C:/Users/NSDAA/CRYPTO/.cache/design/"
# ws_c8 snapshot rows
rows = [json.loads(l) for l in open(D + "dq-rules/ws_c8.jsonl", encoding="utf-8")]
for r in rows:
    if r["kind"] == "snapshot":
        print({k: (v if k != "body" else "...") for k, v in r.items()})
    if r["kind"] in ("close", "ctl", "send", "open"):
        print({k: (str(v)[:200]) for k, v in r.items()})
lg = [r for r in rows if r["kind"] == "msg" and r.get("st", "").startswith("lgelectronics")]
print(len(lg), lg[0]["rw"], lg[-1]["rw"])
# duplicates within one side of one event, across all captures
def dup(levels):
    ps = [Decimal(p) for p, q in levels]
    return len(ps) != len(set(ps))
bad = 0
n = 0
for r in lg:
    n += 1
    if dup(r["b"]) or dup(r["a"]):
        bad += 1
print("lge dups", bad, n)
