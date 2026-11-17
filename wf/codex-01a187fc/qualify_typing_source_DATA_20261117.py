from pathlib import Path
from datetime import datetime,timezone
import ast,base64,json,hashlib,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');label='DIAG-P5-STDLIB3148-TYPING-INPUT-B3';N=R/'.cache/p5-stdlib3148-typing-input'/label;L=R/'.claude/worktrees/p5-stdlib3148-typing-input-b3/.cache/linux-gate'/label;sha=lambda b:hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_bytes())
def save(p,j):
 with p.open('xb') as f:f.write(json.dumps(j,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
 return sha(p.read_bytes())
o=load(N/'OUTER_RESULT.json');r=load(L/'receipt.json');s=load(L/'run-0001/summary.json');assert o['process_exit']==r['exit']==s['steps']['run']['exit']==0;assert o['all2593metadata2592public_RAW_before_after_exact'] and r['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and r['scope']=='DIAGNOSTIC_NOT_QUALIFYING';assert r['before']['head']==r['after']['head']==o['head']=='e9c1083dcebcb079fac68d96f582122b54e0ee4b';assert s['python']=='3.14.8' and s['machine']=='x86_64' and s['verdict']=='GREEN'
rows=[x.removeprefix('STDLIB_SOURCE_DATA ') for x in (L/'run-0001/run.log').read_text(encoding='utf-8').splitlines() if x.startswith('STDLIB_SOURCE_DATA ')];assert len(rows)==1;d=json.loads(rows[0]);assert d['python']==[3,14,8] and d['machine']=='x86_64' and d['implementation']=='cpython' and set(d['sources'])=={'typing'} and d['target_module_imported_or_executed'] is False and d['stdlib_source_before_after_exact'] is True
row=d['sources']['typing'];b=base64.b64decode(row['utf8_base64'],validate=True);assert len(b)==row['bytes'] and sha(b)==row['sha256'];assert row['original_path']==d['stdlib_root']+'/typing.py';ast.parse(b.decode('utf-8'));(N/'actual-stdlib').mkdir();p=N/'actual-stdlib/typing.py';p.write_bytes(b)
artifacts={}
for a,z in [(L/'receipt.json','receipt.json'),(L/'run-0001/summary.json','summary.json'),(L/'run-0001/run.log','run.log')]:
 raw=a.read_bytes();q=N/z
 with q.open('xb') as f:f.write(raw)
 artifacts[z]={'sha256':sha(raw),'bytes':len(raw)}
ids=subprocess.check_output(['docker','ps','-a','--filter','label=trader.linux-gate.label='+label,'--format','{{.ID}}']).strip();assert not ids
absence=save(N/'LABEL_ABSENCE.json',{'at':datetime.now(timezone.utc).isoformat(),'label':label,'label_key':'trader.linux-gate.label','container_ids':[]})
j={'at':datetime.now(timezone.utc).isoformat(),'status':'ACTUAL_VERSION_STDLIB_TYPING_SOURCE_DATA_ONLY_NOT_IMPORT_PURITY_OR_TEST_ACCEPTANCE','source_files':{'typing':{'path':str(p),'sha256':sha(b),'bytes':len(b),'original_path':row['original_path']}},'python':[3,14,8],'implementation':'cpython','machine':'x86_64','source_head':o['head'],'source_tree':o['tree'],'all2593metadata2592public_RAW_before_after_exact':True,'original_governed_receipt':'PROVEN_CLEAN_AND_UNCHANGED','artifacts':artifacts,'outer_result_sha256':sha((N/'OUTER_RESULT.json').read_bytes()),'label_absence_sha256':absence,'protected':'Absent config with explicit metadata skip-worktree flag only. No materialization/Path/read/stat/hash/private credit; alias set asserted before content IO. Original wrapper/gate clean guard unchanged. Docker snapshot2593=2592public+.git ordinary file, no protected config.','prior_refusal_R2':'11f632fd83a067e1debe98d9ccfd32dbed6b83c00f0dc5c522cbf5bcc833e80e preserved; no child/Docker ran on refusal','limits':['Only actualLinuxx86_64CPython3.14.8 SOURCE DATA; notARM/host source adoption','Availability/hash/exportidentity do not prove own definition/import write footprint','No targettyping execution/product/scanner/test import/execution/network','Earlier0827types/copyreg DATA reused, no reexport','No financial/root/phase acceptance'],'phase5':'OPEN'}
h=save(N/'SOURCE_DATA_FREEZE.json',j);print('FREEZE',h,'TYPING',sha(b),len(b),'ABSENCE',absence,flush=True)
