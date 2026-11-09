from pathlib import Path
import ast,hashlib,json,subprocess
from datetime import UTC,datetime
R=Path("C:/Users/NSDAA/CRYPTO");Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107"
H=Q/"native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1"
D=Q/"paper-read-v1/read-data-contract-v1";O=Q/"operating-consumer-v1/lifetime-v1"
W=R/".claude/worktrees/p5-native-reconciliation-runtime";DW=R/".claude/worktrees/p5-paper-read-data"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(w,*args):return subprocess.check_output(["git","-C",str(w),*args]).decode("utf-8").strip()
head="0b3d9e74371abb1ace0b57001efc09d0c847dd17"
assert git(W,"rev-parse","HEAD")==head and not git(W,"status","--porcelain")
scopep=H/"HISTORICAL_NEW7_0B3_SCOPE.json";assert sha(scopep)=="d5e96d6cce479b6875cdb8c666331e73747200e062b9a8cafb0741cce6fd37e4"
scope=json.loads(scopep.read_text(encoding="utf-8"))
for path,value in scope["test_files_sha256"].items():assert sha(W/path)==value
manifest=json.loads((H/"HISTORICAL_4404_CURRENT.json").read_text(encoding="utf-8"))
for path,value in manifest["files"].items():
    if path.startswith("src/"):assert sha(W/path)==value
for item in scope["nodes"]:
    tree=ast.parse((W/item["file"]).read_text(encoding="utf-8"))
    node=next(n for n in tree.body if getattr(n,"name",None)==item["node"])
    assert hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest()==item["ast_sha256"]
    assert "request" not in item["parameter_names"]
pgp=H/"historical-new7-fixture-pg/PG_RECEIPT.json"
assert sha(pgp)=="af3d9575fea25390c6cca6fdee980021ab383bbb8f6704beab37b6104ae70cec"
pg=json.loads(pgp.read_text(encoding="utf-8"));assert pg["exit"]==0 and not pg["identity_exact"]
eqp=H/"HISTORICAL_NEW7_FIXTURE_AUX_DOC_EQUIVALENCE.json"
assert sha(eqp)=="5194b155bf6bce1187ab0d82e2d558cabc0a5b0e2d255d8ab303e1d5d6cbece5"
eq=json.loads(eqp.read_text(encoding="utf-8"))
assert eq["underlying_pregate_exit"]==0 and eq["all_HEAD_tree_index_status_source_tool_plan_mergebase_decision_fields_exact"]
later=set(git(R,"diff","--name-only",eq["only_different_identity_field"]["origin_main"][1],"HEAD").splitlines())
assert later <= {"AGENTS.md","docs/HANDOFF.md"}
qualification={"grade":"ROOT_QUALIFIED_FIXED_NEW7_SOURCE_AND_AUX_DOC_EQUIVALENCE","head":head,"underlying_pg159_exit":0,"original_wrapper_identity_false_preserved":True,"auxiliary_diff_is_docs_only":sorted(later),"source_tool_plans_test_AST_held":True,"review":"Only mkdir0700 in two NEW fixtures before original helper; old assertions/payloads/guards/product4404 and whole receiver exact. Original1PASS functional clock limit retained, no replay.","remaining":"Actual B3 realclock/volume/hostile/historical-only/crossboot/default/fullphase OPEN"}
(H/"ROOT_CORRECTED7_SOURCE_QUALIFICATION.json").write_text(json.dumps(qualification,indent=2)+"\n",encoding="utf-8",newline="\n")
rvp=O/"RECON_SAME_BATCH_LIFETIME_REVIEW_CLOSED0_SOURCE.json"
assert sha(rvp)=="bcb612b56f6f3626340d2784aefe2bd80fe8dc53e0227980ae6fdb9d08cd66d9"
recp=R/".cache/integration/receipts/ROOT-READ-DATA7-DCD-ARM.json";rec=json.loads(recp.read_text(encoding="utf-8"))
assert rec["exit"]==0 and rec["identity"]=="PROVEN_CLEAN_AND_UNCHANGED"
rawp=DW/".cache/linux-gate/ROOT-READ-DATA7-DCD-ARM/run-0001/router-pytest-A.log";raw=rawp.read_text(encoding="utf-8")
report=json.loads(next(s.removeprefix("LINUX-GATE-RESULT ") for s in raw.splitlines() if s.startswith("LINUX-GATE-RESULT ")))
assert report["complete"] and report["steps"]["pytest-A"]["report"]["outcomes"]=={"passed":7}
copy=R/".cache/integration/receipts/ROOT-READ-DATA7-DCD-ARM.router.log";copy.write_bytes(rawp.read_bytes())
result={"grade":"ACTUAL_NATIVE_COMMITTED_READ_DATA7_PASS_BOUNDED","source":rec["before"]["head"],"receipt_sha256":sha(recp),"raw_sha256":sha(copy),"seconds":263.29,"report":report,"scope":"Stable genuine ACTIVE and original clock/market successor DATA cases pass; original financial components/owner/Task/epoch/deadline/physicalreturn/publicationcut/nonREAD fullRoot guard controls pass. Stale configuration observation remains unavailable, no ENTRY grant.","review":"Root integrated source CLOSED0_SOURCE_ONLY; currentPG171GREEN/CLEAN. Original44/104/107 not replayed.","remaining":"Original finalACTIVE/currentapprovedENTRY/default/factory/currentunion/fullgates/merge/deploy/phase OPEN"}
rp=D/"ROOT_READ_DATA7_NATIVE_PASS.json";rp.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
stamp=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
answer=f"ANSWER {stamp} TO CLAUDE/UID/E11/RECON/ROOT: Actual READ DATA7 dcd terminal GREEN7/CLEAN263.29s, ROOT_READ_DATA7_NATIVE_PASS SHA{sha(rp)}; genuine stable/clock/market DATA plus restrictive financial/Task/epoch/deadline/physicalreturn/cut/STATE guards passed, no stale CFG/ENTRY grant. Release dcd nativefreeze; sourceHF-only result carrier next. Operating lifetime SAME independent review CLOSED0_SOURCE_ONLY bcb612b5 plus40distinct native qualified; oldOPEN1/fixtureRED retained, no fullphase credit. START ONLY ROOT-HISTORICAL7-0B3-ARM corrected failed+uncollected7, source4404 product exact, PG159 exit0/originalauxidentityfalse+independentdoc-equivalence preserved, no oldONE/14 replay. UID actualJOURNAL and E11 actualStorehealth source continue; Claude SI9/7F continue. Original finalACTIVE/approvedENTRY/default/fullcurrentgate/merge/deploy/5/6 OPEN."
for base in (R,DW):
    hp=base/"docs/HANDOFF.md";old=hp.read_text(encoding="utf-8")
    text=old.replace("## Now (current entries only)\n","## Now (current entries only)\n\n"+answer+"\n",1);ls=text.splitlines()
    for i,s in enumerate(ls):
        if s.startswith("| P5 actual operating-reader service composition |"):
            ls[i]="| P5 actual operating-reader service composition | Root01a187fc source / Recon samebatch review / win-naji | BOUNDED delivery: currentproduct7bb/fixture7f8/HF0d6, PG171GREEN/CLEAN; actual21PASS+prior19 on equal product/oldAST =40distinct, not fresh40. SAME integrated review bcb612b5 CLOSED0_SOURCE_ONLY; oldOPEN1/fixtureRED retained. E11 actualStorehealth source active. Fourhealth/genuineENTRY/default/union/fullgates/merge/deploy/fullphase OPEN. |"
        if s.startswith("| P5 E13/E17 native reconciliation runtime |"):
            ls[i]="| P5 E13/E17 native reconciliation runtime | Recon SAME156 / Root native+review / win-naji | CURRENT ROOT-HISTORICAL7-0B3-ARM RUNNING corrected failed+uncollected7, onlyNEW2 mkdir fixtures; product4404/old113/whole receiver exact. PG159 exit0 plus qualified auxiliary docs-only movement, original wrapperfalse retained. Original1PASS functional ManualClock, old14 distinct retained. ActualB3 realclock/volume/hostile/historical-only/crossboot/otherrecord/default/fullgates/merge/deploy/phase OPEN. |"
        if s.startswith("- ٥ و٦ ما زالتا مفتوحتين:"):
            ls[i]="- ٥ و٦ ما زالتا مفتوحتين: نجحت٧حالات قراءةPAPER الجديدة علىالراوتر، واكتملت مراجعة ربط حالة التشغيل مع٤٠حالة مؤهلة عبر فحصين؛ نتيجة المصالحة الأصلية ناجحة وضوابطها الإضافية تحت الفحص. يجري إكمال أوامرPAPERواستعادتها وصحةStoreوتهيئةSI9وفحصTRAIN7F. الدمج والبوابات الشاملة والنشر والقبول النهائي باقية."
    if base==R:
        row="| P5 native committed PAPER read DATA | E11 source / Root integrated review+native / win-naji | Source dcd PG171GREEN/CLEAN and Root review CLOSED0; actual7PASS/CLEAN263.29s result in paper-read-v1/read-data-contract-v1. Genuine stable/clock/market DATA keeps no stale CFG/ENTRY grant; financial/physical/Task/epoch/deadline/STATE strict guards qualified. Original44/104/107 reused unchanged, not replayed. Original finalACTIVE/approvedENTRY/default/union/fullgates/merge/deploy/phase OPEN. |"
        if not any(s.startswith("| P5 native committed PAPER read DATA |") for s in ls):
            board=next(i for i,s in enumerate(ls) if s.startswith("## Work board ("))
            sep=next(i for i in range(board+1,len(ls)) if ls[i]=="|---|---|---|")
            ls.insert(sep+1,row)
    assert hp.read_text(encoding="utf-8")==old;hp.write_text("\n".join(ls)+"\n",encoding="utf-8",newline="\n")
    subprocess.run(["git","add","docs/HANDOFF.md"],cwd=base,check=True)
    subprocess.run(["git","commit","-m","Record native committed PAPER read pass and operating review closure"],cwd=base,check=True)
    subprocess.run(["git","push","origin","HEAD"],cwd=base,check=True)
assert git(W,"rev-parse","HEAD")==head and not git(W,"status","--porcelain")
subprocess.run(["C:/Python314/python.exe","-I","-B","-X","utf8",str(R/"_wf/claude-85437152/run_with_receipt.py"),str(W),"ROOT-HISTORICAL7-0B3-ARM","router-pytest","--leg","A","--label","ROOT-HISTORICAL7-0B3-ARM","--","-x",*scope["selectors_in_order"]],cwd=R,check=True)
