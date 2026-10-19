import json
from pathlib import Path
G = Path("C:/Users/NSDAA/CRYPTO-brain/tests/unit/brain/data")
ALLOWED = {"type","properties","required","items","enum","minimum","maximum","maxLength","minItems","maxItems","additionalProperties","title","description"}
def walk(n, p, errs):
    if isinstance(n, dict):
        bad = set(n) - ALLOWED
        if bad and not p.endswith(".properties"):
            errs.append((p, sorted(bad)))
        if n.get("type") == "object":
            if n.get("additionalProperties") is not False: errs.append((p, "additionalProperties"))
            if sorted(n.get("required", [])) != sorted(n.get("properties", {})): errs.append((p, "required!=properties"))
        for k, v in n.items():
            if k == "properties":
                for kk, vv in v.items(): walk(vv, p + "." + kk, errs)
            elif isinstance(v, (dict, list)):
                walk(v, p + "/" + k, errs)
    elif isinstance(n, list):
        for i, x in enumerate(n): walk(x, f"{p}[{i}]", errs)
for f in sorted(G.glob("*.schema.json")):
    s = json.loads(f.read_text(encoding="utf-8"))
    errs = []
    walk(s, "$", errs)
    print(f.name, "root type", s.get("type"), "errors", errs[:5])
