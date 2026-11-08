from __future__ import annotations
import hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
R=Path('C:/Users/NSDAA/CRYPTO')
Q=Path(__file__).parent
P=Q.parents[4]
python=str(R/'.venv/Scripts/python.exe')
files=['src/trader_domain/exec_publication.py','tests/unit/domain/test_native_recon_schema_adapter.py']
jobs=[
('proof',[python,'-I','-B','-X','utf8',str(Q/'proof.py')]),
('host',[python,'-I','-B','-X','utf8',str(Q/'after.py')]),
('ruff',[python,'-I','-B','-X','utf8','-m','ruff','check',*files]),
('format',[python,'-I','-B','-X','utf8','-m','ruff','format','--check',*files]),
('mypy',[python,'-I','-B','-X','utf8','-m','mypy',*files]),
('imports',[python,'-I','-B','-X','utf8',str(P/'IMPORTS_ACTUAL_SYSTEM_UNION.py')]),
]
results=[]
for name,argv in jobs:
    with (Q/(name.upper()+'.log')).open('wb') as log:
        done=subprocess.run(argv,cwd=W,stdout=log,stderr=subprocess.STDOUT)
    log=Q/(name.upper()+'.log')
    results.append({'name':name,'argv':argv,'exit':done.returncode,'log_sha256':hashlib.sha256(log.read_bytes()).hexdigest()})
    print(name,done.returncode,flush=True)
    if done.returncode:
        print(log.read_text(encoding='utf-8',errors='replace')[-6000:])
        break
packet={'grade':'SOURCE_STATIC_AND_PURE_L0_HOST_ONLY_NATIVE_UNRUN','results':results}
(Q/'CHECKS.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
raise SystemExit(0 if len(results)==len(jobs) and all(r['exit']==0 for r in results) else 1)
