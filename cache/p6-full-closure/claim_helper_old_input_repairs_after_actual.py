from pathlib import Path
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/installed-projection-v1/helper-generation-source-v1"
frozen = base / "native-source4-e524"
old = json.loads((frozen / "P6-HELPER-GENERATION-OLD43-E524-result.json").read_text(encoding="utf-8"))
new = json.loads((frozen / "P6-HELPER-GENERATION-NEW52-E524-result.json").read_text(encoding="utf-8"))
assert not old["qualified"] and old["exit"] == 1 and old["after"] == []
assert old["log_sha256"] == "229798291653fd2e71e36031bf68681e3754a0b4fceccc24aa92eee11b8a3696"
report = old["summary"]["steps"]["pytest-B"]["report"]
assert report["outcomes"] == {"failed": 4, "passed": 39} and report["deselected"] == 0 and report["skips"] == {}
assert new["qualified"] and new["after"] == [] and new["log_sha256"] == "a2a36e092518c9ae6dcb96d47ae4e167872f4349b04db5db660f0edfbf5fd039"
assert new["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 52}
claim = {
    "owner": "ROOT01a187fc / p6_helper_runtime / win-naji",
    "source": "e5247d739e9b16b92200a5e96c5d2d9a105ced02 /2018/ZIPb5ea02f8",
    "actual_old": "4FAIL39PASS raw22979829; all source/ZIP/image held; no skips or collection errors",
    "actual_new": "52PASS rawa2a36e09; fourROOT_REQUIRED metadata branches notnativeRootproof",
    "test_files_only": ["tests/unit/deploy/test_brain_image.py", "tests/unit/deploy/test_brain_runtime_policy.py"],
    "exact_functions": [
        "test_brain_service_table_uses_only_trusted_entries_and_real_uid_domains",
        "test_attestd_start_preserves_root_listener_and_never_takes_vault_pipe",
        "test_root_composer_publication_fences_listener_and_any_service_construction"],
    "changes": [
        "Exact closed helper argv assertion gains only --ready-fd4; keep all roles/UID/groups/cwd/FD3/pins assertions.",
        "Replace uninitialized __new__ test setup with actual constructed supervisor and genuine owned child/pidfd/pipe marker+EOF admission for FD3 wiring; no fake readiness flag/bypass. Mock only consumer spawn if necessary to measure FD3 wiring; explicitly DATA, no Root proof.",
        "Composer spy provides actual typed RuntimePolicyError and load/settings interface; publish failure exercises expected exactSSH-only fallback/no helper/attestd/runners/default budget. Success still proves publication before listener/brain construction. Required changed behavior may refine former global no-services assertion to forbid all brain services while checking onlySSH allowed; keep every applicable safety/ordering/FD close assertion.",
    ],
    "exclusions": "No production/MF/grants/caps/budget/ready bypass/old39 edits. Report any further needed function scope before edit. Original failures retained; run repaired4 and genuinely affected input scope only, not old39/new52 replay.",
    "failed_ids": [item["id"] for item in report["failures"]],
    "next": "Worker test2 only static+AST scopeREADY; ROOT firstnative qualified frozen source; Root6 postrepair separate actual controls required.",
}
(base / "old-input-repair-ownership.json").write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8", newline="\n")
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
for prefix in ("- **P6 integrated startup CURRENT CLAIM", "| P6 IMAGE helper generation readiness barrier |"):
    at = next(i for i, line in enumerate(lines) if line.startswith(prefix))
    lines[at] += (
        " Actuale524/2018/ZIPb5ea NEW52PASSa2a36e09/0other/sourceZIPimageheld, fourRootRequirednotRootproof. "
        "Actualold43=4FAIL39PASS22979829/0skip/error/sourceheld: helperargvFD4extra, uninitialized__new__ "
        "denied, composerFalse/Truespy missingload/errorclass. OriginalREDpreserved. "
        "CLAIMold-input-repair-ownership test2ONLY(helperworker): test_brain_image funcs2+"
        "test_brain_runtime_policy composer1(2cases), exactnewprivateargv/actualownedgenerationconstructor/"
        "typedpolicyinterfaces/SSH-only safetybehavior; no production/readyflag/budgetwaiver/"
        "old39/new52replay. Root6POSTSOURCEe524 READY4ed995f9/853 usespure2018ZIPb5ea/"
        "sameowned6slot/actualRoot0defaultcaps; firstnativecontrols6next, notP0orwholephaseacceptance."
    )
row = (
    "| P6 helper-generation old input fixtures | ROOT01a187fc / helperworker / win-naji; test2 only | "
    "Actuale524old43=4FAIL39PASS22979829/sourceheld/0skip; new52PASSa2a36e09. CLAIM threefunctions/"
    "fourcases in test_brain_image+test_brain_runtime_policy only: exactFD4argv, initializedgenuineownedgeneration "
    "forFD3wiring, typedprotectedpolicy/composerexpectedSSH-onlyfallback. Preserveapplicablesafetyasserts/"
    "roles/FD3/ordering/actualpipeproof; no readyboolean orproductionwaiver. Static/nativeUNRUN afterrepair; "
    "old39/new52retained/no replay. Root6/IR16finalreview/whole6 OPEN. |"
)
assert not any(line.startswith("| P6 helper-generation old input fixtures |") for line in lines)
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 IMAGE helper generation readiness barrier |"))
lines.insert(at + 1, row)
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] += " نجحت٥٢حالة جديدة؛ الفحص المتأثر حفظ٣٩نجاحًا و٤إخفاقات لشواهد قديمة تحتاج تحديث مدخلاتها للعقد الجديد. يُصلح إعدادها دون تخفيف حارس الإنتاج."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): preserve helper-generation first results and claim legacy input retarget"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
