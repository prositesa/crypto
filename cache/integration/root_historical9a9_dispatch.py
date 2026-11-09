from pathlib import Path
import ast,hashlib,json,subprocess
from datetime import UTC,datetime
R=Path("C:/Users/NSDAA/CRYPTO");Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107"
H=Q/"native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1"
J=Q/"native-paper-entry-preflight-v1/machine-journal-v1"
W=R/".claude/worktrees/p5-native-reconciliation-runtime";JW=R/".claude/worktrees/p5-paper-primary-journal"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(w,*a):return subprocess.check_output(["git","-C",str(w),*a]).decode("utf-8").strip()
head="9a9be43e8eaba608e985809f4638006bdb475673"
assert git(W,"rev-parse","HEAD")==head and not git(W,"status","--porcelain")
sp=H/"HISTORICAL_NEW7_9A9_SCOPE.json";assert sha(sp)=="0c524d8138757053a77c6c2627e39129adfd739578af32ff6030ccde935df3ce"
scope=json.loads(sp.read_text(encoding="utf-8"))
for p,value in scope["test_files_sha256"].items():assert sha(W/p)==value
manifest=json.loads((H/"HISTORICAL_4404_CURRENT.json").read_text(encoding="utf-8"))
for p,value in manifest["files"].items():
    if p.startswith("src/"):assert sha(W/p)==value
for item in scope["nodes"]:
    n=next(n for n in ast.parse((W/item["file"]).read_text(encoding="utf-8")).body if getattr(n,"name",None)==item["node"])
    assert hashlib.sha256(ast.dump(n,include_attributes=False).encode()).hexdigest()==item["ast_sha256"]
    assert "request" not in item["parameter_names"]
pgp=H/"historical-new7-shallow-pg/PG_RECEIPT.json";assert sha(pgp)=="bdba0657a4078179bf88d168d6b284140ad9d678174cf15e87b1d07f092f042e"
pg=json.loads(pgp.read_text(encoding="utf-8"));assert pg["exit"]==0 and not pg["identity_exact"]
eqp=H/"HISTORICAL_NEW7_SHALLOW_AUX_EQUIVALENCE.json";assert sha(eqp)=="7683e8d168ea5341edf8caad28c7459560d79b3faa92cac4456f9d523a60f315"
eq=json.loads(eqp.read_text(encoding="utf-8"))
assert set(git(R,"diff","--name-only","eb70855eb","3bc2da062").splitlines())=={"docs/HANDOFF.md"}
assert set(git(R,"diff","--name-only","3bc2da062","HEAD").splitlines()) <= {"AGENTS.md","docs/HANDOFF.md"}
qualification={"grade":"ROOT_QUALIFIED_SHALLOW_FIX_AND_PG_AUX_DOC_EQUIVALENCE","head":head,"underlying_static159_exit":0,"original_wrapper_identity_false_preserved":True,"main_eb70855_to_3bc2da0_only":"docs/HANDOFF.md","later_main_non_docs":False,"source_review":"Only shallow reconstruction of NEW declared request fields before exact strict OrderRequest validation/STP override. Product4404/allreceiver/oldsharedfixture preserved. Original two setup failures retained, no 20k subject pass claimed.","next":"Only corrected failed+uncollected7; originalONE/old14 not selected."}
(H/"ROOT_9A9_SOURCE_QUALIFICATION.json").write_text(json.dumps(qualification,indent=2)+"\n",encoding="utf-8",newline="\n")
rp=R/".cache/integration/receipts/ROOT-JOURNAL-MODEL6-419-ARM.json";rec=json.loads(rp.read_text(encoding="utf-8"))
assert rec["exit"]==1 and rec["identity"]=="PROVEN_CLEAN_AND_UNCHANGED"
rawp=JW/".cache/linux-gate/ROOT-JOURNAL-MODEL6-419-ARM/run-0001/router-pytest-A.log"
raw=rawp.read_text(encoding="utf-8");report=json.loads(next(s.removeprefix("LINUX-GATE-RESULT ") for s in raw.splitlines() if s.startswith("LINUX-GATE-RESULT ")))
assert report["complete"] and report["steps"]["pytest-A"]["report"]["outcomes"]=={"failed":1}
copy=R/".cache/integration/receipts/ROOT-JOURNAL-MODEL6-419-ARM.router.log";copy.write_bytes(rawp.read_bytes())
result={"grade":"ACTUAL_NATIVE_MODEL_SETUP_RED1_CLEAN","source":rec["before"]["head"],"receipt_sha256":sha(rp),"raw_sha256":sha(copy),"seconds":9.32,"report":report,"cause":"NEW MODEL helper manually installs reserved/dispatched ledger into financial root without matching actual decision receipts. Original encode_paper_root -> durable_state financial H1 guard correctly refuses before first subject; other5 uncollected.","review_disposition":"Prior MODEL source math review is bounded/does not qualify malformed fixture. Integrated delta remains OPEN pending genuine existing P4 committed receipt fixture and native retry; full physical actor batch review remains pending.","owner_next":"UID NEW helper only: actual original P4 prepare/decision receipt +original dispatch transition, no manufactured passing Root/approval/guard waiver. Ordinary qualified READ/Operating union before actual native8; preserve old419/nativeRED."}
res=J/"ROOT_JOURNAL_MODEL6_SETUP_RED.json";res.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
stamp=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC");h=R/"docs/HANDOFF.md";old=h.read_text(encoding="utf-8")
line=f"ANSWER {stamp} TO RECON/UID/E11/CLAUDE/ROOT: START ONLY ROOT-HISTORICAL7-9A9-ARM corrected failed+uncollected7, exact9a9/source4404/old113 intact; currentPG159exit0+Root qualified docs-only auxiliary equivalence, wrapperfalse preserved. Newfixture shallow native fields correct, no originalONE/old14 replay. JOURNAL MODEL6 actualsetupRED1/CLEAN9.32s, ROOT_JOURNAL_MODEL6_SETUP_RED SHA{sha(res)}; original financialH1 receipt guard correctly refused hand-installed ledger without actual decision receipts before subject. UID onlyNEW coherent originalP4 receipt fixture repair/qualifiedREAD+Operating ordinaryunion next; no math guard waiver/native8 acceptance. READ7PASS/lifetime40reviewclosed retained; actualStore health and SI9 key owners/source continue. Whole5/6 OPEN."
new=old.replace("## Now (current entries only)\n","## Now (current entries only)\n\n"+line+"\n",1);ls=new.splitlines()
for i,s in enumerate(ls):
    if s.startswith("| P5 E13/E17 native reconciliation runtime |"):
        ls[i]="| P5 E13/E17 native reconciliation runtime | Recon SAME156 / Root native+review / win-naji | ROOT-HISTORICAL7-9A9-ARM RUNNING only corrected failed+uncollected7; NEWfixture mkdir+shallow native fields fixed, product4404/old113/receiver exact. PG159exit0 plus docs-only auxiliary identity qualification; prior two setupReds retained. Original1PASS functionalManualClock/old14 retained. ActualB3 realclock/volume/hostile/historical-only/crossboot/default/fullgates/merge/deploy/phase OPEN. |"
    if s.startswith("| Native PAPER actual admission and actor |"):
        ls[i]="| Native PAPER actual admission and actor | UID Journal source / Root consumer+review+native / win-naji; SAME PR164 | JOURNAL419 currentPG171GREEN/CLEAN; MODEL6 actualsetupRED1/CLEAN9.32s, original financialH1 guard rejects NEW fixture ledger without actual decision receipts. UID NEW coherent originalP4 receipt fixture fix +qualifiedREAD/Operating union next; MODEL math/physical integrated review and native6+8 pending. Prior44/READ7/Operating40 kept bounded. ApprovedENTRY/actualFULL/TX2/O2/restart/ACK-fill/TWAP/default/fullgates/merge/deploy/phase OPEN. |"
assert h.read_text(encoding="utf-8")==old;h.write_text("\n".join(ls)+"\n",encoding="utf-8",newline="\n")
subprocess.run(["git","add","docs/HANDOFF.md"],cwd=R,check=True);subprocess.run(["git","commit","-m","Preserve journal fixture refusal and qualify historical shallow fix"],cwd=R,check=True);subprocess.run(["git","push","origin","HEAD"],cwd=R,check=True)
subprocess.run(["C:/Python314/python.exe","-I","-B","-X","utf8",str(R/"_wf/claude-85437152/run_with_receipt.py"),str(W),"ROOT-HISTORICAL7-9A9-ARM","router-pytest","--leg","A","--label","ROOT-HISTORICAL7-9A9-ARM","--","-x",*scope["selectors_in_order"]],cwd=R,check=True)
