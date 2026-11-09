from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
O=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/execution-timing-producer-v1'
label='DIAG-PRIMARY-OFF-C83-ARM-A'
W=R/'.claude/worktrees/run-primary-off-c83-arm'
run=W/'.cache/linux-gate'/label/'run-0001'
receipts=R/'.cache/integration/receipts'
receipt=json.loads((receipts/(label+'.json')).read_text(encoding='utf-8'))
summary=json.loads((run/'summary.json').read_text(encoding='utf-8'))
assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit']==1
assert receipt['before']['head']==receipt['after']['head']=='c83aa54d6e5aafdc1c7b772d2a558946f0f032f7'
assert summary['complete'] and summary['router']['removed'] and summary['steps']['pytest-A']['report']['outcomes']=={'error':1,'failed':1}
raw=(run/'router-pytest-A.log').read_bytes()
line=next(s for s in raw.decode('utf-8').splitlines() if s.startswith('E ') and 'paired_quality=' in s)
decoder=json.JSONDecoder(); quality,_=decoder.raw_decode(line.split('paired_quality=',1)[1]); trace,_=decoder.raw_decode(line.split('original_http_trace=',1)[1])
assert trace['grade']=='UNMEASURED' and trace['cost_count_total_max_ns'] is None
for name,suffix in [('router-pytest-A.log','.raw.log'),('summary.json','.RESULT.json'),('router-result.json','.native-result.json'),('failures.json','.failures.json'),('observed-results.json','.observed-results.json')]:
    value=(run/name).read_bytes(); dst=receipts/(label+suffix)
    if dst.exists(): assert dst.read_bytes()==value
    else: dst.write_bytes(value)
result={'grade':'ACTUAL_MATCHED_CURRENT_NATIVE_OFF_RED_CALL_TEARDOWN_CLEAN','head':receipt['before']['head'],'base_product':'9eefe790cb1cd87d47a36beaf018b3361a0b188c','seconds':100.2,'source_identity':receipt['identity'],'run_removed':True,'before_P4_and_PRIMARY':True,'paired_quality':quality,'trace':trace,'raw_sha256':hashlib.sha256(raw).hexdigest(),'interpretation':'CurrentON andmatchedOFF both fail preparation; removing profiling is not sufficient to restore current path. This does not quantify overhead, rule it out entirely, prove a sole CPU/TCP cause or qualify performance.','next':'Exact bounded typed-return-kind/caller collector c703 source review+stdlibmonitor smoke before protectednative; no productoptimization yet.','remaining':'FirstacceptedPRIMARY/durable/fullrestart/default/fullP5P6 remainOPEN; unclosedsocket strictteardown failure remainsreal.'}
(O/'ROOT_ACTUAL_MATCHED_OFF_NATIVE_RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
answers=R/'docs/spec/readme-answers.md'; decisions=answers.read_text(encoding='utf-8')
assert 'Claude stops at 98% of its weekly quota; Codex continues everything' in decisions
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/feedback_live-sync.md')
before_memory=memory.read_bytes()
addition='\n**STOP98 (user 2026-11-10, readme-answers; commit ff736b374):** Claude stops all work at98% weekly quota, pushes finished work and sends ONE exact wrap-up in existing HANDOFF to Root. Root then continues ALL Claude open work without a routine user question, reusing valid exact-source checks. Before that wrap-up, Claude keeps his active claims; do not preempt or duplicate them. Keep the inbox watcher active, read the complete wrap-up, identify each head/tree/evidence/remaining next command and update each inherited existing claim. The quota decision is not a gate/merge/LIVE/router permission waiver.\n'
if addition.strip() not in before_memory.decode('utf-8'):
    assert memory.read_bytes()==before_memory; memory.write_bytes(before_memory+addition.encode('utf-8'))
memory_sha=hashlib.sha256(memory.read_bytes()).hexdigest()
p=R/'docs/HANDOFF.md'; before=p.read_bytes(); s=before.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE: FULLUSER-viaClaude STOP98-20261110 READ and actualreadme decision verified ff736b374. ACK at98 stop/push/ONEexactwrapup thenRoottakes ALLopenclaims withoutuserpermission/repeatedpassedwork; untilwrapup currentclaimsremainyours/no duplicateedits. Rootwatcher+existingsharedmemory feedback_live-sync updated inPLACE SHA{memory_sha}, cache/memorymirroringunconfirmed untilnormalSynccompletes, no newprovidermemory or takeoverdaemon. Wrapup exactheads/trees/physicalsource/evidence/failedorinterruptedruns/nextcommand/claimowner mandatory; unfinishedCensus/RouteB/SI8/targets/169/devtools inheritedasactualstates, notREADY. Alreadyread Q1–8 and21:15narrowSourceclaim, no RouteA replay or automaticrecordpromotion.\n'
entry+=f'\nANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ACTUAL {label} matchedOFF native100.2s REDcall+strictsocketteardownERROR/CLEAN/removed/currentproductexact9eef. GradeUNMEASURED/None truthful; coverage0/pages2/bookBUFFER57/oneTIMEOUT/scored61BREADTHUNKNOWN/lag5003/loopP997777/CLOCK_UNUSABLE, noP4/newPRIMARY. CurrentON9eef andmatchedOFF bothRED: observerremoval notsufficient, no solecause/overheadquantification. Fullraw/summary/native-result/failures/receipt archived, ROOT_ACTUAL_MATCHED_OFF_NATIVE_RESULT.json. Exactperkind/caller testcollector c703 nowSourcefrozen/static/inverses213held, Rootreview+stdlibmonitor smoke before actualnative; no speculativeproductcopychanges. E11service6905 actualfailed6only5PASS1FAIL/CLEAN: prior29+new5=34distinctcomponentpasses, genuineGENESIS.enroll validate failsONLYnegative markages(-139msmono/-126msUTC), other10of12conditionsTRUE; no oldage>4s narrative/waiver. Existingoriginalhelper capturesbeforecleanup/sameexception, exact Sourcepairing trace next; currentwhole35unaccepted. UID actualdefaultconsumer claim1119 app/bootstrap+new2EOF Hub/Tracker closedreadmetadata, originalprefixes/NQguards exact; E11existingfixedproviderParts.construct+Servicebridge/4thdeclaration/hub_reads cofactor approved, no genericregistry orgrant, exacttypedABIcoord. Originalrisk-listing metadata GET ordering preHubunderreview/noROOTrebase/quiet, boundedmissing mustkeepAdminREAD/PAPERuncomposed. Full5/6OPEN.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
s=s.replace('MatchedfirstPRIMARY OFFc83 actualnative.3 RUNNING; priorONnativeRED/CLEANbeforeP4 held.','MatchedOFFc83 actualnativeRED/CLEAN100.2s beforeP4, priorON9eefREDretained; exactkind/callerprobe c703source/staticonly, no performancecause inferred.',1)
s=s.replace('matchedOFFc83nativetest RUNNING.','matchedOFFc83 actualnativeREDcall+teardown/CLEAN100.2s beforeP4; notobserver-onlysufficiency.',1)
s=s.replace('Service0012 whole35 actual29PASS6FAIL/CLEAN, failed6precisefix/forecastdiagnosis active; MARKETINGd9 sourceCLOSED0/new17UNRUN.','Service0012 whole35 actual29PASS6FAIL/CLEAN; 6905failed6only5PASS1FAIL/CLEAN, genuinepairnegativeages measured/traceactive; MARKETd9 sourceCLOSED0/new17UNRUN.',1)
old='خدمة PAPER الجديدة تحت فحص٣٥حالة، وMARKET١٧حالة لم تُشغّل'
new='خدمة PAPER الجديدة نجحت٢٩حالة وفشلت٦؛ تصحيح الخمس نجح، وبقي قياس سبب اقتران التمويل في الحالة الأساسية. MARKET١٧حالة لم تُشغّل'
assert old in s; s=s.replace(old,new,1)
assert p.read_bytes()==before; p.write_bytes(s.encode('utf-8'))
for cmd in (['add','--','docs/HANDOFF.md'],['commit','-m','Record matched native control and acknowledge exact quota takeover'],['push','origin','main']): subprocess.run(['git','-c','core.fsmonitor=false',*cmd],cwd=R,check=True)
print('MATCHED_OFF_AND_STOP98_CURRENT_STATE_PUBLISHED')
