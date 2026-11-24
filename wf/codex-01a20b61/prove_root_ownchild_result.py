"""Exact16 Linux receipt; disjoint IMAGE-hook WIP stays outside docs successor."""
import argparse
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/root-own-child-v1"
HEAD = "42bf4a8c4236a6dded5782b64e77f9368805ce5c"
LABEL = "DIAG-P6-PORTAL-OWNCHILD-42B-B"
SHA = "5ea852640549679282f994b9d2ca475abfacc9c508e3bfc532b33664c145fa9b"
PASSED = 16


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    if args.repo.resolve() != W.resolve() or args.head != HEAD:
        raise RuntimeError("exact own-child receipt source required")
    def git(*args):
        return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout
    guard = json.loads((O / "source-guard.json").read_bytes())
    changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    if git("rev-parse", "HEAD").decode().strip() != HEAD or changed != set(guard["held_uncommitted_wip"]) | {"docs/HANDOFF.md"}:
        raise RuntimeError("only exact docs result and retained four WIP allowed")
    if git("ls-files", "--others", "--exclude-standard", "-z"):
        raise RuntimeError("preserve untracked inputs")
    for path, digest in {**guard["source"], **guard["held_uncommitted_wip"]}.items():
        if hashlib.sha256((W / path).read_bytes()).hexdigest() != digest:
            raise RuntimeError("tested source/WIP bytes changed: " + path)
    archive = C / ".cache/integration/run-logs/p6-default-portal-ca-01a20b61" / (LABEL + ".zip")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA:
        raise RuntimeError("immutable archive hash changed")
    with zipfile.ZipFile(archive) as saved:
        if saved.testzip() is not None or len(saved.namelist()) != 6:
            raise RuntimeError("archive CRC/count refused")
        summary = json.loads(saved.read("linux-gate/run-0001/summary.json"))
        report = summary["steps"]["pytest-B"]["report"]
        if report["outcomes"] != {"passed": PASSED} or report["deselected"] or report["skips"] or report["failures"]:
            raise RuntimeError("exact selected receipt refused")
    if (C / ".cache/integration/frozen" / LABEL).exists():
        raise RuntimeError("owned frozen cleanup not complete")
    print(f"Exact{HEAD[:8]} Linux{PASSED}, byteCRC6, clean frozen removed; {len(guard['held_uncommitted_wip'])} WIP files retained")


if __name__ == "__main__":
    main()
