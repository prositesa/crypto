"""Ad hoc (not project code): read PEP 691 upload times of the exact locked wheels from the PyPI simple index."""
import json, sys, urllib.request
from pathlib import Path

manifest = json.loads(Path("deps/lock-manifest.json").read_text(encoding="utf-8"))
rows = {}
for lock, items in manifest["locks"].items():
    for r in items:
        rows[(r["name"], r["version"])] = r
out = []
for (name, version), r in sorted(rows.items()):
    req = urllib.request.Request(f"https://pypi.org/simple/{name}/", headers={"Accept": "application/vnd.pypi.simple.v1+json"})
    with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
        data = json.loads(resp.read().decode("utf-8"))
    match = [f for f in data["files"] if f["filename"] == r["wheel"]]
    if len(match) != 1:
        out.append({**r, "upload_time": None, "note": "wheel not found in simple index"})
        continue
    f = match[0]
    ok_hash = f["hashes"].get("sha256") == r["sha256"]
    out.append({**r, "upload_time": f.get("upload-time"), "yanked": f.get("yanked", False), "index_sha256_matches_lock": ok_hash})
Path(".cache/lockwork/ages.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(len(out), "rows")
