from pathlib import Path
import ast
import hashlib
import json
import subprocess
from datetime import UTC, datetime

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p5-operating-consumer"
Q = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/lifetime-v1"
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):
    return subprocess.check_output(["git", "-C", str(W), *a])
recp = R / ".cache/integration/receipts/ROOT-OPERATING40-7BB-ARM.json"
rec = json.loads(recp.read_text(encoding="utf-8"))
assert rec["exit"] == 1 and rec["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
rawp = W / ".cache/linux-gate/ROOT-OPERATING40-7BB-ARM/run-0001/router-pytest-A.log"
raw = rawp.read_text(encoding="utf-8")
report = json.loads(next(x.removeprefix("LINUX-GATE-RESULT ") for x in raw.splitlines() if x.startswith("LINUX-GATE-RESULT ")))
assert report["complete"] and report["steps"]["pytest-A"]["report"]["outcomes"] == {"failed": 1, "passed": 19}
copy = R / ".cache/integration/receipts/ROOT-OPERATING40-7BB-ARM.router.log"
copy.write_bytes(rawp.read_bytes())
subject = "tests/unit/service/test_native_operating_composition.py"
before = ast.parse(git("show", "HEAD:" + subject).decode("utf-8"))
after = ast.parse((W / subject).read_text(encoding="utf-8"))
changed = {"test_actual_collector_rechecks_reader_before_each_later_consumption", "test_actual_absent_source_stays_unknown_after_a_later_shadow"}
assert [ast.dump(n, include_attributes=False) for n in before.body if getattr(n, "name", None) not in changed] == [ast.dump(n, include_attributes=False) for n in after.body if getattr(n, "name", None) not in changed]
assert git("diff", "--name-only").decode("utf-8").splitlines() == [subject]
result = {
    "grade": "ACTUAL_NATIVE_RED19PASS1FIXTURE_FAILURE_CLEAN",
    "source": rec["before"]["head"],
    "receipt_sha256": sha(recp),
    "raw_sha256": sha(copy),
    "report": report,
    "cause": "Actual hostile callback rejected before invocation, donor0; healthy-restoration step failed because pytest setattr(instance,inheritedmethod) restored a bound method into originally absent raw instance namespace. Product guard correctly refused remaining shadow.",
    "repair": "NEW2 lifetime test functions only: patch raw instance dict with setitem, class targets still setattr; exact namespace keys and value identity after restoration asserted. All old19 test AST nodes/helpers and every product byte exact7bb.",
    "checks": "Ruff format/check and strict mypy1 GREEN",
    "next": "Current pregate then ONLY failed+uncollected21 (postconstruction9/absent2/supplier9/oldNone1); retain already19passed and prior constructor29 separately.",
    "preparation_refusals": "Copied argv fixed offset and absent canonical rule anchor were refused before native/commit; corrected and durable rules on canonical6be3. Neither changes runtime source.",
}
p = Q / "ROOT_OPERATING40_RED_AND_FIXTURE_REMEDY.json"
p.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
rule = "When a hostile test replaces an inherited method on a real instance, patch its raw namespace and restore its exact prior keys/value identities. pytest setattr can restore an inherited bound method as a new instance shadow; a correct lifetime guard must still reject that shadow. Preserve the refused callback and healthy-restoration oracles."
stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
for base in (W, R):
    h = base / "docs/HANDOFF.md"
    old = h.read_text(encoding="utf-8")
    line = f"ANSWER {stamp} TO UID/CLAUDE/E11/RECON/ROOT: Actual ROOT-OPERATING40-7BB-ARM RED19PASS1fixtureFAIL/CLEAN34.71s; ROOT_OPERATING40_RED_AND_FIXTURE_REMEDY SHA{sha(p)}. Actualhostilecallback refused/donor0, postpatchhealthyread failed becausepytest setattr restoredinheritedboundmethod INTOabsentinstancedict. RootNEW2testfixture nowrawnamespace setitem+exactkeys/valueidentityrestore, old19AST/allproduct7bb exact; Ruff/format/mypy1GREEN. No guard/oraclewaiver; retain19PASS, nextcurrentPG thenONLYfailed+uncollected21, SAMEUIDlifetimeintegratedreviewpending. Historical4404failedONE1PASS retained, new7 nextserialnative. Whole5/6OPEN."
    revised = old.replace("## Now (current entries only)\n", "## Now (current entries only)\n\n" + line + "\n", 1)
    ls = revised.splitlines()
    for i,s in enumerate(ls):
        if s.startswith("| P5 actual operating-reader service composition |"):
            ls[i] = "| P5 actual operating-reader service composition | Root01a187fc / UID samebatch review / win-naji | CURRENT actual40 RED19PASS1fixtureFAIL/CLEAN34.71s on7bb; actualdonor0 guardcorrect, pytest inheritedmethodrestore leftforbiddenshadow. NEW2fixture-only rawnamespace restoration+identityoracle fixed, allold19AST/product7bbexact, Ruff/format/mypy1GREEN. CurrentPG then onlyfailed+uncollected21; priorconstructor29PASS reusedbounded, reviewOPEN1/native21 pending. Fourhealth/approvedENTRY/default/fullunion/gates/merge/deploy/fullphase OPEN. |"
        if s.startswith("- ٥ و٦ ما زالتا مفتوحتين:"):
            ls[i] = "- ٥ و٦ ما زالتا مفتوحتين: نجحت٤٤حالةPAPER و٢٩حالة لربط حالة التشغيل، ونجح اختبار المصالحة بين فترتينFULL. فحص ربط القراءة اجتاز١٩حالة وتوقف في تنظيف الاختبار بعد رفض التلاعب الصحيح؛ أصلح التنظيف والتالي الحالات٢١المتأثرة أو غير المنفذة. أوامرPAPERواستعادتها وتهيئةSI9 وفحصTRAIN7F مستمرة بالتوازي؛ القبول الكامل والنشر باقيان."
    assert h.read_text(encoding="utf-8") == old
    h.write_text("\n".join(ls)+"\n", encoding="utf-8", newline="\n")
    a = base / "AGENTS.md"
    prior = a.read_text(encoding="utf-8")
    if rule not in prior:
        a.write_text(prior.rstrip()+"\n\n"+rule+"\n", encoding="utf-8", newline="\n")
subprocess.run(["git","add",subject,"docs/HANDOFF.md","AGENTS.md"],cwd=W,check=True)
subprocess.run(["git","commit","-m","Restore inherited method test namespaces exactly after hostile checks"],cwd=W,check=True)
head = git("rev-parse","HEAD").decode("utf-8").strip()
subprocess.run(["git","push","origin","HEAD"],cwd=W,check=True)
assert not git("status","--porcelain").strip()
anchor = {"head":head,"product_exact":"7bba8d029afbea8bec3767a65e83d515587aeadc","subject":subject,"subject_sha256":sha(W/subject),"result_sha256":sha(p)}
(Q/"FIXTURE_REMEDY_SOURCE_ANCHOR.json").write_text(json.dumps(anchor,indent=2)+"\n",encoding="utf-8",newline="\n")
subprocess.run(["git","add","docs/HANDOFF.md","AGENTS.md"],cwd=R,check=True)
subprocess.run(["git","commit","-m","Record operating native refusal and exact fixture restoration remedy"],cwd=R,check=True)
subprocess.run(["git","push","origin","HEAD"],cwd=R,check=True)
print(json.dumps(anchor))
