"""Which evidence pin groups of verify_part_pins can be satisfied by more than one base folder
(a mutated file at the chosen base would be silently replaced by its byte-identical twin), and
which in-cache evidence pins have a tracked-looking relative path (a deleted file would be
reclassified as a tracked preimage instead of missing)."""
import sys, json, collections
sys.path.insert(0, ".")
import vpp_harness as h

ns = h.fresh()
out = {}
for spec in ns["PARTS"]:
    name = spec["name"]
    rows = h.resolution(name)
    part_dir = ns["BASE"] / spec["dir"]
    bases_all = None
    groups = collections.defaultdict(list)
    for r in rows:
        groups[(r["doc"], r["group"])].append(r)
    twins = []
    for key, items in groups.items():
        chosen = items[0]["base"]
        if chosen is None:
            continue
        from pathlib import Path
        doc_dir = Path(items[0]["doc"]).parent
        plain = [doc_dir, part_dir, ns["BASE"], ns["CRYPTO"]]
        if bases_all is None:
            bases_all = ns["search_bases"](part_dir, part_dir) + ns["ALL_PART_BASES"]
        full = []
        for b in plain + bases_all:
            ok = True
            for it in items[:25]:
                t = ns["candidate"](b, it["relative"])
                if t is None or ns["sha"](t) != it["digest"]:
                    ok = False
                    break
            if ok:
                full.append(str(b))
        others = [b for b in dict.fromkeys(full) if h.norm(b) != h.norm(chosen)]
        if others:
            twins.append({"doc": items[0]["doc"].split("linux-vault-key-20261021")[1],
                          "group": key[1], "size": len(items), "chosen": chosen.split("linux-vault-key-20261021")[-1],
                          "twin_bases": [o.split("linux-vault-key-20261021")[-1] for o in others][:3],
                          "sample": items[0]["relative"]})
    tracked_like = [r for r in rows if r["target"] and r["relative"].startswith(ns["TRACKED_ROOTS"])]
    out[name] = {"pins": len(rows), "twin_groups": len(twins),
                 "pins_in_twin_groups": sum(t["size"] for t in twins),
                 "twin_examples": twins[:4],
                 "in_cache_pins_with_tracked_like_path": len(tracked_like),
                 "tracked_like_example": [(r["relative"], r["target"].split("linux-vault-key-20261021")[-1]) for r in tracked_like[:2]]}
    print(name, out[name]["pins"], "twin groups", len(twins), "pins", out[name]["pins_in_twin_groups"],
          "tracked-like in-cache", len(tracked_like), flush=True)
json.dump(out, open(sys.argv[1], "w", encoding="utf-8"), indent=1)
