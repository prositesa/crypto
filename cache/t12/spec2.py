import json

M = json.load(open("C:/Users/NSDAA/CRYPTO/.cache/t12/spec.json", encoding="utf-8"))
wanted = {"P2", "P6", "A10", "A22", "A25", "A26", "R2", "R4", "R5", "S4", "S5", "S6", "I3"}
keep = [m for m in M if m["label"].split(" ")[0] in wanted]
extra = dict(
    label="P6b top check resolves every pending event against the newest ticker",
    path="src/trader/marketdata/topcheck.py",
    old="while pending and pending[0].update_id < newest:",
    new="while pending:",
    tests=keep[0]["tests"],
)
keep.append(extra)
json.dump(keep, open("C:/Users/NSDAA/CRYPTO/.cache/t12/spec2.json", "w", encoding="utf-8"), indent=1)
print(len(keep))
