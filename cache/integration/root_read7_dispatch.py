from pathlib import Path
import ast,hashlib,json,subprocess
from datetime import UTC,datetime
R=Path("C:/Users/NSDAA/CRYPTO");Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107"
O=Q/"operating-consumer-v1/lifetime-v1";D=Q/"paper-read-v1/read-data-contract-v1"
W=R/".claude/worktrees/p5-paper-read-data";OW=R/".claude/worktrees/p5-operating-consumer"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(w,*a):return subprocess.check_output(["git","-C",str(w),*a]).decode("utf-8").strip()
head="dcd95bd02c5a6f28d24c1ebb14600cd1f959b889"
assert git(W,"rev-parse","HEAD")==head and not git(W,"status","--porcelain")
pgp=D/"PG_READ_DATA_DCD_RECEIPT.json"
assert sha(pgp)=="f3f923ebb730dccad666b7cfbab7b7c2cc57aadcb4862d31fa807910ed378764"
pg=json.loads(pgp.read_text(encoding="utf-8"))
assert pg["exit"]==0 and pg["identity"]=="PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS" and pg["after"]["head"]==head
review=json.loads((D/"ROOT_READ_DATA_INTEGRATED_SOURCE_REVIEW.json").read_text(encoding="utf-8"))
assert review["head"]==head and review["grade"]=="CLOSED0_SOURCE_ONLY_COMMITTED_READ_DATA_SCOPE"
proof=json.loads((D/"SOURCE_PROOF_E11.json").read_text(encoding="utf-8"))
for p,item in proof["source"].items():assert sha(W/p)==item["after_sha256"]
assert sha(W/proof["new_whole_test"]["path"])==proof["new_whole_test"]["sha256"]
selectors=json.loads((D/"NEW_SELECTORS_E11.json").read_text(encoding="utf-8"))
assert selectors==proof["new_whole_test"]["selectors"] and len(selectors)==7
for sel in selectors:
    file,method=sel.split("::");name=method.split("[")[0]
    node=next(n for n in ast.parse((W/file).read_text(encoding="utf-8")).body if getattr(n,"name",None)==name)
    for d in node.decorator_list:
        if isinstance(d,ast.Call) and d.args and isinstance(d.args[0],ast.Constant):
            if isinstance(d.args[0].value,str):assert "request" not in d.args[0].value.split(",")
recp=R/".cache/integration/receipts/ROOT-OPERATING21-7F8-ARM.json"
rec=json.loads(recp.read_text(encoding="utf-8"))
assert rec["exit"]==0 and rec["identity"]=="PROVEN_CLEAN_AND_UNCHANGED"
rawp=OW/".cache/linux-gate/ROOT-OPERATING21-7F8-ARM/run-0001/router-pytest-A.log";raw=rawp.read_text(encoding="utf-8")
report=json.loads(next(s.removeprefix("LINUX-GATE-RESULT ") for s in raw.splitlines() if s.startswith("LINUX-GATE-RESULT ")))
assert report["complete"] and report["steps"]["pytest-A"]["report"]["outcomes"]=={"passed":21}
copy=R/".cache/integration/receipts/ROOT-OPERATING21-7F8-ARM.router.log";copy.write_bytes(rawp.read_bytes())
changes=git(OW,"diff","--name-only","7bba8d029afbea8bec3767a65e83d515587aeadc","7f8f60a5f7c8796b1debb4b45a83ecbab2fbd4b9").splitlines()
assert set(changes)=={"AGENTS.md","docs/HANDOFF.md","tests/unit/service/test_native_operating_composition.py"}
subject="tests/unit/service/test_native_operating_composition.py"
old=ast.parse(git(OW,"show","7bba8d029afbea8bec3767a65e83d515587aeadc:"+subject))
new=ast.parse((OW/subject).read_text(encoding="utf-8"))
changed={"test_actual_collector_rechecks_reader_before_each_later_consumption","test_actual_absent_source_stays_unknown_after_a_later_shadow"}
assert [ast.dump(n,include_attributes=False) for n in old.body if getattr(n,"name",None) not in changed]==[ast.dump(n,include_attributes=False) for n in new.body if getattr(n,"name",None) not in changed]
result={"grade":"ACTUAL_NATIVE21_PASS_PLUS_SOURCE_EQUIVALENT_PRIOR19","source":rec["before"]["head"],"receipt_sha256":sha(recp),"raw_sha256":sha(copy),"seconds":29.85,"report":report,"qualification":"21 actual PASS + earlier7bb first19PASS =40 distinct qualified, NOT a fresh40 run. All product files byteexact7bb; original passed19 AST/helpers unchanged, only2new fixture functions repaired with exact rawnamespace restore. Original RED and constructor29 kept separately.","review":"SAME lifetime OPEN1 review explicitly transferred from busy UID to nonauthor Recon at natural frozenPG checkpoint, no duplicate review; before merge required.","remaining":"Actual4health producers, genuineapprovedENTRY/fullactor/default/currentfullgates/merge/deploy/fullphaseOPEN."}
rp=O/"ROOT_NATIVE21_AND_DISTINCT40_RESULT.json";rp.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
stamp=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
answer=f"ANSWER {stamp} TO CLAUDE/UID/RECON/E11/ROOT: Operating remaining21 actual GREEN/CLEAN29.85s at7f8; ROOT_NATIVE21_AND_DISTINCT40_RESULT SHA{sha(rp)}. Together with first19 at7bb this qualifies40 distinct controls, notfresh40; all product bytes and old19 AST/helpers exact, original fixtureRED retained. SAME lifetime review transferred explicitly UID -> nonauthor Recon during frozenPG checkpoint so UID finishes actual JOURNAL; no duplicate review/nativewait. START ONLY ROOT-READ-DATA7-DCD-ARM stableFIRST then actualclock/market and restrictivecontrols, exactdcd/currentPG171CLEAN f3f923eb/ONEreview CLOSED0; no original44/104/107 replay or finalACTIVE waiver. Recon corrected7 fixture0b3 currentPGpending; E11 actualStore health preflight active. Whole5/6/default/fullgate/merge/deploy acceptance remain OPEN."
for base in (R,OW):
    hp=base/"docs/HANDOFF.md";prior=hp.read_text(encoding="utf-8")
    text=prior.replace("## Now (current entries only)\n","## Now (current entries only)\n\n"+answer+"\n",1)
    ls=text.splitlines()
    for i,s in enumerate(ls):
        if s.startswith("| P5 actual operating-reader service composition |"):
            ls[i]="| P5 actual operating-reader service composition | Root01a187fc source / Recon samebatch lifetime review / win-naji | Currentproduct7bb/fixture7f8 currentPG171GREEN/CLEAN. Actual21PASS29.85s +original19PASS/source-equivalent =40distinct qualified, NOT fresh40; originalfixtureRED preserved, allproduct/old19AST exact. SAMEreview moved frombusyUID toRecon; no duplicate or merge beforeclosure. Actual4health/genuineENTRY/default/union/fullgates/merge/deploy/fullphase OPEN; E11 Store health readonly preflight active. |"
        if s.startswith("- ٥ و٦ ما زالتا مفتوحتين:"):
            ls[i]="- ٥ و٦ ما زالتا مفتوحتين: اكتمل فحص ربط قراءة حالة التشغيل٤٠حالة عبر فحصين مع حفظ إصلاح الاختبار، ونتيجة المصالحة الأصلية ناجحة. فحص إصلاح قراءةPAPER الجديد٧حالات بدأ علىالراوتر؛ أوامرPAPERواستعادتها وتهيئةSI9 وتجميعTRAIN7F مستمرة بالتوازي. البوابات الشاملة والدمج والنشر والقبول الكامل باقية."
    assert hp.read_text(encoding="utf-8")==prior;hp.write_text("\n".join(ls)+"\n",encoding="utf-8",newline="\n")
    subprocess.run(["git","add","docs/HANDOFF.md"],cwd=base,check=True)
    subprocess.run(["git","commit","-m","Record operating lifetime native qualification and READ packet"],cwd=base,check=True)
    subprocess.run(["git","push","origin","HEAD"],cwd=base,check=True)
assert git(W,"rev-parse","HEAD")==head and not git(W,"status","--porcelain")
subprocess.run(["C:/Python314/python.exe","-I","-B","-X","utf8",str(R/"_wf/claude-85437152/run_with_receipt.py"),str(W),"ROOT-READ-DATA7-DCD-ARM","router-pytest","--leg","A","--label","ROOT-READ-DATA7-DCD-ARM","--","-x",*selectors],cwd=R,check=True)
