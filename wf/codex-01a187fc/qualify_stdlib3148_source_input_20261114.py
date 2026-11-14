"""Verify actual public stdlib DATA and original governed run; no purity acceptance."""
from pathlib import Path
from datetime import datetime,timezone
import ast,base64,json,hashlib,subprocess,os
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';N=R/'.cache/p5-stdlib3148-input/DIAG-P5-STDLIB3148-INPUT-A';L=R/'.claude/worktrees/p5-stdlib3148-input-a/.cache/linux-gate/DIAG-P5-STDLIB3148-INPUT-A';env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');sha=lambda b:hashlib.sha256(b).hexdigest();at=datetime.now(timezone.utc).isoformat();label='DIAG-P5-STDLIB3148-INPUT-A'
def save(p,j):
 with p.open('xb') as f:f.write(json.dumps(j,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
 return sha(p.read_bytes())
outer=json.loads((N/'OUTER_RESULT.json').read_bytes());rc=json.loads((L/'receipt.json').read_bytes());su=json.loads((L/'run-0001/summary.json').read_bytes())
assert outer['process_exit']==0 and outer['all2593metadata2592public_RAW_before_after_exact']
assert rc['exit']==0 and rc['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and rc['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
assert rc['before']['head']==rc['after']['head']==outer['head']=='e9c1083dcebcb079fac68d96f582122b54e0ee4b'
assert rc['before']['tree']==rc['after']['tree']==outer['tree']=='e3645c91ec5fa29f9ca2c4ddc269f28dc6b9c87d'
assert su['steps']['run']['exit']==0 and su['machine']=='x86_64' and su['python']=='3.14.8' and su['verdict']=='GREEN'
rawlog=(L/'run-0001/run.log').read_bytes();lines=rawlog.decode('utf-8').splitlines();matches=[s.removeprefix('STDLIB_SOURCE_DATA ') for s in lines if s.startswith('STDLIB_SOURCE_DATA ')];assert len(matches)==1
data=json.loads(matches[0]);assert data['python']==[3,14,8] and data['implementation']=='cpython' and data['machine']=='x86_64'
assert set(data['sources'])=={'types','copyreg'} and len(data['native_export_identity_observations'])==4 and all(v is True for v in data['native_export_identity_observations'].values())
source_dir=N/'actual-stdlib';source_dir.mkdir();pins={}
for name,row in data['sources'].items():
 raw=base64.b64decode(row['utf8_base64'],validate=True);assert len(raw)==row['bytes'] and sha(raw)==row['sha256'];ast.parse(raw.decode('utf-8'),filename=row['original_path'])
 assert row['original_path']==data['stdlib_root']+'/'+name+'.py'
 p=source_dir/(name+'.py');p.write_bytes(raw);pins[name]={'path':str(p),'sha256':sha(raw),'bytes':len(raw),'original_path':row['original_path']}
artifacts={}
for src,name in [(L/'receipt.json','receipt.json'),(L/'run-0001/summary.json','summary.json'),(L/'run-0001/run.log','run.log')]:
 raw=src.read_bytes();p=N/name
 with p.open('xb') as f:f.write(raw)
 artifacts[name]={'bytes':len(raw),'sha256':sha(raw)}
assert not subprocess.check_output(['docker','ps','-a','--filter','label=trader.linux-gate.label='+label,'--format','{{.ID}}'],env=env).strip()
assert not subprocess.check_output(['docker','ps','--filter','label=trader.linux-gate=1','--format','{{.ID}}'],env=env).strip()
absence=save(N/'LABEL_ABSENCE.json',{'at':at,'label_key':'trader.linux-gate.label','label':label,'all_container_ids':[],'all_governed_running_ids':[],'exit':0})
freeze=save(N/'SOURCE_DATA_FREEZE.json',{'at':at,'status':'ACTUAL_GOVERNED_LINUX_STDLIB_SOURCE_DATA_ONLY','python':[3,14,8],'machine':'x86_64','implementation':'cpython','source_files':pins,'native_export_identity_observations':data['native_export_identity_observations'],'source_head':outer['head'],'source_tree':outer['tree'],'original_run_artifacts':artifacts,'outer_result_sha256':sha((N/'OUTER_RESULT.json').read_bytes()),'all2593metadata2592public_RAW_before_after_exact':True,'label_absence_sha256':absence,'limits':['Actual x86_64 CPython3.14.8 only, not ARM or host3.14.6','Source/export DATA availability is not an import/callee effect-purity proof','No product/scanner/test imports/execution, no network call, no financial/phase authority','Hashes identify actual immutable input; no module/path/hash acceptance whitelist'],'phase5':'OPEN'})
updates=[]
for root in (W,R):
 p=root/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines();i=next(i for i,s in enumerate(lines) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s)
 lines[i]=lines[i].replace('firstR3model19 only/no actual82 closure, continues genuinePFSDelete chain.','firstR3model19 only/no actual82 closure, continues genuinePFSDelete chain using actual governed stdlib3.14.8 DATAfreeze'+freeze[:12]+' (types/copyreg), no host/ARM/purity/financial credit.')
 lines[i]=lines[i].replace('P6HTTPFIRST1 ownwindowf3da/PGbf6f/SourceC0329e active; RootwillnotuseDockeruntilrelease.','P6HTTPFIRST1 actual1FAIL/CLEANec4d onf3da; originalOperation captured ASSET_CHECK/PUBLIC_REFUSED beforedefinition, ownerfixesordering/no matcherwaiver; 102UNRUN. RootstdlibDATA extraction actualexit0/CLEAN/sourceheld/'+freeze[:12]+'/ownlabelabsent'+absence[:12]+', DockerFREE.')
 for i,s in enumerate(lines):
  if s.startswith('| P5 import hygiene current closed boundaries |'):lines[i]=s[:-2]+' Actual originalLinuxx86_64CPython3.14.8 types/copyreg sourceDATAfreeze'+freeze[:12]+' fromoriginal845/run/CLEAN/2593meta2592RAWheld; availability+exportobservations notpurity/ARM/siteacceptance. |'
 updates.append((p,old,('\n'.join(lines)+'\n').encode('utf-8')))
 p=root/'docs/evidence/phase-5/report.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines();i=next(i for i,s in enumerate(lines) if s.startswith('Current checkpoint'));lines[i]+=' وُفرت الآن نصوصtypesوcopyregمنبيئةLinuxx86_64Python3.14.8الفعلية عبرالمشغّل الأصلي بإيصالCLEANوتطابقالمصدر '+freeze[:12]+'؛ هذه مدخلاتإثباتفقط، ولا تثبت نقاءالأثر أو قبولARMأوالعبارات82.';updates.append((p,old,('\n'.join(lines)+'\n').encode('utf-8')))
for p,old,new in updates:assert p.read_bytes()==old
for p,old,new in updates:p.write_bytes(new)
for root in (W,R):
 subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--','docs/HANDOFF.md','docs/evidence/phase-5/report.md'],cwd=root,env=env,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','docs: qualify actual target stdlib inputs for effect proof','--','docs/HANDOFF.md','docs/evidence/phase-5/report.md'],cwd=root,env=env,check=True)
 print('COMMIT',root,subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,env=env,text=True).strip(),flush=True)
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at':at,'action':'actual_governed_stdlib3148_SOURCE_DATA_extraction_not_purity_acceptance','freeze_sha256':freeze,'label_absence_sha256':absence,'sources':pins,'phase5':'OPEN'},ensure_ascii=False)+'\n')
print('SOURCE_DATA_FREEZE',freeze,'LABEL_ABSENCE',absence,'SOURCES',json.dumps(pins),flush=True)
