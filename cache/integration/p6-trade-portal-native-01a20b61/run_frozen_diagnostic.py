"""Workflow-only guard around original qualify.py DIAG, which does not freeze."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

CANON = Path("C:/Users/NSDAA/CRYPTO")
QUALIFY = CANON / "_wf/claude-85437152/qualify.py"


def state_guard(actual, expected, owner):
    if actual["head"] != expected:
        raise RuntimeError("Wrong exact diagnostic source")
    if actual["status"] or actual["branch"] != "HEAD":
        raise RuntimeError("Diagnostic source must be clean and detached")
    if owner not in actual["lock"]:
        raise RuntimeError("Diagnostic source lacks its exact owned lock")


def self_test():
    positive = {"head": "a" * 40, "status": "", "branch": "HEAD", "lock": "declared-owner"}
    state_guard(positive, "a" * 40, "declared-owner")
    for change in ({"head": "b" * 40}, {"status": " M owned.py"}, {"branch": "carrier"}, {"lock": "foreign"}):
        try:
            state_guard({**positive, **change}, "a" * 40, "declared-owner")
        except RuntimeError:
            pass
        else:
            raise AssertionError("Unsafe source reached the qualifier boundary")
    print(json.dumps({"workflow_only": True, "product_imported": False, "controls": 5, "status": "GREEN"}))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--frozen", type=Path)
    parser.add_argument("--label")
    parser.add_argument("--head")
    parser.add_argument("--base")
    parser.add_argument("selectors", nargs="*")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if not all((args.frozen, args.label, args.head, args.base, args.selectors)):
        parser.error("frozen/label/head/base and exact test selectors required")
    frozen = args.frozen.resolve(strict=True)
    if frozen.parent != (CANON / ".cache/integration/frozen").resolve() or frozen.name != args.label or args.frozen.is_symlink() or args.frozen.is_junction():
        raise RuntimeError("Unexpected explicit owned frozen leaf")

    def git(*values):
        return subprocess.run(["git", "-C", str(frozen), *values], check=True, capture_output=True).stdout.decode().strip()

    if Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")).resolve() != (CANON / ".git").resolve():
        raise RuntimeError("Foreign repository")
    gitdir = Path(git("rev-parse", "--absolute-git-dir"))
    actual = {"head": git("rev-parse", "HEAD"), "status": git("status", "--porcelain"), "branch": git("rev-parse", "--abbrev-ref", "HEAD"), "lock": (gitdir / "locked").read_text()}
    state_guard(actual, args.head, "Codex01a20b61 owned " + args.label)
    if not args.label.startswith(("DIAG-P6-", "MUT-P6-")) or any(not name.startswith("tests/") or ".." in name.split("/") for name in args.selectors):
        raise RuntimeError("Unexpected diagnostic identity/selectors")
    argv = [sys.executable, "-I", str(QUALIFY), str(frozen), args.label, "--leg", "B", "--target", "x86", "--base", args.base, "--diagnostic", "--", *args.selectors]
    return subprocess.run(argv, cwd=CANON, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
