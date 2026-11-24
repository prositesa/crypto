"""Byte-freeze the four owned proposals and existing static evidence."""

import hashlib
import json
from pathlib import Path
import zipfile


ROOT = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p6-owned-merge-01a20b61/v1")
target = ROOT / "DELIVERY.json"
if target.exists():
    raise RuntimeError("Preserve existing delivery")
resolution = ROOT / "resolution-manifest.json"
static = json.loads((ROOT / "static-first/results.json").read_text(encoding="utf-8"))
if static["source_manifest_sha256"] != hashlib.sha256(resolution.read_bytes()).hexdigest() or any(row["exit"] for row in static["reports"]):
    raise RuntimeError("Mismatched or failed actual static evidence")
paths = [path for group in ("inputs", "resolved", "patches") for path in sorted((ROOT / group).rglob("*")) if path.is_file()]
paths += [path for path in sorted((ROOT / "static-first").glob("*")) if path.is_file()]
paths += [ROOT / "input-manifest.json", resolution]
census = {str(path.relative_to(ROOT)).replace("\\", "/"): {"bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for path in paths}
manifest = {"status": "CACHE_ONLY_FOUR_OWNED_RESOLUTIONS_STATIC_GREEN_INDEPENDENT_REVIEW_AND_RUNTIME_UNRUN", "owner": "Codex01a20b61 /root/p6_owned_merge_prepare", "files": census, "source_files": 4, "static": "Ruff check+format4 and strictMypy4 GREEN, VERSION2bef read-only context; no product imports/tests", "ancestry": "Actual criss-cross2/3 ancestor sets and effective merge-tree stage1 blobs retained. Original first-ancestor-only preparation refusal preserved in original workflow and input manifest; never used as a false source base.", "limits": "No tracked write, branch, merge, qualification, runtime, native, default/phase/release acceptance. Shared tripwire/docs conflicts are intentionally unprovided; all current P5 bytes held.", "adoption": "Apply exact per-side patches or byte-pinned resolved files only at matching current union context, independently review actual source delta and qualify all affected importers; choosing Portal whole-file results is justified by explicit diff/inventory, not an automatic side preference."}
target.write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
archive_path = ROOT / "p6-owned-merge-v1.zip"
with zipfile.ZipFile(archive_path, "x", compression=zipfile.ZIP_DEFLATED) as archive:
    for path in [*paths, target]:
        archive.writestr(str(path.relative_to(ROOT)).replace("\\", "/"), path.read_bytes())
with zipfile.ZipFile(archive_path) as archive:
    if archive.testzip() is not None or len(archive.namelist()) != len(paths) + 1:
        raise RuntimeError("Archive census/CRC failure")
    for path in [*paths, target]:
        if archive.read(str(path.relative_to(ROOT)).replace("\\", "/")) != path.read_bytes():
            raise RuntimeError("Archive byte mismatch")
proof = {"manifest_sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "archive_sha256": hashlib.sha256(archive_path.read_bytes()).hexdigest(), "archive_bytes": archive_path.stat().st_size, "archive_members": len(paths) + 1}
(ROOT / "delivery-proof.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof))
