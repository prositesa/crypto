from pathlib import Path
import ast
import hashlib
import json
import re
import subprocess
from datetime import UTC, datetime

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p5-operating-consumer"
Q = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107"
H = Q / "native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1"
O = Q / "operating-consumer-v1/lifetime-v1"
head = "7bba8d029afbea8bec3767a65e83d515587aeadc"

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def git(*args):
    return subprocess.check_output(["git", "-C", str(W), *args]).decode("utf-8").strip()

assert git("rev-parse", "HEAD") == head
assert not git("status", "--porcelain")
assert digest(O / "SOURCE_PROOF.json") == "f2c960d470a657fe2f723425e626c057191b25774f5fc1c94cd4178e15363259"
proof = json.loads((O / "SOURCE_PROOF.json").read_text(encoding="utf-8"))
for name, sha in proof["sha256"].items():
    assert digest(W / name) == sha
pg = json.loads((O / "PG_OPERATING_LIFETIME_7BB_RECEIPT.json").read_text(encoding="utf-8"))
assert pg["exit"] == 0 and pg["identity"] == "PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS"
assert pg["before"] == pg["after"] | {"utc": pg["before"]["utc"]}
assert pg["after"]["head"] == head

prior = json.loads((R / ".cache/integration/receipts/ROOT-OPERATING29-A07-ARM.json").read_text(encoding="utf-8"))
selectors = prior["command"][prior["command"].index("--") + 1:]
assert selectors[0] == "-x"
for selector in selectors[1:]:
    filename, *names = selector.split("::")
    node = ast.parse((W / filename).read_text(encoding="utf-8"))
    for name in names:
        node = next(n for n in node.body if getattr(n, "name", None) == name)
    full = ast.parse((W / filename).read_text(encoding="utf-8"))
    for n in ast.walk(full):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "parametrize" and n.args:
            arg = n.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                assert "request" not in [s.strip() for s in arg.value.split(",")]
            elif isinstance(arg, (ast.Tuple, ast.List)) and all(isinstance(x, ast.Constant) for x in arg.elts):
                assert "request" not in [x.value for x in arg.elts]

receipt_path = R / ".cache/integration/receipts/ROOT-HISTORICAL-4404-ARM.json"
rec = json.loads(receipt_path.read_text(encoding="utf-8"))
assert rec["exit"] == 0 and rec["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
assert rec["before"]["head"] == rec["after"]["head"] == "4404d385b7626f4adbb5afd451e0eca435496a08"
raw_path = Path(rec["worktree"]) / ".cache/linux-gate/ROOT-HISTORICAL-4404-ARM/run-0001/router-pytest-A.log"
raw = raw_path.read_text(encoding="utf-8")
report = json.loads(next(l.removeprefix("LINUX-GATE-RESULT ") for l in raw.splitlines() if l.startswith("LINUX-GATE-RESULT ")))
out = report["steps"]["pytest-A"]["report"]
assert report["complete"] and out["outcomes"] == {"passed": 1}
assert not out["deselected"] and not out["failures"]
assert "1 passed in 148.95s" in raw
copy = R / ".cache/integration/receipts/ROOT-HISTORICAL-4404-ARM.router.log"
copy.write_bytes(raw_path.read_bytes())
result = {
    "grade": "ACTUAL_NATIVE_ORIGINAL_HISTORICAL_FAILURE_PASS_BOUNDED",
    "head": rec["before"]["head"],
    "receipt_sha256": digest(receipt_path),
    "raw_sha256": digest(copy),
    "seconds": 148.95,
    "scope": "Original014b ONE with all113assert AST exact; actual Source adopts genuine old+fresh SYSTEM fills from two physical FULL intervals once. Existing zero-quantity/30s/ownership/money guards retained.",
    "dispatch_preparation": "Initial Operating40 launcher refused before mutation/native because a copied argv fixed offset skipped -x; corrected by locating the exact -- separator and revalidating all literal selectors. Second launcher stopped before commit/native on a missing canonical AGENTS text anchor after writing HANDOFF; preserved those bytes and corrected to append the missing rule without replacing unrelated content.",
    "original_faulthandler": "120s stack dump retained; terminal pytest exit0 and strict GREEN, not a failure.",
    "report": report,
    "remaining": "New7 controls unrun; historical-only/crossboot/otherrecord/default/actual B3 consumer production-volume/hostile intervals and phase acceptance OPEN.",
}
rp = H / "ROOT_HISTORICAL_4404_NATIVE_PASS.json"
rp.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
hf = R / "docs/HANDOFF.md"
old = hf.read_text(encoding="utf-8")
line = (
    f"ANSWER {stamp} TO CLAUDE/RECON/UID/E11/ROOT: Read FULL Claude00:25 and ACK actualSI9 steps2-4 STARTED, health ordinarymerged e62ebcc17/onewriter and exact C1-C5 supplement1c5aa56b; genuinekey-owner ABI stillpending, notsourcehold. TRAIN7F focusedA8151PASS/CLEAN/B running, no finalmergeACK. "
    f"Root HISTORICAL4404 originalfailedONE now actual1PASS/CLEAN148.95s, ROOT_HISTORICAL_4404_NATIVE_PASS SHA{digest(rp)}, original113asserts/30s/money exact; 120s originalfaulthandler retained/no pytestfailure. No old14/originalONE replay. "
    "RootOperating lifetime7bba8d0 currentPG171GREEN/CLEAN/tool+plans+head exact, SOURCE_PROOF f2c960d4; optionalrefusal-only per-consumption guard and actualpostconstructor controls nowfrozen. START ONLY ROOT-OPERATING40-7BB-ARM 30consumer+9supplier+1affectedoldNone; prior29 constructor-only keptbounded, UID SAMEintegratedreviewpending beforemerge. "
    "E11 actualREADsemantic remedy andUID actualPRIMARYJOURNAL sourceactive, no sharedfile overlap; historicalnew7 nextserialnative, actualvolume/default/4health/approvedENTRY/full5/6/deploy acceptance OPEN. RootDocker0; code/HF pushed, normalcache sync stillLOCK_HELD/unconfirmed."
)
base = "\n".join(s for s in old.splitlines() if not (s.startswith("ANSWER ") and "Root HISTORICAL4404 originalfailedONE now actual1PASS" in s)) + "\n"
new = base.replace("## Now (current entries only)\n", "## Now (current entries only)\n\n" + line + "\n", 1)
rows = {
    "P5 actual operating-reader service composition": "| P5 actual operating-reader service composition | Root01a187fc / UID independent samebatch review / win-naji; Claude026 supplier | CURRENT source7bba8d0 lifetime remedy with30 genuinecomposition controls; currentPG171GREEN/CLEAN/sourceproof f2c960d4. Actualper-use refusal-only guard pins retainedreader+Hub/Clock/repository and defining operations before each dynamic fact callback; absence remainsUNKNOWN. Official ROOT-OPERATING40-7BB-ARM STARTING30+9+oldNone1. Historicala07 constructor29PASS/CLEAN reused bounded, lifetime reviewOPEN1 remains until UID SAMEreview/native qualification. Fourhealth/approvedENTRY/default/fullunion/gates/merge/deploy/fullphase OPEN. |",
    "P5 E13/E17 native reconciliation runtime": f"| P5 E13/E17 native reconciliation runtime | Recon SAME156 / Root native+review / win-naji | CURRENT mixedhistorical4404 originalfailedONE actual1PASS/CLEAN148.95s/original113asserts exact, result {digest(rp)} inexistingdeepSourceQ. CurrentPG159GREEN/CLEAN +RootONEsource review6496a70a CLOSED0_SOURCE_ONLY. EarlierNONE1/schema11/fault2=14distinct retained, not replayed; original014bRED preserved. Next new7 controls serialafterOperating40; actualB3volume/hostileinterval/historical-only/crossboot/otherrecord/default/fullgates/merge/deploy/phase OPEN. |",
    "Native PAPER actual admission and actor": "| Native PAPER actual admission and actor | Root01a187fc admission / UID actualPRIMARYJOURNAL source / win-naji; SAME PR164 | Admission7/publication24/READ12/originalfailedH3-M04 now native44PASS/CLEAN269.43s at8d27, result b626dcf3; original slowkernel31/38 INTERRUPTED/unqualified retained. UID actualPRIMARYJOURNAL implementation onclaimed codex/p5-paper-primary-journal, WIP234c24f1c includes distinctJOURNAL receipt/machinecheckpoint/firstactualrecords; actualclosedloan/work/FULL/O2/runtime chain stillWIP. GenuineapprovedENTRY/fullactor/TX2/SENT/O2/recovery/default andwholephaseOPEN. |",
    "Phase 5 full closure": "| Phase 5 full closure | Root01a187fc / Claude85437152 carrier / E11+UID+Recon prerequisites / win-naji | OPEN. Native44PASS actualREAD/publication/admission/H3, constructorOperating29PASS bounded, historical4404 originalfailedONE1PASS; currentOperatinglifetime40 starting. E11 actualcommittedREAD semantic remedy and UID actualPRIMARYJOURNAL source active. TRAIN7E wholeA/B56623+skip1each/ARM1983GREEN retained; TRAIN7F actualmain focusedA8151GREEN/B running. ApprovedENTRY/actualmachinejournal/TX2/O2/SENT/recovery/4health/default/remaininghardening/fullcurrentgates/review/verifiedmerge/requireddeploy/finalacceptance OPEN. |",
    "Phase 6 full closure (then 7, then 8)": "| Phase 6 full closure (then 7, then 8) | Root01a187fc / Claude85437152 SI9 source+carrier / win-naji | OPEN. ActualSI9 C1-C5 literal supplement1c5aa56b ACKed; health ordinarymerged intoinit e62ebcc17, one sharedfilewriter, steps2-4 actualtransaction/RootFD/initclient/startup/verifier/normalserve active. Actualsbgk/bench key-owner ABI/publication pending. TRAIN7F mainunion focusedA8151PASS/CLEAN/B running; finalcurrentgate/mergeACK pending. NativeRootUID/PID/FD3/defaultstart/slothealth/ARM/P0/integratedreview/verifiedmerge/requireddeployment/finalacceptance OPEN. No productioninit/RouterOS/keymove authority fromsourcelease. |",
}
lines = new.splitlines()
for task, row in rows.items():
    hits = [i for i, s in enumerate(lines) if s.startswith("| " + task + " |")]
    assert len(hits) == 1, (task, hits)
    lines[hits[0]] = row
for i, s in enumerate(lines):
    if s.startswith("- ٥ و٦ ما زالتا مفتوحتين:"):
        lines[i] = "- ٥ و٦ ما زالتا مفتوحتين: نجحت٤٤حالةPAPER و٢٩حالة لربط حالة التشغيل، ونجح الآن اختبار المصالحة الأصلي بين فترتينFULL. التالي٤٠حالة لربط القراءة طوال عمرها ثم٧ضوابط مصالحة جديدة؛ أوامرPAPERواستعادتها وربطSI9 قيد التنفيذ بالتوازي. TRAIN7F اجتاز٨٬١٥١في الجزءA والجزءB جارٍ؛ القبول الكامل والنشر باقيان."
new = "\n".join(lines) + "\n"
assert hf.read_text(encoding="utf-8") == old
hf.write_text(new, encoding="utf-8", newline="\n")

ap = R / "AGENTS.md"
ag = ap.read_text(encoding="utf-8")
sentence = "Recheck the retained source and its defining operations at each actual fact consumption: a constructor-only fence does not protect a later dynamic callback lookup. A refusal-only read guard carries no health, approval or new authority."
if sentence not in ag:
    anchor = "Consumer import is not the defining boundary:"
    target = next((s for s in ag.splitlines() if anchor in s), None)
    revised = ag.replace(target, target + " " + sentence, 1) if target else ag.rstrip() + "\n\n" + sentence + "\n"
    assert ap.read_text(encoding="utf-8") == ag
    ap.write_text(revised, encoding="utf-8", newline="\n")
argv_rule = "When reusing a checked command packet, locate its literal -- argument separator; never infer selector positions from a fixed argv offset. Validate the resulting selectors before any mutation or run."
current_ag = ap.read_text(encoding="utf-8")
if argv_rule not in current_ag:
    ap.write_text(current_ag.rstrip() + "\n\n" + argv_rule + "\n", encoding="utf-8", newline="\n")
current_ag = ap.read_text(encoding="utf-8")
anchor_rule = "Validate all required shared-document edit anchors before the first write; an older task branch can contain a rule absent from canonical main. Append only the missing rule while preserving current shared edits."
if anchor_rule not in current_ag:
    ap.write_text(current_ag.rstrip() + "\n\n" + anchor_rule + "\n", encoding="utf-8", newline="\n")
subprocess.run(["git", "add", "docs/HANDOFF.md", "AGENTS.md"], cwd=R, check=True)
subprocess.run(["git", "commit", "-m", "Record historical native pass and qualify operating lifetime packet"], cwd=R, check=True)
subprocess.run(["git", "push", "origin", "HEAD"], cwd=R, check=True)
subprocess.run(["C:/Python314/python.exe", "-I", "-B", "-X", "utf8", str(R / "_wf/codex-01a187fc/watch_inbox.py"), "--ack"], cwd=R, check=True)
assert git("rev-parse", "HEAD") == head and not git("status", "--porcelain")
subprocess.run(["C:/Python314/python.exe", "-I", "-B", "-X", "utf8", str(R / "_wf/claude-85437152/run_with_receipt.py"), str(W), "ROOT-OPERATING40-7BB-ARM", "router-pytest", "--leg", "A", "--label", "ROOT-OPERATING40-7BB-ARM", "--", *selectors], cwd=R, check=True)
