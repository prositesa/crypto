
from pathlib import Path
import subprocess,hashlib,json,ast
R=Path(r'C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
C=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1'
D=Path('\\\\?\\'+str(C/'genuine-quote-statistics-producer-r14-v1/first-approval-quote-point-r15-v1/actual-subscribed-top-producer-remedy-r15f-v1').replace('/','\\'));rel='tests/unit/service/test_native_paper_order_records.py';p=D/'candidate'/rel
steps=[]
args=[str(R/'.venv/Scripts/python.exe'),'-I','-B','-m','ruff']
before=p.read_bytes()
f=subprocess.run([*args,'format','--stdin-filename',rel,'-'],input=before,cwd=W,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
steps.append({'tool':'format','exit_code':f.returncode,'stderr':f.stderr.decode('utf-8')})
if f.returncode==0:p.write_bytes(f.stdout)
b=p.read_bytes();ast.parse(b.decode('utf-8'));compile(b,rel,'exec')
for name,argv in [('ruff',['check','--stdin-filename',rel,'-']),('format_check',['format','--check','--stdin-filename',rel,'-'])]:
 q=subprocess.run([*args,*argv],input=b,cwd=W,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 steps.append({'tool':name,'exit_code':q.returncode,'stdout':q.stdout.decode('utf-8'),'stderr':q.stderr.decode('utf-8')})
n=1
while (D/f'STATIC{n}.json').exists():n+=1
out={'before_sha256':hashlib.sha256(before).hexdigest(),'candidate_sha256':hashlib.sha256(b).hexdigest(),'ast_compile':True,'steps':steps,'status':'PASS' if all(x['exit_code']==0 for x in steps) else 'RED','runtime':'UNRUN'}
z=D/f'STATIC{n}.json';z.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps(out,indent=2))
