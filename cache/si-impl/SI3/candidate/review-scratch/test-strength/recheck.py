import sys, json, hashlib
sys.path.insert(0, ".")
import vpp_harness as h
from pathlib import Path
C = Path("C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI3/candidate")
out = {}
ns = h.fresh()
rec = json.load(open(C / "evidence/part-pins.json"))
recorded = {r["part"]: r for r in rec["summary"]}
fresh = {}
for spec in ns["PARTS"]:
    r = ns["check_part"](spec)
    ep = r["evidence_pins"]
    fresh[spec["name"]] = (r["verdict"], ep["equal"], len(ep["different"]), len(ep["missing_in_cache"]), ep["tracked_preimages_count"])
    rr = recorded[spec["name"]]
    same = (rr["verdict"], rr["evidence_equal"], rr["evidence_different"], rr["evidence_missing_in_cache"], rr["tracked_preimages"]) == fresh[spec["name"]]
    print(f"{spec['name'][:40]:40s} {fresh[spec['name']]} same_as_recorded={same}")
out["fresh_check_part"] = fresh
# tree vs tree-pins vs provenance vs closure source
pins = json.load(open(C / "tree-pins.json"))
prov = json.load(open(C / "provenance.json"))["paths"]
base = Path("C:/Users/NSDAA/CRYPTO")
bad = []
for p, hsh in pins.items():
    actual = hashlib.sha256((C / "tree" / p).read_bytes()).hexdigest()
    src = hashlib.sha256((base / prov[p]["from"]).read_bytes()).hexdigest()
    if not (actual == hsh == prov[p]["sha256"] == src):
        bad.append(p)
files = sorted(q.relative_to(C / "tree").as_posix() for q in (C / "tree").rglob("*") if q.is_file())
print("tree files", len(files), "pins", len(pins), "set-equal", set(files) == set(pins), "mismatches", bad)
# results.json manifest vs disk (excluding review-scratch, which this review adds)
res = json.load(open(C / "results.json"))
man = res["manifest"]
moved = [p for p, hsh in man.items() if hashlib.sha256((C / p).read_bytes()).hexdigest() != hsh]
extra = sorted(q.relative_to(C).as_posix() for q in C.rglob("*") if q.is_file()
               and "review-scratch" not in q.relative_to(C).parts and "work" not in q.relative_to(C).parts
               and q.name != "results.json" and q.relative_to(C).as_posix() not in man)
print("manifest files", len(man), "moved", moved, "unmanifested", extra)
print("results.json sha", hashlib.sha256((C / "results.json").read_bytes()).hexdigest()[:8],
      "rebase-map sha", hashlib.sha256((C.parent / "rebase-map.json").read_bytes()).hexdigest()[:8])
out.update(tree_mismatches=bad, manifest_moved=moved, unmanifested=extra)
json.dump(out, open(sys.argv[1], "w"), indent=1)
