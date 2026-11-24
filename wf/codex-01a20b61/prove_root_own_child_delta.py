"""Guard a disjoint pure Root-owner delta while keeping IMAGE-hook WIP byte-held."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/root-own-child-v1"
HEAD = "7aa614678b501cc1e4ff7845bacd6f3a6c5665b2"
FILES = ("deploy/router/portal_tls.py", "tests/unit/deploy/test_portal_tls.py")
WIP = ("deploy/router/supervisor_image.py", "deploy/router/Dockerfile", "scripts/deploy/build_image_context.py", "tests/unit/deploy/test_image_context.py")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    if args.repo.resolve() != W.resolve() or args.head != HEAD:
        raise RuntimeError("exact own-child delta head required")
    def git(*args):
        return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout
    if git("rev-parse", "HEAD").decode().strip() != HEAD or git("ls-files", "--others", "--exclude-standard", "-z"):
        raise RuntimeError("own-child source HEAD/untracked context changed")
    changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    if changed - set(FILES) - set(WIP) - {"docs/HANDOFF.md"}:
        raise RuntimeError("other-owner/unleased input changed")
    if hashlib.sha256((W / "deploy/router/supervisor.py").read_bytes()).hexdigest() != "da03a2552c1423131cc5c983b9c3965e68202e2d11a859edadaac2be51b1970d":
        raise RuntimeError("Root-owned Kernel was modified here")
    O.mkdir(exist_ok=True)
    wip = {path: hashlib.sha256((W / path).read_bytes()).hexdigest() for path in WIP}
    results = {}
    for name, command in (
        ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", *FILES]),
        ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", *FILES]),
        ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", *FILES]),
    ):
        done = subprocess.run(command, cwd=W, capture_output=True, timeout=300)
        (O / (name + ".stdout.txt")).write_bytes(done.stdout)
        (O / (name + ".stderr.txt")).write_bytes(done.stderr)
        results[name] = done.returncode
        if done.returncode:
            print(done.stdout.decode(errors="replace"))
            raise RuntimeError("own-child delta static refused; no commit")
    if wip != {path: hashlib.sha256((W / path).read_bytes()).hexdigest() for path in WIP}:
        raise RuntimeError("retain IMAGE-hook WIP bytes")
    (O / "source-guard.json").write_text(json.dumps({"before_head": HEAD,
        "source": {path: hashlib.sha256((W / path).read_bytes()).hexdigest() for path in FILES},
        "static2": results, "held_uncommitted_wip": wip, "kernel_owner": "ROOT_TEMPORARILY",
        "ordinary_UID1000_own_child_only": True, "native_Root": "UNRUN", "runtime": "UNRUN",
        "phase_acceptance": "OPEN"}, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "OWN_CHILD_DELTA_STATIC2_GREEN_WIP_HELD", "results": results}))


if __name__ == "__main__":
    main()
