"""Prepare the exact 35-file source proposal on current Git bytes, without checkout edits."""

import hashlib
import json
import os
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-activation-pipeline-01a20b61"
D = C / ".cache/p7-claude-provider/continuation-20261124/activation-pipeline-source"
O = C / ".cache/integration/p6-activation-pipeline-01a20b61/adoption-v2"
HEAD = "f117aa7865138fcfa005559eb55981fce5250ddc"
ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True,
                          capture_output=True, env=ENV).stdout


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    if git("rev-parse", "HEAD").decode().strip() != HEAD:
        raise RuntimeError("Require the exact clean claimed branch")
    if git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"):
        raise RuntimeError("Preserve existing checkout edits")
    if O.exists():
        raise RuntimeError("Preserve prior adoption proposal")
    raw = (D / "source-package.json").read_bytes()
    if sha(raw) != "408bc34037dad163ef004e84f6af671147d3edae659d08d985fbe17bc22f134e":
        raise RuntimeError("Source package changed")
    package = json.loads(raw)
    if sha((D / package["patch"]).read_bytes()) != package["patch_sha256"]:
        raise RuntimeError("Patch changed")
    targets = {}
    for row in package["paths"]:
        matches = [item.read_bytes() for prefix in ("source", "candidate")
                   if (item := D / prefix / row["path"]).is_file()
                   and sha(item.read_bytes()) == row["target_sha256"]]
        if not matches or any(item != matches[0] for item in matches):
            raise RuntimeError("No exact declared candidate: " + row["path"])
        targets[row["path"]] = matches[0]
    O.mkdir(parents=True)
    results = []
    for row in package["paths"]:
        path = row["path"]
        if "bootstrap" in Path(path).name and Path(path).suffix == ".toml":
            raise RuntimeError("Protected configuration path refused")
        target = targets[path]
        if sha(target) != row["target_sha256"]:
            raise RuntimeError("Candidate bytes changed: " + path)
        if row["new_file"]:
            check = subprocess.run(["git", "-C", str(W), "cat-file", "-e", HEAD + ":" + path],
                                   capture_output=True, env=ENV)
            if check.returncode != 128:
                raise RuntimeError("New source path already exists or inspection refused: " + path)
            before, base, merged, status = b"", b"", target, "NEW_EXACT"
        else:
            before = git("show", HEAD + ":" + path)
            base = git("show", package["base"] + ":" + path)
            if sha(base) != row["base_sha256"]:
                raise RuntimeError("Base object differs: " + path)
            if before == base:
                merged, status = target, "EXACT_INCOMING_ON_UNCHANGED_BASE"
            else:
                scratch = O / "merge-inputs" / path
                scratch.parent.mkdir(parents=True, exist_ok=True)
                names = []
                for name, data in (("current", before), ("base", base), ("incoming", target)):
                    item = scratch.with_name(scratch.name + "." + name)
                    item.write_bytes(data)
                    names.append(str(item))
                result = subprocess.run(["git", "merge-file", "--stdout", "--diff3",
                                         "-L", "current", "-L", "base", "-L", "incoming", *names],
                                        capture_output=True, env=ENV)
                if result.returncode not in (0, 1):
                    raise RuntimeError("Merge-file refused: " + path)
                merged = result.stdout
                status = "CONFLICT_REQUIRES_CONTEXTUAL_RESOLUTION" if result.returncode else "EXACT_THREE_WAY_UNION"
        output = O / "source" / path
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(merged)
        results.append({"path": path, "before_sha256": sha(before), "base_sha256": sha(base),
                        "incoming_sha256": sha(target), "proposed_sha256": sha(merged), "status": status})
    record = {"status": "PREPARED_CACHE_ONLY", "head": HEAD, "source_package": sha(raw),
              "files": results, "runtime_launched": False, "checkout_modified": False}
    (O / "preparation.json").write_bytes((json.dumps(record, indent=2) + "\n").encode())
    print(json.dumps({"status": record["status"], "files": len(results),
                      "conflicts": [r["path"] for r in results if r["status"].startswith("CONFLICT")],
                      "contextual": [r["path"] for r in results if r["status"] == "EXACT_THREE_WAY_UNION"]}))


if __name__ == "__main__":
    main()
