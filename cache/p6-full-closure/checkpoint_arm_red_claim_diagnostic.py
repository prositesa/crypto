from pathlib import Path
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5"
p = base / "native-ARM64-first-4963/result.json"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(p) == "21eb987270d57dd4f363d7b8abc9b67e8b86c5a6290da88677c13511eed45140"
d = json.loads(p.read_text(encoding="utf-8"))
assert not d["qualified"] and d["exit"] == 1 and d["source_after_held"]
summary = d["summary"]
assert summary["machine"] == "aarch64" and summary["python"] == "3.14.8" and summary["router"]["removed"] is True
claim = base / "CLAIM-native-child-census-diagnostic-one.json"
assert not claim.exists()
new_test = "tests/unit/deploy/test_brain_native_census_diagnostic.py"
assert not (repo / new_test).exists()
claim.write_text(json.dumps({
    "format": "p6.clock.native-child-census-diagnostic-one-claim.v1",
    "owner": "ROOT01a187fc/win-naji",
    "actual_ARM_result_sha256": sha(p), "actual_ARM_raw_sha256": d["log_sha256"],
    "actual_outcomes": {"passed_call": 53, "failed_call": 7, "error": 38},
    "scope": "One NEW diagnostic test only, all production/existing tests frozen. Invoke actual _proc_group_record(self), actual _native_children and fixed own-thread children interface. Report bounded stage/exceptionclass/OSError.errno/own credential and dumpable GET facts only, no raw proc text, other process data, messages/locals or setter. No Root operations, no binding/ready/lease flags or manual reaper bypass. Native UID1000 through official router-pytest on.3 only.",
    "write_path": new_test,
    "finding_status": "Actual ARM cleanup debt confirmed; common first failure is _retire_fixture_children timeout while real Supervisor cannot retire helper group. Cause UNKNOWN. Unsupported/denied /proc task children is a hypothesis only; no production fix/fallback until exact native operation/errno is observed.",
    "metadata": "Official summary headunknown, root@.3,2027payload/2028tracked and1secret-name exclusion, removedtrue; preserve actual fields. Local before/after4963+all2028/ZIP bridge held. No outgoingtarSHA invented. Wrapper judge head/host assumptions were stricter than actual protocol; later corrected binding must retain explicit local source bridge and canonical raw metadata, never retroGREEN this RED.",
    "next": "Commit diagnostic+HANDOFF, clean validation toexactnewsource, literalAST preflight, official router-pytest diagnostic1 once; source+runner+cleanup strict. Preserve firstARM RED53callPASS7FAIL38ERROR; callpasses with setup/teardown errors are not accepted cases. No broad repeated x86/ARM run or source guard relaxation.",
    "phase_or_merge_ready": False,
}, indent=2) + "\n", encoding="utf-8", newline="\n")
claim_sha = sha(claim)
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
value = lines[at]
begin = value.index("FIRST native ARM64 component64 claim")
end = value.index("CLOCK next after target scope:", begin)
value = value[:begin] + f"Actual FIRST nativeARM component64 on exact4963 RED21eb9872/logb91beda2: raw outcomes53 callPASS/7callFAIL/38ERROR (errors include setup/teardown, never count53 as qualified accepted cases). aarch64/Py3.14.8/root@.3 officialeba8, nativejob/venv and localall2028/ZIP/sourcebeforeafter held, runremovedtrue. Canonical rawreports copied byteexact; summaryheadunknown/pack2027+1secret-name exclusion retained/no outgoingtarSHA. Common primary error is actual central helper cleanup debt not retired, many secondary resource/setup errors; no acceptance or fixture-only assumption. ROOT new diagnostic1 claim{claim_sha[:8]} BEFORE onlynewtest edit/allprod+oldtests frozen: observe exact native child-census step/errno/own GETfacts, no setters/flags or prod fallback. Next officialtarget diagnostic1 only, no broad passing replay. " + value[end:]
lines[at] = value
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 CLOCK ephemeral observer lifetime |"))
lines[at] = f"| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / win-naji; PR48 DRAFT | X86 prior61+repaired3 PASS0084/cc4f and Root30f/40e86 bounded evidence retained. FIRSTactualARM4963 RED21eb9872/logb91b:53callPASS7callFAIL38ERROR, common native central cleanup timeout, source/runner/removal held; no acceptedtargetpass. New diagnostic1 claim{claim_sha[:8]} onlynewtest/prod+oldtests frozen, exactnativecensusstep/errno GETfacts next. Group/daemon/targetRoot/P0/SIZE/gates/release/whole6 OPEN. |"
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي"))
lines[at] = "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة مفتوحة. إصلاحات x86 وشاهد Root المحدد ناجحة، لكن أول فحص الراوتر أظهر7 إخفاقات و38 خطأ إعداد أو تنظيف مع53 نجاح استدعاء غير مؤهلة بسبب الأخطاء المصاحبة. السبب المشترك الظاهر: المشرف لا يؤكد إنهاء مجموعة الخدمة على الراوتر. النتيجة والمصدر والتنظيف الرسمي محفوظة، وتشخيص محدود لواجهة حصر الأبناء هو التالي قبل أي إصلاح. لا قبول راوتر أو نشر كامل، واعتمادات الميثاق وSI9 من الخامسة ما زالت متبقية."
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): preserve actual ARM cleanup failures and claim precise census diagnosis"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(json.dumps({"claim_sha256": claim_sha, "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()}))
