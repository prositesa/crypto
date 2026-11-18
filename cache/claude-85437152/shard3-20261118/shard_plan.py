"""Split the whole test tree into N shards of node-id paths balanced by test-file bytes, with a coverage proof:
every collected-candidate test file (tests/**/test_*.py and tests/**/*_test.py) belongs to exactly one shard path.
usage: shard_plan.py <commit> <n> <plan.json>
"""
import json, subprocess, sys
commit, n, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
rows = subprocess.run(["git", "ls-tree", "-r", "-l", commit, "tests/"], capture_output=True, text=True).stdout.splitlines()
files = {}
for r in rows:
    meta, path = r.split("\t", 1)
    size = int(meta.split()[3]) if meta.split()[3] != "-" else 0
    name = path.rsplit("/", 1)[-1]
    if path.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py")):
        files[path] = size
def group(p):
    parts = p.split("/")
    if parts[1] == "unit" and len(parts) > 3:
        return "/".join(parts[:3])          # tests/unit/<sub>
    if len(parts) > 2 and parts[1] != "unit":
        return "/".join(parts[:2])          # tests/<top>
    return p                                 # a test file directly in tests/ or tests/unit/
groups = {}
for p, s in files.items():
    groups.setdefault(group(p), [0, 0])
    groups[group(p)][0] += s
    groups[group(p)][1] += 1
shards = [{"paths": [], "bytes": 0, "files": 0} for _ in range(n)]
for g, (b, c) in sorted(groups.items(), key=lambda x: -x[1][0]):
    t = min(shards, key=lambda s: s["bytes"])
    t["paths"].append(g); t["bytes"] += b; t["files"] += c
covered = {}
for i, s in enumerate(shards):
    for g in s["paths"]:
        for p in files:
            if p == g or p.startswith(g + "/"):
                covered.setdefault(p, []).append(i)
assert set(covered) == set(files), "uncovered files"
assert all(len(v) == 1 for v in covered.values()), "a file in two shards"
json.dump({"commit": commit, "n": n, "test_files": len(files), "shards": shards}, open(out, "w"), indent=1)
for i, s in enumerate(shards):
    print(f"shard {i}: {len(s['paths'])} paths, {s['files']} files, {s['bytes']} bytes")
print("coverage: every one of", len(files), "test files in exactly one shard")
