from pathlib import Path
import hashlib
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
report = root / ".cache/p6-full-closure/integrated-review-20261030.json"
assert hashlib.sha256(report.read_bytes()).hexdigest() == "760ba55bab045893e2a200e45351288442631ba09a037a2b0a7d90122ed43474"
diag = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/readonly-diagnostic-preflight-v1/report.json"
assert hashlib.sha256(diag.read_bytes()).hexdigest() == "423324f74519bb412e9ae79221b88d2c92b9f34e14374f2bf6950dacfb0f6a2d"
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] = lines[at].replace(
    "NEXT committedfreeze+affectedCorearchitecture then failedTEMP1/IR15seven/affectedoldfactory22 only; literalASTselectors required, no sourceWIP tests.",
    "Frozen93409f4e7/2017/ZIP18f1703c committedclean/allGitblobsheld. CurrentSAMEreview760ba55b independently "
    "findsnoadditionalSource2issue; IR15/TEMPremainOPENnativepending. X86architecture5 queued/all6legitimate "
    "gatesbusy. CLAIM officialARMarchitecture5 thenchanged8+affectedold22 ontrader-test.3 ONLY viaimmutable "
    "linux_gate.py router-pytest; managedvalidationcopyFF934 clean/externalall2017SHA+ZIPidentity "
    "beforeafter andknownlinked.gitfile headunknownmetadata keptseparate(no runneredit). "
    "SelectorvariantREADY2ae14788 onlyASTpreflightexpandedexactFalse/settings/admin/server/bind-login/bind-call "
    "retainsoriginal[9]/allfreeze+strictlogic; 18selectors30cases/no successfulNOREPLACE replay."
)
lines[at] += (
    " CLOCKreadonly423324f7 maps10unprovennativeguards; rawb557 provesmeasurethenpeerHELD only/no actualerrno "
    "orcapcause. Nextfailedpeercase-only closed__context__diagnostic, no production/caps/dumpable changes. "
    "Latestmanualsync92663exit1LOCK_BUSY respected; latestsuccessfulsync46944 retained."
)
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 native target frozen validation |"))
lines[at] += (
    " CurrentCLAIM ARMfirst93409f4e7/2017/ZIP18f1703c: cleanmanagedcopyFF934; affectedCorearchitecture5 "
    "thenfailedTEMP1+IR15seven+affectedoldfactory22, closedselectorsAST/knownheadmetadataexternalidentitybridge. "
    "No395/29passingcohortreplay; actualnativeRoot/Core1001/P0stillOPEN."
)
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 IR15 actual Core startup orphan recovery |"))
lines[at] = lines[at].replace(
    "IR15MAJOROPEN pendingqualifiednative+SAMEbatchreview.",
    "SAMEsource-review760ba55b noadditionalissue; IR15MAJOROPEN pendingqualifiednative/finalreviewdisposition."
)
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] += " اكتملت المراجعة المصدرية المستقلة بلا ملاحظات جديدة؛ تجهيز فحص الراوتر المباشر بالتوازي مع انتظار دورLinux على اللابتوب."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): preserve independent source review and claim native ARM repair checks"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
