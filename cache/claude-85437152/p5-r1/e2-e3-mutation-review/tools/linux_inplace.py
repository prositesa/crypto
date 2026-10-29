"""Apply one mutant IN PLACE in the worktree, run Linux leg B on given tests, restore byte-exact.

Usage: python -I linux_inplace.py <mutant-id> <log-path> <test paths...>
"""

import hashlib
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mutants  # noqa: E402

WT = Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_727bfb2f-74e-3")


def main() -> None:
    mid, log = sys.argv[1], Path(sys.argv[2])
    tests = sys.argv[3:]
    m = next(x for x in mutants.NAMED + mutants.OWN + mutants.ROUND2 + mutants.BASELINE
             if x["id"] == mid)
    rel = f"src/trader_domain/{m['file']}"
    target = WT / rel
    head = subprocess.run(["git", "-C", str(WT), "show", f"HEAD:{rel}"],
                          capture_output=True, check=True).stdout
    original = target.read_bytes()
    assert original == head, "worktree file differs from HEAD before mutation"
    text = original.decode("utf-8")
    assert text.count(m["old"]) == 1
    mutated = text.replace(m["old"], m["new"], 1).encode("utf-8")
    try:
        target.write_bytes(mutated)
        cmd = ["C:/Python314/python.exe", "-I", "scripts/linux_gate.py", "pytest", "--leg", "B",
               "--", *tests]
        done = subprocess.run(cmd, cwd=WT, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=3600)
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(f"# mutant {mid} sha256={hashlib.sha256(mutated).hexdigest()}\n# exit "
                       f"{done.returncode}\n" + done.stdout + done.stderr, encoding="utf-8")
        tail = [ln for ln in (done.stdout + done.stderr).splitlines() if ln.strip()][-6:]
        print(mid, "exit", done.returncode)
        print("\n".join(tail))
    finally:
        target.write_bytes(original)
        assert target.read_bytes() == head
        status = subprocess.run(["git", "-C", str(WT), "status", "--porcelain"],
                                capture_output=True, text=True).stdout
        print("restored byte-exact; git status lines:", len(status.splitlines()))


if __name__ == "__main__":
    main()
