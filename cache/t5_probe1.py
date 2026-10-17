import json, collections, sys
for name in ("architect-module-plan/fapi_exchange_info.json", "architect-module-plan/dapi_exchange_info.json"):
    d = json.load(open(".cache/design/" + name, encoding="utf-8"))
    print("=====", name, list(d.keys()))
    syms = d["symbols"]
    print(len(syms))
    c = collections.Counter()
    for s in syms:
        c[(s.get("contractType"), s.get("underlyingType"), s.get("status") or s.get("contractStatus"))] += 1
    for k, v in sorted(c.items(), key=lambda kv: str(kv[0])):
        print(k, v)
    print(json.dumps(syms[0], indent=1, ensure_ascii=False)[:3500])
