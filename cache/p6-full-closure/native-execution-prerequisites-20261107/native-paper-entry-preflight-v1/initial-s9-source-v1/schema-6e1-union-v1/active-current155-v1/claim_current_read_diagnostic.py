from pathlib import Path
import ast
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-issuer'
Q=Path(__file__).parent/'current-read-frontier-v1';Q.mkdir(exist_ok=True)
BASE='107ecadb28527d1484d083fe0ec6e4ff4c544c40'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==BASE
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W).strip()
rp=R/'.cache/integration/receipts/ROOT-GENUINE-ACTIVE-107-ARM.json';rb=rp.read_bytes();r=json.loads(rb)
assert r['exit']==1 and r['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
assert r['before']['head']==r['after']['head']==BASE
raw=W/'.cache/linux-gate/ROOT-GENUINE-ACTIVE-107-ARM/run-0001/router-pytest-A.log';rawb=raw.read_bytes()
assert b'1 failed in 72.41s' in rawb
source=W/'src/trader/risk/native_paper.py';tree=ast.parse(source.read_text(encoding='utf-8'))
codepins={}
for cls,name in [('NativePaperWork','check'),('NativePaperRiskRepository','_capture_root')]:
    c=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==cls)
    f=next(n for n in c.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name)
    codepins[cls+'.'+name]={'line':f.lineno,'AST_sha256':hashlib.sha256(ast.dump(f).encode()).hexdigest()}
record={'grade':'ACTUAL_NATIVE_RED_SUBJECT_FINAL_CURRENT_READ_NOT_SETUP','source':BASE,'receipt_sha256':hashlib.sha256(rb).hexdigest(),'raw_sha256':hashlib.sha256(rawb).hexdigest(),'raw':str(raw),'result':'1FAIL72.41s/0PASS/CLEAN/complete/aarch64Py3.14.8','frontier':'test598 final current_read->owner.capture_source_async->Runtime._capture->_observe->Store._capture_native_work.read1162->NativePaperWork.check1296 lifetime/root/task changed','earlier_oracles_reached':'realGR1/S9/ACTIVE FULL/audit/event/digest/selectedfees/money/ledger conserved; initialsameTasksourcecaptureACTIVE; actualnativePaperhub/HTTPWS/fundingcut/currentstate oracles beforefinalcurrentread; NOTwholecasePASS','not_cleanup':'raw onlyoneFAIL/no teardownERROR, actualclock/runtime/source physical cleanup completed','guard_facts':'check(caller=False), taskclause notapplicable; exact failing lifetime/config/rootpredicate UNKNOWN untilactualfixedframe measurement; no laterrecapture called original','preserved':'allold7nativePASS/component receipts/source reviews/currentPG107; no nativeacceptance upgrade or guard/budgetchange'}
(Q/'ACTUAL_107_RED_RESULT.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
proposal={'grade':'TEST_ONLY_FIXED2_ORIGINAL_CODES_BEFORE_EDIT','source':BASE,'codepins':codepins,'scope':'ONLYown test_native_paper_initial_state.py newboundedhelper/imports/withitem aroundUNCHANGED final current_read; allold7/allACTIVEoracles/schedule/deadlines/products exact','events':'LOCAL Work.check START/LINE and Repo._capture_root RETURN only, no unsupportedUNWIND/globalprofiler','original_measurement':'Root RETURN callback ONLY when originaldirect caller frame code IS check. Compare actualreturnedimmutableRoot with exactoriginal stored work._before or_accounted_root; rootisexpected/clock/market/books/head/receipts/contexts/records identitybools ONLY, no Root/frame/object retention/dump; no _capture_root/controller reread. Correlate ephemeralscalarframeid+thread/callindex. At exactoriginalraiseLINE collect8directlifetimebools+caller flag beforecleanup; no suppliedgetter/Taskcall whenFalse.','caps':'64checkcalls/256scalarrecords; missing/mismatched/directcallerfailure/overflow UNKNOWN. Eventcallback outputsbool/scalar only andsameerrorbare-raise afterexactexceptionframe match; toolbeforeafter cleanup mandatory.','guard':'strictRoot/lifetime/Task/currentness remainEXACT; diagnosticnotfix/performance/ENTRYauthority','native':'UNRUN/RootfailedONEonly afterproof/statics/currentPG/samedelta review; ifnofire causeUNKNOWN','owner':'E11/e11_takeover/win-naji same149; newgenuineentrytemp c6 parked/no edit; no Runtime/native_paper/Root5a2/UIDpath edit'}
(Q/'DIAGNOSTIC_PROPOSAL.json').write_text(json.dumps(proposal,indent=2)+'\n',encoding='utf-8')
p=W/'docs/HANDOFF.md';b=p.read_bytes();lines=b.decode('utf-8').splitlines()
changes=[
('- E11: المسار الجديد GR1→S9→ACTIVE→مصدر PAPER الحالي محفوظ،', '- E11: الاختبار الحقيقي ACTIVE107 توقف في القراءة الأخيرة بعد تحقق تفعيل FULL والسوق والتمويل وحفظ المال؛ النتيجة فشل واحد محفوظ، وليست نجاحًا كاملًا. نشخّص شرط المالك أو الجذر في المنفذ الأصلي دون تغيير الحماية أو المهل. اختبار الدخول الجديد معزول ومحفوظ أثناء إصلاح الإخفاق الحالي؛ السبعة السابقة لا تعاد.'),
('E11 / e11_takeover / win-naji CURRENT SAME149 ACTIVE_CURRENT155 COHERENT_SOURCE_FROZEN', 'E11 / e11_takeover / win-naji CURRENT SAME149 ACTUAL_ACTIVE107_RED1 FINAL_CURRENT_READ diagnosticCLAIM BEFORECODE. RootofficialROOT-GENUINE-ACTIVE-107-ARM strict1FAIL72.41s/0PASS/CLEAN/complete actual107/currentPG/reviews retained. NOTsetup orcleanup: allpriorrealGR1/S9/ACTIVEFULL/audit/event/digest/fees/conservation/nativehubHTTPWS/fundingoracles reached; finaltest598 capture_source_async ->Store.read1162 ->Work.check1296 lifetime/root/task guard. CallerFalse =>Taskclauseinapplicable; exactotherpredicateUNKNOWN/no rootguess/recapture/waiver. Saved current-read-frontier-v1 ACTUAL_107_RED_RESULT+DIAGNOSTIC_PROPOSAL beforeedit. RootRELEASE TESTONLY fixedoriginal2Code localSTART/LINE/check +RETURN/_capture_root directcaller; actualreturn->expectedroot immutableidentitybools,8directlifetimebools beforeexactraise; caps64/256/UNKNOWN/noframeRootretention/dump/no globalprofiler, sameerrorbare-raise beforecleanup/toolownershipretire. Onlynewhelper/imports/withitem finalread, allold7/allACTIVEoracles/defaultschedule/READ1000TOTAL6000/4s/30s/products untouched; noRuntime/native_paper/UID3/Rootunion5a2 edit. Newgenuineentrybranchc6 parkedexact; continueactualRED beforeitsoperating-producer gap. Nextsourceinverse/statics/freeze/currentPG/samedeltareview/RootfailedONEonly; fullACTIVE/default500/ENTRY/wholegates/phaseOPEN.'),
('| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 coherentACTIVE/current155 SOURCE_FROZEN |','| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 actualACTIVE107_RED1 diagnosticCLAIM | Actual1FAIL72.41s/CLEAN finalcurrentreadWork.check guard afterpriorFULL/market/fundingoracles; no casePASS. TESTONLY fixed2originalCode actualroot-return bools +lifetimefacts/caps64-256/UNKNOWN/sameerror claimedbeforecode; allproducts/old7/defaults/budgetsheld/noUIDscopeedit. Nextinverse/statics/PG/samedeltareview/failedONE, noRootguardrelax/generalACTIVE/500/phaseupgrade. |'),
]
for prefix,replacement in changes:
    ids=[i for i,s in enumerate(lines) if s.startswith(prefix)];assert len(ids)==1,(prefix,ids)
    lines[ids[0]]=replacement
nl='\r\n' if b'\r\n' in b else '\n';p.write_bytes((nl.join(lines)+nl).encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','docs: preserve actual ACTIVE current-read refusal and claim bounded diagnostics'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
print(json.dumps({'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip(),'result_sha256':hashlib.sha256((Q/'ACTUAL_107_RED_RESULT.json').read_bytes()).hexdigest(),'proposal_sha256':hashlib.sha256((Q/'DIAGNOSTIC_PROPOSAL.json').read_bytes()).hexdigest()}))
