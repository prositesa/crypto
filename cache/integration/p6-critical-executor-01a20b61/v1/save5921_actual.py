import hashlib
import json
import zipfile
from pathlib import Path

C=Path('C:/Users/NSDAA/CRYPTO')
A=Path(__file__).resolve().parent
V5=C/'.cache/integration/p6-core-portal-12ff-custody-01a20b61/v5-distinct-current-recovery'
coord=C/'.claude/worktrees/p6-coordination-01a20b61'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,value):p.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def prepend_after_title(p,text):
 raw=p.read_bytes();newline=b'\r\n' if b'\r\n' in raw[:300] else b'\n'
 at=raw.find(b'\n')+1
 p.write_bytes(raw[:at]+newline+text.encode('utf-8')+newline+raw[at:])
def prepend(p,text):p.write_bytes(text.encode('utf-8')+b'\r\n\r\n'+p.read_bytes())
outcomes=[]
for out,archive_name,result_name in [
 (V5/'disposition','ARCHIVE.json','ACTUAL-OUTCOME.json'),
 (V5/'after-fixed5921-absent','ARCHIVE-AFTER5921.json','ACTUAL-AFTER5921-OUTCOME.json')]:
 arc=json.loads((V5/archive_name).read_bytes());path=Path(arc['archive'])
 assert sha(path)==arc['sha256']
 with zipfile.ZipFile(path) as z:
  names=z.namelist();assert z.testzip() is None and len(names)==len(set(names))
  for f in out.iterdir():
   if f.is_file():
    matches=[n for n in names if n==f.name or n.endswith('/'+f.name)]
    assert len(matches)==1,(f.name,matches)
    assert z.read(matches[0])==f.read_bytes(),f.name
  members=len(names)
 lines=(out/'native-disposition.stdout.txt').read_text(encoding='utf-8').splitlines()
 rows=[json.loads(s) for s in lines if s.startswith('{')]
 refused=[r for r in rows if r.get('phase')=='PARTIAL_OR_REFUSED'][0]
 process=[r['process'] for r in rows if r.get('phase')=='UNRESOLVED_ROOT_LIFETIME_AT_READ'][0]
 op=json.loads((out/'operation-record.json').read_bytes())
 assert op['source_held'] is True and op['tool_source_held'] is True
 outcome={'decision_consumed':True,'operation':op,'refusal':refused,'actual_process':process,
  'namespace_still_held':True,'prior_pending_durability_remains':True,
  'archive':arc,'archive_unique_crc_allbytes_verified':True,'archive_members':members,
  'no_prefix_DATA_or_namespace_effects':True,'no_automatic_retry':True}
 write(V5/result_name,outcome);outcomes.append(outcome)
fact=A/'fixed5921-observation/facts.json'
result={'fixed5921_fact':str(fact),'fixed5921_fact_sha256':sha(fact),
 'actual_state':'ABSENT_AT_READ_BEFORE_AND_AFTER','no_effects':True,
 'own_complete_beforeafter_ancestry_emitted':True,
 'next_recovery_refusal':outcomes[-1],'historical_association':'5937 exactly matches prior read W ancestry, no infrastructure assumption/exemption'}
write(A/'LATEST-5921-ACTUAL.json',result)
cur=json.loads((A/'CURRENT.json').read_bytes())
cur.update(state='CURRENT6D296_HELD_REFUSED_ROOT5937_PRIOR_W_LIFETIME_NO_EFFECTS',
 latest_actual=result,next_action='Resolve actual observed transport lifetime contract; no new target call or recovery authorized by assumption',
 completion_target='2026-11-25 Asia/Riyadh; full Phase6 closure and official deploy, no guard/acceptance waiver',
 repeated_work_steering='Critical path only; reuse GREEN; no packet/review ceremony before actual fact')
write(A/'CURRENT.json',cur)
cont=C/'.cache/integration/p6-source7-current-union-01a20b61/v1/ROOT-CONTINUATION.json'
v=json.loads(cont.read_bytes());v['latest_actual']=result;v['state']=cur['state'];write(cont,v)
prepend(coord/'docs/HANDOFF.md',
 '- **P6 actual PID result and current hold, 2026-11-25:** ONE fixed5921 read exited0 at17:04 UTC: PID5921 ABSENT before/after, boot/namespaces and incident12ff/Tool5327 held; complete own observer ancestry emitted/rechecked, no effects. Facts C:/Users/NSDAA/CRYPTO/.cache/integration/p6-critical-executor-01a20b61/v1/fixed5921-observation/facts.json SHA '+sha(fact)+'. Separately authorized fresh remaining recovery then refused PRECHECK on PID5937/birth36023869, which physically matches that prior read W ancestry; no historical exemption/kill or effects. Archive e9cf166943137c234072071a18c713a4ca1a6186cf725d8ab38ddeedbd81c7a7 is unique-CRC/allbytes verified; prior pending namespace debt remains. V5 first refusal5921 archive07a5 also preserved. Current f99/V11/build2d850 ready but physical custody HOLD. User clarified full Phase6 closure and deployment today, not Phase5; work only the critical path, reuse GREEN and avoid repeated preparation. Actual gates and user-only acts remain; no phase acceptance claimed.')
prepend_after_title(coord/'docs/spec/readme-answers.md',
 '## PHASE6-FULL-CLOSURE-DEPLOY-TODAY-20261125\n\nUser: «اليوم لازم تقفل الخامسه وتنشرها اغلاق كامل», corrected immediately «اقصد السادسه». Complete Phase6 and official deployment on 2026-11-25 Asia/Riyadh. The user also said «احسك جالس تعيد الشغل بدل ماتتقدم»: prioritize the critical path and actual results, reuse unchanged GREEN evidence, and stop unnecessary preparation, packaging and repeated checks. Existing real safety/whole-phase/exit/review-before-final-merge gates and user-only acts remain mandatory. No routine ACK or fabricated acceptance is authorized.')
prepend_after_title(coord/'docs/spec/mistakes-ledger.md',
 '- **2026-11-25, P6 transport lifetime evidence:** a fixed-PID read proved5921 absent, but the following real precheck found5937 alive;5937 is physically recorded in that read W ancestry. A locally terminated SSH call does not itself prove every remote ancestor retired. Emit complete rechecked numeric observer ancestry at the actual read, retain its boot/namespaces, and never turn historical association into an exemption or PID kill. Preserve truthful precheck refusals and prior durability debt; do not repeat target operations on assumption.')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md')
with memory.open('ab') as f:f.write(b'\n- PHASE6-FULL-CLOSURE-DEPLOY-TODAY-20261125: user corrected Fifth to Sixth; finish Phase6 and official deployment today (Asia/Riyadh), prioritize actual critical-path results and reuse GREEN. Real acceptance/safety gates and user-only acts remain; canonical current state is HANDOFF.\n')
print(json.dumps({'latest':str(A/'LATEST-5921-ACTUAL.json'),'archive_members':[o['archive_members'] for o in outcomes],'coord_before':'dab655bdb0ec48ae72e5bac37e19052edfe30cb7'}))
