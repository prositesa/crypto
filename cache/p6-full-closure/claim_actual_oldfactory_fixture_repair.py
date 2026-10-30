from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/core-startup-recovery"
result = json.loads((base / "official-arm-old-934/result.json").read_text(encoding="utf-8"))
assert not result["qualified"] and result["exit"] == 1 and result["external_source_before_after_held"]
assert result["log_sha256"] == "71597bcd4058a6cb4d14cfe588609c65d0c83298454a3141955716c02452e58f"
report = result["summary"]["steps"]["pytest-B"]["report"]
assert report["outcomes"] == {"failed": 17, "passed": 5}
assert report["deselected"] == 0 and report["skips"] == {} and len(report["failures"]) == 17
proposal = base / "source-repair/oldfactory-fixture-proposal-v1/PROPOSAL.json"
assert hashlib.sha256(proposal.read_bytes()).hexdigest() == "5e58df82859a9f4de5d776d7f7d2144b5dbacce4f06ccc2877a1bcb3f45ad235"
patch = proposal.parent / "fixture-retarget-proposed.patch"
assert hashlib.sha256(patch.read_bytes()).hexdigest() == "cd050dab88a6ebac7bf48e3c69d8ee2cad6b2030be5a0fc431589de34bedfbd3"
failed_ids = [item["id"] for item in report["failures"]]
claim = {
    "owner": "ROOT01a187fc / win-naji / oldfactory test fixture only",
    "source_commit": result["head"], "zip": result["zip"],
    "actual_original": "ARM17FAIL5PASS raw71597bcd, all source before/after held, no skip/deselection, product strict refusal retained",
    "proposal_sha256": hashlib.sha256(proposal.read_bytes()).hexdigest(),
    "patch_sha256": hashlib.sha256(patch.read_bytes()).hexdigest(),
    "allowed": ["tests/unit/brain/test_admin.py", "tests/unit/brain/test_pack_store.py",
                "tests/unit/service/test_brain_installation_factory.py", "tests/unit/service/test_brain_account_production.py"],
    "changes": "Only 8 fixture parameter additions and 3 alias imports requesting existing non-autouse real-file synthetic custody profile; all bodies/assertions/payloads/parameter tables/decorators held. No production/path/mount/UID guard fallback.",
    "failed_ids": failed_ids,
    "newly_affected_pre_cuts": [
        "tests/unit/brain/test_pack_store.py::test_production_factory_binds_single_real_pack_owner_and_releases_on_failure[True]",
        "tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[reader]",
        "tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[publisher]"],
    "next": "ARM failed17 plus newly changed fixture-dependency3 =20 only; prior5 unchanged successes retained. X86 current affected old25 first after existing source934 changed8 completion; no ARMchanged8/directNoReplace replay.",
    "exclusions": "Barrier worker owns disjoint production3/newtest1, no stage of that WIP. No MF/SafeBox/docs by worker, no human/authority/native production acceptance inferred.",
}
(base / "source-repair/actual-oldfactory-fixture-ownership.json").write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8", newline="\n")
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] += (
    " ACTUALARMold93422cases=17FAIL5PASS71597bcd/strictRED/allsource+ZIPheld/noskip/cleanuptrue; "
    "17oldfixturesomitmandatoryprotectedlogincontextprofile andfailtypedACCOUNT_CONTEXT_UNAVAILABLE "
    "beforeintendedAdmin/constructioncuts; 5existingfilesprofilecasesPASS retained. "
    "CLAIM ROOTtest4 only: actual-oldfactory-fixture-ownership/proposal5e58/patchcd05; 8signaturefixtureargs+"
    "3aliasimports reuseexistingrealfileDATAprofile, bodies/asserts/params/negativecontrolsASTheld/no productionwaiver. "
    "Newfixturedependencyalsoaffects3earlycuts True/reader/publisher: qualifytheseexplicitly(no hiddenreplay). "
    "NEXT ARM17repaired+newlyaffected3=20, retain5; x86currentold25first afterfailed8run. "
    "IR15integrationOPEN untilqualifiedrepairedscope/SAMEbatchreview."
)
row = (
    "| P6 affected Core factory custody fixtures | ROOT01a187fc / win-naji; test4 ONLY | "
    "ACTUALARM934/2017/ZIP18f old22=17FAIL5PASS71597bcd/sourceheld/cleanuptrue/noskip. "
    "CLAIM proposal5e58 patchcd05 ONLY8fixtureargs+3aliasimports in admin/pack_store/installation_factory/account_production; "
    "reuseexistingnative-file syntheticcustody, body/assertion/payload/param ASTheld/no autouse/no productionfallback. "
    "17repaired+3earlycuts newlychangedfixturedependency requireARM20; prior5unchangedretained, X86affected25first. "
    "IR15/whole6 OPEN; no nativeCore1001/RO/P0/authority claim. |"
)
assert not any(line.startswith("| P6 affected Core factory custody fixtures |") for line in lines)
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 IR15 actual Core startup orphan recovery |"))
lines.insert(at + 1, row)
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] += " أظهر فحص٢٢حالة أن١٧شاهدًا تحتاج تهيئة السياق المحمي؛ نجحت٥، ويُصلح إعداد الشواهد فقط مع حفظ توكيداتها ونتيجةRED."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): preserve actual factory custody refusals and claim fixture-only repair"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
