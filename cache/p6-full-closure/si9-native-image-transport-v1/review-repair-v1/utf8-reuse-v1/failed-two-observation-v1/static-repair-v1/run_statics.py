"""Static tools only. No importing, collecting, or executing test/product code."""
from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R/'.claude/worktrees/run-si9-transport67-87f-a'
N = Path(__file__).parent
S = N/'statics-r2'
S.mkdir(exist_ok=False)
PY = R/'.venv/Scripts/python.exe'
paths = ['tests/unit/deploy/test_brain_helper_barrier.py','tests/unit/deploy/test_brain_image.py','tests/safebox/gate/test_web_pins_leaf.py']
shadows = {p:N/(p.replace('/','__')+'.txt') for p in paths}
sha = lambda raw:hashlib.sha256(raw).hexdigest()
before = {p:sha(q.read_bytes()) for p,q in shadows.items()}
rows=[]
for i,p in enumerate(paths):
    for tool,args in [('ruff-check',['check']),('ruff-format',['format','--check'])]:
        argv=[str(PY),'-I','-m','ruff',*args,'--stdin-filename',p,'-']
        done=subprocess.run(argv,cwd=W,input=shadows[p].read_bytes(),capture_output=True,timeout=60)
        stem=f'{i+1}-{tool}'
        (S/(stem+'.stdout')).write_bytes(done.stdout)
        (S/(stem+'.stderr')).write_bytes(done.stderr)
        rows.append({'name':stem,'source':p,'argv':argv,'exit':done.returncode,'stdout_sha256':sha(done.stdout),'stderr_sha256':sha(done.stderr)})
argv=[str(PY),'-I','-m','mypy','--strict','--cache-dir',str(S/'mypy-cache')]
for p,q in shadows.items(): argv += ['--shadow-file',p,str(q)]
argv+=paths
done=subprocess.run(argv,cwd=W,capture_output=True,timeout=180)
(S/'mypy.stdout').write_bytes(done.stdout)
(S/'mypy.stderr').write_bytes(done.stderr)
rows.append({'name':'mypy-strict-3','argv':argv,'exit':done.returncode,'stdout_sha256':sha(done.stdout),'stderr_sha256':sha(done.stderr)})
after={p:sha(q.read_bytes()) for p,q in shadows.items()}
assert before==after
result={'status':'STATIC_ONLY','before':before,'after':after,'original_worktree':str(W),'rows':rows,'runtime':'UNRUN'}
(S/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'checks':[{'name':x['name'],'exit':x['exit']} for x in rows],'result_sha256':sha((S/'RESULT.json').read_bytes())},indent=2))
for p in S.glob('*.stdout'):
    if p.stat().st_size: print(p.name+'\n'+p.read_text(encoding='utf-8'))
for p in S.glob('*.stderr'):
    if p.stat().st_size: print(p.name+'\n'+p.read_text(encoding='utf-8'))
