"""Use actual merge-tree stage1 blobs for criss-cross ancestry; preserve first refusal."""

import hashlib
import json
from pathlib import Path
import re
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
ROOT = CANON / ".cache/integration/p6-owned-merge-01a20b61/v1"
GROUPS = {
    "canary-version": {"ours": "ab10e9b20e18c95ef0544f9dfc33eb60fcac7001", "theirs": "2bef18ef11b2427c3e8e84553a976cd298f12029", "merge": "126edfa3be9769670245870d5d86a6d6a80c287b", "paths": ["src/trader/sys/service/brain_current_status.py", "src/trader/sys/service/brain_status_current.py"]},
    "portal-version": {"ours": "16732e66448214042d1fd4c8aad155b402985760", "theirs": "2bef18ef11b2427c3e8e84553a976cd298f12029", "merge": "6d7f575d2c190c9d265d989a021b855ef29a1c06", "paths": ["tests/architecture/rules/scope_portal.py", "tests/unit/dash/test_core.py"]},
}


def git(*args):
    return subprocess.run(["git", "-C", str(CANON), *args], check=True, capture_output=True, timeout=60).stdout


def write_exact(path, content):
    if path.exists():
        if path.read_bytes() != content:
            raise RuntimeError(f"Preserve previous different artifact: {path}")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


manifest = {"status": "CACHE_ONLY_INPUT_SNAPSHOT_NO_ADOPTION_RUNTIME_OR_REVIEW", "groups": {}, "held": ["tests/architecture/test_tripwires.py", "all P5 owned source", "tracked docs"], "windows_product_tests_run": False, "first_preparation_refusal": "prepare_inputs.py assumed one merge-base file; actual criss-cross first ancestor d9e4644 does not contain brain_current_status.py. No input/source writes occurred before refusal; original workflow retained. Use actual effective stage1 blobs below."}
for group, data in GROUPS.items():
    ancestors = git("merge-base", "--all", data["ours"], data["theirs"]).decode().splitlines()
    run = subprocess.run(["git", "-C", str(CANON), "merge-tree", "--write-tree", "--messages", data["ours"], data["theirs"]], capture_output=True, timeout=60)
    if run.returncode != 1 or run.stdout.decode().splitlines()[0] != data["merge"]:
        raise RuntimeError("Measured merge-tree identity/refusal changed")
    write_exact(ROOT / "inputs" / group / "merge-tree.stdout.txt", run.stdout)
    write_exact(ROOT / "inputs" / group / "merge-tree.stderr.txt", run.stderr)
    stages = {}
    for line in run.stdout.decode().splitlines():
        match = re.fullmatch(r"100644 ([0-9a-f]{40}) ([123])\t(.+)", line)
        if match:
            stages.setdefault(match[3], {})[match[2]] = match[1]
    rows = {}
    for path in data["paths"]:
        if set(stages[path]) != {"1", "2", "3"}:
            raise RuntimeError("Actual conflicting owned source lacks all three stages")
        rows[path] = {}
        for role in ("base", "ours", "theirs", "merge"):
            if role == "base":
                blob = stages[path]["1"]
                content = git("cat-file", "blob", blob)
                ref = "ACTUAL_MERGE_TREE_EFFECTIVE_STAGE1_BLOB"
            else:
                blob = git("rev-parse", f"{data[role]}:{path}").decode().strip()
                content = git("show", f"{data[role]}:{path}")
                ref = data[role]
                if role != "merge" and blob != stages[path]["2" if role == "ours" else "3"]:
                    raise RuntimeError("Actual merge stage differs from source head")
            destination = ROOT / "inputs" / group / role / path
            write_exact(destination, content)
            rows[path][role] = {"ref": ref, "blob": blob, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest(), "snapshot": str(destination.relative_to(ROOT)).replace("\\", "/")}
    manifest["groups"][group] = {"merge_base_commits": ancestors, "effective_base": "Actual recursive merge-tree stage1 blob per path", "ours": data["ours"], "theirs": data["theirs"], "merge_tree": data["merge"], "files": rows}
payload = (json.dumps(manifest, indent=2) + "\n").encode()
write_exact(ROOT / "input-manifest.json", payload)
print(json.dumps({"manifest": str(ROOT / "input-manifest.json"), "sha256": hashlib.sha256(payload).hexdigest(), "base_counts": {group: len(data["merge_base_commits"]) for group, data in manifest["groups"].items()}}))
