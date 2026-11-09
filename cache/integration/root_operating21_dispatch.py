from pathlib import Path
import ast,hashlib,json,subprocess
from datetime import UTC,datetime
R=Path("C:/Users/NSDAA/CRYPTO")
W=R/".claude/worktrees/p5-operating-consumer"
Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107"
O=Q/"operating-consumer-v1/lifetime-v1"
H=Q/"native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1"
D=Q/"paper-read-v1/read-data-contract-v1"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(["git","-C",str(W),*a]).decode("utf-8").strip()
head="7f8f60a5f7c8796b1debb4b45a83ecbab2fbd4b9"
assert git("rev-parse","HEAD")==head and not git("status","--porcelain")
pg=json.loads((O/"PG_OPERATING_FIXTURE_7F8_RECEIPT.json").read_text(encoding="utf-8"))
assert pg["exit"]==0 and pg["identity"]=="PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS" and pg["after"]["head"]==head
selectors=[
 "tests/unit/service/test_native_operating_composition.py::test_actual_collector_rechecks_reader_before_each_later_consumption",
 "tests/unit/service/test_native_operating_composition.py::test_actual_absent_source_stays_unknown_after_a_later_shadow",
 "tests/unit/service/test_operating_reader.py",
 "tests/unit/service/test_runtime_inputs.py::test_actual_intake_refuses_unstarted_registry_before_any_financial_mutation",
]
for selector in selectors:
    file,*names=selector.split("::")
    node=ast.parse((W/file).read_text(encoding="utf-8"))
    for name in names:node=next(n for n in node.body if getattr(n,"name",None)==name)
recp=R/".cache/integration/receipts/ROOT-HISTORICAL7-4404-ARM.json"
rec=json.loads(recp.read_text(encoding="utf-8"))
assert rec["exit"]==1 and rec["identity"]=="PROVEN_CLEAN_AND_UNCHANGED"
rawp=Path(rec["worktree"])/".cache/linux-gate/ROOT-HISTORICAL7-4404-ARM/run-0001/router-pytest-A.log"
raw=rawp.read_text(encoding="utf-8")
report=json.loads(next(x.removeprefix("LINUX-GATE-RESULT ") for x in raw.splitlines() if x.startswith("LINUX-GATE-RESULT ")))
assert report["complete"] and report["steps"]["pytest-A"]["report"]["outcomes"]=={"failed":1}
copy=R/".cache/integration/receipts/ROOT-HISTORICAL7-4404-ARM.router.log";copy.write_bytes(rawp.read_bytes())
result={"grade":"ACTUAL_NATIVE_SETUP_RED1_CLEAN_NO_SUBJECT_VERDICT","source":rec["before"]["head"],"receipt_sha256":sha(recp),"raw_sha256":sha(copy),"seconds":20.48,"report":report,"cause":"First new fixture called _real_clock_risk(tmp_path/risk) without making its required parent directory; Store correctly refused PATH_INVALID before the20k subject. Other6 uncollected.","owner":"Recon owns only new test mkdir repair plus prerequisite trace/lesson/currentPG; product4404/old113 exact.","limits":"Original historical1PASS is functional physical/custody proof using original ManualClock, not real-clock B3 scale acceptance. SystemClock20k control also not full B3 consumer-volume acceptance."}
rp=H/"ROOT_HISTORICAL7_SETUP_RED.json";rp.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
dw=R/".claude/worktrees/p5-paper-read-data"
assert subprocess.check_output(["git","-C",str(dw),"rev-parse","HEAD"]).decode().strip()=="dcd95bd02c5a6f28d24c1ebb14600cd1f959b889"
proofp=D/"SOURCE_PROOF_E11.json"
assert sha(proofp)=="34d5ad4c2cb9e67bdafb291c101de9523ed4d358e2c4bb23895a0f506c4cd838"
proof=json.loads(proofp.read_text(encoding="utf-8"))
for name,values in proof["source"].items():assert sha(dw/name)==values["after_sha256"]
assert sha(dw/proof["new_whole_test"]["path"])==proof["new_whole_test"]["sha256"]
review={"grade":"CLOSED0_SOURCE_ONLY_COMMITTED_READ_DATA_SCOPE","head":"dcd95bd02c5a6f28d24c1ebb14600cd1f959b889","reviewer":"Root01a187fc independent integrated batch","source_proof_sha256":sha(proofp),"read":"Exact two complete changed methods/diffs plus whole new7 test module and original read/physical/configuration callers previously preflighted under lease8a27579c.","checks":["One actual root capture at original short-circuit site after original lifetime checks; READ only compares exact actual5financial components, and READ accounted-root rejected","All nonREAD work still strict original fullRoot identity; no new await/retry/time rule/source or grant","Actual authenticated current READ DATA return remains registered physical source; no return copy accepted","Volatile-only stale configuration observation is removed for same Task; old proof never rebased, fresh configuration/ENTRY/Plans/Engine checks unchanged","New genuine GR1/S9/ACTIVE/heldWriter stable+actualClock+actualmarket controls; fivefinancial changes and originalOwner/Task/epoch/deadline/accountedREAD/physicalreturn/publicationcut checks remain","Original STATE fullRoot refusal preserved by genuine clock successor; original production/oldtests outside exact2nodes exact per archived inverse"],"limits":"Native7 and current PG pending, original finalACTIVE oracle/currentapprovedENTRY/fullruntime/fullphase not qualified. No product or test-only favorable operating facts."}
vp=D/"ROOT_READ_DATA_INTEGRATED_SOURCE_REVIEW.json";vp.write_text(json.dumps(review,indent=2)+"\n",encoding="utf-8",newline="\n")
stamp=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
h=R/"docs/HANDOFF.md";old=h.read_text(encoding="utf-8")
line=f"ANSWER {stamp} TO CLAUDE/UID/E11/RECON/ROOT: Operating fixture7f8 currentPG171 GREEN/CLEAN; START ONLY ROOT-OPERATING21-7F8-ARM failed+uncollected21 (9 later substitutions,2 absent-source,9 supplier,1 actualoldNone); retain actual19PASS and priorconstructor29 bounded, no replay19. Historical new7 actual setupRED1/CLEAN20.48s before subject, ROOT_HISTORICAL7_SETUP_RED SHA{sha(rp)}; missing risk directory, Recon NEWfixture repair active/product4404 unchanged/other6 uncollected. Original historical1PASS uses original ManualClock functional custody, not real-clock B3 scale acceptance. Root independent READ DATA integrated source review CLOSED0_SOURCE_ONLY dcd95bd0, ROOT_READ_DATA_INTEGRATED_SOURCE_REVIEW SHA{sha(vp)}; currentPG/native7 pending, no originalACTIVE waiver. E11 next read-only actualStore integrity/audit health source preflight underP5 S1/7.8; UID genuineJOURNAL and Claude SI9/7F continue."
new=old.replace("## Now (current entries only)\n","## Now (current entries only)\n\n"+line+"\n",1)
ls=new.splitlines()
for i,s in enumerate(ls):
    if s.startswith("| P5 actual operating-reader service composition |"):
        ls[i]="| P5 actual operating-reader service composition | Root01a187fc / UID samebatch review / win-naji | CURRENT product7bb, NEWfixture remedy7f8/currentPG171GREEN/CLEAN; ROOT-OPERATING21-7F8-ARM RUNNING only failed+uncollected21. Prior40 actual19PASS1fixtureFAIL/CLEAN retained; hostile callback refused, exact rawnamespace restoration repaired. SameUID integrated lifetime review pending. Fourhealth/approvedENTRY/default/fullunion/gates/merge/deploy/fullphase OPEN; E11 read-only actualStore health lease proposal active. |"
    if s.startswith("| P5 E13/E17 native reconciliation runtime |"):
        ls[i]="| P5 E13/E17 native reconciliation runtime | Recon SAME156 / Root native+review / win-naji | Original historical4404 ONE1PASS/CLEAN148.95s functional custody with original ManualClock, not real-clock scale acceptance. New7 actualsetupRED1/CLEAN20.48s: required risk dir absent before subject, other6uncollected; Recon onlyNEWfixture mkdir repair/currentPG active, product4404/old113 exact. Original14 retained. ActualB3 volume/hostile/historical-only/crossboot/otherrecord/default/fullgates/merge/deploy/phase OPEN. |"
assert h.read_text(encoding="utf-8")==old
h.write_text("\n".join(ls)+"\n",encoding="utf-8",newline="\n")
subprocess.run(["git","add","docs/HANDOFF.md"],cwd=R,check=True)
subprocess.run(["git","commit","-m","Qualify committed read source and dispatch remaining operating controls"],cwd=R,check=True)
subprocess.run(["git","push","origin","HEAD"],cwd=R,check=True)
subprocess.run(["C:/Python314/python.exe","-I","-B","-X","utf8",str(R/"_wf/claude-85437152/run_with_receipt.py"),str(W),"ROOT-OPERATING21-7F8-ARM","router-pytest","--leg","A","--label","ROOT-OPERATING21-7F8-ARM","--","-x",*selectors],cwd=R,check=True)
