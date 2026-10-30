from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/core-startup-recovery"
result = json.loads((base / "official-arm-arch-934/result.json").read_text(encoding="utf-8"))
assert result["qualified"] and result["actual_official_execution_green"] and result["exit"] == 0
assert result["log_sha256"] == "00409737360a6203e6a53c8cb5a03f1d44896903d07c6aa7aea11890db44ecb2"
assert result["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 5}
assert result["external_source_before_after_held"] and result["official_summary_unchanged"]
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] += (
    " ACTUALARM93409/2017/ZIP18f1703c architectureB5PASS00409737/allsourceZIP2016pack/officialstrictGREEN/"
    "cleanuptrue/nativeaarch64Py3.14.8; externalcleanHEAD+allSHA bridgesunchangedunknownHEADmetadata/"
    "same417aqualificationmethod, currentindependentbatchreviewpending. NEXT officialARMchanged8 thenold22. "
    "Cachedriverfirst61488preflightloaderexit1(beforeSSH/native/pack) preservedarm-driver-loader-failure.json; "
    "fixonlyextractexactpinnedpreflightASTinsteadimportingCLI_dispatch, variant/source/gateheld; subsequentactualarch5GREEN."
)
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 native target frozen validation |"))
lines[at] += (
    " ACTUAL934ARMarchitecture5PASS00409737/strictGREEN/2016pack/cleanuptrue/externalall2017source+ZIPheld; "
    "knownheadunknownmetadata unchanged/sameexternalidentitybasis417a, batchreviewpending. NEXTchanged8+old22."
)
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] += " نجح فحص المصدر المعماري على الراوتر:٥حالات؛ يأتي فحص الاستعادة والتعارض والحالات المتأثرة."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): preserve strict native ARM architecture pass on Core recovery"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
