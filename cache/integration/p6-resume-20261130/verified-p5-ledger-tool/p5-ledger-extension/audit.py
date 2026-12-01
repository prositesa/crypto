"""Read-only inventory of the closed P5 ledger's 5b matches for the current risk source."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import subprocess

REPO = Path("C:/Users/NSDAA/CRYPTO")
WT = REPO / ".claude/worktrees/p6-risk-human-waits-20261130"
GIT = ["git", "-c", "safe.directory=" + WT.as_posix(), "-C", str(WT)]
HEAD = "c3a1d8ec57f37c52013237b8f0169134298d4fa9"
PRODUCT = "e5298ce0fc3ca2a1e6ea387ade833e6d0fc02685"
PUBLICATION = "62d262d470a7387896c45f2132e5ab33a9e0123b"
LEDGER = "docs/evidence/phase-5/exit-evidence.json"
protected = re.compile(r"(?:^|/)bootstrap[^/]*\.toml$")
hex64 = re.compile(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")


def git(*args, data=None):
    return subprocess.run([*GIT, *args], input=data, capture_output=True, check=True).stdout


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def all_blob_ids(ref):
    rows = git("ls-tree", "-r", ref).decode().splitlines()
    result = {}
    for row in rows:
        meta, path = row.split("\t", 1)
        mode, kind, oid = meta.split()
        if kind == "blob" and not protected.search(path):
            result[path] = oid
    return result


def inventory():
    base = git("merge-base", HEAD, "origin/main").decode().strip()
    changed = set(git("diff", "--name-only", "--diff-filter=AMR", base, HEAD).decode().splitlines())
    dirty = set(git("diff", "--name-only", "--diff-filter=AMR", HEAD).decode().splitlines())
    changed -= {p for p in changed if protected.search(p)}
    dirty -= {p for p in dirty if protected.search(p)}
    subjects = changed | dirty
    base_blobs, product_blobs, head_blobs = map(all_blob_ids, (base, PRODUCT, HEAD))
    by_path = defaultdict(set)
    for row in git("log", "--raw", "--no-abbrev", "--format=", base + ".." + HEAD).decode().splitlines():
        if not row.startswith(":"):
            continue
        meta, _, path = row.partition("\t")
        if path in subjects:
            by_path[path].update(oid for oid in meta.split()[2:4] if set(oid) != {"0"})
    for path in subjects:
        for tree in (base_blobs, head_blobs):
            if path in tree:
                by_path[path].add(tree[path])
    ids = sorted({obj for members in by_path.values() for obj in members} | {product_blobs[p] for p in subjects if p in product_blobs})
    raw = git("cat-file", "--batch", data=("\n".join(ids) + "\n").encode())
    pos = 0
    digests = {}
    for oid in ids:
        end = raw.index(b"\n", pos)
        name, kind, size = raw[pos:end].decode().split()
        assert name == oid and kind == "blob"
        size = int(size)
        digests[oid] = sha(raw[end + 1:end + 1 + size])
        pos = end + size + 2
    head_sha = {p: digests[head_blobs[p]] for p in changed}
    next_sha = {p: digests[head_blobs[p]] for p in subjects if p in head_blobs}
    for path in dirty:
        raw = (WT / path).read_bytes()
        assert path.endswith(".py"), path
        next_sha[path] = sha(raw.replace(b"\r\n", b"\n"))
    ledger = git("show", HEAD + ":" + LEDGER)
    assert ledger == git("show", PUBLICATION + ":" + LEDGER)
    assert json.loads(ledger)["product_head"] == PRODUCT
    result = {}
    for label, current in [("frozen", head_sha), ("with_dirty", next_sha)]:
        stale = defaultdict(set)
        for path, digest in current.items():
            for oid in by_path[path]:
                previous = digests[oid]
                if previous != digest:
                    stale[previous].add(path)
        rows = {}
        for n, line in enumerate(ledger.decode().splitlines(), 1):
            for literal in hex64.findall(line):
                if literal in stale and literal not in current.values():
                    assert len(stale[literal]) == 1, (n, stale[literal])
                    path = next(iter(stale[literal]))
                    rows[n] = {"path": path, "digest": literal,
                               "matches_qualified_product": digests.get(product_blobs.get(path)) == literal}
        result[label] = rows
    return {"base": base, "frozen": HEAD, "changed_paths": len(changed),
            "dirty_paths": sorted(dirty), "rows": result}


if __name__ == "__main__":
    print(json.dumps(inventory(), indent=2))
