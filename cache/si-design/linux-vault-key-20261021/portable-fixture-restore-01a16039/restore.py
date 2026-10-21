"""Reconstruct public test fixtures from pinned Git spans into a NEW cache folder.

Run from the enrolled checkout:
  python -I path/to/restore.py --repo . --out .cache/portable-fixture-recovery-new

No original file, Git ref, sync filter or network is changed. Existing outputs refuse.
"""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

COMMIT = "ac2fe0ddff76126edbc7b5b12fb41f0059292cdc"
RECIPE_SHA = "0db94689eb09fb0c9c17913670b3536c3bdc96a94ef56f84c06caeb85fdd9a43"
ORIGINS = {
    "tests/unit/vault/test_scrub.py",
    "tests/unit/config/test_export_and_scan.py",
    "tests/unit/config/test_secret_names_and_depth.py",
}
TARGETS = {
    group + "/source/tests/safebox/vault/" + name
    for group in ("secret-masker-v1", "keyintake-v1")
    for name in ("test_scrub.py", "test_secret_scan.py")
}
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    repo = args.repo.resolve(strict=True)
    output = args.out.resolve()
    if not output.is_relative_to(repo / ".cache"):
        raise ValueError("a new folder inside this checkout's cache is required")
    if output.exists() or output.is_symlink():
        raise FileExistsError("preserve existing recovery outputs")
    recipe_path = Path(__file__).with_name("recipe.json")
    recipe_raw = recipe_path.read_bytes()
    if sha(recipe_raw) != RECIPE_SHA:
        raise ValueError("recipe differs from the reviewed public reconstruction")
    recipe = json.loads(recipe_raw)
    if recipe["git_commit"] != COMMIT or set(recipe["origins"]) != ORIGINS or set(recipe["files"]) != TARGETS:
        raise ValueError("unexpected origin or reconstruction target")
    # Read only fixed tracked blobs; errors never print their contents.
    blobs = {}
    for origin in sorted(ORIGINS):
        done = subprocess.run(
            ["git", "-C", str(repo), "show", COMMIT + ":" + origin],
            capture_output=True, check=True, timeout=20,
        )
        raw = done.stdout
        pinned = recipe["origins"][origin]
        if len(raw) != pinned["bytes"] or sha(raw) != pinned["sha256"]:
            raise ValueError("tracked public origin differs from its pinned bytes")
        blobs[origin] = raw
    rebuilt = {}
    for target in sorted(TARGETS):
        row = recipe["files"][target]
        parts = []
        for operation in row["operations"]:
            if "copy" in operation:
                raw = blobs[operation["copy"]]
                low, high = operation["byte_start"], operation["byte_end"]
                if not (type(low) is type(high) is int and 0 <= low < high <= len(raw)):
                    raise ValueError("invalid tracked byte span")
                part = raw[low:high]
                if sha(part) != operation["span_sha256"]:
                    raise ValueError("tracked span hash mismatch")
                parts.append(part)
            else:
                # Literals in the hash-pinned recipe contain only new namespace
                # imports/module docstrings. No blocked material is reproduced.
                parts.append(operation["literal_utf8"].encode("utf-8"))
        raw = b"".join(parts)
        if len(raw) != row["bytes"] or sha(raw) != row["sha256"]:
            raise ValueError("reconstructed fixture differs from the exact candidate")
        rebuilt[target] = raw
    # All inputs and outputs verified before allocation. Never overwrite a file.
    output.mkdir(parents=False)
    for target, raw in rebuilt.items():
        path = output / target
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(raw)
    receipt = {
        "status": "EXACT_FOUR_PUBLIC_FIXTURES_RESTORED_TO_NEW_CACHE_ONLY",
        "commit": COMMIT, "recipe_sha256": RECIPE_SHA,
        "helper_sha256": sha(Path(__file__).read_bytes()),
        "files": {name: {"sha256": sha(raw), "bytes": len(raw)} for name, raw in rebuilt.items()},
        "tracked_or_existing_candidate_writes": False, "network": False,
        "filter_or_encoding_workaround": False,
        "normal_sync_mirror_verification": "pending root's normal sync/readback of this safe recipe/helper; generated fixture copies may remain filtered",
    }
    with (output / "receipt.json").open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
