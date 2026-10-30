from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure"
review = base / "integrated-review-20261030.json"
assert hashlib.sha256(review.read_bytes()).hexdigest() == "fb950cf3a4c0cec84e41db282828e8c1726c284bf0a9a3244338cd14ba5fcc3c"
independent = base / "account-custody-v1/core-startup-recovery/independent-fixture-a27-qualification.json"
assert hashlib.sha256(independent.read_bytes()).hexdigest() == "2706e6b127cb76e42280c2066f9b5626d999606a0a00c5fce6b5af9d07a7e835"
result = json.loads((base / "account-custody-v1/core-startup-recovery/native-fixture-repair-a27/P6-X86-FACTORY-A27-FIRST-result.json").read_text(encoding="utf-8"))
assert result["qualified"] and result["exit"] == 0 and result["after"] == []
assert result["log_sha256"] == "b637d8354efc891d1f276441feca8770e897f7d4ac20a105cc7c97763c0dde6e"
assert result["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 25}
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
line = lines[at]
line = line.replace("IR15integrationOPEN", "IR15boundedsource/integrationfindingCLOSEDfb950cf3")
line = line.replace("x86failed8RUNNING oncommitted934", "x86failed8B8PASS7e391f42 oncommitted934")
line = line.replace("X86a27affectedold25firstRUNNING", "X86a27affectedold25firstB25PASSb637d835/sourceZIPimageheld")
line = line.replace("no lint/productwaiver", "noF811/ARG001suppression; only3narrowF401fixture-importannotations/noRuffconfig-or-productwaiver")
line = line.replace("Remaining full6: IR15affectedproof/finalbatch, helperbarrier", "Remaining full6: helperbarrier")
line += (
    " CURRENTIR15finding completewithinboundedsource/integrationscope: SAMEreviewfb950cf3/independent2706e6b1 "
    "verifiesexactARM20+retained5/x86fresh25+new8both/noweakening; originalallRED preserved. No Root/Core1001/"
    "P0/fullphase/gates/release/deploymentacceptance. Root4baseline244/2018/ZIP5efabfc8/3386test/9e17kernel "
    "driverPREP729cdb0a/e148 usesactualRoot/defaultcaps/same6slotatomicOWNID/no foreigncleanup; "
    "actualsession33508 RUNNING(noresultyet), guardrepairNOTreleased. "
    "Helperworkerprotected-budget/listenerexpectedrefusal->exactSSH-onlyfallback withinlease/no defaults/brainlaunch/"
    "foreigncleanup/unexpectedexceptionmasking. Latestmanualsync90295+status86574LOCK_BUSY preserved; activeexisting "
    "watcherPID85788/no stop/lockbreak; latestknownbackgroundround114 mainf418/up4031/conflicts0/"
    "refused18443deletions respected. Current Gitcode/docs pushed ordinarily/cache-memorymirrorpendinglock."
)
lines[at] = line
replacements = {
    "| P6 IR15 actual Core startup orphan recovery |":
    "| P6 IR15 actual Core startup orphan recovery | ROOT01a187fc / win-naji | COMPLETE boundedsource/integrationfinding, SAMEreviewfb950cf3/independent2706e6b1. SOURCEe551/68907 committed934; test4A27 only8usefixtures+3aliasimports/alloriginalsignature/decorator/param/body/assertASTheld. ActualARMnew7+TEMP1 B8PASS5fd7, x86B8PASS7e39; actualaffectedARM20PASS210e+retained5 exactinputs, x86fresh25PASSb637/sourceZIPimageheld. Original7FAILb08f/TEMP1FAIL1PASS35f0/old17FAIL5PASS7159/static14+verifierRED preserved. No passedNoReplace replay. Whole6/Root/Core1001/P0/deployment remainOPEN. |",
    "| P6 affected Core factory custody fixtures |":
    "| P6 affected Core factory custody fixtures | ROOT01a187fc / win-naji; test4 ONLY | COMPLETE boundedfixture repair A27/2017/ZIPdce05/Ruff+format+mypy4GREEN. ActualARM20PASS210e (17failed+3newfixturedependency) plusunchanged5retained; x86fresh25PASSb637/allpinsheld. Independent2706/SAMEfb950 verifiesexactcasepartition/all4moduleASThold. Only8explicitusefixtures+3narrowF401aliasimports; no F811/ARG001suppression/config/productwaiver. Original17FAIL5PASS7159/static14/verifierRED retained. No Root/P0/fullphase acceptance. |",
    "| P6 native target frozen validation |":
    "| P6 native target frozen validation | ROOT01a187fc / win-naji | CurrentCore934/A27 qualified: ARM5arch0040+8new5fd7+20affected210e/retained5 exactbasis, independenteb4c+2706/SAMEfb950; currentx86arch5/8new/25affected strictGREEN/sourceZIPimageheld. OriginalARMold17FAIL5PASS7159 retained. Prior28f B29PASS35dc independentlyqualified417a, original553fUNQUAL/headunknownunchanged; first395PASS29FAIL2aa61 retainedRED/separatebasisunion/notfresh424. ValidationcopyA27clean; currenthelperSource3+testappendWIPexcluded. ActualRoot/Core1001/1120/crosscontainerRO/P0/fullphase remainOPEN. |",
}
for prefix, value in replacements.items():
    indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(indexes) == 1, prefix
    lines[indexes[0]] = value
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] = (
    "- 2026-10-30 (ROOT الحالي): اكتمل إصلاح الاستعادة والتعارض ضمن نطاقه بعد٨حالات على كل منصة، "
    "و٢٠حالة متأثرة على الراوتر مع٥نجاحات محفوظة، و٢٥حالة علىLinuxاللابتوب؛ المراجعة المستقلة أغلقت ملاحظته. "
    "جميع الإخفاقات الأصلية محفوظة. العمل الحالي: ربط جاهزية المساعد وصلاحيات مشرف العقول، "
    "وشاهدRoot الفعلي قبل إصلاح حارسه. السادسة كاملة والقبول والإصدار والنشر ما زالت مفتوحة."
)
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): close qualified Core recovery finding and retain whole-phase requirements"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
