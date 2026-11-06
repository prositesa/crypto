from pathlib import Path
import hashlib
import json
import subprocess
import time

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds'
B=ROOT/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/integration-WIP-20261106'
record=json.loads((B/'PUBLISHED_WIP.json').read_text(encoding='utf-8'))
PYTHON=ROOT/'.venv/Scripts/python.exe'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def check_source():
    assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,encoding='utf-8').strip()==record['head']
    assert all(sha(WORK/n)==d for n,d in record['pins'].items())
check_source()
names=[n for n in record['pins'] if n.endswith('.py')]
out=B/'host-integrated-static';out.mkdir()
commands=[('ruff-check',[str(PYTHON),'-I','-m','ruff','check','--no-cache',*names]),
          ('ruff-format',[str(PYTHON),'-I','-m','ruff','format','--check','--no-cache',*names]),
          ('mypy',[str(PYTHON),'-I','-m','mypy','--config-file','pyproject.toml','--cache-dir',str(out/'mypy-cache'),*names])]
processes=[]
for label,argv in commands:
    stream=(out/(label+'.log')).open('w',encoding='utf-8',newline='\n')
    start=time.perf_counter()
    process=subprocess.Popen(argv,cwd=WORK,stdout=stream,stderr=subprocess.STDOUT)
    processes.append((label,argv,process,stream,start))
result={'state':'DEVELOPMENT_HOST_STATIC_ONLY; NOT_AUTHORITATIVE_LINUX_GATE','head':record['head'],'python_files':len(names),'results':{}}
for label,argv,process,stream,start in processes:
    code=process.wait();stream.close()
    result['results'][label]={'exit':code,'seconds':time.perf_counter()-start,'argv':argv,'log_sha256':sha(out/(label+'.log'))}
    print(label,code,(out/(label+'.log')).read_text(encoding='utf-8')[-9000:],flush=True)
check_source();result['all_source_HEAD_pins_held']=True
result['exit']=0 if all(r['exit']==0 for r in result['results'].values()) else 1
(out/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
raise SystemExit(result['exit'])
