"""Immutable first-slice source/static/runtime receipt; no Source16 closure claim."""
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/issuer-source-v1"
HEAD = "4f0a2ad67845c909e186c7b7465f6aa985272a13"
BASE = "a4ab09c10644d54434e234ac699ab24e96ff8d07"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout


def main():
    guard = json.loads((O / "source-guard.json").read_bytes())
    files = {}
    for path, digest in guard["files"].items():
        raw = git("show", HEAD + ":" + path)
        if sha(raw) != digest:
            raise RuntimeError("source proof/Git byte mismatch: " + path)
        files["source/" + path] = raw
    patch = git("diff", "--binary", "--full-index", BASE, HEAD, "--", *guard["files"])
    (O / "actual8.full-index.patch").write_bytes(patch)
    diagnostic = C / ".cache/integration/diagnostics/DIAG-P6-DEFAULT-ISSUER-4F0-B"
    raw_archive = C / ".cache/integration/run-logs/p6-default-portal-ca-01a20b61/DIAG-P6-DEFAULT-ISSUER-4F0-B.zip"
    if sha(raw_archive.read_bytes()) != "68ee40857170f39155ce487fcd60b4d5d10628a280735a7e79f10d9ad6610617":
        raise RuntimeError("runtime archive changed")
    runtime = json.loads((diagnostic / "diagnostic.json").read_bytes())
    if runtime["head"] != HEAD or runtime["exit"] != 0:
        raise RuntimeError("terminal exact scoped runtime required")
    receipt = {"status": "SOURCE8_STATIC6_DIAG97_READY_REVIEW_OPEN_ROOT_TAIL_OPEN", "head": HEAD,
        "base": BASE, "source_guard_sha256": sha((O / "source-guard.json").read_bytes()),
        "source": guard["files"], "patch_sha256": sha(patch), "static_python6_green": True,
        "manifest342_exact": True, "diagnostic": {"passed": 97, "seconds": 31.73, "skips": 0,
        "deselections": 0, "archive_sha256": sha(raw_archive.read_bytes()), "frozen_removed": True},
        "native4": "FIXED_HELPER_REQUIRED_UNRUN_NOT_X86_PYTEST_CREDIT", "same_integrated_review": "OPEN",
        "remaining_Source16_tail8": "OPEN_OWNED", "whole_B_required_A": "OPEN", "actual_default_native": "OPEN",
        "production_budgets": "NONE_PENDING_MEASUREMENT", "phase_release_deploy": "OPEN"}
    path = O / "FIRST-SLICE-DELIVERY.json"
    if path.exists():
        raise RuntimeError("preserve immutable delivery")
    path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    for name in ("source-guard.json", "actual8.full-index.patch", "FIRST-SLICE-DELIVERY.json", "run-config.json",
                 "ruff.stdout.txt", "ruff.stderr.txt", "format.stdout.txt", "format.stderr.txt", "mypy.stdout.txt", "mypy.stderr.txt"):
        files["proof/" + name] = (O / name).read_bytes()
    files["runtime/archive-proof.json"] = (diagnostic / "archive-proof.json").read_bytes()
    archive = O / "SOURCE8-STATIC6-RECEIPT.zip"
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as target:
        for name, raw in sorted(files.items()):
            target.writestr(name, raw)
    with zipfile.ZipFile(archive) as saved:
        if saved.testzip() is not None or set(saved.namelist()) != set(files) or any(saved.read(name) != raw for name, raw in files.items()):
            raise RuntimeError("source archive byte/CRC verification failed")
    result = {"source_head": HEAD, "delivery_sha256": sha(path.read_bytes()), "archive": str(archive),
        "archive_sha256": sha(archive.read_bytes()), "byte_crc_members": len(files)}
    (O / "archive-receipt.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
