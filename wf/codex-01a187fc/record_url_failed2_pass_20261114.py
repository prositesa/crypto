"""Preserve prior AH failures and qualify only the two repaired URL cases."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
N=R/'.cache/p5-url-failed2/DIAG-P5-URL-FAILED2-A';L=R/'.claude/worktrees/p5-url-failed2-a/.cache/linux-gate/DIAG-P5-URL-FAILED2-A'
sha=lambda b:hashlib.sha256(b).hexdigest();env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');at=datetime.now(timezone.utc).isoformat();label='DIAG-P5-URL-FAILED2-A'
def save(p,j):
 with p.open('xb') as f:f.write(json.dumps(j,sort_keys=True,ensure_ascii=False,indent=2).encode('utf-8'))
 return sha(p.read_bytes())
outer=json.loads((N/'OUTER_RESULT.json').read_bytes());rc=json.loads((L/'receipt.json').read_bytes());su=json.loads((L/'run-0001/summary.json').read_bytes())
assert outer['process_exit']==0 and outer['all2593metadata2592public_RAW_before_after_exact']
assert rc['exit']==0 and rc['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and rc['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
assert rc['before']['head']==rc['after']['head']==outer['head']=='02624771ecc8ea53f93f2a7173fe491ea9a8ec25'
assert rc['before']['tree']==rc['after']['tree']==outer['tree']=='6a0ca0d671e5a58f24783acc0275f6a4c572217b'
report=su['steps']['pytest-A']['report'];assert report=={'exit_status':0,'outcomes':{'passed':2},'deselected':0,'failures':[],'skips':{},'skip_ids':{}}
assert su['machine']=='x86_64' and su['python']=='3.14.8' and su['verdict']=='GREEN'
pins={}
for src,name in [(L/'receipt.json','receipt.json'),(L/'run-0001/summary.json','summary.json'),(L/'run-0001/pytest-A.log','pytest-A.log')]:
 b=src.read_bytes();p=N/name
 with p.open('xb') as f:f.write(b)
 pins[name]={'bytes':len(b),'sha256':sha(b)}
assert not subprocess.check_output(['docker','ps','-a','--filter','label=trader.linux-gate.label='+label,'--format','{{.ID}}'],env=env).strip()
assert not subprocess.check_output(['docker','ps','--filter','label=trader.linux-gate=1','--format','{{.ID}}'],env=env).strip()
absence=save(N/'LABEL_ABSENCE.json',{'at':at,'label_key':'trader.linux-gate.label','label':label,'all_container_ids':[],'all_governed_running_ids':[],'exit':0,'scope':'ORIGINAL_PRODUCER_EXACT_LABEL_NO_CLEANUP_COMMAND'})
rh=save(N/'ROOT_ACTUAL_RESULT.json',{'at':at,'label':label,'source_head':outer['head'],'source_tree':outer['tree'],'all2593metadata2592public_RAW_before_after_exact':True,'protected_NAME_OID_ONLY':'UNREAD_NO_PHYSICAL_CREDIT','receipt_identity':rc['identity'],'outcomes':report['outcomes'],'deselected':0,'skips':{},'failures':[],'pytest_seconds':65.52,'governed_step_seconds':su['steps']['pytest-A']['seconds'],'machine':su['machine'],'python':su['python'],'summary_inner_head':su['head'],'source_authority':'Outer RAW/index/head/tree proof + original receipt','artifacts':pins,'outer_result_sha256':sha((N/'OUTER_RESULT.json').read_bytes()),'label_absence_sha256':absence,'status':'BOUNDED_URL_FAILED2_NOW_PASS_CLEAN_DIAGNOSTIC','prior_AH2835P4F':'126c97d2631d916b0fb5b7b8c6276732a494288adb9c4195f35d13245ae3799e retained unchanged','qualification':'Only original scope and M04 failures affected by endpoint URL repair; no aggregate AH GREEN/actualVEN/HYG/wholephase claim','phase5':'OPEN'})
updates=[]
for root in (W,R):
 p=root/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines();i=next(i for i,s in enumerate(lines) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s)
 lines[i]=lines[i].replace('Root3 strict3 PASS9c08/sourceC0e9;','Root3 strict3 PASS9c08/sourceC0e9; original URL failed2 now2PASS/CLEAN'+rh[:12]+' on026247/6a0ca0 all2593meta2592RAWheld/labelabsent'+absence[:12]+'/65.52s/Linux3.14.8; no2835passed replay or syntheticAH verdict;')
 lines[i]=lines[i].replace('Factoryc352 snapshot UNQUALIFIED: static source proof found old test assertion accidentally touched; author restores original RAW/AST before final freeze.','Factoryc352 actualreview8e95 OPEN4(range/uncensedRuntimehelper/parentNativeheldjoin/lateStorealias) andtests2(corefirsterror/oldassertion accidentalundefinedtarget); author repairs finalderivative, oldfailure preserved.')
 lines[i]+=' CND03 confirmed source-only: R3f162 exactRoot clone can hold clockgetterproxy before consume. SameexistingcurrentRoot IS check under publicationlock +nativeclockkind required BEFOREsnapshot; author joinsCND02d985 in nextfreeze, no runtime donorclaim. Defaultflow readonly: preview.risk exists onlyService.preview_inputs; bootstrap/app/OMS/admin actualconsumerjoin stillOPEN, not part of factory10lease.'
 for i,s in enumerate(lines):
  if s.startswith('| P5 Native-owned PAPER quote consumer |'):lines[i]=s[:-2]+' OriginalURLfailed2 now2PASS/CLEAN'+rh[:12]+'/65.52s/026247/allpublicheld; nowholeAH/VEN/HYGacceptance. |'
  elif s.startswith('| P5 genuine native PAPER input factory |'):lines[i]=s[:-2]+' Actualc352 independentreview8e95 OPEN4 +tests2; author fixesactualfinalderivative, no types/runtime forcheckpoint. |'
  elif s.startswith('| P5 original candle observation producer |'):lines[i]=s[:-2]+' CND02 sourceconfirmed d985 forgedcallbackcarrier; CND03 preconsumeRootclone clockgetter confirmed. SameRoot/controller earlyauth beforeactualproducerlookup/read, derivative underway; f162retainedOPEN. |'
  elif s.startswith('| Phase 5 full closure |'):lines[i]=s[:-2]+' OriginalURLfailed2 now2PASS/CLEAN'+rh[:12]+'; never aggregateoldAHintoGREEN. |'
 updates.append((p,old,('\n'.join(lines)+'\n').encode('utf-8')))
 p=root/'docs/evidence/phase-5/report.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines();i=next(i for i,s in enumerate(lines) if s.startswith('Current checkpoint'))
 lines[i]+=' إعادة الاختبارين المخفقين الخاصين بالرابط فقط انتهتفعليا2نجاح/CLEAN '+rh[:12]+' خلال65.52ثانية على026247وتطابق2593بيانGitو2592ملفا عاما وغياب مورد التشغيل'+absence[:12]+'؛ لم تُعد2835حالة ناجحة ولا تُحوّل نتيجةAHالقديمة إلىGREEN. المراجعة المستقلةc352أبقت4عائلات مصدرية وعيبين في الاختبارات8e95، يصلحها المؤلف. تأكدت مصدريا ملاحظتاCND02والقراءة المبكرة لـclockفيRootمستبدل قبلconsume؛ يضم الإصلاح القادم حراسةالأصل قبلlookupوالقراءة، دون مصدر سلطة جديد أو إعادة ختم وقت.';updates.append((p,old,('\n'.join(lines)+'\n').encode('utf-8')))
for p,old,new in updates:assert p.read_bytes()==old
for p,old,new in updates:p.write_bytes(new)
for root in (W,R):
 subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--','docs/HANDOFF.md','docs/evidence/phase-5/report.md'],cwd=root,env=env,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','docs: qualify repaired URL failures and record actual source findings','--','docs/HANDOFF.md','docs/evidence/phase-5/report.md'],cwd=root,env=env,check=True)
 print('COMMIT',root,subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,env=env,text=True).strip(),flush=True)
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at':at,'action':'actualURLfailed2_PASS_CLEAN_and_C352_OPEN4_CND02_03_source_dispositions','result_sha256':rh,'label_absence_sha256':absence,'C352_review':'8e95OPEN4/tests2','CND02':'d985SOURCEOPEN','CND03':'SOURCEOPEN_preconsume_expectedRootclock_getter','phase5':'OPEN'},ensure_ascii=False)+'\n')
print('ACTUAL_RESULT',rh,'LABEL_ABSENCE',absence,flush=True)
