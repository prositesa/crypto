from pathlib import Path
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/core-startup-recovery"
result = json.loads((base / "official-arm-changed-934/result.json").read_text(encoding="utf-8"))
assert result["qualified"] and result["exit"] == 0
assert result["log_sha256"] == "5fd796d8ff1bb471eae835ca1896de2b28967e908ffb5404b9a2ede7cb2e0c85"
assert result["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 8}
assert result["external_source_before_after_held"] and result["summary"]["router"]["removed"]
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] += (
    " ACTUALARMchanged8PASS5fd796d8 on93409/2017/ZIP18f1703c: IR15seven(original7FAILb08f)+failedTEMP1"
    "(original1FAIL1PASS35f0) nowstrictGREEN/noother/cleanuptrue/sourceZIPimageheld/externalHEADmetadata proof. "
    "No nativeNOREPLACE successreplay. Boundedscopeonly/IR15integrationstillOPEN pendingactualoldfactory22+"
    "SAMEbatchdisposition; currentindependentreviewerreadingraw+expectedpacks. NEXTofficialARMold22 only."
)
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 IR15 actual Core startup orphan recovery |"))
lines[at] += " ACTUALARM934newIR15sevenPASS within8PASS5fd796d8 strictGREEN/sourceheld; oldaffected22pending, wholeIR15integrationOPEN."
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 Core private temporary collision |"))
lines[at] += " ACTUALARM934failedTEMP1PASS within8PASS5fd796d8; directNoReplace1 priorPASSretained/no replay, finalbatchdispositionpending."
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 native target frozen validation |"))
lines[at] += " ACTUALARM934changed8PASS5fd796d8/strictGREEN/cleanuptrue/all2017+ZIPheld; old22pending. No Root/Core1001/P0 acceptance."
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] += " نجحت شواهد الإصلاح الثمانية على الراوتر؛ بقي٢٢حالة متأثرة ومراجعتها قبل اعتماد إصلاح الاستعادة كاملًا."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): preserve native ARM restart and private temporary repair pass"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
