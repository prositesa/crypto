from pathlib import Path
import json
import hashlib
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent
BASE='b36a17b220947ec3daaf71d161c0017d4573e07b'
def git(*args):
    return subprocess.check_output(['git',*args],cwd=W)
assert git('rev-parse','HEAD').decode().strip()==BASE
assert not git('status','--porcelain').strip()
rp=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/ROOT-S9-SETUP2-DIAG-B36-ARM.json')
rb=rp.read_bytes()
r=json.loads(rb)
assert r['exit']==0 and r['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
assert r['before']['head']==r['after']['head']==BASE
raw=W/'.cache/linux-gate/ROOT-S9-SETUP2-DIAG-B36-ARM/run-0001/router-pytest-A.log'
rawb=raw.read_bytes()
assert b'2 passed in 96.50s' in rawb
assert b'INITIAL-SETUP-DIAGNOSTIC ' not in rawb
note=json.loads((Q/'ACTUAL_SETUP2_DIAGNOSTIC_OBSERVATIONS.json').read_text(encoding='utf-8'))
assert note['distinct_notes']==0
record={
 'grade':'BOUNDED_FRESH_INITIAL_S9_SEVEN_DISTINCT_CONTROLS_QUALIFIED_NOT_WHOLE_S9',
 'actual_run':{'label':r['label'],'source':BASE,'receipt':str(rp),'receipt_sha256':hashlib.sha256(rb).hexdigest(),'raw':str(raw),'raw_sha256':hashlib.sha256(rawb).hexdigest(),'passed':2,'skipped':0,'deselected':0,'pytest_seconds':96.50,'native':'aarch64/Python3.14.8','identity':r['identity'],'complete':True,'exact_selectors':r['command'][r['command'].index('--')+1:]},
 'qualification':{'previous_first':'ROOT-S9-POLICY-FIRST-D038-ARM 1PASS/CLEAN64.48s originalpositive','previous_remaining':'ROOT-S9-REMAIN6-808-ARM 4PASS2SETUPFAIL/CLEAN191.78s; 4passingcopiedcut/cancel/inplace/policycopy retained','current_subjects':'missingactor and state replacement genuinely reached and PASSED; no prior5 replay','distinct_total':7,'all_original_test_goals_and_payloads':'WHOLE old testfunctionAST exact; onlytestobserver/source unchanged products/budgets/schedule','no_remedy_claim':'Failure-only marker0. Earlier HTTPafter_write deadline_expired/OWNED_CLOCK_UNAVAILABLE setupcauses still UNKNOWN; never reclassifiedflake or correctedguard/defaultbudget.'},
 'boundaries':['Fresh/pristine/currentUTCday initialS9 only','General nonempty/midnight/restart/ACTIVE/ENTRY/defaultcomposition/integration/fullgates/review/merge/deploy/whole5-6OPEN','Current171pregate STATIC only; no whole171nativeacceptance','Original2a5/a7/8084setupReds and all historicaldiagnostic/refusal receipts retained'],
 'next':'Result-onlyHFcarrier/nonHFexactb36; preciseRoot ACTIVE/current155 continuation next, preserveUIDsixENTRYfiles/no ownnative',
}
out=Q/'S9_SEVEN_BOUNDED_ACTUAL_RESULT.json'
out.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
res_sha=hashlib.sha256(out.read_bytes()).hexdigest()
p=W/'docs/HANDOFF.md'
b=p.read_bytes()
lines=b.decode('utf-8').splitlines()
changes=[
('- E11: تشخيص تهيئة S9 جاهز من المصدر:', '- E11: نجح الاختباران المتبقيان فعليًا على الراوتر، وصارت ضوابط S9 الأولية المؤهلة ٧ مختلفة دون إعادة الخمسة الناجحة. بقيت المهل والحماية والمنتج كما هي؛ لم يتكرر فشل التهيئة، وسببه القديم باقٍ غير محسوم. هذه استعادة أولية لحساب جديد فقط؛ ACTIVE والساعة الحالية وخطط التنفيذ والربط والقبول الكامل باقية.'),
('E11 / e11_takeover / win-naji CURRENT SAME149 failed2SETUP OBSERVER', f'E11 / e11_takeover / win-naji CURRENT SAME149 BOUNDED_INITIAL_S9 ACTUAL7DISTINCT: originalFIRSTd0381PASS64.48s +8084remaining4PASS +ROOT-S9-SETUP2-DIAG-B36-ARM2PASS96.50s/0skip/0deselect/aarch64Py3.14.8/CLEAN/complete. Currentfailed2originalsubjects missingactor+replacement genuinelyreached/PASS; previous5notreplayed. Officialbeforeafter b36 frozen/index/2525trackedexact. Result S9_SEVEN_BOUNDED_ACTUAL_RESULT.json SHA{res_sha}. Product/old7cases/peerSchedule/READ1000/TOTAL6000/4s/30s unchanged; observeronly/sourceRootreview43a0/PG171STATICgreenCLEAN. Failure-onlymarker0: no newpoint/timingcauseclaim; original8084HTTPtimeout+clockguardSETUPRED preserved UNKNOWNcause, notflake or productremedy. Fresh/pristine/currentUTCday initialS9 controls boundedqualified ONLY; nonempty/midnight/restart/ACTIVE/ENTRY/default/fullgates/merge/deploy/5-6OPEN. Result-onlyHFcarrier thenallnonHFexactb36; next preciseACTIVE/current155+realplans underRootcoordination, UID6ENTRYpaths untouched/no ownnative. Previous2a5/a7/policy/clock/financialallactualReds retained.'),
('| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 failed2setup observer SOURCE_FROZEN |', '| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 initialS9 BOUNDED7DISTINCT ACTUALPASS | FIRST1+remaining4+currentb36failed2=>7distinct/nativeARM; current2PASS96.50s/CLEAN/no5replay. Allproduct/subjects/schedule/budgets exact; diagnosticmarker0/old2setupcausesUNKNOWN preserved. HFresult-onlycarrier; nextACTIVE/current155/realplans preciseRootcoordination, UIDENTRYuntouched. GeneralS9/restart/nonempty/ACTIVE/ENTRY/default/fullgates/phasesOPEN. |'),
]
for prefix,replacement in changes:
    matches=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    assert len(matches)==1,(prefix,matches)
    lines[matches[0]]=replacement
nl='\r\n' if b'\r\n' in b else '\n'
p.write_bytes((nl.join(lines)+nl).encode('utf-8'))
assert git('diff','--name-only').decode().splitlines()==['docs/HANDOFF.md']
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','docs: record seven distinct genuine initial PAPER S9 controls'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
assert git('diff','--name-only',BASE,'HEAD').decode().splitlines()==['docs/HANDOFF.md']
assert not git('status','--porcelain').strip()
head=git('rev-parse','HEAD').decode().strip()
carrier={'head':head,'executed_source':BASE,'all_non_HANDOFF':'BYTE_EXACT git diff names ONLYdocs/HANDOFF.md','result_sha256':res_sha,'receipt_sha256':hashlib.sha256(rb).hexdigest(),'native':'No newrun/replay; actual7distinct boundedonly'}
cp=Q/'S9_SEVEN_RESULT_CARRIER.json'
cp.write_text(json.dumps(carrier,indent=2)+'\n',encoding='utf-8')
print(json.dumps({**carrier,'carrier_proof_sha256':hashlib.sha256(cp.read_bytes()).hexdigest()}))
