"""Capture only the four requested owned merge inputs; no tracked source writes."""

import hashlib
import json
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
ROOT = CANON / ".cache/integration/p6-owned-merge-01a20b61/v1"
GROUPS = {
    "canary-version": {
        "ours": "ab10e9b20e18c95ef0544f9dfc33eb60fcac7001",
        "theirs": "2bef18ef11b2427c3e8e84553a976cd298f12029",
        "merge": "126edfa3be9769670245870d5d86a6d6a80c287b",
        "paths": ["src/trader/sys/service/brain_current_status.py", "src/trader/sys/service/brain_status_current.py"],
    },
    "portal-version": {
        "ours": "16732e66448214042d1fd4c8aad155b402985760",
        "theirs": "2bef18ef11b2427c3e8e84553a976cd298f12029",
        "merge": "6d7f575d2c190c9d265d989a021b855ef29a1c06",
        "paths": ["tests/architecture/rules/scope_portal.py", "tests/unit/dash/test_core.py"],
    },
}


def git(*args):
    return subprocess.run(["git", "-C", str(CANON), *args], check=True, capture_output=True, timeout=60).stdout


manifest = {"status": "CACHE_ONLY_INPUT_SNAPSHOT_NO_ADOPTION_RUNTIME_OR_REVIEW", "groups": {}, "held": ["tests/architecture/test_tripwires.py", "all P5 owned source", "tracked docs"], "windows_product_tests_run": False}
for group, data in GROUPS.items():
    data["base"] = git("merge-base", data["ours"], data["theirs"]).decode().strip()
    rows = {}
    for path in data["paths"]:
        rows[path] = {}
        for role in ("base", "ours", "theirs", "merge"):
            content = git("show", f"{data[role]}:{path}")
            destination = ROOT / "inputs" / group / role / path
            if destination.exists():
                if destination.read_bytes() != content:
                    raise RuntimeError("Preserve previous different input")
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(content)
            rows[path][role] = {"ref": data[role], "blob": git("rev-parse", f"{data[role]}:{path}").decode().strip(), "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest(), "snapshot": str(destination.relative_to(ROOT)).replace("\\", "/")}
    manifest["groups"][group] = {"base": data["base"], "ours": data["ours"], "theirs": data["theirs"], "merge_tree": data["merge"], "files": rows}
target = ROOT / "input-manifest.json"
payload = (json.dumps(manifest, indent=2) + "\n").encode()
if target.exists() and target.read_bytes() != payload:
    raise RuntimeError("Preserve previous manifest")
target.write_bytes(payload)
print(json.dumps({"manifest": str(target), "sha256": hashlib.sha256(payload).hexdigest(), "bases": {group: data["base"] for group, data in GROUPS.items()}}))
