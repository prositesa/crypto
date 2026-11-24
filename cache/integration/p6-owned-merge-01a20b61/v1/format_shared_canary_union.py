"""Normalize only proposal indentation wrapping, preserving its complete reviewed AST."""

import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-phase-join-01a20b61"
PARENT = CANON / ".cache/integration/p6-phase-join-01a20b61/v1/canary/shared-boundary"
OLD = PARENT / "proposal-v1"
OUT = PARENT / "proposal-v2-format"
if OUT.exists():
    raise RuntimeError("Preserve existing formatting successor")
manifest = json.loads((OLD / "PROPOSAL.json").read_text(encoding="utf-8"))
OUT.mkdir()
for path, row in manifest["rows"].items():
    content = (OLD / "candidate" / path).read_bytes()
    if hashlib.sha256(content).hexdigest() != row["candidate_sha256"]:
        raise RuntimeError("Original cache proposal moved")
    target = OUT / "candidate" / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
path = "src/trader/sys/service/app.py"
target = OUT / "candidate" / path
before = target.read_bytes()
run = subprocess.run([str(CANON / ".venv/Scripts/ruff.exe"), "format", "--no-cache", "--config", str(REPO / "pyproject.toml"), str(target)], check=True, capture_output=True, timeout=60)
(OUT / "format.stdout.txt").write_bytes(run.stdout)
(OUT / "format.stderr.txt").write_bytes(run.stderr)
after = target.read_bytes()
if ast.dump(ast.parse(before), include_attributes=False) != ast.dump(ast.parse(after), include_attributes=False):
    raise RuntimeError("Formatting changed proposal semantics")
row = manifest["rows"][path]
row["prior_candidate_sha256"] = row["candidate_sha256"]
row["candidate_sha256"] = hashlib.sha256(after).hexdigest()
for number, label in ((2, "producer"), (3, "canary")):
    for name, metadata in manifest["rows"].items():
        original = (PARENT / "stages" / str(number) / name).read_text(encoding="utf-8")
        candidate = (OUT / "candidate" / name).read_text(encoding="utf-8")
        patch = "".join(difflib.unified_diff(original.splitlines(True), candidate.splitlines(True), fromfile="a/" + name, tofile="b/" + name)).encode()
        destination = OUT / "patches" / label / (name.replace("/", "__") + ".patch")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(patch)
        metadata["patches"][label] = {"sha256": hashlib.sha256(patch).hexdigest(), "bytes": len(patch)}
checks = []
for operation in ("check", "format"):
    argv = [str(CANON / ".venv/Scripts/ruff.exe"), operation, "--no-cache", "--stdin-filename", path, "-"]
    if operation == "format":
        argv.insert(2, "--check")
    run = subprocess.run(argv, cwd=REPO, input=after, capture_output=True, timeout=60)
    (OUT / ("ruff-" + operation + ".stdout.txt")).write_bytes(run.stdout)
    (OUT / ("ruff-" + operation + ".stderr.txt")).write_bytes(run.stderr)
    checks.append({"name": "ruff-app-" + operation, "exit": run.returncode})
if any(check["exit"] for check in checks):
    raise RuntimeError("Formatted proposal still fails static style; source remains unmodified")
manifest["status"] = "CACHE_ONLY_FORMAT_SUCCESSOR_ROOT_SOURCE_DECISION_PENDING"
manifest["prior_proposal_sha256"] = hashlib.sha256((OLD / "PROPOSAL.json").read_bytes()).hexdigest()
manifest["formatting"] = {"whole_proposal_ast_equal": True, "changed_file": path, "checks": checks, "prior_static": "v1 strictMypy3 GREEN; Runtime/test Ruff+format GREEN. v1 app only3 line-length/format failures caused by new indentation; normalized same AST here. Actual adopted source still needs current check.", "source_resolution_applied": False}
(OUT / "PROPOSAL.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
print(json.dumps({"proposal_sha256": hashlib.sha256((OUT / "PROPOSAL.json").read_bytes()).hexdigest(), "app_sha256": row["candidate_sha256"], "checks": checks, "whole_ast_same": True}))
