import json, sys
from pathlib import Path
Q = Path("C:/Users/NSDAA/CRYPTO/.cache/brain-design/quant-ml")
G = Path("C:/Users/NSDAA/CRYPTO-brain/tests/unit/brain/data")
def walk(node, path, out):
    if not isinstance(node, dict):
        return
    t = node.get("type")
    info = {k: node[k] for k in ("type","enum","minimum","maximum","minLength","maxLength","minItems","maxItems","required","additionalProperties","const") if k in node}
    out[path] = info
    for k, v in node.get("properties", {}).items():
        walk(v, path + "." + k, out)
    if "items" in node:
        walk(node["items"], path + "[]", out)
for name in ("brain.forecast.v1", "brain.advisor.v1", "brain.decision.v1"):
    q = json.loads((Q / f"{name}.schema.json").read_text(encoding="utf-8"))
    g = json.loads((G / f"{name}.schema.json").read_text(encoding="utf-8"))
    a, b = {}, {}
    walk(q, "$", a); walk(g, "$", b)
    print("=====", name)
    for p in sorted(set(a) | set(b)):
        if p not in b:
            print("  ONLY QUANT:", p, a[p]); continue
        if p not in a:
            print("  ONLY IMPL :", p, b[p]); continue
        da, db = a[p], b[p]
        for k in sorted(set(da) | set(db)):
            va, vb = da.get(k), db.get(k)
            if k in ("required",):
                va = sorted(va or []); vb = sorted(vb or [])
            if k == "enum":
                va = sorted(map(str, va or [])); vb = sorted(map(str, vb or []))
            if va != vb:
                print(f"  DIFF {p} {k}: quant={va} impl={vb}")
