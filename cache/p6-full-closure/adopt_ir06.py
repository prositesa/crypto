import hashlib
import pathlib
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
repo = pathlib.Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
pins = {
    "deploy/router/brain_root_policy.py": "1b7a75a06c23ce6b4c8cc1bf0101b19fc121a60cd012f14330d84018b2410363",
    "tests/unit/deploy/test_brain_root_policy.py": "c9639fe16460e4b471828efb288ae120d36790d9665d3dd3778ad887f7aa94af",
}
assert all(hashlib.sha256((repo / name).read_bytes()).hexdigest() == sha for name, sha in pins.items())
handoff = repo / "docs/HANDOFF.md"
lines = handoff.read_text(encoding="utf-8").splitlines()
i = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i] += " IR06 final1b7a75a0/testc9639fe1 adopted: actualdev/ino/uid/gid/fullmode/nlink/size/nanosmtime+nanosctime held, ONLYatimeexcluded; settingsactualnofollowdirfd/path correlationbefore+after. Originaldiagnostic3/ordinarytestASTs/alloldnativeassertionsheld; static2GREEN receipt root-policy-selfread-v1/repair. NEXT failed/new/affected13+ROOT10 thenONEsamebatchreview withstartup. Prior94c1FAIL2PASS/c38 retained. SBstartup3121 native24+rootlistenerUNRUN, nofactory/fullacceptance."
i = next(i for i, line in enumerate(lines) if line.startswith("| P6 helper production runtime |"))
lines[i] = "| P6 helper production runtime | ROOT01a187fc / win-naji; integratedPR48 | IR06 source1b7a75a0/testc9639fe1/static2GREEN adopted; original94c1FAIL2PASS/c38 preserved. NEXT affected13+actualROOT10/samebatchreview. PriorB29/root2/3/5/4/rootpolicy6 historicalqualified, no currentfullgate/targetacceptance. |"
newrow = "| P6 attestd production startup | ROOT01a187fc / win-naji; integratedPR48 | Source3121 runtime757d48c7/main09d9c836, rootfixturebootstrapcorrected/allordinaryASTheld; MANIFEST3FILE/NET3exactrows. Native24+affectedboundaries/rootUID1120listenerPENDING. Actualfactory/charter/ACK/account/timing/SI9/wheels/target/fullacceptanceOPEN; SI6Aproducerfourfiles claimedseparately. |"
matching = [i for i, line in enumerate(lines) if line.startswith("| P6 attestd production startup |")]
assert len(matching) <= 1
if matching:
    lines[matching[0]] = newrow
else:
    lines.insert(i + 1, newrow)
i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[i] = "- 2026-10-30: حُفظ إصلاح وقت الوصول مع تثبيت بقية هوية الملف وأوقات التعديل الدقيقة وربط المسار بالواصف. التالي فحوص الإصلاح وبدءattestdالفعلية؛ لا قبول كامل أو نشر بعد."
handoff.write_text("\n".join(lines) + "\n", encoding="utf-8")
for argv in (["git", "add", *pins, "docs/HANDOFF.md"], ["git", "commit", "-m", "fix(p6): exclude access time from immutable file identity checks"], ["git", "push", "origin", "claude/p6-attestd-runkinds"]):
    subprocess.run(argv, cwd=repo, check=True)
