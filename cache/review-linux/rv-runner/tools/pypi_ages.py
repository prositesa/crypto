"""Re-read the PyPI JSON metadata of the compiled pins and compare upload times and hashes with
deps/release-ages.json (review of L1; approved read D2 of the Linux port plan)."""
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

root, out = Path(sys.argv[1]), Path(sys.argv[2])
manifest = json.loads((root / "deps/lock-manifest.json").read_text("utf-8"))
ages = {r["wheel"]: r for r in json.loads((root / "deps/release-ages.json").read_text("utf-8"))["wheels"]}
pins = {}
for rows in manifest["locks"].values():
    for row in rows:
        if any(w["arch"] != "any" for w in row["wheels"]):
            pins[(row["name"], row["version"])] = {w["wheel"]: w["sha256"] for w in row["wheels"]}
cutoff = datetime(2026, 10, 12, tzinfo=timezone.utc)
problems = 0
for (name, version), wheels in sorted(pins.items()):
    url = f"https://pypi.org/pypi/{name}/{version}/json"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=60) as r:
        data = json.loads(r.read().decode("utf-8"))
    (out / f"{name}-{version}.json").write_text(json.dumps(data["urls"], indent=1), encoding="utf-8")
    files = {u["filename"]: u for u in data["urls"]}
    for wheel, sha in sorted(wheels.items()):
        u = files.get(wheel)
        rec = ages.get(wheel, {})
        if u is None:
            print(f"MISSING on PyPI: {wheel}"); problems += 1; continue
        up = u["upload_time_iso_8601"]
        ok_sha = u["digests"]["sha256"] == sha == rec.get("sha256")
        same_time = rec.get("upload_time", "")[:19] == up[:19]
        before = datetime.fromisoformat(up.replace("Z", "+00:00")) < cutoff
        flag = "" if ok_sha and same_time and before and not u.get("yanked") else "  <-- PROBLEM"
        problems += bool(flag)
        print(f"{wheel}: pypi {up} ledger {rec.get('upload_time')} sha_ok={ok_sha} yanked={u.get('yanked')}{flag}")
print("problems:", problems)
