from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure"
arm = json.loads((base / "account-custody-v1/core-startup-recovery/official-arm-fixture-a27/result.json").read_text(encoding="utf-8"))
x86 = json.loads((base / "account-custody-v1/core-startup-recovery/native-repair-934/P6-CORE-RECOVERY-FAILED8-934-result.json").read_text(encoding="utf-8"))
assert arm["qualified"] and arm["exit"] == 0 and arm["log_sha256"] == "210e16f77ce4a22aa1936eaafd0b29a94a292062cf5978acf5680e1e86204b08"
assert arm["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 20}
assert x86["qualified"] and x86["after"] == [] and x86["log_sha256"] == "7e391f42e4d0400ace1b01377a9d2a6b33350d071d0201356cabf0e8a4a9ef19"
assert x86["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 8}
test = "tests/unit/deploy/test_brain_helper_barrier.py"
assert hashlib.sha256((repo / test).read_bytes()).hexdigest() == "33863808fb9ac0b019ece31fbe9c2045f7e950899a93ebcfc7d85affe40e62e8"
ready = base / "installed-projection-v1/helper-generation-source-v1/root-state-baseline-ready.json"
assert hashlib.sha256(ready.read_bytes()).hexdigest() == "5c4404e1c43bf893fa2ebcb0e83a55d28271b08eede9d387603357290106150d"
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
for prefix in ("- **P6 integrated startup CURRENT CLAIM", "| P6 IR15 actual Core startup orphan recovery |", "| P6 affected Core factory custody fixtures |"):
    at = next(i for i, line in enumerate(lines) if line.startswith(prefix))
    lines[at] += (
        " ACTUALARMtest4repaira27/2017/ZIPdce05ecc B20PASS210e16f7(all17failed+3newfixturedependency), "
        "prior5unchangedretained/notfresh25; externalallsource+ZIP/2016pack strictGREEN/cleanuptrue. "
        "ACTUALx86source934failed8 B8PASS7e391f42/sourceZIPimageheld; original7FAILb08f+TEMP1FAIL35f0stillpreserved. "
        "X86a27affectedold25firstRUNNING; SAMEbatchreview currentARM20/fixture4 proofpending, IR15integrationOPEN."
    )
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 Core private temporary collision |"))
lines[at] = lines[at].replace("X86failed8 stillRUNNING.", "ActualX86failed8 includesTEMP1PASS7e391f42; source/ZIP/imageheld.")
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 native target frozen validation |"))
lines[at] += " Currenta27ARM20PASS210e16f7 strictGREEN/cleanuptrue/sourceheld; first93417FAIL5PASS7159retained. Independentcurrentreviewpending."
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 IMAGE helper generation readiness barrier |"))
lines[at] += (
    " NEWtestbaseline33863808 adoptedTHIScommit/Ruff+format+mypyGREEN/ready5c4404e1, originalKernelAPIs only: "
    "realRoot4controlcloseddriver desiredbrain+brainSSH ADMITTED /normalVPS+Core HELD; ordinaryuid1000 "
    "ROOT_REQUIRED branches donotproveRoot andmustnotbecountednativepositive. No servicechildlaunch; onlynativeownershipgate->stopTick. "
    "Source3workerWIP/serve9e17preimageguardheld/excludedfrombaselinefreeze. ROOTnextactualRootcausalbaseline "
    "beforeguardrepair; fullbarriertestappendafterimmutablebaselinefreeze."
)
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] = (
    "- 2026-10-30 (ROOT الحالي): نجح إصلاح الاستعادة والتعارض في٨حالات على الراوتر و٨علىLinuxاللابتوب. "
    "ونجحت الحالات٢٠بعد إصلاح تهيئة الشواهد على الراوتر؛ النجاح السابق٥محفوظ، ونتيجة١٧إخفاقًا الأصلية محفوظة. "
    "فحص٢٥حالة متأثرة علىاللابتوب جارٍ. أُضيف شاهد لصلاحيات مجلد المشرف الفعلية قبل إصلاح فجوة ربطه؛ "
    "ربط جاهزية المساعد يجري بالتوازي. السادسة والقبول الكامل والإصدار والنشر لم تكتمل."
)
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", test, "docs/HANDOFF.md"],
    ["git", "commit", "-m", "test(p6): freeze native brain state custody witness and preserve repair results"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip())
