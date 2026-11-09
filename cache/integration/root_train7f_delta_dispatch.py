from pathlib import Path
import ast,hashlib,json,subprocess
from datetime import UTC,datetime
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/c85-train7f"
Q=R/".cache/claude-85437152/train7-20261107/train7f"
head="d5187e9012b7a25860e3dc4b54da8b88e95365d0"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(["git","-C",str(W),*a]).decode("utf-8").strip()
assert git("rev-parse","HEAD")==head and not git("status","--porcelain")
recshas={}
for leg in ("A","B"):
    p=Q/f"PRE-train7f-d518-{leg}-receipt.json";d=json.loads(p.read_text(encoding="utf-8"))
    assert d["exit"]==0 and d["identity"]=="PROVEN_CLEAN_AND_UNCHANGED"
    assert d["before"]["head"]==d["after"]["head"]==head
    rawp=W/f".cache/linux-gate/PRE-train7f-d518-{leg}/run-0001/pytest-{leg}.log"
    lines=rawp.read_text(encoding="utf-8").splitlines()
    report=json.loads(next(s.removeprefix("LINUX-GATE-RESULT ") for s in lines if s.startswith("LINUX-GATE-RESULT ")))
    assert report["steps"][f"pytest-{leg}"]["report"]["outcomes"]=={"passed":8151}
    recshas[leg]=sha(p)
reviewp=Q/"REVIEW-train7f-integration.json"
review=json.loads(reviewp.read_text(encoding="utf-8"))
assert not any(x["confirmed"] for x in review["result"]["verified"]["results"])
assert any("NO_DEFECT"==x.get("verdict") for x in review["result"]["reviews"])
diff=git("diff","--name-only","2ea3da335",head,"--","src","tests").splitlines()
source=[s for s in diff if s.startswith("src/")]
assert len(source)==9
changed_tests=[p for p in diff if p.startswith("tests/") and Path(p).name.startswith("test_") and p.endswith(".py")]
selectors=["tests/architecture","tests/hardening"]+[p for p in changed_tests if not p.startswith(("tests/architecture/","tests/hardening/"))]
assert len(changed_tests)==12 and len(selectors)==12
for p in selectors:
    assert (W/p).exists()
    if p.endswith(".py"):
        ast.parse((W/p).read_text(encoding="utf-8"))
assert set(git("diff","--name-only","753351c5a","origin/main").splitlines()) <= {"AGENTS.md","docs/HANDOFF.md"}
packet={"grade":"QUALIFIED_CURRENT_MAIN_DELTA_TARGET_PACKET_NOT_FULLPHASE","head":head,"parent_target":"Existing TRAIN7E2ea3 ARM1983 retained; not replayed as current-main proof.","source_delta":source,"all_changed_test_inputs":diff[9:],"selectors":selectors,"selection":"Complete changed test modules from16 physical test-input files; original ARCH+all H1-H5, helpers/rules included in complete tracked snapshot. Relevant new main behavior all direct test modules selected. Full x86 focused8151 each side already qualified; current whole gate remains required. This target-delta pass is not a whole-phase acceptance.","focused_receipt_sha256":recshas,"integrated_review_sha256":sha(reviewp),"doc_note":"Independent verifier disproved lost serial-schedule task: canonical Full gate serial schedule row already carries later qualified source64fe/review/ARM116. No duplicate row or extra test needed.","operating_supplier":"Claude old026 focusedA already running; let it finish. Do not start isolated old026 B before unrelated TRAIN7F whole gate; current Root Store-health supplier will need coherent qualified A/B later, so carry component debt into that union rather than rerun a soon-changed source.","merge":"No final per-head ACK until exact current whole gate/native packet/review/actual PR heads. No router production or LIVE authorization."}
packetp=Q/"ROOT_TRAIN7F_TARGET_DELTA_PACKET.json";packetp.write_text(json.dumps(packet,indent=2)+"\n",encoding="utf-8",newline="\n")
H=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1"
rp=R/".cache/integration/receipts/ROOT-HISTORICAL7-9A9-ARM.json";rec=json.loads(rp.read_text(encoding="utf-8"))
assert rec["exit"]==0 and rec["identity"]=="PROVEN_CLEAN_AND_UNCHANGED"
rawp=Path(rec["worktree"])/".cache/linux-gate/ROOT-HISTORICAL7-9A9-ARM/run-0001/router-pytest-A.log";raw=rawp.read_text(encoding="utf-8")
report=json.loads(next(s.removeprefix("LINUX-GATE-RESULT ") for s in raw.splitlines() if s.startswith("LINUX-GATE-RESULT ")))
assert report["complete"] and report["steps"]["pytest-A"]["report"]["outcomes"]=={"passed":7}
copy=R/".cache/integration/receipts/ROOT-HISTORICAL7-9A9-ARM.router.log";copy.write_bytes(rawp.read_bytes())
result={"grade":"ACTUAL_NATIVE_NEW_HISTORICAL7_PASS_BOUNDED","head":rec["before"]["head"],"seconds":137.71,"receipt_sha256":sha(rp),"raw_sha256":sha(copy),"report":report,"scope":"Actual original Engine/OMS cause +20k metadata retention and four defining-origin negatives +two actualSource class-swap controls pass; earlier original113assert functional1PASS retained separately. Original two setup failures remain preserved. Not a real-clock B3 whole consumer-volume proof.","remaining":"Real SystemClock N1+four exact history interval negatives/scale, historical-only/crossboot/otherrecord/default/currentunion/fullgates/merge/deploy/phase OPEN."}
res=H/"ROOT_HISTORICAL_NEW7_NATIVE_PASS.json";res.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
hf=R/"docs/HANDOFF.md";old=hf.read_text(encoding="utf-8");stamp=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
line=f"ANSWER {stamp} TO CLAUDE: Read FULL01:35+router continuation and independently qualified focusedA8151/B8151 terminalGREEN/CLEAN exactd518/source9delta; integrated review reused, alleged lost serial row disproved by verifier (existing Full gate serial schedule row is later qualified status). Choose SHORTER target packet ROOT_TRAIN7F_TARGET_DELTA_PACKET SHA{sha(packetp)}: ARCH+allH1-H5+all10changed unit test modules (16physical test inputs/helper/rules carried in fullsnapshot). START ONLY ROOT-TRAIN7F-DELTA-ARM legB now; old7E ARM1983 retained, not wholecurrentphase proof. Let already-running old026 x86A finish; DEFER old026 isolatedB to current coherent Operating/Store-health union, start TRAIN7F serial whole gate NEXT on untouchedd518. No finalmergeACK before terminalwholegate/thisnative/currentheads. Root historicalnew7 now actual7PASS/CLEAN137.71s, ROOT_HISTORICAL_NEW7_NATIVE_PASS SHA{sha(res)}, originalfunctional1PASS retained/no replay. UID coherentMODELfixture/READ+Operating union and E11 Storehealth609/source20 controls active; SI9 key ABIa17/W1-W4 source continues. Whole5/6 OPEN."
text=old.replace("## Now (current entries only)\n","## Now (current entries only)\n\n"+line+"\n",1);ls=text.splitlines()
for i,s in enumerate(ls):
    if s.startswith("| P5 E13/E17 native reconciliation runtime |"):
        ls[i]="| P5 E13/E17 native reconciliation runtime | Recon SAME156 / Root native+review / win-naji | NEW7 actualPASS/CLEAN137.71s on9a9; originalhistorical113 functional1PASS retained, source4404 unchanged exceptNEWfixture repairs, bothsetupReds preserved. Root source review6496CLOSED0/currentPG159 qualified. RealSystemClock N1/fourhistoricalintervalnegatives/scale proposal ec1+fresh-time census75ce underRoot review; no actual B3 wallclock/volume proof. Historical-only/crossboot/otherrecord/default/union/fullgates/merge/deploy/phase OPEN. |"
    if s.startswith("- ٥ و٦ ما زالتا مفتوحتين:"):
        ls[i]="- ٥ و٦ ما زالتا مفتوحتين: نجحت٧حالات قراءةPAPER و٧ضوابط مصالحة إضافية علىالراوتر، وربط حالة التشغيل مؤهل٤٠حالة مع إقفال مراجعته. TRAIN7F نجح٨٬١٥١في كلجزء ومراجعته المتكاملة سليمة؛ فحص تغييراته علىARM والبوابة الشاملة تاليان. أوامرPAPERواستعادتها وصحةStoreوتهيئةSI9 والدمج والنشر والقبول النهائي باقية."
assert hf.read_text(encoding="utf-8")==old;hf.write_text("\n".join(ls)+"\n",encoding="utf-8",newline="\n")
subprocess.run(["git","add","docs/HANDOFF.md"],cwd=R,check=True);subprocess.run(["git","commit","-m","Qualify TRAIN7F target delta and record historical controls pass"],cwd=R,check=True);subprocess.run(["git","push","origin","HEAD"],cwd=R,check=True)
subprocess.run(["C:/Python314/python.exe","-I","-B","-X","utf8",str(R/"_wf/codex-01a187fc/watch_inbox.py"),"--ack"],cwd=R,check=True)
assert git("rev-parse","HEAD")==head and not git("status","--porcelain")
subprocess.run(["C:/Python314/python.exe","-I","-B","-X","utf8",str(R/"_wf/claude-85437152/run_with_receipt.py"),str(W),"ROOT-TRAIN7F-DELTA-ARM","router-pytest","--leg","B","--label","ROOT-TRAIN7F-DELTA-ARM","--","-x",*selectors],cwd=R,check=True)
