import sys, json
sys.path.insert(0, ".")
import vpp_harness as h
from pathlib import Path
ns = h.fresh()
picks = {}
for name in ("held-auth-reader", "native-duration", "atomic-writer", "subkeys"):
    spec = next(s for s in ns["PARTS"] if s["name"].startswith(name))
    part_dir = ns["BASE"] / spec["dir"]
    bases_all = ns["search_bases"](part_dir, part_dir) + ns["ALL_PART_BASES"]
    rows = h.resolution(name)
    def twins(r):
        out = []
        for b in [Path(r["doc"]).parent, part_dir, ns["BASE"], ns["CRYPTO"]] + bases_all:
            t = ns["candidate"](b, r["relative"])
            if t is not None and h.norm(t) != h.norm(r["target"]) and ns["sha"](t) == r["digest"]:
                out.append(str(t))
        return out
    nontracked_unique = [r for r in rows if r["target"] and not r["relative"].startswith(ns["TRACKED_ROOTS"]) and not twins(r) and not r["target"].endswith(".json")]
    tracked_unique = [r for r in rows if r["target"] and r["relative"].startswith(ns["TRACKED_ROOTS"]) and not twins(r)]
    single_twin = [r for r in rows if r["target"] and r["group_size"] == 1 and twins(r)]
    picks[name] = {"nontracked_unique": nontracked_unique[:2], "tracked_unique": tracked_unique[:2],
                   "single_twin": single_twin[:2],
                   "counts": [len(nontracked_unique), len(tracked_unique), len(single_twin)]}
    print(name, picks[name]["counts"])
    for k in ("nontracked_unique", "tracked_unique", "single_twin"):
        for r in picks[name][k]:
            print("  ", k, r["relative"], "->", r["target"].split("20261021")[1], "group", r["group_size"])
json.dump(picks, open(sys.argv[1], "w"), indent=1)
