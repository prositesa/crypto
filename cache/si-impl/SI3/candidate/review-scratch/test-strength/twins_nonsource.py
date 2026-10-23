import sys, json, collections
sys.path.insert(0, ".")
import vpp_harness as h
from pathlib import Path
ns = h.fresh()
res = []
for spec in ns["PARTS"]:
    rows = h.resolution(spec["name"])
    part_dir = ns["BASE"] / spec["dir"]
    bases_all = ns["search_bases"](part_dir, part_dir) + ns["ALL_PART_BASES"]
    seen = set()
    for r in rows:
        if r["relative"].startswith(ns["TRACKED_ROOTS"]) or r["target"] is None:
            continue
        key = (r["doc"], r["group"])
        twins = []
        for b in [Path(r["doc"]).parent, part_dir, ns["BASE"], ns["CRYPTO"]] + bases_all:
            t = ns["candidate"](b, r["relative"])
            if t is not None and h.norm(t) != h.norm(r["target"]) and ns["sha"](t) == r["digest"]:
                twins.append(str(t))
        if twins:
            res.append({"part": spec["name"], "doc": r["doc"].split("20261021")[1], "json": r["json"],
                        "relative": r["relative"], "group_size": r["group_size"],
                        "target": r["target"].split("20261021")[1], "twin": sorted(set(twins))[0].split("20261021")[1]})
print(len(res))
by = collections.Counter(x["part"] for x in res)
print(by)
for x in res[:40]:
    print(x)
json.dump(res, open(sys.argv[1], "w"), indent=1)
