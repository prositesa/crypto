"""Throwaway (not part of the tree): read the upload times of the NEW Linux wheel files of the locks.

Approved by the user on 2026-10-15 (Linux port decision D1/D2: "reading package upload times from
the official PyPI JSON index; lock cooldown reference moved to the read date, every version held").
One PEP 691 JSON request per project that has a wheel file without a record in
deps/release-ages.json; records of files that are still locked are kept; records of files that left
the locks are dropped. Run from the project root: C:/Python314/python.exe -I .cache/linux-l1/ages_linux.py
"""

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AGES = ROOT / "deps" / "release-ages.json"
MANIFEST = ROOT / "deps" / "lock-manifest.json"
ACCEPT = "application/vnd.pypi.simple.v1+json"
READ_ON = "2026-10-15"


def main() -> int:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    ages = json.loads(AGES.read_text(encoding="utf-8"))
    wanted: dict[str, dict[str, str]] = {}
    for rows in manifest["locks"].values():
        for row in rows:
            for wheel in row["wheels"]:
                wanted[wheel["sha256"]] = {
                    "name": row["name"], "version": row["version"],
                    "wheel": wheel["wheel"], "arch": wheel["arch"],
                }
    old = {record["sha256"]: record for record in ages["wheels"]}
    missing = {sha: w for sha, w in wanted.items() if sha not in old}
    projects = sorted({w["name"] for w in missing.values()})
    print(f"{len(wanted)} wheel files locked, {len(missing)} without a record, "
          f"{len(projects)} projects to read: {projects}")
    found: dict[str, dict[str, object]] = {}
    requests = 0
    for project in projects:
        request = urllib.request.Request(
            f"https://pypi.org/simple/{project}/", headers={"Accept": ACCEPT}
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            index = json.loads(response.read().decode("utf-8"))
        requests += 1
        by_name = {item["filename"]: item for item in index["files"]}
        for sha, wheel in missing.items():
            if wheel["name"] != project:
                continue
            item = by_name.get(wheel["wheel"])
            if item is None:
                print(f"NOT IN INDEX: {wheel['wheel']}", file=sys.stderr)
                return 1
            found[sha] = {
                "name": wheel["name"], "version": wheel["version"], "wheel": wheel["wheel"],
                "sha256": sha, "upload_time": item.get("upload-time"),
                "yanked": bool(item.get("yanked", False)),
                "index_sha256_matches_lock": item.get("hashes", {}).get("sha256") == sha,
            }
    records = []
    for sha, wheel in wanted.items():
        record = dict(old[sha]) if sha in old else dict(found[sha])
        if record["wheel"] != wheel["wheel"]:
            print(f"FILE NAME DIFFERS for {sha}: {record['wheel']} vs {wheel['wheel']}", file=sys.stderr)
            return 1
        records.append(record)
    records.sort(key=lambda r: (r["name"], r["version"], r["wheel"]))
    dropped = sorted(r["wheel"] for sha, r in old.items() if sha not in wanted)
    print(f"{requests} index requests; {len(found)} new records; {len(dropped)} dropped: {dropped}")
    latest = max(r["upload_time"] for r in records)
    print(f"youngest locked file uploaded {latest}")
    ages["read_on"] = READ_ON
    ages["provenance"] += (
        f" Read 3 (2026-10-15, the Linux re-lock of task L1, decision D1/D2 of the Linux port): "
        f"{requests} requests with urllib, one per project with a Linux wheel file that had no record "
        f"(.cache/linux-l1/ages_linux.py, a throwaway script not part of the tree), for {len(found)} "
        f"manylinux wheel files (x86_64 and aarch64); the {len(dropped)} records of the Windows "
        "wheels, pywin32, colorama and the PySide6 family were dropped; the records of the pure wheels "
        "(the same files on every platform) are those of reads 1 and 2. One record per wheel file."
    )
    ages["scope_status"] += (
        " Read 3 (2026-10-15) was approved by the user in advance: Linux port decision D1/D2 "
        "(readme-answers 'Linux port decisions D1-D5'): reading package upload times from the "
        "official PyPI JSON index, the cooldown reference moved to the read date, every version held."
    )
    ages["wheels"] = records
    AGES.write_text(json.dumps(ages, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
