from pathlib import Path
import hashlib
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure"
ready = base / "account-custody-v1/clock-probe-root-first/failed-peer-diagnostic-owned-slots-v1/READY.json"
assert hashlib.sha256(ready.read_bytes()).hexdigest() == "4a00d0348bd6d9ca83952058074ada8e06b536137ec9e5e44f7e97b5faab9710"
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
for prefix in ("- **P6 integrated startup CURRENT CLAIM", "| P6 native peer CLOCK and Frozen boundary |"):
    at = next(i for i, line in enumerate(lines) if line.startswith(prefix))
    lines[at] += (
        " CLAIMRootCLOCKfailedpeerdiagnostic4a00/a3f7656 onpure934/2017/ZIP18f innerf6b3/testff3held: "
        "actualsameRoot0/defaultcaps/protectedcopies/closed__context__frame+errno captureonly, mandatoryoriginalselfmeasure/"
        "peerfork/reapheld; no exit/wrongUIDsuccessreplay. Reuses535owned-ID6slotresources/strictcasefoldabsence/"
        "no foreigntouch/inspect-rm beforehosthashes. Alwaysqualifiedfalse/phaseReadyfalse; exactcauseUNKNOWNuntilactualrun. "
        "Original919/a3dbUNRUN andoriginalCLOCK3REDb557 retained; no productionguard/cap/dumpable/syscallchange."
    )
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] += " يجري كذلك تشخيص حالةCLOCK الفاشلة وحدها، بنفس الصلاحيات، لاستخراج سببها الفعلي دون تخفيف الحماية."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): claim bounded failed-peer clock diagnostic in owned native slot"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
