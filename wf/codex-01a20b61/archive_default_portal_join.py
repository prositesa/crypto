"""Immutable byte-verified clean Source17 checkpoint for one integrated delta review."""
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/final-repair-v1"
HEAD = "7012e6137ef057a649a981dd97112153398c6283"
BASE = "a4ab09c10644d54434e234ac699ab24e96ff8d07"


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout


if git("rev-parse", "HEAD").decode().strip() != HEAD or git("status", "--porcelain"):
    raise RuntimeError("exact clean pushed Source17 checkpoint required")
if git("rev-parse", "refs/remotes/origin/codex/p6-default-portal-ca-01a20b61").decode().strip() != HEAD:
    raise RuntimeError("clean checkpoint not pushed")
guard_path = O / "source-guard.json"
guard = json.loads(guard_path.read_bytes())
payload = {}
for path, digest in guard["source"].items():
    raw = git("show", HEAD + ":" + path)
    if hashlib.sha256(raw).hexdigest() != digest or (W / path).read_bytes() != raw:
        raise RuntimeError("actual Git/worktree bytes differ: " + path)
    payload["source/" + path] = raw
patch_path = O / "SOURCE17.full-index.patch"
archive_path = O / "SOURCE17-STATIC14-RECEIPT.zip"
delivery_path = O / "SOURCE17-DELIVERY.json"
if any(path.exists() for path in (patch_path, archive_path, delivery_path)):
    raise RuntimeError("preserve immutable checkpoint delivery")
patch_path.write_bytes(git("diff", "--full-index", "--binary", BASE, HEAD, "--", *guard["source"]))
for name in ("source-guard.json", "causal-adoption.json", "final-pin-refresh.json", "ruff.stdout.txt", "ruff.stderr.txt", "format.stdout.txt", "format.stderr.txt", "mypy.stdout.txt", "mypy.stderr.txt"):
    payload["proof/" + name] = (O / name).read_bytes()
payload["proof/SOURCE17.full-index.patch"] = patch_path.read_bytes()
with zipfile.ZipFile(archive_path, "x", compression=zipfile.ZIP_DEFLATED) as archive:
    for name, raw in sorted(payload.items()):
        archive.writestr(name, raw)
with zipfile.ZipFile(archive_path) as archive:
    if archive.testzip() is not None or set(archive.namelist()) != set(payload):
        raise RuntimeError("source receipt CRC/count refused")
    if any(archive.read(name) != raw for name, raw in payload.items()):
        raise RuntimeError("source receipt bytes refused")
result = {"head": HEAD, "base": BASE, "branch": "codex/p6-default-portal-ca-01a20b61",
    "source17": guard["source"], "source_guard_sha256": hashlib.sha256(guard_path.read_bytes()).hexdigest(),
    "patch_sha256": hashlib.sha256(patch_path.read_bytes()).hexdigest(), "archive_sha256": hashlib.sha256(archive_path.read_bytes()).hexdigest(),
    "byte_CRC_members": len(payload), "static14": guard["static14"], "manifest_rows_exact": 342,
    "Kernel_SHA": guard["kernel_sha256"], "integrated_review": "OPEN_ACTUAL_JOIN",
    "expected_ordinary_controls": 32, "runtime": "UNRUN", "native_default": "OPEN", "production_budgets": None,
    "no_source_or_phase_acceptance": True}
delivery_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({key: value for key, value in result.items() if key not in {"source17"}}))
