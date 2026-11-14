"""Qualify the actual original receipt, record its bounded result and exact next work."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
N=R/'.cache/p5-hyg-r2-first-unit/DIAG-P5-HYG-R2-FIRST-UNIT-A'
F=R/'.claude/worktrees/p5-hyg-r2-first-unit-a'
L=F/'.cache/linux-gate/DIAG-P5-HYG-R2-FIRST-UNIT-A'
label='DIAG-P5-HYG-R2-FIRST-UNIT-A';env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
sha=lambda b:hashlib.sha256(b).hexdigest()
def save(p,obj):
    with p.open('xb') as f:f.write(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
    return sha(p.read_bytes())
outer=json.loads((N/'OUTER_RESULT.json').read_bytes())
assert outer['process_exit']==0 and outer['all2593metadata2592public_RAW_before_after_exact']
receipt=json.loads((L/'receipt.json').read_bytes());summary=json.loads((L/'run-0001/summary.json').read_bytes())
assert receipt['exit']==0 and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
assert receipt['before']['head']==outer['head']==receipt['after']['head']
assert receipt['before']['tree']==outer['tree']==receipt['after']['tree']
assert summary['machine']=='x86_64' and summary['python']=='3.14.8' and summary['verdict']=='GREEN'
report=summary['steps']['pytest-A']['report']
assert report=={'exit_status':0,'outcomes':{'passed':101},'deselected':0,'failures':[],'skips':{},'skip_ids':{}}
artifact_pins={}
for source,name in [(L/'receipt.json','receipt.json'),(L/'run-0001/summary.json','summary.json'),(L/'run-0001/pytest-A.log','pytest-A.log')]:
    raw=source.read_bytes();p=N/name
    with p.open('xb') as f:f.write(raw)
    artifact_pins[name]={'sha256':sha(raw),'bytes':len(raw)}
rows=subprocess.check_output(['docker','ps','-a','--filter','label=trader.linux-gate.label='+label,'--format','{{.ID}}'],env=env)
assert not rows.strip(),'original diagnostic resource label still present'
active=subprocess.check_output(['docker','ps','--filter','label=trader.linux-gate=1','--format','{{.ID}}'],env=env)
assert not active.strip(),'another governed Docker job is active; do not release window'
at=datetime.now(timezone.utc).isoformat()
absence=save(N/'LABEL_ABSENCE.json',{'at':at,'label_key':'trader.linux-gate.label','label':label,'all_container_ids':[],'all_governed_running_ids':[],'exit':0,'scope':'EXACT_ORIGINAL_PRODUCER_LABEL_NO_CLEANUP_COMMAND'})
result={'at':at,'label':label,'source_head':outer['head'],'source_tree':outer['tree'],'all2593metadata2592public_RAW_before_after_exact':True,'protected_NAME_OID_ONLY':'UNREAD_NO_PHYSICAL_CREDIT','receipt_identity':receipt['identity'],'outcomes':report['outcomes'],'deselected':0,'skips':{},'failures':[],'pytest_seconds':0.22,'governed_step_seconds':summary['steps']['pytest-A']['seconds'],'machine':summary['machine'],'python':summary['python'],'summary_inner_head':summary['head'],'source_authority':'Outer actual RAW/index/head/tree proof + original receipt, not inner head field','artifacts':artifact_pins,'outer_result_sha256':sha((N/'OUTER_RESULT.json').read_bytes()),'label_absence_sha256':absence,'status':'BOUNDED101_PASS_CLEAN_DIAGNOSTIC','qualification':'Changed HYG unit module only; no actual82 effects/mutable5/fullAH/wholephase acceptance','phase5':'OPEN'}
rh=save(N/'ROOT_ACTUAL_RESULT.json',result)
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md')
old=memory.read_bytes();text=old.decode('utf-8')
note='- Type and definition-proof custody (2026-11-14): Windows orchestration uses C:/Python314; the project .venv can run static tools yet fail Docker API access. For nullable identity lookups, hold the same typed object before comparison and use that held reference afterward; do not weaken guards with Any/cast/ignore. Long delivery paths may exceed a tool limit: preserve the failed run, use byte-identical short shadows, and verify all physical inputs plus both copies before/after. Fn/Code/closure custody proves original identity, not absence of import-time effects; only source-effect proof can qualify definition work. Current results/owners remain in HANDOFF.'
assert note not in text
assert memory.read_bytes()==old
memory.write_bytes((text.rstrip()+'\n\n'+note+'\n').encode('utf-8'))
mh=sha(memory.read_bytes())
updates=[]
for root in (W,R):
    p=root/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines()
    idx=next(i for i,s in enumerate(lines) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s)
    lines[idx]=lines[idx].replace('no runtime yet. Actual imported82','actual Linux unit101PASS/CLEAN '+rh[:12]+' on de4ec4/061896, no skips/deselects, all2593metadata2592publicRAW exact and actual producer label absent'+absence[:12]+'. Actual imported82')
    lines[idx]=lines[idx].replace('NEXT run changed HYG unit module under original Linux diagnostic receipt, then real cross-source effect proof','NEXT implement actual cross-source definition-effect proof proposal under recovery_source; HYG unit101 not replayed')
    lines[idx]+=' Shared existing memory durable-noteupdated'+mh[:12]+'; latest sync30826 TERMINAL LOCK_HELD1/livewatchneveroverride, new ignoredmirror UNCONFIRMED. Type workflow v2b1da uses actual HYG effective2112 baselinefc2 after integration, no type run yet.'
    for i,s in enumerate(lines):
        if s.startswith('| P5 import hygiene current closed boundaries |'):
            lines[i]=s.replace('Runtime unit module NEXT.','Actual changed unit101PASS/CLEAN '+rh[:12]+' on de4ec4/061896, Linux3.14.8, no skip/deselect, all2593meta2592RAWheld/labelabsent'+absence[:12]+'. NEXT actual cross-source effect proof; no unit replay.')
        elif s.startswith('| Phase 5 full closure |'):
            lines[i]=s.replace('NEXT changedHYGunitLinux diagnostic, concreteexistingproducer+consumer fixes.','BoundedHYGunit101PASS/CLEAN '+rh[:12]+'. NEXT real imported effect proof and concreteexistingproducer/consumer fixes; fullgate remainsOPEN.')
    updates.append((p,old,('\n'.join(lines)+'\n').encode('utf-8')))
    p=root/'docs/evidence/phase-5/report.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines();i=next(i for i,s in enumerate(lines) if s.startswith('Current checkpoint'))
    lines[i]=lines[i].replace('تشغيل وحدة الاختبار هو التالي؛','اجتازت وحدة الاختبار فعليا101اختبار داخلLinux3.14.8 دون تخط أو استبعاد، بإيصالCLEAN وتطابق2593بيانGitو2592ملفا عاما قبل التشغيل وبعده، والمرجع '+rh[:12]+' وغياب مورد التشغيل '+absence[:12]+'؛')
    updates.append((p,old,('\n'.join(lines)+'\n').encode('utf-8')))
for p,old,new in updates:assert p.read_bytes()==old
for p,old,new in updates:p.write_bytes(new)
for root in (W,R):
    subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--','docs/HANDOFF.md','docs/evidence/phase-5/report.md'],cwd=root,env=env,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','docs: record actual hygiene unit 101 pass and remaining effect proof','--','docs/HANDOFF.md','docs/evidence/phase-5/report.md'],cwd=root,env=env,check=True)
    print('COMMIT',root,subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,env=env,text=True).strip(),flush=True)
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at':at,'action':'actualHYG101PASS_CLEAN_originalLinux_diagnostic','result_sha256':rh,'label_absence_sha256':absence,'existing_shared_memory_sha256':mh,'phase5':'OPEN'},ensure_ascii=False)+'\n')
print('ACTUAL_RESULT',rh,'LABEL_ABSENCE',absence,'MEMORY',mh,flush=True)
