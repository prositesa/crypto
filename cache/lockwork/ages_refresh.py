"""Ad hoc (not project code): refresh deps/release-ages.json after the D2 re-lock (2026-10-09).

Reads PEP 691 JSON from https://pypi.org/simple/<name>/ (index metadata only, ratified by the user as D1)
for every wheel of deps/lock-manifest.json that has no matching record yet, drops the records of wheels that
are no longer locked, and rewrites the rows in (name, version) order. Prints each request it makes.
Header fields (scope_status, provenance) are edited by hand afterwards.
"""
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
AGES = ROOT / "deps" / "release-ages.json"
MANIFEST = ROOT / "deps" / "lock-manifest.json"

manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
locked: dict[tuple[str, str], dict[str, str]] = {}
for items in manifest["locks"].values():
    for r in items:
        locked[(r["name"], r["version"])] = r

ages = json.loads(AGES.read_text(encoding="utf-8"))
have = {(w["name"], w["version"]): w for w in ages["wheels"]}

dropped = sorted(set(have) - set(locked))
need = sorted(k for k, r in locked.items() if k not in have or have[k]["sha256"] != r["sha256"])
print("dropped records:", dropped)
print("requests needed:", need)
if "--dry-run" in sys.argv:
    raise SystemExit(0)

started = datetime.now(timezone.utc)
rows = {k: v for k, v in have.items() if k in locked and v["sha256"] == locked[k]["sha256"]}
requests_made = 0
for key in need:
    r = locked[key]
    url = f"https://pypi.org/simple/{r['name']}/"
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.pypi.simple.v1+json"})
    with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
        data = json.loads(resp.read().decode("utf-8"))
    requests_made += 1
    match = [f for f in data["files"] if f["filename"] == r["wheel"]]
    if len(match) != 1:
        raise SystemExit(f"wheel not found in the simple index: {r['wheel']}")
    f = match[0]
    rows[key] = {
        "name": r["name"],
        "version": r["version"],
        "wheel": r["wheel"],
        "sha256": r["sha256"],
        "upload_time": f.get("upload-time"),
        "yanked": f.get("yanked", False),
        "index_sha256_matches_lock": f["hashes"].get("sha256") == r["sha256"],
    }
    print(url, "->", rows[key]["upload_time"], "yanked", rows[key]["yanked"], "hash ok", rows[key]["index_sha256_matches_lock"])
finished = datetime.now(timezone.utc)
ages["wheels"] = [rows[k] for k in sorted(rows)]
AGES.write_text(json.dumps(ages, indent=1) + "\n", encoding="utf-8", newline="\n")
print("requests:", requests_made, "rows:", len(ages["wheels"]))
print("window UTC:", started.strftime("%H:%M:%SZ"), "to", finished.strftime("%H:%M:%SZ"))
