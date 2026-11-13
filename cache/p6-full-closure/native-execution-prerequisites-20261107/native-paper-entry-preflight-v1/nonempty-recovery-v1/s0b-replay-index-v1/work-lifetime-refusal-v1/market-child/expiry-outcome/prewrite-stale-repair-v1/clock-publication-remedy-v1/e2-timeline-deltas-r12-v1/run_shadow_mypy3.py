
from pathlib import Path
import hashlib,json,subprocess
D=Path(__file__).parent
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
names=('primary_observed','primary_effect_receiver')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def context():
 paths=[p for d in ('src','tests','scripts') for p in (W/d).rglob('*.py')]
 paths += [W/'pyproject.toml',*W.glob('requirements*.lock')]
 return {p.relative_to(W).as_posix():sha(p) for p in sorted(set(paths))}
before=context();pins={n:sha(D/('candidate_'+n+'.py')) for n in names}
argv=['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-I','-B','-m','mypy','--no-incremental','--cache-dir',str(D/'mypy-cache')]
for n in names:argv+=['--shadow-file',str(W/('tests/unit/service/test_native_paper_'+n+'.py')),str(D/('candidate_'+n+'.py'))]
argv += [str(W/('tests/unit/service/test_native_paper_'+n+'.py')) for n in names]
start={'source_reported_byRoot':'d146dca68a02d45af04efc4ba986dc032b414832','tree_reported_byRoot':'3d19c913f95e4d680fbdd221f794f23ca35b707b','argv':argv,'cwd':str(W),'before':before,'candidates_before':pins}
(D/'MYPY3_START.json').write_bytes((json.dumps(start,indent=2)+'\n').encode())
with (D/'MYPY3.stdout.log').open('wb') as out,(D/'MYPY3.stderr.log').open('wb') as err:run=subprocess.run(argv,cwd=W,stdout=out,stderr=err)
after=context();endpins={n:sha(D/('candidate_'+n+'.py')) for n in names}
result={'exit':run.returncode,'identity_qualified':before==after and pins==endpins,'after':after,'candidates_after':endpins,'stdout':(D/'MYPY3.stdout.log').read_text(encoding='utf-8'),'stderr':(D/'MYPY3.stderr.log').read_text(encoding='utf-8'),'runtime':'UNRUN'}
(D/'MYPY3_RESULT.json').write_bytes((json.dumps(result,indent=2)+'\n').encode());print(json.dumps({k:v for k,v in result.items() if k!='after'}));assert result['exit']==0 and result['identity_qualified']
