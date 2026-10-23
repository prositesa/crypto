"""How many evidence pins in the engineer's actual verify run were compared with a file OUTSIDE
the part's own folder (resolved to another part's folder)? Read-only; uses vpp_harness.resolution."""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vpp_harness as h
ns = h.fresh()
out = {}
for spec in ns["PARTS"]:
    part_dir = h.norm(ns["BASE"] / spec["dir"])
    rows = h.resolution(spec["name"])
    foreign = [r for r in rows if r.get("target") and not h.norm(r["target"]).startswith(part_dir + os.sep)
               and not h.norm(r["target"]).startswith(h.norm(ns["CRYPTO"] / "docs"))]
    out[spec["name"]] = {"pins": len(rows), "compared_outside_own_folder": len(foreign),
                         "examples": [{k: str(v) for k, v in r.items()} for r in foreign[:3]]}
json.dump(out, open(sys.argv[1], "w"), indent=1)
print(json.dumps({k: (v["pins"], v["compared_outside_own_folder"]) for k, v in out.items()}, indent=1))
