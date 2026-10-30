from pathlib import Path
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/core-startup-recovery"
result = json.loads((base / "native-repair-934/P6-CORE-RECOVERY-ARCH-934-result.json").read_text(encoding="utf-8"))
assert result["qualified"] and result["exit"] == 0 and result["after"] == []
assert result["log_sha256"] == "0487f4124571f5601daaff55026324897a79dca94413cc7beb36b1804401d4ab"
assert result["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 5}
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] = lines[at].replace("X86architecture5 queued/all6legitimate gatesbusy.", "X86architecture5wasqueued/all6legitimategatesbusy; nowactualstrictB5PASS0487f412/sourceZIPimageheld.")
lines[at] += (
    " ACTUALx86architecture934/2017/ZIP18f B5PASS0487f412 afterqueue979s, Py3.14.8/imageb04held/0other. "
    "NEXT x86failed8same3selectors only; ARMold22alreadyRUNNING official. BarrierSOURCE3workerWIP excluded "
    "fromcommitted934 qualification; oldfixturesstillunapplieduntilactualcause."
)
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] += " نجحت أيضًا فحوص المعمارية الخمسة علىLinuxاللابتوب بعد انتهاء الطابور؛ يجري التحقق المتأثر على المنصتين."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): preserve native x86 architecture qualification after queue"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
