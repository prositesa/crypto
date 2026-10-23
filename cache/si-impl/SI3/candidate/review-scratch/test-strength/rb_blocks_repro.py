"""Reproduce build_rebase_map.py:430-432 block_equal_everywhere on the recorded block hashes."""
import json, sys
rm = json.load(open(sys.argv[1], encoding="utf-8"))
recorded = rm["pyproject_blocks"]
sides = ("main", "pr", "worktree", "candidate")
truth = {cid: len({recorded[s][cid]["sha256"] for s in sides}) == 1
         for cid in ("AR-B-01-VAULT", "AR-SB-01", "AR-SB-02", "AR-SB-03")}
# replay the tool's exact loop
blocks = {s: recorded[s] for s in sides}
for cid in ("AR-B-01-VAULT", "AR-SB-01", "AR-SB-02", "AR-SB-03"):
    values = {side: blocks[side].get(cid, {}).get("sha256") for side in blocks}
    blocks.setdefault("block_equal_everywhere", {})[cid] = len(set(values.values())) == 1
print(json.dumps({"truth_from_recorded_hashes": truth,
                  "recorded_block_equal_everywhere": recorded["block_equal_everywhere"],
                  "replayed_tool_loop": blocks["block_equal_everywhere"]}, indent=1))
