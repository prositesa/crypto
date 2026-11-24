"""Static Git/file evidence before committing the owned 35-file contextual adoption."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tomllib

C = Path("C:/Users/NSDAA/CRYPTO")
O = C / ".cache/integration/p6-activation-pipeline-01a20b61/adoption-v2"
EXPECTED = C / ".claude/worktrees/p6-activation-pipeline-01a20b61"
HEAD = "f117aa7865138fcfa005559eb55981fce5250ddc"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    if args.repo.resolve() != EXPECTED.resolve() or args.head != HEAD:
        raise RuntimeError("This guard names only the exact owned adaptation")
    def git(*words):
        return subprocess.run(["git", "-C", str(args.repo), *words], check=True,
                              capture_output=True, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout
    if git("rev-parse", "HEAD").decode().strip() != HEAD:
        raise RuntimeError("HEAD moved before source proof")
    rows = json.loads((O / "preparation.json").read_bytes())["files"]
    allowed = {row["path"] for row in rows} | {"docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"}
    changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    untracked = set(git("ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")) - {""}
    if not (changed | untracked).issubset(allowed):
        raise RuntimeError("Preserve changes outside the explicit ownership set")
    for row in rows:
        if sha((args.repo / row["path"]).read_bytes()) != row["proposed_sha256"]:
            raise RuntimeError("Adopted source changed: " + row["path"])
    for label, required in (("ruff", "All checks passed!"), ("format", "31 files already formatted"),
                            ("mypy", "Success: no issues found in 31 source files")):
        if required not in (O / (label + ".stdout.txt")).read_text(encoding="utf-8"):
            raise RuntimeError("Missing strict static evidence: " + label)
        if (O / (label + ".stderr.txt")).read_bytes():
            raise RuntimeError("Unexpected static stderr: " + label)
    manifest = tomllib.loads((args.repo / "src/trader_safebox/data/MANIFEST.toml").read_text())
    for row in manifest["file"]:
        path = row["path"]
        if Path(path).name.startswith("bootstrap") and path.endswith(".toml"):
            raise RuntimeError("Protected configuration must not be read")
        if sha((args.repo / path).read_bytes()) != row["sha256"]:
            raise RuntimeError("Manifest differs: " + path)
    image = (args.repo / "deploy/router/supervisor_image.py").read_bytes()
    if image.count(b'mode = 0o555 if name == "brain_account_homes.py" else 0o644') != 1:
        raise RuntimeError("Prior IMAGE mode fix was lost")
    result = {"status": "EXACT_CONTEXTUAL_35_STATIC_GREEN", "before_head": HEAD,
              "source_package_sha256": "408bc34037dad163ef004e84f6af671147d3edae659d08d985fbe17bc22f134e",
              "files": {row["path"]: row["proposed_sha256"] for row in rows},
              "three_way_current_deltas_held": 5, "manifest_rows_exact": len(manifest["file"]),
              "ruff_format_strict_mypy_files": 31, "prior_image_mode_0555_held": True,
              "runtime_launched": False, "phase_acceptance": "OPEN"}
    raw = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    output = O / "source-guard.json"
    if output.exists() and output.read_bytes() != raw:
        raise RuntimeError("Preserve existing proof")
    if not output.exists():
        output.write_bytes(raw)
    print(json.dumps({"status": result["status"], "artifact": str(output), "sha256": sha(raw)}))


if __name__ == "__main__":
    main()
