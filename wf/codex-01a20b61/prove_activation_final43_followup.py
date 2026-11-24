"""Bind final reviewed-cause repair, TLS43 context, IMAGE pin and owned source inputs."""

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tomllib

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-activation-pipeline-01a20b61"
O = C / ".cache/integration/p6-activation-pipeline-01a20b61/final43-followup-repair-v1"
HEAD = "aec3baa6f682ceed973ca8728cbe8caf029dc8af"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    if args.repo.resolve() != W.resolve() or args.head != HEAD:
        raise RuntimeError("This proof names only the owned final43 repair")
    def git(*args):
        return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True,
                              env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout
    if git("rev-parse", "HEAD").decode().strip() != HEAD:
        raise RuntimeError("HEAD moved")
    source = json.loads((O / "working-source-inventory.json").read_bytes())
    allowed = set(source["files"]) | {"docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"}
    changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    untracked = set(git("ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")) - {""}
    if not (changed | untracked).issubset(allowed) or len(source["files"]) != 44:
        raise RuntimeError("Changes outside exact43 plus one released relay row")
    for path, digest in source["files"].items():
        raw = (W / path).read_bytes()
        if sha(raw) != digest:
            raise RuntimeError("Final source moved: " + path)
        if path.endswith(".py"):
            ast.parse(raw, filename=path)
    static = json.loads((O / "static/result.json").read_bytes())
    if static["results"] != {"ruff": 0, "format": 0, "mypy": 0} or static["python_files"] != 40:
        raise RuntimeError("Actual strict static40 must be GREEN")
    kernel = source["files"]["deploy/router/supervisor.py"]
    image = (W / "deploy/router/supervisor_image.py").read_bytes()
    relay_path = "tests/unit/deploy/test_brain_clock_daemon_relay.py"
    relay = (W / relay_path).read_bytes()
    if b'KERNEL_SHA: Final = "' + kernel.encode() + b'"' not in image:
        raise RuntimeError("Real IMAGE kernel pin differs")
    old_relay = git("show", HEAD + ":" + relay_path)
    match = re.search(rb'^_KERNEL_SHA = "([0-9a-f]{64})"$', old_relay, re.M)
    if match is None or relay.replace(kernel.encode(), match[1], 1) != old_relay:
        raise RuntimeError("Released relay ONE-row scope exceeded")
    if image.count(b'mode = 0o555 if name == "brain_account_homes.py" else 0o644') != 1:
        raise RuntimeError("Prior accepted IMAGE mode fix lost")
    rows = tomllib.loads((W / "src/trader_safebox/data/MANIFEST.toml").read_text())["file"]
    for row in rows:
        name = row["path"]
        if Path(name).name.startswith("bootstrap") and name.endswith(".toml"):
            raise RuntimeError("Protected configuration must not be read")
        if sha((W / name).read_bytes()) != row["sha256"]:
            raise RuntimeError("Manifest differs: " + name)
    archives = {
        "DIAG-P6-ACT-43-35E-B": "bfece9ab6e265a6cd23b03a3bc67fe32c23e240d17361f28374c707a14ea2e07",
        "DIAG-P6-ACT-TLS-FOLLOWUP-B": "d4bc8fd1e8262cd781767d2068ba73fe740c62608256143e4c27411b2e2451db",
        "DIAG-P6-ACTIVATION-F7E-B": "a4918c6e082a1277f820df0922d8e51ca4e4240b05ee0ac1e058d0314197b9a8",
        "DIAG-P6-ACT-CLEANUP-339-B": "ff36b74384c7e0c463e0a9fe9a5b12f83d0d11bece206361582f1a66e65ebeb5",
        "DIAG-P6-ACT-REVIEW-39B-B": "7b563bece53b03c3e896d596b3154f24b3162175260613c515b022cab04bee06",
        "DIAG-P6-ACT-REVIEW-CORR-B": "6d80d6464a0e1d9376ee8319389873db3cc21fd5126727607ba045d8b407f22e",
    }
    for label, digest in archives.items():
        path = C / ".cache/integration/run-logs/p6-activation-pipeline-01a20b61" / (label + ".zip")
        if sha(path.read_bytes()) != digest:
            raise RuntimeError("Preserve original causal evidence")
    result = {"status": "SOURCE43_PLUS_RELEASED_RELAY_READY_FOR_REVIEW_AND_LINUX",
              "before_head": HEAD, "files": source["files"], "static_python_files_green": 40,
              "manifest_rows_exact": len(rows), "mode0555_preserved": True,
              "tls_source_package_sha256": "3eeb50e757ca5c9d15b420752a67790ced5ee5212adbd82a84b21837ac8baf0f",
              "causal_archives": archives, "gate_adapter": "SEPARATE_OWNER_COHERENT_JOIN_REQUIRED",
              "native_qualification": "UNRUN", "phase_acceptance": "OPEN"}
    raw = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    output = O / "source-guard.json"
    if output.exists() and output.read_bytes() != raw:
        raise RuntimeError("Preserve original source proof")
    if not output.exists():
        output.write_bytes(raw)
    print(json.dumps({"status": result["status"], "sha256": sha(raw)}))


if __name__ == "__main__":
    main()
