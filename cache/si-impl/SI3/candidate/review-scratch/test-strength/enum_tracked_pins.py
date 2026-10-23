"""Independent enumeration: every (tracked path, sha256) pin in ANY json file of the 13 closed part
folders, compared with main 7561752d and PR head 31925f6e (git cat-file, read-only)."""
import sys, json, hashlib, subprocess, collections
sys.path.insert(0, ".")
import vpp_harness as h
from pathlib import Path
WT = "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f"
MAIN, PR = "7561752d4322c08190e3b73bcdcf07be5882051c", "31925f6e93fb02f062b9d3756dcaad64d6d3876d"
def ls(c):
    out = subprocess.run(["git", "-C", WT, "ls-tree", "-r", "--name-only", c], capture_output=True, check=True).stdout.decode()
    return set(out.splitlines())
tracked = ls(MAIN) | ls(PR)
cat = subprocess.Popen(["git", "-C", WT, "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
cache = {}
def blobsha(c, p):
    if (c, p) in cache: return cache[(c, p)]
    cat.stdin.write(f"{c}:{p}\n".encode()); cat.stdin.flush()
    hd = cat.stdout.readline().decode().split()
    if len(hd) != 3 or hd[1] != "blob":
        cache[(c, p)] = None; return None
    data = cat.stdout.read(int(hd[2])); cat.stdout.read(1)
    cache[(c, p)] = hashlib.sha256(data).hexdigest(); return cache[(c, p)]
ns = h.fresh()
dirs = sorted({(ns["BASE"] / s["dir"]) for s in ns["PARTS"]})
pins = collections.defaultdict(lambda: collections.defaultdict(set))
for d in dirs:
    for f in d.rglob("*.json"):
        if f.name == "runtime-base979-pins.json":
            continue
        try:
            doc = json.loads(f.read_bytes())
        except Exception:
            continue
        for jp, rel, dg in ns["walk_pins"](doc):
            rel = rel.replace("\\", "/")
            if ns["HEX"].match(dg) and rel in tracked:
                pins[rel][dg].add(str(f.relative_to(ns["BASE"])))
rows = []
for path, by in sorted(pins.items()):
    m, p = blobsha(MAIN, path), blobsha(PR, path)
    for dg, docs in by.items():
        status = ("CURRENT" if dg == m and dg == p else "STALE_ON_PR_ONLY" if dg == m else
                  "STALE_ON_MAIN_ONLY" if dg == p else "STALE_ON_BOTH")
        rows.append({"path": path, "pinned": dg, "main": m, "pr": p, "status": status,
                     "docs": len(docs), "doc_examples": sorted(docs)[:3]})
json.dump(rows, open(sys.argv[1], "w"), indent=1)
stale = [r for r in rows if r["status"] != "CURRENT"]
print("tracked paths pinned:", len(pins), "pin rows:", len(rows), "stale rows:", len(stale))
for r in stale:
    print(f"{r['status']:18s} {r['path']:55s} pinned {r['pinned'][:8]} main {str(r['main'])[:8]} pr {str(r['pr'])[:8]} docs={r['docs']} e.g. {r['doc_examples'][0]}")
