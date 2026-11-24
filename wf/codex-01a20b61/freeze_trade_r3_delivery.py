"""Freeze the reviewed cache-only Core public Trade patch and its one bootstrap hook."""

import difflib
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile


CANON = Path("C:/Users/NSDAA/CRYPTO")
PARENT = CANON / ".cache/integration/p6-core-trade-adapter-01a20b61"
ROOT = PARENT / "r3"
OUT = PARENT / "r3-delivery"
if OUT.exists():
    raise RuntimeError("Preserve an existing frozen delivery")
relative = "src/trader/sys/service/server.py"
source = ROOT / relative
source_sha = hashlib.sha256(source.read_bytes()).hexdigest()
if source_sha != "f50194f237cfd348a53f202ef786707b9041def2642abc506fef4acf98c5b30a":
    raise RuntimeError("Reviewed server changed")
review = ROOT / "independent-review.json"
review_sha = hashlib.sha256(review.read_bytes()).hexdigest()
if review_sha != "e2652be9ff6a71a59f0b0f37ed13e458ba48525a68380788ab915694b82b1058":
    raise RuntimeError("Review artifact changed")
static = json.loads((ROOT / "static-first/results.json").read_text(encoding="utf-8"))
if static["server_sha256"] != source_sha or any(row["exit"] for row in static["reports"]):
    raise RuntimeError("Actual static reports do not qualify the same cache bytes")
bootstrap_path = "src/trader/sys/service/execution_bootstrap.py"
bootstrap_base = subprocess.run(["git", "-C", str(CANON), "rev-parse", "577eb8aad^{commit}"], check=True, capture_output=True).stdout.decode().strip()
before = subprocess.run(["git", "-C", str(CANON), "show", f"{bootstrap_base}:{bootstrap_path}"], check=True, capture_output=True).stdout
anchor = "                    stats=bundle.market,\n"
if before.decode().count(anchor) != 1:
    raise RuntimeError("Actual released schema carrier has no unique existing HubParts stats argument")
after = before.decode().replace(anchor, anchor + "                    display_rest=bundle.market,\n", 1)
patch = "".join(difflib.unified_diff(before.decode().splitlines(True), after.splitlines(True), fromfile="a/" + bootstrap_path, tofile="b/" + bootstrap_path)).encode()
OUT.mkdir()
(OUT / "bootstrap-display-rest.patch").write_bytes(patch)
files = {
    relative: source,
    "server.patch": ROOT / "server.patch",
    "r3-inputs.json": ROOT / "inputs.json",
    "independent-review.json": review,
    "prior-r2-source.py": PARENT / "r2" / relative,
    "prior-r2-review.json": PARENT / "r2/independent-review.json",
    "bootstrap-display-rest.patch": OUT / "bootstrap-display-rest.patch",
}
for path in sorted((ROOT / "static-first").glob("*")):
    if path.is_file():
        files["static-first/" + path.name] = path
census = {name: {"bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for name, path in files.items()}
manifest = {
    "format": "phase6.core-public-trade-cache-delivery.v1",
    "grade": "CACHE_ONLY_SOURCE_REVIEWED_STATIC_GREEN_RUNTIME_UNRUN_P5_LEASE_PENDING",
    "server_base": "6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b",
    "server_sha256": source_sha,
    "server_patch_sha256": census["server.patch"]["sha256"],
    "review_sha256": review_sha,
    "source_findings": 0,
    "bootstrap_base": bootstrap_base,
    "bootstrap_before_sha256": hashlib.sha256(before).hexdigest(),
    "bootstrap_after_sha256": hashlib.sha256(after.encode()).hexdigest(),
    "bootstrap_scope": "ONE HubParts keyword display_rest=bundle.market adjacent to existing stats; no schema/P5 lifetime change. This new keyword is pending same integrated review at source adoption, not included in the server-only source review.",
    "dependencies": {"producer_manifest_sha256": "943ff761685c3752c7eae725c997c5e19c528095a9624d3fe20fa5232df9cabb", "portal_head": "16732e66448214042d1fd4c8aad155b402985760", "page_budget_head": "7199ce179dd07f99a7b2a889dd6ae715e57195c7"},
    "preservation": "Legacy details=False stream and Brain/private suffix held; selected data feed plus all-symbol DISPLAY/UNIVERSE feed, same real bounds and retirement.",
    "required_runtime": "Actual allowed native UID Core/socket/Hub producer/Portal TLS+pairing+SSE controls, unselected listing invalidation, scalar fitting/correlation, legacy wire, loss/cancel/borrow cleanup; direct tests preparing separately. No Linux/native/default/qualification/phase credit.",
    "files": census,
}
manifest_path = OUT / "MANIFEST.json"
manifest_path.write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
files["MANIFEST.json"] = manifest_path
destination = OUT / "core-public-trade-r3.zip"
with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as archive:
    for name, path in files.items():
        archive.writestr(name, path.read_bytes())
with zipfile.ZipFile(destination) as archive:
    if archive.testzip() is not None or set(archive.namelist()) != set(files):
        raise RuntimeError("Delivery archive census/CRC mismatch")
    for name, path in files.items():
        if archive.read(name) != path.read_bytes():
            raise RuntimeError("Delivery archive/source bytes moved")
proof = {"manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(), "archive_sha256": hashlib.sha256(destination.read_bytes()).hexdigest(), "archive_bytes": destination.stat().st_size, "archive_members": len(files), "status": manifest["grade"]}
(OUT / "delivery-proof.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
print(json.dumps(proof))
